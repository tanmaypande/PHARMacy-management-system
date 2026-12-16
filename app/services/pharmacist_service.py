import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta, date
from sqlalchemy.orm import Session
from app.models.prescription import Prescription
from app.models.customer import Customer
from app.models.medicine import Medicine
from app.models.batch import MedicineBatch
from app.models.sale import Sale
from app.repositories.audit_repository import AuditRepository
from app.services.clinical_service import ClinicalSafetyService


class PharmacistService:
    def __init__(self, db: Session):
        self.db = db
        self.audit_repo = AuditRepository(db)

    def get_dashboard_metrics(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today = date.today()
        soon_thresh = today + timedelta(days=30)

        rx_q = self.db.query(Prescription)
        if p_id:
            rx_q = rx_q.filter(Prescription.pharmacy_id == p_id)

        today_prescriptions = rx_q.filter(Prescription.created_at >= today_start).count()
        pending = rx_q.filter(Prescription.status == "Pending").count()
        verified = rx_q.filter(Prescription.status == "Verified").count()
        dispensed = rx_q.filter(Prescription.status == "Dispensed").count()
        dispensed_today = rx_q.filter(Prescription.status == "Dispensed", Prescription.updated_at >= today_start).count() if hasattr(Prescription, "updated_at") else rx_q.filter(Prescription.status == "Dispensed", Prescription.created_at >= today_start).count()
        rejected = rx_q.filter(Prescription.status == "Rejected").count()

        batch_q = self.db.query(MedicineBatch).filter(
            MedicineBatch.is_active == True,
            MedicineBatch.expiry_date <= soon_thresh,
            MedicineBatch.quantity > 0
        )
        if p_id:
            batch_q = batch_q.filter(MedicineBatch.pharmacy_id == p_id)
        exp_soon_rows = batch_q.order_by(MedicineBatch.expiry_date.asc()).limit(10).all()
        exp_soon = batch_q.count()
        near_expiry_list = [
            {
                "medicine_name": b.medicine.name if b.medicine else "Unknown",
                "batch_number": b.batch_number,
                "expiry_date": b.expiry_date.strftime("%Y-%m-%d"),
                "quantity": int(b.quantity or 0),
            }
            for b in exp_soon_rows
        ]

        med_q = self.db.query(Medicine).filter(Medicine.is_active == True)
        if p_id:
            med_q = med_q.filter(Medicine.pharmacy_id == p_id)
        low_stock_alerts = 0
        medicine_availability = []
        for m in med_q.all():
            stock = sum(b.quantity for b in m.batches if b.is_active and b.expiry_date >= today)
            if stock <= m.reorder_level:
                low_stock_alerts += 1
            medicine_availability.append({
                "name": m.name,
                "medicine_code": m.medicine_code,
                "generic_name": m.generic_name or "—",
                "stock": int(stock),
                "reorder_level": int(m.reorder_level or 0),
                "status": "Out of Stock" if stock <= 0 else ("Low Stock" if stock <= m.reorder_level else "Available"),
            })

        recent_dispensing = [
            {
                "rx_number": rx.prescription_number or f"RX-{str(rx.id)[:8].upper()}",
                "patient_name": rx.customer.name if rx.customer else "Walk-in Patient",
                "doctor_name": rx.doctor_name,
                "verified_by": getattr(rx, "verified_by", "") or "Pharmacist",
                "status": rx.status,
                "created_at": rx.created_at.strftime("%Y-%m-%d %H:%M"),
            }
            for rx in rx_q.filter(Prescription.status.in_(["Verified", "Dispensed"])).order_by(Prescription.created_at.desc()).limit(8).all()
        ]

        sale_q = self.db.query(Sale)
        if p_id:
            sale_q = sale_q.filter(Sale.pharmacy_id == p_id)
        recent_sales_objs = sale_q.order_by(Sale.created_at.desc()).limit(8).all()
        recent_sales = [
            {
                "invoice_number": s.invoice_number,
                "customer_name": s.customer_name,
                "total_amount": float(s.total_amount),
                "payment_status": s.payment_status,
                "created_at": s.created_at.strftime("%Y-%m-%d %H:%M")
            }
            for s in recent_sales_objs
        ]

        return {
            "today_prescriptions": today_prescriptions,
            "pending_prescriptions": pending,
            "verified_prescriptions": verified,
            "dispensed_prescriptions": dispensed,
            "dispensed_today": dispensed_today,
            "rejected_prescriptions": rejected,
            "near_expiry_batches": exp_soon,
            "near_expiry_list": near_expiry_list,
            "low_stock_alerts": low_stock_alerts,
            "recent_dispensing": recent_dispensing,
            "medicine_availability": medicine_availability[:50],
            "recent_sales": recent_sales
        }

    def list_prescriptions(self, pharmacy_id: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        query = self.db.query(Prescription)
        if p_id:
            query = query.filter(Prescription.pharmacy_id == p_id)
        if status and status != "All":
            query = query.filter(Prescription.status == status)

        prescriptions = query.order_by(Prescription.created_at.desc()).all()
        today = date.today()
        result = []
        for rx in prescriptions:
            patient_name = rx.customer.name if rx.customer else "Unknown Patient"
            exp_dt = getattr(rx, "expiry_date", None) or (rx.prescription_date + timedelta(days=180))
            med_n = getattr(rx, "medicine_name", None)
            dos = getattr(rx, "dosage_instructions", None)
            result.append({
                "id": str(rx.id),
                "rx_number": rx.prescription_number or f"RX-{str(rx.id)[:8].upper()}",
                "patient_name": patient_name,
                "customer_id": str(rx.customer_id) if rx.customer_id else "",
                "doctor_name": rx.doctor_name,
                "doctor_registration": rx.doctor_registration or "",
                "medicine_name": med_n or "",
                "strength": getattr(rx, "strength", None) or "",
                "dosage_instructions": dos or "",
                "frequency": getattr(rx, "frequency", None) or "",
                "duration": getattr(rx, "duration", None) or "",
                "quantity_prescribed": getattr(rx, "quantity_prescribed", None),
                "expiry_date": exp_dt.strftime("%Y-%m-%d"),
                "is_expired": exp_dt < today,
                "is_incomplete": not bool(med_n and dos),
                "status": rx.status or "Pending",
                "notes": rx.notes or "",
                "dispensing_notes": getattr(rx, "dispensing_notes", "") or "",
                "verified_by": getattr(rx, "verified_by", "") or "",
                "created_at": rx.created_at.strftime("%Y-%m-%d %H:%M")
            })
        return result

    def run_clinical_check_for_rx(
        self,
        prescription_id: str,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        rx = self.db.query(Prescription).filter(Prescription.id == uuid.UUID(prescription_id)).first()
        if not rx:
            raise ValueError("Prescription not found.")
        if pharmacy_id is not None and rx.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: prescription belongs to a different pharmacy.")
        matched_meds: List[Medicine] = []
        extra_names: List[str] = []
        if getattr(rx, "medicine_name", None):
            med_q = self.db.query(Medicine).filter(Medicine.pharmacy_id == rx.pharmacy_id)
            m_hit = med_q.filter(Medicine.name.ilike(f"%{rx.medicine_name.strip()}%")).all()
            if m_hit:
                matched_meds.extend(m_hit)
            else:
                extra_names.append(rx.medicine_name)
        clinical = ClinicalSafetyService(self.db)
        return clinical.evaluate_clinical_safety(
            pharmacy_id=rx.pharmacy_id,
            customer_id=rx.customer_id,
            medicines=matched_meds,
            extra_medicine_names=extra_names,
            prescription=rx,
        )

    def verify_prescription(
        self,
        prescription_id: str,
        dispensing_notes: str,
        pharmacist_username: str = "pharmacist",
        pharmacy_id: Optional[uuid.UUID] = None,
        override_clinical: bool = False,
        override_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        rx = self.db.query(Prescription).filter(Prescription.id == uuid.UUID(prescription_id)).first()
        if not rx:
            raise ValueError("Prescription not found.")
        if pharmacy_id is not None and rx.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: prescription belongs to a different pharmacy.")

        exp_dt = getattr(rx, "expiry_date", None) or (rx.prescription_date + timedelta(days=180))
        if exp_dt < date.today():
            raise ValueError(f"Clinical block: Prescription {rx.prescription_number} expired on {exp_dt}.")
        if rx.status == "Dispensed":
            raise ValueError(f"Prescription {rx.prescription_number} has already been dispensed.")

        # Automated Clinical Decision Support screening before verification approval
        safety = self.run_clinical_check_for_rx(prescription_id, pharmacy_id=rx.pharmacy_id)
        clinical = ClinicalSafetyService(self.db)
        if safety.get("contraindicated_hard_stop"):
            ddi_msgs = "; ".join(f"{d['ingredient_pair']} ({d['severity']})" for d in safety["ddi_alerts"])
            clinical.record_safety_event(
                pharmacy_id=rx.pharmacy_id,
                check_context="rx_verify",
                alert_type="DDI",
                severity="Contraindicated",
                summary=f"Rx {rx.prescription_number} blocked due to contraindicated DDI: {ddi_msgs}",
                action_taken="BLOCKED",
                actor_username=pharmacist_username,
                customer_id=rx.customer_id,
                prescription_id=rx.id,
                details=safety,
                commit=True,
            )
            raise ValueError(f"CLINICAL CONTRAINDICATION BLOCK: {ddi_msgs}")

        if safety.get("requires_pharmacist_override"):
            alerts_txt = "; ".join(
                [a["message"] for a in safety.get("allergy_alerts", [])]
                + [f"{d['ingredient_pair']} ({d['severity']}: {d['clinical_effect']})" for d in safety.get("ddi_alerts", [])]
            )
            if not override_clinical:
                clinical.record_safety_event(
                    pharmacy_id=rx.pharmacy_id,
                    check_context="rx_verify",
                    alert_type="ALLERGY" if safety.get("allergy_alerts") else "DDI",
                    severity="Critical",
                    summary=f"Rx {rx.prescription_number} flagged clinical warning: {alerts_txt}",
                    action_taken="BLOCKED",
                    actor_username=pharmacist_username,
                    customer_id=rx.customer_id,
                    prescription_id=rx.id,
                    details=safety,
                    commit=True,
                )
                raise ValueError(
                    f"CLINICAL SAFETY ALERT (Override Confirmation Required): {alerts_txt}"
                )
            clean_reason = (override_reason or "").strip()
            if len(clean_reason) < 5:
                raise ValueError("A detailed clinical override reason (min 5 characters) is mandatory.")
            clinical.record_safety_event(
                pharmacy_id=rx.pharmacy_id,
                check_context="rx_verify",
                alert_type="ALLERGY" if safety.get("allergy_alerts") else "DDI",
                severity="Critical",
                summary=f"Pharmacist overrode alert on Rx {rx.prescription_number}: {alerts_txt}",
                action_taken="OVERRIDDEN",
                actor_username=pharmacist_username,
                authorizing_pharmacist=pharmacist_username,
                override_reason=clean_reason,
                customer_id=rx.customer_id,
                prescription_id=rx.id,
                details=safety,
                commit=False,
            )
        elif safety.get("lasa_warnings"):
            clinical.record_safety_event(
                pharmacy_id=rx.pharmacy_id,
                check_context="rx_verify",
                alert_type="LASA",
                severity="Moderate",
                summary="; ".join(w["message"] for w in safety["lasa_warnings"]),
                action_taken="WARNED",
                actor_username=pharmacist_username,
                customer_id=rx.customer_id,
                prescription_id=rx.id,
                details=safety,
                commit=False,
            )

        rx.status = "Verified"
        rx.verified_by = pharmacist_username
        notes_final = dispensing_notes.strip()
        if override_clinical and override_reason:
            notes_final = f"{notes_final} [CLINICAL OVERRIDE by {pharmacist_username}: {override_reason.strip()}]"
        rx.dispensing_notes = notes_final
        rx.verified_at = datetime.now(timezone.utc)
        if rx.pharmacy_id:
            from app.services.notification_service import NotificationService
            NotificationService(self.db).emit(
                pharmacy_id=rx.pharmacy_id,
                recipient_role="customer",
                category="prescription",
                severity="success",
                entity_type="Prescription",
                entity_id=str(rx.id),
                title=f"Prescription Verified: {rx.prescription_number}",
                message=f"Dr. {rx.doctor_name}'s prescription {rx.prescription_number} is verified and ready for dispensing.",
                dedupe_unread=False,
                auto_commit=False,
            )
        self.db.commit()

        self.audit_repo.log_action(
            pharmacist_username,
            "VERIFY_PRESCRIPTION",
            "Prescription",
            str(rx.id),
            f"Pharmacist verified Rx {rx.prescription_number}. Notes: {notes_final}",
            pharmacy_id=rx.pharmacy_id
        )
        return {
            "id": str(rx.id),
            "rx_number": rx.prescription_number,
            "status": rx.status,
            "verified_by": rx.verified_by,
            "dispensing_notes": rx.dispensing_notes,
            "clinical_safety": safety,
        }

    def reject_prescription(
        self,
        prescription_id: str,
        reason: str,
        pharmacist_username: str = "pharmacist",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        rx = self.db.query(Prescription).filter(Prescription.id == uuid.UUID(prescription_id)).first()
        if not rx:
            raise ValueError("Prescription not found.")
        if pharmacy_id is not None and rx.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: prescription belongs to a different pharmacy.")

        rx.status = "Rejected"
        rx.verified_by = pharmacist_username
        rx.dispensing_notes = f"REJECTED: {reason.strip()}"
        rx.verified_at = datetime.now(timezone.utc)
        if rx.pharmacy_id:
            from app.services.notification_service import NotificationService
            NotificationService(self.db).emit(
                pharmacy_id=rx.pharmacy_id,
                recipient_role="customer",
                category="prescription",
                severity="warning",
                entity_type="Prescription",
                entity_id=str(rx.id),
                title=f"Prescription Rejected: {rx.prescription_number}",
                message=f"Prescription {rx.prescription_number} requires clarification: {reason.strip()}",
                dedupe_unread=False,
                auto_commit=False,
            )
        self.db.commit()

        self.audit_repo.log_action(
            pharmacist_username,
            "REJECT_PRESCRIPTION",
            "Prescription",
            str(rx.id),
            f"Rejected Rx {rx.prescription_number} due to: {reason}",
            pharmacy_id=rx.pharmacy_id
        )
        return {
            "id": str(rx.id),
            "rx_number": rx.prescription_number,
            "status": rx.status,
            "reason": rx.dispensing_notes
        }

    def dispense_prescription(
        self,
        prescription_id: str,
        pharmacist_username: str = "pharmacist",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        rx = self.db.query(Prescription).filter(Prescription.id == uuid.UUID(prescription_id)).first()
        if not rx:
            raise ValueError("Prescription not found.")
        if pharmacy_id is not None and rx.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: prescription belongs to a different pharmacy.")

        if rx.status == "Dispensed":
            raise ValueError(f"Duplicate dispense prevented: Prescription {rx.prescription_number} is already Dispensed.")
        if rx.status != "Verified":
            raise ValueError("Prescription must be verified by a licensed pharmacist before clinical dispensing.")
        exp_dt = getattr(rx, "expiry_date", None) or (rx.prescription_date + timedelta(days=180))
        if exp_dt < date.today():
            raise ValueError(f"Clinical block: Cannot dispense expired prescription {rx.prescription_number} (expired {exp_dt}).")

        rx.status = "Dispensed"
        self.db.commit()

        self.audit_repo.log_action(
            pharmacist_username,
            "DISPENSE_PRESCRIPTION",
            "Prescription",
            str(rx.id),
            f"Prescription {rx.prescription_number} dispensed successfully.",
            pharmacy_id=rx.pharmacy_id
        )
        return {
            "id": str(rx.id),
            "rx_number": rx.prescription_number,
            "status": rx.status
        }

    def get_patient_medication_history(
        self,
        customer_id: str,
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> List[Dict[str, Any]]:
        c_id = uuid.UUID(customer_id)
        cust = self.db.query(Customer).filter(Customer.id == c_id).first()
        if not cust:
            return []
        if pharmacy_id is not None and cust.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: patient belongs to a different pharmacy.")

        sale_q = self.db.query(Sale).filter(Sale.customer_id == c_id)
        if pharmacy_id is not None:
            sale_q = sale_q.filter(Sale.pharmacy_id == pharmacy_id)
        sales = sale_q.order_by(Sale.created_at.desc()).all()

        history = []
        for s in sales:
            for item in s.items:
                med_name = item.medicine.name if item.medicine else "Unknown Medicine"
                batch_no = item.batch.batch_number if item.batch else "N/A"
                history.append({
                    "date": s.created_at.strftime("%Y-%m-%d"),
                    "invoice_number": s.invoice_number,
                    "medicine_name": med_name,
                    "batch_number": batch_no,
                    "quantity": item.quantity,
                    "prescriber": "Doctor Recorded",
                    "payment_status": s.payment_status
                })
        return history
