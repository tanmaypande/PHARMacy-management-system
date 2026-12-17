import uuid
from datetime import datetime, timezone, date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.models.sale import Sale, SaleItem, SalesReturn, SalesReturnItem
from app.models.batch import MedicineBatch
from app.models.medicine import Medicine
from app.models.customer import Customer
from app.repositories.stock_movement_repository import StockMovementRepository
from app.core.validators import validate_indian_mobile


class BillingService:
    """
    Core Financial & Clinical Dispensation Service.
    Enforces TQM Safeguards & Multi-Tenant Pharmacy Isolation:
    1. Zero Expired Dispensations: Rejects batches with expiry_date < today.
    2. Over-dispensation Protection: Validates available physical lot stock.
    3. Atomic Multi-Table Commit: Deducts stock and creates bill in one ACID transaction.
    4. Tenant Isolation: Prevents dispensing batches or accessing invoices across pharmacies.
    """

    @staticmethod
    def generate_invoice_number(db: Session, pharmacy_id: Optional[uuid.UUID] = None) -> str:
        """
        Generates a sequential invoice number per pharmacy: INV-YYYYMMDD-XXXX
        """
        today_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
        prefix_pattern = f"INV-{today_prefix}-%"

        stmt = select(Sale.invoice_number).where(Sale.invoice_number.like(prefix_pattern))
        if pharmacy_id is not None:
            stmt = stmt.where(Sale.pharmacy_id == pharmacy_id)
        stmt = stmt.order_by(desc(Sale.invoice_number)).limit(1)
        last_invoice = db.execute(stmt).scalar_one_or_none()

        if last_invoice:
            try:
                last_seq = int(last_invoice.split("-")[-1])
                new_seq = last_seq + 1
            except (ValueError, IndexError):
                new_seq = 1
        else:
            new_seq = 1

        return f"INV-{today_prefix}-{new_seq:04d}"

    @classmethod
    def create_sale(
        cls,
        db: Session,
        sale_data: Dict[str, Any],
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
    ) -> Sale:
        """
        Creates an itemized sale transaction and deducts batch stock atomically.
        """
        raw_items = sale_data.get("items", [])
        if not raw_items:
            raise ValueError("Cannot create a bill with no medicine line items.")

        idempotency_key = (sale_data.get("idempotency_key") or "").strip() or None
        if idempotency_key:
            dup_stmt = select(Sale).options(joinedload(Sale.items)).where(Sale.idempotency_key == idempotency_key)
            if pharmacy_id is not None:
                dup_stmt = dup_stmt.where(Sale.pharmacy_id == pharmacy_id)
            existing_sale = db.execute(dup_stmt).unique().scalar_one_or_none()
            if existing_sale:
                return existing_sale

        customer_name = (sale_data.get("customer_name") or "Walk-in Customer").strip()
        raw_phone = sale_data.get("customer_phone")
        customer_phone = validate_indian_mobile(raw_phone, required=False, field_label="Customer phone number")
        payment_method = sale_data.get("payment_method", "Cash")
        from app.services.finance_service import validate_utr_reference, DIGITAL_TENDERS
        clean_utr = validate_utr_reference(sale_data.get("payment_reference"), required=False)
        if clean_utr:
            dup_utr = (
                db.query(Sale.id)
                .filter(
                    Sale.pharmacy_id == pharmacy_id,
                    Sale.payment_reference == clean_utr,
                    ~Sale.payment_status.in_(["Refunded", "Cancelled"]),
                )
                .first()
            )
            if dup_utr:
                raise ValueError(f"Duplicate UTR / transaction reference '{clean_utr}' already used on another invoice.")
        is_cash_like = payment_method.strip().lower() in ("cash", "insurance", "other")
        payment_verified = True if (is_cash_like or clean_utr is not None) else False
        cashier_name = sale_data.get("cashier_name", "Pharmacist")
        notes = sale_data.get("notes")

        discount_pct = Decimal(str(sale_data.get("discount_percent", 0) or 0))
        tax_pct = Decimal(str(sale_data.get("tax_percent", 0) or 0))

        if discount_pct < Decimal("0") or discount_pct > Decimal("100"):
            raise ValueError("Discount percentage must be between 0% and 100%.")
        if tax_pct < Decimal("0") or tax_pct > Decimal("100"):
            raise ValueError("Tax percentage must be between 0% and 100%.")

        today = date.today()
        sale_items_to_create = []
        cart_medicines: List[Medicine] = []
        running_subtotal = Decimal("0.00")
        inferred_pharmacy_id = pharmacy_id

        # Parse & lock all requested batches in deterministic UUID order in a single query (deadlock-safe & fast)
        parsed_items = []
        batch_uuids = set()
        for item_data in raw_items:
            batch_id_raw = item_data.get("batch_id")
            if not batch_id_raw:
                raise ValueError("Missing batch identifier for line item.")
            try:
                batch_uuid = uuid.UUID(str(batch_id_raw))
            except ValueError:
                raise ValueError(f"Invalid UUID for batch: {batch_id_raw}")
            qty = int(item_data.get("quantity", 0))
            if qty <= 0:
                raise ValueError(f"Dispensing quantity must be at least 1 unit. Provided: {qty}")
            parsed_items.append((item_data, batch_uuid, qty))
            batch_uuids.add(batch_uuid)

        locked_batches = (
            db.execute(
                select(MedicineBatch)
                .where(MedicineBatch.id.in_(sorted(batch_uuids, key=str)))
                .order_by(MedicineBatch.id)
                .with_for_update()
            )
            .scalars()
            .all()
        )
        batch_map = {b.id: b for b in locked_batches}

        med_uuids = {b.medicine_id for b in locked_batches if b.medicine_id}
        med_map = (
            {m.id: m for m in db.execute(select(Medicine).where(Medicine.id.in_(med_uuids))).scalars().all()}
            if med_uuids
            else {}
        )

        # Single batch query for earliest non-expired in-stock lot per medicine (FEFO check)
        fefo_earliest_map: Dict[Any, tuple] = {}
        if med_uuids:
            fefo_stmt = (
                select(MedicineBatch.medicine_id, MedicineBatch.pharmacy_id, MedicineBatch.batch_number, MedicineBatch.expiry_date)
                .where(
                    MedicineBatch.medicine_id.in_(med_uuids),
                    MedicineBatch.is_active.is_(True),
                    MedicineBatch.quantity > 0,
                    MedicineBatch.expiry_date >= today,
                )
                .order_by(MedicineBatch.expiry_date.asc())
            )
            if pharmacy_id is not None:
                fefo_stmt = fefo_stmt.where(MedicineBatch.pharmacy_id == pharmacy_id)
            for mid, pid_b, bno, bexp in db.execute(fefo_stmt).all():
                k = (mid, pid_b)
                if k not in fefo_earliest_map:
                    fefo_earliest_map[k] = (bno, bexp)

        for item_data, batch_uuid, qty in parsed_items:
            batch = batch_map.get(batch_uuid)
            if not batch:
                raise ValueError(f"Inventory batch with ID {batch_uuid} does not exist.")

            if pharmacy_id is not None and batch.pharmacy_id != pharmacy_id:
                raise ValueError("Access denied: cannot dispense inventory batch belonging to another pharmacy.")

            if inferred_pharmacy_id is None and batch.pharmacy_id is not None:
                inferred_pharmacy_id = batch.pharmacy_id

            medicine = med_map.get(batch.medicine_id)
            med_name = medicine.name if medicine else "Unknown Pharmaceutical"
            med_code = medicine.medicine_code if medicine else "MED-UNKNOWN"
            if medicine and all(str(m.id) != str(medicine.id) for m in cart_medicines):
                cart_medicines.append(medicine)

            if batch.expiry_date < today:
                raise ValueError(
                    f"CLINICAL SAFETY BLOCK: Batch '{batch.batch_number}' for '{med_name}' "
                    f"expired on {batch.expiry_date} and is quarantined from sale."
                )

            if batch.quantity < qty:
                raise ValueError(
                    f"INSUFFICIENT STOCK: Product '{med_name}' (Batch: {batch.batch_number}) "
                    f"only has {batch.quantity} units available. Requested: {qty}."
                )

            raw_unit_price = item_data.get("unit_price")
            if str(sale_data.get("_actor_role", "")).lower() == "cashier":
                unit_price = batch.selling_price
            elif raw_unit_price is not None:
                unit_price = Decimal(str(raw_unit_price))
            else:
                unit_price = batch.selling_price

            if unit_price < Decimal("0"):
                raise ValueError("Unit price cannot be negative.")
            if medicine and getattr(medicine, "mrp", None) is not None and unit_price > medicine.mrp:
                raise ValueError(
                    f"MRP Ceiling Violation: Selling price ₹{unit_price:.2f} exceeds MRP ₹{medicine.mrp:.2f} for '{med_name}'."
                )

            # FEFO Check: detect if an earlier-expiring active batch with stock exists
            earliest_entry = fefo_earliest_map.get((batch.medicine_id, batch.pharmacy_id))
            earlier_batch = earliest_entry if (earliest_entry and earliest_entry[1] < batch.expiry_date) else None
            fefo_note = None
            if earlier_batch:
                override_reason = (
                    (item_data.get("batch_override_reason") or sale_data.get("fefo_override_reason") or "").strip()
                )
                if len(override_reason) < 3:
                    raise ValueError(
                        f"FEFO BLOCK: Earlier-expiring batch '{earlier_batch[0]}' (exp {earlier_batch[1]}) exists for '{med_name}'. "
                        "A mandatory override reason and Supervisor PIN are required."
                    )
                from app.services.procurement_service import verify_supervisor_pin
                if not verify_supervisor_pin(db, inferred_pharmacy_id or batch.pharmacy_id, sale_data.get("supervisor_pin")):
                    raise ValueError(
                        f"FEFO BLOCK: Invalid or missing Supervisor PIN to override FEFO for '{med_name}' (batch '{earlier_batch[0]}')."
                    )
                fefo_note = f"FEFO_OVERRIDE:{med_name}({batch.batch_number}>{earlier_batch[0]}):{override_reason}"

            item_subtotal = (Decimal(qty) * unit_price).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            running_subtotal += item_subtotal

            prev_qty = int(batch.quantity)
            batch.quantity -= qty

            sale_items_to_create.append({
                "medicine_id": batch.medicine_id,
                "batch_id": batch.id,
                "medicine_name": med_name,
                "medicine_code": med_code,
                "batch_number": batch.batch_number,
                "expiry_date": batch.expiry_date,
                "unit_price": unit_price,
                "quantity": qty,
                "subtotal": item_subtotal,
                "previous_quantity": prev_qty,
                "balance_after": batch.quantity,
                "fefo_note": fefo_note,
                "prescription_required": bool(medicine.prescription_required) if medicine else False,
            })

        discount_amount = (running_subtotal * (discount_pct / Decimal("100"))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        taxable_amount = max(Decimal("0.00"), running_subtotal - discount_amount)
        tax_amount = (taxable_amount * (tax_pct / Decimal("100"))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        grand_total = (taxable_amount + tax_amount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        raw_paid = sale_data.get("amount_paid")
        if raw_paid is None:
            amount_paid = grand_total
        else:
            amount_paid = Decimal(str(raw_paid)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if amount_paid < Decimal("0.00"):
                raise ValueError("Amount paid cannot be negative.")

        change_returned = max(Decimal("0.00"), (amount_paid - grand_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        balance_due = max(Decimal("0.00"), (grand_total - amount_paid).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        payment_status = "Paid" if balance_due == Decimal("0.00") else ("Partial" if amount_paid > Decimal("0.00") else "Pending")

        invoice_number = cls.generate_invoice_number(db, pharmacy_id=inferred_pharmacy_id)

        customer_id = None
        if sale_data.get("customer_id"):
            try:
                cust_uuid = uuid.UUID(str(sale_data["customer_id"]))
                cust = db.get(Customer, cust_uuid)
                if cust:
                    if pharmacy_id is not None and cust.pharmacy_id != pharmacy_id:
                        raise ValueError("Access denied: customer belongs to a different pharmacy.")
                    customer_id = cust.id
                    # Award loyalty points (1 point per Rs. 100 spent)
                    earned_pts = max(1, int(grand_total // Decimal("100")))
                    cust.loyalty_points = (cust.loyalty_points or 0) + earned_pts
            except ValueError as ve:
                if "Access denied" in str(ve):
                    raise
                customer_id = None

        new_sale = Sale(
            pharmacy_id=inferred_pharmacy_id,
            cashier_id=cashier_id,
            invoice_number=invoice_number,
            customer_id=customer_id,
            customer_name=customer_name,
            customer_phone=customer_phone,
            subtotal=running_subtotal,
            discount_percent=discount_pct,
            discount_amount=discount_amount,
            tax_percent=tax_pct,
            tax_amount=tax_amount,
            total_amount=grand_total,
            amount_paid=amount_paid,
            balance_due=balance_due,
            change_returned=change_returned,
            payment_method=payment_method,
            payment_status=payment_status,
            idempotency_key=idempotency_key,
            payment_reference=clean_utr,
            payment_verified=payment_verified,
            payment_verified_by=cashier_name if (clean_utr and payment_verified) else None,
            payment_verified_at=datetime.now(timezone.utc) if (clean_utr and payment_verified) else None,
            cashier_name=cashier_name,
            notes=notes,
        )
        db.add(new_sale)
        db.flush()

        from app.repositories.stock_movement_repository import StockMovementRepository
        from app.repositories.audit_repository import AuditRepository
        from app.services.clinical_service import ClinicalSafetyService
        stock_repo = StockMovementRepository(db)
        audit_repo = AuditRepository(db)
        clinical_svc = ClinicalSafetyService(db)

        # Strict prescription verification gate + CDSS safety evaluation BEFORE commit
        rx_obj = None
        rx_id_raw = sale_data.get("prescription_id")
        rx_items = [it["medicine_name"] for it in sale_items_to_create if it.get("prescription_required")]
        if rx_id_raw:
            from app.models.prescription import Prescription
            rx_obj = db.get(Prescription, uuid.UUID(str(rx_id_raw)))
            if not rx_obj:
                db.rollback()
                raise ValueError("Linked prescription not found.")
            if inferred_pharmacy_id is not None and rx_obj.pharmacy_id != inferred_pharmacy_id:
                db.rollback()
                raise ValueError("Access denied: prescription belongs to a different pharmacy.")
            if rx_obj.status == "Rejected":
                clinical_svc.record_safety_event(
                    pharmacy_id=inferred_pharmacy_id,
                    check_context="pos_checkout",
                    alert_type="RX_BLOCK",
                    severity="Critical",
                    summary=f"Blocked attempt to dispense Rejected prescription {rx_obj.prescription_number}",
                    action_taken="BLOCKED",
                    actor_username=cashier_name,
                    customer_id=customer_id,
                    prescription_id=rx_obj.id,
                    commit=True,
                )
                raise ValueError(f"CLINICAL SAFETY BLOCK: Prescription {rx_obj.prescription_number} was Rejected and cannot be dispensed.")
            exp_dt = getattr(rx_obj, "expiry_date", None) or (rx_obj.prescription_date + timedelta(days=180))
            if exp_dt < today:
                db.rollback()
                raise ValueError(f"CLINICAL SAFETY BLOCK: Prescription {rx_obj.prescription_number} expired on {exp_dt}.")
            if rx_obj.status != "Verified" and not (rx_obj.status == "Dispensed" and (rx_obj.refills_allowed or 0) > 0):
                db.rollback()
                raise ValueError(
                    f"CLINICAL SAFETY BLOCK: Prescription {rx_obj.prescription_number} status is '{rx_obj.status}' and must be Verified by a pharmacist before dispensing."
                )
            new_sale.notes = f"{new_sale.notes or ''} [Rx:{rx_obj.prescription_number}]".strip()
        elif rx_items:
            db.rollback()
            clinical_svc.record_safety_event(
                pharmacy_id=inferred_pharmacy_id,
                check_context="pos_checkout",
                alert_type="RX_BLOCK",
                severity="Critical",
                summary=f"Blocked unlinked prescription-required dispensing for: {', '.join(rx_items)}",
                action_taken="BLOCKED",
                actor_username=cashier_name,
                customer_id=customer_id,
                commit=True,
            )
            raise ValueError(
                f"CLINICAL SAFETY BLOCK: Prescription-required medicine(s) ({', '.join(rx_items)}) require a Verified linked prescription."
            )

        # CDSS Allergy, Drug-Drug Interaction, and LASA Check
        safety = clinical_svc.evaluate_clinical_safety(
            pharmacy_id=inferred_pharmacy_id,
            customer_id=customer_id,
            medicines=cart_medicines,
            prescription=rx_obj,
        )
        if safety.get("contraindicated_hard_stop"):
            ddi_msgs = "; ".join(f"{d['ingredient_pair']} ({d['severity']})" for d in safety["ddi_alerts"])
            db.rollback()
            clinical_svc.record_safety_event(
                pharmacy_id=inferred_pharmacy_id,
                check_context="pos_checkout",
                alert_type="DDI",
                severity="Contraindicated",
                summary=f"POS contraindicated DDI block: {ddi_msgs}",
                action_taken="BLOCKED",
                actor_username=cashier_name,
                customer_id=customer_id,
                prescription_id=rx_obj.id if rx_obj else None,
                details=safety,
                commit=True,
            )
            raise ValueError(f"CLINICAL SAFETY BLOCK: Contraindicated Drug-Drug Interaction: {ddi_msgs}")

        clinical_override_auth: Optional[str] = None
        clean_clin_reason = (sale_data.get("clinical_override_reason") or "").strip()
        if safety.get("requires_pharmacist_override"):
            alerts_txt = "; ".join(
                [a["message"] for a in safety.get("allergy_alerts", [])]
                + [f"{d['ingredient_pair']} ({d['severity']}: {d['clinical_effect']})" for d in safety.get("ddi_alerts", [])]
            )
            if len(clean_clin_reason) < 5:
                db.rollback()
                clinical_svc.record_safety_event(
                    pharmacy_id=inferred_pharmacy_id,
                    check_context="pos_checkout",
                    alert_type="ALLERGY" if safety.get("allergy_alerts") else "DDI",
                    severity="Critical",
                    summary=f"POS clinical safety block: {alerts_txt}",
                    action_taken="BLOCKED",
                    actor_username=cashier_name,
                    customer_id=customer_id,
                    prescription_id=rx_obj.id if rx_obj else None,
                    details=safety,
                    commit=True,
                )
                raise ValueError(
                    f"CLINICAL SAFETY BLOCK: {alerts_txt}. Pharmacist authorization & override reason required."
                )
            try:
                clinical_override_auth = clinical_svc.verify_pharmacist_authorization(
                    pharmacy_id=inferred_pharmacy_id,
                    actor_user=sale_data.get("_actor_user"),
                    pharmacist_username=sale_data.get("pharmacist_username"),
                    pharmacist_pin=sale_data.get("pharmacist_pin"),
                )
            except ValueError as auth_exc:
                db.rollback()
                raise ValueError(str(auth_exc))
            new_sale.notes = f"{new_sale.notes or ''} [CLINICAL_OVERRIDE by {clinical_override_auth}: {clean_clin_reason}]".strip()

        fefo_overrides = [it["fefo_note"] for it in sale_items_to_create if it.get("fefo_note")]
        if fefo_overrides:
            new_sale.notes = f"{new_sale.notes or ''} [{' | '.join(fefo_overrides)}]".strip()
        if safety.get("lasa_warnings"):
            new_sale.notes = f"{new_sale.notes or ''} [LASA_WARN:{len(safety['lasa_warnings'])}]".strip()

        from app.services.procurement_service import check_and_notify_low_stock
        checked_med_ids = set()
        for item_dict in sale_items_to_create:
            sale_item = SaleItem(
                sale_id=new_sale.id,
                medicine_id=item_dict["medicine_id"],
                batch_id=item_dict["batch_id"],
                medicine_name=item_dict["medicine_name"],
                medicine_code=item_dict["medicine_code"],
                batch_number=item_dict["batch_number"],
                expiry_date=item_dict["expiry_date"],
                unit_price=item_dict["unit_price"],
                quantity=item_dict["quantity"],
                subtotal=item_dict["subtotal"],
            )
            db.add(sale_item)
            stock_repo.record_movement(
                batch_id=item_dict["batch_id"],
                movement_type="SALE",
                quantity_change=-item_dict["quantity"],
                balance_after=item_dict["balance_after"],
                previous_quantity=item_dict.get("previous_quantity"),
                batch_number=item_dict["batch_number"],
                reference_number=invoice_number,
                reason=f"Counter Sale {invoice_number}",
                performed_by=cashier_name,
                pharmacy_id=inferred_pharmacy_id,
                auto_commit=False,
            )
            mid = item_dict["medicine_id"]
            if mid not in checked_med_ids:
                checked_med_ids.add(mid)
                check_and_notify_low_stock(
                    db,
                    medicine_id=mid,
                    pharmacy_id=inferred_pharmacy_id,
                    auto_commit=False,
                )

        db.commit()
        db.refresh(new_sale)
        if fefo_overrides:
            audit_repo.log_action(
                cashier_name,
                "FEFO_OVERRIDE",
                "Sale",
                str(new_sale.id),
                f"{invoice_number}: {'; '.join(fefo_overrides)}",
                pharmacy_id=inferred_pharmacy_id,
            )
        if clinical_override_auth:
            clinical_svc.record_safety_event(
                pharmacy_id=inferred_pharmacy_id,
                check_context="pos_checkout",
                alert_type="ALLERGY" if safety.get("allergy_alerts") else "DDI",
                severity="Critical",
                summary=f"{invoice_number}: Clinical override authorized by {clinical_override_auth}",
                action_taken="OVERRIDDEN",
                actor_username=cashier_name,
                authorizing_pharmacist=clinical_override_auth,
                override_reason=clean_clin_reason,
                customer_id=customer_id,
                sale_id=new_sale.id,
                prescription_id=rx_obj.id if rx_obj else None,
                details=safety,
                commit=True,
            )
            audit_repo.log_action(
                clinical_override_auth,
                "CLINICAL_OVERRIDE",
                "Sale",
                str(new_sale.id),
                f"{invoice_number} override by {clinical_override_auth}: {clean_clin_reason}",
                pharmacy_id=inferred_pharmacy_id,
            )
        if safety.get("lasa_warnings"):
            clinical_svc.record_safety_event(
                pharmacy_id=inferred_pharmacy_id,
                check_context="pos_checkout",
                alert_type="LASA",
                severity="Moderate",
                summary=f"{invoice_number}: " + "; ".join(w["message"] for w in safety["lasa_warnings"]),
                action_taken="WARNED",
                actor_username=cashier_name,
                customer_id=customer_id,
                sale_id=new_sale.id,
                details={"lasa_warnings": safety["lasa_warnings"]},
                commit=True,
            )
        return new_sale

    @staticmethod
    def get_sales(
        db: Session,
        limit: int = 50,
        offset: int = 0,
        search: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
        customer_id: Optional[uuid.UUID] = None,
    ) -> List[Sale]:
        stmt = (
            select(Sale)
            .options(joinedload(Sale.items))
            .order_by(desc(Sale.created_at))
        )

        if pharmacy_id is not None:
            stmt = stmt.where(Sale.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            stmt = stmt.where(Sale.cashier_id == cashier_id)
        if customer_id is not None:
            stmt = stmt.where(Sale.customer_id == customer_id)

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Sale.invoice_number.ilike(term),
                    Sale.customer_name.ilike(term),
                    Sale.customer_phone.ilike(term)
                )
            )

        stmt = stmt.limit(limit).offset(offset)
        result = db.execute(stmt).unique().scalars().all()
        return list(result)

    @staticmethod
    def get_sale_by_id(
        db: Session,
        sale_id: uuid.UUID,
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
        customer_id: Optional[uuid.UUID] = None,
    ) -> Optional[Sale]:
        stmt = (
            select(Sale)
            .options(joinedload(Sale.items))
            .where(Sale.id == sale_id)
        )
        if pharmacy_id is not None:
            stmt = stmt.where(Sale.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            stmt = stmt.where(Sale.cashier_id == cashier_id)
        if customer_id is not None:
            stmt = stmt.where(Sale.customer_id == customer_id)
        return db.execute(stmt).unique().scalar_one_or_none()

    @staticmethod
    def get_sale_by_invoice(
        db: Session,
        invoice_number: str,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Optional[Sale]:
        stmt = (
            select(Sale)
            .options(joinedload(Sale.items))
            .where(Sale.invoice_number == invoice_number.strip())
        )
        if pharmacy_id is not None:
            stmt = stmt.where(Sale.pharmacy_id == pharmacy_id)
        return db.execute(stmt).unique().scalar_one_or_none()

    @staticmethod
    def get_today_summary(
        db: Session,
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        today_start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        sales_stmt = select(
            func.coalesce(func.sum(Sale.total_amount), Decimal("0.00")),
            func.count(Sale.id)
        ).where(Sale.created_at >= today_start)

        items_stmt = select(
            func.coalesce(func.sum(SaleItem.quantity), 0)
        ).join(Sale, SaleItem.sale_id == Sale.id).where(Sale.created_at >= today_start)

        if pharmacy_id is not None:
            sales_stmt = sales_stmt.where(Sale.pharmacy_id == pharmacy_id)
            items_stmt = items_stmt.where(Sale.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            sales_stmt = sales_stmt.where(Sale.cashier_id == cashier_id)
            items_stmt = items_stmt.where(Sale.cashier_id == cashier_id)

        rev, count_sales = db.execute(sales_stmt).one()
        units_sold = db.execute(items_stmt).scalar() or 0

        ret_stmt = select(func.coalesce(func.sum(SalesReturn.refund_amount), Decimal("0.00"))).where(
            SalesReturn.created_at >= today_start
        )
        if pharmacy_id is not None:
            ret_stmt = ret_stmt.where(SalesReturn.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            ret_stmt = ret_stmt.join(Sale, SalesReturn.sale_id == Sale.id).where(Sale.cashier_id == cashier_id)
        refund_today = db.execute(ret_stmt).scalar() or Decimal("0.00")
        net_rev = max(Decimal("0.00"), Decimal(str(rev or 0)) - Decimal(str(refund_today)))

        return {
            "today_revenue": float(net_rev),
            "gross_today_revenue": float(rev or 0),
            "today_refunds": float(refund_today),
            "today_bills_count": int(count_sales),
            "today_units_dispensed": int(units_sold),
        }

    @staticmethod
    def verify_sale_payment(
        db: Session,
        *,
        sale_id: uuid.UUID,
        payment_reference: str,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "cashier",
    ) -> Sale:
        from app.services.finance_service import validate_utr_reference
        from app.repositories.audit_repository import AuditRepository
        clean_utr = validate_utr_reference(payment_reference, required=True)
        sale = db.execute(select(Sale).options(joinedload(Sale.items)).where(Sale.id == sale_id)).unique().scalar_one_or_none()
        if not sale:
            raise ValueError("Invoice not found.")
        if pharmacy_id is not None and sale.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: invoice belongs to another pharmacy.")
        dup = (
            db.query(Sale.id)
            .filter(
                Sale.pharmacy_id == sale.pharmacy_id,
                Sale.payment_reference == clean_utr,
                Sale.id != sale.id,
                ~Sale.payment_status.in_(["Refunded", "Cancelled"]),
            )
            .first()
        )
        if dup:
            raise ValueError(f"Duplicate UTR / transaction reference '{clean_utr}' already attached to another invoice.")
        sale.payment_reference = clean_utr
        sale.payment_verified = True
        sale.payment_verified_by = actor_username
        sale.payment_verified_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(sale)
        AuditRepository(db).log_action(
            actor_username,
            "VERIFY_PAYMENT_UTR",
            "Sale",
            str(sale.id),
            f"Verified UTR '{clean_utr}' on {sale.invoice_number} ({sale.payment_method})",
            pharmacy_id=sale.pharmacy_id,
        )
        return sale

    @staticmethod
    def get_cashier_dashboard(
        db: Session,
        pharmacy_id: Optional[uuid.UUID],
        cashier_id: Optional[uuid.UUID],
    ) -> Dict[str, Any]:
        """Dedicated Cashier Dashboard metrics scoped strictly to cashier & pharmacy."""
        today_stats = BillingService.get_today_summary(db, pharmacy_id=pharmacy_id, cashier_id=cashier_id)

        total_bills_q = select(func.count(Sale.id))
        pending_q = select(func.count(Sale.id)).where(Sale.payment_status == "Pending")
        if pharmacy_id is not None:
            total_bills_q = total_bills_q.where(Sale.pharmacy_id == pharmacy_id)
            pending_q = pending_q.where(Sale.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            total_bills_q = total_bills_q.where(Sale.cashier_id == cashier_id)
            pending_q = pending_q.where(Sale.cashier_id == cashier_id)

        total_bills = db.execute(total_bills_q).scalar() or 0
        pending_payments = db.execute(pending_q).scalar() or 0
        recent = BillingService.get_sales(db, limit=10, pharmacy_id=pharmacy_id, cashier_id=cashier_id)

        return {
            "today_transactions": today_stats["today_bills_count"],
            "today_revenue": today_stats["today_revenue"],
            "total_bills_generated": int(total_bills),
            "pending_payments": int(pending_payments),
            "recent_sales": [
                {
                    "id": str(s.id),
                    "invoice_number": s.invoice_number,
                    "customer_name": s.customer_name,
                    "total_amount": float(s.total_amount),
                    "payment_method": s.payment_method,
                    "payment_status": s.payment_status,
                    "created_at": s.created_at.strftime("%Y-%m-%d %H:%M"),
                }
                for s in recent
            ]
        }

    @staticmethod
    def get_available_batches_for_sale(
        db: Session,
        medicine_id: Optional[uuid.UUID] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> List[Dict[str, Any]]:
        today = date.today()
        stmt = (
            select(MedicineBatch, Medicine)
            .join(Medicine, MedicineBatch.medicine_id == Medicine.id)
            .where(
                MedicineBatch.is_active.is_(True),
                MedicineBatch.quantity > 0,
                MedicineBatch.expiry_date >= today
            )
            .order_by(Medicine.name, MedicineBatch.expiry_date)
        )

        if pharmacy_id is not None:
            stmt = stmt.where(MedicineBatch.pharmacy_id == pharmacy_id)
        if medicine_id:
            stmt = stmt.where(MedicineBatch.medicine_id == medicine_id)

        rows = db.execute(stmt).all()
        result = []
        for batch, med in rows:
            result.append({
                "batch_id": str(batch.id),
                "medicine_id": str(med.id),
                "medicine_name": med.name,
                "generic_name": med.generic_name or "",
                "strength": getattr(med, "strength", None) or "",
                "medicine_code": med.medicine_code,
                "batch_number": batch.batch_number,
                "expiry_date": str(batch.expiry_date),
                "selling_price": float(batch.selling_price),
                "mrp": float(med.mrp) if getattr(med, "mrp", None) is not None else None,
                "gst_rate": float(getattr(med, "gst_rate", 12.0) or 0),
                "prescription_required": bool(med.prescription_required),
                "available_quantity": batch.quantity,
            })
        return result

    @classmethod
    def process_return(
        cls,
        db: Session,
        sale_id: uuid.UUID,
        reason: str = "Customer Return",
        actor: str = "Pharmacist",
        pharmacy_id: Optional[uuid.UUID] = None,
        refund_method: str = "Cash",
        return_items: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Records customer return & refund into quarantine without automatically restocking
        saleable inventory until inspected and approved by authorized clinical staff.
        """
        sale = cls.get_sale_by_id(db, sale_id, pharmacy_id=pharmacy_id)
        if not sale:
            raise ValueError("Sale transaction not found.")

        if sale.payment_status in ("Refunded", "Cancelled"):
            raise ValueError(f"Sale {sale.invoice_number} is already {sale.payment_status}.")

        # Sum previously returned quantities per sale_item_id to prevent over-returns
        existing_returns = db.execute(
            select(SalesReturnItem.sale_item_id, func.coalesce(func.sum(SalesReturnItem.quantity_returned), 0))
            .join(SalesReturn, SalesReturnItem.return_id == SalesReturn.id)
            .where(SalesReturn.sale_id == sale.id)
            .group_by(SalesReturnItem.sale_item_id)
        ).all()
        already_returned = {row[0]: int(row[1]) for row in existing_returns}

        sale_item_map = {item.id: item for item in sale.items}
        requested_map: Dict[uuid.UUID, int] = {}
        if return_items:
            for req_row in return_items:
                sid = uuid.UUID(str(req_row["sale_item_id"]))
                qty = int(req_row.get("quantity", 0))
                if sid not in sale_item_map:
                    raise ValueError(f"Sale item {sid} does not belong to invoice {sale.invoice_number}.")
                if qty <= 0:
                    raise ValueError("Return quantity must be greater than zero.")
                requested_map[sid] = requested_map.get(sid, 0) + qty
        else:
            for item in sale.items:
                rem = item.quantity - already_returned.get(item.id, 0)
                if rem > 0:
                    requested_map[item.id] = rem

        if not requested_map:
            raise ValueError(f"All items in sale {sale.invoice_number} have already been returned.")

        ratio_to_total = (
            (sale.total_amount / sale.subtotal)
            if sale.subtotal and sale.subtotal > Decimal("0.00")
            else Decimal("1.00")
        )

        return_number = f"RET-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{str(uuid.uuid4())[:4].upper()}"
        sales_return = SalesReturn(
            pharmacy_id=sale.pharmacy_id or pharmacy_id,
            sale_id=sale.id,
            invoice_number=sale.invoice_number,
            return_number=return_number,
            refund_method=(refund_method or "Cash").strip(),
            refund_amount=Decimal("0.00"),
            reason=(reason or "Customer Return").strip(),
            status="Pending Inspection",
            processed_by=actor,
        )
        db.add(sales_return)
        db.flush()

        total_refund = Decimal("0.00")
        for sid, ret_qty in requested_map.items():
            s_item = sale_item_map[sid]
            max_rem = s_item.quantity - already_returned.get(sid, 0)
            if ret_qty > max_rem:
                raise ValueError(
                    f"Cannot return {ret_qty} units of {s_item.medicine_name}; only {max_rem} returnable."
                )

            line_net = (s_item.unit_price * Decimal(ret_qty) * ratio_to_total).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            total_refund += line_net
            ret_item = SalesReturnItem(
                return_id=sales_return.id,
                sale_item_id=s_item.id,
                batch_id=s_item.batch_id,
                medicine_id=s_item.medicine_id,
                medicine_name=s_item.medicine_name,
                batch_number=s_item.batch_number,
                quantity_returned=ret_qty,
                unit_price=s_item.unit_price,
                refund_subtotal=line_net,
                inspection_status="Quarantined",
            )
            db.add(ret_item)

        if not return_items and total_refund != sale.total_amount:
            # Avoid rounding penny mismatch on full invoice return
            total_refund = sale.total_amount

        sales_return.refund_amount = total_refund

        # Determine if invoice is now fully or partially refunded
        all_fully_returned = all(
            (already_returned.get(item.id, 0) + requested_map.get(item.id, 0)) >= item.quantity
            for item in sale.items
        )
        sale.payment_status = "Refunded" if all_fully_returned else "Partial Refund"
        sale.notes = f"{sale.notes or ''} [RETURN {return_number} -> QUARANTINE by {actor}: {reason}]".strip()
        db.add(sale)
        db.commit()

        return {
            "return_id": str(sales_return.id),
            "return_number": return_number,
            "sale_id": str(sale.id),
            "invoice_number": sale.invoice_number,
            "status": sale.payment_status,
            "quarantine_status": "Quarantined",
            "refund_method": sales_return.refund_method,
            "refund_amount": float(total_refund),
            "message": f"Refunded ₹{float(total_refund):.2f} ({sales_return.refund_method}). Returned units placed in Quarantine pending clinical inspection.",
        }

    @classmethod
    def list_quarantined_returns(
        cls,
        db: Session,
        pharmacy_id: Optional[uuid.UUID] = None,
        status_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        stmt = (
            select(SalesReturnItem, SalesReturn, MedicineBatch.expiry_date)
            .join(SalesReturn, SalesReturnItem.return_id == SalesReturn.id)
            .join(MedicineBatch, SalesReturnItem.batch_id == MedicineBatch.id)
        )
        if pharmacy_id is not None:
            stmt = stmt.where(SalesReturn.pharmacy_id == pharmacy_id)
        if status_filter:
            stmt = stmt.where(SalesReturnItem.inspection_status == status_filter)
        else:
            stmt = stmt.where(SalesReturnItem.inspection_status == "Quarantined")

        rows = db.execute(stmt.order_by(desc(SalesReturn.created_at))).all()
        return [
            {
                "return_item_id": str(ri.id),
                "return_id": str(sr.id),
                "return_number": sr.return_number,
                "sale_id": str(sr.sale_id),
                "invoice_number": sr.invoice_number,
                "medicine_name": ri.medicine_name,
                "batch_number": ri.batch_number,
                "expiry_date": exp.isoformat() if exp else None,
                "quantity_returned": ri.quantity_returned,
                "refund_subtotal": float(ri.refund_subtotal),
                "refund_method": sr.refund_method,
                "reason": sr.reason,
                "processed_by": sr.processed_by,
                "inspection_status": ri.inspection_status,
                "inspection_notes": ri.inspection_notes,
                "inspected_by": ri.inspected_by,
                "inspected_at": ri.inspected_at.isoformat() if ri.inspected_at else None,
                "created_at": sr.created_at.isoformat() if sr.created_at else None,
            }
            for ri, sr, exp in rows
        ]

    @classmethod
    def inspect_returned_item(
        cls,
        db: Session,
        return_item_id: uuid.UUID,
        decision: str,
        notes: str = "Inspected package seal and expiry",
        actor: str = "Pharmacist",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        norm_decision = (decision or "").strip().lower()
        if norm_decision not in ("restock", "approve", "dispose", "reject"):
            raise ValueError("Decision must be 'restock' (approve) or 'dispose' (reject).")

        ri = db.execute(
            select(SalesReturnItem)
            .where(SalesReturnItem.id == return_item_id)
            .with_for_update()
        ).scalar_one_or_none()
        if not ri:
            raise ValueError("Returned item record not found.")

        sr = db.execute(select(SalesReturn).where(SalesReturn.id == ri.return_id)).scalar_one()
        if pharmacy_id is not None and sr.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: returned item belongs to another pharmacy.")

        if ri.inspection_status != "Quarantined":
            raise ValueError(f"Item has already been processed ({ri.inspection_status}).")

        batch = db.execute(
            select(MedicineBatch).where(MedicineBatch.id == ri.batch_id).with_for_update()
        ).scalar_one_or_none()
        if not batch:
            raise ValueError("Original medicine batch not found.")

        movement_repo = StockMovementRepository(db)
        now = datetime.now(timezone.utc)

        if norm_decision in ("restock", "approve"):
            if batch.expiry_date <= date.today():
                raise ValueError(
                    f"Cannot restock expired batch '{batch.batch_number}' (expiry {batch.expiry_date}). Must be disposed."
                )
            prev_qty = batch.quantity
            batch.quantity += ri.quantity_returned
            batch.is_active = True
            db.add(batch)
            ri.inspection_status = "Approved Restocked"
            movement_repo.record_movement(
                batch_id=batch.id,
                movement_type="RETURN_RESTOCK",
                quantity_change=ri.quantity_returned,
                previous_quantity=prev_qty,
                balance_after=batch.quantity,
                batch_number=batch.batch_number,
                reference_number=sr.return_number,
                reason=f"Approved return restock ({sr.invoice_number}): {notes}",
                performed_by=actor,
                pharmacy_id=sr.pharmacy_id,
                auto_commit=False,
            )
        else:
            ri.inspection_status = "Disposed"
            movement_repo.record_movement(
                batch_id=batch.id,
                movement_type="RETURN_DISPOSED",
                quantity_change=0,
                previous_quantity=batch.quantity,
                balance_after=batch.quantity,
                batch_number=batch.batch_number,
                reference_number=sr.return_number,
                reason=f"Return disposed after inspection ({sr.invoice_number}): {notes}",
                performed_by=actor,
                pharmacy_id=sr.pharmacy_id,
                auto_commit=False,
            )

        ri.inspection_notes = notes
        ri.inspected_by = actor
        ri.inspected_at = now
        db.add(ri)
        db.flush()

        remaining_q = db.execute(
            select(func.count(SalesReturnItem.id))
            .where(SalesReturnItem.return_id == sr.id)
            .where(SalesReturnItem.inspection_status == "Quarantined")
        ).scalar() or 0
        if remaining_q == 0:
            sr.status = "Completed"
            db.add(sr)

        db.commit()
        return {
            "return_item_id": str(ri.id),
            "return_number": sr.return_number,
            "inspection_status": ri.inspection_status,
            "batch_number": batch.batch_number,
            "current_batch_stock": batch.quantity,
            "inspected_by": actor,
            "message": f"Return item marked '{ri.inspection_status}'.",
        }
