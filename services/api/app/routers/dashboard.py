"""Home screen numbers."""

from datetime import timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app import clock
from app.calls.dialer import local_day_start
from app.deps import CanView, TenantContext
from app.models import (
    ApiKey,
    BusinessProfile,
    Call,
    Callback,
    Consent,
    Contact,
    DncEntry,
    KnowledgeDoc,
    PipelineStage,
    ProductService,
    TeamMember,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(ctx: TenantContext = CanView) -> dict:
    db = ctx.db

    def count(model, *where) -> int:
        return db.execute(select(func.count()).select_from(model).where(*where)).scalar_one()

    week_ago = clock.now() - timedelta(days=7)
    day_start = local_day_start(ctx.org, clock.now())
    stages = db.execute(
        select(PipelineStage.id, PipelineStage.name, PipelineStage.position, func.count(Contact.id))
        .outerjoin(Contact, Contact.stage_id == PipelineStage.id)
        .group_by(PipelineStage.id)
        .order_by(PipelineStage.position)
    ).all()
    profile = db.execute(select(BusinessProfile)).scalar_one_or_none()
    consented = db.execute(
        select(func.count(func.distinct(Consent.contact_id))).where(Consent.status == "granted")
    ).scalar_one()
    checklist = {
        "profile": bool(profile and profile.description and profile.sector),
        "products": count(ProductService) > 0,
        "knowledge": count(KnowledgeDoc) > 0,
        "team": count(TeamMember) > 0,
        "leads": count(Contact) > 0,
        "keys": count(ApiKey) > 0,
    }
    return {
        "contacts": count(Contact),
        "new_this_week": count(Contact, Contact.created_at >= week_ago),
        "with_consent": consented,
        "dnc": count(DncEntry),
        "stages": [{"id": str(s), "name": n, "count": c} for s, n, _, c in stages],
        "checklist": checklist,
        "calls_today": count(Call, Call.created_at >= day_start),
        "answered_today": count(Call, Call.created_at >= day_start, Call.answered_at.is_not(None)),
        "meetings_booked": count(Call, Call.created_at >= day_start, Call.outcome == "meeting"),
        "callbacks_pending": count(Callback, Callback.status == "pending"),
    }
