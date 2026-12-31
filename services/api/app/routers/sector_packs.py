"""Platform-admin CRUD for the sector packs used by signup and onboarding."""

import re
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.deps import TenantContext, require_platform_owner
from app.models import AuditLog, SectorPack
from app.sector_templates import SECTORS, catalog

router = APIRouter(prefix="/platform/sector-packs", tags=["platform"])
Owner = Depends(require_platform_owner)
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Localized(StrictModel):
    ar: str = Field(min_length=1, max_length=3000)
    en: str = Field(min_length=1, max_length=3000)

    @field_validator("ar", "en")
    @classmethod
    def nonblank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("invalid_input")
        return value


class FAQ(StrictModel):
    q: Localized
    a: Localized


class Service(StrictModel):
    name: Localized
    description: Localized
    price: Decimal | None = Field(default=None, ge=0, le=1_000_000_000_000)
    faqs: list[FAQ] = Field(default_factory=list, max_length=40)


class Instruction(StrictModel):
    kind: str = Field(pattern="^(goal|must_say|must_not_say)$")
    title: Localized
    body: Localized


class PackContent(StrictModel):
    name: Localized
    tone: Localized
    services: list[Service] = Field(default_factory=list, max_length=50)
    instructions: list[Instruction] = Field(default_factory=list, max_length=50)


class PackCreate(StrictModel):
    key: str = Field(min_length=2, max_length=64)
    pack: PackContent
    is_active: bool = True

    @field_validator("key")
    @classmethod
    def valid_key(cls, value: str) -> str:
        value = value.strip()
        if not KEY_RE.fullmatch(value):
            raise ValueError("invalid_input")
        return value


class PackUpdate(StrictModel):
    pack: PackContent
    is_active: bool = True


def _out(key: str, pack: dict, is_active: bool, *, built_in: bool) -> dict:
    return {"key": key, "pack": pack, "is_active": is_active, "built_in": built_in}


def _by_key(db, key: str) -> SectorPack | None:
    return db.execute(select(SectorPack).where(SectorPack.key == key)).scalar_one_or_none()


def _audit(db, ctx: TenantContext, action: str, key: str) -> None:
    db.add(
        AuditLog(
            org_id=ctx.org.id,
            user_id=ctx.user.id,
            action=action,
            entity="sector_pack",
            entity_id=key,
            ip=ctx.ip,
            meta={"by_platform_owner": ctx.user.email, "key": key},
        )
    )


@router.get("")
def list_sector_packs(_: TenantContext = Owner) -> list[dict]:
    with SessionLocal() as db:
        return [
            _out(item["key"], item["pack"], item["is_active"], built_in=item["built_in"])
            for item in catalog(db, include_inactive=True)
        ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_sector_pack(body: PackCreate, ctx: TenantContext = Owner) -> dict:
    if body.key in SECTORS:
        raise HTTPException(status.HTTP_409_CONFLICT, "sector_pack_exists")
    with SessionLocal() as db:
        if _by_key(db, body.key) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "sector_pack_exists")
        row = SectorPack(key=body.key, pack=body.pack.model_dump(mode="json"), is_active=body.is_active)
        db.add(row)
        _audit(db, ctx, "platform.sector_pack_created", body.key)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "sector_pack_exists") from exc
        return _out(row.key, row.pack, row.is_active, built_in=False)


@router.put("/{key}")
def update_sector_pack(key: str, body: PackUpdate, ctx: TenantContext = Owner) -> dict:
    if not KEY_RE.fullmatch(key):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    with SessionLocal() as db:
        row = _by_key(db, key)
        if row is None:
            if key not in SECTORS:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
            row = SectorPack(key=key, pack={}, is_active=True)
            db.add(row)
        row.pack = body.pack.model_dump(mode="json")
        row.is_active = body.is_active
        _audit(db, ctx, "platform.sector_pack_updated", key)
        db.commit()
        return _out(row.key, row.pack, row.is_active, built_in=key in SECTORS)


@router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sector_pack(key: str, ctx: TenantContext = Owner) -> None:
    if not KEY_RE.fullmatch(key):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    with SessionLocal() as db:
        row = _by_key(db, key)
        if key in SECTORS:
            if row is None:
                row = SectorPack(key=key, pack=SECTORS[key], is_active=False)
                db.add(row)
            else:
                row.is_active = False
        elif row is not None:
            db.delete(row)
        else:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
        _audit(db, ctx, "platform.sector_pack_deleted", key)
        db.commit()
        return None
