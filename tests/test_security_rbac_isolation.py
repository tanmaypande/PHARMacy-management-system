"""
Comprehensive 12-Scenario RBAC & Multi-Pharmacy Tenant Isolation Verification Suite.
Runs against real FastAPI + PostgreSQL database (non-destructive; cleans up synthetic artifacts).
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

from app.main_api import app
from app.core.database import SessionLocal
from app.models.pharmacy import Pharmacy
from app.models.customer import Customer
from app.models.medicine import Medicine
from app.models.batch import MedicineBatch
from app.models.sale import Sale
from app.models.prescription import Prescription
from app.models.user import User
from tests.auth_helpers import make_authed_client, login_and_get_token


@pytest.fixture(scope="module")
def seeded_ids():
    with SessionLocal() as db:
        p_a = db.query(Pharmacy).filter(Pharmacy.name.ilike("%MediCare%")).first()
        p_b = db.query(Pharmacy).filter(Pharmacy.name.ilike("%Sunrise%")).first()
        assert p_a is not None and p_b is not None, "Both Pharmacy A and Pharmacy B must be seeded."

        med_a = db.query(Medicine).filter(Medicine.pharmacy_id == p_a.id, Medicine.is_active == True).first()
        med_b = db.query(Medicine).filter(Medicine.pharmacy_id == p_b.id, Medicine.is_active == True).first()
        batch_a = (
            db.query(MedicineBatch)
            .join(Medicine, MedicineBatch.medicine_id == Medicine.id)
            .filter(
                MedicineBatch.pharmacy_id == p_a.id,
                MedicineBatch.is_active == True,
                MedicineBatch.quantity > 5,
                MedicineBatch.expiry_date > date.today(),
                Medicine.prescription_required == False,
            )
            .first()
        )
        cust_a = db.query(Customer).filter(Customer.pharmacy_id == p_a.id).first()
        cust_b = db.query(Customer).filter(Customer.pharmacy_id == p_b.id).first()
        sale_b = db.query(Sale).filter(Sale.pharmacy_id == p_b.id).first()
        sale_a = db.query(Sale).filter(Sale.pharmacy_id == p_a.id).first()

        return {
            "pharmacy_a_id": str(p_a.id),
            "pharmacy_b_id": str(p_b.id),
            "med_a_id": str(med_a.id) if med_a else None,
            "med_b_id": str(med_b.id) if med_b else None,
            "batch_a_id": str(batch_a.id) if batch_a else None,
            "cust_a_id": str(cust_a.id) if cust_a else None,
            "cust_b_id": str(cust_b.id) if cust_b else None,
            "sale_a_id": str(sale_a.id) if sale_a else None,
            "sale_b_id": str(sale_b.id) if sale_b else None,
        }


def test_01_super_admin_system_wide_access(seeded_ids):
    """Scenario 1: Super Admin views all pharmacies, system analytics, audit logs, and global settings."""
    sa = make_authed_client(app, "superadmin", "super123")

    res_dash = sa.get("/api/v1/super-admin/dashboard")
    assert res_dash.status_code == 200
    assert res_dash.json()["total_registered_pharmacies"] >= 2

    res_ph = sa.get("/api/v1/super-admin/pharmacies")
    assert res_ph.status_code == 200
    names = [p["name"] for p in res_ph.json()]
    assert any("MediCare" in n for n in names)
    assert any("Sunrise" in n for n in names)

    res_analytics = sa.get("/api/v1/super-admin/analytics")
    assert res_analytics.status_code == 200
    assert "pharmacy_performance" in res_analytics.json()

    res_users = sa.get("/api/v1/auth/users")
    assert res_users.status_code == 200
    assert len(res_users.json()) >= 6

    res_settings = sa.get("/api/v1/super-admin/settings")
    assert res_settings.status_code == 200


def test_02_pharmacy_owner_a_vs_owner_b_isolation(seeded_ids):
    """Scenario 2 & 3: Owner A and Owner B see strictly their own pharmacy records and never cross over."""
    owner_a = make_authed_client(app, "owner", "owner123")
    owner_b = make_authed_client(app, "owner_b", "owner123")

    # Medicines isolation
    meds_a = owner_a.get("/api/v1/medicines?limit=500").json()
    meds_b = owner_b.get("/api/v1/medicines?limit=500").json()
    codes_a = {m["medicine_code"] for m in meds_a}
    codes_b = {m["medicine_code"] for m in meds_b}
    assert "SUN-CARD-01" in codes_b
    assert "SUN-CARD-01" not in codes_a
    if seeded_ids["med_a_id"]:
        ids_b = {m["id"] for m in meds_b}
        assert seeded_ids["med_a_id"] not in ids_b

    # Sales isolation
    sales_a = owner_a.get("/api/v1/sales?limit=200").json()
    sales_b = owner_b.get("/api/v1/sales?limit=200").json()
    invs_a = {s["invoice_number"] for s in sales_a}
    invs_b = {s["invoice_number"] for s in sales_b}
    assert "INV-SUN-0001" in invs_b
    assert "INV-SUN-0001" not in invs_a

    # Users isolation
    users_a = {u["username"] for u in owner_a.get("/api/v1/auth/users").json()}
    users_b = {u["username"] for u in owner_b.get("/api/v1/auth/users").json()}
    assert "owner" in users_a and "owner_b" not in users_a
    assert "owner_b" in users_b and "owner" not in users_b

    # Owner blocked from Super Admin console
    assert owner_a.get("/api/v1/super-admin/dashboard").status_code == 403
    assert owner_b.get("/api/v1/super-admin/pharmacies").status_code == 403


def test_03_owner_b_financial_isolation_and_pharmacy_suspension(seeded_ids):
    """Scenario 3: Owner B sees separate P&L/expenses; Super Admin suspension blocks Owner B immediately."""
    owner_a = make_authed_client(app, "owner", "owner123")
    owner_b = make_authed_client(app, "owner_b", "owner123")
    sa = make_authed_client(app, "superadmin", "super123")

    pnl_a = owner_a.get("/api/v1/owner/profit-loss").json()
    pnl_b = owner_b.get("/api/v1/owner/profit-loss").json()
    assert float(pnl_b["gross_sales"]) != float(pnl_a["gross_sales"])

    exps_b = owner_b.get("/api/v1/owner/expenses").json()
    assert any("Sunrise Health Plaza" in (e.get("description") or "") for e in exps_b)
    exps_a = owner_a.get("/api/v1/owner/expenses").json()
    assert not any("Sunrise Health Plaza" in (e.get("description") or "") for e in exps_a)

    # Suspending Pharmacy B blocks Owner B's active session and login
    try:
        res_susp = sa.put(f"/api/v1/super-admin/pharmacies/{seeded_ids['pharmacy_b_id']}/status", json={"status": "suspended"})
        assert res_susp.status_code == 200
        assert res_susp.json()["status"] == "suspended"

        assert owner_b.get("/api/v1/owner/dashboard").status_code in (401, 403)
        anon = TestClient(app)
        assert anon.post("/api/v1/auth/login", json={"username": "owner_b", "password": "owner123"}).status_code == 403
    finally:
        res_act = sa.put(f"/api/v1/super-admin/pharmacies/{seeded_ids['pharmacy_b_id']}/status", json={"status": "active"})
        assert res_act.status_code == 200
        assert res_act.json()["status"] == "active"


def test_04_pharmacist_clinical_scope_and_isolation(seeded_ids):
    """Scenario 4: Pharmacist accesses clinical modules for Pharmacy A, blocked from admin/profit & Pharmacy B."""
    ph = make_authed_client(app, "pharmacist", "pharma123")

    assert ph.get("/api/v1/pharmacist/dashboard").status_code == 200
    assert ph.get("/api/v1/medicines").status_code == 200
    assert ph.get("/api/v1/batches").status_code == 200

    # Blocked from owner profit/expenses/user management and super admin
    assert ph.get("/api/v1/super-admin/dashboard").status_code == 403
    assert ph.get("/api/v1/owner/profit-loss").status_code == 403
    assert ph.get("/api/v1/owner/expenses").status_code == 403
    assert ph.get("/api/v1/auth/users").status_code == 403
    assert ph.get("/api/v1/reports/settings").status_code == 403

    # Create temporary Rx in Pharmacy B directly in DB & verify Pharmacist A is blocked from verifying it
    rx_b_id = None
    with SessionLocal() as db:
        rx_b = Prescription(
            pharmacy_id=uuid.UUID(seeded_ids["pharmacy_b_id"]),
            customer_id=uuid.UUID(seeded_ids["cust_b_id"]) if seeded_ids["cust_b_id"] else None,
            prescription_number=f"RX-SUN-{uuid.uuid4().hex[:6]}",
            doctor_name="Dr. B Isolation",
            status="Pending",
        )
        db.add(rx_b)
        db.commit()
        db.refresh(rx_b)
        rx_b_id = str(rx_b.id)
    try:
        res_verify = ph.post(f"/api/v1/pharmacist/prescriptions/{rx_b_id}/verify", json={"dispensing_notes": "Attempt cross-tenant"})
        assert res_verify.status_code in (403, 404)
    finally:
        with SessionLocal() as db:
            obj = db.query(Prescription).filter(Prescription.id == uuid.UUID(rx_b_id)).first()
            if obj:
                db.delete(obj)
                db.commit()


def test_05_inventory_manager_scope_and_financial_block(seeded_ids):
    """Scenario 5: Inventory Manager manages stock/POs/valuation; blocked from sales revenue, P&L, users."""
    inv = make_authed_client(app, "inventory", "stock123")

    assert inv.get("/api/v1/purchase-orders/inventory/dashboard").status_code == 200
    assert inv.get("/api/v1/batches").status_code == 200
    assert inv.get("/api/v1/medicines").status_code == 200
    assert inv.get("/api/v1/suppliers").status_code == 200
    assert inv.get("/api/v1/reports/inventory-valuation").status_code == 200

    assert inv.get("/api/v1/reports/sales-summary").status_code == 403
    assert inv.get("/api/v1/owner/profit-loss").status_code == 403
    assert inv.get("/api/v1/owner/expenses").status_code == 403
    assert inv.get("/api/v1/sales").status_code == 403
    assert inv.get("/api/v1/auth/users").status_code == 403


def test_06_cashier_pos_only_and_own_transactions_scope(seeded_ids):
    """Scenario 6: Cashier operates POS and views ONLY their own transactions; blocked from master catalog writes, profits, staff."""
    cashier = make_authed_client(app, "cashier", "cashier123")
    owner_a = make_authed_client(app, "owner", "owner123")

    assert cashier.get("/api/v1/sales/cashier/dashboard").status_code == 200
    assert cashier.get("/api/v1/medicines").status_code == 200
    assert cashier.get("/api/v1/customers").status_code == 200

    # Blocked from modifying inventory/medicines, profit reports, employees, settings
    assert cashier.post("/api/v1/medicines", json={"name": "HackMed", "medicine_code": "HACK1"}).status_code == 403
    if seeded_ids["med_a_id"]:
        assert cashier.delete(f"/api/v1/medicines/{seeded_ids['med_a_id']}").status_code == 403
    assert cashier.get("/api/v1/reports/sales-summary").status_code == 403
    assert cashier.get("/api/v1/owner/profit-loss").status_code == 403
    assert cashier.get("/api/v1/auth/users").status_code == 403
    assert cashier.get("/api/v1/reports/settings").status_code == 403

    # Owner creates a sale on Pharmacy A -> Cashier must NOT see Owner's sale in own list or detail
    if seeded_ids["batch_a_id"]:
        owner_sale = owner_a.post("/api/v1/sales", json={
            "customer_name": "Walk-in Owner Test",
            "payment_method": "Cash",
            "items": [{"batch_id": seeded_ids["batch_a_id"], "quantity": 1}],
        })
        assert owner_sale.status_code == 201
        owner_sale_id = owner_sale.json()["id"]

        cashier_sale = cashier.post("/api/v1/sales", json={
            "customer_name": "Walk-in Cashier Test",
            "payment_method": "Cash",
            "items": [{"batch_id": seeded_ids["batch_a_id"], "quantity": 1}],
        })
        assert cashier_sale.status_code == 201
        cashier_sale_id = cashier_sale.json()["id"]

        c_list_ids = {s["id"] for s in cashier.get("/api/v1/sales?limit=100").json()}
        assert cashier_sale_id in c_list_ids
        assert owner_sale_id not in c_list_ids
        assert cashier.get(f"/api/v1/sales/{owner_sale_id}").status_code in (403, 404)


def test_07_customer_portal_personal_isolation(seeded_ids):
    """Scenario 7: Customer A accesses own portal records; blocked from Customer B records and pharmacy internals."""
    cust_a = make_authed_client(app, "customer", "patient123")

    res_dash = cust_a.get("/api/v1/customer-portal/dashboard")
    assert res_dash.status_code == 200
    assert cust_a.get("/api/v1/customer-portal/profile").status_code == 200
    assert cust_a.get("/api/v1/customer-portal/catalog").status_code == 200
    assert cust_a.get("/api/v1/customer-portal/orders").status_code == 200

    # Blocked from Customer B's IDs and invoices
    if seeded_ids["cust_b_id"]:
        assert cust_a.get(f"/api/v1/customer-portal/dashboard?customer_id={seeded_ids['cust_b_id']}").status_code == 403
        assert cust_a.get(f"/api/v1/customer-portal/prescriptions?customer_id={seeded_ids['cust_b_id']}").status_code == 403
        assert cust_a.get(f"/api/v1/customer-portal/orders?customer_id={seeded_ids['cust_b_id']}").status_code == 403
    if seeded_ids["sale_b_id"]:
        assert cust_a.get(f"/api/v1/customer-portal/orders/{seeded_ids['sale_b_id']}").status_code in (403, 404)

    # Blocked from internal pharmacy routes
    assert cust_a.get("/api/v1/medicines").status_code == 403
    assert cust_a.get("/api/v1/customers").status_code == 403
    assert cust_a.get("/api/v1/sales").status_code == 403
    assert cust_a.get("/api/v1/owner/dashboard").status_code == 403
    assert cust_a.get("/api/v1/super-admin/dashboard").status_code == 403


def test_08_unauthenticated_requests_rejected():
    """Scenario 8: Unauthenticated HTTP calls to protected endpoints return 401 Unauthorized."""
    anon = TestClient(app)
    for path in [
        "/api/v1/auth/me",
        "/api/v1/auth/users",
        "/api/v1/super-admin/dashboard",
        "/api/v1/owner/dashboard",
        "/api/v1/pharmacist/dashboard",
        "/api/v1/purchase-orders/dashboard",
        "/api/v1/sales/cashier/dashboard",
        "/api/v1/medicines",
        "/api/v1/sales",
        "/api/v1/customer-portal/profile",
    ]:
        res = anon.get(path)
        assert res.status_code == 401, f"Expected 401 for unauthenticated GET {path}, got {res.status_code}"


def test_09_parameter_manipulation_spoofing_blocked(seeded_ids):
    """Scenario 9: Query/body tampering (pharmacy_id, role escalation, customer_id) is blocked or prevented."""
    owner_b = make_authed_client(app, "owner_b", "owner123")
    cust_a = make_authed_client(app, "customer", "patient123")

    # Query param spoofing across tenants
    assert owner_b.get(f"/api/v1/medicines?pharmacy_id={seeded_ids['pharmacy_a_id']}").status_code == 403
    assert owner_b.get(f"/api/v1/auth/users?pharmacy_id={seeded_ids['pharmacy_a_id']}").status_code == 403
    assert owner_b.get(f"/api/v1/owner/dashboard?pharmacy_id={seeded_ids['pharmacy_a_id']}").status_code == 403

    # Owner attempting privilege escalation to super_admin
    uid = uuid.uuid4().hex[:6]
    esc = owner_b.post("/api/v1/auth/users", json={
        "username": f"esc_{uid}",
        "password": "Password123!",
        "full_name": "Escalation Test",
        "role": "super_admin",
    })
    assert esc.status_code == 403

    # Owner B attempting to create user into Pharmacy A via body payload
    cross_u = owner_b.post("/api/v1/auth/users", json={
        "username": f"cross_{uid}",
        "password": "Password123!",
        "full_name": "Cross Tenant User",
        "role": "cashier",
        "pharmacy_id": seeded_ids["pharmacy_a_id"],
    })
    assert cross_u.status_code == 403

    # Customer A spoofing customer_id in Rx upload body
    if seeded_ids["cust_b_id"]:
        spoof_rx = cust_a.post("/api/v1/customer-portal/prescriptions", json={
            "customer_id": seeded_ids["cust_b_id"],
            "doctor_name": "Dr. Spoof",
            "notes": "Tampered",
        })
        assert spoof_rx.status_code == 403


def test_10_cross_pharmacy_edit_and_delete_blocked(seeded_ids):
    """Scenario 10: Owner B cannot modify or delete Pharmacy A's medicines or expenses."""
    owner_a = make_authed_client(app, "owner", "owner123")
    owner_b = make_authed_client(app, "owner_b", "owner123")

    if seeded_ids["med_a_id"]:
        res_edit = owner_b.put(f"/api/v1/medicines/{seeded_ids['med_a_id']}", json={"name": "Hijacked Name"})
        assert res_edit.status_code == 403
        res_del = owner_b.delete(f"/api/v1/medicines/{seeded_ids['med_a_id']}")
        assert res_del.status_code == 403

    # Expense created by Owner A cannot be deleted by Owner B
    exp_res = owner_a.post("/api/v1/owner/expenses", json={"category": "Audit", "amount": 100.0, "description": "Tenant A only"})
    assert exp_res.status_code == 201
    exp_id = exp_res.json()["id"]
    try:
        assert owner_b.delete(f"/api/v1/owner/expenses/{exp_id}").status_code == 403
    finally:
        assert owner_a.delete(f"/api/v1/owner/expenses/{exp_id}").status_code == 200


def test_11_logout_revokes_jwt_session_permanently():
    """Scenario 11: Logout revokes the JWT token server-side so subsequent requests return 401."""
    client = TestClient(app)
    token = login_and_get_token(client, "cashier", "cashier123")
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    res_logout = client.post("/api/v1/auth/logout", headers=headers)
    assert res_logout.status_code == 200

    # Reusing revoked token must immediately return 401
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.get("/api/v1/sales/cashier/dashboard", headers=headers).status_code == 401


def test_12_existing_data_integrity_and_tenant_registration(seeded_ids):
    """Scenario 12: Pre-seeded pharmacies and data are preserved and patient self-registration isolates tenant."""
    owner_a = make_authed_client(app, "owner", "owner123")
    meds_a = owner_a.get("/api/v1/medicines?limit=500").json()
    assert len(meds_a) >= 1

    uid = uuid.uuid4().hex[:8]
    anon = TestClient(app)
    reg = anon.post("/api/v1/customer-portal/register", json={
        "name": f"Tenant B Patient {uid}",
        "phone": f"90{uuid.uuid4().int % 10**8:08d}",
        "email": f"patientb_{uid}@example.com",
        "address": "Sunrise Annex",
        "password": "Password123!",
        "pharmacy_id": seeded_ids["pharmacy_b_id"],
    })
    assert reg.status_code == 201

    new_pt = make_authed_client(app, f"patientb_{uid}@example.com", "Password123!")
    assert new_pt.get("/api/v1/auth/me").json()["pharmacy_id"] == seeded_ids["pharmacy_b_id"]
    cat_names = {m["name"] for m in new_pt.get("/api/v1/customer-portal/catalog").json()}
    assert "Atorvastatin 20mg Sunrise" in cat_names

    # Cleanup synthetic test patient
    with SessionLocal() as db:
        u = db.query(User).filter(User.username == f"patientb_{uid}@example.com").first()
        if u:
            db.delete(u)
            db.flush()
        c = db.query(Customer).filter(Customer.email == f"patientb_{uid}@example.com").first()
        if c:
            db.delete(c)
        db.commit()


def test_13_hierarchical_user_management_and_password_reset_flow(seeded_ids):
    """Scenario 13: Owner role restrictions, self-protection, password reset rotation & scoped audit logs."""
    owner_a = make_authed_client(app, "owner", "owner123")
    owner_b = make_authed_client(app, "owner_b", "owner123")
    uid = uuid.uuid4().hex[:6]

    # Owner cannot create super_admin, owner, or supplier
    for forbidden_role in ("super_admin", "owner", "supplier"):
        r_forbid = owner_a.post("/api/v1/auth/users", json={
            "username": f"forbid_{forbidden_role}_{uid}",
            "password": "Password123!",
            "full_name": "Forbidden Role Test",
            "role": forbidden_role,
        })
        assert r_forbid.status_code == 403

    # Owner can create pharmacist
    uname = f"staff_{uid}"
    r_ok = owner_a.post("/api/v1/auth/users", json={
        "username": uname,
        "password": "InitialPass123!",
        "full_name": "Staff Pharmacist",
        "role": "pharmacist",
        "email": f"{uname}@medicare.com",
    })
    assert r_ok.status_code == 200, r_ok.text
    staff_user = r_ok.json()
    staff_id = staff_user["id"]
    assert "hashed_password" not in staff_user and "password" not in staff_user

    try:
        # Owner cannot change own role or deactivate self
        me_a = owner_a.get("/api/v1/auth/me").json()
        assert owner_a.put(f"/api/v1/auth/users/{me_a['id']}", json={"role": "super_admin"}).status_code in (400, 403)
        assert owner_a.put(f"/api/v1/auth/users/{me_a['id']}/toggle-active").status_code == 400

        # Owner B cannot reset Pharmacy A user's password
        assert owner_b.post(f"/api/v1/auth/users/{staff_id}/reset-password", json={}).status_code == 403

        # Staff logs in with initial password -> get active token
        staff_client = TestClient(app)
        old_tok = login_and_get_token(staff_client, uname, "InitialPass123!")

        # Owner A triggers password reset -> returns temp password, sets must_change_password=True, revokes old session
        reset_res = owner_a.post(f"/api/v1/auth/users/{staff_id}/reset-password", json={})
        assert reset_res.status_code == 200, reset_res.text
        reset_data = reset_res.json()
        temp_pw = reset_data["temporary_password"]
        assert reset_data["must_change_password"] is True
        assert temp_pw != "InitialPass123!"

        # Old token must now be revoked (401)
        assert staff_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_tok}"}).status_code == 401

        # Login with temporary password -> must_change_password is True
        login_res = staff_client.post("/api/v1/auth/login", json={"username": uname, "password": temp_pw})
        assert login_res.status_code == 200
        assert login_res.json()["user"]["must_change_password"] is True
        temp_tok = login_res.json()["access_token"]

        # Complete forced password change
        chg = staff_client.post(
            "/api/v1/auth/change-password",
            json={"current_password": temp_pw, "new_password": "NewPersonalPass99!"},
            headers={"Authorization": f"Bearer {temp_tok}"},
        )
        assert chg.status_code == 200, chg.text
        assert chg.json()["must_change_password"] is False

        # Scoped audit logs for Owner A include staff events & never leak Pharmacy B
        logs_a = owner_a.get("/api/v1/auth/audit-logs?limit=50").json()
        assert any(l["action"] == "ADMIN_RESET_PASSWORD" and uname in l["details"] for l in logs_a)
        assert all(l["pharmacy_id"] == seeded_ids["pharmacy_a_id"] for l in logs_a)
    finally:
        owner_a.delete(f"/api/v1/auth/users/{staff_id}")
