"""Phones (SIM Box lines): each modem + SIM, its health, daily cap and calls today."""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import clock
from app.audit import audit
from app.billing import limits
from app.calls.dialer import local_day_start
from app.deps import CanAdmin, CanView, TenantContext
from app.models import ACTIVE_CALL_STATUSES, Call, Metric, SimLine
from app.schemas import ORM, clean

router = APIRouter(prefix="/lines", tags=["lines"])
STALE = timedelta(minutes=2)

_DEVICE = r"^[A-Za-z0-9_.-]{1,64}$"


def count_lines(db, org_id: uuid.UUID) -> int:
    """Phone lines that count toward the plan (Phase 5 limits): every enabled line of the company."""
    q = select(func.count()).select_from(SimLine).where(SimLine.org_id == org_id, SimLine.enabled.is_(True))
    return int(db.execute(q).scalar_one())


limits.register_counter(Metric.lines.value, count_lines)


class LineIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    box: str = Field(default="main", pattern=_DEVICE)
    device: str = Field(pattern=_DEVICE)
    phone_number: str = Field(default="", max_length=32)
    operator: str = Field(default="", max_length=64)
    enabled: bool = True
    direction: Literal["both", "outbound", "inbound"] = "both"
    daily_cap: int = Field(default=40, ge=1, le=1000)
    rest_seconds: int = Field(default=90, ge=0, le=3600)
    inbound_agent_id: uuid.UUID | None = None


class LinePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone_number: str | None = Field(default=None, max_length=32)
    operator: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None
    direction: Literal["both", "outbound", "inbound"] | None = None
    daily_cap: int | None = Field(default=None, ge=1, le=1000)
    rest_seconds: int | None = Field(default=None, ge=0, le=3600)
    inbound_agent_id: uuid.UUID | None = None


class LineOut(ORM):
    id: uuid.UUID
    name: str
    box: str
    device: str
    phone_number: str
    operator: str
    enabled: bool
    direction: str
    status: str
    signal: int | None
    volte: bool | None
    daily_cap: int
    rest_seconds: int
    inbound_agent_id: uuid.UUID | None
    last_seen_at: datetime | None
    last_error: str | None
    calls_today: int = 0
    answered_today: int = 0
    in_call: bool = False
    health: str = "unknown"


def line_health(line: SimLine, now: datetime, calls_today: int) -> str:
    """green ready · yellow resting/at cap/stale · red offline/error/off · unknown never reported."""
    if not line.enabled or line.status in ("offline", "error"):
        return "red"
    if line.last_seen_at is None or line.status == "unknown":
        return "unknown"
    if now - line.last_seen_at > STALE or calls_today >= line.daily_cap or line.volte is False:
        return "yellow"
    return "green"


def _rows(ctx: TenantContext, lines: list[SimLine]) -> list[LineOut]:
    now = clock.now()
    ids = [ln.id for ln in lines]
    if not ids:
        return []
    day = local_day_start(ctx.org, now)
    stats = {
        lid: (total, answered)
        for lid, total, answered in ctx.db.execute(
            select(Call.line_id, func.count(), func.count(Call.answered_at))
            .where(Call.line_id.in_(ids), Call.created_at >= day)
            .group_by(Call.line_id)
        ).all()
    }
    busy = set(
        ctx.db.execute(
            select(Call.line_id).where(Call.line_id.in_(ids), Call.status.in_(ACTIVE_CALL_STATUSES))
        ).scalars()
    )
    out = []
    for ln in lines:
        total, answered = stats.get(ln.id, (0, 0))
        row = LineOut.model_validate(ln)
        row.calls_today, row.answered_today, row.in_call = total, answered, ln.id in busy
        row.health = line_health(ln, now, total)
        out.append(row)
    return out


def _get(ctx: TenantContext, line_id: uuid.UUID) -> SimLine:
    line = ctx.db.get(SimLine, line_id)
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    return line


@router.get("", response_model=list[LineOut])
def list_lines(ctx: TenantContext = CanView):
    return _rows(ctx, list(ctx.db.execute(select(SimLine).order_by(SimLine.name)).scalars()))


@router.post("", response_model=LineOut, status_code=201)
def create_line(body: LineIn, ctx: TenantContext = CanAdmin):
    limits.check(ctx.db, ctx.org_id, Metric.lines.value)  # plan line limit (402 when full)
    data = body.model_dump()
    data["name"] = clean(data["name"]) or data["device"]
    line = SimLine(**data)
    ctx.db.add(line)
    try:
        ctx.db.flush()
    except IntegrityError as exc:
        ctx.db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "line_taken") from exc
    audit(ctx.db, ctx, "line.created", "sim_line", line.id, device=line.device)
    ctx.db.commit()
    return _rows(ctx, [line])[0]


@router.patch("/{line_id}", response_model=LineOut)
def update_line(line_id: uuid.UUID, body: LinePatch, ctx: TenantContext = CanAdmin):
    line = _get(ctx, line_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("enabled") and not line.enabled:
        limits.check(ctx.db, ctx.org_id, Metric.lines.value)  # switching a line back on takes a slot
    for k, v in changes.items():
        setattr(line, k, clean(v) if isinstance(v, str) else v)
    audit(ctx.db, ctx, "line.updated", "sim_line", line.id, fields=sorted(changes))
    ctx.db.commit()
    return _rows(ctx, [line])[0]


@router.delete("/{line_id}", status_code=204)
def delete_line(line_id: uuid.UUID, ctx: TenantContext = CanAdmin):
    line = _get(ctx, line_id)
    ctx.db.delete(line)
    audit(ctx.db, ctx, "line.deleted", "sim_line", line_id)
    ctx.db.commit()
    return Response(status_code=204)
