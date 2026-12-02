"""
Mandatory Cross-Module & Stock Management Verification Suite:
1. Owner Employee Creation (Cashier, Pharmacist, Inventory Manager) + Duplicate/Validation + Login
2. Medicine -> Inventory Synchronization (new medicine visible in inventory register at 0 stock)
3. Add Stock (+50), Increase Existing Stock (+25), Reduce Stock (-10), Negative-Stock Prevention & History
4. Cashier POS Bill Creation (5 units), Inventory Deduction, Insufficient Stock Block & Permission Guards
"""
import uuid
from datetime import date, timedelta
from fastapi.testclient import TestClient

from app.main_api import app
from app.core.database import SessionLocal
from app.models.batch import MedicineBatch
from app.models.user import User
from tests.auth_helpers import make_authed_client, login_and_get_token


def test_mandatory_owner_employees_medicine_stock_cashier_workflow():
    owner = make_authed_client(app, "owner", "owner123")
    uid = uuid.uuid4().hex[:6]

    created_user_ids = []
    created_logins = {}
    try:
        # 1. Owner creates Pharmacist, Cashier, Inventory Manager
        for idx, role in enumerate(("pharmacist", "cashier", "inventory_manager"), start=1):
            uname = f"emp_{role[:4]}_{uid}_{idx}"
            email = f"{uname}@medicare.test"
            pw = f"EmpPass{idx}99!"
            res = owner.post(
                "/api/v1/auth/users",
                json={
                    "username": uname,
                    "full_name": f"Test {role.title()} {uid}",
                    "email": email,
                    "phone": f"987654321{idx}",
                    "password": pw,
                    "role": role,
                    "address": f"Counter Wing {idx}",
                    "is_active": True,
                },
            )
            assert res.status_code == 200, res.text
            u = res.json()
            assert u["role"] == role
            assert u["email"] == email
            assert u["address"] == f"Counter Wing {idx}"
            created_user_ids.append(u["id"])
            created_logins[role] = (uname, pw)

            # Duplicate email must fail cleanly (409)
            dup_res = owner.post(
                "/api/v1/auth/users",
                json={
                    "username": f"dup_{uname}",
                    "full_name": "Duplicate Email Check",
                    "email": email,
                    "phone": "9876500000",
                    "password": "Password123!",
                    "role": role,
                },
            )
            assert dup_res.status_code == 409

        # Invalid email/mobile rejected cleanly (400)
        bad_res = owner.post(
            "/api/v1/auth/users",
            json={
                "username": f"bad_{uid}",
                "full_name": "Bad Contact",
                "email": "not-an-email",
                "phone": "12",
                "password": "Password123!",
                "role": "cashier",
            },
        )
        assert bad_res.status_code == 400

        # Verify employee login & persistence across fresh session/client
        inv_uname, inv_pw = created_logins["inventory_manager"]
        cash_uname, cash_pw = created_logins["cashier"]
        inv_mgr = make_authed_client(app, inv_uname, inv_pw)
        cashier = make_authed_client(app, cash_uname, cash_pw)
        assert cashier.get("/api/v1/sales/cashier/dashboard").status_code == 200

        # 2. Inventory Manager adds a new medicine -> appears immediately in Inventory Register
        cat_res = owner.post("/api/v1/categories", json={"name": f"SyncCat {uid}"})
        assert cat_res.status_code in (200, 201), cat_res.text
        cat_id = cat_res.json()["id"]

        sku = f"SYNC-{uid.upper()}"
        med_res = inv_mgr.post(
            "/api/v1/medicines",
            json={
                "medicine_code": sku,
                "name": f"SyncAmox 500 {uid}",
                "generic_name": "Amoxicillin",
                "category_id": cat_id,
                "manufacturer": "Cipla",
                "unit_of_measurement": "Tablets",
                "reorder_level": 10,
                "prescription_required": False,
                "is_active": True,
            },
        )
        assert med_res.status_code == 201, med_res.text
        med_id = med_res.json()["id"]

        reg_before = inv_mgr.get("/api/v1/batches/register").json()
        sync_rows = [r for r in reg_before if str(r.get("medicine_id")) == med_id]
        assert len(sync_rows) == 1
        assert sync_rows[0]["quantity"] == 0
        assert sync_rows[0]["stock_status"] == "Out-of-Stock"

        # 3. Add stock of 50 units via /api/v1/batches/add-stock
        lot_no = f"LOT-{uid.upper()}"
        exp_date = (date.today() + timedelta(days=365)).isoformat()
        add1 = inv_mgr.post(
            "/api/v1/batches/add-stock",
            json={
                "medicine_id": med_id,
                "batch_number": lot_no,
                "quantity_to_add": 50,
                "cost_price": 12.00,
                "selling_price": 20.00,
                "manufacturing_date": (date.today() - timedelta(days=30)).isoformat(),
                "expiry_date": exp_date,
                "supplier_name": "Apex Pharma Distributors",
                "purchase_reference": f"PO-{uid}",
                "stock_entry_date": date.today().isoformat(),
                "notes": "Initial shipment 50 units",
            },
        )
        assert add1.status_code == 200, add1.text
        batch_data = add1.json()
        batch_id = batch_data["id"]
        assert batch_data["quantity"] == 50

        # 4. Add stock again (+25) -> increases existing batch from 50 to 75
        add2 = inv_mgr.post(
            "/api/v1/batches/add-stock",
            json={
                "medicine_id": med_id,
                "batch_id": batch_id,
                "batch_number": lot_no,
                "quantity_to_add": 25,
                "cost_price": 12.00,
                "selling_price": 20.00,
                "purchase_reference": f"PO-{uid}-2",
                "notes": "Top-up shipment 25 units",
            },
        )
        assert add2.status_code == 200, add2.text
        assert add2.json()["quantity"] == 75

        # Reject invalid zero quantity add
        bad_add = inv_mgr.post(
            "/api/v1/batches/add-stock",
            json={"medicine_id": med_id, "batch_id": batch_id, "quantity_to_add": 0, "cost_price": 12.0},
        )
        assert bad_add.status_code == 422

        # 5. Reduce stock by 10 with reason -> 75 -> 65; prevent negative stock
        red_ok = inv_mgr.post(
            "/api/v1/batches/reduce-stock",
            json={"batch_id": batch_id, "quantity_to_reduce": 10, "reason": "Damaged outer carton"},
        )
        assert red_ok.status_code == 200, red_ok.text
        assert red_ok.json()["new_stock"] == 65

        red_fail = inv_mgr.post(
            "/api/v1/batches/reduce-stock",
            json={"batch_id": batch_id, "quantity_to_reduce": 500, "reason": "Over reduction check"},
        )
        assert red_fail.status_code == 400

        # 6. Cashier permission checks: blocked from adding medicines or adding stock
        assert cashier.post("/api/v1/batches/add-stock", json={"medicine_id": med_id, "quantity_to_add": 5}).status_code == 403
        assert cashier.post("/api/v1/medicines", json={"medicine_code": "HACK9", "name": "Hack", "category_id": cat_id}).status_code == 403

        # 7. Cashier creates bill for 5 units -> inventory decreases 65 -> 60; invoice saved in history
        sale_res = cashier.post(
            "/api/v1/sales",
            json={
                "customer_name": "Walk-in QA Patient",
                "payment_method": "Cash",
                "discount_percent": 0,
                "tax_percent": 5,
                "amount_paid": 105.00,
                "items": [{"batch_id": batch_id, "quantity": 5}],
            },
        )
        assert sale_res.status_code == 201, sale_res.text
        sale = sale_res.json()
        assert float(sale["total_amount"]) == 105.00  # 5 * 20.00 + 5% GST = 105.00
        assert sale["payment_status"] == "Paid"

        # Insufficient stock blocked cleanly (400)
        insuff = cashier.post(
            "/api/v1/sales",
            json={
                "customer_name": "Excess Order",
                "payment_method": "Cash",
                "items": [{"batch_id": batch_id, "quantity": 999}],
            },
        )
        assert insuff.status_code == 400
        assert "insufficient stock" in insuff.json()["detail"].lower()

        # Verify database persistence directly in a fresh SessionLocal
        with SessionLocal() as db:
            persisted_batch = db.get(MedicineBatch, uuid.UUID(batch_id))
            assert persisted_batch is not None
            assert persisted_batch.quantity == 60

        # Verify invoice appears in Cashier's history & movement audit contains full trail
        hist_ids = {s["id"] for s in cashier.get("/api/v1/sales?limit=50").json()}
        assert sale["id"] in hist_ids

        movements = inv_mgr.get(f"/api/v1/purchase-orders/inventory/movements?batch_id={batch_id}").json()
        mv_types = [m["movement_type"] for m in movements]
        assert "STOCK_IN" in mv_types
        assert "STOCK_OUT" in mv_types
        assert "SALE" in mv_types
        assert all("previous_quantity" in m and "balance_after" in m for m in movements)
    finally:
        for uid_str in created_user_ids:
            owner.delete(f"/api/v1/auth/users/{uid_str}")
