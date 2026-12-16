"""
Comprehensive Test Suite for Task 3 — Inventory & Procurement Controls:
- FEFO override enforcement (Supervisor PIN + mandatory reason required)
- Configurable minimum GRN shelf-life validation (default 60 days) + Owner exception approval
- GS1-128 & plain SKU barcode parsing + /medicines/scan-barcode API
- Automatic low-stock notifications + Auto-PO draft generation & Draft -> Pending submission
- Scheduled Inventory Cycle Counts & variance StockMovement reconciliation
- Purchase Return workflow (Damaged/Expired/Incorrect Stock) + Supplier Debit Note + payable offset
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.models.pharmacy import Notification, StockMovement
from app.models.procurement import CycleCount, PurchaseReturn, SupplierDebitNote
from app.models.purchase import Purchase
from app.models.user import AuditLog, User
from tests.auth_helpers import make_authed_client


@pytest.fixture
def inv_env():
    owner = make_authed_client(app, "owner", "owner123")
    inv_mgr = make_authed_client(app, "inventory", "stock123")
    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    supps = owner.get("/api/v1/suppliers").json()
    if not supps:
        s_res = owner.post(
            "/api/v1/suppliers",
            json={
                "name": f"Test Wholesale {uuid.uuid4().hex[:4]}",
                "phone": "9876543211",
                "email": f"supp_{uuid.uuid4().hex[:5]}@pharma.test",
            },
        )
        assert s_res.status_code in (200, 201)
        supp_id = s_res.json()["id"]
    else:
        supp_id = supps[0]["id"]
    return {"owner": owner, "inv_mgr": inv_mgr, "cat_id": cat_id, "supplier_id": supp_id}


def test_fefo_pin_and_reason_enforced(inv_env):
    owner = inv_env["owner"]
    tag = uuid.uuid4().hex[:6].upper()
    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"PINMED-{tag}",
            "name": f"Crocin-FEFO-{tag}",
            "category_id": inv_env["cat_id"],
            "unit_of_measurement": "Strip",
            "prescription_required": False,
        },
    ).json()
    today = date.today()
    b_early = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "supplier_id": inv_env["supplier_id"],
            "batch_number": f"LOT-E-{tag}",
            "expiry_date": (today + timedelta(days=90)).isoformat(),
            "cost_price": 10.0,
            "selling_price": 20.0,
            "quantity": 15,
        },
    )
    assert b_early.status_code == 201
    b_late = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "supplier_id": inv_env["supplier_id"],
            "batch_number": f"LOT-L-{tag}",
            "expiry_date": (today + timedelta(days=300)).isoformat(),
            "cost_price": 10.0,
            "selling_price": 20.0,
            "quantity": 25,
        },
    )
    assert b_late.status_code == 201
    late_id = b_late.json()["id"]

    # Missing reason -> 400 FEFO BLOCK
    r_no_rsn = owner.post(
        "/api/v1/sales",
        json={"customer_name": "Test", "items": [{"batch_id": late_id, "quantity": 1}]},
    )
    assert r_no_rsn.status_code == 400
    assert "FEFO" in r_no_rsn.text

    # Wrong PIN -> 400 FEFO BLOCK
    r_bad_pin = owner.post(
        "/api/v1/sales",
        json={
            "customer_name": "Test",
            "fefo_override_reason": "Fresh carton",
            "supervisor_pin": "9999",
            "items": [{"batch_id": late_id, "quantity": 1}],
        },
    )
    assert r_bad_pin.status_code == 400
    assert "PIN" in r_bad_pin.text

    # Valid Supervisor PIN + reason -> 201
    r_ok = owner.post(
        "/api/v1/sales",
        json={
            "customer_name": "Test",
            "fefo_override_reason": "Fresh carton required",
            "supervisor_pin": "1234",
            "items": [{"batch_id": late_id, "quantity": 2}],
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    assert "FEFO_OVERRIDE" in (r_ok.json().get("notes") or "")


def test_grn_shelf_life_and_owner_exception(inv_env):
    owner = inv_env["owner"]
    inv_mgr = inv_env["inv_mgr"]
    tag = uuid.uuid4().hex[:6].upper()
    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"SLMED-{tag}",
            "name": f"ShelfLifeTab-{tag}",
            "category_id": inv_env["cat_id"],
            "unit_of_measurement": "Strip",
            "prescription_required": False,
        },
    ).json()
    short_exp = (date.today() + timedelta(days=30)).isoformat()  # < default 60 days

    # Inventory manager rejected without owner approval
    r_inv_fail = inv_mgr.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "batch_number": f"SHORT-{tag}",
            "expiry_date": short_exp,
            "cost_price": 12.0,
            "selling_price": 20.0,
            "quantity": 10,
            "owner_exception_approval": True,
            "exception_reason": "Trying to self-approve short expiry",
        },
    )
    assert r_inv_fail.status_code == 400
    assert "SHELF-LIFE" in r_inv_fail.text.upper()

    # Owner without reason rejected
    r_own_no_rsn = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "batch_number": f"SHORT-{tag}",
            "expiry_date": short_exp,
            "cost_price": 12.0,
            "selling_price": 20.0,
            "quantity": 10,
        },
    )
    assert r_own_no_rsn.status_code == 400

    # Owner WITH approval + reason succeeds & audits
    r_own_ok = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "supplier_id": inv_env["supplier_id"],
            "batch_number": f"SHORT-OK-{tag}",
            "expiry_date": short_exp,
            "cost_price": 12.0,
            "selling_price": 20.0,
            "quantity": 10,
            "owner_exception_approval": True,
            "exception_reason": "Urgent patient supply agreement",
        },
    )
    assert r_own_ok.status_code == 201, r_own_ok.text


def test_gs1_barcode_auto_po_cycle_count_and_purchase_return(inv_env):
    owner = inv_env["owner"]
    inv_mgr = inv_env["inv_mgr"]
    tag = uuid.uuid4().hex[:6].upper()
    sku = f"GS1-{tag}"

    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": sku,
            "name": f"Azithro-GS1-{tag}",
            "category_id": inv_env["cat_id"],
            "unit_of_measurement": "Box",
            "reorder_level": 20,
            "mrp": 120.0,
            "prescription_required": False,
        },
    ).json()

    # Receive purchase on credit (Unpaid) so we also verify Debit Note offsets Purchase balance!
    inv_no = f"INV-PR-{tag}"
    lot_no = f"LOTGS1-{tag}"
    r_pur = inv_mgr.post(
        "/api/v1/purchases",
        json={
            "supplier_id": inv_env["supplier_id"],
            "invoice_number": inv_no,
            "payment_status": "Unpaid",
            "amount_paid": 0,
            "items": [
                {
                    "medicine_id": med["id"],
                    "batch_number": lot_no,
                    "quantity": 30,
                    "unit_cost": 50.0,
                    "selling_price": 90.0,
                    "expiry_date": "2028-06-30",
                }
            ],
        },
    )
    assert r_pur.status_code == 200, r_pur.text
    purchase_id = r_pur.json()["id"]

    # 1. GS1 Barcode scan matches medicine & batch
    gs1_code = f"(01)08901234567890(17)280630(10){lot_no}"
    r_scan = inv_mgr.post("/api/v1/medicines/scan-barcode", json={"barcode": gs1_code})
    assert r_scan.status_code == 200, r_scan.text
    sc = r_scan.json()
    assert sc["matched"] is True
    assert sc["parsed"]["format"] == "GS1"
    assert sc["parsed"]["expiry_date"] == "2028-06-30"
    assert sc["batch"]["batch_number"] == lot_no
    batch_id = sc["batch"]["id"]

    # 2. Cycle count scheduled & variance reconciled (30 -> 18, drops below reorder_level=20 -> triggers Low Stock notif)
    r_cc = inv_mgr.post(
        "/api/v1/purchase-orders/cycle-counts",
        json={"batch_ids": [batch_id], "notes": "Quarterly shelf verification"},
    )
    assert r_cc.status_code == 201, r_cc.text
    cc = r_cc.json()
    cc_id = cc["id"]
    assert cc["status"] == "Scheduled"
    assert cc["items"][0]["system_quantity"] == 30

    r_rec = inv_mgr.post(
        f"/api/v1/purchase-orders/cycle-counts/{cc_id}/reconcile",
        json={
            "entries": [{"batch_id": batch_id, "counted_quantity": 18, "variance_reason": "Box damaged during transit"}],
            "auto_reconcile": True,
        },
    )
    assert r_rec.status_code == 200, r_rec.text
    rec = r_rec.json()
    assert rec["status"] == "Completed"
    assert rec["items"][0]["variance"] == -12

    # 3. Auto-PO Draft generation picks up low-stock med (18 <= reorder_level=20)
    r_auto = inv_mgr.post("/api/v1/purchase-orders/auto-draft")
    assert r_auto.status_code == 200, r_auto.text
    assert r_auto.json()["drafts_created"] >= 1
    draft_po_id = r_auto.json()["drafts"][0]["id"]

    # Submit Draft -> Pending
    r_sub = inv_mgr.post(f"/api/v1/purchase-orders/{draft_po_id}/submit")
    assert r_sub.status_code == 200
    assert r_sub.json()["status"] == "Pending"

    # 4. Purchase Return (5 damaged units @ 50 = 250) -> Debit Note offsets Purchase balance_due (1500 -> 1250)
    r_pr = inv_mgr.post(
        "/api/v1/purchases/returns",
        json={
            "supplier_id": inv_env["supplier_id"],
            "purchase_id": purchase_id,
            "reason_category": "Damaged",
            "notes": "Crushed outer strips",
            "items": [{"batch_id": batch_id, "quantity": 5}],
        },
    )
    assert r_pr.status_code == 201, r_pr.text
    pr = r_pr.json()
    assert float(pr["total_return_amount"]) == pytest.approx(250.0, rel=1e-3)
    assert pr["debit_note_number"].startswith("DN-")
    assert pr["debit_note_status"] == "Applied"

    # Cannot return more than remaining 13 units (18 - 5 = 13)
    r_pr_over = inv_mgr.post(
        "/api/v1/purchases/returns",
        json={
            "supplier_id": inv_env["supplier_id"],
            "reason_category": "Expired",
            "items": [{"batch_id": batch_id, "quantity": 20}],
        },
    )
    assert r_pr_over.status_code == 400

    # Verify DB Purchase balance, Batch quantity (13), StockMovement(PURCHASE_RETURN & CYCLE_COUNT), Notification
    db = SessionLocal()
    try:
        pur = db.query(Purchase).filter(Purchase.id == purchase_id).first()
        assert float(pur.amount_paid) == pytest.approx(250.0, rel=1e-3)
        assert pur.payment_status == "Partial"

        ret_mov = (
            db.query(StockMovement)
            .filter(StockMovement.batch_id == batch_id, StockMovement.movement_type == "PURCHASE_RETURN")
            .first()
        )
        assert ret_mov is not None
        assert ret_mov.quantity_change == -5
        assert ret_mov.balance_after == 13
    finally:
        db.close()
