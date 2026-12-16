import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, Integer, Numeric, Boolean, Date, DateTime, ForeignKey, Text, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.supplier import Supplier


class CycleCount(Base):
    """Scheduled or ad-hoc physical inventory cycle count & reconciliation record."""
    __tablename__ = "cycle_counts"
    __table_args__ = (
        UniqueConstraint("pharmacy_id", "count_number", name="uq_cycle_count_pharmacy_num"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True)
    count_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Scheduled", index=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(60), nullable=False, default="inventory")
    completed_by: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    items: Mapped[List["CycleCountItem"]] = relationship(
        "CycleCountItem",
        back_populates="cycle_count",
        cascade="all, delete-orphan",
        lazy="joined",
    )


class CycleCountItem(Base):
    """Individual batch physical count line item inside a CycleCount."""
    __tablename__ = "cycle_count_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    cycle_count_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cycle_counts.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False)
    medicine_name: Mapped[str] = mapped_column(String(180), nullable=False)
    batch_number: Mapped[str] = mapped_column(String(60), nullable=False)
    system_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    counted_quantity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    variance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    variance_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reconciled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    cycle_count: Mapped["CycleCount"] = relationship("CycleCount", back_populates="items")


class PurchaseReturn(Base):
    """Outbound return of damaged, expired, near-expiry, or incorrect stock back to wholesale supplier."""
    __tablename__ = "purchase_returns"
    __table_args__ = (
        CheckConstraint("total_return_amount >= 0", name="ck_pr_total_positive"),
        UniqueConstraint("pharmacy_id", "return_number", name="uq_pr_pharmacy_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    purchase_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("purchases.id", ondelete="SET NULL"), nullable=True, index=True)
    return_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    return_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    reason_category: Mapped[str] = mapped_column(String(40), nullable=False, default="Damaged")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_return_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Completed")
    created_by: Mapped[str] = mapped_column(String(60), nullable=False, default="inventory")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    supplier: Mapped["Supplier"] = relationship("Supplier", lazy="joined")
    items: Mapped[List["PurchaseReturnItem"]] = relationship(
        "PurchaseReturnItem",
        back_populates="purchase_return",
        cascade="all, delete-orphan",
        lazy="joined",
    )
    debit_note: Mapped[Optional["SupplierDebitNote"]] = relationship(
        "SupplierDebitNote",
        back_populates="purchase_return",
        uselist=False,
        lazy="joined",
    )


class PurchaseReturnItem(Base):
    """Line item for an outbound PurchaseReturn."""
    __tablename__ = "purchase_return_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pri_qty_positive"),
        CheckConstraint("unit_cost >= 0", name="ck_pri_cost_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    purchase_return_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("purchase_returns.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine_batches.id", ondelete="RESTRICT"), nullable=False)
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False)
    medicine_name: Mapped[str] = mapped_column(String(180), nullable=False)
    batch_number: Mapped[str] = mapped_column(String(60), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    condition: Mapped[str] = mapped_column(String(40), nullable=False, default="Damaged")

    purchase_return: Mapped["PurchaseReturn"] = relationship("PurchaseReturn", back_populates="items")


class SupplierDebitNote(Base):
    """Financial credit/debit note issued to supplier upon PurchaseReturn to offset payables."""
    __tablename__ = "supplier_debit_notes"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_sdn_amount_positive"),
        UniqueConstraint("pharmacy_id", "debit_note_number", name="uq_sdn_pharmacy_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    purchase_return_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("purchase_returns.id", ondelete="CASCADE"), unique=True, nullable=False)
    purchase_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("purchases.id", ondelete="SET NULL"), nullable=True, index=True)
    debit_note_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Issued", index=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    issued_by: Mapped[str] = mapped_column(String(60), nullable=False, default="inventory")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    purchase_return: Mapped["PurchaseReturn"] = relationship("PurchaseReturn", back_populates="debit_note")
    supplier: Mapped["Supplier"] = relationship("Supplier", lazy="joined")
