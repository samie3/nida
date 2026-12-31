"""Service-to-service billing tick (jobs worker). Same shared token as every other `/internal/*` endpoint.

* POST /internal/billing/tick   daily: persist trial/period status changes (sweep), then open
  next-period renewal invoices + email pay links. This is the HTTP twin of
  `python -m app.cli billing-sweep` / `billing-renew`, so the jobs worker can run it on a
  schedule instead of relying on an operator remembering the CLI commands.
Both helpers must run on an UNSCOPED session (they visit every company).
"""

import logging

from fastapi import APIRouter, Depends

from app.billing.service import create_renewal_invoices, sweep
from app.db import SessionLocal
from app.routers.internal import require_internal

log = logging.getLogger("nida.billing")

router = APIRouter(
    prefix="/internal/billing",
    tags=["internal"],
    include_in_schema=False,
    dependencies=[Depends(require_internal)],
)


@router.post("/tick")
def billing_tick() -> dict:
    with SessionLocal() as db:  # unscoped on purpose: billing visits every company
        changed = sweep(db)
        db.commit()
        counts = create_renewal_invoices(db)
        db.commit()
    return {"sweep": changed, "renewals": counts}
