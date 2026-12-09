"""All ORM models, imported here so Alembic and the app see one metadata."""

from app.models.base import Base, OrgScoped
from app.models.core import ROLE_RANK, AuditLog, FeatureFlag, Org, Role, User
from app.models.crm import (
    Company,
    Consent,
    Contact,
    ContactEvent,
    ContactMemory,
    ContactTag,
    Deal,
    DncEntry,
    ImportJob,
    PipelineStage,
    Tag,
)
from app.models.integrations import ApiKey, ProviderSetting, UsageCost
from app.models.workspace import (
    BusinessProfile,
    Instruction,
    KnowledgeChunk,
    KnowledgeDoc,
    ProductService,
    TeamMember,
)

__all__ = [
    "ROLE_RANK",
    "ApiKey",
    "AuditLog",
    "Base",
    "BusinessProfile",
    "Company",
    "Consent",
    "Contact",
    "ContactEvent",
    "ContactMemory",
    "ContactTag",
    "Deal",
    "DncEntry",
    "FeatureFlag",
    "ImportJob",
    "Instruction",
    "KnowledgeChunk",
    "KnowledgeDoc",
    "Org",
    "OrgScoped",
    "PipelineStage",
    "ProductService",
    "ProviderSetting",
    "Role",
    "Tag",
    "TeamMember",
    "UsageCost",
    "User",
]
