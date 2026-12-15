"""
Verification suite for Super Admin System Revenue calculation:
- System Revenue strictly reflects confirmed paid TQM platform fees (net of refunds)
- Pharmacy retail sales are tracked separately as Total Pharmacy Sales
- Pending, failed, cancelled, refunded, and reversed platform fees are handled properly
- Partial & full refunds reduce net System Revenue
- Date range filters (today, this_week, this_month, this_year, all_time) work accurately
- SuperAdminView UI displays System Revenue card, breakdown tiles, Total Pharmacy Sales, and date filters
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from app.main_api import app
from app.core.database import SessionLocal
from app.models.batch import MedicineBatch
from app.models.pharmacy import Pharmacy, PlatformFeeTransaction
from tests.auth_helpers import make_authed_client


def test_pharmacy_sale_does_not_increase_system_revenue():
    sa = make_authed_client(app, "superadmin", "super123")
    owner = make_authed_client(app, "owner", "owner123")

    before = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()
    before_sys_rev = Decimal(str(before["total_system_revenue"]))
    before_pharm_sales = Decimal(str(before["total_pharmacy_sales"]))

    # Find an active non-expired batch in Pharmacy A
    with SessionLocal() as db:
        from datetime import date
        from app.models.medicine import Medicine
        pharm_a = db.query(Pharmacy).filter(Pharmacy.license_number == "DL-2026-MEDICARE-01").first()
        batch = (
            db.query(MedicineBatch)
            .join(Medicine, MedicineBatch.medicine_id == Medicine.id)
            .filter(
                MedicineBatch.pharmacy_id == pharm_a.id,
                MedicineBatch.is_active == True,
                MedicineBatch.quantity >= 2,
                MedicineBatch.expiry_date > date.today(),
                Medicine.prescription_required == False,
            )
            .first()
        )
        assert batch is not None, "Expected active batch in Pharmacy A"
        batch_id = str(batch.id)
        safe_unit_price = float(batch.selling_price)

    sale_res = owner.post("/api/v1/sales", json={
        "customer_name": "Revenue Separation Test",
        "customer_phone": "9876543210",
        "payment_method": "Cash",
        "discount_percent": 0,
        "tax_percent": 0,
        "items": [{"batch_id": batch_id, "quantity": 1, "unit_price": safe_unit_price}],
    })
    assert sale_res.status_code == 201, sale_res.text
    sale_total = Decimal(str(sale_res.json()["total_amount"]))

    after = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()
    after_sys_rev = Decimal(str(after["total_system_revenue"]))
    after_pharm_sales = Decimal(str(after["total_pharmacy_sales"]))

    # Pharmacy sale MUST NOT affect System Revenue, ONLY Total Pharmacy Sales
    assert after_sys_rev == before_sys_rev
    assert after["system_wide_revenue"] == before["system_wide_revenue"]
    assert after_pharm_sales == before_pharm_sales + sale_total


def test_platform_fee_lifecycle_statuses_and_refunds():
    sa = make_authed_client(app, "superadmin", "super123")
    with SessionLocal() as db:
        pharm = db.query(Pharmacy).first()
        pharm_id = str(pharm.id)

    created_ids = []
    try:
        base = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()
        base_rev = Decimal(str(base["total_system_revenue"]))
        base_sub = Decimal(str(base["system_revenue_breakdown"]["subscription_fees"]))
        base_reg = Decimal(str(base["system_revenue_breakdown"]["registration_fees"]))
        base_other = Decimal(str(base["system_revenue_breakdown"]["other_fees_total"]))
        base_pending = Decimal(str(base["system_revenue_breakdown"]["pending_platform_payments"]))
        base_refunded = Decimal(str(base["system_revenue_breakdown"]["refunded_platform_fees"]))

        # 1. Paid subscription fee (+500)
        r_sub = sa.post("/api/v1/super-admin/platform-fees", json={
            "pharmacy_id": pharm_id,
            "fee_type": "subscription",
            "amount": 500.0,
            "payment_status": "paid",
            "description": "Test sub payment",
        })
        assert r_sub.status_code == 201, r_sub.text
        sub_id = r_sub.json()["id"]
        created_ids.append(sub_id)

        # 2. Paid registration fee (+250)
        r_reg = sa.post("/api/v1/super-admin/platform-fees", json={
            "pharmacy_id": pharm_id,
            "fee_type": "registration",
            "amount": 250.0,
            "payment_status": "paid",
            "description": "Test onboarding fee",
        })
        assert r_reg.status_code == 201
        created_ids.append(r_reg.json()["id"])

        # 3. Paid platform usage fee (+150)
        r_use = sa.post("/api/v1/super-admin/platform-fees", json={
            "pharmacy_id": pharm_id,
            "fee_type": "platform_usage",
            "amount": 150.0,
            "payment_status": "paid",
            "description": "Test API usage fee",
        })
        assert r_use.status_code == 201
        created_ids.append(r_use.json()["id"])

        # 4. Pending (+400), Failed (+300), Cancelled (+200), Reversed (+100)
        for st, amt in [("pending", 400.0), ("failed", 300.0), ("cancelled", 200.0), ("reversed", 100.0)]:
            r_non = sa.post("/api/v1/super-admin/platform-fees", json={
                "pharmacy_id": pharm_id,
                "fee_type": "subscription",
                "amount": amt,
                "payment_status": st,
                "description": f"Test {st} fee",
            })
            assert r_non.status_code == 201
            created_ids.append(r_non.json()["id"])

        mid = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()
        mb = mid["system_revenue_breakdown"]
        # Only 500 + 250 + 150 = 900 added to System Revenue
        assert Decimal(str(mid["total_system_revenue"])) == base_rev + Decimal("900.00")
        assert Decimal(str(mb["subscription_fees"])) == base_sub + Decimal("500.00")
        assert Decimal(str(mb["registration_fees"])) == base_reg + Decimal("250.00")
        assert Decimal(str(mb["other_fees_total"])) == base_other + Decimal("150.00")
        # Only pending (+400) added to pending; failed/cancelled/reversed excluded from all
        assert Decimal(str(mb["pending_platform_payments"])) == base_pending + Decimal("400.00")
        assert Decimal(str(mb["refunded_platform_fees"])) == base_refunded

        # 5. Partial refund of 200 on the 500 subscription fee -> net 300, refunded +200
        r_part = sa.post(f"/api/v1/super-admin/platform-fees/{sub_id}/refund", json={
            "refund_amount": 200.0,
            "reason": "Partial billing adjustment",
        })
        assert r_part.status_code == 200, r_part.text
        assert r_part.json()["payment_status"] == "partially_refunded"
        assert Decimal(str(r_part.json()["net_amount"])) == Decimal("300.00")

        after_part = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()
        apb = after_part["system_revenue_breakdown"]
        assert Decimal(str(after_part["total_system_revenue"])) == base_rev + Decimal("700.00")
        assert Decimal(str(apb["subscription_fees"])) == base_sub + Decimal("300.00")
        assert Decimal(str(apb["refunded_platform_fees"])) == base_refunded + Decimal("200.00")

        # 6. Remaining full refund of 300 on the subscription fee -> net 0, refunded +500 total
        r_full = sa.post(f"/api/v1/super-admin/platform-fees/{sub_id}/refund", json={
            "refund_amount": 300.0,
            "reason": "Full cancellation",
        })
        assert r_full.status_code == 200
        assert r_full.json()["payment_status"] == "refunded"

        after_full = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()
        afb = after_full["system_revenue_breakdown"]
        assert Decimal(str(after_full["total_system_revenue"])) == base_rev + Decimal("400.00")
        assert Decimal(str(afb["subscription_fees"])) == base_sub
        assert Decimal(str(afb["refunded_platform_fees"])) == base_refunded + Decimal("500.00")
    finally:
        with SessionLocal() as db:
            db.query(PlatformFeeTransaction).filter(
                PlatformFeeTransaction.id.in_([uuid.UUID(i) for i in created_ids])
            ).delete(synchronize_session=False)
            db.commit()


def test_platform_revenue_date_filters_accuracy():
    sa = make_authed_client(app, "superadmin", "super123")
    now_local = datetime.now().astimezone()
    now_utc = now_local.astimezone(timezone.utc)
    # Create backdated transactions carefully across boundaries:
    # 1) Today (+100)
    # 2) Last year (-400 days) (+1000) — only in all_time
    today_tx_id = uuid.uuid4()
    old_tx_id = uuid.uuid4()

    with SessionLocal() as db:
        pharm = db.query(Pharmacy).first()
        db.add(PlatformFeeTransaction(
            id=today_tx_id,
            pharmacy_id=pharm.id,
            transaction_reference=f"PLT-TODAY-{uuid.uuid4().hex[:6].upper()}",
            fee_type="other",
            amount=Decimal("100.00"),
            refunded_amount=Decimal("0.00"),
            payment_status="paid",
            paid_at=now_utc,
            created_at=now_utc,
            recorded_by="pytest",
        ))
        old_dt = now_utc - timedelta(days=400)
        db.add(PlatformFeeTransaction(
            id=old_tx_id,
            pharmacy_id=pharm.id,
            transaction_reference=f"PLT-OLD-{uuid.uuid4().hex[:6].upper()}",
            fee_type="other",
            amount=Decimal("1000.00"),
            refunded_amount=Decimal("0.00"),
            payment_status="paid",
            paid_at=old_dt,
            created_at=old_dt,
            recorded_by="pytest",
        ))
        db.commit()

    try:
        d_today = sa.get("/api/v1/super-admin/dashboard?date_range=today").json()
        d_year = sa.get("/api/v1/super-admin/dashboard?date_range=this_year").json()
        d_all = sa.get("/api/v1/super-admin/dashboard?date_range=all_time").json()

        # Verify today's transaction is in today/this_year/all_time, while 400-day-old 1000.00 is ONLY in all_time
        assert d_all["total_system_revenue"] - d_year["total_system_revenue"] >= 1000.0
        assert d_today["total_system_revenue"] >= 100.0
        assert d_today["date_range"] == "today"
        assert d_all["date_range"] == "all_time"
    finally:
        with SessionLocal() as db:
            db.query(PlatformFeeTransaction).filter(
                PlatformFeeTransaction.id.in_([today_tx_id, old_tx_id])
            ).delete(synchronize_session=False)
            db.commit()


def test_super_admin_ui_displays_separated_revenue_and_date_filter():
    import customtkinter as ctk
    from app.ui.components import icon_factory
    from app.ui.super_admin.super_admin_view import SuperAdminView

    icon_factory._IMAGE_CACHE.clear()

    class _MockSAAPI:
        def get_super_admin_analytics(self, date_range="all_time"):
            return {
                "date_range": date_range,
                "pharmacy_performance": [
                    {
                        "pharmacy_id": "p1",
                        "name": "Piyush Lala Pharmacy",
                        "license_number": "DL-1",
                        "plan": "Enterprise",
                        "status": "active",
                        "users": 6,
                        "medicines": 12,
                        "transactions": 2,
                        "pharmacy_sales": 120.96,
                        "platform_fees_paid": 299.00,
                    }
                ],
                "registration_growth": [],
                "revenue_trend": [{"month": "2026-12", "revenue": 299.00}],
                "user_growth": [],
                "recent_pharmacies": [],
                "pending_approvals": [],
                "summary": {
                    "total_registered_pharmacies": 1,
                    "active_pharmacies": 1,
                    "total_system_users": 7,
                    "total_system_transactions": 2,
                    "total_system_revenue": 299.00,
                    "system_wide_revenue": 299.00,
                    "total_pharmacy_sales": 120.96,
                    "total_system_medicines": 12,
                    "total_system_stock_units": 500,
                    "total_active_subscriptions": 1,
                    "suspended_pharmacies": 0,
                    "pending_pharmacies": 0,
                    "pending_support_tickets": 0,
                    "registration_stats": [{"plan": "Enterprise", "count": 1}],
                    "system_revenue_breakdown": {
                        "total_system_revenue": 299.00,
                        "subscription_fees": 299.00,
                        "registration_fees": 0.00,
                        "other_fees_total": 0.00,
                        "pending_platform_payments": 50.00,
                        "refunded_platform_fees": 25.00,
                    },
                },
            }

        def list_platform_fees(self, date_range="all_time"):
            return []

        def list_pharmacies(self):
            return []

        def list_subscriptions(self):
            return []

        def list_support_tickets(self):
            return []

        def get_super_admin_audit_logs(self):
            return []

        def get_global_settings(self):
            return {}

    root = ctk.CTk()
    root.withdraw()
    try:
        view = SuperAdminView(root, _MockSAAPI())
        payload = {
            "analytics": _MockSAAPI().get_super_admin_analytics(),
            "fees": [],
            "pharmacies": [],
            "subs": [],
            "tickets": [],
            "logs": [],
            "settings": {},
        }
        view._on_data_loaded(payload)
        root.update_idletasks()

        assert view.card_rev.val_label.cget("text") == "₹299.00"
        assert view.card_pharm_sales.val_label.cget("text") == "₹120.96"
        assert view._rev_tile_labels["total_system_revenue"].cget("text") == "₹299.00"
        assert view._rev_tile_labels["subscription_fees"].cget("text") == "₹299.00"
        assert view._rev_tile_labels["pending_platform_payments"].cget("text") == "₹50.00"
        assert view._rev_tile_labels["refunded_platform_fees"].cget("text") == "₹25.00"
        assert view.seg_date_filter.get() == "All Time"
        assert "Platform Fees & Billing" in view.tabview._tab_dict
    finally:
        root.destroy()
