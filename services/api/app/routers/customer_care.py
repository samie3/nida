"""Customer Care & Automated CRM Suite router for Nida AI."""

import datetime as dt
import os

from fastapi import APIRouter, HTTPException

from app.addon_scope import OrgEngines
from app.customer_care import CareStore

router = APIRouter(prefix="/api/v1/customer-care", tags=["customer-care"])


def _minutes(body: dict) -> int:
    """Meeting length in minutes (5 to 240); a missing or broken value is a plain 422, never a 500."""
    try:
        minutes = int(body.get("duration_minutes", 30))
    except (TypeError, ValueError):
        raise HTTPException(422, "invalid_duration") from None
    if not 5 <= minutes <= 240:
        raise HTTPException(422, "invalid_duration")
    return minutes


def _start(body: dict) -> str:
    """The meeting start as an ISO date-time; checked here so a wrong value is a 422, not a 500."""
    value = body.get("start_iso")
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(422, "invalid_start_time")
    try:
        dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, "invalid_start_time") from None
    return value


def _text(body: dict, key: str, default: str = "") -> str:
    value = body.get(key, default)
    return value.strip()[:2000] if isinstance(value, str) else default


# One store per company; settings (they hold API keys) saved encrypted in Postgres, see app/addon_scope.py.
_CARE = OrgEngines(
    "customer_care",
    os.environ.get("CUSTOMER_CARE_DIR", "/tmp/nida_customer_care"),
    CareStore,
    files=("customer_care_settings.json",),
    secret=True,
)


@router.get("/settings")
def get_care_settings():
    return _CARE.get_settings(masked=True)


@router.post("/settings")
def update_care_settings(body: dict):
    return _CARE.update_settings(body or {})


@router.post("/availability")
def check_care_availability(body: dict):
    return _CARE.check_availability(_start(body), _minutes(body))


@router.post("/book")
def book_care_appointment(body: dict):
    start, minutes = _start(body), _minutes(body)
    return _CARE.book_appointment(
        _text(body, "lead_name"),
        _text(body, "lead_phone"),
        _text(body, "lead_email"),
        start,
        minutes,
        _text(body, "title", "اجتماع تعريفي") or "اجتماع تعريفي",
    )


@router.post("/followup")
def schedule_care_followup(body: dict):
    return _CARE.schedule_gentle_followup(
        _text(body, "lead_name"),
        _text(body, "lead_phone"),
        _text(body, "lead_email"),
        _text(body, "tag", "interested") or "interested",
        _text(body, "context_note"),
    ) or {"scheduled": False}


@router.post("/quote")
def prepare_care_quote(body: dict):
    return _CARE.prepare_profile_and_quote_bundle(
        _text(body, "lead_name"),
        _text(body, "lead_phone"),
        _text(body, "lead_email"),
        _text(body, "requirements_text"),
    )


@router.get("/queue")
def get_care_queue():
    return _CARE.get_queue()
