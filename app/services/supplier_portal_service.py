import uuid
from typing import Dict, Any, List, Optional
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.purchase_order import PurchaseOrder
from app.models.purchase import Purchase
from app.models.batch import MedicineBatch


class SupplierPortalService:
    def __init__(self, db: Session):
        self.db = db

    def get_dashboard_metrics(self, supplier_id: Optional[str] = None) -> Dict[str, Any]:
        s_id = uuid.UUID(str(supplier_id)) if supplier_id else None
        if not s_id:
            return {
                "assigned_orders": 0,
                "pending_confirmation": 0,
                "completed_orders": 0,
                "total_business_value": 0.0
            }

        total_orders = self.db.query(PurchaseOrder).filter(PurchaseOrder.supplier_id == s_id).count()
        pending = self.db.query(PurchaseOrder).filter(PurchaseOrder.supplier_id == s_id, PurchaseOrder.status == "Pending").count()
        received = self.db.query(PurchaseOrder).filter(PurchaseOrder.supplier_id == s_id, PurchaseOrder.status == "Received").count()

        tot_val = (
            self.db.query(func.coalesce(func.sum(PurchaseOrder.total_amount), Decimal("0.00")))
            .filter(PurchaseOrder.supplier_id == s_id)
            .scalar() or Decimal("0.00")
        )

        return {
            "assigned_orders": total_orders,
            "pending_confirmation": pending,
            "completed_orders": received,
            "total_business_value": float(tot_val)
        }

    def list_orders(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        s_id = uuid.UUID(str(supplier_id)) if supplier_id else None
        if not s_id:
            return []

        orders = (
            self.db.query(PurchaseOrder)
            .filter(PurchaseOrder.supplier_id == s_id)
            .order_by(PurchaseOrder.order_date.desc())
            .all()
        )
        return [
            {
                "id": str(o.id),
                "po_number": o.po_number,
                "order_date": o.order_date.strftime("%Y-%m-%d"),
                "status": o.status,
                "total_amount": float(o.total_amount),
                "items_count": len(o.items),
                "notes": o.notes or "",
                "supplier_notes": o.supplier_quotation_notes or ""
            }
            for o in orders
        ]

    def get_supplied_catalog(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        s_id = uuid.UUID(str(supplier_id)) if supplier_id else None
        if not s_id:
            return []

        batches = (
            self.db.query(MedicineBatch)
            .filter(MedicineBatch.supplier_id == s_id)
            .all()
        )
        result = []
        for b in batches:
            med = b.medicine
            result.append({
                "batch_id": str(b.id),
                "medicine_name": med.name if med else "Unknown Drug",
                "batch_number": b.batch_number,
                "cost_price": float(b.cost_price),
                "current_stock": b.current_stock,
                "expiry_date": b.expiry_date.strftime("%Y-%m-%d")
            })
        return result

    def get_payment_ledger(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        s_id = uuid.UUID(str(supplier_id)) if supplier_id else None
        if not s_id:
            return []

        from decimal import Decimal
        from app.models.procurement import SupplierDebitNote
        purchases = (
            self.db.query(Purchase)
            .filter(Purchase.supplier_id == s_id)
            .order_by(Purchase.purchase_date.desc())
            .all()
        )
        debit_notes = (
            self.db.query(SupplierDebitNote)
            .filter(SupplierDebitNote.supplier_id == s_id)
            .order_by(SupplierDebitNote.issued_at.desc())
            .all()
        )
        dn_by_purchase: Dict[str, Decimal] = {}
        for dn in debit_notes:
            if dn.purchase_id:
                k = str(dn.purchase_id)
                dn_by_purchase[k] = dn_by_purchase.get(k, Decimal("0.00")) + Decimal(str(dn.amount or 0))

        rows = []
        for p in purchases:
            tot = Decimal(str(p.total_amount or 0))
            paid = Decimal(str(getattr(p, "amount_paid", 0) or 0))
            due = max(Decimal("0.00"), tot - paid)
            actual_status = getattr(p, "payment_status", None) or (
                "Paid" if due == Decimal("0.00") else ("Partial" if paid > Decimal("0.00") else "Unpaid")
            )
            rows.append({
                "id": str(p.id),
                "invoice_number": p.invoice_number,
                "purchase_date": p.purchase_date.strftime("%Y-%m-%d"),
                "total_amount": float(tot),
                "amount_paid": float(paid),
                "balance_due": float(due),
                "debit_note_credit": float(dn_by_purchase.get(str(p.id), Decimal("0.00"))),
                "payment_reference": getattr(p, "payment_reference", None) or "",
                "payment_status": actual_status,
            })
        return rows
