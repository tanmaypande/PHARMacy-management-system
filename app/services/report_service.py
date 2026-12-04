import os
import csv
import uuid
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
from typing import Dict, Any, Optional, List
from sqlalchemy import select, desc
from sqlalchemy.orm import Session
from app.models.sale import Sale, SaleItem, SalesReturn
from app.models.batch import MedicineBatch
from app.models.medicine import Medicine


class ReportService:
    def __init__(self, db: Session):
        self.db = db

    def get_sales_summary(self, days: int = 30, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        """
        Calculates collected revenue (Paid + Partial), gross profit, net returns,
        fast/slow-moving products, expiry risk, and day-by-day trend filtered by pharmacy_id.
        """
        since_date = datetime.now(timezone.utc) - timedelta(days=days)

        sales_stmt = (
            select(Sale)
            .where(Sale.created_at >= since_date, Sale.payment_status.in_(["Paid", "Partial", "Partial Refund", "Refunded"]))
            .order_by(Sale.created_at.asc())
        )
        if pharmacy_id is not None:
            sales_stmt = sales_stmt.where(Sale.pharmacy_id == pharmacy_id)

        sales = list(self.db.scalars(sales_stmt).all())

        gross_collected = Decimal("0.00")
        total_profit = Decimal("0.00")
        day_buckets: Dict[str, float] = {}
        units_by_med: Dict[str, Dict[str, Any]] = {}

        for s in sales:
            collected = s.amount_paid if s.payment_status == "Partial" else s.total_amount
            gross_collected += collected
            day_str = s.created_at.strftime("%Y-%m-%d")
            day_buckets[day_str] = day_buckets.get(day_str, 0.0) + float(collected)

            for item in s.items:
                cost = item.batch.cost_price if item.batch else Decimal("0.00")
                profit_per_unit = item.unit_price - cost
                total_profit += profit_per_unit * Decimal(item.quantity)
                mid = str(item.medicine_id)
                if mid not in units_by_med:
                    units_by_med[mid] = {
                        "medicine_id": mid,
                        "medicine_name": item.medicine_name,
                        "units_sold": 0,
                        "revenue": 0.0,
                    }
                units_by_med[mid]["units_sold"] += int(item.quantity)
                units_by_med[mid]["revenue"] = round(units_by_med[mid]["revenue"] + float(item.subtotal), 2)

        ret_stmt = select(SalesReturn).where(SalesReturn.created_at >= since_date)
        if pharmacy_id is not None:
            ret_stmt = ret_stmt.where(SalesReturn.pharmacy_id == pharmacy_id)
        returns = list(self.db.scalars(ret_stmt).all())
        refunds_total = sum((r.refund_amount for r in returns), Decimal("0.00"))
        net_revenue = max(Decimal("0.00"), gross_collected - refunds_total)

        sorted_movers = sorted(units_by_med.values(), key=lambda x: x["units_sold"], reverse=True)
        fast_moving = sorted_movers[:10]

        med_q = select(Medicine).where(Medicine.is_active.is_(True))
        if pharmacy_id is not None:
            med_q = med_q.where(Medicine.pharmacy_id == pharmacy_id)
        slow_moving: List[Dict[str, Any]] = []
        for m in self.db.scalars(med_q).all():
            stock = sum(b.quantity for b in m.batches if b.is_active) if m.batches else 0
            sold = units_by_med.get(str(m.id), {}).get("units_sold", 0)
            if stock > 0 and sold <= 2:
                slow_moving.append({"medicine_name": m.name, "units_sold": sold, "current_stock": stock})

        return {
            "period_days": days,
            "total_sales_count": len(sales),
            "gross_revenue": float(gross_collected),
            "refunds_total": float(refunds_total),
            "total_revenue": float(net_revenue),
            "total_profit": float(total_profit),
            "daily_trend": [{"date": k, "amount": v} for k, v in sorted(day_buckets.items())],
            "fast_moving_medicines": fast_moving,
            "slow_moving_medicines": slow_moving[:10],
        }

    def get_cash_closing_summary(
        self,
        target_date: Optional[date] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
        cashier_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        tgt = target_date or date.today()
        sales_stmt = select(Sale).where(Sale.payment_status.in_(["Paid", "Partial", "Partial Refund", "Refunded"]))
        if pharmacy_id is not None:
            sales_stmt = sales_stmt.where(Sale.pharmacy_id == pharmacy_id)
        if cashier_id is not None:
            sales_stmt = sales_stmt.where(Sale.cashier_id == cashier_id)

        by_method: Dict[str, float] = {}
        bills_count = 0
        gross_collected = Decimal("0.00")
        for s in self.db.scalars(sales_stmt).all():
            if s.created_at.date() != tgt:
                continue
            bills_count += 1
            amt = s.amount_paid if s.payment_status == "Partial" else s.total_amount
            gross_collected += amt
            m = s.payment_method or "Cash"
            by_method[m] = round(by_method.get(m, 0.0) + float(amt), 2)

        ret_stmt = select(SalesReturn)
        if pharmacy_id is not None:
            ret_stmt = ret_stmt.where(SalesReturn.pharmacy_id == pharmacy_id)
        cash_refunds = Decimal("0.00")
        total_refunds = Decimal("0.00")
        for r in self.db.scalars(ret_stmt).all():
            if r.created_at.date() != tgt:
                continue
            total_refunds += r.refund_amount
            if (r.refund_method or "Cash").lower() == "cash":
                cash_refunds += r.refund_amount

        cash_collected = Decimal(str(by_method.get("Cash", 0.0)))
        net_cash_drawer = max(Decimal("0.00"), cash_collected - cash_refunds)

        return {
            "date": tgt.isoformat(),
            "bills_count": bills_count,
            "gross_collected": float(gross_collected),
            "total_refunds": float(total_refunds),
            "cash_collected": float(cash_collected),
            "cash_refunds": float(cash_refunds),
            "net_cash_in_drawer": float(net_cash_drawer),
            "collections_by_method": by_method,
        }

    def get_inventory_valuation(self, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        stmt = select(MedicineBatch).where(MedicineBatch.is_active.is_(True))
        if pharmacy_id is not None:
            stmt = stmt.where(MedicineBatch.pharmacy_id == pharmacy_id)
        batches = list(self.db.scalars(stmt).all())

        today = date.today()
        near_cutoff = today + timedelta(days=30)
        total_items = len(batches)
        total_cost_val = sum(float(b.cost_price) * b.quantity for b in batches)
        total_retail_val = sum(float(b.selling_price) * b.quantity for b in batches)
        total_units = sum(b.quantity for b in batches)
        expired_units = sum(b.quantity for b in batches if b.expiry_date < today and b.quantity > 0)
        expired_cost_loss = sum(float(b.cost_price) * b.quantity for b in batches if b.expiry_date < today and b.quantity > 0)
        near_expiry_units = sum(b.quantity for b in batches if today <= b.expiry_date <= near_cutoff and b.quantity > 0)

        return {
            "total_batches": total_items,
            "total_units": total_units,
            "total_cost_value": total_cost_val,
            "total_retail_value": total_retail_val,
            "potential_margin": total_retail_val - total_cost_val,
            "expired_units": expired_units,
            "expired_cost_loss": round(expired_cost_loss, 2),
            "near_expiry_30d_units": near_expiry_units,
        }

    def export_sales_csv(self, file_path: str, days: int = 30, pharmacy_id: Optional[uuid.UUID] = None) -> str:
        since_date = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = select(Sale).where(Sale.created_at >= since_date).order_by(desc(Sale.created_at))
        if pharmacy_id is not None:
            stmt = stmt.where(Sale.pharmacy_id == pharmacy_id)

        sales = list(self.db.scalars(stmt).all())

        os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        with open(file_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Invoice Number", "Date", "Customer", "Subtotal", "Discount", "Tax", "Total Amount", "Payment Method", "Status"])
            for s in sales:
                writer.writerow([
                    s.invoice_number,
                    s.created_at.strftime("%Y-%m-%d %H:%M"),
                    s.customer_name,
                    float(s.subtotal),
                    float(s.discount_amount),
                    float(s.tax_amount),
                    float(s.total_amount),
                    s.payment_method,
                    s.payment_status
                ])
        return file_path
