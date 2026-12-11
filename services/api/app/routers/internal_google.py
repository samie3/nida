"""Service-to-service Google endpoints (jobs worker, voice-worker). Shared INTERNAL_API_TOKEN; the web proxy
refuses `/api/internal/*`, so browsers can never reach these.

* POST /internal/google/tick           every few minutes: calendar sync, Gmail replies, due sheet syncs
* POST /internal/google/backup/run     every 15 minutes: nightly Drive backups that are due
* POST /internal/google/calendar/slots free times for the AI's book_meeting tool
* POST /internal/google/calendar/book  book a meeting for the AI (during or after a call)
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import clock
from app.db import SessionLocal
from app.deps import TenantContext
from app.google import backup as gbackup
from app.google import calendar as gcal
from app.google import gmail as ggmail
from app.google import oauth
from app.google.client import GoogleError
from app.models import GoogleConnection, GoogleSheetSync, Org, Role, User
from app.routers.google import BookIn, _book, google_errors, run_sheet_sync
from app.routers.internal import org_session, require_internal
from app.tenancy import scope_session

log = logging.getLogger("nida.google")
router = APIRouter(
    prefix="/internal/google",
    tags=["internal"],
    include_in_schema=False,
    dependencies=[Depends(require_internal)],
)


def _connected_org_ids() -> list[uuid.UUID]:
    with SessionLocal() as db:  # unscoped on purpose: the list of companies to visit
        return list(
            db.execute(
                select(GoogleConnection.org_id)
                .join(Org, Org.id == GoogleConnection.org_id)
                .where(GoogleConnection.status == "connected", Org.is_active.is_(True))
            ).scalars()
        )


def _actor(db, org: Org, conn: GoogleConnection) -> User | None:
    """Who background imports are written as: the person who connected Google, else an owner."""
    user = db.get(User, conn.connected_by) if conn.connected_by else None
    if user is None or not user.is_active:
        user = db.execute(
            select(User)
            .where(User.role.in_([Role.owner.value, Role.admin.value]), User.is_active.is_(True))
            .limit(1)
        ).scalar_one_or_none()
    return user


def _err(exc: Exception) -> str:
    return getattr(exc, "code", None) or type(exc).__name__


@router.post("/tick")
def tick() -> dict:
    out = []
    for org_id in _connected_org_ids():
        res: dict = {"org_id": str(org_id)}
        db = SessionLocal()
        try:
            org = db.get(Org, org_id)
            scope_session(db, org.id)
            conn = oauth.get_connection(db)
            features = conn.features or []
            if "calendar" in features:
                try:
                    res["calendar"] = gcal.sync_google(db, org)
                    db.commit()
                except (GoogleError, oauth.GoogleUnavailable) as exc:
                    db.rollback()
                    conn = oauth.get_connection(db)
                    gcal.record_sync_error(conn, exc)
                    db.commit()
                    res["calendar"] = {"error": _err(exc)}
            if "gmail" in features and conn.status == "connected":
                try:
                    res["gmail"] = ggmail.poll_replies(db, org)
                    db.commit()
                except (GoogleError, oauth.GoogleUnavailable) as exc:
                    db.rollback()
                    conn = oauth.get_connection(db)
                    conn.gmail = {
                        **(conn.gmail or {}),
                        "last_poll_error": _err(exc),
                        "last_poll_at": clock.now().isoformat(),
                    }
                    db.commit()
                    res["gmail"] = {"error": _err(exc)}
            if "sheets" in features and conn.status == "connected":
                res["sheets"] = _due_sheets(db, org, conn)
        except Exception:  # noqa: BLE001 - one company's problem never stops the others
            log.exception("google tick failed for org %s", org_id)
            db.rollback()
            res["error"] = "unexpected"
        finally:
            db.close()
        out.append(res)
    return {"orgs": out}


def _due_sheets(db, org: Org, conn: GoogleConnection) -> list[dict]:
    now = clock.now()
    actor = _actor(db, org, conn)
    if actor is None:
        return []
    ctx = TenantContext(user=actor, org=org, db=db, ip=None)
    done = []
    for link in list(
        db.execute(select(GoogleSheetSync).where(GoogleSheetSync.auto_sync.is_(True))).scalars()
    ):
        if link.last_synced_at and link.last_synced_at > now - timedelta(minutes=link.interval_minutes):
            continue
        try:
            stats = run_sheet_sync(ctx, link)
            done.append({"id": str(link.id), "ok": True, **{k: v for k, v in stats.items() if k != "tag"}})
        except (GoogleError, oauth.GoogleUnavailable, ValueError) as exc:
            done.append({"id": str(link.id), "ok": False, "error": _err(exc)})
    return done


@router.post("/backup/run")
def backups() -> dict:
    out = []
    for org_id in _connected_org_ids():
        db = SessionLocal()
        try:
            org = db.get(Org, org_id)
            scope_session(db, org.id)
            conn = oauth.get_connection(db)
            if conn is None or not gbackup.is_due(db, org, conn):
                continue
            run = gbackup.run_backup(db, org, trigger="nightly")
            db.commit()
            out.append({"org_id": str(org_id), "status": run.status, "error": run.error})
        except Exception:  # noqa: BLE001
            log.exception("backup failed for org %s", org_id)
            db.rollback()
            out.append({"org_id": str(org_id), "status": "error", "error": "unexpected"})
        finally:
            db.close()
    return {"backups": out}


class SlotsIn(BaseModel):
    org_id: uuid.UUID
    day: date | None = None
    days: int = Field(default=3, ge=1, le=31)
    minutes: int | None = Field(default=None, ge=5, le=480)
    limit: int = Field(default=6, ge=1, le=40)


@router.post("/calendar/slots")
def ai_slots(body: SlotsIn) -> dict:
    with org_session(body.org_id) as (db, org), google_errors():
        provider = gcal.provider_for(db, org)
        found = gcal.free_slots(
            db, org, provider, day=body.day, days=body.days, minutes=body.minutes, limit=body.limit
        )
        db.commit()
    return {
        "provider": provider.name if provider else None,
        "timezone": org.timezone,
        "slots": [{"start": s.start.isoformat(), "end": s.end.isoformat()} for s in found],
    }


class AiBookIn(BookIn):
    org_id: uuid.UUID
    call_id: uuid.UUID | None = None


class AiBookOut(BaseModel):
    id: uuid.UUID
    start_at: datetime
    end_at: datetime
    meet_url: str
    provider: str


@router.post("/calendar/book", response_model=AiBookOut, status_code=201)
def ai_book(body: AiBookIn):
    with org_session(body.org_id) as (db, org):
        m = _book(db, org, body, "ai", None, call_id=body.call_id)
        db.commit()
        if m is None:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "booking_failed")
        return AiBookOut(
            id=m.id, start_at=m.start_at, end_at=m.end_at, meet_url=m.meet_url, provider=m.provider
        )
