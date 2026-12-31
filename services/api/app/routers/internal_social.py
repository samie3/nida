"""Service-to-service social tick (jobs worker). Same shared token as every other `/internal/*` endpoint.

* POST /internal/social/tick   every few minutes: poll X for new DMs/mentions (X has no push,
  so polling is the only way they arrive) for every company with a connected X account.
  `engine.poll` enforces the per-account 90-second minimum itself, and one company's failure
  never stops the others. This is the scheduled twin of the manual "sync now" button.
"""

import logging
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app import clock
from app.db import SessionLocal
from app.models import Org, SocialAccount
from app.routers.internal import require_internal
from app.social import engine
from app.social.platforms import SocialError
from app.tenancy import scope_session

log = logging.getLogger("nida.social")

router = APIRouter(
    prefix="/internal/social",
    tags=["internal"],
    include_in_schema=False,
    dependencies=[Depends(require_internal)],
)

# Platforms read by polling (no push webhook). Instagram/TikTok arrive by webhook; X is polled.
POLLED_PLATFORMS = ("x",)


def _connected_org_ids() -> list[uuid.UUID]:
    with SessionLocal() as db:  # unscoped on purpose: the list of companies to visit
        return list(
            db.execute(
                select(SocialAccount.org_id)
                .join(Org, Org.id == SocialAccount.org_id)
                .where(
                    SocialAccount.platform.in_(POLLED_PLATFORMS),
                    SocialAccount.status == "connected",
                    Org.is_active.is_(True),
                )
                .distinct()
            ).scalars()
        )


@router.post("/tick")
def social_tick() -> dict:
    now = clock.now()
    totals: dict = {"orgs": 0, "dms": 0, "comments": 0, "skipped": 0, "errors": 0}
    for org_id in _connected_org_ids():
        with scope_session(SessionLocal(), org_id) as db:
            org = db.get(Org, org_id)
            if org is None:
                continue
            for platform in POLLED_PLATFORMS:
                try:
                    res = engine.poll(db, org, platform, now)
                except SocialError as exc:
                    db.rollback()
                    log.warning("social poll failed for org %s platform %s: %s", org_id, platform, exc.code)
                    totals["errors"] += 1
                    continue
                except Exception:  # one org's problem must not stop the others
                    db.rollback()
                    log.exception("social tick failed for org %s platform %s", org_id, platform)
                    totals["errors"] += 1
                    continue
                db.commit()
                totals["orgs"] += 1
                if res.get("skipped"):
                    totals["skipped"] += 1
                totals["dms"] += int(res.get("dms", 0))
                totals["comments"] += int(res.get("comments", 0))
    return totals
