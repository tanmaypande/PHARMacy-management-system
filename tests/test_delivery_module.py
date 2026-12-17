"""
End-to-End Test Suite for Outbound Patient Home Delivery Module:
- Marking eligible retail sale for delivery (auto cold-chain detection & 4-digit OTP issuance)
- Courier RBAC & tenant/courier isolation
- Status lifecycle (Packed -> Assigned -> Dispatched -> Out for Delivery -> Delivered)
- Cold-chain dispatch & handover gates
- Wrong OTP brute-force counter & OTP verification
- COD collection & Sale payment settlement + cashier COD reconciliation
- Failed / Returned delivery -> automatic SalesReturn Quarantine entry
- Customer portal live delivery tracking & cross-patient isolation
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.models.batch import MedicineBatch
from app.models.customer import Customer
from app.models.delivery import Delivery
from app.models.medicine import Category, Medicine
from app.models.pharmacy import Pharmacy, Notification
from app.models.sale import SalesReturn
from app.models.user import User
from app.core.security import hash_password
from tests.auth_helpers import make_authed_client


@pytest.fixture
def delivery_env():
    db = SessionLocal()
    try:
        owner = db.query(User).filter(User.username == "owner").first()
        pid = owner.pharmacy_id if owner and owner.pharmacy_id else db.query(Pharmacy).first().id
        courier = db.query(User).filter(User.username == "delivery", User.pharmacy_id == pid).first()
        if not courier:
            courier = User(
                username="delivery",
                hashed_password=hash_password("delivery123"),
                full_name="Arjun Verma (Home Delivery Courier)",
                role="delivery_personnel",
                pharmacy_id=pid,
                email="delivery@medicare.com",
                phone="9876543214",
                is_active=True,
            )
            db.add(courier)
            db.flush()
        customer_user = db.query(User).filter(User.username == "customer", User.pharmacy_id == pid).first()
        if not customer_user:
            customer_user = db.query(User).filter(User.role == "customer", User.pharmacy_id == pid).first()
        customer = db.query(Customer).filter(Customer.id == customer_user.customer_id).first()

        # Other pharmacy & courier for tenant/courier isolation
        other_pharm = db.query(Pharmacy).filter(Pharmacy.id != pid).first()
        if not other_pharm:
            other_pharm = Pharmacy(
                name=f"Delivery Isolation Pharm {uuid.uuid4().hex[:5]}",
                license_number=f"DLV-ISO-{uuid.uuid4().hex[:5]}",
                owner_name="Iso Owner",
                email=f"iso_{uuid.uuid4().hex[:5]}@pharm.test",
                phone="9876543210",
                status="active",
            )
            db.add(other_pharm)
            db.flush()

        # Secondary courier in SAME pharmacy to verify unassigned courier isolation
        second_uname = f"courier2_{uuid.uuid4().hex[:5]}"
        second_courier = User(
            username=second_uname,
            hashed_password=hash_password("courier2pw"),
            full_name="Second Courier",
            role="delivery_personnel",
            pharmacy_id=pid,
            phone="9876543219",
            is_active=True,
        )
        db.add(second_courier)

        cat = db.query(Category).filter(Category.pharmacy_id == pid).first()
        if not cat:
            cat = Category(name=f"ColdChain {uuid.uuid4().hex[:4]}", pharmacy_id=pid)
            db.add(cat)
            db.flush()

        # Refrigerated cold-chain OTC medicine & normal OTC medicine
        cold_med = Medicine(
            name=f"Insulin Glargine Cold {uuid.uuid4().hex[:4]}",
            medicine_code=f"INS-{uuid.uuid4().hex[:5].upper()}",
            generic_name="Insulin Glargine",
            category_id=cat.id,
            pharmacy_id=pid,
            prescription_required=False,
            storage_instructions="Store refrigerated at 2-8°C",
            reorder_level=5,
        )
        normal_med = Medicine(
            name=f"Vitamin C Tabs {uuid.uuid4().hex[:4]}",
            medicine_code=f"VIT-{uuid.uuid4().hex[:5].upper()}",
            generic_name="Ascorbic Acid",
            category_id=cat.id,
            pharmacy_id=pid,
            prescription_required=False,
            storage_instructions="Cool dry place",
            reorder_level=5,
        )
        db.add_all([cold_med, normal_med])
        db.flush()

        exp = date.today() + timedelta(days=240)
        cold_batch = MedicineBatch(
            medicine_id=cold_med.id,
            pharmacy_id=pid,
            batch_number=f"LOT-INS-{uuid.uuid4().hex[:4].upper()}",
            expiry_date=exp,
            cost_price=Decimal("100.00"),
            selling_price=Decimal("250.00"),
            quantity=30,
            is_active=True,
        )
        normal_batch = MedicineBatch(
            medicine_id=normal_med.id,
            pharmacy_id=pid,
            batch_number=f"LOT-VIT-{uuid.uuid4().hex[:4].upper()}",
            expiry_date=exp,
            cost_price=Decimal("20.00"),
            selling_price=Decimal("60.00"),
            quantity=30,
            is_active=True,
        )
        db.add_all([cold_batch, normal_batch])
        db.commit()

        return {
            "pharmacy_id": str(pid),
            "courier_id": str(courier.id),
            "second_courier_username": second_uname,
            "customer_id": str(customer.id),
            "customer_name": customer.name,
            "customer_phone": customer.phone or "9876543210",
            "cold_batch_id": str(cold_batch.id),
            "normal_batch_id": str(normal_batch.id),
            "normal_med_id": str(normal_med.id),
        }
    finally:
        db.close()


def test_delivery_cold_chain_otp_cod_and_customer_tracking(delivery_env):
    owner_client = make_authed_client(app, "owner", "owner123")
    courier_client = make_authed_client(app, "delivery", "delivery123")
    other_courier_client = make_authed_client(app, delivery_env["second_courier_username"], "courier2pw")
    customer_client = make_authed_client(app, "customer", "patient123")

    # Delivery courier must NOT access billing / sales creation (strict RBAC)
    r_rbac = courier_client.post("/api/v1/sales", json={"items": []})
    assert r_rbac.status_code == 403

    # 1. Create a COD pending-balance sale containing refrigerated cold-chain item
    r_sale = owner_client.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "amount_paid": 0,
            "discount_percent": 0,
            "tax_percent": 0,
            "items": [{"batch_id": delivery_env["cold_batch_id"], "quantity": 2}],
        },
    )
    assert r_sale.status_code == 201, r_sale.text
    sale = r_sale.json()
    sale_id = sale["id"]
    assert float(sale["balance_due"]) == pytest.approx(500.00, rel=1e-3)

    # 2. Schedule home delivery without courier first
    r_dlv = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale_id,
            "delivery_address": "Flat 402, Lotus Residency, Pune 411001",
            "contact_phone": delivery_env["customer_phone"],
            "payment_mode": "COD",
        },
    )
    assert r_dlv.status_code == 201, r_dlv.text
    dlv = r_dlv.json()
    dlv_id = dlv["id"]
    assert "delivery_otp_for_customer" not in dlv
    assert "customer_delivery_otp" not in dlv
    r_cust_trk = customer_client.get(f"/api/v1/customer-portal/orders/{sale_id}/delivery")
    assert r_cust_trk.status_code == 200, r_cust_trk.text
    otp_code = r_cust_trk.json()["customer_delivery_otp"]
    assert len(otp_code) == 4 and otp_code.isdigit()
    assert dlv["status"] == "Packed"
    assert dlv["requires_cold_chain"] is True
    assert dlv["payment_mode"] == "COD"
    assert float(dlv["cod_amount"]) == pytest.approx(500.00, rel=1e-3)

    # Duplicate delivery for same invoice is blocked
    r_dup = owner_client.post(
        "/api/v1/deliveries",
        json={"sale_id": sale_id, "delivery_address": "Dup Addr 123"},
    )
    assert r_dup.status_code == 400

    # 3. Assign courier
    r_assign = owner_client.post(
        f"/api/v1/deliveries/{dlv_id}/assign",
        json={"courier_id": delivery_env["courier_id"]},
    )
    assert r_assign.status_code == 200
    assert r_assign.json()["status"] == "Assigned"

    # Second unassigned courier CANNOT view or update this delivery
    assert other_courier_client.get(f"/api/v1/deliveries/{dlv_id}").status_code == 403
    assert (
        other_courier_client.post(
            f"/api/v1/deliveries/{dlv_id}/status",
            json={"status": "Dispatched", "cold_chain_checked": True},
        ).status_code
        == 403
    )

    # 4. Dispatch without cold-chain check must FAIL for Insulin
    r_bad_disp = courier_client.post(
        f"/api/v1/deliveries/{dlv_id}/status",
        json={"status": "Dispatched", "cold_chain_checked": False},
    )
    assert r_bad_disp.status_code == 400
    assert "COLD-CHAIN" in r_bad_disp.text.upper()

    # Dispatch WITH cold-chain check succeeds, then Out for Delivery
    r_disp = courier_client.post(
        f"/api/v1/deliveries/{dlv_id}/status",
        json={"status": "Dispatched", "cold_chain_checked": True},
    )
    assert r_disp.status_code == 200
    assert r_disp.json()["cold_chain_dispatch_checked"] is True

    r_ofd = courier_client.post(
        f"/api/v1/deliveries/{dlv_id}/status",
        json={"status": "Out for Delivery", "cold_chain_checked": True},
    )
    assert r_ofd.status_code == 200
    assert r_ofd.json()["status"] == "Out for Delivery"

    # 5. Customer Portal live tracking sees Out for Delivery & full event timeline
    r_track = customer_client.get(f"/api/v1/customer-portal/orders/{sale_id}/delivery")
    assert r_track.status_code == 200, r_track.text
    tr = r_track.json()
    assert tr["status"] == "Out for Delivery"
    assert len(tr["events"]) >= 4

    # 6. Handover OTP checks: missing cold-chain handover check fails, wrong OTP increments attempt
    r_no_handover = courier_client.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={"otp_code": otp_code, "cold_chain_handover_checked": False, "cod_collected_amount": 500},
    )
    assert r_no_handover.status_code == 400

    wrong_otp = "0000" if otp_code != "0000" else "9999"
    r_wrong = courier_client.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={"otp_code": wrong_otp, "cold_chain_handover_checked": True, "cod_collected_amount": 500},
    )
    assert r_wrong.status_code == 400
    assert "attempt 1/5" in r_wrong.text

    # 7. Correct OTP + cold-chain handover + COD collected succeeds & settles Sale
    r_ok = courier_client.post(
        f"/api/v1/deliveries/{dlv_id}/verify-otp",
        json={
            "otp_code": otp_code,
            "delivered_to_name": "John Patient",
            "cold_chain_handover_checked": True,
            "cod_collected_amount": 500,
            "proof_of_delivery_notes": "Handed at door with ice pack",
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    done_dlv = r_ok.json()
    assert done_dlv["status"] == "Delivered"
    assert done_dlv["otp_verified"] is True
    assert float(done_dlv["cod_collected_amount"]) == pytest.approx(500.00, rel=1e-3)

    # Reconcile COD by cashier/owner
    r_rec = owner_client.post(f"/api/v1/deliveries/{dlv_id}/reconcile-cod")
    assert r_rec.status_code == 200
    assert r_rec.json()["cod_reconciled"] is True

    # Sale is now Paid with balance_due == 0
    r_sale_after = owner_client.get(f"/api/v1/sales/{sale_id}")
    assert r_sale_after.status_code == 200
    assert r_sale_after.json()["payment_status"] == "Paid"
    assert float(r_sale_after.json()["balance_due"]) == pytest.approx(0.0, abs=1e-3)


def test_returned_delivery_quarantines_medicine(delivery_env):
    owner_client = make_authed_client(app, "owner", "owner123")
    courier_client = make_authed_client(app, "delivery", "delivery123")

    r_sale = owner_client.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "items": [{"batch_id": delivery_env["normal_batch_id"], "quantity": 1}],
        },
    )
    assert r_sale.status_code == 201
    sale_id = r_sale.json()["id"]

    r_dlv = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale_id,
            "delivery_address": "12 MG Road, Pune",
            "courier_id": delivery_env["courier_id"],
            "payment_mode": "Prepaid",
        },
    )
    assert r_dlv.status_code == 201
    dlv_id = r_dlv.json()["id"]

    # Mark Failed then Returned -> auto-creates SalesReturn into Quarantine
    assert (
        courier_client.post(
            f"/api/v1/deliveries/{dlv_id}/status",
            json={"status": "Failed", "failure_reason": "Patient unavailable at door"},
        ).status_code
        == 200
    )
    r_ret = owner_client.post(
        f"/api/v1/deliveries/{dlv_id}/status",
        json={"status": "Returned", "notes": "Sealed bottle returned to dispensary"},
    )
    assert r_ret.status_code == 200, r_ret.text
    ret_dlv = r_ret.json()
    assert ret_dlv["status"] == "Returned"
    assert ret_dlv["return_quarantine_id"] is not None

    # Stock is NOT automatically re-added until Pharmacist inspects Quarantine!
    db = SessionLocal()
    try:
        sr = db.query(SalesReturn).filter(SalesReturn.id == ret_dlv["return_quarantine_id"]).first()
        assert sr is not None
        assert len(sr.items) == 1
        assert sr.items[0].inspection_status == "Quarantined"
        batch_now = db.query(MedicineBatch).filter(MedicineBatch.id == delivery_env["normal_batch_id"]).first()
        assert int(batch_now.quantity) == 29  # Not restocked until quarantine inspection passes
    finally:
        db.close()


def test_owner_creates_and_uses_delivery_person(delivery_env):
    """Owner can create a pharmacy-scoped delivery_personnel user who logs in, appears in couriers & delivers."""
    owner_client = make_authed_client(app, "owner", "owner123")
    courier_existing = make_authed_client(app, "delivery", "delivery123")
    customer_client = make_authed_client(app, "customer", "patient123")

    suffix = uuid.uuid4().hex[:6]
    new_uname = f"dlv_staff_{suffix}"
    new_email = f"{new_uname}@medicare.test"
    new_pw = "Courier@123"

    # 1. Invalid 9-digit mobile must be rejected (frontend & backend consistency)
    r_bad_phone = owner_client.post(
        "/api/v1/auth/users",
        json={
            "username": new_uname,
            "password": new_pw,
            "full_name": "Vikram Courier",
            "role": "delivery_personnel",
            "email": new_email,
            "phone": "98765",
        },
    )
    assert r_bad_phone.status_code == 400

    # 2. Privilege escalation (owner creating super_admin) must remain blocked (403)
    r_esc = owner_client.post(
        "/api/v1/auth/users",
        json={
            "username": f"sa_esc_{suffix}",
            "password": new_pw,
            "full_name": "Blocked Escalation",
            "role": "super_admin",
            "email": f"esc_{suffix}@medicare.test",
            "phone": "9876543299",
        },
    )
    assert r_esc.status_code == 403

    # 3. Non-owner roles (existing courier, customer) cannot create delivery_personnel accounts
    r_non_owner = courier_client_resp = courier_existing.post(
        "/api/v1/auth/users",
        json={
            "username": f"unauth_{suffix}",
            "password": new_pw,
            "full_name": "Unauthorized Courier",
            "role": "delivery_personnel",
            "phone": "9876543288",
        },
    )
    assert courier_client_resp.status_code == 403
    assert (
        customer_client.post(
            "/api/v1/auth/users",
            json={
                "username": f"unauth_c_{suffix}",
                "password": new_pw,
                "full_name": "Unauthorized Courier",
                "role": "delivery_personnel",
                "phone": "9876543277",
            },
        ).status_code
        == 403
    )

    # 4. Owner successfully creates delivery_personnel scoped strictly to owner's pharmacy
    r_create = owner_client.post(
        "/api/v1/auth/users",
        json={
            "username": new_uname,
            "password": new_pw,
            "full_name": f"Vikram Courier {suffix}",
            "role": "delivery_personnel",
            "email": new_email,
            "phone": "9876543218",
            "address": "18 Delivery Hub, Pune",
            "is_active": True,
        },
    )
    assert r_create.status_code == 200, r_create.text
    created = r_create.json()
    assert created["username"] == new_uname
    assert created["role"] == "delivery_personnel"
    assert str(created["pharmacy_id"]) == delivery_env["pharmacy_id"]

    # 5. Update role/details for delivery_personnel succeeds for owner
    r_upd = owner_client.put(
        f"/api/v1/auth/users/{created['id']}",
        json={"role": "delivery_personnel", "address": "19 Delivery Hub, Pune"},
    )
    assert r_upd.status_code == 200, r_upd.text
    assert r_upd.json()["role"] == "delivery_personnel"

    # 6. Newly created courier appears in active couriers dropdown & can log in and complete delivery
    r_couriers = owner_client.get("/api/v1/deliveries/couriers")
    assert r_couriers.status_code == 200
    assert any(c["id"] == created["id"] for c in r_couriers.json())

    new_courier_client = make_authed_client(app, new_uname, new_pw)
    r_sale = owner_client.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "items": [{"batch_id": delivery_env["normal_batch_id"], "quantity": 1}],
        },
    )
    assert r_sale.status_code == 201
    r_dlv = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": r_sale.json()["id"],
            "delivery_address": "88 Station Road, Pune",
            "courier_id": created["id"],
            "payment_mode": "Prepaid",
        },
    )
    assert r_dlv.status_code == 201
    dlv = r_dlv.json()
    assert dlv["courier_id"] == created["id"]

    r_list = new_courier_client.get("/api/v1/deliveries")
    assert r_list.status_code == 200
    dlv_entry = next(d for d in r_list.json() if d["id"] == dlv["id"])
    assert dlv_entry["order_amount"] == pytest.approx(float(r_sale.json()["total_amount"]), rel=1e-3)
    assert dlv_entry["payment_status"] == "Paid"
    assert dlv_entry["courier_phone"] == "9876543218"


def test_delivery_cancel_reschedule_workloads_and_reports(delivery_env):
    """Verify Cancelled/Reschedule workflows, date/status filters, courier workloads & live Delivery Report."""
    owner_client = make_authed_client(app, "owner", "owner123")

    r_sale = owner_client.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "items": [{"batch_id": delivery_env["normal_batch_id"], "quantity": 1}],
        },
    )
    assert r_sale.status_code == 201
    sale_id = r_sale.json()["id"]

    r_dlv = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale_id,
            "delivery_address": "55 FC Road, Pune",
            "payment_mode": "Prepaid",
        },
    )
    assert r_dlv.status_code == 201
    dlv_id = r_dlv.json()["id"]

    # Status='Pending' alias returns Packed order
    r_pend = owner_client.get("/api/v1/deliveries?status=Pending")
    assert r_pend.status_code == 200
    assert any(d["id"] == dlv_id and d["status"] == "Packed" for d in r_pend.json())

    # Cancel -> Reschedule (Assigned)
    r_cancel = owner_client.post(
        f"/api/v1/deliveries/{dlv_id}/status",
        json={"status": "Cancelled", "failure_reason": "Patient requested evening reschedule"},
    )
    assert r_cancel.status_code == 200, r_cancel.text
    assert r_cancel.json()["status"] == "Cancelled"

    r_fc = owner_client.get("/api/v1/deliveries", params={"status": "Failed / Cancelled"})
    assert r_fc.status_code == 200
    assert any(d["id"] == dlv_id for d in r_fc.json())

    # Reschedule back to Assigned and assign courier
    assert (
        owner_client.post(
            f"/api/v1/deliveries/{dlv_id}/status",
            json={"status": "Assigned", "notes": "Rescheduled for 6 PM slot"},
        ).status_code
        == 200
    )
    assert (
        owner_client.post(
            f"/api/v1/deliveries/{dlv_id}/assign",
            json={"courier_id": delivery_env["courier_id"]},
        ).status_code
        == 200
    )

    # Couriers endpoint includes real workload metrics & date filters work
    today_iso = date.today().isoformat()
    r_today = owner_client.get("/api/v1/deliveries", params={"date_from": today_iso, "date_to": today_iso})
    assert r_today.status_code == 200
    assert any(d["id"] == dlv_id for d in r_today.json())

    r_couriers = owner_client.get("/api/v1/deliveries/couriers", params={"include_inactive": "true"})
    assert r_couriers.status_code == 200
    c_row = next(c for c in r_couriers.json() if c["id"] == delivery_env["courier_id"])
    assert "assigned_count" in c_row and c_row["assigned_count"] >= 1
    assert "total_deliveries" in c_row and c_row["total_deliveries"] >= 1

    # Live Delivery Report endpoint returns DB-aggregated totals
    r_rep = owner_client.get("/api/v1/deliveries/reports/summary")
    assert r_rep.status_code == 200, r_rep.text
    rep = r_rep.json()
    assert rep["total_deliveries"] >= 1
    assert isinstance(rep["courier_performance"], list)
    assert any(c["id"] == delivery_env["courier_id"] for c in rep["courier_performance"])


def test_complete_delivery_audit_10_scenarios(delivery_env):
    """
    End-to-End Verification of all 10 Delivery Functional Audit scenarios:
    eligible sales, duplicate blocking, inactive courier rejection, invalid transitions,
    edit delivery & courier details, reschedule/reassignment history, safe courier delete guard,
    report DB reconciliation, and session-restart persistence.
    """
    owner_client = make_authed_client(app, "owner", "owner123")
    courier_client = make_authed_client(app, "delivery", "delivery123")
    second_c_uname = delivery_env["second_courier_username"]

    # Create a sale and verify it appears in /eligible-sales before delivery scheduling
    r_sale1 = owner_client.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "items": [{"batch_id": delivery_env["normal_batch_id"], "quantity": 1}],
        },
    )
    assert r_sale1.status_code == 201
    sale1_id = r_sale1.json()["id"]

    r_elig = owner_client.get("/api/v1/deliveries/eligible-sales")
    assert r_elig.status_code == 200
    assert any(s["id"] == sale1_id for s in r_elig.json())

    # TEST 1: Create delivery -> removed from /eligible-sales -> duplicate creation blocked (400)
    r_dlv1 = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale1_id,
            "recipient_name": delivery_env["customer_name"],
            "contact_phone": "9876543210",
            "delivery_address": "101 Wellness Boulevard, Pune",
            "payment_mode": "Prepaid",
        },
    )
    assert r_dlv1.status_code == 201, r_dlv1.text
    dlv1 = r_dlv1.json()
    dlv1_id = dlv1["id"]
    assert "delivery_otp_for_customer" not in dlv1
    cust_c = make_authed_client(app, "customer", "patient123")
    otp1 = cust_c.get(f"/api/v1/customer-portal/orders/{sale1_id}/delivery").json()["customer_delivery_otp"]
    assert dlv1["status"] == "Packed"

    r_elig_after = owner_client.get("/api/v1/deliveries/eligible-sales")
    assert not any(s["id"] == sale1_id for s in r_elig_after.json())

    r_dup = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale1_id,
            "delivery_address": "Duplicate Address, Pune",
            "payment_mode": "Prepaid",
        },
    )
    assert r_dup.status_code == 400

    # Invalid transition: Packed -> Out for Delivery (without courier) must fail (400)
    assert (
        owner_client.post(
            f"/api/v1/deliveries/{dlv1_id}/status",
            json={"status": "Out for Delivery"},
        ).status_code
        == 400
    )

    # Create a temporary unused courier, disable it -> assigning inactive courier must fail (400)
    suffix = uuid.uuid4().hex[:5]
    r_tmp_c = owner_client.post(
        "/api/v1/auth/users",
        json={
            "username": f"tmp_dlv_{suffix}",
            "password": "TempCourier@123",
            "full_name": f"Temp Courier {suffix}",
            "role": "delivery_personnel",
            "email": f"tmp_{suffix}@medicare.test",
            "phone": "9876543266",
            "address": "Old Hub 1",
            "is_active": True,
        },
    )
    assert r_tmp_c.status_code == 200
    tmp_cid = r_tmp_c.json()["id"]
    assert owner_client.put(f"/api/v1/auth/users/{tmp_cid}/toggle-active").status_code == 200

    r_inact = owner_client.post(f"/api/v1/deliveries/{dlv1_id}/assign", json={"courier_id": tmp_cid})
    assert r_inact.status_code == 400

    # Reactivate & confirm unused courier CAN be deleted cleanly, while courier WITH history cannot
    assert owner_client.put(f"/api/v1/auth/users/{tmp_cid}/toggle-active").status_code == 200
    assert owner_client.delete(f"/api/v1/auth/users/{tmp_cid}").status_code == 200

    # TEST 2 & 8: Assign primary courier + Edit delivery details (mobile validation + update)
    assert (
        owner_client.post(
            f"/api/v1/deliveries/{dlv1_id}/assign",
            json={"courier_id": delivery_env["courier_id"]},
        ).status_code
        == 200
    )
    assert (
        owner_client.put(
            f"/api/v1/deliveries/{dlv1_id}",
            json={"contact_phone": "123"},
        ).status_code
        == 400
    )
    r_edit_dlv = owner_client.put(
        f"/api/v1/deliveries/{dlv1_id}",
        json={
            "recipient_name": "Updated Patient Name",
            "contact_phone": "9811223344",
            "delivery_address": "202 Revised Pharmacy Lane, Pune",
            "notes": "Patient shifted to Flat 202",
        },
    )
    assert r_edit_dlv.status_code == 200, r_edit_dlv.text
    assert r_edit_dlv.json()["recipient_name"] == "Updated Patient Name"
    assert r_edit_dlv.json()["contact_phone"] == "9811223344"

    # Deleting courier who has delivery history must be blocked cleanly (400)
    r_del_hist = owner_client.delete(f"/api/v1/auth/users/{delivery_env['courier_id']}")
    assert r_del_hist.status_code == 400

    # TEST 3 & 4: Out for Delivery -> OTP Verify -> Delivered -> further edits/reassignments blocked
    assert (
        courier_client.post(
            f"/api/v1/deliveries/{dlv1_id}/status",
            json={"status": "Out for Delivery", "notes": "Left pharmacy on route"},
        ).status_code
        == 200
    )
    r_done = courier_client.post(
        f"/api/v1/deliveries/{dlv1_id}/verify-otp",
        json={"otp_code": otp1, "delivered_to_name": "Updated Patient Name"},
    )
    assert r_done.status_code == 200, r_done.text
    assert r_done.json()["status"] == "Delivered"

    # Cannot edit or transition a finalized Delivered order
    assert (
        owner_client.put(
            f"/api/v1/deliveries/{dlv1_id}",
            json={"delivery_address": "Should Fail Address"},
        ).status_code
        == 400
    )
    assert (
        owner_client.post(
            f"/api/v1/deliveries/{dlv1_id}/status",
            json={"status": "Failed", "failure_reason": "Cannot fail after delivered"},
        ).status_code
        == 400
    )

    # TEST 6, 7 & 9: Second delivery -> Failed (<4 chars rejected) -> Failed -> Reschedule & Reassign -> Cancel
    r_sale2 = owner_client.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "items": [{"batch_id": delivery_env["normal_batch_id"], "quantity": 1}],
        },
    )
    assert r_sale2.status_code == 201
    dlv2_id = owner_client.post(
        "/api/v1/deliveries",
        json={
            "sale_id": r_sale2.json()["id"],
            "delivery_address": "303 Camp Road, Pune",
            "courier_id": delivery_env["courier_id"],
            "payment_mode": "Prepaid",
        },
    ).json()["id"]

    # Too short failure reason rejected (400)
    assert (
        courier_client.post(
            f"/api/v1/deliveries/{dlv2_id}/status",
            json={"status": "Failed", "failure_reason": "No"},
        ).status_code
        == 400
    )
    assert (
        courier_client.post(
            f"/api/v1/deliveries/{dlv2_id}/status",
            json={"status": "Failed", "failure_reason": "Door locked on first attempt"},
        ).status_code
        == 200
    )

    # Reassign to second courier & verify assignment history event includes both couriers
    r_c2_list = owner_client.get("/api/v1/deliveries/couriers")
    c2_id = next(c["id"] for c in r_c2_list.json() if c["username"] == second_c_uname)
    r_reass = owner_client.post(f"/api/v1/deliveries/{dlv2_id}/assign", json={"courier_id": c2_id})
    assert r_reass.status_code == 200, r_reass.text
    assert r_reass.json()["status"] == "Assigned"
    assert any("Reassigned" in ev["notes"] for ev in r_reass.json()["events"])

    # Cancel and verify persisted in fresh session & reflected in live report counts
    assert (
        owner_client.post(
            f"/api/v1/deliveries/{dlv2_id}/status",
            json={"status": "Cancelled", "failure_reason": "Customer requested store pickup instead"},
        ).status_code
        == 200
    )

    # TEST 5 & 10: Fresh client/DB verification matching report counters vs actual DB rows
    fresh_owner = make_authed_client(app, "owner", "owner123")
    rep = fresh_owner.get("/api/v1/deliveries/reports/summary").json()
    with SessionLocal() as db:
        pid = uuid.UUID(delivery_env["pharmacy_id"])
        db_rows = db.query(Delivery).filter(Delivery.pharmacy_id == pid).all()
        assert rep["total_deliveries"] == len(db_rows)
        assert rep["delivered_count"] == sum(1 for r in db_rows if r.status == "Delivered")
        assert rep["cancelled_count"] == sum(1 for r in db_rows if r.status == "Cancelled")
        assert rep["pending_count"] == sum(1 for r in db_rows if r.status == "Packed")


def test_schedule_delivery_bill_preview_paid_unpaid_partial_cod_and_ui_parity(delivery_env):
    """
    Verifies the complete improved Schedule Patient Delivery flow:
    - Eligible bills & /bill-preview/{sale_id} return full items, discount, tax, total, paid & balance_due
    - Paid, Unpaid/Pending (COD), and Partially Paid bills synchronize payment_mode & cod_amount accurately
    - Contact/address override on Delivery never mutates original Sale or Customer DB records
    - Duplicate delivery creation for same invoice is rejected (400)
    - Delivery personnel view exact order_items, payment breakdown & customer details
    - CreateDeliveryModal removes manual UUID & redundant contact/phone fields unless missing/toggled
    """
    import os
    import sys
    import pathlib
    import customtkinter as ctk
    from app.models.sale import Sale
    from app.ui.delivery.delivery_view import CreateDeliveryModal, DeliveryView

    owner_c = make_authed_client(app, "owner", "owner123")
    courier_c = make_authed_client(app, "delivery", "delivery123")

    # Save original Customer DB record snapshot to prove zero mutation after delivery override
    with SessionLocal() as db:
        cust_before = db.get(Customer, uuid.UUID(delivery_env["customer_id"]))
        orig_cust_name = cust_before.name
        orig_cust_phone = cust_before.phone
        orig_cust_addr = cust_before.address

    # 1. PAID bill (multi-item with 10% discount + 5% tax)
    # 2*250 + 1*60 = 560; 10% disc = 56 -> taxable 504; 5% tax = 25.20 -> total 529.20
    r_paid = owner_c.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "discount_percent": 10.0,
            "tax_percent": 5.0,
            "items": [
                {"batch_id": delivery_env["cold_batch_id"], "quantity": 2},
                {"batch_id": delivery_env["normal_batch_id"], "quantity": 1},
            ],
        },
    )
    assert r_paid.status_code == 201, r_paid.text
    paid_sale = r_paid.json()

    # Verify bill-preview returns complete itemized & financial breakdown
    prev_paid = owner_c.get(f"/api/v1/deliveries/bill-preview/{paid_sale['id']}").json()
    assert prev_paid["invoice_number"] == paid_sale["invoice_number"]
    assert len(prev_paid["items"]) == 2
    assert float(prev_paid["subtotal"]) == pytest.approx(560.00, abs=0.05)
    assert float(prev_paid["discount_amount"]) == pytest.approx(56.00, abs=0.05)
    assert float(prev_paid["tax_amount"]) == pytest.approx(25.20, abs=0.05)
    assert float(prev_paid["total_amount"]) == pytest.approx(529.20, abs=0.05)
    assert float(prev_paid["balance_due"]) == pytest.approx(0.00, abs=0.01)
    assert prev_paid["payment_status"] == "Paid"
    assert prev_paid["already_scheduled"] is False

    # Create delivery with delivery-only recipient/phone override -> verify Sale/Customer unchanged & courier sees items
    r_dlv_paid = owner_c.post(
        "/api/v1/deliveries",
        json={
            "sale_id": paid_sale["id"],
            "recipient_name": "Caregiver Proxy",
            "contact_phone": "9988776655",
            "delivery_address": "Tower B Apt 901, Viman Nagar, Pune",
            "courier_id": delivery_env["courier_id"],
            "payment_mode": "Prepaid",
            "delivery_notes": "Ring bell twice",
        },
    )
    assert r_dlv_paid.status_code == 201, r_dlv_paid.text
    dlv_paid = r_dlv_paid.json()
    assert dlv_paid["payment_mode"] == "Prepaid"
    assert float(dlv_paid["cod_amount"]) == 0.0
    assert dlv_paid["items_count"] == 2
    assert len(dlv_paid["order_items"]) == 2
    assert "Ring bell twice" in dlv_paid["events"][0]["notes"]

    # Duplicate blocked & preview flags already_scheduled
    assert owner_c.post("/api/v1/deliveries", json={"sale_id": paid_sale["id"], "delivery_address": "Dup Road 11"}).status_code == 400
    assert owner_c.get(f"/api/v1/deliveries/bill-preview/{paid_sale['id']}").json()["already_scheduled"] is True

    # Delivery courier fetches assigned order -> sees full order items, financial totals, and delivery contact
    courier_view = courier_c.get(f"/api/v1/deliveries/{dlv_paid['id']}").json()
    assert len(courier_view["order_items"]) == 2
    assert float(courier_view["subtotal"]) == pytest.approx(560.00, abs=0.05)
    assert float(courier_view["order_amount"]) == pytest.approx(529.20, abs=0.05)
    assert courier_view["recipient_name"] == "Caregiver Proxy"
    assert courier_view["contact_phone"] == "9988776655"

    # Original Sale and Customer records must NOT have been mutated by delivery overrides
    with SessionLocal() as db:
        sale_chk = db.get(Sale, uuid.UUID(paid_sale["id"]))
        cust_chk = db.get(Customer, uuid.UUID(delivery_env["customer_id"]))
        assert sale_chk.customer_name == delivery_env["customer_name"]
        assert cust_chk.name == orig_cust_name
        assert cust_chk.phone == orig_cust_phone
        assert cust_chk.address == orig_cust_addr

    # 2. UNPAID (Pending / Full COD) bill -> balance_due = 120.00 -> even if client asks Prepaid, stays COD ₹120
    r_unpaid = owner_c.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "amount_paid": 0.0,
            "items": [{"batch_id": delivery_env["normal_batch_id"], "quantity": 2}],
        },
    )
    assert r_unpaid.status_code == 201
    unpaid_sale = r_unpaid.json()
    assert unpaid_sale["payment_status"] == "Pending"
    r_dlv_unpaid = owner_c.post(
        "/api/v1/deliveries",
        json={
            "sale_id": unpaid_sale["id"],
            "delivery_address": "101 FC Road, Pune",
            "payment_mode": "Prepaid",
        },
    )
    assert r_dlv_unpaid.status_code == 201
    assert r_dlv_unpaid.json()["payment_mode"] == "COD"
    assert float(r_dlv_unpaid.json()["cod_amount"]) == pytest.approx(120.00, abs=0.02)

    # 3. PARTIALLY PAID bill (total 250, paid 100 -> balance_due 150) -> COD collects remaining 150
    r_part = owner_c.post(
        "/api/v1/sales",
        json={
            "customer_id": delivery_env["customer_id"],
            "customer_name": delivery_env["customer_name"],
            "customer_phone": delivery_env["customer_phone"],
            "payment_method": "Cash",
            "amount_paid": 100.0,
            "items": [{"batch_id": delivery_env["cold_batch_id"], "quantity": 1}],
        },
    )
    assert r_part.status_code == 201
    part_sale = r_part.json()
    assert part_sale["payment_status"] == "Partial"
    r_dlv_part = owner_c.post(
        "/api/v1/deliveries",
        json={"sale_id": part_sale["id"], "delivery_address": "202 Koregaon Park, Pune"},
    )
    assert r_dlv_part.status_code == 201
    assert r_dlv_part.json()["payment_mode"] == "COD"
    assert float(r_dlv_part.json()["cod_amount"]) == pytest.approx(150.00, abs=0.02)

    # 4. UI verification of CreateDeliveryModal (no manual UUID, redundant inputs hidden when present, address shown if absent)
    base_prefix = pathlib.Path(sys.base_prefix)
    for var, sub in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
        p = base_prefix / "tcl" / sub
        if p.exists() and var not in os.environ:
            os.environ[var] = str(p)

    class _StubAPI:
        auth_token = None
        current_user = {"username": "owner", "role": "owner", "permissions": ["*"]}

    root = ctk.CTk()
    root.geometry("900x800")
    root.withdraw()
    try:
        # Case A: Invoice with complete customer name, phone & address -> redundant inputs hidden
        cdm_full = CreateDeliveryModal(root, _StubAPI(), sale_dict=prev_paid)
        root.update_idletasks()
        assert not hasattr(cdm_full, "ent_sale")
        assert cdm_full._selected_sale_id == paid_sale["id"]
        assert cdm_full.contact_fields_frame.winfo_manager() == ""
        assert cdm_full.addr_field_frame.winfo_manager() == ""
        assert "529.20" in cdm_full.lbl_pay_lines.cget("text")
        cdm_full.destroy()

        # Case B: Invoice missing saved address -> address field automatically visible & validation blocks short address
        no_addr_sale = dict(prev_paid, customer_address="", balance_due=150.0, payment_status="Partial")
        cdm_no_addr = CreateDeliveryModal(root, _StubAPI(), sale_dict=no_addr_sale)
        root.update_idletasks()
        assert cdm_no_addr.contact_fields_frame.winfo_manager() == ""
        assert cdm_no_addr.addr_field_frame.winfo_manager() != ""
        assert cdm_no_addr.mode_var.get() == "COD"
        cdm_no_addr._submit()
        assert "address" in cdm_no_addr.lbl_err.cget("text").lower()
        cdm_no_addr.destroy()
    finally:
        root.destroy()

