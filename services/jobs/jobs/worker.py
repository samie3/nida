"""Background worker (arq on Redis).

Phase 1 placeholder: it only proves the queue works (heartbeat + echo task).
Phase 2 adds the campaign scheduler, follow-ups and callbacks here.
Run:  arq jobs.worker.WorkerSettings
"""

import os
from datetime import UTC, datetime

from arq import cron
from arq.connections import RedisSettings

HEARTBEAT_KEY = "nida:jobs:heartbeat"


async def heartbeat(ctx: dict) -> str:
    """Write the current time to Redis so the dashboard can show the worker is alive."""
    now = datetime.now(UTC).isoformat()
    await ctx["redis"].set(HEARTBEAT_KEY, now, ex=180)
    return now


async def echo(ctx: dict, payload: dict) -> dict:  # noqa: ARG001 - ctx is required by arq
    """Smoke-test task: returns what it was given."""
    return {"ok": True, "payload": payload}


class WorkerSettings:
    functions = [echo, heartbeat]
    cron_jobs = [cron(heartbeat, second={0}, run_at_startup=True)]
    redis_settings = RedisSettings.from_dsn(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    max_jobs = 10
    health_check_interval = 30
