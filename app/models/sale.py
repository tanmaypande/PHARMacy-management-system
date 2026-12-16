import uuid
from datetime import datetime, timezone, date
from decimal import Decimal
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Integer, Numeric, Boolean, Date, DateTime, ForeignKey, Text, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.medicine import Medicine
    from app.models.batch import MedicineBatch


class Sale(Base):
    """
    Commercial retail billing and clinical dispensing transaction.
    Represents an immutable financial invoice and clinical checkout.
    """
    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("total_amount >= 0", name="ck_sale_total_amount_positive"),
        CheckConstraint("subtotal >= 0", name="ck_sale_subtotal_positive"),
        UniqueConstraint("pharmacy_id", "invoice_number", name="uq_sale_pharmacy_invoice"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        doc="Unique transaction identifier"
    )
    pharmacy_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Tenant pharmacy ID"
    )
    cashier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        doc="Authenticated staff user ID who processed the sale"
    )
    invoice_number: Mapped[str] = mapped_column(
        String(50),
        unique=False,
        nullable=False,
        index=True,
        doc="Human-readable sequential invoice number (unique per pharmacy)"
    )
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        doc="Optional reference to registered patient/customer"
    )
    customer_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        default="Walk-in Customer",
        doc="Snapshot customer name printed on the receipt"
    )
    customer_phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Customer phone number"
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Sum of line item totals before discount and tax"
    )
    discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Discount percentage applied"
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Total discount amount deducted"
    )
    tax_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Tax/GST rate applied"
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Calculated tax amount added"
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Grand total payable by customer"
    )
    payment_method: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Cash",
        doc="Tender type: Cash, Credit Card, Debit Card, UPI, Digital Wallet, Insurance"
    )
    payment_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="Paid",
        doc="Payment state: Paid, Partial, Pending, Refunded"
    )
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Amount tendered/paid by customer"
    )
    balance_due: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Remaining unpaid balance if partial/credit"
    )
    change_returned: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Change returned when cash/tender exceeds grand total"
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        doc="Client draft key preventing duplicate bill submission and double stock deduction"
    )
    payment_reference: Mapped[Optional[str]] = mapped_column(
        String(80),
        nullable=True,
        index=True,
        doc="UPI / Card / Bank UTR transaction reference number"
    )
    payment_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        doc="Whether non-cash UTR/card authorization has been verified"
    )
    payment_verified_by: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    payment_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cashier_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="Pharmacist",
        doc="Name of pharmacist or staff member processing dispensation"
    )
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Prescription notes or doctor instructions"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
        doc="Billing timestamp"
    )

    # Relationships
    customer: Mapped[Optional["Customer"]] = relationship(
        "Customer",
        back_populates="sales"
    )
    items: Mapped[List["SaleItem"]] = relationship(
        "SaleItem",
        back_populates="sale",
        cascade="all, delete-orphan",
        order_by="SaleItem.created_at"
    )

    @property
    def sale_date(self) -> datetime:
        return self.created_at

    def __repr__(self) -> str:
        return f"<Sale(invoice='{self.invoice_number}', total={self.total_amount})>"


class SaleItem(Base):
    """
    Itemized prescription dispensation line attached to a Sale.
    Captures exact product, batch lot, and pricing snapshots at the time of transaction.
    """
    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_item_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_sale_item_unit_price_positive"),
        CheckConstraint("subtotal >= 0", name="ck_sale_item_subtotal_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        doc="Unique line item identifier"
    )
    sale_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Parent sale bill"
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicines.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        doc="Catalog medicine item"
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicine_batches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        doc="Specific physical inventory batch lot dispensed"
    )
    medicine_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        doc="Medicine brand name snapshot"
    )
    medicine_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="Medicine SKU/barcode snapshot"
    )
    batch_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="Manufacturer lot number snapshot"
    )
    expiry_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        doc="Batch expiry date snapshot"
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        doc="Selling price per unit at sale time"
    )
    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        doc="Number of units dispensed"
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        doc="Line subtotal (unit_price * quantity)"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    # Relationships
    sale: Mapped["Sale"] = relationship("Sale", back_populates="items")
    medicine: Mapped["Medicine"] = relationship("Medicine")
    batch: Mapped["MedicineBatch"] = relationship("MedicineBatch")

    @property
    def sale_date(self) -> datetime:
        return self.created_at

    def __repr__(self) -> str:
        return f"<SaleItem(med='{self.medicine_name}', qty={self.quantity}, subtotal={self.subtotal})>"


class SalesReturn(Base):
    """Customer sales return header tracking refunds separately from saleable restocking."""
    __tablename__ = "sales_returns"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    sale_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    return_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    refund_method: Mapped[str] = mapped_column(String(30), nullable=False, default="Cash")
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    reason: Mapped[str] = mapped_column(String(255), nullable=False, default="Customer Return")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending Inspection")
    processed_by: Mapped[str] = mapped_column(String(80), nullable=False, default="Pharmacist")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    items: Mapped[List["SalesReturnItem"]] = relationship(
        "SalesReturnItem", back_populates="sales_return", cascade="all, delete-orphan"
    )


class SalesReturnItem(Base):
    """Returned medicine line held in quarantine until inspected by authorized pharmacy staff."""
    __tablename__ = "sales_return_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    return_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sales_returns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sale_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sale_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicine_batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False
    )
    medicine_name: Mapped[str] = mapped_column(String(150), nullable=False)
    batch_number: Mapped[str] = mapped_column(String(50), nullable=False)
    quantity_returned: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    refund_subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    inspection_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Quarantined", index=True,
        doc="Quarantined | Approved Restocked | Disposed"
    )
    inspection_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inspected_by: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    inspected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    sales_return: Mapped["SalesReturn"] = relationship("SalesReturn", back_populates="items")
