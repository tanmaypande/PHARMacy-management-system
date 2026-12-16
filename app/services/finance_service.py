"""
Financial Management Service:
- Customer Udhar Khata (partial & lump-sum FIFO invoice allocation + UTR capture)
- Cashier Shift Closing & End-of-Day Z-Report Reconciliation (Sales, Refunds, Khata, Expenses)
"""
import json
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.finance import CustomerCreditPayment, ShiftClosing
from app.models.pharmacy import Expense, Notification
from app.models.sale import Sale, SalesReturn
from app.repositories.audit_repository import AuditRepository


DIGITAL_TENDERS = {"upi", "card", "credit card", "debit card", "bank transfer", "netbanking"}


def validate_utr_reference(ref: Optional[str], *, required: bool = False) -> Optional[str]:
    clean = (ref or "").strip()
    if not clean:
        if required:
            raise ValueError("Transaction reference / UTR is required for digital payment.")
        return None
    if len(clean) < 6 or len(clean) > 80 or not re.match(r"^[A-Za-z0-9\-_./]+$", clean):
        raise ValueError("Invalid UTR / transaction reference (6–80 alphanumeric, '-', '_', '.', '/' characters).")
    return clean.upper()


class KhataService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)

    def get_customer_credit_ledger(
        self,
        customer_id: uuid.UUID,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        cust = self.db.get(Customer, customer_id)
        if not cust:
            raise ValueError("Customer / patient not found.")
        if pharmacy_id is not None and cust.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to another pharmacy.")

        sales = (
            self.db.query(Sale)
            .filter(Sale.customer_id == cust.id)
            .order_by(Sale.created_at.asc())
            .all()
        )
        open_invoices: List[Dict[str, Any]] = []
        total_billed = Decimal("0.00")
        total_paid = Decimal("0.00")
        outstanding = Decimal("0.00")
        for s in sales:
            if s.payment_status in ("Refunded", "Cancelled"):
                continue
            tot = Decimal(str(s.total_amount or 0))
            paid = Decimal(str(s.amount_paid or 0))
            bal = Decimal(str(s.balance_due or 0))
            total_billed += tot
            total_paid += paid
            outstanding += bal
            if bal > Decimal("0.00"):
                open_invoices.append({
                    "id": str(s.id),
                    "invoice_number": s.invoice_number,
                    "created_at": s.created_at.strftime("%Y-%m-%d %H:%M"),
                    "total_amount": float(tot),
                    "amount_paid": float(paid),
                    "balance_due": float(bal),
                    "payment_status": s.payment_status,
                })

        payments = (
            self.db.query(CustomerCreditPayment)
            .filter(CustomerCreditPayment.customer_id == cust.id)
            .order_by(CustomerCreditPayment.paid_at.desc())
            .limit(100)
            .all()
        )
        total_khata_repaid = sum((Decimal(str(p.amount or 0)) for p in payments), Decimal("0.00"))

        return {
            "customer_id": str(cust.id),
            "customer_name": cust.name,
            "customer_phone": cust.phone or "",
            "total_billed": float(total_billed.quantize(Decimal("0.01"))),
            "total_paid": float(total_paid.quantize(Decimal("0.01"))),
            "outstanding_balance": float(outstanding.quantize(Decimal("0.01"))),
            "total_khata_repaid": float(total_khata_repaid.quantize(Decimal("0.01"))),
            "open_invoices": open_invoices,
            "payment_history": [
                {
                    "id": str(p.id),
                    "receipt_number": p.receipt_number,
                    "sale_id": str(p.sale_id) if p.sale_id else None,
                    "amount": float(p.amount),
                    "payment_method": p.payment_method,
                    "payment_reference": p.payment_reference or "",
                    "allocations": json.loads(p.allocations_json) if p.allocations_json else [],
                    "notes": p.notes or "",
                    "collected_by": p.collected_by,
                    "paid_at": p.paid_at.strftime("%Y-%m-%d %H:%M") if p.paid_at else "",
                }
                for p in payments
            ],
        }

    def record_credit_payment(
        self,
        *,
        customer_id: uuid.UUID,
        amount: float,
        payment_method: str = "Cash",
        payment_reference: Optional[str] = None,
        sale_id: Optional[str] = None,
        notes: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "cashier",
        require_utr_on_digital: bool = False,
    ) -> Dict[str, Any]:
        cust = self.db.get(Customer, customer_id)
        if not cust:
            raise ValueError("Customer / patient not found.")
        if pharmacy_id is not None and cust.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: customer belongs to another pharmacy.")
        resolved_p_id = pharmacy_id or cust.pharmacy_id

        pay_amt = Decimal(str(amount or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if pay_amt <= Decimal("0.00"):
            raise ValueError("Khata repayment amount must be greater than zero.")

        clean_method = (payment_method or "Cash").strip() or "Cash"
        clean_ref = validate_utr_reference(
            payment_reference,
            required=(require_utr_on_digital and clean_method.lower() in DIGITAL_TENDERS),
        )
        if clean_ref:
            dup = (
                self.db.query(CustomerCreditPayment.id)
                .filter(
                    CustomerCreditPayment.pharmacy_id == resolved_p_id,
                    CustomerCreditPayment.payment_reference == clean_ref,
                )
                .first()
            )
            if dup:
                raise ValueError(f"Duplicate UTR / transaction reference '{clean_ref}' already recorded.")

        # Fetch open invoices FIFO (strictly locked for update)
        q = (
            select(Sale)
            .where(
                Sale.customer_id == cust.id,
                Sale.pharmacy_id == resolved_p_id,
                Sale.balance_due > Decimal("0.00"),
                ~Sale.payment_status.in_(["Refunded", "Cancelled"]),
            )
            .order_by(Sale.created_at.asc())
            .with_for_update()
        )
        if sale_id:
            q = q.where(Sale.id == uuid.UUID(str(sale_id)))
        open_sales = list(self.db.scalars(q).unique().all())
        if not open_sales:
            raise ValueError("No unpaid/partial credit balance found for the selected customer/invoice.")

        total_due = sum((Decimal(str(s.balance_due)) for s in open_sales), Decimal("0.00")).quantize(Decimal("0.01"))
        if pay_amt > total_due:
            raise ValueError(
                f"Payment ₹{float(pay_amt):.2f} exceeds remaining credit balance ₹{float(total_due):.2f}."
            )

        remaining_to_apply = pay_amt
        allocations: List[Dict[str, Any]] = []
        primary_sale_id: Optional[uuid.UUID] = None
        for s in open_sales:
            if remaining_to_apply <= Decimal("0.00"):
                break
            due = Decimal(str(s.balance_due)).quantize(Decimal("0.01"))
            applied = min(due, remaining_to_apply).quantize(Decimal("0.01"))
            s.amount_paid = (Decimal(str(s.amount_paid or 0)) + applied).quantize(Decimal("0.01"))
            s.balance_due = max(Decimal("0.00"), (due - applied).quantize(Decimal("0.01")))
            s.payment_status = "Paid" if s.balance_due == Decimal("0.00") else "Partial"
            if clean_ref and not s.payment_reference:
                s.payment_reference = clean_ref
                s.payment_verified = True
                s.payment_verified_by = actor_username
                s.payment_verified_at = datetime.now(timezone.utc)
            if primary_sale_id is None:
                primary_sale_id = s.id
            allocations.append({
                "sale_id": str(s.id),
                "invoice_number": s.invoice_number,
                "applied_amount": float(applied),
                "remaining_invoice_due": float(s.balance_due),
            })
            remaining_to_apply = (remaining_to_apply - applied).quantize(Decimal("0.01"))

        receipt_no = f"KHATA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
        rec = CustomerCreditPayment(
            pharmacy_id=resolved_p_id,
            customer_id=cust.id,
            sale_id=primary_sale_id if len(allocations) == 1 else None,
            receipt_number=receipt_no,
            amount=pay_amt,
            payment_method=clean_method,
            payment_reference=clean_ref,
            allocations_json=json.dumps(allocations),
            notes=(notes or "").strip() or None,
            collected_by=actor_username,
        )
        self.db.add(rec)
        self.db.add(
            Notification(
                pharmacy_id=resolved_p_id,
                recipient_role="cashier",
                title=f"Khata Payment: {receipt_no}",
                message=f"Collected ₹{float(pay_amt):.2f} ({clean_method}) from {cust.name}. Remaining credit: ₹{float(total_due - pay_amt):.2f}.",
                is_read=False,
            )
        )
        self.db.commit()
        self.db.refresh(rec)
        self.audit.log_action(
            actor_username,
            "KHATA_CREDIT_PAYMENT",
            "CustomerCreditPayment",
            str(rec.id),
            f"{receipt_no}: ₹{float(pay_amt):.2f} via {clean_method} for {cust.name} across {len(allocations)} invoice(s)",
            pharmacy_id=resolved_p_id,
        )
        return {
            "id": str(rec.id),
            "receipt_number": rec.receipt_number,
            "customer_id": str(cust.id),
            "customer_name": cust.name,
            "amount": float(pay_amt),
            "payment_method": clean_method,
            "payment_reference": clean_ref,
            "allocations": allocations,
            "previous_balance": float(total_due),
            "remaining_balance": float(max(Decimal("0.00"), total_due - pay_amt)),
            "paid_at": rec.paid_at.strftime("%Y-%m-%d %H:%M"),
        }


class ShiftClosingService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditRepository(db)

    @staticmethod
    def _serialize_shift(sc: ShiftClosing) -> Dict[str, Any]:
        return {
            "id": str(sc.id),
            "report_number": sc.report_number,
            "shift_date": sc.shift_date.isoformat(),
            "cashier_id": str(sc.cashier_id) if sc.cashier_id else None,
            "cashier_username": sc.cashier_username,
            "opening_cash": float(sc.opening_cash),
            "cash_sales": float(sc.cash_sales),
            "digital_sales": float(sc.digital_sales),
            "khata_cash_collections": float(sc.khata_cash_collections),
            "cash_refunds": float(sc.cash_refunds),
            "total_refunds": float(sc.total_refunds),
            "cash_expenses": float(sc.cash_expenses),
            "expected_closing_cash": float(sc.expected_closing_cash),
            "actual_counted_cash": float(sc.actual_counted_cash),
            "cash_variance": float(sc.cash_variance),
            "bills_count": int(sc.bills_count or 0),
            "collections_by_method": json.loads(sc.collections_by_method_json) if sc.collections_by_method_json else {},
            "status": sc.status,
            "notes": sc.notes or "",
            "closed_by": sc.closed_by,
            "verified_by": sc.verified_by or "",
            "closed_at": sc.closed_at.strftime("%Y-%m-%d %H:%M") if sc.closed_at else "",
        }

    def compute_shift_totals(
        self,
        *,
        target_date: Optional[date] = None,
        opening_cash: float = 0.0,
        cash_expenses_override: Optional[float] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        tgt = target_date or date.today()
        sales_stmt = select(Sale).where(~Sale.payment_status.in_(["Cancelled"]))
        if pharmacy_id is not None:
            sales_stmt = sales_stmt.where(Sale.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            sales_stmt = sales_stmt.where(Sale.cashier_id == cashier_id)

        by_method: Dict[str, float] = {}
        cash_sales = Decimal("0.00")
        digital_sales = Decimal("0.00")
        bills_count = 0

        for s in self.db.scalars(sales_stmt).all():
            if s.created_at.date() != tgt:
                continue
            bills_count += 1
            # Effective net collected at POS (cap cash collected by grand total so change returned isn't double-counted)
            raw_paid = Decimal(str(s.amount_paid or 0))
            tot = Decimal(str(s.total_amount or 0))
            collected = min(raw_paid, tot) if raw_paid > Decimal("0.00") else Decimal("0.00")
            m = (s.payment_method or "Cash").strip()
            by_method[m] = round(by_method.get(m, 0.0) + float(collected), 2)
            if m.lower() == "cash":
                cash_sales += collected
            else:
                digital_sales += collected

        khata_stmt = select(CustomerCreditPayment)
        if pharmacy_id is not None:
            khata_stmt = khata_stmt.where(CustomerCreditPayment.pharmacy_id == pharmacy_id)
        khata_cash = Decimal("0.00")
        for kp in self.db.scalars(khata_stmt).all():
            if kp.paid_at.date() != tgt:
                continue
            if (kp.payment_method or "Cash").lower() == "cash":
                khata_cash += Decimal(str(kp.amount or 0))

        ret_stmt = select(SalesReturn)
        if pharmacy_id is not None:
            ret_stmt = ret_stmt.where(SalesReturn.pharmacy_id == pharmacy_id)
        cash_refunds = Decimal("0.00")
        total_refunds = Decimal("0.00")
        for r in self.db.scalars(ret_stmt).all():
            if r.created_at.date() != tgt:
                continue
            if cashier_id is not None and r.sale_id:
                orig_sale = self.db.get(Sale, r.sale_id)
                if orig_sale and orig_sale.cashier_id != cashier_id:
                    continue
            amt = Decimal(str(r.refund_amount or 0))
            total_refunds += amt
            if (r.refund_method or "Cash").lower() == "cash":
                cash_refunds += amt

        if cash_expenses_override is not None:
            cash_exp = Decimal(str(cash_expenses_override)).quantize(Decimal("0.01"))
        else:
            exp_stmt = select(Expense)
            if pharmacy_id is not None:
                exp_stmt = exp_stmt.where(Expense.pharmacy_id == pharmacy_id)
            cash_exp = Decimal("0.00")
            for ex in self.db.scalars(exp_stmt).all():
                if ex.expense_date.date() == tgt:
                    cash_exp += Decimal(str(ex.amount or 0))

        open_dec = Decimal(str(opening_cash or 0)).quantize(Decimal("0.01"))
        expected_closing = (open_dec + cash_sales + khata_cash - cash_refunds - cash_exp).quantize(Decimal("0.01"))

        return {
            "shift_date": tgt.isoformat(),
            "bills_count": bills_count,
            "opening_cash": float(open_dec),
            "cash_sales": float(cash_sales.quantize(Decimal("0.01"))),
            "digital_sales": float(digital_sales.quantize(Decimal("0.01"))),
            "khata_cash_collections": float(khata_cash.quantize(Decimal("0.01"))),
            "cash_refunds": float(cash_refunds.quantize(Decimal("0.01"))),
            "total_refunds": float(total_refunds.quantize(Decimal("0.01"))),
            "cash_expenses": float(cash_exp.quantize(Decimal("0.01"))),
            "expected_closing_cash": float(expected_closing),
            "collections_by_method": by_method,
        }

    def close_shift_z_report(
        self,
        *,
        pharmacy_id: uuid.UUID,
        cashier_id: Optional[uuid.UUID],
        cashier_username: str,
        target_date: Optional[date] = None,
        opening_cash: float = 0.0,
        actual_counted_cash: float = 0.0,
        cash_expenses: Optional[float] = None,
        notes: Optional[str] = None,
        scope_to_cashier: bool = True,
    ) -> Dict[str, Any]:
        open_dec = Decimal(str(opening_cash or 0))
        counted_dec = Decimal(str(actual_counted_cash or 0))
        if open_dec < Decimal("0.00") or counted_dec < Decimal("0.00"):
            raise ValueError("Opening float and actual counted cash cannot be negative.")
        if cash_expenses is not None and Decimal(str(cash_expenses)) < Decimal("0.00"):
            raise ValueError("Cash expenses cannot be negative.")

        summary = self.compute_shift_totals(
            target_date=target_date,
            opening_cash=float(open_dec),
            cash_expenses_override=cash_expenses,
            pharmacy_id=pharmacy_id,
            cashier_id=cashier_id if scope_to_cashier else None,
        )
        expected = Decimal(str(summary["expected_closing_cash"])).quantize(Decimal("0.01"))
        variance = (counted_dec - expected).quantize(Decimal("0.01"))
        rep_no = f"ZREP-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"

        sc = ShiftClosing(
            pharmacy_id=pharmacy_id,
            cashier_id=cashier_id if scope_to_cashier else None,
            cashier_username=cashier_username,
            report_number=rep_no,
            shift_date=date.fromisoformat(summary["shift_date"]),
            opening_cash=Decimal(str(summary["opening_cash"])),
            cash_sales=Decimal(str(summary["cash_sales"])),
            digital_sales=Decimal(str(summary["digital_sales"])),
            khata_cash_collections=Decimal(str(summary["khata_cash_collections"])),
            cash_refunds=Decimal(str(summary["cash_refunds"])),
            total_refunds=Decimal(str(summary["total_refunds"])),
            cash_expenses=Decimal(str(summary["cash_expenses"])),
            expected_closing_cash=expected,
            actual_counted_cash=counted_dec.quantize(Decimal("0.01")),
            cash_variance=variance,
            bills_count=summary["bills_count"],
            collections_by_method_json=json.dumps(summary["collections_by_method"]),
            status="Closed",
            notes=(notes or "").strip() or None,
            closed_by=cashier_username,
        )
        self.db.add(sc)
        self.db.add(
            Notification(
                pharmacy_id=pharmacy_id,
                recipient_role="owner",
                title=f"Shift Z-Report Closed: {rep_no}",
                message=f"{cashier_username} closed shift {summary['shift_date']}. Expected ₹{float(expected):.2f}, Counted ₹{float(counted_dec):.2f}, Variance ₹{float(variance):+.2f}.",
                is_read=False,
            )
        )
        self.db.commit()
        self.db.refresh(sc)
        self.audit.log_action(
            cashier_username,
            "CLOSE_SHIFT_Z_REPORT",
            "ShiftClosing",
            str(sc.id),
            f"{rep_no} closed: Expected=₹{float(expected):.2f}, Actual=₹{float(counted_dec):.2f}, Var=₹{float(variance):+.2f}",
            pharmacy_id=pharmacy_id,
        )
        return self._serialize_shift(sc)

    def list_z_reports(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(ShiftClosing)
        if pharmacy_id is not None:
            q = q.filter(ShiftClosing.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            q = q.filter(ShiftClosing.cashier_id == cashier_id)
        rows = q.order_by(ShiftClosing.closed_at.desc()).limit(100).all()
        return [self._serialize_shift(r) for r in rows]

    def verify_z_report(
        self,
        report_id: str,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        actor_username: str = "owner",
    ) -> Dict[str, Any]:
        sc = self.db.get(ShiftClosing, uuid.UUID(str(report_id)))
        if not sc:
            raise ValueError("Z-Report not found.")
        if pharmacy_id is not None and sc.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied.")
        sc.status = "Verified"
        sc.verified_by = actor_username
        sc.verified_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(sc)
        self.audit.log_action(
            actor_username, "VERIFY_Z_REPORT", "ShiftClosing", str(sc.id), f"Verified {sc.report_number}", pharmacy_id=sc.pharmacy_id
        )
        return self._serialize_shift(sc)
