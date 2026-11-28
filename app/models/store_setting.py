import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class StoreSetting(Base):
    """
    Global system settings (Super Admin / platform defaults).
    """
    __tablename__ = "store_settings"

    key: Mapped[str] = mapped_column(
        String(50),
        primary_key=True
    )
    value: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )


class PharmacySetting(Base):
    """
    Pharmacy-isolated configuration settings (tax rates, receipt branding, low-stock threshold).
    """
    __tablename__ = "pharmacy_settings"
    __table_args__ = (
        UniqueConstraint("pharmacy_id", "key", name="uq_pharmacy_setting_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4
    )
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    key: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )
    value: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )
