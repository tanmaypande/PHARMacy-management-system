from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.supplier import Supplier
from app.repositories.supplier_repository import SupplierRepository
from app.repositories.audit_repository import AuditRepository
from app.core.validators import validate_indian_mobile, validate_email_address
import uuid


class SupplierService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = SupplierRepository(db)
        self.audit = AuditRepository(db)

    def list_suppliers(
        self,
        search: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> List[Dict[str, Any]]:
        suppliers = self.repo.list_suppliers(search=search, pharmacy_id=pharmacy_id)
        return [
            {
                "id": str(s.id),
                "name": s.name,
                "contact_person": s.contact_person,
                "phone": s.phone,
                "email": s.email,
                "address": s.address,
                "gstin": getattr(s, "gstin", None),
                "drug_license_number": getattr(s, "drug_license_number", None),
                "is_active": s.is_active,
                "created_at": s.created_at.isoformat()
            }
            for s in suppliers
        ]

    def create_supplier(
        self,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        name = data.get("name", "").strip()
        if not name:
            raise ValueError("Supplier company name is required.")
        if self.repo.get_by_name(name, pharmacy_id=pharmacy_id):
            raise ValueError(f"Supplier '{name}' already exists.")

        phone_val = validate_indian_mobile(data.get("phone"), required=False, field_label="Mobile number")
        email_val = validate_email_address(data.get("email"), required=False, field_label="Email address")

        supplier = Supplier(
            pharmacy_id=pharmacy_id,
            name=name,
            contact_person=data.get("contact_person"),
            phone=phone_val,
            email=email_val,
            address=data.get("address"),
            gstin=(data.get("gstin") or "").strip() or None,
            drug_license_number=(data.get("drug_license_number") or "").strip() or None,
            is_active=data.get("is_active", True)
        )
        created = self.repo.create(supplier)
        self.audit.log_action(
            actor,
            "CREATE_SUPPLIER",
            "Supplier",
            str(created.id),
            f"Created supplier {created.name}",
            pharmacy_id=pharmacy_id
        )
        return {
            "id": str(created.id),
            "name": created.name,
            "contact_person": created.contact_person,
            "phone": created.phone,
            "email": created.email,
            "address": created.address,
            "gstin": created.gstin,
            "drug_license_number": created.drug_license_number,
            "is_active": created.is_active
        }

    def update_supplier(
        self,
        supplier_id: str,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        s = self.repo.get_by_id(uuid.UUID(supplier_id))
        if not s:
            raise ValueError("Supplier not found.")
        if pharmacy_id is not None and s.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: supplier belongs to a different pharmacy.")

        if "name" in data and data["name"].strip():
            new_name = data["name"].strip()
            existing = self.repo.get_by_name(new_name, pharmacy_id=s.pharmacy_id)
            if existing and existing.id != s.id:
                raise ValueError(f"Supplier '{new_name}' already exists.")
            s.name = new_name

        if "contact_person" in data:
            s.contact_person = data["contact_person"]
        if "phone" in data:
            s.phone = validate_indian_mobile(data.get("phone"), required=False, field_label="Mobile number")
        if "email" in data:
            s.email = validate_email_address(data.get("email"), required=False, field_label="Email address")
        if "address" in data:
            s.address = data["address"]
        if "gstin" in data:
            s.gstin = (data["gstin"] or "").strip() or None
        if "drug_license_number" in data:
            s.drug_license_number = (data["drug_license_number"] or "").strip() or None
        if "is_active" in data:
            s.is_active = bool(data["is_active"])

        updated = self.repo.update(s)
        self.audit.log_action(
            actor,
            "UPDATE_SUPPLIER",
            "Supplier",
            str(updated.id),
            f"Updated supplier {updated.name}",
            pharmacy_id=updated.pharmacy_id
        )
        return {
            "id": str(updated.id),
            "name": updated.name,
            "contact_person": updated.contact_person,
            "phone": updated.phone,
            "email": updated.email,
            "address": updated.address,
            "gstin": updated.gstin,
            "drug_license_number": updated.drug_license_number,
            "is_active": updated.is_active
        }

    def get_supplier_ledger(
        self,
        supplier_id: str,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        from decimal import Decimal
        from app.models.purchase import Purchase
        from app.models.purchase_order import PurchaseOrder

        s = self.repo.get_by_id(uuid.UUID(supplier_id))
        if not s:
            raise ValueError("Supplier not found.")
        if pharmacy_id is not None and s.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: supplier belongs to a different pharmacy.")

        purchases = (
            self.db.query(Purchase)
            .filter(Purchase.supplier_id == s.id)
            .order_by(Purchase.purchase_date.desc())
            .all()
        )
        pos = (
            self.db.query(PurchaseOrder)
            .filter(PurchaseOrder.supplier_id == s.id)
            .order_by(PurchaseOrder.order_date.desc())
            .all()
        )
        from app.models.procurement import SupplierDebitNote
        debit_notes = (
            self.db.query(SupplierDebitNote)
            .filter(SupplierDebitNote.supplier_id == s.id)
            .order_by(SupplierDebitNote.issued_at.desc())
            .all()
        )
        total_billed = sum((p.total_amount for p in purchases), Decimal("0.00"))
        total_paid = sum(((getattr(p, "amount_paid", None) or Decimal("0.00")) for p in purchases), Decimal("0.00"))
        unapplied_dn = sum((Decimal(str(dn.amount or 0)) for dn in debit_notes if dn.status != "Applied"), Decimal("0.00"))
        total_dn = sum((Decimal(str(dn.amount or 0)) for dn in debit_notes), Decimal("0.00"))
        balance_due = max(Decimal("0.00"), total_billed - total_paid - unapplied_dn)

        return {
            "supplier_id": str(s.id),
            "supplier_name": s.name,
            "gstin": getattr(s, "gstin", None),
            "drug_license_number": getattr(s, "drug_license_number", None),
            "total_purchases_count": len(purchases),
            "total_pos_count": len(pos),
            "total_billed": float(total_billed),
            "total_paid": float(total_paid),
            "total_debit_notes": float(total_dn),
            "balance_due": float(balance_due),
            "purchases": [
                {
                    "id": str(p.id),
                    "invoice_number": p.invoice_number,
                    "purchase_date": p.purchase_date.isoformat(),
                    "total_amount": float(p.total_amount),
                    "amount_paid": float(getattr(p, "amount_paid", p.total_amount) or 0),
                    "balance_due": float(max(Decimal("0.00"), p.total_amount - (getattr(p, "amount_paid", Decimal("0.00")) or Decimal("0.00")))),
                    "payment_status": getattr(p, "payment_status", "Paid"),
                    "payment_reference": getattr(p, "payment_reference", None) or "",
                }
                for p in purchases
            ],
            "debit_notes": [
                {
                    "id": str(dn.id),
                    "debit_note_number": dn.debit_note_number,
                    "amount": float(dn.amount),
                    "status": dn.status,
                    "issued_at": dn.issued_at.isoformat(),
                }
                for dn in debit_notes
            ],
            "purchase_orders": [
                {
                    "id": str(po.id),
                    "po_number": po.po_number,
                    "order_date": po.order_date.isoformat(),
                    "status": po.status,
                    "total_amount": float(po.total_amount),
                    "payment_status": getattr(po, "payment_status", "Unpaid"),
                }
                for po in pos
            ],
        }

    def get_supplier_scorecard(
        self,
        supplier_id: str,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        """Calculates real OTIF (On-Time In-Full), delays, short quantities, and quality defect metrics."""
        from datetime import datetime, timezone
        from app.models.purchase_order import PurchaseOrder
        from app.models.procurement import PurchaseReturn

        s = self.repo.get_by_id(uuid.UUID(supplier_id))
        if not s:
            raise ValueError("Supplier not found.")
        if pharmacy_id is not None and s.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: supplier belongs to a different pharmacy.")

        pos = self.db.query(PurchaseOrder).filter(PurchaseOrder.supplier_id == s.id).all()
        returns = self.db.query(PurchaseReturn).filter(PurchaseReturn.supplier_id == s.id).all()

        received_pos = [po for po in pos if po.status == "Received"]
        on_time_cnt = 0
        in_full_cnt = 0
        otif_cnt = 0
        delay_days_list = []
        short_qty_units = 0
        total_ordered_units = 0

        for po in received_pos:
            ordered = sum(int(it.quantity_ordered or 0) for it in (po.items or []))
            received = sum(int(it.quantity_received or 0) for it in (po.items or []))
            total_ordered_units += ordered
            short = max(0, ordered - received)
            short_qty_units += short
            is_in_full = received >= ordered if ordered > 0 else True

            actual_dt = getattr(po, "actual_received_date", None)
            exp_dt = po.expected_delivery_date
            if exp_dt and actual_dt:
                delay = max(0, (actual_dt.date() - exp_dt.date()).days)
                delay_days_list.append(delay)
                is_on_time = actual_dt.date() <= exp_dt.date()
            else:
                delay_days_list.append(0)
                is_on_time = True

            if is_on_time:
                on_time_cnt += 1
            if is_in_full:
                in_full_cnt += 1
            if is_on_time and is_in_full:
                otif_cnt += 1

        n_rec = len(received_pos)
        on_time_pct = round((on_time_cnt / n_rec) * 100.0, 1) if n_rec else 0.0
        in_full_pct = round((in_full_cnt / n_rec) * 100.0, 1) if n_rec else 0.0
        otif_pct = round((otif_cnt / n_rec) * 100.0, 1) if n_rec else 0.0
        avg_delay = round(sum(delay_days_list) / len(delay_days_list), 2) if delay_days_list else 0.0

        defect_units = sum(int(it.quantity or 0) for pr in returns for it in (pr.items or []))
        defect_value = round(sum(float(pr.total_return_amount or 0) for pr in returns), 2)
        if total_ordered_units > 0:
            quality_pct = round(max(0.0, (1.0 - min(1.0, defect_units / total_ordered_units)) * 100.0), 1)
        else:
            quality_pct = 100.0 if not returns else 0.0

        if n_rec == 0:
            grade = "N/A"
        else:
            composite = (otif_pct * 0.7) + (quality_pct * 0.3)
            grade = "A" if composite >= 90 else ("B" if composite >= 75 else ("C" if composite >= 60 else "D"))

        return {
            "supplier_id": str(s.id),
            "supplier_name": s.name,
            "total_orders": len(pos),
            "received_orders": n_rec,
            "rejected_orders": sum(1 for po in pos if po.status == "Rejected"),
            "on_time_orders": on_time_cnt,
            "in_full_orders": in_full_cnt,
            "otif_orders": otif_cnt,
            "on_time_rate_pct": on_time_pct,
            "in_full_rate_pct": in_full_pct,
            "otif_score_pct": otif_pct,
            "avg_delay_days": avg_delay,
            "short_quantity_units": short_qty_units,
            "quality_returns_count": len(returns),
            "quality_returned_units": defect_units,
            "quality_defect_value": defect_value,
            "quality_score_pct": quality_pct,
            "overall_grade": grade,
        }

    def delete_supplier(
        self,
        supplier_id: str,
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> None:
        s = self.repo.get_by_id(uuid.UUID(supplier_id))
        if not s:
            raise ValueError("Supplier not found.")
        if pharmacy_id is not None and s.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: supplier belongs to a different pharmacy.")

        from app.models.batch import MedicineBatch
        from app.models.purchase import Purchase
        from sqlalchemy import select

        has_batches = self.db.scalar(select(MedicineBatch.id).where(MedicineBatch.supplier_id == s.id).limit(1))
        has_purchases = self.db.scalar(select(Purchase.id).where(Purchase.supplier_id == s.id).limit(1))

        if has_batches or has_purchases:
            s.is_active = False
            self.repo.update(s)
            self.audit.log_action(
                actor,
                "DEACTIVATE_SUPPLIER",
                "Supplier",
                str(s.id),
                f"Deactivated supplier {s.name} (has purchase/inventory history)",
                pharmacy_id=s.pharmacy_id
            )
            return

        p_id = s.pharmacy_id
        name = s.name
        self.repo.delete(s)
        self.audit.log_action(actor, "DELETE_SUPPLIER", "Supplier", supplier_id, f"Deleted supplier {name}", pharmacy_id=p_id)
