"""
Phase-7 Real-World Pharmacy Audit Scenarios & Security/Clinical Regression Suite.
Verifies all 10 end-to-end pharmacist operational workflows and audit fixes (AUDIT-001..AUDIT-018).
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.core.security import hash_password, verify_password, needs_rehash
from app.models.pharmacy import Pharmacy
from app.models.medicine import Category, Medicine
from app.models.batch import MedicineBatch
from app.models.user import AuditLog
from tests.auth_helpers import make_authed_client


def _owner_client():
    return make_authed_client(app, "owner", "owner123")


def _get_medicare_category_id(owner_client):
    cats = owner_client.get("/api/v1/categories").json()
    assert cats, "Expected at least one category in seeded pharmacy"
    return cats[0]["id"]


def test_scenario_01_new_medicine_clinical_fields_and_alternatives():
    """Scenario 1: Register new Rx medicine with strength/HSN/GST/MRP, detect duplicate brand+strength, find alternatives."""
    owner = _owner_client()
    cat_id = _get_medicare_category_id(owner)
    tag = uuid.uuid4().hex[:6].upper()
    salt = f"Cefixime-{tag}"

    med1 = owner.post("/api/v1/medicines", json={
        "medicine_code": f"TAX-{tag}-A",
        "name": f"Taxim-O-{tag}",
        "generic_name": salt,
        "category_id": cat_id,
        "manufacturer": "Alkem",
        "strength": "200mg",
        "composition": f"{salt} Trihydrate",
        "dosage_form": "Tablet",
        "hsn_code": "300420",
        "gst_rate": 12.0,
        "mrp": 120.00,
        "storage_instructions": "Store below 25C",
        "unit_of_measurement": "Strip",
        "reorder_level": 10,
        "prescription_required": True,
    })
    assert med1.status_code == 201, med1.text
    m1 = med1.json()
    assert m1["strength"] == "200mg"
    assert m1["hsn_code"] == "300420"
    assert float(m1["mrp"]) == 120.00

    # Duplicate brand + strength within same pharmacy blocked (409)
    dup = owner.post("/api/v1/medicines", json={
        "medicine_code": f"TAX-{tag}-DUP",
        "name": f"Taxim-O-{tag}",
        "generic_name": salt,
        "category_id": cat_id,
        "strength": "200mg",
        "unit_of_measurement": "Strip",
    })
    assert dup.status_code == 409

    # Register alternative brand with identical generic salt
    med2 = owner.post("/api/v1/medicines", json={
        "medicine_code": f"ZIF-{tag}-B",
        "name": f"Zifi-{tag}",
        "generic_name": salt,
        "category_id": cat_id,
        "strength": "200mg",
        "unit_of_measurement": "Strip",
    })
    assert med2.status_code == 201, med2.text

    alts = owner.get(f"/api/v1/medicines/{m1['id']}/alternatives")
    assert alts.status_code == 200
    assert any(a["id"] == med2.json()["id"] for a in alts.json())


def test_scenario_02_03_04_05_billing_mrp_fefo_expired_and_insufficient_stock():
    """Scenarios 2, 3, 4, 5: Billing -5u, MRP ceiling guard, FEFO priority & override audit, Expired & Overstock blocks."""
    owner = _owner_client()
    cat_id = _get_medicare_category_id(owner)
    tag = uuid.uuid4().hex[:6].upper()
    today = date.today()

    med_res = owner.post("/api/v1/medicines", json={
        "medicine_code": f"FEFO-{tag}",
        "name": f"Augmentin-{tag}",
        "generic_name": "Amoxicillin + Clavulanic Acid",
        "category_id": cat_id,
        "strength": "625mg",
        "mrp": 50.00,
        "prescription_required": True,
        "unit_of_measurement": "Strip",
    })
    assert med_res.status_code == 201
    med_id = med_res.json()["id"]

    # Create 3 batches: 1 expired (inserted directly to test POS safety block), 1 early FEFO, 1 later expiry
    with SessionLocal() as db:
        exp_batch_obj = MedicineBatch(
            medicine_id=uuid.UUID(med_id),
            pharmacy_id=db.get(Medicine, uuid.UUID(med_id)).pharmacy_id,
            batch_number=f"LOT-EXP-{tag}",
            expiry_date=today - timedelta(days=5),
            cost_price=Decimal("20.00"),
            selling_price=Decimal("40.00"),
            quantity=15,
            is_active=True,
        )
        db.add(exp_batch_obj)
        db.commit()
        exp_id = str(exp_batch_obj.id)

    b_early = owner.post("/api/v1/batches", json={
        "medicine_id": med_id,
        "batch_number": f"LOT-EARLY-{tag}",
        "expiry_date": (today + timedelta(days=45)).isoformat(),
        "cost_price": 20.00,
        "selling_price": 40.00,
        "quantity": 20,
    })
    b_late = owner.post("/api/v1/batches", json={
        "medicine_id": med_id,
        "batch_number": f"LOT-LATE-{tag}",
        "expiry_date": (today + timedelta(days=365)).isoformat(),
        "cost_price": 20.00,
        "selling_price": 40.00,
        "quantity": 30,
    })
    assert b_early.status_code == 201
    assert b_late.status_code == 201

    early_id = b_early.json()["id"]
    late_id = b_late.json()["id"]

    # Verify /sales/batches/available orders earliest expiry first & excludes expired lot
    avail = owner.get(f"/api/v1/sales/batches/available?medicine_id={med_id}").json()
    lot_nums = [x["batch_number"] for x in avail]
    assert lot_nums == [f"LOT-EARLY-{tag}", f"LOT-LATE-{tag}"]
    assert avail[0]["prescription_required"] is True

    # Scenario 4: Expired batch blocked
    res_exp = owner.post("/api/v1/sales", json={
        "customer_name": "Walk-in",
        "items": [{"batch_id": exp_id, "quantity": 1}],
    })
    assert res_exp.status_code == 400
    assert "expired" in res_exp.json()["detail"].lower()

    # Scenario 5: Insufficient stock blocked (20 available, requesting 25)
    res_over = owner.post("/api/v1/sales", json={
        "customer_name": "Walk-in",
        "items": [{"batch_id": early_id, "quantity": 25}],
    })
    assert res_over.status_code == 400
    assert "insufficient stock" in res_over.json()["detail"].lower()

    # MRP Ceiling violation blocked (> 50.00)
    res_mrp = owner.post("/api/v1/sales", json={
        "customer_name": "Walk-in",
        "items": [{"batch_id": early_id, "quantity": 1, "unit_price": 65.00}],
    })
    assert res_mrp.status_code == 400
    assert "mrp" in res_mrp.json()["detail"].lower()

    # Scenario 2: Standard FEFO dispense -5 units (20 -> 15) requires Verified Rx because med is prescription_required=True
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    cust_res = owner.post("/api/v1/customers", json={
        "name": f"FEFO Rx Patient {tag}",
        "phone": f"98{abs(hash(tag)) % 100000000:08d}",
    })
    assert cust_res.status_code in (200, 201), cust_res.text
    med_name = f"Augmentin-{tag}"
    rx_res = pharmacist.post("/api/v1/prescriptions", json={
        "customer_id": cust_res.json()["id"],
        "doctor_name": "Dr. Audit",
        "medicine_name": med_name,
        "dosage_instructions": "1 tab BD",
        "refills_allowed": 2,
    })
    assert rx_res.status_code in (200, 201), rx_res.text
    rx_id = rx_res.json()["id"]
    ver_res = pharmacist.post(f"/api/v1/pharmacist/prescriptions/{rx_id}/verify", json={"dispensing_notes": "Verified for scenario"})
    assert ver_res.status_code == 200, ver_res.text

    res_sale = owner.post("/api/v1/sales", json={
        "customer_id": cust_res.json()["id"],
        "customer_name": "FEFO Patient",
        "prescription_id": rx_id,
        "items": [{"batch_id": early_id, "quantity": 5}],
    })
    assert res_sale.status_code == 201, res_sale.text
    after_early = owner.get(f"/api/v1/sales/batches/available?medicine_id={med_id}").json()[0]
    assert after_early["available_quantity"] == 15

    # Scenario 3: Selecting later batch records FEFO_OVERRIDE in AuditLog
    res_override = owner.post("/api/v1/sales", json={
        "customer_id": cust_res.json()["id"],
        "customer_name": "Override Patient",
        "prescription_id": rx_id,
        "fefo_override_reason": "Patient requested fresh seal box",
        "supervisor_pin": "1234",
        "items": [{"batch_id": late_id, "quantity": 2}],
    })
    assert res_override.status_code == 201, res_override.text
    assert "FEFO_OVERRIDE" in (res_override.json().get("notes") or "")


def test_scenario_06_quarantine_sales_return_and_authorized_inspection():
    """Scenario 6 (AUDIT-001): Sales return places items in Quarantine without restocking until inspected."""
    owner = _owner_client()
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    cat_id = _get_medicare_category_id(owner)
    tag = uuid.uuid4().hex[:6].upper()

    med = owner.post("/api/v1/medicines", json={
        "medicine_code": f"RET-{tag}",
        "name": f"Dolo-Return-{tag}",
        "category_id": cat_id,
        "unit_of_measurement": "Strip",
    }).json()
    batch = owner.post("/api/v1/batches", json={
        "medicine_id": med["id"],
        "batch_number": f"LOT-RET-{tag}",
        "expiry_date": (date.today() + timedelta(days=200)).isoformat(),
        "cost_price": 10.00,
        "selling_price": 30.00,
        "quantity": 40,
    }).json()

    sale = owner.post("/api/v1/sales", json={
        "customer_name": "Return Patient",
        "items": [{"batch_id": batch["id"], "quantity": 6}],
    }).json()
    sale_item_id = sale["items"][0]["id"]

    # After sale: stock = 34
    assert owner.get(f"/api/v1/batches?medicine_id={med['id']}").json()[0]["quantity"] == 34

    # Partial return of 2 units + disposal of 1 unit across second return -> Quarantine first!
    ret_resp = owner.post(f"/api/v1/sales/{sale['id']}/return", json={
        "reason": "Unopened strip returned within 24h",
        "refund_method": "UPI",
        "items": [{"sale_item_id": sale_item_id, "quantity": 2}],
    })
    assert ret_resp.status_code == 200, ret_resp.text
    ret_data = ret_resp.json()
    assert ret_data["quarantine_status"] == "Quarantined"
    assert ret_data["status"] == "Partial Refund"
    # Critical check: Live stock MUST STILL BE 34 before inspection!
    assert owner.get(f"/api/v1/batches?medicine_id={med['id']}").json()[0]["quantity"] == 34

    # Quarantine list shows item; Pharmacist approves restock of those 2 units -> stock becomes 36
    q_list = pharmacist.get("/api/v1/sales/returns/quarantine").json()
    ri = next(x for x in q_list if x["return_id"] == ret_data["return_id"])
    insp = pharmacist.post(f"/api/v1/sales/returns/{ri['return_item_id']}/inspect", json={
        "decision": "restock",
        "notes": "Blister seal intact, temperature compliant",
    })
    assert insp.status_code == 200, insp.text
    assert insp.json()["inspection_status"] == "Approved Restocked"
    assert owner.get(f"/api/v1/batches?medicine_id={med['id']}").json()[0]["quantity"] == 36

    # Second return of 1 unit -> inspected and Disposed -> stock stays 36
    ret2 = owner.post(f"/api/v1/sales/{sale['id']}/return", json={
        "reason": "Damaged foil",
        "refund_method": "Cash",
        "items": [{"sale_item_id": sale_item_id, "quantity": 1}],
    }).json()
    q2 = pharmacist.get("/api/v1/sales/returns/quarantine").json()
    ri2 = next(x for x in q2 if x["return_id"] == ret2["return_id"])
    disp = pharmacist.post(f"/api/v1/sales/returns/{ri2['return_item_id']}/inspect", json={
        "decision": "dispose",
        "notes": "Damaged strip sent to biomedical waste",
    })
    assert disp.status_code == 200
    assert disp.json()["inspection_status"] == "Disposed"
    assert owner.get(f"/api/v1/batches?medicine_id={med['id']}").json()[0]["quantity"] == 36


def test_scenario_07_atomic_purchase_expiry_block_and_supplier_ledger():
    """Scenario 7 (AUDIT-005 & AUDIT-010): Atomic PO/Purchase, expired batch block, supplier GSTIN & ledger."""
    owner = _owner_client()
    cat_id = _get_medicare_category_id(owner)
    tag = uuid.uuid4().hex[:6].upper()

    supp = owner.post("/api/v1/suppliers", json={
        "name": f"MedLife Wholesale {tag}",
        "gstin": "27AABCU9603R1ZM",
        "drug_license_number": "DL-20B-9941",
    })
    assert supp.status_code == 200, supp.text
    supp_id = supp.json()["id"]

    med = owner.post("/api/v1/medicines", json={
        "medicine_code": f"PO-{tag}",
        "name": f"Azithral-{tag}",
        "category_id": cat_id,
        "unit_of_measurement": "Strip",
    }).json()

    # Reject expired batch inside multi-item direct purchase WITHOUT mutating good line item!
    bad_pur = owner.post("/api/v1/purchases", json={
        "supplier_id": supp_id,
        "invoice_number": f"SINV-BAD-{tag}",
        "items": [
            {"medicine_id": med["id"], "batch_number": f"GOOD-{tag}", "quantity": 10, "unit_cost": 50.0, "expiry_date": (date.today() + timedelta(days=300)).isoformat()},
            {"medicine_id": med["id"], "batch_number": f"EXPD-{tag}", "quantity": 5, "unit_cost": 50.0, "expiry_date": (date.today() - timedelta(days=2)).isoformat()},
        ],
    })
    assert bad_pur.status_code == 400
    assert "expired" in bad_pur.json()["detail"].lower()
    # Verify GOOD-{tag} was NOT committed due to atomic transaction!
    batches = owner.get(f"/api/v1/batches?search=GOOD-{tag}").json()
    assert not any(b["batch_number"] == f"GOOD-{tag}" for b in batches)

    # Valid unpaid purchase -> ledger balance due -> partial payment -> updated balance
    good_pur = owner.post("/api/v1/purchases", json={
        "supplier_id": supp_id,
        "invoice_number": f"SINV-OK-{tag}",
        "payment_status": "Unpaid",
        "items": [
            {"medicine_id": med["id"], "batch_number": f"LOT-OK-{tag}", "quantity": 10, "unit_cost": 50.0, "selling_price": 75.0, "expiry_date": (date.today() + timedelta(days=365)).isoformat()},
        ],
    })
    assert good_pur.status_code == 200, good_pur.text
    assert good_pur.json()["payment_status"] == "Unpaid"
    p_id = good_pur.json()["id"]

    ledger1 = owner.get(f"/api/v1/suppliers/{supp_id}/ledger").json()
    assert ledger1["gstin"] == "27AABCU9603R1ZM"
    assert ledger1["total_billed"] == 500.0
    assert ledger1["balance_due"] == 500.0

    pay_res = owner.post(f"/api/v1/purchases/{p_id}/payment", json={"amount": 200.0})
    assert pay_res.status_code == 200
    assert pay_res.json()["payment_status"] == "Partial"
    assert pay_res.json()["balance_due"] == 300.0


def test_scenario_08_10_cashier_privacy_cost_mask_pbkdf2_and_rbac():
    """Scenarios 8 & 10 (AUDIT-002, 003, 013, 015): Cashier clinical privacy, cost mask, PBKDF2 hashing & RBAC."""
    # Verify PBKDF2 format + legacy compatibility
    h = hash_password("Secret@123")
    assert h.startswith("pbkdf2_sha256$")
    assert verify_password("Secret@123", h) is True
    assert needs_rehash(h) is False
    assert needs_rehash("old_static_salt_hex") is True

    owner = _owner_client()
    tag = uuid.uuid4().hex[:6].upper()
    cashier_username = f"audit_cash_{tag.lower()}"
    reg_cash = owner.post("/api/v1/auth/users", json={
        "username": cashier_username,
        "password": "CashUser@123",
        "full_name": f"Counter Cashier {tag}",
        "role": "cashier",
        "email": f"{cashier_username}@medicare.test",
        "phone": f"97{uuid.uuid4().int % 10**8:08d}",
    })
    assert reg_cash.status_code in (200, 201), reg_cash.text
    cashier = make_authed_client(app, cashier_username, "CashUser@123")

    # Owner registers patient with sensitive clinical allergies/history
    cust = owner.post("/api/v1/customers", json={
        "name": f"Sensitive Patient {tag}",
        "phone": f"98{uuid.uuid4().int % 10**8:08d}",
        "allergies": "Penicillin anaphylaxis",
        "medical_history": "Severe Asthma & Diabetes",
        "emergency_contact": "Spouse 99999",
    })
    assert cust.status_code == 200
    cid = cust.json()["id"]

    # Duplicate phone returns warning flag without breaking legacy callers
    cust_dup = owner.post("/api/v1/customers", json={
        "name": f"Family Member {tag}",
        "phone": cust.json()["phone"],
    })
    assert cust_dup.status_code == 200
    assert cust_dup.json()["duplicate_phone_warning"] is True

    # Owner sees clinical allergies
    owner_prof = owner.get(f"/api/v1/customers/{cid}/profile").json()
    assert owner_prof["patient"]["allergies"] == "Penicillin anaphylaxis"
    assert owner_prof["clinical_restricted"] is False

    # AUDIT-002: Cashier MUST NOT see allergies, medical_history, or prescriptions
    cash_list = cashier.get("/api/v1/customers").json()
    cash_row = next(c for c in cash_list if c["id"] == cid)
    assert cash_row["allergies"] is None
    assert cash_row["medical_history"] is None
    cash_prof = cashier.get(f"/api/v1/customers/{cid}/profile").json()
    assert cash_prof["clinical_restricted"] is True
    assert cash_prof["patient"]["allergies"] is None
    assert cash_prof["patient"]["medical_history"] is None
    assert cash_prof["prescriptions"] == []

    # AUDIT-013: Cashier MUST NOT see wholesale cost_price on batches
    cash_batches = cashier.get("/api/v1/batches").json()
    assert all(float(b["cost_price"]) == 0.0 for b in cash_batches[:10])

    # AUDIT-001/RBAC: Cashier CANNOT inspect quarantine or call reports backup/restore or create users
    assert cashier.get("/api/v1/sales/returns/quarantine").status_code == 403
    assert cashier.post("/api/v1/reports/backup").status_code == 403
    assert cashier.get("/api/v1/reports/cash-closing").status_code == 200


def test_scenario_09_verified_backup_restore_and_rx_expiry_guard():
    """Scenario 9 & AUDIT-004/008/011: Verified JSON backup + restore verification + Rx expiry & duplicate dispense guard."""
    owner = _owner_client()
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")

    # Verified backup & restore dry-run check
    bak = owner.post("/api/v1/reports/backup")
    assert bak.status_code == 200, bak.text
    b_json = bak.json()
    assert b_json["success"] is True
    assert b_json["size"] > 500

    listed = owner.get("/api/v1/reports/backups").json()
    assert any(x["filename"] == b_json["filename"] for x in listed)

    rest_check = owner.post("/api/v1/reports/restore", json={
        "filename": b_json["filename"],
        "apply_restore": False,
    })
    assert rest_check.status_code == 200, rest_check.text
    assert rest_check.json()["verified"] is True

    # Rx clinical safeguards: expired Rx blocked from verify/dispense + duplicate dispense blocked
    custs = owner.get("/api/v1/customers").json()
    cid = custs[0]["id"]
    old_rx = owner.post("/api/v1/prescriptions", json={
        "customer_id": cid,
        "doctor_name": "Dr. Expired Test",
        "prescription_date": "2024-01-01",
        "expiry_date": "2024-06-30",
        "medicine_name": "Amoxicillin",
        "strength": "500mg",
        "dosage_instructions": "1 tab TDS",
    })
    assert old_rx.status_code == 200, old_rx.text
    old_id = old_rx.json()["id"]
    assert old_rx.json()["prescription_number"].startswith("RX-")

    # Pharmacist blocked from verifying expired prescription
    ver_old = pharmacist.post(f"/api/v1/pharmacist/prescriptions/{old_id}/verify", json={"dispensing_notes": "Check"})
    assert ver_old.status_code == 400
    assert "expired" in ver_old.json()["detail"].lower()

    # Valid Rx -> Verify -> Dispense -> Duplicate Dispense Blocked
    valid_rx = owner.post("/api/v1/prescriptions", json={
        "customer_id": cid,
        "doctor_name": "Dr. Active Clinician",
        "medicine_name": "Paracetamol",
        "strength": "500mg",
        "dosage_instructions": "1 tab SOS",
        "quantity_prescribed": 10,
    }).json()
    vid = valid_rx["id"]
    assert pharmacist.post(f"/api/v1/pharmacist/prescriptions/{vid}/verify", json={"dispensing_notes": "OK"}).status_code == 200
    assert pharmacist.post(f"/api/v1/pharmacist/prescriptions/{vid}/dispense").status_code == 200
    dup_disp = pharmacist.post(f"/api/v1/pharmacist/prescriptions/{vid}/dispense")
    assert dup_disp.status_code == 400
    assert "already" in dup_disp.json()["detail"].lower()
