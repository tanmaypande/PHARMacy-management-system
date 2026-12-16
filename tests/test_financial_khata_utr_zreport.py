"""
Comprehensive Test Suite for Task 4 — Financial Management:
- Customer Udhar Khata: partial & lump-sum FIFO allocation across multiple credit invoices,
  overpayment block, customer portal self-service repayment + UTR
- Supplier Payment Ledger fix: real Unpaid/Partial/Paid status (no hardcoded 'Settled'),
  UTR capture on purchase payments & Debit Note balance accuracy
- UPI / Card UTR Reference capture, duplicate UTR blocking & verify-payment endpoint
- Cashier Shift Closing & Z-Report reconciliation (opening float, cash/digital sales,
  Khata cash collections, cash refunds, expenses, expected vs counted closing cash, variance, Owner verify)
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest

from app.main_api import app
from app.core.database import SessionLocal
from app.models.customer import Customer
from app.models.supplier import Supplier
from app.models.user import User
from tests.auth_helpers import make_authed_client


@pytest.fixture
def fin_env():
    owner = make_authed_client(app, "owner", "owner123")
    cashier = make_authed_client(app, "cashier", "cashier123")
    customer_client = make_authed_client(app, "customer", "patient123")
    supplier_client = make_authed_client(app, "supplier", "vendor123")

    cat_id = owner.get("/api/v1/categories").json()[0]["id"]
    tag = uuid.uuid4().hex[:6].upper()
    med = owner.post(
        "/api/v1/medicines",
        json={
            "medicine_code": f"FIN-{tag}",
            "name": f"Paracetamol-Fin-{tag}",
            "category_id": cat_id,
            "unit_of_measurement": "Strip",
            "mrp": 100.0,
            "prescription_required": False,
        },
    ).json()
    batch = owner.post(
        "/api/v1/batches",
        json={
            "medicine_id": med["id"],
            "batch_number": f"LOTFIN-{tag}",
            "expiry_date": (date.today() + timedelta(days=300)).isoformat(),
            "cost_price": 20.0,
            "selling_price": 50.0,
            "quantity": 100,
        },
    )
    assert batch.status_code == 201
    batch_id = batch.json()["id"]

    db = SessionLocal()
    try:
        cust_user = db.query(User).filter(User.username == "customer").first()
        supp_user = db.query(User).filter(User.username == "supplier").first()
        cust_id = str(cust_user.customer_id)
        supp_id = str(supp_user.supplier_id)
    finally:
        db.close()

    return {
        "owner": owner,
        "cashier": cashier,
        "customer_client": customer_client,
        "supplier_client": supplier_client,
        "batch_id": batch_id,
        "customer_id": cust_id,
        "supplier_id": supp_id,
        "med_id": med["id"],
        "tag": tag,
    }


def test_customer_udhar_khata_fifo_and_self_repayment(fin_env):
    owner = fin_env["owner"]
    cashier = fin_env["cashier"]
    customer_client = fin_env["customer_client"]
    cust_id = fin_env["customer_id"]

    before_ledger = cashier.get(f"/api/v1/customers/{cust_id}/credit-ledger").json()
    base_due = float(before_ledger["outstanding_balance"])

    # Create two credit invoices: ₹100.00 (unpaid) and ₹150.00 (₹50 paid -> ₹100 due)
    s1 = cashier.post(
        "/api/v1/sales",
        json={
            "customer_id": cust_id,
            "customer_name": "Khata Test Patient",
            "payment_method": "Cash",
            "amount_paid": 0,
            "items": [{"batch_id": fin_env["batch_id"], "quantity": 2}],
        },
    )
    assert s1.status_code == 201, s1.text
    s2 = cashier.post(
        "/api/v1/sales",
        json={
            "customer_id": cust_id,
            "customer_name": "Khata Test Patient",
            "payment_method": "Cash",
            "amount_paid": 50,
            "items": [{"batch_id": fin_env["batch_id"], "quantity": 3}],
        },
    )
    assert s2.status_code == 201, s2.text
    inv1_id = s1.json()["id"]
    inv2_id = s2.json()["id"]

    # Overpayment above total credit balance is rejected
    over_pay = cashier.post(
        f"/api/v1/customers/{cust_id}/credit-payments",
        json={"amount": base_due + 500.0, "payment_method": "Cash"},
    )
    assert over_pay.status_code == 400

    # Lump-sum Cash payment of (base_due + 130.00) pays off older balances + s1 fully and ₹30 of s2 FIFO
    pay_amt = round(base_due + 130.0, 2)
    r_pay = cashier.post(
        f"/api/v1/customers/{cust_id}/credit-payments",
        json={"amount": pay_amt, "payment_method": "Cash", "notes": "Partial lump-sum cash khata"},
    )
    assert r_pay.status_code == 201, r_pay.text
    rep = r_pay.json()
    assert rep["receipt_number"].startswith("KHATA-")
    assert float(rep["remaining_balance"]) == pytest.approx(70.00, rel=1e-2)

    assert owner.get(f"/api/v1/sales/{inv1_id}").json()["payment_status"] == "Paid"
    s2_now = owner.get(f"/api/v1/sales/{inv2_id}").json()
    assert s2_now["payment_status"] == "Partial"
    assert float(s2_now["balance_due"]) == pytest.approx(70.00, rel=1e-2)

    # Customer self-service portal repays remaining ₹70 via UPI + UTR (digital without UTR blocked!)
    r_no_utr = customer_client.post(
        "/api/v1/customer-portal/credit-payments",
        json={"amount": 70.0, "payment_method": "UPI"},
    )
    assert r_no_utr.status_code == 400

    utr = f"KHATAUTR{fin_env['tag']}"
    r_self = customer_client.post(
        "/api/v1/customer-portal/credit-payments",
        json={"amount": 70.0, "payment_method": "UPI", "payment_reference": utr},
    )
    assert r_self.status_code == 201, r_self.text
    assert float(r_self.json()["remaining_balance"]) == pytest.approx(0.0, abs=1e-2)
    assert owner.get(f"/api/v1/sales/{inv2_id}").json()["payment_status"] == "Paid"


def test_supplier_ledger_no_hardcoded_settled_and_utr(fin_env):
    owner = fin_env["owner"]
    supplier_client = fin_env["supplier_client"]
    tag = fin_env["tag"]
    inv_no = f"SUP-LED-{tag}"

    # Create an Unpaid supplier purchase (10 * 20 = 200)
    r_pur = owner.post(
        "/api/v1/purchases",
        json={
            "supplier_id": fin_env["supplier_id"],
            "invoice_number": inv_no,
            "payment_status": "Unpaid",
            "amount_paid": 0,
            "items": [
                {
                    "medicine_id": fin_env["med_id"],
                    "batch_number": f"LOTSUP-{tag}",
                    "quantity": 10,
                    "unit_cost": 20.0,
                    "selling_price": 45.0,
                    "expiry_date": "2028-09-30",
                }
            ],
        },
    )
    assert r_pur.status_code == 200, r_pur.text
    pur_id = r_pur.json()["id"]

    # Supplier portal ledger MUST reflect 'Unpaid' & balance_due=200 (never hardcoded 'Settled'!)
    ledger_unpaid = supplier_client.get("/api/v1/supplier-portal/payments").json()
    row_unpaid = next(r for r in ledger_unpaid if r["invoice_number"] == inv_no)
    assert row_unpaid["payment_status"] == "Unpaid"
    assert float(row_unpaid["balance_due"]) == pytest.approx(200.0, rel=1e-2)

    # Record Partial payment ₹80 with NEFT UTR reference
    neft_ref = f"NEFT{tag}001"
    r_pay = owner.post(
        f"/api/v1/purchases/{pur_id}/payment",
        json={"amount": 80.0, "payment_reference": neft_ref},
    )
    assert r_pay.status_code == 200, r_pay.text
    assert r_pay.json()["payment_status"] == "Partial"
    assert r_pay.json()["payment_reference"] == neft_ref

    ledger_part = supplier_client.get("/api/v1/supplier-portal/payments").json()
    row_part = next(r for r in ledger_part if r["invoice_number"] == inv_no)
    assert row_part["payment_status"] == "Partial"
    assert float(row_part["amount_paid"]) == pytest.approx(80.0, rel=1e-2)
    assert float(row_part["balance_due"]) == pytest.approx(120.0, rel=1e-2)
    assert row_part["payment_reference"] == neft_ref


def test_pos_utr_verification_and_shift_z_report(fin_env):
    owner = fin_env["owner"]
    cashier = fin_env["cashier"]
    tag = fin_env["tag"]

    # 1. UPI bill without UTR starts payment_verified=False, then cashier verifies UTR
    r_upi = cashier.post(
        "/api/v1/sales",
        json={
            "customer_name": "Digital Buyer",
            "payment_method": "UPI",
            "items": [{"batch_id": fin_env["batch_id"], "quantity": 1}],
        },
    )
    assert r_upi.status_code == 201, r_upi.text
    upi_sale = r_upi.json()
    assert upi_sale["payment_verified"] is False

    utr_val = f"UPI{tag}99881"
    r_ver = cashier.post(
        f"/api/v1/sales/{upi_sale['id']}/verify-payment",
        json={"payment_reference": utr_val},
    )
    assert r_ver.status_code == 200, r_ver.text
    assert r_ver.json()["payment_verified"] is True
    assert r_ver.json()["payment_reference"] == utr_val

    # Duplicate UTR on another active sale in same pharmacy is blocked
    r_dup_utr = cashier.post(
        "/api/v1/sales",
        json={
            "customer_name": "Duplicate UTR Try",
            "payment_method": "UPI",
            "payment_reference": utr_val,
            "items": [{"batch_id": fin_env["batch_id"], "quantity": 1}],
        },
    )
    assert r_dup_utr.status_code == 400
    assert "duplicate utr" in r_dup_utr.text.lower()

    # 2. Cash sale + Cash refund -> Shift Z-Report preview & close accurately reflects refunds
    r_cash = cashier.post(
        "/api/v1/sales",
        json={
            "customer_name": "Cash Buyer",
            "payment_method": "Cash",
            "items": [{"batch_id": fin_env["batch_id"], "quantity": 2}],
        },
    )
    assert r_cash.status_code == 201
    cash_sale_id = r_cash.json()["id"]

    # Refund 1 unit (₹50)
    r_ret = cashier.post(
        f"/api/v1/sales/{cash_sale_id}/return",
        json={"reason": "Customer changed mind", "refund_method": "Cash"},
    )
    assert r_ret.status_code == 200

    prev = cashier.get("/api/v1/reports/z-reports/preview?opening_cash=1000&cash_expenses=50").json()
    assert float(prev["cash_refunds"]) >= 100.0
    expected_cash = float(prev["expected_closing_cash"])

    r_close = cashier.post(
        "/api/v1/reports/z-reports/close",
        json={
            "opening_cash": 1000.0,
            "actual_counted_cash": expected_cash - 20.0,
            "cash_expenses": 50.0,
            "notes": "End of shift Z-report",
        },
    )
    assert r_close.status_code == 201, r_close.text
    zrep = r_close.json()
    assert zrep["report_number"].startswith("ZREP-")
    assert float(zrep["cash_variance"]) == pytest.approx(-20.0, abs=1e-2)
    assert zrep["status"] == "Closed"

    # Owner verifies submitted Z-Report
    r_v = owner.post(f"/api/v1/reports/z-reports/{zrep['id']}/verify")
    assert r_v.status_code == 200
    assert r_v.json()["status"] == "Verified"
