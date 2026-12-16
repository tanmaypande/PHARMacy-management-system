"""
Inventory Governance, GRN Shelf-Life Compliance, GS1 Barcode Lookup,
Scheduled Cycle Counts, and Purchase Return + Supplier Debit Note Service.
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import normalize_role
from app.core.security import verify_password
from app.models.batch import MedicineBatch
from app.models.medicine import Medicine
from app.models.pharmacy import Notification, StockMovement
from app.models.procurement import (
    CycleCount,
    CycleCountItem,
    PurchaseReturn,
    PurchaseReturnItem,
    SupplierDebitNote,
)
from app.models.purchase import Purchase
from app.models.supplier import Supplier
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.repositories.stock_movement_repository import StockMovementRepository
from app.repositories.store_setting_repository import StoreSettingRepository
from app.utils.barcode_utils import parse_gs1_barcode


PURCHASE_RETURN_REASONS = ("Damaged", "Expired", "Incorrect Stock", "Near-Expiry", "Other")


def verify_supervisor_pin(
    db: Session,
    pharmacy_id: Optional[uuid.UUID],
    supervisor_pin: Optional[str],
) -> bool:
    """
    Validates FEFO / operational Supervisor PIN against pharmacy-scoped `supervisor_pin_hash`
    setting OR an active owner/pharmacist/admin password in the same pharmacy.
    """
    raw_pin = (supervisor_pin or "").strip()
    if not raw_pin:
        return False

    stored_hash = StoreSettingRepository(db).get_value(
        "supervisor_pin_hash",
        pharmacy_id=pharmacy_id,
    )
    if stored_hash and verify_password(raw_pin, stored_hash):
        return True

    q = db.query(User).filter(
        User.is_active == True,
        User.role.in_(["owner", "admin", "pharmacist"]),
    )
    if pharmacy_id is not None:
        q = q.filter(User.pharmacy_id == pharmacy_id)
    for u in q.all():
        if verify_password(raw_pin, u.hashed_password):
            return True
    return False


def get_min_shelf_life_days(db: Session, pharmacy_id: Optional[uuid.UUID]) -> int:
    raw = StoreSettingRepository(db).get_value("min_shelf_life_days", "60", pharmacy_id=pharmacy_id)
    try:
        val = int(str(raw).strip())
        return max(1, val)
    except Exception:
        return 60


def validate_grn_shelf_life(
    db: Session,
    *,
    pharmacy_id: Optional[uuid.UUID],
    expiry_date: date,
    batch_label: str,
    actor_role: str = "inventory_manager",
    actor_username: str = "system",
    owner_exception_approval: bool = False,
    exception_reason: Optional[str] = None,
) -> Optional[str]:
    """
    Enforces configurable minimum shelf-life days (default 60 days) on Goods Receipt Note (GRN).
    Only Pharmacy Owner / Admin / Super Admin may approve a short-dated GRN exception with reason.
    Returns audit note if an authorized exception was granted, else None.
    """
    today = date.today()
    if expiry_date <= today:
        raise ValueError(f"TQM Error Prevention — EXPIRED GRN REJECTED: {batch_label} expiry ({expiry_date}) has already passed and must be strictly in the future.")

    min_days = get_min_shelf_life_days(db, pharmacy_id)
    days_left = (expiry_date - today).days
    if days_left >= min_days:
        return None

    clean_role = normalize_role(actor_role)
    clean_reason = (exception_reason or "").strip()
    if owner_exception_approval and clean_role in ("owner", "admin", "super_admin"):
        if len(clean_reason) < 5:
            raise ValueError(
                f"GRN SHELF-LIFE EXCEPTION DENIED: {batch_label} has {days_left} days remaining (< {min_days} days). Provide an owner exception reason (min 5 chars)."
            )
        AuditRepository(db).log_action(
            actor_username,
            "GRN_SHELF_LIFE_EXCEPTION",
            "MedicineBatch",
            batch_label,
            f"Owner exception approved short-dated GRN ({days_left}d < {min_days}d): {clean_reason}",
            pharmacy_id=pharmacy_id,
        )
        return f"GRN short-shelf-life exception ({days_left}d < {min_days}d) approved by {actor_username}: {clean_reason}"

    raise ValueError(
        f"GRN SHELF-LIFE REJECTED: {batch_label} has only {days_left} days until expiry (< minimum {min_days} days required). "
        "Pharmacy Owner approval with exception reason is required."
    )


def check_and_notify_low_stock(
    db: Session,
    *,
    medicine_id: uuid.UUID,
    pharmacy_id: Optional[uuid.UUID],
    auto_commit: bool = False,
) -> Optional[Notification]:
    """Emits an unread low-stock notification when total non-expired stock falls <= reorder_level."""
    if not pharmacy_id:
        return None
    med = db.get(Medicine, medicine_id)
    if not med or not med.is_active:
        return None
    reorder = int(med.reorder_level or 10)
    today = date.today()
    total_qty = (
        db.query(func.coalesce(func.sum(MedicineBatch.quantity), 0))
        .filter(
            MedicineBatch.medicine_id == med.id,
            MedicineBatch.pharmacy_id == pharmacy_id,
            MedicineBatch.is_active == True,
            MedicineBatch.expiry_date >= today,
        )
        .scalar()
        or 0
    )
    if int(total_qty) > reorder:
        return None

    title = f"Low Stock Alert: {med.name} ({med.medicine_code})"
    existing_unread = (
        db.query(Notification.id)
        .filter(
            Notification.pharmacy_id == pharmacy_id,
            Notification.title == title[:150],
            Notification.is_read == False,
        )
        .first()
    )
    if existing_unread:
        return None

    notif = Notification(
        pharmacy_id=pharmacy_id,
        recipient_role="inventory_manager",
        title=title[:150],
        message=f"Active non-expired stock for {med.name} ({med.medicine_code}) is {int(total_qty)} units (reorder level: {reorder}). Draft a Purchase Order.",
        is_read=False,
    )
    db.add(notif)
    if auto_commit:
        db.commit()
    else:
        db.flush()
    return notif


def scan_barcode_lookup(
    db: Session,
    raw_barcode: str,
    pharmacy_id: Optional[uuid.UUID] = None,
) -> Dict[str, Any]:
    parsed = parse_gs1_barcode(raw_barcode)
    gtin = parsed.get("gtin")
    batch_num = parsed.get("batch_number")
    lookup = parsed.get("lookup_code") or raw_barcode.strip()

    med_q = db.query(Medicine).filter(Medicine.is_active == True)
    if pharmacy_id is not None:
        med_q = med_q.filter(Medicine.pharmacy_id == pharmacy_id)

    matched_med: Optional[Medicine] = None
    matched_batch: Optional[MedicineBatch] = None

    # 1. Try matching batch directly if GS1 provided batch_number or raw matched batch_number
    if batch_num or lookup:
        b_q = db.query(MedicineBatch).filter(MedicineBatch.is_active == True)
        if pharmacy_id is not None:
            b_q = b_q.filter(MedicineBatch.pharmacy_id == pharmacy_id)
        if batch_num:
            matched_batch = b_q.filter(func.upper(MedicineBatch.batch_number) == batch_num.upper()).first()
        if not matched_batch and parsed.get("format") == "PLAIN":
            matched_batch = b_q.filter(func.upper(MedicineBatch.batch_number) == lookup.upper()).first()
        if matched_batch:
            matched_med = db.get(Medicine, matched_batch.medicine_id)

    # 2. Match medicine by medicine_code / name / trailing GTIN digits
    if not matched_med:
        candidates = []
        if gtin:
            candidates.extend([gtin, gtin.lstrip("0"), gtin[-8:], gtin[-6:]])
        candidates.append(lookup)
        for code_try in candidates:
            if not code_try:
                continue
            matched_med = med_q.filter(func.lower(Medicine.medicine_code) == code_try.lower()).first()
            if matched_med:
                break
        if not matched_med and parsed.get("format") == "PLAIN":
            matched_med = med_q.filter(Medicine.name.ilike(f"%{lookup}%")).first()

    # 3. If medicine matched without specific batch yet, recommend earliest valid FEFO batch
    if matched_med and not matched_batch:
        matched_batch = (
            db.query(MedicineBatch)
            .filter(
                MedicineBatch.medicine_id == matched_med.id,
                MedicineBatch.is_active == True,
                MedicineBatch.quantity > 0,
                MedicineBatch.expiry_date >= date.today(),
            )
            .order_by(MedicineBatch.expiry_date.asc())
            .first()
        )

    return {
        "parsed": parsed,
        "matched": bool(matched_med or matched_batch),
        "medicine": {
            "id": str(matched_med.id),
            "medicine_code": matched_med.medicine_code,
            "name": matched_med.name,
            "generic_name": matched_med.generic_name,
            "strength": matched_med.strength,
            "mrp": float(matched_med.mrp or 0),
            "gst_rate": float(matched_med.gst_rate or 0),
            "prescription_required": bool(matched_med.prescription_required),
        } if matched_med else None,
        "batch": {
            "id": str(matched_batch.id),
            "batch_number": matched_batch.batch_number,
            "expiry_date": matched_batch.expiry_date.isoformat(),
            "quantity": int(matched_batch.quantity),
            "selling_price": float(matched_batch.selling_price),
            "cost_price": float(matched_batch.cost_price),
        } if matched_batch else None,
    }


class CycleCountService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)
        self.stock_repo = StockMovementRepository(db)

    @staticmethod
    def _serialize(cc: CycleCount) -> Dict[str, Any]:
        items = [
            {
                "id": str(it.id),
                "batch_id": str(it.batch_id),
                "medicine_id": str(it.medicine_id),
                "medicine_name": it.medicine_name,
                "batch_number": it.batch_number,
                "system_quantity": int(it.system_quantity),
                "counted_quantity": int(it.counted_quantity) if it.counted_quantity is not None else None,
                "variance": int(it.variance),
                "variance_reason": it.variance_reason or "",
                "reconciled": bool(it.reconciled),
            }
            for it in (cc.items or [])
        ]
        total_abs_var = sum(abs(it["variance"]) for it in items)
        return {
            "id": str(cc.id),
            "pharmacy_id": str(cc.pharmacy_id),
            "count_number": cc.count_number,
            "scheduled_date": cc.scheduled_date.isoformat() if cc.scheduled_date else "",
            "status": cc.status,
            "notes": cc.notes or "",
            "created_by": cc.created_by,
            "completed_by": cc.completed_by or "",
            "completed_at": cc.completed_at.isoformat() if cc.completed_at else None,
            "items_count": len(items),
            "total_absolute_variance": total_abs_var,
            "items": items,
        }

    def list_cycle_counts(self, pharmacy_id: Optional[uuid.UUID] = None) -> List[Dict[str, Any]]:
        q = self.db.query(CycleCount)
        if pharmacy_id is not None:
            q = q.filter(CycleCount.pharmacy_id == pharmacy_id)
        rows = q.order_by(CycleCount.created_at.desc()).limit(100).all()
        return [self._serialize(c) for c in rows]

    def create_cycle_count(
        self,
        *,
        pharmacy_id: uuid.UUID,
        actor_username: str = "inventory",
        scheduled_date: Optional[date] = None,
        batch_ids: Optional[List[str]] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        q = (
            self.db.query(MedicineBatch)
            .filter(MedicineBatch.pharmacy_id == pharmacy_id, MedicineBatch.is_active == True)
            .order_by(MedicineBatch.expiry_date.asc())
        )
        if batch_ids:
            b_uuids = [uuid.UUID(str(b)) for b in batch_ids]
            q = q.filter(MedicineBatch.id.in_(b_uuids))
        batches = q.limit(100).all()
        if not batches:
            raise ValueError("No active batches available in this pharmacy for cycle count.")

        cc_num = f"CC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
        cc = CycleCount(
            pharmacy_id=pharmacy_id,
            count_number=cc_num,
            scheduled_date=scheduled_date or date.today(),
            status="Scheduled",
            notes=(notes or "").strip() or None,
            created_by=actor_username,
        )
        self.db.add(cc)
        self.db.flush()

        for b in batches:
            med = self.db.get(Medicine, b.medicine_id)
            self.db.add(
                CycleCountItem(
                    cycle_count_id=cc.id,
                    batch_id=b.id,
                    medicine_id=b.medicine_id,
                    medicine_name=med.name if med else "Medicine",
                    batch_number=b.batch_number,
                    system_quantity=int(b.quantity or 0),
                    counted_quantity=None,
                    variance=0,
                    reconciled=False,
                )
            )
        self.db.commit()
        self.db.refresh(cc)
        self.audit.log_action(
            actor_username,
            "CREATE_CYCLE_COUNT",
            "CycleCount",
            str(cc.id),
            f"Scheduled {cc_num} covering {len(batches)} active batches",
            pharmacy_id=pharmacy_id,
        )
        return self._serialize(cc)

    def reconcile_cycle_count(
        self,
        cycle_count_id: str,
        entries: List[Dict[str, Any]],
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "inventory",
        auto_reconcile: bool = True,
    ) -> Dict[str, Any]:
        cc = self.db.get(CycleCount, uuid.UUID(str(cycle_count_id)))
        if not cc:
            raise ValueError("Cycle count record not found.")
        if pharmacy_id is not None and cc.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: cycle count belongs to another pharmacy.")
        if cc.status == "Completed":
            raise ValueError(f"Cycle count {cc.count_number} is already Completed.")
        if not entries:
            raise ValueError("At least one counted batch entry is required.")

        by_item_id = {str(it.id): it for it in cc.items}
        by_batch_id = {str(it.batch_id): it for it in cc.items}
        reconciled_variances = 0

        for ent in entries:
            item_obj = by_item_id.get(str(ent.get("item_id") or "")) or by_batch_id.get(str(ent.get("batch_id") or ""))
            if not item_obj:
                raise ValueError("Count entry references a batch not included in this cycle count.")
            counted = int(ent["counted_quantity"])
            if counted < 0:
                raise ValueError(f"Counted quantity cannot be negative for {item_obj.medicine_name} ({item_obj.batch_number}).")
            reason = (ent.get("variance_reason") or "").strip()

            batch = self.db.execute(
                select(MedicineBatch).where(MedicineBatch.id == item_obj.batch_id).with_for_update()
            ).scalar_one_or_none()
            if not batch:
                continue

            current_sys = int(batch.quantity or 0)
            item_obj.system_quantity = current_sys
            item_obj.counted_quantity = counted
            diff = counted - current_sys
            item_obj.variance = diff
            if diff != 0 and len(reason) < 3:
                reason = f"Cycle count {cc.count_number} physical variance ({diff:+d})"
            item_obj.variance_reason = reason

            if auto_reconcile and diff != 0:
                batch.quantity = counted
                self.stock_repo.record_movement(
                    batch_id=batch.id,
                    movement_type="CYCLE_COUNT",
                    quantity_change=diff,
                    previous_quantity=current_sys,
                    balance_after=counted,
                    batch_number=batch.batch_number,
                    reference_number=cc.count_number,
                    reason=f"{cc.count_number}: {reason}",
                    performed_by=actor_username,
                    pharmacy_id=cc.pharmacy_id,
                    auto_commit=False,
                )
                reconciled_variances += 1
                check_and_notify_low_stock(self.db, medicine_id=batch.medicine_id, pharmacy_id=cc.pharmacy_id, auto_commit=False)
            item_obj.reconciled = True

        cc.status = "Completed"
        cc.completed_by = actor_username
        cc.completed_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(cc)
        self.audit.log_action(
            actor_username,
            "RECONCILE_CYCLE_COUNT",
            "CycleCount",
            str(cc.id),
            f"Completed {cc.count_number} ({len(entries)} entries, {reconciled_variances} stock variances reconciled)",
            pharmacy_id=cc.pharmacy_id,
        )
        return self._serialize(cc)


class PurchaseReturnService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)
        self.stock_repo = StockMovementRepository(db)

    @staticmethod
    def _serialize_return(pr: PurchaseReturn) -> Dict[str, Any]:
        dn = pr.debit_note
        return {
            "id": str(pr.id),
            "pharmacy_id": str(pr.pharmacy_id),
            "supplier_id": str(pr.supplier_id),
            "supplier_name": pr.supplier.name if pr.supplier else "Supplier",
            "purchase_id": str(pr.purchase_id) if pr.purchase_id else None,
            "return_number": pr.return_number,
            "return_date": pr.return_date.strftime("%Y-%m-%d %H:%M") if pr.return_date else "",
            "reason_category": pr.reason_category,
            "notes": pr.notes or "",
            "total_return_amount": float(pr.total_return_amount or 0),
            "status": pr.status,
            "created_by": pr.created_by,
            "debit_note_number": dn.debit_note_number if dn else None,
            "debit_note_id": str(dn.id) if dn else None,
            "debit_note_status": dn.status if dn else None,
            "items": [
                {
                    "id": str(it.id),
                    "batch_id": str(it.batch_id),
                    "medicine_id": str(it.medicine_id),
                    "medicine_name": it.medicine_name,
                    "batch_number": it.batch_number,
                    "quantity": int(it.quantity),
                    "unit_cost": float(it.unit_cost),
                    "line_total": float(it.line_total),
                    "condition": it.condition,
                }
                for it in (pr.items or [])
            ],
        }

    def list_purchase_returns(self, pharmacy_id: Optional[uuid.UUID] = None) -> List[Dict[str, Any]]:
        q = self.db.query(PurchaseReturn)
        if pharmacy_id is not None:
            q = q.filter(PurchaseReturn.pharmacy_id == pharmacy_id)
        rows = q.order_by(PurchaseReturn.created_at.desc()).limit(100).all()
        return [self._serialize_return(r) for r in rows]

    def list_debit_notes(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        supplier_id: Optional[uuid.UUID] = None,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(SupplierDebitNote)
        if pharmacy_id is not None:
            q = q.filter(SupplierDebitNote.pharmacy_id == pharmacy_id)
        if supplier_id is not None:
            q = q.filter(SupplierDebitNote.supplier_id == supplier_id)
        rows = q.order_by(SupplierDebitNote.issued_at.desc()).limit(200).all()
        return [
            {
                "id": str(dn.id),
                "debit_note_number": dn.debit_note_number,
                "supplier_id": str(dn.supplier_id),
                "supplier_name": dn.supplier.name if dn.supplier else "Supplier",
                "purchase_return_id": str(dn.purchase_return_id),
                "purchase_id": str(dn.purchase_id) if dn.purchase_id else None,
                "amount": float(dn.amount or 0),
                "status": dn.status,
                "notes": dn.notes or "",
                "issued_by": dn.issued_by,
                "issued_at": dn.issued_at.strftime("%Y-%m-%d %H:%M") if dn.issued_at else "",
            }
            for dn in rows
        ]

    def create_purchase_return(
        self,
        *,
        supplier_id: str,
        items: List[Dict[str, Any]],
        reason_category: str = "Damaged",
        purchase_id: Optional[str] = None,
        notes: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "inventory",
    ) -> Dict[str, Any]:
        supp = self.db.get(Supplier, uuid.UUID(str(supplier_id)))
        if not supp:
            raise ValueError("Supplier not found.")
        if pharmacy_id is not None and supp.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: supplier belongs to another pharmacy.")
        resolved_p_id = pharmacy_id or supp.pharmacy_id

        clean_reason = reason_category.strip() if reason_category else "Damaged"
        if clean_reason not in PURCHASE_RETURN_REASONS:
            raise ValueError(f"Reason category must be one of {PURCHASE_RETURN_REASONS}.")
        if not items:
            raise ValueError("At least one batch item is required for Purchase Return.")

        purchase_obj: Optional[Purchase] = None
        if purchase_id:
            purchase_obj = self.db.execute(
                select(Purchase).where(Purchase.id == uuid.UUID(str(purchase_id))).with_for_update(of=Purchase)
            ).unique().scalar_one_or_none()
            if not purchase_obj:
                raise ValueError("Referenced Purchase invoice not found.")
            if purchase_obj.pharmacy_id != resolved_p_id or purchase_obj.supplier_id != supp.id:
                raise PermissionError("Referenced Purchase does not belong to this pharmacy/supplier.")

        pr_num = f"PRN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
        dn_num = f"DN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"

        validated_lines: List[Dict[str, Any]] = []
        total_amt = Decimal("0.00")

        for it in items:
            batch = self.db.execute(
                select(MedicineBatch).where(MedicineBatch.id == uuid.UUID(str(it["batch_id"]))).with_for_update()
            ).scalar_one_or_none()
            if not batch:
                raise ValueError(f"Batch {it['batch_id']} not found.")
            if batch.pharmacy_id != resolved_p_id:
                raise PermissionError("Access denied: batch belongs to another pharmacy.")
            qty = int(it["quantity"])
            if qty <= 0:
                raise ValueError("Return quantity must be greater than zero.")
            avail = int(batch.quantity or 0)
            if qty > avail:
                raise ValueError(
                    f"Cannot return {qty} units from batch {batch.batch_number}; only {avail} units currently on hand."
                )
            med = self.db.get(Medicine, batch.medicine_id)
            unit_cost = Decimal(str(it.get("unit_cost") if it.get("unit_cost") is not None else batch.cost_price)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if unit_cost < Decimal("0.00"):
                raise ValueError("Unit cost cannot be negative.")
            line_total = (unit_cost * Decimal(qty)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total_amt += line_total
            validated_lines.append({
                "batch": batch,
                "med": med,
                "qty": qty,
                "unit_cost": unit_cost,
                "line_total": line_total,
                "condition": (it.get("condition") or clean_reason).strip(),
            })

        pr = PurchaseReturn(
            pharmacy_id=resolved_p_id,
            supplier_id=supp.id,
            purchase_id=purchase_obj.id if purchase_obj else None,
            return_number=pr_num,
            reason_category=clean_reason,
            notes=(notes or "").strip() or None,
            total_return_amount=total_amt,
            status="Completed",
            created_by=actor_username,
        )
        self.db.add(pr)
        self.db.flush()

        for row in validated_lines:
            b = row["batch"]
            med = row["med"]
            prev_q = int(b.quantity)
            b.quantity = prev_q - row["qty"]
            if b.expiry_date < date.today() and b.quantity == 0:
                b.is_active = False

            self.db.add(
                PurchaseReturnItem(
                    purchase_return_id=pr.id,
                    batch_id=b.id,
                    medicine_id=b.medicine_id,
                    medicine_name=med.name if med else "Medicine",
                    batch_number=b.batch_number,
                    quantity=row["qty"],
                    unit_cost=row["unit_cost"],
                    line_total=row["line_total"],
                    condition=row["condition"],
                )
            )
            self.stock_repo.record_movement(
                batch_id=b.id,
                movement_type="PURCHASE_RETURN",
                quantity_change=-row["qty"],
                previous_quantity=prev_q,
                balance_after=b.quantity,
                batch_number=b.batch_number,
                supplier_name=supp.name,
                reference_number=pr_num,
                reason=f"Supplier return ({clean_reason}): {notes or dn_num}",
                performed_by=actor_username,
                pharmacy_id=resolved_p_id,
                auto_commit=False,
            )
            check_and_notify_low_stock(self.db, medicine_id=b.medicine_id, pharmacy_id=resolved_p_id, auto_commit=False)

        # Apply Debit Note credit toward linked purchase or oldest unpaid purchase if applicable
        target_purchase = purchase_obj
        if not target_purchase:
            target_purchase = (
                self.db.query(Purchase)
                .filter(
                    Purchase.pharmacy_id == resolved_p_id,
                    Purchase.supplier_id == supp.id,
                    Purchase.payment_status != "Paid",
                )
                .order_by(Purchase.purchase_date.asc())
                .first()
            )
        dn_status = "Issued"
        if target_purchase:
            rem_due = max(Decimal("0.00"), Decimal(str(target_purchase.total_amount)) - Decimal(str(target_purchase.amount_paid or 0)))
            if rem_due > Decimal("0.00"):
                credit_applied = min(rem_due, total_amt)
                target_purchase.amount_paid = (Decimal(str(target_purchase.amount_paid or 0)) + credit_applied).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                target_purchase.payment_status = (
                    "Paid" if target_purchase.amount_paid >= target_purchase.total_amount else "Partial"
                )
                target_purchase.notes = f"{target_purchase.notes or ''} [DebitNote {dn_num}: ₹{float(credit_applied):.2f}]".strip()
                dn_status = "Applied"

        dn = SupplierDebitNote(
            pharmacy_id=resolved_p_id,
            supplier_id=supp.id,
            purchase_return_id=pr.id,
            purchase_id=target_purchase.id if target_purchase else None,
            debit_note_number=dn_num,
            amount=total_amt,
            status=dn_status,
            notes=f"Issued against {pr_num} ({clean_reason}). {notes or ''}".strip(),
            issued_by=actor_username,
        )
        self.db.add(dn)
        self.db.add(
            Notification(
                pharmacy_id=resolved_p_id,
                recipient_role="owner",
                title=f"Debit Note Issued: {dn_num}",
                message=f"Purchase return {pr_num} ({clean_reason}) to {supp.name}: Debit Note ₹{float(total_amt):.2f} ({dn_status}).",
                is_read=False,
            )
        )
        self.db.commit()
        self.db.refresh(pr)
        self.audit.log_action(
            actor_username,
            "PURCHASE_RETURN",
            "PurchaseReturn",
            str(pr.id),
            f"{pr_num} -> {dn_num} for {supp.name} ({clean_reason}) ₹{float(total_amt):.2f}",
            pharmacy_id=resolved_p_id,
        )
        return self._serialize_return(pr)
