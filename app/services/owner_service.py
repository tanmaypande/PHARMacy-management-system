import uuid
from datetime import datetime, timezone, timedelta, date
from typing import Dict, Any, List, Optional
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.pharmacy import Pharmacy, Expense
from app.models.sale import Sale, SaleItem
from app.models.purchase import Purchase
from app.models.purchase_order import PurchaseOrder
from app.models.medicine import Medicine, Category
from app.models.batch import MedicineBatch
from app.models.customer import Customer
from app.models.prescription import Prescription
from app.models.user import User, AuditLog
from app.repositories.expense_repository import ExpenseRepository
from app.repositories.pharmacy_repository import PharmacyRepository
from app.repositories.audit_repository import AuditRepository
from app.core.validators import validate_indian_mobile, validate_email_address


class OwnerService:
    def __init__(self, db: Session):
        self.db = db
        self.expense_repo = ExpenseRepository(db)
        self.pharmacy_repo = PharmacyRepository(db)
        self.audit_repo = AuditRepository(db)

    def get_business_dashboard(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = today_start.replace(day=1)
        today_date = date.today()
        soon_thresh = today_date + timedelta(days=30)

        # 1. Total Revenue
        sale_q = self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00"))).filter(Sale.payment_status == "Paid")
        today_sale_q = self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00"))).filter(
            Sale.payment_status == "Paid", Sale.created_at >= today_start
        )
        month_sale_q = self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00"))).filter(
            Sale.payment_status == "Paid", Sale.created_at >= month_start
        )
        if p_id:
            sale_q = sale_q.filter(Sale.pharmacy_id == p_id)
            today_sale_q = today_sale_q.filter(Sale.pharmacy_id == p_id)
            month_sale_q = month_sale_q.filter(Sale.pharmacy_id == p_id)

        total_revenue = sale_q.scalar() or Decimal("0.00")
        today_sales = today_sale_q.scalar() or Decimal("0.00")
        monthly_revenue = month_sale_q.scalar() or Decimal("0.00")

        # 2. Total Expenses
        total_expenses = self.expense_repo.get_total_expenses(p_id)

        # 3. Total COGS (Purchases)
        purch_q = self.db.query(func.coalesce(func.sum(Purchase.total_amount), Decimal("0.00")))
        if p_id:
            purch_q = purch_q.filter(Purchase.pharmacy_id == p_id)
        total_cogs = purch_q.scalar() or Decimal("0.00")

        net_profit = total_revenue - total_expenses

        # 4. Medicines & Low Stock
        med_q = self.db.query(Medicine).filter(Medicine.is_active == True)
        if p_id:
            med_q = med_q.filter(Medicine.pharmacy_id == p_id)
        all_meds = med_q.all()
        total_medicines = len(all_meds)

        low_stock_count = 0
        for m in all_meds:
            stock = sum(b.current_stock for b in m.batches if b.is_active and b.current_stock > 0 and b.expiry_date >= today_date)
            if stock <= m.reorder_level:
                low_stock_count += 1

        # 5. Expiring Medicines (batches expiring within 30 days)
        exp_q = self.db.query(MedicineBatch).filter(
            MedicineBatch.is_active == True,
            MedicineBatch.quantity > 0,
            MedicineBatch.expiry_date <= soon_thresh
        )
        if p_id:
            exp_q = exp_q.filter(MedicineBatch.pharmacy_id == p_id)
        expiring_medicines = exp_q.count()

        # 6. Customers
        cust_q = self.db.query(Customer)
        if p_id:
            cust_q = cust_q.filter(Customer.pharmacy_id == p_id)
        total_customers = cust_q.count()

        # 7. Pending Purchases (PurchaseOrders not yet received)
        po_q = self.db.query(PurchaseOrder).filter(PurchaseOrder.status.in_(["Pending", "Confirmed", "Shipped"]))
        if p_id:
            po_q = po_q.filter(PurchaseOrder.pharmacy_id == p_id)
        pending_purchases = po_q.count()

        # 8. Staff Count
        user_q = self.db.query(User).filter(User.is_active == True, User.role != "customer")
        if p_id:
            user_q = user_q.filter(User.pharmacy_id == p_id)
        total_employees = user_q.count()

        # 9. Pending Prescriptions
        rx_q = self.db.query(Prescription).filter(Prescription.status == "Pending")
        if p_id:
            rx_q = rx_q.filter(Prescription.pharmacy_id == p_id)
        pending_prescriptions = rx_q.count()

        # 10. Recent Employee Activity (pharmacy-scoped audit log)
        employee_activity = self.get_employee_activity(p_id, limit=10)

        # 11. Daily Sales Overview (last 14 days) & Monthly Revenue Trend (last 6 months)
        since_14d = today_start - timedelta(days=13)
        sales_q = self.db.query(Sale).filter(Sale.payment_status == "Paid")
        if p_id:
            sales_q = sales_q.filter(Sale.pharmacy_id == p_id)
        paid_sales = sales_q.order_by(Sale.created_at.desc()).all()

        daily_map: Dict[str, float] = {}
        monthly_map: Dict[str, float] = {}
        for s in paid_sales:
            if s.created_at:
                if s.created_at >= since_14d:
                    d_k = s.created_at.strftime("%m-%d")
                    daily_map[d_k] = daily_map.get(d_k, 0.0) + float(s.total_amount or 0)
                m_k = s.created_at.strftime("%Y-%m")
                monthly_map[m_k] = monthly_map.get(m_k, 0.0) + float(s.total_amount or 0)

        daily_sales_trend = [{"day": k, "amount": v} for k, v in sorted(daily_map.items())]
        monthly_revenue_trend = [{"month": k, "amount": v} for k, v in sorted(monthly_map.items())[-6:]]

        # 12. Sales by Category & Top-Selling Medicines
        cat_rev_q = (
            self.db.query(Category.name, func.coalesce(func.sum(SaleItem.subtotal), Decimal("0.00")))
            .join(Medicine, Medicine.category_id == Category.id)
            .join(SaleItem, SaleItem.medicine_id == Medicine.id)
            .join(Sale, SaleItem.sale_id == Sale.id)
            .filter(Sale.payment_status == "Paid")
        )
        if p_id:
            cat_rev_q = cat_rev_q.filter(Sale.pharmacy_id == p_id)
        sales_by_category = [
            {"category": cat_name or "General", "amount": float(val or 0)}
            for cat_name, val in cat_rev_q.group_by(Category.name).order_by(func.sum(SaleItem.subtotal).desc()).limit(6).all()
        ]

        top_med_q = (
            self.db.query(
                SaleItem.medicine_name,
                func.coalesce(func.sum(SaleItem.quantity), 0),
                func.coalesce(func.sum(SaleItem.subtotal), Decimal("0.00")),
            )
            .join(Sale, SaleItem.sale_id == Sale.id)
            .filter(Sale.payment_status == "Paid")
        )
        if p_id:
            top_med_q = top_med_q.filter(Sale.pharmacy_id == p_id)
        top_selling_medicines = [
            {"name": m_name or "Medicine", "units": int(qty or 0), "revenue": float(rev or 0)}
            for m_name, qty, rev in top_med_q.group_by(SaleItem.medicine_name).order_by(func.sum(SaleItem.subtotal).desc()).limit(6).all()
        ]

        # 13. Recent Transactions & Outstanding Payments
        all_sales_q = self.db.query(Sale)
        if p_id:
            all_sales_q = all_sales_q.filter(Sale.pharmacy_id == p_id)
        recent_tx_rows = all_sales_q.order_by(Sale.created_at.desc()).limit(8).all()
        recent_transactions = [
            {
                "invoice_number": s.invoice_number,
                "customer_name": s.customer_name or "Walk-in",
                "total_amount": float(s.total_amount or 0),
                "payment_method": s.payment_method,
                "payment_status": s.payment_status,
                "created_at": s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else "",
            }
            for s in recent_tx_rows
        ]
        pending_sales = all_sales_q.filter(Sale.payment_status.notin_(["Paid", "Refunded"])).all()
        pending_sales_amt = sum(float(s.total_amount or 0) for s in pending_sales)

        # 14. Low Stock List & Near Expiry Medicines
        low_stock_alerts = []
        for m in all_meds:
            stock = sum(b.current_stock for b in m.batches if b.is_active and b.current_stock > 0 and b.expiry_date >= today_date)
            if stock <= m.reorder_level:
                low_stock_alerts.append({
                    "name": m.name,
                    "medicine_code": m.medicine_code,
                    "stock": int(stock),
                    "reorder_level": int(m.reorder_level or 0),
                })
        low_stock_alerts = low_stock_alerts[:6]

        near_expiry_rows = exp_q.order_by(MedicineBatch.expiry_date.asc()).limit(6).all()
        near_expiry_list = [
            {
                "medicine_name": b.medicine.name if b.medicine else "Unknown",
                "batch_number": b.batch_number,
                "expiry_date": b.expiry_date.strftime("%Y-%m-%d"),
                "quantity": int(b.quantity or 0),
            }
            for b in near_expiry_rows
        ]

        # 15. Recent Purchases & Pending POs Outstanding
        recent_po_q = self.db.query(PurchaseOrder)
        if p_id:
            recent_po_q = recent_po_q.filter(PurchaseOrder.pharmacy_id == p_id)
        po_rows = recent_po_q.order_by(PurchaseOrder.order_date.desc()).limit(6).all()
        supp_ids = [po.supplier_id for po in po_rows if po.supplier_id]
        supp_map = {}
        if supp_ids:
            from app.models.supplier import Supplier
            supp_map = {s.id: s.name for s in self.db.query(Supplier).filter(Supplier.id.in_(supp_ids)).all()}
        recent_purchases = [
            {
                "po_number": po.po_number,
                "supplier_name": supp_map.get(po.supplier_id, "Distributor"),
                "total_amount": float(po.total_amount or 0),
                "status": po.status,
                "created_at": po.order_date.strftime("%Y-%m-%d") if po.order_date else "",
            }
            for po in po_rows
        ]
        open_po_amt = sum(
            float(po.total_amount or 0)
            for po in recent_po_q.filter(PurchaseOrder.status.in_(["Pending", "Confirmed", "Shipped"])).all()
        )

        return {
            "today_sales": float(today_sales),
            "monthly_revenue": float(monthly_revenue),
            "total_revenue": float(total_revenue),
            "total_expenses": float(total_expenses),
            "total_cogs": float(total_cogs),
            "net_profit": float(net_profit),
            "total_medicines": total_medicines,
            "low_stock_items": low_stock_count,
            "expiring_medicines": expiring_medicines,
            "total_customers": total_customers,
            "pending_purchases": pending_purchases,
            "total_employees": total_employees,
            "pending_prescriptions": pending_prescriptions,
            "employee_activity": employee_activity,
            "daily_sales_trend": daily_sales_trend,
            "monthly_revenue_trend": monthly_revenue_trend,
            "sales_by_category": sales_by_category,
            "top_selling_medicines": top_selling_medicines,
            "recent_transactions": recent_transactions,
            "low_stock_alerts": low_stock_alerts,
            "near_expiry_list": near_expiry_list,
            "recent_purchases": recent_purchases,
            "outstanding_payments": {
                "pending_customer_bills_count": len(pending_sales),
                "pending_customer_amount": float(pending_sales_amt),
                "open_supplier_po_count": pending_purchases,
                "open_supplier_po_amount": float(open_po_amt),
            },
        }

    def get_employee_activity(self, pharmacy_id: Optional[uuid.UUID], limit: int = 25) -> List[Dict[str, Any]]:
        query = self.db.query(AuditLog)
        if pharmacy_id:
            query = query.filter(AuditLog.pharmacy_id == pharmacy_id)
        logs = query.order_by(AuditLog.timestamp.desc()).limit(limit).all()
        return [
            {
                "id": str(l.id),
                "timestamp": l.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "username": l.username,
                "action": l.action,
                "entity_type": l.entity_type,
                "details": l.details or ""
            }
            for l in logs
        ]

    def list_expenses(self, pharmacy_id: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        expenses = self.expense_repo.list_expenses(pharmacy_id=p_id, category=category)
        return [
            {
                "id": str(e.id),
                "category": e.category,
                "amount": float(e.amount),
                "description": e.description,
                "expense_date": e.expense_date.strftime("%Y-%m-%d"),
                "recorded_by": e.recorded_by
            }
            for e in expenses
        ]

    def add_expense(
        self,
        pharmacy_id: Optional[str],
        category: str,
        amount: float,
        description: str,
        recorded_by: str = "owner"
    ) -> Dict[str, Any]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        if not p_id:
            raise ValueError("Pharmacy ID is required for recording an expense.")

        expense = Expense(
            pharmacy_id=p_id,
            category=category.strip(),
            amount=Decimal(str(amount)),
            description=description.strip(),
            recorded_by=recorded_by
        )
        created = self.expense_repo.create(expense)
        self.audit_repo.log_action(
            recorded_by,
            "ADD_EXPENSE",
            "Expense",
            str(created.id),
            f"Added {category} expense of ₹{amount:.2f}: {description}",
            pharmacy_id=p_id
        )
        return {
            "id": str(created.id),
            "category": created.category,
            "amount": float(created.amount),
            "description": created.description
        }

    def delete_expense(
        self,
        expense_id: str,
        actor_username: str = "owner",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> bool:
        exp = self.expense_repo.get_by_id(uuid.UUID(expense_id))
        if not exp:
            return False
        if pharmacy_id is not None and exp.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: expense belongs to a different pharmacy.")
        p_id = exp.pharmacy_id
        success = self.expense_repo.delete(exp.id)
        if success:
            self.audit_repo.log_action(
                actor_username,
                "DELETE_EXPENSE",
                "Expense",
                expense_id,
                "Expense deleted",
                pharmacy_id=p_id
            )
        return success

    def get_profit_and_loss(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None

        sale_q = self.db.query(func.coalesce(func.sum(Sale.total_amount), Decimal("0.00"))).filter(Sale.payment_status == "Paid")
        if p_id:
            sale_q = sale_q.filter(Sale.pharmacy_id == p_id)
        gross_sales = sale_q.scalar() or Decimal("0.00")

        purch_q = self.db.query(func.coalesce(func.sum(Purchase.total_amount), Decimal("0.00")))
        if p_id:
            purch_q = purch_q.filter(Purchase.pharmacy_id == p_id)
        cogs = purch_q.scalar() or Decimal("0.00")

        gross_margin = gross_sales - cogs
        total_expenses = self.expense_repo.get_total_expenses(p_id)
        net_profit = gross_margin - total_expenses
        margin_pct = (float(net_profit) / float(gross_sales) * 100.0) if gross_sales > 0 else 0.0

        cat_q = (
            self.db.query(Expense.category, func.sum(Expense.amount))
            .group_by(Expense.category)
        )
        if p_id:
            cat_q = cat_q.filter(Expense.pharmacy_id == p_id)
        category_breakdown = [
            {"category": cat, "amount": float(amt)}
            for cat, amt in cat_q.all()
        ]

        return {
            "gross_sales": float(gross_sales),
            "cost_of_goods_sold": float(cogs),
            "gross_margin": float(gross_margin),
            "total_expenses": float(total_expenses),
            "net_profit": float(net_profit),
            "net_margin_percentage": round(margin_pct, 2),
            "expenses_breakdown": category_breakdown
        }

    def get_pharmacy_profile(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        if not pharmacy_id:
            raise ValueError("Pharmacy ID is required.")
        p = self.pharmacy_repo.get_by_id(uuid.UUID(str(pharmacy_id)))
        if not p:
            raise ValueError("Pharmacy profile not found.")
        return {
            "id": str(p.id),
            "name": p.name,
            "license_number": p.license_number,
            "owner_name": p.owner_name,
            "phone": p.phone,
            "email": p.email,
            "address": p.address or "",
            "status": p.status,
            "subscription_plan": p.subscription_plan
        }

    def update_pharmacy_profile(
        self,
        pharmacy_id: Optional[str],
        name: str,
        phone: str,
        email: str,
        address: str,
        actor_username: str = "owner"
    ) -> Dict[str, Any]:
        if not pharmacy_id:
            raise ValueError("Pharmacy ID is required.")
        p = self.pharmacy_repo.get_by_id(uuid.UUID(str(pharmacy_id)))
        if not p:
            raise ValueError("Pharmacy profile not found.")
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Pharmacy name is required.")
        clean_phone = validate_indian_mobile(phone, required=True, field_label="Phone number")
        clean_email = validate_email_address(email, required=True, field_label="Official email")
        p.name = clean_name
        p.phone = clean_phone
        p.email = clean_email
        p.address = (address or "").strip()
        updated = self.pharmacy_repo.update(p)
        self.audit_repo.log_action(
            actor_username,
            "UPDATE_PROFILE",
            "Pharmacy",
            str(p.id),
            "Updated dispensary contact details",
            pharmacy_id=p.id
        )
        return {
            "id": str(updated.id),
            "name": updated.name,
            "phone": updated.phone,
            "email": updated.email,
            "address": updated.address
        }
