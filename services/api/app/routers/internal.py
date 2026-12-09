"""Service-to-service endpoints (voice-worker, jobs). Protected by INTERNAL_API_TOKEN.

Disabled (404) when the token is not set. Never exposed through the web proxy's public paths.
"""

import hmac
import uuid

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.billing import limits
from app.config import get_settings
from app.db import SessionLocal
from app.models import Metric, Org

router = APIRouter(prefix="/internal", tags=["internal"])


class UsageIn(BaseModel):
    org_id: uuid.UUID
    metric: Metric
    quantity: int = Field(ge=1, le=100_000)
    source: str = Field(default="", max_length=40)
    ref: str | None = Field(default=None, max_length=120)


class CheckIn(BaseModel):
    org_id: uuid.UUID
    metric: Metric
    adding: int = Field(default=1, ge=0, le=100_000)


def _auth(token: str | None) -> None:
    expected = get_settings().internal_api_token
    if not expected:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not_authenticated")


@router.post("/usage/check")
def usage_check(body: CheckIn, x_internal_token: str | None = Header(default=None)) -> dict:
    _auth(x_internal_token)
    with SessionLocal() as db:
        if db.get(Org, body.org_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
        try:
            limits.check(db, body.org_id, body.metric.value, body.adding)
        except limits.SubscriptionInactive as exc:
            return {"allowed": False, "reason": "subscription_inactive", "status": exc.status}
        except limits.LimitExceeded as exc:
            return {"allowed": False, "reason": "plan_limit_reached", "limit": exc.limit, "used": exc.used}
        return {"allowed": True}


@router.post("/usage", status_code=201)
def usage_record(body: UsageIn, x_internal_token: str | None = Header(default=None)) -> dict:
    _auth(x_internal_token)
    with SessionLocal() as db:
        if db.get(Org, body.org_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
        row = limits.record_usage(db, body.org_id, body.metric.value, body.quantity, body.source, body.ref)
        db.commit()
        return {"id": str(row.id), "usage": limits.usage_for(db, body.org_id)}
