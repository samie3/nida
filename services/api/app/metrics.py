"""Optional Prometheus `/metrics` endpoint (off unless METRICS_ENABLED=true).

No extra dependency: counters live in this process and are written in the Prometheus text format.
Counters reset when the process restarts (normal for Prometheus counters).
"""

import os
import threading

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.db import get_engine

_lock = threading.Lock()
_counters = {"nida_calls_started_total": 0, "nida_calls_failed_total": 0}
_HELP = {
    "nida_calls_started_total": "Calls the dialer handed to a SIM line",
    "nida_calls_failed_total": "Calls the dialer could not start or that timed out",
}


def enabled() -> bool:
    return os.getenv("METRICS_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")


def inc(name: str, by: int = 1) -> None:
    with _lock:
        _counters[name] = _counters.get(name, 0) + by


def queue_size() -> int | None:
    try:
        with get_engine().connect() as conn:
            return int(
                conn.execute(text("SELECT count(*) FROM campaign_leads WHERE status = 'pending'")).scalar()
                or 0
            )
    except Exception:  # noqa: BLE001
        return None


def render() -> str:
    out = []
    with _lock:
        items = sorted(_counters.items())
    for name, val in items:
        out += [f"# HELP {name} {_HELP.get(name, name)}", f"# TYPE {name} counter", f"{name} {val}"]
    q = queue_size()
    if q is not None:
        out += [
            "# HELP nida_campaign_queue_size Campaign leads waiting to be called",
            "# TYPE nida_campaign_queue_size gauge",
            f"nida_campaign_queue_size {q}",
        ]
    return "\n".join(out) + "\n"


router = APIRouter(tags=["metrics"])


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(render(), media_type="text/plain; version=0.0.4")
