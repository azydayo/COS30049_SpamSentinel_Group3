"""ORM tables: users, settings, saved single checks, batches with their accounts, and moderator reviews."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class User(Base):
    """An account; pw is the hex PBKDF2 hash and salt is the hex salt."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    pw: Mapped[str] = mapped_column(String)
    salt: Mapped[str] = mapped_column(String)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)


class Setting(Base):
    """A key/value setting; user_id is null for app-wide settings such as the active model."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(60))
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    value: Mapped[str] = mapped_column(String)


class Prediction(Base):
    """One saved single check. Holds scores and reasons only, never tweets, bios or screen names."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    model_version: Mapped[str] = mapped_column(String(60))
    input_mode: Mapped[str] = mapped_column(String(10))
    spam_score: Mapped[float] = mapped_column(Float)
    label: Mapped[str] = mapped_column(String(20))
    needs_review: Mapped[bool] = mapped_column(Boolean)
    contributions_json: Mapped[str] = mapped_column(String)


class Batch(Base):
    """An uploaded CSV of accounts; deleted by the user or 24 hours after upload (expires_at)."""

    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    name: Mapped[str | None] = mapped_column(String(60), nullable=True)  # set for the demo batch only
    total: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    model_version: Mapped[str | None] = mapped_column(String(60), nullable=True)  # set at upload, kept by every claim
    # The review band the batch is labelled with, fixed when scoring is first claimed (a later cutoff never relabels it).
    band_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    band_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # last sign of life of the scorer
    rejected_json: Mapped[str] = mapped_column(String, default="[]")
    accounts: Mapped[list["BatchAccount"]] = relationship(
        cascade="all, delete-orphan", order_by="BatchAccount.row", back_populates="batch")
    reviews: Mapped[list["Review"]] = relationship(cascade="all, delete-orphan", back_populates="batch")


class BatchAccount(Base):
    """One valid CSV row: its features, and its score once scored (never re-scored after a model switch)."""

    __tablename__ = "batch_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(Integer, ForeignKey("batches.id"), index=True)
    row: Mapped[int] = mapped_column(Integer)
    account_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    features_json: Mapped[str] = mapped_column(String)
    spam_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    top_feature: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    batch: Mapped[Batch] = relationship(back_populates="accounts")


class Review(Base):
    """A moderator's decision (spam, genuine, escalate) and notes for one account of a batch."""

    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("batch_id", "row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(Integer, ForeignKey("batches.id"), index=True)
    row: Mapped[int] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(10))
    notes: Mapped[str] = mapped_column(String, default="")
    batch: Mapped[Batch] = relationship(back_populates="reviews")
