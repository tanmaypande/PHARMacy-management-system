import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import String, Integer, Numeric, Date, DateTime, ForeignKey, Text, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class CustomerCreditPayment(Base):
    """
    Customer Udhar Khata repayment ledger supporting partial & lump-sum payments
    with FIFO invoice allocation and optional UTR / payment verification reference.
    """
    __tablename__ = "customer_credit_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_ccp_amount_positive"),
        UniqueConstraint("pharmacy_id", "receipt_number", name="uq_ccp_pharmacy_receipt"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    sale_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"), nullable=True, index=True)
    receipt_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False, default="Cash")
    payment_reference: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    allocations_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    collected_by: Mapped[str] = mapped_column(String(60), nullable=False, default="cashier")
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class ShiftClosing(Base):
    """
    Cashier End-of-Shift Z-Report reconciling opening cash float, sales by tender,
    Khata collections, refunds, cash expenses, counted closing cash & drawer variance.
    """
    __tablename__ = "shift_closings"
    __table_args__ = (
        CheckConstraint("opening_cash >= 0", name="ck_sc_opening_nonneg"),
        CheckConstraint("actual_counted_cash >= 0", name="ck_sc_counted_nonneg"),
        UniqueConstraint("pharmacy_id", "report_number", name="uq_sc_pharmacy_report"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True)
    cashier_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    cashier_username: Mapped[str] = mapped_column(String(60), nullable=False)
    report_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    shift_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    opening_cash: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    cash_sales: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    digital_sales: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    khata_cash_collections: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    cash_refunds: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    total_refunds: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    cash_expenses: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    expected_closing_cash: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    actual_counted_cash: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    cash_variance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    bills_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    collections_by_method_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Closed", index=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    closed_by: Mapped[str] = mapped_column(String(60), nullable=False)
    verified_by: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
