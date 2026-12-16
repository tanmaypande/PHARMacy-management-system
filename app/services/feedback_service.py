"""
Customer CSAT & Complaint Feedback Service with Automated TQM/CAPA Escalation.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.feedback import CustomerFeedback
from app.models.pharmacy import Notification
from app.models.sale import Sale
from app.models.tqm import TQMRecord
from app.repositories.audit_repository import AuditRepository


class FeedbackService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)

    @staticmethod
    def _validate_rating(val: Optional[int], label: str, required: bool = True) -> Optional[int]:
        if val is None:
            if required:
                raise ValueError(f"{label} is required (1 to 5).")
            return None
        r = int(val)
        if not (1 <= r <= 5):
            raise ValueError(f"{label} must be between 1 and 5.")
        return r

    def _serialize(self, fb: CustomerFeedback) -> Dict[str, Any]:
        cust = self.db.get(Customer, fb.customer_id)
        sale = self.db.get(Sale, fb.sale_id) if fb.sale_id else None
        return {
            "id": str(fb.id),
            "pharmacy_id": str(fb.pharmacy_id),
            "customer_id": str(fb.customer_id),
            "customer_name": cust.name if cust else "Patient",
            "sale_id": str(fb.sale_id) if fb.sale_id else None,
            "invoice_number": sale.invoice_number if sale else None,
            "overall_rating": int(fb.overall_rating),
            "billing_rating": int(fb.billing_rating),
            "dispensing_rating": int(fb.dispensing_rating),
            "delivery_rating": int(fb.delivery_rating) if fb.delivery_rating is not None else None,
            "category": fb.category,
            "comment": fb.comment or "",
            "tqm_record_id": str(fb.tqm_record_id) if fb.tqm_record_id else None,
            "escalated_to_capa": bool(fb.escalated_to_capa),
            "status": fb.status,
            "staff_response": fb.staff_response or "",
            "responded_by": fb.responded_by or "",
            "created_at": fb.created_at.strftime("%Y-%m-%d %H:%M") if fb.created_at else "",
        }

    def submit_feedback(
        self,
        *,
        customer_id: uuid.UUID,
        overall_rating: int,
        billing_rating: Optional[int] = None,
        dispensing_rating: Optional[int] = None,
        delivery_rating: Optional[int] = None,
        category: str = "Service",
        comment: Optional[str] = None,
        sale_id: Optional[str] = None,
        actor_username: str = "patient",
    ) -> Dict[str, Any]:
        cust = self.db.get(Customer, customer_id)
        if not cust or not cust.pharmacy_id:
            raise ValueError("Customer profile / pharmacy not found.")

        ov = self._validate_rating(overall_rating, "Overall CSAT rating", required=True)
        bl = self._validate_rating(billing_rating if billing_rating is not None else ov, "Billing rating", required=True)
        ds = self._validate_rating(dispensing_rating if dispensing_rating is not None else ov, "Dispensing rating", required=True)
        dl = self._validate_rating(delivery_rating, "Delivery rating", required=False)

        sale_uuid: Optional[uuid.UUID] = None
        sale_obj: Optional[Sale] = None
        if sale_id:
            sale_uuid = uuid.UUID(str(sale_id))
            sale_obj = self.db.get(Sale, sale_uuid)
            if not sale_obj or sale_obj.customer_id != cust.id:
                raise PermissionError("Access denied: cannot rate an invoice belonging to another patient.")
            existing = (
                self.db.query(CustomerFeedback.id)
                .filter(CustomerFeedback.customer_id == cust.id, CustomerFeedback.sale_id == sale_uuid)
                .first()
            )
            if existing:
                raise ValueError(f"Feedback has already been submitted for invoice {sale_obj.invoice_number}.")

        clean_cat = (category or "Service").strip()
        ratings = [ov, bl, ds] + ([dl] if dl is not None else [])
        min_r = min(ratings)
        should_escalate = (min_r <= 2) or (clean_cat.lower() == "complaint")

        tqm_rec: Optional[TQMRecord] = None
        if should_escalate:
            inv_tag = f" ({sale_obj.invoice_number})" if sale_obj else ""
            tqm_rec = TQMRecord(
                pharmacy_id=cust.pharmacy_id,
                title=f"Patient CSAT Escalation ({min_r}★){inv_tag}: {clean_cat}",
                category="CAPA",
                severity="High" if min_r == 1 else "Medium",
                status="Open",
                description=(
                    f"Automated CAPA from patient feedback by {cust.name}{inv_tag}. "
                    f"Ratings -> Overall:{ov}★ Billing:{bl}★ Dispensing:{ds}★"
                    + (f" Delivery:{dl}★" if dl is not None else "")
                    + f". Comment: {(comment or 'No comment').strip()}"
                ),
                action_plan="Review incident with shift supervisor, perform 5-Whys RCA, and close with customer response.",
                reported_by=actor_username,
            )
            self.db.add(tqm_rec)
            self.db.flush()

        fb = CustomerFeedback(
            pharmacy_id=cust.pharmacy_id,
            customer_id=cust.id,
            sale_id=sale_uuid,
            overall_rating=ov,
            billing_rating=bl,
            dispensing_rating=ds,
            delivery_rating=dl,
            category=clean_cat,
            comment=(comment or "").strip() or None,
            tqm_record_id=tqm_rec.id if tqm_rec else None,
            escalated_to_capa=should_escalate,
            status="Escalated to CAPA" if should_escalate else "Reviewed",
        )
        self.db.add(fb)
        self.db.flush()

        if should_escalate:
            self.db.add(
                Notification(
                    pharmacy_id=cust.pharmacy_id,
                    recipient_role="owner",
                    category="tqm",
                    severity="warning",
                    entity_type="CustomerFeedback",
                    entity_id=str(fb.id),
                    title=f"Low CSAT Escalated to CAPA ({ov}★)",
                    message=f"{cust.name} reported {ov}★ on {clean_cat}. CAPA ticket logged in TQM Quality.",
                    is_read=False,
                )
            )

        self.db.commit()
        self.db.refresh(fb)
        self.audit.log_action(
            actor_username,
            "SUBMIT_CUSTOMER_CSAT",
            "CustomerFeedback",
            str(fb.id),
            f"CSAT {ov}★ ({clean_cat}) escalated_to_capa={should_escalate}",
            pharmacy_id=cust.pharmacy_id,
        )
        return self._serialize(fb)

    def list_feedback(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        customer_id: Optional[uuid.UUID] = None,
        escalated_only: bool = False,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(CustomerFeedback)
        if pharmacy_id is not None:
            q = q.filter(CustomerFeedback.pharmacy_id == pharmacy_id)
        if customer_id is not None:
            q = q.filter(CustomerFeedback.customer_id == customer_id)
        if escalated_only:
            q = q.filter(CustomerFeedback.escalated_to_capa == True)
        rows = q.order_by(CustomerFeedback.created_at.desc()).limit(200).all()
        return [self._serialize(r) for r in rows]

    def get_csat_summary(self, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        rows = self.list_feedback(pharmacy_id=pharmacy_id)
        if not rows:
            return {"total_responses": 0, "avg_overall_rating": 0.0, "csat_satisfied_pct": 0.0, "escalated_capa_count": 0}
        n = len(rows)
        avg_ov = round(sum(r["overall_rating"] for r in rows) / n, 2)
        satisfied = sum(1 for r in rows if r["overall_rating"] >= 4)
        esc = sum(1 for r in rows if r["escalated_to_capa"])
        return {
            "total_responses": n,
            "avg_overall_rating": avg_ov,
            "csat_satisfied_pct": round((satisfied / n) * 100.0, 1),
            "escalated_capa_count": esc,
        }

    def respond_feedback(
        self,
        feedback_id: str,
        staff_response: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "owner",
    ) -> Dict[str, Any]:
        fb = self.db.get(CustomerFeedback, uuid.UUID(str(feedback_id)))
        if not fb:
            raise ValueError("Customer feedback record not found.")
        if pharmacy_id is not None and fb.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied.")
        clean_resp = (staff_response or "").strip()
        if len(clean_resp) < 3:
            raise ValueError("Staff response must be at least 3 characters.")

        fb.staff_response = clean_resp
        fb.responded_by = actor_username
        fb.responded_at = datetime.now(timezone.utc)
        fb.status = "Resolved"
        self.db.add(
            Notification(
                pharmacy_id=fb.pharmacy_id,
                recipient_role="customer",
                category="support",
                severity="info",
                entity_type="CustomerFeedback",
                entity_id=str(fb.id),
                title="Pharmacy Response to Your Feedback",
                message=f"Staff response: {clean_resp}",
                is_read=False,
            )
        )
        self.db.commit()
        self.db.refresh(fb)
        self.audit.log_action(
            actor_username, "RESPOND_CSAT", "CustomerFeedback", str(fb.id), f"Responded to feedback -> Resolved", pharmacy_id=fb.pharmacy_id
        )
        return self._serialize(fb)
