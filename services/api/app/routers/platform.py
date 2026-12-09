"""Platform-owner console: create and list customer companies (tenants)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.deps import TenantContext, require_platform_owner
from app.models import Org, Role, User
from app.provisioning import create_org, create_user
from app.schemas import OrgOut, PasswordMixin, clean

router = APIRouter(prefix="/platform", tags=["platform"])


class NewOrgIn(PasswordMixin):
    name: str = Field(min_length=1, max_length=200)
    locale: str = Field(default="ar", pattern="^(ar|en)$")
    owner_email: EmailStr
    owner_name: str = Field(default="", max_length=200)


class OrgRow(OrgOut):
    users: int = 0


@router.get("/orgs", response_model=list[OrgRow])
def list_orgs(_: TenantContext = Depends(require_platform_owner)):
    # Deliberately an UNSCOPED session: the platform owner sees every tenant.
    with SessionLocal() as db:
        counts = dict(db.execute(select(User.org_id, func.count()).group_by(User.org_id)).all())
        orgs = db.execute(select(Org).order_by(Org.created_at)).scalars().all()
        return [OrgRow(**OrgOut.model_validate(o).model_dump(), users=counts.get(o.id, 0)) for o in orgs]


@router.post("/orgs", response_model=OrgOut, status_code=201)
def new_org(body: NewOrgIn, _: TenantContext = Depends(require_platform_owner)):
    with SessionLocal() as db:
        try:
            org = create_org(db, name=clean(body.name) or "Company", locale=body.locale)
            create_user(
                db,
                org=org,
                email=body.owner_email,
                password=body.password,
                full_name=clean(body.owner_name) or "",
                role=Role.owner,
            )
            db.commit()
        except IntegrityError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, "email_taken") from exc
        return OrgOut.model_validate(org)


@router.patch("/orgs/{org_id}", response_model=OrgOut)
def set_org_active(org_id: uuid.UUID, is_active: bool, ctx: TenantContext = Depends(require_platform_owner)):
    with SessionLocal() as db:
        org = db.get(Org, org_id)
        if org is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
        if org.id == ctx.org_id and not is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "cannot_disable_own_org")
        org.is_active = is_active
        db.commit()
        return OrgOut.model_validate(org)
