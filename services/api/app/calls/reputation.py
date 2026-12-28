"""Call quality review and SIM restriction checks (replaces the 3.9 "SIM rest", P0 2026-12-28).

Nida never moves calls to other SIMs to stay under a carrier's radar. Instead:

* **Campaign review.** On every dialer tick, each running campaign is checked over its recent calls
  (since it was started or last resumed):
  - answer rate = answered / finished calls over its last `reputation_window_calls` calls (default 30),
    trusted only with at least `reputation_min_sample` calls (default 15); below
    `reputation_min_answer_rate` % (default 25) the campaign is **paused for review**
    (`paused_reason = "low_answer_rate"`): a low answer rate usually means the list or its consent is
    not good enough, so a person looks at it before any more calls are made,
  - `ERROR_STREAK` (5) calls in a row that failed on our side (line or network errors) pause it too
    (`paused_reason = "too_many_errors"`).
  The owner is told once with the reason; the campaign screen shows it. Resuming the campaign starts a
  fresh sample. Lines are never rested and traffic is never shifted to other SIMs.
* **Restricted SIM.** When the modem or the network says the SIM is barred / refused (Q.850 cause 8,
  52, 53 reported as `line_barred`, or a modem error such as "registration denied" or "PUK"), the line is
  marked unavailable (`rest_reason = "sim_restricted"`), no call is placed on it, and the admin is
  alerted. Only an admin brings it back ("Check again" on the Phones screen) after fixing it with the
  carrier.

`recent_rate()` (a line's recent answer rate) is still shown on the Phones screen for information.
"""

import logging
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Call, Campaign, Org, PhoneSettings, SimLine, WatchdogIncident

log = logging.getLogger("nida.reputation")

COUNTED = ("completed", "no_answer", "busy", "voicemail")
# Failures on our side (the line, the modem, the network), not the customer's choice.
OUR_ERRORS = (
    "line_error",
    "dispatch_failed",
    "network_error",
    "line_barred",
    "audio_never_connected",
    "handler_error",
)
ERROR_STREAK = 5
RESTRICTED = "sim_restricted"
REVIEW_KIND = "campaign_review"

_RESTRICTION_PATTERNS = (
    ("barred", re.compile(r"barr(ed|ing)|operator\s+determined|line_barred", re.IGNORECASE)),
    (
        "registration_denied",
        re.compile(r"registration\s+(denied|rejected)|reg\s+denied|illegal\s+m[se]\b", re.IGNORECASE),
    ),
    ("sim_blocked", re.compile(r"\bpuk\b|sim\s+(blocked|locked)", re.IGNORECASE)),
)


def answered(call: Call) -> bool:
    return call.status == "completed" and call.answered_at is not None


def recent_rate(db: Session, line: SimLine, settings: PhoneSettings) -> tuple[int | None, int]:
    """(answer rate %, sample size) over the line's recent outbound calls. Rate None = too few calls.
    Information only: nothing is rested or moved because of it."""
    q = select(Call).where(
        Call.line_id == line.id,
        Call.direction == "out",
        Call.status.in_(COUNTED),
        Call.ended_at.is_not(None),
    )
    if line.reputation_since is not None:
        q = q.where(Call.ended_at >= line.reputation_since)
    window = max(1, settings.reputation_window_calls or 30)
    calls = list(db.execute(q.order_by(Call.ended_at.desc()).limit(window)).scalars())
    n = len(calls)
    if n == 0 or n < max(1, settings.reputation_min_sample or 1):
        return None, n
    return round(100 * sum(1 for c in calls if answered(c)) / n), n


# ------------------------------------------------------------------ restricted SIM
def restriction_from_error(text: str | None) -> str | None:
    """A modem / network message that means the SIM is barred or refused -> a short reason, else None."""
    if not text:
        return None
    for reason, pattern in _RESTRICTION_PATTERNS:
        if pattern.search(text):
            return reason
    return None


def is_restricted(line: SimLine) -> bool:
    return line.rest_reason == RESTRICTED


def is_resting(line: SimLine, now: datetime) -> bool:
    """Kept for old callers: lines are never rested any more."""
    return False


def mark_restricted(db: Session, org: Org, line: SimLine, reason: str, now: datetime) -> bool:
    """Take the line out of service and alert the admin (once). Returns True when newly marked."""
    from app.calls.alerts import alert_owner, text_for
    from app.calls.watchdog import open_incident

    if is_restricted(line):
        return False
    line.rest_reason = RESTRICTED
    line.rested_until = None
    line.last_error = f"sim_restricted: {reason}"[:500]
    log.warning("line %s marked unavailable: SIM restricted (%s)", line.id, reason)
    title, body = text_for(org, "sim_restricted", name=line.name, reason=reason)
    incident, new = open_incident(db, RESTRICTED, str(line.id), now, title=title, detail=body)
    if new:
        alert_owner(db, org, now, title, body)
        incident.alerted_at = now
    db.flush()
    return True


def check_line_error(db: Session, org: Org, line: SimLine, text: str | None, now: datetime) -> bool:
    reason = restriction_from_error(text)
    return bool(reason) and mark_restricted(db, org, line, reason, now)


def wake(line: SimLine, now: datetime) -> None:
    """An admin pressed "Check again" (the carrier fixed the SIM): the line may call again."""
    line.rested_until = None
    line.rest_reason = None
    line.reputation_since = now
    if (line.last_error or "").startswith("sim_restricted"):
        line.last_error = None


# ------------------------------------------------------------------ campaign review
def _review_since(db: Session, camp: Campaign) -> datetime | None:
    """Calls count from the campaign's start or its last resume after a review, whichever is later."""
    resumed = db.execute(
        select(WatchdogIncident.resolved_at)
        .where(
            WatchdogIncident.kind == REVIEW_KIND,
            WatchdogIncident.target == str(camp.id),
            WatchdogIncident.status == "resolved",
        )
        .order_by(WatchdogIncident.resolved_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    times = [t for t in (camp.started_at, resumed) if t is not None]
    return max(times) if times else None


def campaign_problem(db: Session, camp: Campaign, settings: PhoneSettings) -> tuple[str, dict] | None:
    """("low_answer_rate" | "too_many_errors", details) when the campaign needs a human review."""
    since = _review_since(db, camp)
    q = select(Call).where(Call.campaign_id == camp.id, Call.direction == "out", Call.ended_at.is_not(None))
    if since is not None:
        q = q.where(Call.ended_at >= since)
    window = max(ERROR_STREAK, settings.reputation_window_calls or 30)
    calls = list(db.execute(q.order_by(Call.ended_at.desc()).limit(window)).scalars())
    streak = calls[:ERROR_STREAK]
    if len(streak) == ERROR_STREAK and all(
        c.status == "failed" and c.end_reason in OUR_ERRORS for c in streak
    ):
        return "too_many_errors", {"n": ERROR_STREAK}
    if not settings.reputation_enabled:
        return None
    counted = [c for c in calls if c.status in COUNTED][: max(1, settings.reputation_window_calls or 30)]
    n = len(counted)
    if n == 0 or n < max(1, settings.reputation_min_sample or 1):
        return None
    rate = round(100 * sum(1 for c in counted if answered(c)) / n)
    if rate >= settings.reputation_min_answer_rate:
        return None
    return "low_answer_rate", {"n": n, "rate": rate, "min": settings.reputation_min_answer_rate}


def pause_for_review(
    db: Session, org: Org, camp: Campaign, reason: str, details: dict, now: datetime
) -> None:
    from app.calls.alerts import alert_owner, text_for
    from app.calls.watchdog import open_incident

    camp.status, camp.paused_reason = "paused", reason
    log.warning("campaign %s paused for review: %s %s", camp.id, reason, details)
    title, body = text_for(org, f"campaign_{reason}", name=camp.name, **details)
    incident, new = open_incident(db, REVIEW_KIND, str(camp.id), now, title=title, detail=body)
    if new:
        alert_owner(db, org, now, title, body, link="/campaigns")
        incident.alerted_at = now


def resumed(db: Session, org: Org, camp: Campaign, now: datetime) -> None:
    """The campaign was started again after a review: close the review, start a fresh sample."""
    from app.calls.watchdog import resolve_incident

    resolve_incident(db, org, REVIEW_KIND, str(camp.id), now, notify=False)


def evaluate(db: Session, org: Org, now: datetime) -> list[Campaign]:
    """Pause running campaigns that need a human review. Returns the campaigns paused by this call.
    Also ends any old "SIM rest" left from before this change (lines are never rested now)."""
    from app.calls.alerts import get_phone_settings
    from app.calls.watchdog import resolve_incident

    for line in db.execute(select(SimLine).where(SimLine.rested_until.is_not(None))).scalars():
        if not is_restricted(line):
            line.rested_until, line.rest_reason = None, None
            resolve_incident(db, org, "sim_rested", str(line.id), now, notify=False)
    settings = get_phone_settings(db)
    paused: list[Campaign] = []
    for camp in db.execute(select(Campaign).where(Campaign.status == "running")).scalars().all():
        problem = campaign_problem(db, camp, settings)
        if problem is None:
            continue
        pause_for_review(db, org, camp, problem[0], problem[1], now)
        paused.append(camp)
    db.flush()
    return paused
