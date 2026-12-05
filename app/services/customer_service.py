from datetime import date, datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session, joinedload
from app.models.customer import Customer
from app.repositories.customer_repository import CustomerRepository
from app.repositories.audit_repository import AuditRepository
from app.core.validators import validate_indian_mobile, validate_email_address
import uuid


class CustomerService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = CustomerRepository(db)
        self.audit = AuditRepository(db)

    @staticmethod
    def _parse_dob(raw_dob: Any) -> Optional[date]:
        if not raw_dob:
            return None
        if isinstance(raw_dob, date):
            return raw_dob
        try:
            return date.fromisoformat(str(raw_dob).strip()[:10])
        except ValueError:
            raise ValueError("Invalid date_of_birth format. Use YYYY-MM-DD.")

    @staticmethod
    def _compute_age(dob: Optional[date], explicit_age: Optional[int]) -> Optional[int]:
        if explicit_age is not None:
            return int(explicit_age)
        if not dob:
            return None
        today = date.today()
        return max(0, today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day)))

    @staticmethod
    def _serialize(
        c: Customer,
        include_clinical: bool = True,
        duplicate_phone_warning: bool = False,
    ) -> Dict[str, Any]:
        code = c.patient_code or f"PAT-{str(c.id).replace('-', '')[:6].upper()}"
        dob = c.date_of_birth
        computed_age = CustomerService._compute_age(dob, c.age)
        data = {
            "id": str(c.id),
            "patient_code": code,
            "name": c.name,
            "phone": c.phone,
            "email": c.email,
            "address": c.address,
            "date_of_birth": dob.isoformat() if (dob and include_clinical) else None,
            "age": computed_age,
            "gender": c.gender,
            "emergency_contact": c.emergency_contact if include_clinical else None,
            "medical_history": c.medical_history if include_clinical else None,
            "allergies": c.allergies if include_clinical else None,
            "clinical_restricted": not include_clinical,
            "is_active": bool(getattr(c, "is_active", True)),
            "loyalty_points": getattr(c, "loyalty_points", 0) or 0,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        if duplicate_phone_warning:
            data["duplicate_phone_warning"] = True
        return data

    def list_customers(
        self,
        search: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        include_inactive: bool = False,
        include_clinical: bool = True,
    ) -> List[Dict[str, Any]]:
        customers = self.repo.list_customers(
            search=search,
            pharmacy_id=pharmacy_id,
            include_inactive=include_inactive,
        )
        return [self._serialize(c, include_clinical=include_clinical) for c in customers]

    def create_customer(
        self,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None,
        include_clinical: bool = True,
    ) -> Dict[str, Any]:
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Customer / Patient name is required.")

        dob = self._parse_dob(data.get("date_of_birth"))
        age = self._compute_age(dob, data.get("age"))
        patient_code = (data.get("patient_code") or "").strip() or f"PAT-{date.today().year}-{uuid.uuid4().hex[:4].upper()}"
        phone_val = validate_indian_mobile(data.get("phone"), required=False, field_label="Mobile number")
        email_val = validate_email_address(data.get("email"), required=False, field_label="Email address")
        dup_warn = False
        if phone_val:
            dup_warn = self.repo.get_by_phone(phone_val, pharmacy_id=pharmacy_id) is not None

        customer = Customer(
            pharmacy_id=pharmacy_id,
            patient_code=patient_code,
            name=name,
            phone=phone_val,
            email=email_val,
            address=data.get("address"),
            date_of_birth=dob if include_clinical else None,
            age=age,
            gender=data.get("gender"),
            emergency_contact=data.get("emergency_contact") if include_clinical else None,
            medical_history=data.get("medical_history") if include_clinical else None,
            allergies=data.get("allergies") if include_clinical else None,
            is_active=data.get("is_active", True) if data.get("is_active") is not None else True,
        )
        created = self.repo.create(customer)
        self.audit.log_action(
            actor,
            "CREATE_CUSTOMER",
            "Customer",
            str(created.id),
            f"Enrolled patient {created.name} ({created.patient_code})",
            pharmacy_id=pharmacy_id
        )
        return self._serialize(created, include_clinical=include_clinical, duplicate_phone_warning=dup_warn)

    def update_customer(
        self,
        customer_id: str,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        c = self.repo.get_by_id(uuid.UUID(customer_id))
        if not c:
            raise ValueError("Customer not found.")
        if pharmacy_id is not None and c.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to a different pharmacy.")

        if "name" in data and data["name"] and data["name"].strip():
            c.name = data["name"].strip()
        if "phone" in data and data["phone"] is not None:
            c.phone = validate_indian_mobile(data["phone"], required=False, field_label="Mobile number")
        if "email" in data and data["email"] is not None:
            c.email = validate_email_address(data["email"], required=False, field_label="Email address")
        for field in ("address", "gender", "emergency_contact", "medical_history", "allergies"):
            if field in data and data[field] is not None:
                setattr(c, field, data[field])
        if "date_of_birth" in data and data["date_of_birth"] is not None:
            c.date_of_birth = self._parse_dob(data["date_of_birth"])
        if "age" in data and data["age"] is not None:
            c.age = int(data["age"])
        elif c.date_of_birth and c.age is None:
            c.age = self._compute_age(c.date_of_birth, None)
        if "is_active" in data and data["is_active"] is not None:
            c.is_active = bool(data["is_active"])

        updated = self.repo.update(c)
        self.audit.log_action(
            actor,
            "UPDATE_CUSTOMER",
            "Customer",
            str(updated.id),
            f"Updated patient {updated.name}",
            pharmacy_id=updated.pharmacy_id
        )
        return self._serialize(updated)

    def archive_customer(
        self,
        customer_id: str,
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        c = self.repo.get_by_id(uuid.UUID(customer_id))
        if not c:
            raise ValueError("Customer not found.")
        if pharmacy_id is not None and c.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to a different pharmacy.")
        c.is_active = False
        updated = self.repo.update(c)
        self.audit.log_action(
            actor,
            "ARCHIVE_CUSTOMER",
            "Customer",
            str(updated.id),
            f"Archived patient record {updated.name}",
            pharmacy_id=updated.pharmacy_id,
        )
        return self._serialize(updated)

    def get_patient_profile(
        self,
        customer_id: str,
        pharmacy_id: Optional[uuid.UUID] = None,
        include_clinical: bool = True,
    ) -> Dict[str, Any]:
        c = self.repo.get_by_id(uuid.UUID(customer_id))
        if not c:
            raise ValueError("Patient record not found.")
        if pharmacy_id is not None and c.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: patient belongs to a different pharmacy.")

        from app.models.sale import Sale
        from app.models.prescription import Prescription

        sales_q = (
            self.db.query(Sale)
            .options(joinedload(Sale.items))
            .filter(Sale.customer_id == c.id)
        )
        if pharmacy_id is not None:
            sales_q = sales_q.filter(Sale.pharmacy_id == pharmacy_id)
        sales = sales_q.order_by(Sale.created_at.desc()).all()

        rx_q = self.db.query(Prescription).filter(Prescription.customer_id == c.id)
        if pharmacy_id is not None:
            rx_q = rx_q.filter(Prescription.pharmacy_id == pharmacy_id)
        rxs = rx_q.order_by(Prescription.prescription_date.desc()).all()

        invoices: List[Dict[str, Any]] = []
        medicine_records: List[Dict[str, Any]] = []
        total_spent = 0.0
        total_paid = 0.0
        outstanding_balance = 0.0

        for s in sales:
            status_val = s.payment_status or "Paid"
            tot = float(s.total_amount or 0)
            paid = float(getattr(s, "amount_paid", tot) or 0)
            due = float(getattr(s, "balance_due", 0) or 0)
            if status_val.lower() != "refunded":
                total_spent += tot
                total_paid += paid
                outstanding_balance += due

            s_items = []
            for it in s.items:
                rec = {
                    "date": s.created_at.isoformat(),
                    "invoice_number": s.invoice_number,
                    "medicine_name": it.medicine_name,
                    "medicine_code": it.medicine_code,
                    "batch_number": it.batch_number,
                    "quantity": int(it.quantity),
                    "unit_price": float(it.unit_price or 0),
                    "subtotal": float(it.subtotal or 0),
                }
                s_items.append(rec)
                medicine_records.append(rec)

            invoices.append({
                "id": str(s.id),
                "invoice_number": s.invoice_number,
                "created_at": s.created_at.isoformat(),
                "payment_method": s.payment_method,
                "payment_status": status_val,
                "subtotal": float(s.subtotal or 0),
                "discount_amount": float(s.discount_amount or 0),
                "tax_amount": float(s.tax_amount or 0),
                "total_amount": tot,
                "amount_paid": paid,
                "balance_due": due,
                "cashier_name": s.cashier_name,
                "items_count": len(s_items),
                "items": s_items,
            })

        prescriptions = (
            [
                {
                    "id": str(r.id),
                    "prescription_number": r.prescription_number or f"RX-{str(r.id)[:6].upper()}",
                    "doctor_name": r.doctor_name,
                    "doctor_license": r.doctor_license or "—",
                    "prescription_date": r.prescription_date.isoformat() if r.prescription_date else "",
                    "diagnosis": r.diagnosis or "—",
                    "status": r.status or "Pending",
                    "notes": r.notes or "",
                }
                for r in rxs
            ]
            if include_clinical
            else []
        )

        return {
            "patient": self._serialize(c, include_clinical=include_clinical),
            "clinical_restricted": not include_clinical,
            "summary": {
                "total_visits": len(sales),
                "total_spent": round(total_spent, 2),
                "total_paid": round(total_paid, 2),
                "outstanding_balance": round(outstanding_balance, 2),
                "prescriptions_count": len(prescriptions) if include_clinical else 0,
                "last_visit": sales[0].created_at.isoformat() if sales else None,
            },
            "invoices": invoices,
            "medicine_records": medicine_records,
            "prescriptions": prescriptions,
        }

    def delete_customer(
        self,
        customer_id: str,
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> None:
        c = self.repo.get_by_id(uuid.UUID(customer_id))
        if not c:
            raise ValueError("Customer not found.")
        if pharmacy_id is not None and c.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to a different pharmacy.")

        from app.models.sale import Sale
        from app.models.prescription import Prescription
        from sqlalchemy import select

        has_sales = self.db.scalar(select(Sale.id).where(Sale.customer_id == c.id).limit(1))
        has_rx = self.db.scalar(select(Prescription.id).where(Prescription.customer_id == c.id).limit(1))

        if has_sales:
            raise ValueError(f"Cannot delete patient '{c.name}' because billing invoices exist in audit records.")

        if has_rx:
            self.db.query(Prescription).filter(Prescription.customer_id == c.id).delete()

        p_id = c.pharmacy_id
        name = c.name
        self.repo.delete(c)
        self.audit.log_action(actor, "DELETE_CUSTOMER", "Customer", customer_id, f"Deleted patient {name}", pharmacy_id=p_id)
