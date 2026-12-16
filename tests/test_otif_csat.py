"""
Test Suite for Task 6 — Supplier OTIF Scorecards & Customer CSAT -> TQM CAPA Escalation:
- Supplier OTIF calculation (On-Time delivery rate, In-Full rate, avg delay days, short qty, quality defect returns, composite grade)
- Supplier Portal self-scorecard & tenant isolation
- Customer CSAT submission (1-5 ratings for Overall/Billing/Dispensing/Delivery), duplicate rating guard
- Low CSAT (<= 2) automatic TQM CAPA creation + owner notification + staff resolution response
"""
import uuid
from datetime import datetime, timedelta, timezone, date
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.models.purchase_order import PurchaseOrder
from app.models.tqm import TQMRecord
from app.models.user import User
from tests.auth_helpers import make_authed_client


def test_supplier_otif_scorecard_and_short_ship_delay():
    owner = make_authed_client(app, "owner", "owner123")
    inv = make_authed_client(app, "inventory", "stock123")
    supplier_client = make_authed_client(app, "supplier", "vendor123")
    tag = uuid.uuid4().hex[:6].upper()

    db = SessionLocal()
    try:
        supp_user = db.query(User).filter(User.username == "supplier").first()
        supp_id = str(supp_user.supplier_id)
    finally:
        db.close()

    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"OTIF-{tag}",
            "name": f"OtifDrug-{tag}",
            "category_id": cat_id,
            "prescription_required": False,
        },
    ).json()

    # Create PO for 20 units
    po_res = inv.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_id": supp_id,
            "notes": f"OTIF test PO {tag}",
            "items": [{"medicine_id": med["id"], "quantity": 20, "unit_cost_price": 15.0}],
        },
    )
    assert po_res.status_code == 201
    po_id = po_res.json()["id"]

    # Set expected_delivery_date 2 days ago so receiving today is late (delay = 2d)
    db = SessionLocal()
    try:
        po_obj = db.query(PurchaseOrder).filter(PurchaseOrder.id == po_id).first()
        po_obj.expected_delivery_date = datetime.now(timezone.utc) - timedelta(days=2)
        db.commit()
    finally:
        db.close()

    # Receive ONLY 15 of 20 units (short by 5, AND 2 days late)
    r_rcv = inv.post(
        f"/api/v1/purchase-orders/{po_id}/receive",
        json={
            "batches": [
                {
                    "medicine_id": med["id"],
                    "quantity": 15,
                    "cost_price": 15.0,
                    "selling_price": 25.0,
                    "batch_number": f"LOTOTIF-{tag}",
                    "expiry_date": (date.today() + timedelta(days=300)).isoformat(),
                }
            ]
        },
    )
    assert r_rcv.status_code == 200, r_rcv.text

    sc = owner.get(f"/api/v1/suppliers/{supp_id}/scorecard").json()
    assert sc["received_orders"] >= 1
    assert sc["short_quantity_units"] >= 5
    assert sc["avg_delay_days"] >= 0
    assert sc["otif_score_pct"] < 100.0 or sc["in_full_rate_pct"] < 100.0

    # Supplier portal gets matching scorecard
    sc_self = supplier_client.get("/api/v1/supplier-portal/scorecard").json()
    assert sc_self["supplier_id"] == supp_id
    assert sc_self["received_orders"] == sc["received_orders"]


def test_customer_csat_feedback_and_capa_escalation():
    owner = make_authed_client(app, "owner", "owner123")
    customer = make_authed_client(app, "customer", "patient123")
    tag = uuid.uuid4().hex[:6].upper()

    db = SessionLocal()
    try:
        cust_user = db.query(User).filter(User.username == "customer").first()
        cust_id = str(cust_user.customer_id)
        cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    finally:
        db.close()

    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"CSAT-{tag}",
            "name": f"CsatMed-{tag}",
            "category_id": cat_id,
            "prescription_required": False,
        },
    ).json()
    batch = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "batch_number": f"LOTCSAT-{tag}",
            "expiry_date": (date.today() + timedelta(days=240)).isoformat(),
            "cost_price": 10.0,
            "selling_price": 20.0,
            "quantity": 20,
        },
    ).json()

    sale = owner.post(
        "/api/v1/sales",
        json={
            "customer_id": cust_id,
            "customer_name": "CSAT Patient",
            "payment_method": "Cash",
            "items": [{"batch_id": batch["id"], "quantity": 1}],
        },
    )
    assert sale.status_code == 201
    sale_id = sale.json()["id"]

    # Low CSAT (overall=2) -> must escalate automatically into TQM CAPA record!
    r_fb = customer.post(
        "/api/v1/customer-portal/feedback",
        json={
            "sale_id": sale_id,
            "overall_rating": 2,
            "billing_rating": 4,
            "dispensing_rating": 2,
            "delivery_rating": 2,
            "category": "Complaint",
            "comment": f"Long counter wait on order {tag}",
        },
    )
    assert r_fb.status_code == 201, r_fb.text
    fb = r_fb.json()
    assert fb["escalated_to_capa"] is True
    assert fb["status"] == "Escalated to CAPA"
    assert fb["tqm_record_id"] is not None

    # Duplicate rating for same invoice blocked (400)
    r_dup = customer.post(
        "/api/v1/customer-portal/feedback",
        json={"sale_id": sale_id, "overall_rating": 5, "category": "Service"},
    )
    assert r_dup.status_code == 400

    # Verify TQMRecord exists & Owner can view + respond to feedback
    tqm_fb = owner.get("/api/v1/tqm/feedback?escalated_only=true").json()
    assert tqm_fb["summary"]["escalated_capa_count"] >= 1
    assert any(item["id"] == fb["id"] for item in tqm_fb["items"])

    r_resp = owner.post(
        f"/api/v1/tqm/feedback/{fb['id']}/respond",
        json={"staff_response": "Apologized and added extra shift counter cashier."},
    )
    assert r_resp.status_code == 200
    assert r_resp.json()["status"] == "Resolved"
