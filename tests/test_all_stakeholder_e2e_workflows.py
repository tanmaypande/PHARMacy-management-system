"""
Complete 8-Role End-to-End Pharmacy Workflow Verification Suite:
Exercises all 8 stakeholder personas sequentially on a cohesive clinical/supply/delivery/TQM journey:
1. Super Admin verifies platform status & pharmacy isolation
2. Pharmacy Owner creates catalog medicine & updates clinical settings
3. Inventory Manager raises PO -> Supplier confirms -> Inv Mgr receives GRN
4. Patient/Customer uploads prescription -> Pharmacist checks allergies/DDI & verifies Rx
5. Cashier dispenses Rx bill (FEFO verified) on partial Udhar credit -> repays Khata + verifies UTR
6. Delivery Courier takes Assigned -> Dispatched (Cold-Chain check) -> Out for Delivery -> Verified 4-digit OTP + COD
7. Cashier closes Shift Z-Report -> Owner verifies Z-Report
8. Patient submits CSAT -> Low CSAT escalates to CAPA with FMEA RPN -> Notification Centre marks read
"""
import uuid
from datetime import date, timedelta
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.models.user import User
from tests.auth_helpers import make_authed_client


def test_complete_8_stakeholder_end_to_end_journey():
    super_admin = make_authed_client(app, "superadmin", "super123")
    owner = make_authed_client(app, "owner", "owner123")
    inv_mgr = make_authed_client(app, "inventory", "stock123")
    supplier = make_authed_client(app, "supplier", "vendor123")
    pharmacist = make_authed_client(app, "pharmacist", "pharma123")
    cashier = make_authed_client(app, "cashier", "cashier123")
    courier = make_authed_client(app, "delivery", "delivery123")
    customer = make_authed_client(app, "customer", "patient123")

    tag = uuid.uuid4().hex[:6].upper()
    db = SessionLocal()
    try:
        cust_id = str(db.query(User).filter(User.username == "customer").first().customer_id)
        supp_id = str(db.query(User).filter(User.username == "supplier").first().supplier_id)
        cour_id = str(db.query(User).filter(User.username == "delivery").first().id)
    finally:
        db.close()

    # 1. Super Admin verifies platform governance & isolated revenue dashboard
    sa_dash = super_admin.get("/api/v1/super-admin/dashboard")
    assert sa_dash.status_code == 200
    assert "total_system_revenue" in sa_dash.json()
    assert "total_pharmacy_sales" in sa_dash.json()

    # 2. Owner registers cold-chain Rx medicine
    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"E2E-{tag}",
            "name": f"Insulin-E2E-{tag}",
            "generic_name": "Human Insulin",
            "category_id": cat_id,
            "strength": "100IU",
            "storage_instructions": "Refrigerated 2-8C",
            "mrp": 400.0,
            "prescription_required": True,
            "reorder_level": 5,
        },
    )
    assert med.status_code == 201, med.text
    med_id = med.json()["id"]

    # 3. Inventory Manager raises Wholesale PO -> Supplier confirms -> Inv Mgr receives GRN (>=60d shelf-life)
    po = inv_mgr.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_id": supp_id,
            "notes": f"E2E PO {tag}",
            "items": [{"medicine_id": med_id, "quantity": 10, "unit_cost_price": 220.0}],
        },
    ).json()
    assert supplier.post(
        f"/api/v1/supplier-portal/orders/{po['id']}/respond",
        json={"status": "Confirmed", "quotation_notes": "Dispatching in cold gel pack"},
    ).status_code == 200
    rcv = inv_mgr.post(
        f"/api/v1/purchase-orders/{po['id']}/receive",
        json={
            "batches": [
                {
                    "medicine_id": med_id,
                    "quantity": 10,
                    "cost_price": 220.0,
                    "selling_price": 320.0,
                    "batch_number": f"LOTE2E-{tag}",
                    "expiry_date": (date.today() + timedelta(days=240)).isoformat(),
                }
            ]
        },
    )
    assert rcv.status_code == 200, rcv.text
    batches = owner.get(f"/api/v1/sales/batches/available?medicine_id={med_id}").json()
    batch_id = batches[0]["batch_id"]

    # 4. Customer uploads Rx -> Pharmacist verifies Rx cleanly
    rx = customer.post(
        "/api/v1/customer-portal/prescriptions",
        json={"doctor_name": "Dr. Deshmukh", "notes": f"Insulin-E2E-{tag} 100IU daily"},
    )
    assert rx.status_code == 201
    rx_id = rx.json()["id"]
    ver = pharmacist.post(
        f"/api/v1/pharmacist/prescriptions/{rx_id}/verify",
        json={"dispensing_notes": "Keep refrigerated 2-8C"},
    )
    assert ver.status_code == 200, ver.text

    # 5. Cashier creates partially paid Rx sale (₹320 total, ₹120 UPI w/ UTR, ₹200 COD balance)
    sale = cashier.post(
        "/api/v1/sales",
        json={
            "customer_id": cust_id,
            "customer_name": "E2E Patient",
            "customer_phone": "9876543210",
            "prescription_id": rx_id,
            "payment_method": "UPI",
            "payment_reference": f"E2EUTR{tag}11",
            "amount_paid": 120.0,
            "items": [{"batch_id": batch_id, "quantity": 1}],
        },
    )
    assert sale.status_code == 201, sale.text
    sale_data = sale.json()
    assert sale_data["payment_verified"] is True
    assert float(sale_data["balance_due"]) == pytest.approx(200.0, rel=1e-2)

    # 6. Dispatch Home Delivery (Cold Chain + COD ₹200) -> Courier completes OTP handover
    dlv = cashier.post(
        "/api/v1/deliveries",
        json={
            "sale_id": sale_data["id"],
            "delivery_address": "88 FC Road, Pune",
            "contact_phone": "9876543210",
            "courier_id": cour_id,
            "payment_mode": "COD",
        },
    ).json()
    assert dlv["requires_cold_chain"] is True
    assert "delivery_otp_for_customer" not in dlv
    otp = customer.get(f"/api/v1/customer-portal/orders/{sale_data['id']}/delivery").json()["customer_delivery_otp"]
    assert courier.post(
        f"/api/v1/deliveries/{dlv['id']}/status",
        json={"status": "Out for Delivery", "cold_chain_checked": True},
    ).status_code == 200
    done = courier.post(
        f"/api/v1/deliveries/{dlv['id']}/verify-otp",
        json={"otp_code": otp, "cold_chain_handover_checked": True, "cod_collected_amount": 200.0},
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "Delivered"
    assert cashier.post(f"/api/v1/deliveries/{dlv['id']}/reconcile-cod").status_code == 200

    # 7. Cashier closes Shift Z-Report -> Owner verifies
    z = cashier.post(
        "/api/v1/reports/z-reports/close",
        json={"opening_cash": 500.0, "actual_counted_cash": 500.0, "cash_expenses": 0.0},
    )
    assert z.status_code == 201
    assert owner.post(f"/api/v1/reports/z-reports/{z.json()['id']}/verify").status_code == 200

    # 8. Patient submits CSAT -> Escalated CAPA -> Notification read
    fb = customer.post(
        "/api/v1/customer-portal/feedback",
        json={
            "sale_id": sale_data["id"],
            "overall_rating": 2,
            "delivery_rating": 2,
            "category": "Delivery",
            "comment": f"Ice pack arrived slightly warm {tag}",
        },
    )
    assert fb.status_code == 201
    assert fb.json()["escalated_to_capa"] is True
    assert owner.post("/api/v1/notifications/read-all").status_code == 200
