from typing import List, Dict, Any, Optional
from datetime import datetime, timezone, date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.purchase import Purchase, PurchaseItem
from app.models.batch import MedicineBatch
from app.models.medicine import Medicine
from app.repositories.purchase_repository import PurchaseRepository
from app.repositories.supplier_repository import SupplierRepository
from app.repositories.batch_repository import BatchRepository
from app.repositories.stock_movement_repository import StockMovementRepository
from app.repositories.audit_repository import AuditRepository
import uuid


class PurchaseService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PurchaseRepository(db)
        self.supplier_repo = SupplierRepository(db)
        self.batch_repo = BatchRepository(db)
        self.stock_repo = StockMovementRepository(db)
        self.audit = AuditRepository(db)

    def list_purchases(self, pharmacy_id: Optional[uuid.UUID] = None) -> List[Dict[str, Any]]:
        purchases = self.repo.list_purchases(pharmacy_id=pharmacy_id)
        return [
            {
                "id": str(p.id),
                "invoice_number": p.invoice_number,
                "supplier_name": p.supplier.name if p.supplier else "Unknown",
                "supplier_id": str(p.supplier_id),
                "purchase_date": p.purchase_date.strftime("%Y-%m-%d %H:%M"),
                "total_amount": float(p.total_amount),
                "payment_status": getattr(p, "payment_status", "Paid"),
                "amount_paid": float(getattr(p, "amount_paid", p.total_amount) or 0),
                "balance_due": float(max(Decimal("0.00"), p.total_amount - (getattr(p, "amount_paid", Decimal("0.00")) or Decimal("0.00")))),
                "payment_reference": getattr(p, "payment_reference", None) or "",
                "status": p.status,
                "items_count": len(p.items)
            }
            for p in purchases
        ]

    def create_purchase(
        self,
        data: Dict[str, Any],
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_role: str = "inventory_manager",
    ) -> Dict[str, Any]:
        supplier_id_str = data.get("supplier_id")
        if not supplier_id_str:
            raise ValueError("Supplier is required.")
        supplier = self.supplier_repo.get_by_id(uuid.UUID(str(supplier_id_str)))
        if not supplier:
            raise ValueError("Invalid supplier ID.")
        if pharmacy_id is not None and supplier.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: supplier belongs to a different pharmacy.")

        resolved_p_id = pharmacy_id or supplier.pharmacy_id
        items_data = data.get("items", [])
        if not items_data:
            raise ValueError("At least one medicine item must be in the purchase invoice.")

        inv_number = (data.get("invoice_number") or "").strip()
        if not inv_number:
            inv_number = f"PO-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        if self.repo.get_by_invoice_number(inv_number, pharmacy_id=resolved_p_id):
            raise ValueError(f"Purchase invoice '{inv_number}' already exists.")

        today = date.today()
        total_amount = Decimal("0.00")
        validated_items: List[Dict[str, Any]] = []

        # Validate ALL lines before mutating any database row (single ACID unit)
        for idx, item in enumerate(items_data, 1):
            med_id = uuid.UUID(str(item["medicine_id"]))
            medicine = self.db.get(Medicine, med_id)
            if not medicine:
                raise ValueError(f"Medicine ID {med_id} not found.")
            if resolved_p_id is not None and medicine.pharmacy_id != resolved_p_id:
                raise PermissionError("Access denied: medicine belongs to a different pharmacy.")

            batch_num = item["batch_number"].strip()
            if not batch_num:
                raise ValueError(f"Line {idx}: Batch number is required.")
            qty = int(item["quantity"])
            cost = Decimal(str(item["unit_cost"]))
            selling = Decimal(str(item.get("selling_price") or (cost * Decimal("1.25"))))
            exp_date_str = item.get("expiry_date")

            if qty <= 0:
                raise ValueError(f"Line {idx}: Quantity for '{medicine.name}' must be greater than 0.")
            if cost < 0 or selling < 0:
                raise ValueError(f"Line {idx}: Unit cost/selling price cannot be negative.")

            if not exp_date_str:
                exp_date = today.replace(year=today.year + 1)
            else:
                exp_date = datetime.strptime(exp_date_str, "%Y-%m-%d").date()

            from app.services.procurement_service import validate_grn_shelf_life
            validate_grn_shelf_life(
                self.db,
                pharmacy_id=resolved_p_id,
                expiry_date=exp_date,
                batch_label=f"Line {idx}: {medicine.name} ({batch_num})",
                actor_role=actor_role,
                actor_username=actor,
                owner_exception_approval=bool(data.get("owner_exception_approval", False)),
                exception_reason=data.get("exception_reason"),
            )

            subtotal = cost * Decimal(qty)
            total_amount += subtotal
            validated_items.append({
                "med_id": med_id,
                "med_name": medicine.name,
                "batch_num": batch_num,
                "qty": qty,
                "cost": cost,
                "selling": selling,
                "exp_date": exp_date,
                "subtotal": subtotal,
            })

        req_pay_status = (data.get("payment_status") or "").strip()
        if data.get("amount_paid") is not None:
            paid_amt = Decimal(str(data["amount_paid"]))
        elif req_pay_status.lower() == "unpaid":
            paid_amt = Decimal("0.00")
        else:
            paid_amt = total_amount

        if paid_amt < Decimal("0.00") or paid_amt > total_amount:
            raise ValueError("Amount paid must be between 0 and purchase invoice total.")
        if paid_amt >= total_amount:
            pay_status = "Paid"
        elif paid_amt > Decimal("0.00"):
            pay_status = "Partial"
        else:
            pay_status = "Unpaid"

        purchase_items = [
            PurchaseItem(
                medicine_id=vi["med_id"],
                batch_number=vi["batch_num"],
                quantity=vi["qty"],
                unit_cost=vi["cost"],
                subtotal=vi["subtotal"],
            )
            for vi in validated_items
        ]
        purchase = Purchase(
            pharmacy_id=resolved_p_id,
            invoice_number=inv_number,
            supplier_id=supplier.id,
            total_amount=total_amount,
            payment_status=pay_status,
            amount_paid=paid_amt,
            status="RECEIVED",
            notes=data.get("notes"),
            items=purchase_items,
        )
        self.db.add(purchase)
        self.db.flush()

        for vi in validated_items:
            existing_batch = self.db.execute(
                select(MedicineBatch)
                .where(
                    MedicineBatch.medicine_id == vi["med_id"],
                    MedicineBatch.batch_number == vi["batch_num"],
                    MedicineBatch.pharmacy_id == resolved_p_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if existing_batch:
                prev_qty = existing_batch.quantity
                existing_batch.quantity += vi["qty"]
                existing_batch.cost_price = vi["cost"]
                existing_batch.selling_price = vi["selling"]
                existing_batch.expiry_date = vi["exp_date"]
                existing_batch.is_active = True
                self.db.add(existing_batch)
                batch = existing_batch
            else:
                prev_qty = 0
                batch = MedicineBatch(
                    pharmacy_id=resolved_p_id,
                    medicine_id=vi["med_id"],
                    supplier_id=supplier.id,
                    batch_number=vi["batch_num"],
                    expiry_date=vi["exp_date"],
                    cost_price=vi["cost"],
                    selling_price=vi["selling"],
                    quantity=vi["qty"],
                    purchase_reference=inv_number,
                    stock_entry_date=today,
                    is_active=True,
                )
                self.db.add(batch)
                self.db.flush()

            self.stock_repo.record_movement(
                batch_id=batch.id,
                movement_type="PURCHASE",
                quantity_change=vi["qty"],
                previous_quantity=prev_qty,
                balance_after=batch.quantity,
                batch_number=batch.batch_number,
                supplier_name=supplier.name,
                reference_number=inv_number,
                reason=f"Direct purchase intake ({inv_number})",
                performed_by=actor,
                pharmacy_id=resolved_p_id,
                auto_commit=False,
            )

        self.db.commit()
        self.db.refresh(purchase)

        self.audit.log_action(
            actor,
            "CREATE_PURCHASE",
            "Purchase",
            str(purchase.id),
            f"Received PO {purchase.invoice_number} total ₹{float(total_amount):.2f} ({pay_status})",
            pharmacy_id=resolved_p_id
        )

        return {
            "id": str(purchase.id),
            "invoice_number": purchase.invoice_number,
            "total_amount": float(purchase.total_amount),
            "payment_status": purchase.payment_status,
            "amount_paid": float(purchase.amount_paid),
            "status": purchase.status
        }

    def record_payment(
        self,
        purchase_id: str,
        payment_amount: float,
        actor: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None,
        payment_reference: Optional[str] = None,
    ) -> Dict[str, Any]:
        purchase = self.db.execute(
            select(Purchase).where(Purchase.id == uuid.UUID(purchase_id)).with_for_update(of=Purchase)
        ).unique().scalar_one_or_none()
        if not purchase:
            raise ValueError("Purchase invoice not found.")
        if pharmacy_id is not None and purchase.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: purchase belongs to a different pharmacy.")

        from app.services.finance_service import validate_utr_reference
        clean_ref = validate_utr_reference(payment_reference, required=False)

        amt = Decimal(str(payment_amount))
        if amt <= Decimal("0.00"):
            raise ValueError("Payment amount must be greater than zero.")
        new_paid = (purchase.amount_paid or Decimal("0.00")) + amt
        if new_paid > purchase.total_amount:
            raise ValueError(
                f"Payment exceeds remaining balance due (₹{float(purchase.total_amount - (purchase.amount_paid or Decimal('0.00'))):.2f})."
            )
        purchase.amount_paid = new_paid
        purchase.payment_status = "Paid" if new_paid >= purchase.total_amount else "Partial"
        if clean_ref:
            purchase.payment_reference = clean_ref
        self.db.add(purchase)
        self.db.commit()

        self.audit.log_action(
            actor,
            "SUPPLIER_PAYMENT",
            "Purchase",
            str(purchase.id),
            f"Recorded supplier payment ₹{float(amt):.2f} against {purchase.invoice_number} -> {purchase.payment_status}" + (f" (UTR: {clean_ref})" if clean_ref else ""),
            pharmacy_id=purchase.pharmacy_id,
        )
        return {
            "id": str(purchase.id),
            "invoice_number": purchase.invoice_number,
            "total_amount": float(purchase.total_amount),
            "amount_paid": float(purchase.amount_paid),
            "balance_due": float(purchase.total_amount - purchase.amount_paid),
            "payment_status": purchase.payment_status,
            "payment_reference": getattr(purchase, "payment_reference", None) or "",
        }
