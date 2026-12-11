"""Calendar: the `CalendarProvider` hook, the Google implementation, free slots, booking, two-way sync.

How it joins the rest of Nida (see docs/GOOGLE_SETUP.md → "For developers"):
  * `CalendarProvider` is the small interface every calendar implements (busy times, create, cancel).
    The built-in calendar (Phase 3) implements the same four methods; `provider_for(db, org)` returns
    Google when the company connected Google Calendar, otherwise the built-in provider registered with
    `register_builtin(factory)` (or None).
  * The AI's `book_meeting` tool calls `free_slots()` and `book()` here (or the internal endpoints
    `/internal/google/calendar/slots|book`), never Google directly.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.google import oauth
from app.google.client import GoogleError, SyncTokenExpired, get_client
from app.models import BusinessProfile, Contact, ContactEvent, GoogleConnection, Meeting, Org

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # index = date.weekday()
DEFAULTS = {
    "calendar_id": "primary",
    "meeting_minutes": 30,
    "add_meet": True,
    # Used when the Business Workspace has no opening hours.
    "work_days": ["sun", "mon", "tue", "wed", "thu"],
    "work_start": "09:00",
    "work_end": "17:00",
    "min_notice_minutes": 60,
}


class SlotTaken(Exception):
    pass


class CalendarProvider(Protocol):
    name: str

    def busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]: ...

    def create(self, meeting: Meeting, attendee_email: str | None) -> None:
        """Create the event; fill meeting.external_id / meet_url / html_link."""

    def cancel(self, meeting: Meeting) -> None: ...


_builtin_factory: Callable[[Session, Org], CalendarProvider] | None = None


def register_builtin(factory: Callable[[Session, Org], CalendarProvider]) -> None:
    """The built-in calendar (Phase 3) registers itself here at import time."""
    global _builtin_factory
    _builtin_factory = factory


def settings_of(conn: GoogleConnection | None) -> dict:
    return {**DEFAULTS, **((conn.calendar or {}) if conn else {})}


def _dt(v: dict, tz: ZoneInfo) -> datetime:
    if v.get("dateTime"):
        return datetime.fromisoformat(v["dateTime"].replace("Z", "+00:00"))
    return datetime.combine(date.fromisoformat(v["date"]), time(0), tz)  # all-day event


class GoogleCalendarProvider:
    name = "google"

    def __init__(self, db: Session, org: Org, conn: GoogleConnection, access: str):
        self.db, self.org, self.conn, self.access = db, org, conn, access
        self.client = get_client()
        self.cfg = settings_of(conn)
        self.tz = ZoneInfo(org.timezone or "Asia/Riyadh")

    def busy(self, start, end):
        out = []
        for b in self.client.freebusy(self.access, self.cfg["calendar_id"], start, end):
            out.append((_dt({"dateTime": b["start"]}, self.tz), _dt({"dateTime": b["end"]}, self.tz)))
        return out

    def create(self, meeting, attendee_email):
        body = {
            "summary": meeting.title,
            "description": meeting.description,
            "start": {"dateTime": meeting.start_at.astimezone(self.tz).isoformat(), "timeZone": str(self.tz)},
            "end": {"dateTime": meeting.end_at.astimezone(self.tz).isoformat(), "timeZone": str(self.tz)},
            "extendedProperties": {"private": {"nida_meeting_id": str(meeting.id)}},
            "reminders": {"useDefault": True},
        }
        if attendee_email:
            body["attendees"] = [{"email": attendee_email}]
        meet = bool(self.cfg.get("add_meet", True))
        if meet:
            body["conferenceData"] = {
                "createRequest": {
                    "requestId": str(meeting.id),
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            }
        ev = self.client.create_event(self.access, self.cfg["calendar_id"], body, meet)
        meeting.external_id = ev.get("id")
        meeting.html_link = (ev.get("htmlLink") or "")[:1000]
        meeting.meet_url = (_meet_link(ev) or "")[:500]

    def cancel(self, meeting):
        if meeting.external_id:
            self.client.delete_event(self.access, self.cfg["calendar_id"], meeting.external_id)


def _meet_link(ev: dict) -> str | None:
    if ev.get("hangoutLink"):
        return ev["hangoutLink"]
    for ep in (ev.get("conferenceData") or {}).get("entryPoints", []):
        if ep.get("entryPointType") == "video":
            return ep.get("uri")
    return None


def provider_for(db: Session, org: Org) -> CalendarProvider | None:
    conn = oauth.get_connection(db)
    if conn and conn.status == "connected" and "calendar" in (conn.features or []):
        _, access = oauth.require(db, "calendar")
        return GoogleCalendarProvider(db, org, conn, access)
    if _builtin_factory is not None:
        return _builtin_factory(db, org)
    return None


# ------------------------------------------------------------------------------------- working hours
def _hours_for(db: Session, conn: GoogleConnection | None) -> dict[str, tuple[time, time]]:
    """Opening hours per weekday: Business Workspace hours if set, else the calendar defaults."""
    profile = db.execute(select(BusinessProfile)).scalar_one_or_none()
    out: dict[str, tuple[time, time]] = {}
    hours = (profile.hours if profile else None) or {}
    for d in DAYS:
        v = hours.get(d)
        if isinstance(v, list | tuple) and len(v) == 2 and all(v):
            try:
                out[d] = (time.fromisoformat(v[0]), time.fromisoformat(v[1]))
            except ValueError:
                continue
    if out:
        return out
    cfg = settings_of(conn)
    start, end = time.fromisoformat(cfg["work_start"]), time.fromisoformat(cfg["work_end"])
    return {d: (start, end) for d in cfg["work_days"]}


@dataclass
class Slot:
    start: datetime
    end: datetime


def _overlaps(a0, a1, b0, b1) -> bool:
    return a0 < b1 and b0 < a1


def local_busy(db: Session, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    rows = db.execute(
        select(Meeting.start_at, Meeting.end_at).where(
            Meeting.status == "booked", Meeting.start_at < end, Meeting.end_at > start
        )
    ).all()
    return [(a, b) for a, b in rows]


def free_slots(
    db: Session,
    org: Org,
    provider: CalendarProvider | None,
    *,
    day: date | None = None,
    days: int = 7,
    minutes: int | None = None,
    limit: int = 12,
) -> list[Slot]:
    conn = oauth.get_connection(db)
    cfg = settings_of(conn)
    minutes = int(minutes or cfg["meeting_minutes"])
    tz = ZoneInfo(org.timezone or "Asia/Riyadh")
    now = clock.now()
    earliest = now + timedelta(minutes=int(cfg["min_notice_minutes"]))
    first = day or now.astimezone(tz).date()
    window_start = datetime.combine(first, time(0), tz)
    window_end = window_start + timedelta(days=max(1, min(days, 31)))
    busy = local_busy(db, window_start, window_end)
    if provider is not None:
        busy += provider.busy(window_start, window_end)
    hours = _hours_for(db, conn)
    step = timedelta(minutes=30 if minutes >= 30 else minutes)
    out: list[Slot] = []
    for i in range((window_end - window_start).days):
        d = first + timedelta(days=i)
        span = hours.get(DAYS[d.weekday()])
        if not span:
            continue
        cur = datetime.combine(d, span[0], tz)
        close = datetime.combine(d, span[1], tz)
        while cur + timedelta(minutes=minutes) <= close:
            end = cur + timedelta(minutes=minutes)
            if cur >= earliest and not any(_overlaps(cur, end, b0, b1) for b0, b1 in busy):
                out.append(Slot(cur, end))
                if len(out) >= limit:
                    return out
            cur += step
    return out


# ------------------------------------------------------------------------------------------ booking
def book(
    db: Session,
    org: Org,
    provider: CalendarProvider | None,
    *,
    start: datetime,
    minutes: int | None = None,
    title: str = "",
    description: str = "",
    contact_id: uuid.UUID | None = None,
    call_id: uuid.UUID | None = None,
    source: str = "user",
    user_id: uuid.UUID | None = None,
) -> Meeting:
    if start.tzinfo is None:
        raise ValueError("timezone_required")
    conn = oauth.get_connection(db)
    minutes = int(minutes or settings_of(conn)["meeting_minutes"])
    if not 5 <= minutes <= 480:
        raise ValueError("invalid_duration")
    end = start + timedelta(minutes=minutes)
    if start < clock.now():
        raise ValueError("in_the_past")
    busy = local_busy(db, start, end) + (provider.busy(start, end) if provider else [])
    if any(_overlaps(start, end, b0, b1) for b0, b1 in busy):
        raise SlotTaken()
    contact = db.get(Contact, contact_id) if contact_id else None
    if contact_id and contact is None:
        raise LookupError("contact_not_found")
    org_name = org.name
    meeting = Meeting(
        id=uuid.uuid4(),
        contact_id=contact.id if contact else None,
        call_id=call_id,
        title=(
            title or (f"{contact.full_name or contact.phone or ''} — {org_name}" if contact else org_name)
        )[:300],
        description=description[:5000],
        start_at=start.astimezone(UTC),
        end_at=end.astimezone(UTC),
        status="booked",
        source=source,
        provider=provider.name if provider else "builtin",
        attendees=[contact.email] if contact and contact.email else [],
        booked_by=user_id,
        created_at=clock.now(),
    )
    if provider is not None:
        provider.create(meeting, contact.email if contact else None)
    db.add(meeting)
    if contact:
        db.add(
            ContactEvent(
                contact_id=contact.id,
                kind="meeting_booked",
                title=meeting.title,
                body=meeting.meet_url,
                meta={"meeting_id": str(meeting.id), "start": meeting.start_at.isoformat(), "source": source},
            )
        )
    db.flush()
    return meeting


def cancel(db: Session, provider: CalendarProvider | None, meeting: Meeting) -> None:
    if meeting.status == "cancelled":
        return
    if provider is not None and meeting.provider == provider.name:
        provider.cancel(meeting)
    meeting.status = "cancelled"
    if meeting.contact_id:
        db.add(
            ContactEvent(
                contact_id=meeting.contact_id,
                kind="meeting_cancelled",
                title=meeting.title,
                meta={"meeting_id": str(meeting.id)},
            )
        )


# ------------------------------------------------------------------------------------------ sync
def sync_google(db: Session, org: Org) -> dict:
    """Two-way sync, Google → Nida half (Nida → Google happens on every book/cancel):
    moved / cancelled events update our meetings; events made in Google appear as busy meetings."""
    conn, access = oauth.require(db, "calendar")
    cfg = settings_of(conn)
    tz = ZoneInfo(org.timezone or "Asia/Riyadh")
    client = get_client()
    token = cfg.get("sync_token")
    stats = {"created": 0, "updated": 0, "cancelled": 0}
    try:
        items, next_token = client.list_events(
            access, cfg["calendar_id"], token, None if token else clock.now() - timedelta(days=7)
        )
    except SyncTokenExpired:
        items, next_token = client.list_events(
            access, cfg["calendar_id"], None, clock.now() - timedelta(days=7)
        )
    for ev in items:
        _apply_event(db, ev, tz, stats)
    new_cfg = dict(conn.calendar or {})
    new_cfg.update(
        {"sync_token": next_token, "last_sync_at": clock.now().isoformat(), "last_sync_error": None}
    )
    conn.calendar = new_cfg
    db.flush()
    return stats


def _apply_event(db: Session, ev: dict, tz: ZoneInfo, stats: dict) -> None:
    eid = ev.get("id")
    if not eid:
        return
    nida_id = ((ev.get("extendedProperties") or {}).get("private") or {}).get("nida_meeting_id")
    meeting = None
    if nida_id:
        try:
            meeting = db.get(Meeting, uuid.UUID(nida_id))
        except ValueError:
            meeting = None
    if meeting is None:
        meeting = db.execute(
            select(Meeting).where(Meeting.provider == "google", Meeting.external_id == eid)
        ).scalar_one_or_none()
    cancelled = ev.get("status") == "cancelled"
    if meeting is None:
        if cancelled or not ev.get("start"):
            return
        db.add(
            Meeting(
                title=(ev.get("summary") or "")[:300],
                description=(ev.get("description") or "")[:5000],
                start_at=_dt(ev["start"], tz),
                end_at=_dt(ev["end"], tz),
                status="booked",
                source="google",
                provider="google",
                external_id=eid,
                meet_url=(_meet_link(ev) or "")[:500],
                html_link=(ev.get("htmlLink") or "")[:1000],
                attendees=[a.get("email") for a in ev.get("attendees", []) if a.get("email")][:50],
            )
        )
        stats["created"] += 1
        return
    if cancelled:
        if meeting.status != "cancelled":
            meeting.status = "cancelled"
            stats["cancelled"] += 1
        return
    if ev.get("start") and ev.get("end"):
        s, e = _dt(ev["start"], tz), _dt(ev["end"], tz)
        if s != meeting.start_at or e != meeting.end_at or (ev.get("summary") or "") != meeting.title:
            meeting.start_at, meeting.end_at = s, e
            meeting.title = (ev.get("summary") or meeting.title)[:300]
            stats["updated"] += 1
    link = _meet_link(ev)
    if link and not meeting.meet_url:
        meeting.meet_url = link[:500]


def record_sync_error(conn: GoogleConnection, exc: Exception) -> None:
    cfg = dict(conn.calendar or {})
    cfg["last_sync_error"] = getattr(exc, "code", type(exc).__name__)
    cfg["last_sync_at"] = clock.now().isoformat()
    conn.calendar = cfg


__all__ = [
    "CalendarProvider",
    "GoogleCalendarProvider",
    "GoogleError",
    "SlotTaken",
    "book",
    "cancel",
    "free_slots",
    "provider_for",
    "register_builtin",
    "sync_google",
]
