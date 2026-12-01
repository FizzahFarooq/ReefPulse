"""Database schema (Module 8 FE-1, SI-3.1).

users ─┬─ password_reset_tokens
       ├─ locations ── analyses ─┬─ images            (1 for single mode, T1 + T2 for paired)
       │                         ├─ arhs_records      (0..1, only for completed analyses - REL-3)
       │                         ├─ suggestions       (0..n)
       │                         └─ reports           (0..n, optional share token - SEC-7)
       └─ (all of the above are removed with ON DELETE CASCADE when the account is deleted)
audit_events  (SEC-10, deliberately NOT linked by foreign key so it survives account deletion)

Analyses, images and reports use random UUIDs as ids so URLs cannot be guessed or enumerated.
"""

import enum
import uuid
from datetime import UTC, date, datetime

from flask_login import UserMixin
from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(UTC)


def str_enum(cls):
    """Store enums as plain strings (portable, readable in SQL, easy to extend)."""
    return Enum(cls, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e])


class AnalysisMode(enum.StrEnum):
    SINGLE = "single"
    PAIRED = "paired"


class JobStatus(enum.StrEnum):  # FR5.8
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ImageRole(enum.StrEnum):
    SINGLE = "single"
    T1 = "t1"
    T2 = "t2"


class HealthCategory(enum.StrEnum):  # Healthy 70-100 / Moderate 40-69 / Critical 0-39
    HEALTHY = "healthy"
    MODERATE = "moderate"
    CRITICAL = "critical"


class Priority(enum.StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def user_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored lower-case
    organization: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))  # argon2id, never plain (SEC-3)
    # Part of the session identity: bumping it logs out every existing session (FR3.4).
    session_version: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    locations: Mapped[list["Location"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    def get_id(self) -> str:  # Flask-Login stores this in the session
        return f"{self.id}.{self.session_version}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "organization": self.organization,
            "created_at": self.created_at.isoformat(),
        }


class PasswordResetToken(TimestampMixin, db.Model):
    """Single-use reset link token (FR3.2). Only a SHA-256 hash of the token is stored."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class Location(TimestampMixin, db.Model):
    """A user's reef location (FR5.5). Matched case-insensitively via name_key."""

    __tablename__ = "locations"
    __table_args__ = (UniqueConstraint("user_id", "name_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    name: Mapped[str] = mapped_column(String(120))  # as first entered (trimmed)
    name_key: Mapped[str] = mapped_column(String(120))  # trimmed + lower-case

    user: Mapped[User] = relationship(back_populates="locations")

    @staticmethod
    def key(name: str) -> str:
        return " ".join(name.split()).casefold()


class Analysis(TimestampMixin, db.Model):
    """One upload = one analysis job (single image or T1/T2 pair)."""

    __tablename__ = "analyses"
    __table_args__ = (Index("ix_analyses_user_created", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = user_fk()
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), index=True
    )
    mode: Mapped[AnalysisMode] = mapped_column(str_enum(AnalysisMode))
    status: Mapped[JobStatus] = mapped_column(str_enum(JobStatus), default=JobStatus.QUEUED)
    job_id: Mapped[str | None] = mapped_column(String(64))  # RQ job id
    model_name: Mapped[str | None] = mapped_column(String(80))  # which segmenter produced it
    error_message: Mapped[str | None] = mapped_column(Text)
    # Paired mode only (Module 4): area %, change rate, transition matrix, alignment quality
    change_stats: Mapped[dict | None] = mapped_column(JSONType)
    change_map_key: Mapped[str | None] = mapped_column(String(512))  # heatmap in MinIO
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="analyses")
    location: Mapped[Location] = relationship()
    images: Mapped[list["Image"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )
    arhs: Mapped["ArhsRecord | None"] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )
    suggestions: Mapped[list["Suggestion"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )


class Image(TimestampMixin, db.Model):
    """An uploaded image and its per-image results. Files live in MinIO; only keys are stored."""

    __tablename__ = "images"
    __table_args__ = (UniqueConstraint("analysis_id", "role"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[ImageRole] = mapped_column(str_enum(ImageRole))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(50))
    size_bytes: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    capture_date: Mapped[date] = mapped_column(Date)
    depth_m: Mapped[float | None] = mapped_column(Float)
    original_key: Mapped[str] = mapped_column(String(512))
    preprocessed_key: Mapped[str | None] = mapped_column(String(512))
    aligned_key: Mapped[str | None] = mapped_column(String(512))  # T2 aligned to T1
    mask_key: Mapped[str | None] = mapped_column(String(512))
    overlay_key: Mapped[str | None] = mapped_column(String(512))
    thumbnail_key: Mapped[str | None] = mapped_column(String(512))  # small JPEG for lists
    coverage: Mapped[dict | None] = mapped_column(JSONType)  # {"live_coral": 31.2, ...} percent
    mean_confidence: Mapped[float | None] = mapped_column(Float)

    analysis: Mapped[Analysis] = relationship(back_populates="images")


class ArhsRecord(TimestampMixin, db.Model):
    """ARHS score of a completed analysis; one point on the location's trend (FR9.7)."""

    __tablename__ = "arhs_records"
    __table_args__ = (Index("ix_arhs_user_location_observed", "user_id", "location_id",
                            "observed_at"),)  # fmt: skip

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), unique=True
    )
    user_id: Mapped[int] = user_fk()
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)  # 0-100
    category: Mapped[HealthCategory] = mapped_column(str_enum(HealthCategory))
    formula: Mapped[AnalysisMode] = mapped_column(str_enum(AnalysisMode))  # 3- or 4-weight
    components: Mapped[dict] = mapped_column(JSONType)  # inputs + weights, for transparency
    observed_at: Mapped[date] = mapped_column(Date)  # capture date (T2 date for pairs)

    analysis: Mapped[Analysis] = relationship(back_populates="arhs")


class Suggestion(TimestampMixin, db.Model):
    """Rule-based suggestion produced for an analysis (Module 9)."""

    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    rule_id: Mapped[str] = mapped_column(String(64))
    priority: Mapped[Priority] = mapped_column(str_enum(Priority))
    title: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSONType)  # the indicator values that triggered it
    source: Mapped[str | None] = mapped_column(String(500))  # literature reference

    analysis: Mapped[Analysis] = relationship(back_populates="suggestions")


class Report(TimestampMixin, db.Model):
    """Generated PDF report (Module 7 / M10)."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = user_fk()
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    reference_number: Mapped[str] = mapped_column(String(32), unique=True)
    pdf_key: Mapped[str | None] = mapped_column(String(512))
    # Random 256-bit share token (SEC-7); NULL = not shared. Row deletion kills the link (SEC-8).
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(TimestampMixin, db.Model):
    """Security log (SEC-10): failed logins, password resets, account deletions. Keep >= 90 days."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_created", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[int | None] = mapped_column(Integer)  # no FK: must outlive the account
    email: Mapped[str | None] = mapped_column(String(254))
    ip: Mapped[str | None] = mapped_column(String(45))
    detail: Mapped[dict | None] = mapped_column(JSONType)
