import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class DrugInteraction(Base):
    """
    Validated Drug-Drug Interaction (DDI) reference record used by Clinical Decision Support.
    Stores standardized active-ingredient pairs, clinical severity, effects, and management notes.
    """
    __tablename__ = "drug_interactions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    ingredient_a: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    ingredient_b: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Major",
        doc="Contraindicated, Critical, Major, Moderate, Minor",
    )
    clinical_effect: Mapped[str] = mapped_column(Text, nullable=False)
    management_recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_source: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="Clinical Pharmacology Reference (BNF / FDA Label)",
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ClinicalSafetyLog(Base):
    """
    Immutable clinical audit log capturing allergy alerts, DDI warnings, LASA warnings,
    prescription hard-blocks, and pharmacist-authorized clinical overrides.
    """
    __tablename__ = "clinical_safety_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pharmacy_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sale_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("sales.id", ondelete="SET NULL"), nullable=True, index=True
    )
    prescription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("prescriptions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    check_context: Mapped[str] = mapped_column(
        String(40), nullable=False, default="pos_checkout", doc="pos_checkout | rx_verify | precheck"
    )
    alert_type: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True, doc="ALLERGY | DDI | LASA | RX_BLOCK | CLEAN"
    )
    severity: Mapped[str] = mapped_column(String(30), nullable=False, default="Info")
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    details_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    action_taken: Mapped[str] = mapped_column(
        String(30), nullable=False, default="WARNED", doc="BLOCKED | OVERRIDDEN | WARNED | CLEARED"
    )
    actor_username: Mapped[str] = mapped_column(String(60), nullable=False, default="system")
    authorizing_pharmacist: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
