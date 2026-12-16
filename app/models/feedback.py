import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, Text, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class CustomerFeedback(Base):
    """
    Post-billing CSAT & Complaint Feedback tied cleanly to Customer, Sale, Pharmacy, and optional TQM CAPA.
    """
    __tablename__ = "customer_feedback"
    __table_args__ = (
        CheckConstraint("overall_rating >= 1 AND overall_rating <= 5", name="ck_cf_overall_1_5"),
        CheckConstraint("billing_rating >= 1 AND billing_rating <= 5", name="ck_cf_billing_1_5"),
        CheckConstraint("dispensing_rating >= 1 AND dispensing_rating <= 5", name="ck_cf_dispensing_1_5"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    sale_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"), nullable=True, index=True)
    overall_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    billing_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    dispensing_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    delivery_rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="Service")
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tqm_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("tqm_records.id", ondelete="SET NULL"), nullable=True)
    escalated_to_capa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Reviewed", index=True)
    staff_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    responded_by: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
