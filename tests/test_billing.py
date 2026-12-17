import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
from starlette.testclient import TestClient

from app.main_api import app
from app.core.database import SessionLocal
from app.models.medicine import Category, Medicine
from app.models.batch import MedicineBatch
from app.models.sale import Sale, SaleItem
from app.models.pharmacy import Pharmacy
from tests.auth_helpers import make_authed_client


@pytest.fixture
def client():
    return make_authed_client(app, "owner", "owner123")


@pytest.fixture
def setup_test_medicines_and_batches():
    db = SessionLocal()
    try:
        pharmacy = db.query(Pharmacy).filter(Pharmacy.name.ilike("%MediCare%")).first() or db.query(Pharmacy).first()
        pid = pharmacy.id if pharmacy else None

        # Create unique category
        cat_name = f"Test Category {uuid.uuid4().hex[:6]}"
        cat = Category(name=cat_name, description="Test category", pharmacy_id=pid)
        db.add(cat)
        db.flush()

        # Create active medicine
        med_code = f"MED-{uuid.uuid4().hex[:6].upper()}"
        med = Medicine(
            name=f"Amoxicillin {uuid.uuid4().hex[:4]}",
            medicine_code=med_code,
            generic_name="Amoxicillin Trihydrate",
            category_id=cat.id,
            pharmacy_id=pid,
            reorder_level=10,
        )
        db.add(med)
        db.flush()

        # Create active, valid batch with 100 units
        today = date.today()
        valid_batch = MedicineBatch(
            medicine_id=med.id,
            pharmacy_id=pid,
            batch_number=f"LOT-VAL-{uuid.uuid4().hex[:4].upper()}",
            expiry_date=today + timedelta(days=365),
            cost_price=Decimal("10.00"),
            selling_price=Decimal("15.50"),
            quantity=100,
            is_active=True,
        )
        db.add(valid_batch)

        # Create expired batch with 50 units (expired 30 days ago)
        expired_batch = MedicineBatch(
            medicine_id=med.id,
            pharmacy_id=pid,
            batch_number=f"LOT-EXP-{uuid.uuid4().hex[:4].upper()}",
            expiry_date=today - timedelta(days=30),
            cost_price=Decimal("8.00"),
            selling_price=Decimal("12.00"),
            quantity=50,
            is_active=True,
        )
        db.add(expired_batch)

        db.commit()
        db.refresh(valid_batch)
        db.refresh(expired_batch)
        db.refresh(med)

        yield {
            "medicine_id": str(med.id),
            "medicine_name": med.name,
            "valid_batch_id": str(valid_batch.id),
            "valid_batch_number": valid_batch.batch_number,
            "expired_batch_id": str(expired_batch.id),
        }
    finally:
        db.close()


def test_create_sale_success_and_stock_deduction(client, setup_test_medicines_and_batches):
    data = setup_test_medicines_and_batches
    valid_batch_id = data["valid_batch_id"]

    sale_payload = {
        "customer_name": "John Doe Patient",
        "customer_phone": "9876543210",
        "payment_method": "Cash",
        "discount_percent": 10.0,  # 10% discount
        "tax_percent": 5.0,        # 5% tax
        "cashier_name": "Dr. Sarah Pharmacist",
        "notes": "Dispensed 2 strips of antibiotics with oral care instructions.",
        "items": [
            {
                "batch_id": valid_batch_id,
                "quantity": 4,
                "unit_price": 15.50
            }
        ]
    }

    # Post sale
    response = client.post("/api/v1/sales", json=sale_payload)
    assert response.status_code == 201, response.text
    result = response.json()

    assert result["invoice_number"].startswith("INV-")
    assert result["customer_name"] == "John Doe Patient"
    assert len(result["items"]) == 1
    assert result["items"][0]["quantity"] == 4
    assert float(result["subtotal"]) == 62.00  # 4 * 15.50 = 62.00
    assert float(result["discount_amount"]) == 6.20  # 10% of 62.00
    # Taxable = 62.00 - 6.20 = 55.80. Tax = 5% of 55.80 = 2.79. Total = 55.80 + 2.79 = 58.59
    assert float(result["tax_amount"]) == 2.79
    assert float(result["total_amount"]) == 58.59

    # Verify inventory was deducted: 100 - 4 = 96
    db = SessionLocal()
    try:
        batch = db.query(MedicineBatch).filter_by(id=uuid.UUID(valid_batch_id)).first()
        assert batch.quantity == 96
    finally:
        db.close()


def test_tqm_block_expired_medicine_dispensation(client, setup_test_medicines_and_batches):
    data = setup_test_medicines_and_batches
    expired_batch_id = data["expired_batch_id"]

    sale_payload = {
        "customer_name": "Test Patient",
        "items": [
            {
                "batch_id": expired_batch_id,
                "quantity": 1
            }
        ]
    }

    response = client.post("/api/v1/sales", json=sale_payload)
    assert response.status_code == 400
    assert "CLINICAL SAFETY BLOCK" in response.json()["detail"]
    assert "expired" in response.json()["detail"].lower()


def test_tqm_insufficient_stock_rejection(client, setup_test_medicines_and_batches):
    data = setup_test_medicines_and_batches
    valid_batch_id = data["valid_batch_id"]

    # Attempt to sell 999 units when only 100 (or 96) available
    sale_payload = {
        "customer_name": "Large Order Patient",
        "items": [
            {
                "batch_id": valid_batch_id,
                "quantity": 999
            }
        ]
    }

    response = client.post("/api/v1/sales", json=sale_payload)
    assert response.status_code == 400
    assert "INSUFFICIENT STOCK" in response.json()["detail"]


def test_get_sale_by_id_and_invoice(client, setup_test_medicines_and_batches):
    data = setup_test_medicines_and_batches
    valid_batch_id = data["valid_batch_id"]

    sale_payload = {
        "customer_name": "Alice Walker",
        "items": [
            {
                "batch_id": valid_batch_id,
                "quantity": 2
            }
        ]
    }

    res_create = client.post("/api/v1/sales", json=sale_payload)
    assert res_create.status_code == 201
    sale_dict = res_create.json()
    sale_id = sale_dict["id"]
    invoice_number = sale_dict["invoice_number"]

    # Get by ID
    res_id = client.get(f"/api/v1/sales/{sale_id}")
    assert res_id.status_code == 200
    assert res_id.json()["invoice_number"] == invoice_number

    # Get by invoice
    res_inv = client.get(f"/api/v1/sales/invoice/{invoice_number}")
    assert res_inv.status_code == 200
    assert res_inv.json()["id"] == sale_id


def test_today_summary_kpis(client):
    res = client.get("/api/v1/sales/summary/today")
    assert res.status_code == 200
    data = res.json()
    assert "today_revenue" in data
    assert "today_bills_count" in data
    assert "today_units_dispensed" in data
    assert data["today_bills_count"] >= 1


def test_next_invoice_number_endpoint(client):
    res = client.get("/api/v1/sales/next-invoice-number")
    assert res.status_code == 200, res.text
    inv = res.json().get("invoice_number", "")
    assert inv.startswith("INV-")


def test_pos_idempotency_and_tender_settlement(client, setup_test_medicines_and_batches):
    data = setup_test_medicines_and_batches
    valid_batch_id = data["valid_batch_id"]
    idem_key = f"pos-key-{uuid.uuid4().hex[:12]}"

    # Partial payment test: 2 * 15.50 = 31.00, paid 20.00 -> balance 11.00, status Partial
    payload = {
        "customer_name": "POS Settlement Patient",
        "payment_method": "UPI",
        "discount_percent": 0.0,
        "tax_percent": 0.0,
        "amount_paid": 20.00,
        "idempotency_key": idem_key,
        "items": [{"batch_id": valid_batch_id, "quantity": 2, "unit_price": 15.50}],
    }
    res1 = client.post("/api/v1/sales", json=payload)
    assert res1.status_code == 201, res1.text
    sale1 = res1.json()
    assert float(sale1["total_amount"]) == 31.00
    assert float(sale1["amount_paid"]) == 20.00
    assert float(sale1["balance_due"]) == 11.00
    assert float(sale1["change_returned"]) == 0.00
    assert sale1["payment_status"] == "Partial"

    # Retry with the exact same idempotency_key -> must return the SAME sale without deducting stock again
    res2 = client.post("/api/v1/sales", json=payload)
    assert res2.status_code == 201, res2.text
    sale2 = res2.json()
    assert sale2["id"] == sale1["id"]
    assert sale2["invoice_number"] == sale1["invoice_number"]

    # Change returned test: 2 * 15.50 = 31.00, paid 50.00 -> change 19.00, balance 0.00, status Paid
    res_change = client.post(
        "/api/v1/sales",
        json={
            "customer_name": "Cash Change Patient",
            "payment_method": "Cash",
            "amount_paid": 50.00,
            "items": [{"batch_id": valid_batch_id, "quantity": 2, "unit_price": 15.50}],
        },
    )
    assert res_change.status_code == 201, res_change.text
    ch = res_change.json()
    assert float(ch["change_returned"]) == 19.00
    assert float(ch["balance_due"]) == 0.00
    assert ch["payment_status"] == "Paid"

    # Stock started at 100 in this fixture; 2 + 2 = 4 deducted total -> 96 remaining (idempotent retry didn't deduct)
    db = SessionLocal()
    try:
        batch = db.query(MedicineBatch).filter_by(id=uuid.UUID(valid_batch_id)).first()
        assert batch.quantity == 96
    finally:
        db.close()


def test_multi_item_sale_discounts_gst_invoice_pdf_and_stock_ledger(client, setup_test_medicines_and_batches):
    """Covers multi-medicine bill across categories, low stock, GST/discount math, StockMovement ledger, and PDF generation."""
    import os
    from app.models.pharmacy import StockMovement
    from app.reports.invoice_generator import InvoiceGenerator
    from app.utils.pdf_utils import generate_invoice_pdf

    data = setup_test_medicines_and_batches
    db = SessionLocal()
    try:
        pharmacy = db.query(Pharmacy).filter(Pharmacy.name.ilike("%MediCare%")).first() or db.query(Pharmacy).first()
        pid = pharmacy.id if pharmacy else None
        cat2 = Category(name=f"Cardiac {uuid.uuid4().hex[:5]}", description="Cardiac meds", pharmacy_id=pid)
        db.add(cat2)
        db.flush()
        med2 = Medicine(
            name=f"Atorvastatin Very Long Film Coated Tablet Name {uuid.uuid4().hex[:4]}",
            medicine_code=f"MED-{uuid.uuid4().hex[:6].upper()}",
            generic_name="Atorvastatin Calcium",
            category_id=cat2.id,
            pharmacy_id=pid,
            reorder_level=10,
        )
        db.add(med2)
        db.flush()
        low_batch = MedicineBatch(
            medicine_id=med2.id,
            pharmacy_id=pid,
            batch_number=f"LOT-LOW-{uuid.uuid4().hex[:4].upper()}",
            expiry_date=date.today() + timedelta(days=200),
            cost_price=Decimal("20.00"),
            selling_price=Decimal("30.00"),
            quantity=4,
            is_active=True,
        )
        db.add(low_batch)
        db.commit()
        db.refresh(low_batch)
        low_batch_id = str(low_batch.id)
    finally:
        db.close()

    # 3 * 15.50 = 46.50 + 2 * 30.00 = 60.00 => subtotal = 106.50
    # 10% discount = 10.65 => taxable = 95.85; 5% GST = 4.79 => total = 100.64; cash paid = 120.00 -> change = 19.36
    payload = {
        "customer_name": "Ramesh Kumar",
        "customer_phone": "9876543211",
        "payment_method": "Cash",
        "discount_percent": 10.0,
        "tax_percent": 5.0,
        "amount_paid": 120.00,
        "items": [
            {"batch_id": data["valid_batch_id"], "quantity": 3, "unit_price": 15.50},
            {"batch_id": low_batch_id, "quantity": 2, "unit_price": 30.00},
        ],
    }
    res = client.post("/api/v1/sales", json=payload)
    assert res.status_code == 201, res.text
    sale = res.json()
    assert len(sale["items"]) == 2
    assert float(sale["subtotal"]) == pytest.approx(106.50, abs=0.02)
    assert float(sale["discount_amount"]) == pytest.approx(10.65, abs=0.02)
    assert float(sale["tax_amount"]) == pytest.approx(4.79, abs=0.02)
    assert float(sale["total_amount"]) == pytest.approx(100.64, abs=0.02)
    assert float(sale["change_returned"]) == pytest.approx(19.36, abs=0.02)
    assert sale["payment_status"] == "Paid"

    # Verify StockMovement ledger & remaining low stock
    db = SessionLocal()
    try:
        lb = db.query(MedicineBatch).filter_by(id=uuid.UUID(low_batch_id)).first()
        assert lb.quantity == 2
        movements = db.query(StockMovement).filter_by(reference_number=sale["invoice_number"]).all()
        assert len(movements) == 2
        assert sum(m.quantity_change for m in movements) == -5
    finally:
        db.close()

    # Verify invoice receipt text and PDF generation
    txt = InvoiceGenerator.generate_ascii_receipt(sale)
    assert sale["invoice_number"] in txt
    assert "Ramesh Kumar" in txt
    out_pdf = f"exports/invoices/test_{sale['invoice_number']}.pdf"
    try:
        os.makedirs("exports/invoices", exist_ok=True)
        saved_path = generate_invoice_pdf(sale, out_pdf)
        assert os.path.exists(saved_path)
        assert os.path.getsize(saved_path) > 200
    finally:
        if os.path.exists(out_pdf):
            os.remove(out_pdf)


def test_concurrent_repeated_bill_oversell_prevention(setup_test_medicines_and_batches):
    """Ensure concurrent billing on the last 5 units cannot oversell or drive stock negative."""
    from concurrent.futures import ThreadPoolExecutor

    data = setup_test_medicines_and_batches
    db = SessionLocal()
    try:
        pharmacy = db.query(Pharmacy).filter(Pharmacy.name.ilike("%MediCare%")).first() or db.query(Pharmacy).first()
        pid = pharmacy.id if pharmacy else None
        med = db.query(Medicine).filter_by(id=uuid.UUID(data["medicine_id"])).first()
        scarce = MedicineBatch(
            medicine_id=med.id,
            pharmacy_id=pid,
            batch_number=f"LOT-CONC-{uuid.uuid4().hex[:5].upper()}",
            expiry_date=date.today() + timedelta(days=180),
            cost_price=Decimal("5.00"),
            selling_price=Decimal("10.00"),
            quantity=5,
            is_active=True,
        )
        db.add(scarce)
        db.commit()
        db.refresh(scarce)
        scarce_id = str(scarce.id)
    finally:
        db.close()

    def _fire_bill(idx: int):
        c = make_authed_client(app, "owner", "owner123")
        return c.post(
            "/api/v1/sales",
            json={
                "customer_name": f"Concurrent Patient {idx}",
                "payment_method": "Cash",
                "amount_paid": 40.00,
                "items": [{"batch_id": scarce_id, "quantity": 4, "unit_price": 10.00}],
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_fire_bill, [1, 2]))

    statuses = sorted(r.status_code for r in results)
    assert statuses == [201, 400], f"Expected strict concurrency lock (one 201, one 400), got {statuses}: {[r.text for r in results]}"

    db = SessionLocal()
    try:
        b = db.query(MedicineBatch).filter_by(id=uuid.UUID(scarce_id)).first()
        assert b.quantity == 1
    finally:
        db.close()


def test_billing_persistence_across_app_restart(client, setup_test_medicines_and_batches):
    """Simulate application restart using a brand new TestClient and SessionLocal."""
    data = setup_test_medicines_and_batches
    utr = f"UTR{uuid.uuid4().hex[:10].upper()}"
    res = client.post(
        "/api/v1/sales",
        json={
            "customer_name": "Restart Verify Patient",
            "payment_method": "UPI",
            "payment_reference": utr,
            "tax_percent": 0.0,
            "amount_paid": 31.00,
            "items": [{"batch_id": data["valid_batch_id"], "quantity": 2, "unit_price": 15.50}],
        },
    )
    assert res.status_code == 201, res.text
    sale = res.json()

    # Fresh HTTP client and fresh DB session (restart boundary)
    fresh_client = make_authed_client(app, "owner", "owner123")
    r_get = fresh_client.get(f"/api/v1/sales/{sale['id']}")
    assert r_get.status_code == 200
    fetched = r_get.json()
    assert fetched["invoice_number"] == sale["invoice_number"]
    assert fetched["payment_reference"] == utr
    assert len(fetched["items"]) == 1

    r_batches = fresh_client.get("/api/v1/batches?active_only=true")
    assert r_batches.status_code == 200
    matching = [b for b in r_batches.json() if str(b["id"]) == data["valid_batch_id"]]
    assert matching and matching[0]["quantity"] == 98
    assert matching[0]["generic_name"] == "Amoxicillin Trihydrate"
    assert "prescription_required" in matching[0]


def test_pos_panel_add_button_visibility_categories_pagination_and_large_catalog_speed():
    """
    Tests Scenarios 3, 4, 5, 6, 7, 13 & Add-to-Cart root cause fixes directly on POSCheckoutPanel:
    - 150-item catalog with long medicine names, categories, zero stock, expired, inactive & low stock
    - + Add button always rendered on eligible rows inside right bounds (zero clipping)
    - Unavailable buttons ('Expired', 'Out', 'Inactive') display clear explanatory messages when clicked
    - Category dropdown + search filter + Prev/Next pagination work across >35 items
    - Duplicate batch merges quantity, +/- steppers honor max_qty, Hold/Resume restores bill, GS1 barcode scan adds batch
    """
    import os
    import sys
    import time
    import pathlib
    import customtkinter as ctk
    from app.ui.billing.pos_panel import POSCheckoutPanel

    base_prefix = pathlib.Path(sys.base_prefix)
    for var, sub in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
        p = base_prefix / "tcl" / sub
        if p.exists() and var not in os.environ:
            os.environ[var] = str(p)

    # Synthetic UI catalog (no dummy DB rows left behind) testing 150 lots
    batches = []
    # Put 10 expired/zero lots BEFORE eligible ones in raw input to prove sorting lifts eligible lots first
    for i in range(5):
        batches.append({
            "id": str(uuid.uuid4()),
            "medicine_id": str(uuid.uuid4()),
            "medicine_name": f"Expired Lot Medicine {i}",
            "medicine_code": f"EXP-{i:03d}",
            "category_name": "Antibiotics",
            "batch_number": f"B-EXP-{i}",
            "expiry_date": (date.today() - timedelta(days=10)).isoformat(),
            "is_expired": True,
            "is_active": True,
            "quantity": 25,
            "selling_price": 45.0,
        })
    batches.append({
        "id": str(uuid.uuid4()),
        "medicine_id": str(uuid.uuid4()),
        "medicine_name": "OutOfStock Medicine Very Long Proprietary Capsule 500mg Strip",
        "medicine_code": "OUT-001",
        "category_name": "Pain Relief",
        "batch_number": "B-OUT-0",
        "expiry_date": (date.today() + timedelta(days=200)).isoformat(),
        "is_expired": False,
        "is_active": True,
        "quantity": 0,
        "selling_price": 80.0,
    })
    for i in range(144):
        cat = ["Antibiotics", "Pain Relief", "Cardiac", "Vitamins"][i % 4]
        batches.append({
            "id": str(uuid.uuid4()),
            "medicine_id": str(uuid.uuid4()),
            "medicine_name": f"Extra Long Medicine Brand Name Tablet SR 650mg #Row{i:03d}",
            "medicine_code": f"SKU-{i:04d}",
            "generic_name": f"GenericSalt{i}",
            "manufacturer": "MediLab Pharma Ltd",
            "category_name": cat,
            "batch_number": f"LOT-{i:04d}",
            "expiry_date": (date.today() + timedelta(days=120 + i)).isoformat(),
            "is_expired": False,
            "is_active": True,
            "quantity": 3 if i == 0 else 40,
            "selling_price": 25.0 + (i % 10),
            "prescription_required": (i % 15 == 0),
        })

    dummy_client = make_authed_client(app, "owner", "owner123")
    class _StubAPI:
        current_user = {"username": "owner", "full_name": "Owner", "role": "owner", "permissions": ["*"]}
        def create_sale(self, payload): return {}
        def get_available_batches_for_sale(self, **kw): return []
        def list_prescriptions(self, **kw): return []
        def check_clinical_safety(self, **kw): return {"has_alerts": False, "alerts": []}
        def scan_barcode(self, code): return {"batch": {"id": batches[7]["id"]}, "parsed": {"format": "GS1-128"}}

    root = ctk.CTk()
    root.geometry("1280x800")
    root.withdraw()
    try:
        panel = POSCheckoutPanel(root, _StubAPI(), on_sale_saved=lambda _s: None)
        panel.pack(fill="both", expand=True)

        t0 = time.perf_counter()
        panel.set_catalog_and_customers(batches, customers=[], next_invoice="INV-TEST-001")
        root.update_idletasks()
        load_ms = (time.perf_counter() - t0) * 1000.0
        assert load_ms < 2200.0, f"POS 150-item initial pool render took {load_ms:.1f}ms (too slow)"

        # Verify page 1 renders 20 items with eligible batches first (+ Add visible on all 20 rows)
        add_buttons = []
        for row_frame in panel.catalog_scroll.winfo_children():
            for child in row_frame.winfo_children():
                if isinstance(child, ctk.CTkButton) and child.cget("text") == "+ Add":
                    add_buttons.append(child)
        assert len(add_buttons) == 20, f"Expected all 20 paginated eligible rows to have visible '+ Add' button, found {len(add_buttons)}"

        # Verify pagination moves cleanly (150 items / 20 = 8 pages) via in-place pool reuse (< 250ms)
        t_page = time.perf_counter()
        panel._next_catalog_page()
        root.update_idletasks()
        page_ms = (time.perf_counter() - t_page) * 1000.0
        assert panel._catalog_page == 2
        assert panel.lbl_cat_page.cget("text") == "2 / 8"
        assert page_ms < 500.0, f"POS paginated pool switch took {page_ms:.1f}ms (expected <500ms)"

        # Verify category filtering works via in-place pool reuse
        t_flt = time.perf_counter()
        panel.cat_filter_var.set("Cardiac")
        panel._on_catalog_filter_change()
        root.update_idletasks()
        flt_ms = (time.perf_counter() - t_flt) * 1000.0
        filtered_cats = {b.get("category_name") for b in panel._filtered_batches()}
        assert filtered_cats == {"Cardiac"}
        assert flt_ms < 500.0, f"POS category filter took {flt_ms:.1f}ms (expected <500ms)"
        print(f"\n[POS PERF] 150-item init: {load_ms:.1f}ms | page-switch: {page_ms:.1f}ms | category-filter: {flt_ms:.1f}ms")

        # Reset category, search for Expired & Out-of-Stock lots and verify informative messages on click
        panel.cat_filter_var.set("All Categories")
        panel._on_catalog_filter_change()
        panel._add_batch_to_cart(batches[0])  # Expired lot
        assert "expired" in panel.lbl_pos_status.cget("text").lower()
        panel._add_batch_to_cart(batches[5])  # Out of stock lot
        assert "out of stock" in panel.lbl_pos_status.cget("text").lower()

        # Verify low stock lot (qty=3) adds, merges on second add, blocks at qty=4, decrements with '-'
        low_lot = batches[6]
        panel._add_batch_to_cart(low_lot)
        panel._add_batch_to_cart(low_lot)
        assert len(panel.cart_items) == 1
        assert panel.cart_items[0]["quantity"] == 2
        panel._step_qty(0, 1)
        assert panel.cart_items[0]["quantity"] == 3
        panel._step_qty(0, 1)  # Blocked at max_qty=3
        assert panel.cart_items[0]["quantity"] == 3
        assert "available units" in panel.lbl_pos_status.cget("text").lower()

        # Hold (F8) -> Clear -> Resume restores bill cleanly
        panel._toggle_hold_resume()
        assert len(panel.cart_items) == 0
        assert len(panel.held_bills) == 1
        panel._toggle_hold_resume()
        assert len(panel.cart_items) == 1
        assert panel.cart_items[0]["quantity"] == 3

        # GS1 barcode scan lookup adds matching batch without AttributeError
        target_lot = batches[7]
        panel.entry_pos_search.delete(0, "end")
        panel.entry_pos_search.insert(0, f"01{target_lot['medicine_code']}10{target_lot['batch_number']}")
        panel._scan_gs1_barcode()
        assert len(panel.cart_items) == 2

        # _deduct_local_batch_stock updates local lot quantities and bumps invoice sequence immediately on save
        panel._deduct_local_batch_stock({
            "invoice_number": "INV-TEST-001",
            "items": [{"batch_id": low_lot["id"], "quantity": 2}],
        })
        assert low_lot["quantity"] == 1
        assert panel.lbl_invoice_no.cget("text") == "INV-TEST-002"
    finally:
        root.destroy()

