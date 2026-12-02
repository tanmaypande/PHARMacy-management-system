import uuid
from datetime import datetime, timezone, date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.models.sale import Sale, SaleItem
from app.models.batch import MedicineBatch
from app.models.medicine import Medicine
from app.models.customer import Customer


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
        customer_phone = (sale_data.get("customer_phone") or "").strip() or None
        payment_method = sale_data.get("payment_method", "Cash")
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
        running_subtotal = Decimal("0.00")
        inferred_pharmacy_id = pharmacy_id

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

            batch = (
                db.execute(
                    select(MedicineBatch)
                    .where(MedicineBatch.id == batch_uuid)
                    .with_for_update()
                )
                .scalar_one_or_none()
            )

            if not batch:
                raise ValueError(f"Inventory batch with ID {batch_uuid} does not exist.")

            if pharmacy_id is not None and batch.pharmacy_id != pharmacy_id:
                raise ValueError("Access denied: cannot dispense inventory batch belonging to another pharmacy.")

            if inferred_pharmacy_id is None and batch.pharmacy_id is not None:
                inferred_pharmacy_id = batch.pharmacy_id

            medicine = db.execute(
                select(Medicine).where(Medicine.id == batch.medicine_id)
            ).scalar_one_or_none()

            med_name = medicine.name if medicine else "Unknown Pharmaceutical"
            med_code = medicine.medicine_code if medicine else "MED-UNKNOWN"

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
            cashier_name=cashier_name,
            notes=notes,
        )
        db.add(new_sale)
        db.flush()

        from app.repositories.stock_movement_repository import StockMovementRepository
        stock_repo = StockMovementRepository(db)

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

        db.commit()
        db.refresh(new_sale)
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

        return {
            "today_revenue": float(rev),
            "today_bills_count": int(count_sales),
            "today_units_dispensed": int(units_sold),
        }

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
                "medicine_code": med.medicine_code,
                "batch_number": batch.batch_number,
                "expiry_date": str(batch.expiry_date),
                "selling_price": float(batch.selling_price),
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
    ) -> Dict[str, Any]:
        sale = cls.get_sale_by_id(db, sale_id, pharmacy_id=pharmacy_id)
        if not sale:
            raise ValueError("Sale transaction not found.")

        if sale.payment_status in ("Refunded", "Cancelled"):
            raise ValueError(f"Sale {sale.invoice_number} is already {sale.payment_status}.")

        for item in sale.items:
            batch = db.execute(
                select(MedicineBatch)
                .where(MedicineBatch.id == item.batch_id)
                .with_for_update()
            ).scalar_one_or_none()

            if batch:
                batch.quantity += item.quantity
                db.add(batch)

        sale.payment_status = "Refunded"
        sale.notes = f"{sale.notes or ''} [RETURNED by {actor}: {reason}]".strip()
        db.add(sale)
        db.commit()

        return {
            "sale_id": str(sale.id),
            "invoice_number": sale.invoice_number,
            "status": sale.payment_status,
            "refund_amount": float(sale.total_amount),
            "message": f"Successfully refunded ₹{float(sale.total_amount):.2f} and restored stock."
        }
