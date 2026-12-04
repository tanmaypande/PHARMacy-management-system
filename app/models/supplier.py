import uuid
from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Text, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.batch import MedicineBatch


class Supplier(Base):
    """
    Wholesale pharmaceutical distributor or vendor supplying medicines.
    """
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("pharmacy_id", "name", name="uq_supplier_pharmacy_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        doc="Unique identifier for the supplier"
    )
    pharmacy_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"),
        nullable=True,
        index=True
    )
    name: Mapped[str] = mapped_column(
        String(150),
        unique=False,
        nullable=False,
        index=True,
        doc="Company or distributor trade name (unique per pharmacy)"
    )
    contact_person: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        doc="Representative or point of contact"
    )
    phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Phone number"
    )
    email: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        doc="Email address for purchase orders"
    )
    address: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Physical warehouse or corporate address"
    )
    gstin: Mapped[Optional[str]] = mapped_column(
        String(30),
        nullable=True,
        doc="GSTIN / Tax Registration Number"
    )
    drug_license_number: Mapped[Optional[str]] = mapped_column(
        String(60),
        nullable=True,
        doc="Wholesale Drug License Number (Form 20B/21B)"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        doc="Active status"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        doc="Creation timestamp"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
        doc="Last modification timestamp"
    )

    # Relationship to batches supplied
    batches: Mapped[List["MedicineBatch"]] = relationship(
        "MedicineBatch",
        back_populates="supplier"
    )

    def __repr__(self) -> str:
        return f"<Supplier(name='{self.name}')>"
