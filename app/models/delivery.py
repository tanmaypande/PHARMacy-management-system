import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class Delivery(Base):
    """
    Outbound Retail Patient Home Delivery Order.
    Completely separate from inbound wholesale PurchaseOrder distributor tracking.
    Lifecycle: Packed -> Assigned -> Dispatched -> Out for Delivery -> Delivered | Failed | Returned
    """
    __tablename__ = "deliveries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sale_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    courier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    tracking_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Packed",
        index=True,
        doc="Packed | Assigned | Dispatched | Out for Delivery | Delivered | Failed | Returned",
    )
    recipient_name: Mapped[str] = mapped_column(String(150), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    delivery_address: Mapped[str] = mapped_column(Text, nullable=False)

    # Cold-chain compliance checks
    requires_cold_chain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cold_chain_dispatch_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cold_chain_handover_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # COD & payment reconciliation
    payment_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="Prepaid", doc="Prepaid | COD")
    cod_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    cod_collected_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    cod_reconciled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Secure 4-digit OTP (hashed via PBKDF2-HMAC-SHA256; patient-only Fernet ciphertext cleared upon verify)
    otp_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    otp_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    otp_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    otp_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    otp_last_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    otp_resend_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    otp_channel: Mapped[str] = mapped_column(String(50), nullable=False, default="Patient Portal")
    otp_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Proof of delivery & failure/quarantine handling
    proof_of_delivery_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    delivered_to_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    return_quarantine_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("sales_returns.id", ondelete="SET NULL"), nullable=True
    )

    assigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    out_for_delivery_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    returned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    events: Mapped[List["DeliveryEvent"]] = relationship(
        "DeliveryEvent", back_populates="delivery", cascade="all, delete-orphan"
    )


class DeliveryEvent(Base):
    """Immutable timestamped timeline event for each outbound patient delivery."""
    __tablename__ = "delivery_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_username: Mapped[str] = mapped_column(String(60), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    delivery: Mapped["Delivery"] = relationship("Delivery", back_populates="events")
