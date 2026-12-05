"""
Comprehensive QA Suite for:
1. Patient Portal Profile Linking & Strict Isolation
2. Global 10-Digit Indian Mobile Number Validation (Backend + UI)
3. Patient Self-Registration UI Save Button & E2E Persistence Workflow
4. Super Admin RBAC & Non-Polluting Startup Seeding
"""
import os
import pathlib
import sys
import uuid
import pytest
from fastapi.testclient import TestClient

base_prefix = pathlib.Path(sys.base_prefix)
tcl_dir = base_prefix / "tcl" / "tcl8.6"
tk_dir = base_prefix / "tcl" / "tk8.6"
if tcl_dir.exists() and "TCL_LIBRARY" not in os.environ:
    os.environ["TCL_LIBRARY"] = str(tcl_dir)
if tk_dir.exists() and "TK_LIBRARY" not in os.environ:
    os.environ["TK_LIBRARY"] = str(tk_dir)

from app.main_api import app
from app.core.database import SessionLocal
from app.core.validators import (
    MOBILE_VALIDATION_ERROR,
    sanitize_mobile_digits,
    validate_indian_mobile,
)
from app.core.security import hash_password
from app.core.db_migration import seed_multi_stakeholder_data
from app.models.customer import Customer
from app.models.pharmacy import Pharmacy
from app.models.user import User
from tests.auth_helpers import login_and_get_token, make_authed_client


# ==============================================================================
# 1. Global Mobile Number Validator Tests (Unit + API + UI Widget)
# ==============================================================================

def test_mobile_validator_unit_rules():
    assert validate_indian_mobile("9876543210") == "9876543210"
    assert validate_indian_mobile(None, required=False) is None
    assert validate_indian_mobile("", required=False) is None

    invalid_cases = [
        "123456789",          # 9 digits
        "12345678901",        # 11 digits
        "+919876543210",      # country prefix
        "+91 98765 43210",    # prefix + spaces
        "98765 43210",        # space
        "98765-43210",        # hyphen
        "98765abcde",         # letters
        " 9876543210 ",       # leading/trailing spaces
        "   ",                # whitespace only
    ]
    for bad in invalid_cases:
        with pytest.raises(ValueError) as exc:
            validate_indian_mobile(bad, required=True)
        assert "10" in str(exc.value)

    assert sanitize_mobile_digits("+91 98765-43210abc999") == "9198765432"


def test_mobile_validation_enforced_across_all_api_endpoints():
    owner = make_authed_client(app, "owner", "owner123")
    sa = make_authed_client(app, "superadmin", "super123")
    cust = make_authed_client(app, "customer", "patient123")
    anon = TestClient(app)

    bad_numbers = ["12345", "98765432101", "98765abcde", "+91 98765 43210", "98765 43210"]

    for bad in bad_numbers:
        # 1. Patient self-registration
        r_reg = anon.post("/api/v1/customer-portal/register", json={
            "name": "Invalid Phone Patient",
            "phone": bad,
            "email": f"bad_{uuid.uuid4().hex[:6]}@test.com",
            "address": "Test Road",
            "password": "Password123!",
        })
        assert r_reg.status_code == 400, f"Expected 400 for register phone {bad!r}, got {r_reg.status_code}"

        # 2. Customer profile update
        r_prof = cust.put("/api/v1/customer-portal/profile", json={
            "name": "Amit Sharma",
            "phone": bad,
            "email": "patient.amit@gmail.com",
            "address": "12B Sunrise",
        })
        assert r_prof.status_code == 400

        # 3. Customer management
        r_cust = owner.post("/api/v1/customers", json={
            "name": "Bad Phone Customer",
            "phone": bad,
        })
        assert r_cust.status_code == 400

        # 4. Supplier management
        r_supp = owner.post("/api/v1/suppliers", json={
            "name": f"Bad Supp {uuid.uuid4().hex[:6]}",
            "phone": bad,
        })
        assert r_supp.status_code == 400

        # 5. Employee / User registration
        r_usr = owner.post("/api/v1/auth/users", json={
            "username": f"baduser_{uuid.uuid4().hex[:6]}",
            "password": "Password123!",
            "full_name": "Bad Phone User",
            "role": "cashier",
            "email": f"badu_{uuid.uuid4().hex[:6]}@test.com",
            "phone": bad,
        })
        assert r_usr.status_code == 400

        # 6. Owner profile update
        r_own = owner.put("/api/v1/owner/profile", json={
            "name": "MediCare Central Pharmacy",
            "phone": bad,
            "email": "owner@medicare.com",
            "address": "Suite 104",
        })
        assert r_own.status_code == 400

        # 7. Super Admin pharmacy registration
        r_sa = sa.post("/api/v1/super-admin/pharmacies", json={
            "name": "Bad Phone Pharmacy",
            "license_number": f"DL-BAD-{uuid.uuid4().hex[:6]}",
            "owner_name": "Owner",
            "phone": bad,
            "email": "bad@pharm.com",
            "address": "Addr",
            "owner_username": f"badown_{uuid.uuid4().hex[:6]}",
            "owner_password": "Password123!",
        })
        assert r_sa.status_code == 400

        # 8. Store settings phone
        r_set = owner.post("/api/v1/reports/settings", json={"settings": {"store_phone": bad}})
        assert r_set.status_code == 400


def test_ui_mobile_number_entry_and_register_patient_modal():
    import customtkinter as ctk
    from app.ui.components.validated_inputs import MobileNumberEntry
    from app.ui.auth.login_view import RegisterPatientModal

    root = ctk.CTk()
    root.withdraw()
    try:
        err_lbl = ctk.CTkLabel(root, text="")
        entry = MobileNumberEntry(root, required=True, error_label=err_lbl)
        entry.pack()
        root.update_idletasks()

        # Valid 10 digits accepted
        entry.insert(0, "9876543210")
        ok, val, msg = entry.validate()
        assert ok is True and val == "9876543210" and msg == ""

        # Trying to insert an 11th digit is blocked by validate="key"
        entry.insert("end", "9")
        assert entry.get() == "9876543210"

        # Trying to insert letters/spaces/special chars is blocked
        entry.delete(0, "end")
        entry.insert(0, "abc")
        assert entry.get() == ""
        entry.insert(0, "98765 4321")
        assert entry.get() == ""

        # Partial (< 10 digits) fails validation with clear message
        entry.insert(0, "98765")
        ok2, val2, msg2 = entry.validate()
        assert ok2 is False and val2 is None and MOBILE_VALIDATION_ERROR == msg2

        # RegisterPatientModal has clearly visible Save & Register Patient button
        class _DummyAPI:
            def list_active_pharmacies_public(self):
                return [{"id": str(uuid.uuid4()), "name": "Piyush Lala Pharmacy", "address": "Main Road"}]

        modal = RegisterPatientModal(root, _DummyAPI(), on_registered=lambda _u, _p: None)
        modal.update_idletasks()
        assert modal.btn_reg.winfo_exists()
        assert "Register" in modal.btn_reg.cget("text")
        assert modal.btn_reg.winfo_reqheight() >= 30

        # Invalid mobile blocks submission before calling API
        modal.txt_name.insert(0, "Test Patient")
        modal.txt_phone.insert(0, "12345")
        modal.txt_email.insert(0, "test@example.com")
        modal.txt_pwd.insert(0, "secret123")
        modal.txt_confirm_pwd.insert(0, "secret123")
        modal._submit()
        assert "10" in modal.lbl_err.cget("text")
        assert modal._is_submitting is False

        modal.destroy()
    finally:
        root.destroy()


# ==============================================================================
# 2. Patient Profile Linking, Auto-Repair & Strict Isolation Tests
# ==============================================================================

def test_customer_user_created_via_auth_users_is_auto_linked_without_duplicates():
    owner = make_authed_client(app, "owner", "owner123")
    uid = uuid.uuid4().hex[:6]
    email = f"linked_pt_{uid}@example.com"
    phone = f"98{uuid.uuid4().int % 10**8:08d}"

    res = owner.post("/api/v1/auth/users", json={
        "username": f"pt_{uid}",
        "password": "Password123!",
        "full_name": f"Linked Patient {uid}",
        "role": "customer",
        "email": email,
        "phone": phone,
    })
    assert res.status_code == 200, res.text
    created = res.json()
    assert created["customer_id"] is not None

    # Login and verify Patient Portal endpoints succeed without 403
    pt_client = make_authed_client(app, f"pt_{uid}", "Password123!")
    assert pt_client.get("/api/v1/customer-portal/dashboard").status_code == 200
    prof = pt_client.get("/api/v1/customer-portal/profile")
    assert prof.status_code == 200
    assert prof.json()["email"] == email

    # Cleanup
    with SessionLocal() as db:
        u = db.query(User).filter(User.id == uuid.UUID(created["id"])).first()
        c = db.query(Customer).filter(Customer.id == uuid.UUID(created["customer_id"])).first()
        if u:
            db.delete(u)
        if c:
            db.delete(c)
        db.commit()


def test_unlinked_legacy_customer_user_auto_links_existing_profile_no_duplicate():
    uid = uuid.uuid4().hex[:6]
    email = f"legacy_{uid}@example.com"
    phone = f"97{uuid.uuid4().int % 10**8:08d}"

    with SessionLocal() as db:
        pharm = db.query(Pharmacy).filter(Pharmacy.status == "active").first()
        cust = Customer(
            pharmacy_id=pharm.id,
            name=f"Legacy Patient {uid}",
            phone=phone,
            email=email,
            is_active=True,
        )
        db.add(cust)
        db.flush()
        user = User(
            username=f"legacy_u_{uid}",
            hashed_password=hash_password("Password123!"),
            full_name=f"Legacy Patient {uid}",
            role="customer",
            pharmacy_id=pharm.id,
            customer_id=None,  # Simulate unlinked legacy account
            email=email,
            phone=phone,
            is_active=True,
        )
        db.add(user)
        db.commit()
        cust_id = cust.id
        user_id = user.id
        pharm_id = pharm.id

    try:
        client = TestClient(app)
        tok = login_and_get_token(client, f"legacy_u_{uid}", "Password123!")
        headers = {"Authorization": f"Bearer {tok}"}

        me = client.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["customer_id"] == str(cust_id)

        assert client.get("/api/v1/customer-portal/dashboard", headers=headers).status_code == 200
        assert client.get("/api/v1/customer-portal/profile", headers=headers).status_code == 200
        assert client.get("/api/v1/customer-portal/prescriptions", headers=headers).status_code == 200
        assert client.get("/api/v1/customer-portal/orders", headers=headers).status_code == 200

        # Ensure NO duplicate Customer row was created
        with SessionLocal() as db:
            cnt = db.query(Customer).filter(
                Customer.pharmacy_id == pharm_id,
                Customer.email == email,
            ).count()
            assert cnt == 1
    finally:
        with SessionLocal() as db:
            u = db.query(User).filter(User.id == user_id).first()
            c = db.query(Customer).filter(Customer.id == cust_id).first()
            if u:
                db.delete(u)
            if c:
                db.delete(c)
            db.commit()


def test_patient_registration_e2e_duplicate_prevention_and_login_isolation():
    anon = TestClient(app)
    uid = uuid.uuid4().hex[:6]
    email = f"newpatient_{uid}@example.com"
    phone = f"96{uuid.uuid4().int % 10**8:08d}"

    with SessionLocal() as db:
        pharm = db.query(Pharmacy).filter(Pharmacy.status == "active").first()
        pharm_id = str(pharm.id)

    reg = anon.post("/api/v1/customer-portal/register", json={
        "name": f"Self Reg {uid}",
        "phone": phone,
        "email": email,
        "address": "101 Pharmacy Lane",
        "password": "Password123!",
        "pharmacy_id": pharm_id,
    })
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    cust_id = reg_data["customer_id"]

    try:
        # Duplicate email prevented
        dup_email = anon.post("/api/v1/customer-portal/register", json={
            "name": "Duplicate Email",
            "phone": f"95{uuid.uuid4().int % 10**8:08d}",
            "email": email,
            "address": "Elsewhere",
            "password": "Password123!",
            "pharmacy_id": pharm_id,
        })
        assert dup_email.status_code == 400

        # Duplicate mobile prevented
        dup_phone = anon.post("/api/v1/customer-portal/register", json={
            "name": "Duplicate Phone",
            "phone": phone,
            "email": f"other_{uid}@example.com",
            "address": "Elsewhere",
            "password": "Password123!",
            "pharmacy_id": pharm_id,
        })
        assert dup_phone.status_code == 400

        # Registered patient logs in via email and accesses portal
        pt = make_authed_client(app, email, "Password123!")
        assert pt.get("/api/v1/customer-portal/dashboard").status_code == 200
        assert pt.get("/api/v1/customer-portal/profile").json()["phone"] == phone

        # Strict isolation: cannot query another customer's ID
        with SessionLocal() as db:
            other_c = db.query(Customer).filter(Customer.id != uuid.UUID(cust_id)).first()
            other_id = str(other_c.id) if other_c else str(uuid.uuid4())
        assert pt.get(f"/api/v1/customer-portal/profile?customer_id={other_id}").status_code == 403
    finally:
        with SessionLocal() as db:
            u = db.query(User).filter(User.email == email).first()
            c = db.query(Customer).filter(Customer.id == uuid.UUID(cust_id)).first()
            if u:
                db.delete(u)
            if c:
                db.delete(c)
            db.commit()


# ==============================================================================
# 3. Non-Polluting Startup Seeder Test
# ==============================================================================

def test_seed_multi_stakeholder_does_not_seed_when_pharmacy_exists(monkeypatch):
    monkeypatch.delenv("SEED_DEMO_DATA", raising=False)
    with SessionLocal() as db:
        before_count = db.query(Pharmacy).count()
    assert before_count >= 1
    seed_multi_stakeholder_data(force_demo=False)
    with SessionLocal() as db:
        after_count = db.query(Pharmacy).count()
    assert after_count == before_count
