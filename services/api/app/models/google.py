"""Google Workspace (per company): OAuth connection, meetings, Gmail log, Sheet syncs, Drive backups.

Every table is org-scoped. Secrets (OAuth client secret, refresh token, access token) are stored
Fernet-encrypted (`app/crypto.py`), never in plain text.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScoped, TimestampMixin


class GoogleConnection(IdMixin, TimestampMixin, OrgScoped, Base):
    """One Google account per company. Created when the owner saves the OAuth client id/secret."""

    __tablename__ = "google_connections"
    __table_args__ = (UniqueConstraint("org_id", name="uq_google_connections_org"),)
    client_id: Mapped[str] = mapped_column(String(300), default="")
    encrypted_client_secret: Mapped[str] = mapped_column(Text, default="")
    encrypted_refresh_token: Mapped[str] = mapped_column(Text, default="")
    encrypted_access_token: Mapped[str] = mapped_column(Text, default="")
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    account_email: Mapped[str] = mapped_column(String(320), default="")
    # Features the owner switched on: calendar | gmail | contacts | sheets | drive.
    features: Mapped[list] = mapped_column(JSON, default=list)
    scopes: Mapped[list] = mapped_column(JSON, default=list)  # scopes Google actually granted
    # not_connected | connected | error (refresh token refused → reconnect)
    status: Mapped[str] = mapped_column(String(16), default="not_connected")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    connected_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    # Calendar: calendar_id, meeting_minutes, sync_token, last_sync_at, last_sync_error, work days/hours.
    calendar: Mapped[dict] = mapped_column(JSON, default=dict)
    # Gmail: last_poll_at, last_poll_error.
    gmail: Mapped[dict] = mapped_column(JSON, default=dict)
    # Drive backup: enabled, hour (local), retention_days, include_recordings, folder ids, last_*.
    drive: Mapped[dict] = mapped_column(JSON, default=dict)


class Meeting(IdMixin, TimestampMixin, OrgScoped, Base):
    """A meeting on the company calendar (booked by the AI, by a person, or mirrored from Google).

    `provider` says where the event lives: "google" (Google Calendar) or "builtin" (Nida's own
    calendar, see docs/GOOGLE_SETUP.md → "How it joins the built-in calendar").
    """

    __tablename__ = "meetings"
    __table_args__ = (
        Index("ix_meetings_org_start", "org_id", "start_at"),
        Index("uq_meetings_org_external", "org_id", "provider", "external_id", unique=True),
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    call_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="booked")  # booked | cancelled
    # ai (booked during a call) | user (booked in the dashboard) | google (made in Google Calendar)
    source: Mapped[str] = mapped_column(String(16), default="user")
    provider: Mapped[str] = mapped_column(String(16), default="google")
    external_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    meet_url: Mapped[str] = mapped_column(String(500), default="")
    html_link: Mapped[str] = mapped_column(String(1000), default="")
    attendees: Mapped[list] = mapped_column(JSON, default=list)
    booked_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)


class GmailMessage(IdMixin, TimestampMixin, OrgScoped, Base):
    """Emails sent from / received in the company Gmail that belong to a contact.

    Also the de-duplication key for reply polling (one row per Gmail message id).
    """

    __tablename__ = "gmail_messages"
    __table_args__ = (UniqueConstraint("org_id", "gmail_id", name="uq_gmail_messages_org_gmail"),)
    gmail_id: Mapped[str] = mapped_column(String(64))
    thread_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    direction: Mapped[str] = mapped_column(String(8))  # out | in
    from_email: Mapped[str] = mapped_column(String(320), default="")
    to_email: Mapped[str] = mapped_column(String(320), default="")
    subject: Mapped[str] = mapped_column(String(500), default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)


class GoogleSheetSync(IdMixin, TimestampMixin, OrgScoped, Base):
    """A Google Sheet linked to Nida: leads (import into CRM) or products (live prices for the AI)."""

    __tablename__ = "google_sheet_syncs"
    spreadsheet_id: Mapped[str] = mapped_column(String(200))
    sheet_name: Mapped[str] = mapped_column(String(200), default="")  # tab; blank = first tab
    title: Mapped[str] = mapped_column(String(300), default="")
    kind: Mapped[str] = mapped_column(String(16), default="leads")  # leads | products
    mapping: Mapped[dict] = mapped_column(JSON, default=dict)  # column header -> field
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=60)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(16), default="never")  # never | ok | error
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_stats: Mapped[dict] = mapped_column(JSON, default=dict)


class BackupRun(IdMixin, TimestampMixin, OrgScoped, Base):
    """One nightly (or manual) backup of the company's data + recordings to its Google Drive."""

    __tablename__ = "backup_runs"
    trigger: Mapped[str] = mapped_column(String(16), default="nightly")  # nightly | manual
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | ok | error
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    file_name: Mapped[str] = mapped_column(String(300), default="")
    file_id: Mapped[str] = mapped_column(String(200), default="")
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    rows: Mapped[int] = mapped_column(Integer, default=0)
    recordings_uploaded: Mapped[int] = mapped_column(Integer, default=0)
    deleted_old: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
