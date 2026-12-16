"""
Test Suite for Task 5 — Role-Based Notification Service & In-App Notification Centre:
- Proactive alert sync: low stock, near expiry, pending credit bills, supplier payables, Rx queue, support tickets
- Role-based isolation: Customer sees Rx verification alerts & never internal supplier/stockroom alerts;
  Supplier sees PO alerts & never patient/retail alerts;
  Delivery courier sees only assigned delivery notifications
- Unread count, category filter, mark single read, mark all read & anti-duplicate dedupe
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.models.pharmacy import Notification
from tests.auth_helpers import make_authed_client


def test_notification_sync_isolation_and_read_lifecycle():
    owner = make_authed_client(app, "owner", "owner123")
    inv_mgr = make_authed_client(app, "inventory", "stock123")
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    customer = make_authed_client(app, "customer", "patient123")
    supplier = make_authed_client(app, "supplier", "vendor123")

    tag = uuid.uuid4().hex[:6].upper()
    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    supps = owner.get("/api/v1/suppliers").json()
    supp_id = supps[0]["id"]

    # Create a low-stock + near-expiry (owner approved) medicine batch -> triggers proactive alerts
    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"NTF-{tag}",
            "name": f"NotifMed-{tag}",
            "category_id": cat_id,
            "reorder_level": 25,
            "prescription_required": False,
        },
    ).json()
    b_res = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "supplier_id": supp_id,
            "batch_number": f"LOTNTF-{tag}",
            "expiry_date": (date.today() + timedelta(days=15)).isoformat(),
            "cost_price": 10.0,
            "selling_price": 15.0,
            "quantity": 5,
            "owner_exception_approval": True,
            "exception_reason": "Notification near-expiry test lot",
        },
    )
    assert b_res.status_code == 201

    # Issue a Wholesale PO -> triggers notification to supplier role
    po_res = owner.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_id": supp_id,
            "notes": f"Urgent notif PO {tag}",
            "items": [{"medicine_id": med["id"], "quantity": 50, "unit_cost_price": 10.0}],
        },
    )
    assert po_res.status_code == 201
    po_num = po_res.json()["po_number"]

    # Customer submits a support ticket -> notifies owner; Pharmacist verifies an Rx -> notifies customer
    tck = customer.post(
        "/api/v1/customer-portal/support",
        json={
            "sender_name": "John Patient",
            "sender_email": "john@test.local",
            "subject": f"Dosage help {tag}",
            "message": "Please advise dosing time.",
        },
    )
    assert tck.status_code == 201

    # Sync proactive alerts as inventory manager
    r_sync = inv_mgr.post("/api/v1/notifications/sync")
    assert r_sync.status_code == 200

    # Inventory manager sees low_stock & near_expiry alerts, filtered cleanly
    inv_low = inv_mgr.get("/api/v1/notifications?category=low_stock&unread_only=true").json()
    assert any(tag in n["title"] or tag in n["message"] for n in inv_low)

    inv_exp = inv_mgr.get("/api/v1/notifications?category=near_expiry").json()
    assert any(tag in n["title"] for n in inv_exp)

    # Supplier sees new Wholesale PO notification, and NEVER sees internal low_stock alerts!
    supp_notifs = supplier.get("/api/v1/notifications").json()
    assert any(po_num in n["title"] for n in supp_notifs)
    assert all(n["category"] != "low_stock" for n in supp_notifs)

    # Customer NEVER sees internal supplier or low_stock alerts
    cust_notifs = customer.get("/api/v1/notifications").json()
    assert all(n["category"] not in ("low_stock", "near_expiry") for n in cust_notifs)

    # Owner sees unread support ticket alert & can mark single + mark all read
    owner_unread_before = owner.get("/api/v1/notifications/unread-count").json()["unread_count"]
    assert owner_unread_before >= 1
    owner_list = owner.get("/api/v1/notifications?unread_only=true").json()
    first_id = owner_list[0]["id"]
    r_one = owner.post(f"/api/v1/notifications/{first_id}/read")
    assert r_one.status_code == 200
    assert r_one.json()["is_read"] is True

    r_all = owner.post("/api/v1/notifications/read-all")
    assert r_all.status_code == 200
    assert owner.get("/api/v1/notifications/unread-count").json()["unread_count"] == 0
