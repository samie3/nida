"""Platform-wide sector starter packs maintained by platform admins."""

from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class SectorPack(IdMixin, TimestampMixin, Base):
    """An override for a built-in pack or a custom pack; never tenant-owned."""

    __tablename__ = "sector_packs"

    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    pack: Mapped[dict] = mapped_column(JSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
