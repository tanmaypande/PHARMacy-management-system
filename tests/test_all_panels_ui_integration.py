"""
Test Suite: Multi-Stakeholder UI Integration & Panel Verification.
Verifies MainWindow lifecycle, dynamic stakeholder navigation,
and rendering for all 7 panels without exceptions.
"""
import os
import sys
import pathlib
import pytest

# Ensure TCL and TK libraries are properly located on Windows
base_prefix = pathlib.Path(sys.base_prefix)
tcl_dir = base_prefix / "tcl" / "tcl8.6"
tk_dir = base_prefix / "tcl" / "tk8.6"
if tcl_dir.exists() and "TCL_LIBRARY" not in os.environ:
    os.environ["TCL_LIBRARY"] = str(tcl_dir)
if tk_dir.exists() and "TK_LIBRARY" not in os.environ:
    os.environ["TK_LIBRARY"] = str(tk_dir)

from app.core.db_migration import init_db_and_seed
from app.ui.main_window import MainWindow
from app.ui.auth.login_view import LoginView
from app.ui.super_admin.super_admin_view import SuperAdminView
from app.ui.owner.owner_view import OwnerView
from app.ui.pharmacist.pharmacist_view import PharmacistView
from app.ui.cashier.cashier_view import CashierView
from app.ui.inventory_manager.inventory_manager_view import InventoryManagerView
from app.ui.supplier.supplier_portal_view import SupplierPortalView
from app.ui.customer.customer_portal_view import CustomerPortalView
from app.ui.delivery.delivery_view import DeliveryView


@pytest.fixture(scope="module")
def app_instance():
    import gc
    init_db_and_seed()
    app = MainWindow()
    yield app
    try:
        app.grab_release()
    except Exception:
        pass
    try:
        app.destroy()
    except Exception:
        pass
    gc.collect()


def test_mainwindow_unauthenticated_shows_login(app_instance):
    """Verify MainWindow starts on LoginView when unauthenticated."""
    app_instance.update_idletasks()
    assert isinstance(app_instance.current_view_widget, LoginView)
    assert not bool(app_instance.sidebar.grid_info())  # Sidebar removed from grid


def test_mainwindow_super_admin_panel(app_instance):
    """Verify login and navigation for Super Admin Panel."""
    demo_user = {
        "id": 1,
        "username": "superadmin",
        "full_name": "Global Super Administrator",
        "role": "super_admin",
        "email": "superadmin@medicare.global"
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, SuperAdminView)
    assert bool(app_instance.sidebar.grid_info())  # Sidebar active in grid
    assert "super_admin" in app_instance.nav_buttons
    assert "users" in app_instance.nav_buttons
    assert "settings" in app_instance.nav_buttons

    # Switch to settings and back
    app_instance.navigate("settings")
    app_instance.update_idletasks()
    assert app_instance.current_view_key == "settings"

    app_instance.navigate("super_admin")
    app_instance.update_idletasks()
    assert isinstance(app_instance.current_view_widget, SuperAdminView)


def test_mainwindow_owner_panel(app_instance):
    """Verify login and navigation for Pharmacy Owner Panel."""
    demo_user = {
        "id": 2,
        "username": "owner",
        "full_name": "Pharmacy Managing Director",
        "role": "owner",
        "email": "owner@medicare.com"
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, OwnerView)
    assert "owner" in app_instance.nav_buttons
    assert "dashboard" in app_instance.nav_buttons
    assert "medicines" in app_instance.nav_buttons
    assert "sales" in app_instance.nav_buttons

    app_instance.navigate("medicines")
    app_instance.update_idletasks()
    assert app_instance.current_view_key == "medicines"

    app_instance.navigate("owner")
    app_instance.update_idletasks()
    assert isinstance(app_instance.current_view_widget, OwnerView)


def test_mainwindow_pharmacist_panel(app_instance):
    """Verify login and navigation for Pharmacist Clinical Panel."""
    demo_user = {
        "id": 3,
        "username": "pharmacist",
        "full_name": "Dr. Sarah Pharmacist, PharmD",
        "role": "pharmacist",
        "email": "pharmacist@medicare.com"
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, PharmacistView)
    assert "pharmacist" in app_instance.nav_buttons
    assert "prescriptions" in app_instance.nav_buttons
    assert "medicines" in app_instance.nav_buttons


def test_mainwindow_cashier_panel(app_instance):
    """Verify login, header pharmacy scope, and restricted navigation for Cashier / POS Panel."""
    demo_user = {
        "id": 4,
        "username": "cashier",
        "full_name": "Front Desk Billing Officer",
        "role": "cashier",
        "email": "cashier@medicare.com",
        "pharmacy_name": "MediCare Central Pharmacy",
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, CashierView)
    assert "cashier" in app_instance.nav_buttons
    assert "billing" in app_instance.nav_buttons
    assert "sales" in app_instance.nav_buttons
    assert "transactions" in app_instance.nav_buttons
    assert "owner" not in app_instance.nav_buttons
    assert "users" not in app_instance.nav_buttons
    assert "MediCare Central Pharmacy" in app_instance.top_header.lbl_user_role.cget("text")

    # Blocked from opening unauthorized modules programmatically or via shortcuts
    assert app_instance.navigate("owner") is False
    assert app_instance.navigate("users") is False
    assert app_instance.current_view_key == "cashier"


def test_mainwindow_inventory_manager_panel(app_instance):
    """Verify login and navigation for Inventory Manager Panel."""
    demo_user = {
        "id": 5,
        "username": "inventory",
        "full_name": "Supply Chain & Warehouse Lead",
        "role": "inventory_manager",
        "email": "inventory@medicare.com",
        "pharmacy_name": "MediCare Central Pharmacy",
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, InventoryManagerView)
    assert "inventory_manager" in app_instance.nav_buttons
    assert "inventory" in app_instance.nav_buttons
    assert "suppliers" in app_instance.nav_buttons
    assert "stock_reports" in app_instance.nav_buttons
    assert "sales" not in app_instance.nav_buttons
    assert app_instance.navigate("sales") is False


def test_mainwindow_supplier_panel(app_instance):
    """Verify login and navigation for Supplier Portal Panel."""
    demo_user = {
        "id": 6,
        "username": "supplier",
        "full_name": "Apex Pharma Logistics",
        "role": "supplier",
        "email": "orders@apexpharma.com"
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, SupplierPortalView)
    assert "supplier" in app_instance.nav_buttons


def test_mainwindow_customer_panel(app_instance):
    """Verify login and navigation for Patient & Customer Portal Panel."""
    demo_user = {
        "id": 7,
        "username": "customer",
        "full_name": "John Doe Patient",
        "role": "customer",
        "email": "john.doe@gmail.com"
    }
    app_instance._on_login_success(demo_user)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, CustomerPortalView)
    assert "customer" in app_instance.nav_buttons


def test_mainwindow_delivery_personnel_panel(app_instance):
    """Verify login and navigation for Delivery Personnel Courier Console."""
    demo_courier = {
        "id": 8,
        "username": "delivery",
        "full_name": "Raju Courier",
        "role": "delivery_personnel",
        "email": "delivery@medicare.com",
    }
    app_instance._on_login_success(demo_courier)
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, DeliveryView)
    assert "delivery_personnel" in app_instance.nav_buttons


def test_mainwindow_logout(app_instance):
    """Verify logout returns cleanly to LoginView and hides sidebar."""
    app_instance._handle_logout()
    app_instance.update_idletasks()

    assert isinstance(app_instance.current_view_widget, LoginView)
    assert not bool(app_instance.sidebar.grid_info())


def test_mainwindow_responsive_collapse_and_theme_sync(app_instance):
    """Verify responsive sidebar auto-collapse (<1040px), quick actions, and dark/light sync."""
    from app.ui.accessibility.accessibility_manager import accessibility_manager

    demo_owner = {
        "id": 2,
        "username": "owner",
        "full_name": "Pharmacy Owner",
        "role": "owner",
        "email": "owner@medicare.com",
        "pharmacy_name": "MediCare Central Pharmacy",
    }
    app_instance._on_login_success(demo_owner)
    app_instance.update_idletasks()

    # Quick Actions dropdown populated for owner
    qa_values = app_instance.top_header.opt_quick_action.cget("values")
    assert "⚡ Quick Action" in qa_values
    assert len(qa_values) > 1

    # Narrow viewport (<1040px) auto-collapses sidebar
    app_instance._apply_responsive_shell(960)
    assert app_instance.is_sidebar_collapsed is True
    assert int(app_instance.sidebar.cget("width")) == 68

    # Wide viewport (>=1040px) expands sidebar back
    app_instance._apply_responsive_shell(1320)
    assert app_instance.is_sidebar_collapsed is False
    assert int(app_instance.sidebar.cget("width")) == 240

    # Theme toggle updates controls synchronously
    orig_dark = accessibility_manager.is_dark()
    app_instance.top_header._handle_theme_toggle()
    app_instance.update_idletasks()
    assert accessibility_manager.is_dark() is (not orig_dark)
    expected_icon = "☀️" if not orig_dark else "🌙"
    assert app_instance.top_header.btn_theme.cget("text") == expected_icon

    # Restore original mode
    accessibility_manager.set_appearance_mode("dark" if orig_dark else "light")
    app_instance._on_accessibility_change("theme")
    app_instance.update_idletasks()
    assert accessibility_manager.is_dark() is orig_dark


def test_mainwindow_view_cache_and_tab_reuse(app_instance):
    """Verify instant cached navigation & tab switching without rebuilding frames."""
    app_instance._on_login_success({
        "id": 1, "username": "superadmin", "role": "super_admin", "full_name": "Super Admin"
    })
    sa_first = app_instance.current_view_widget
    assert app_instance.navigate("pharmacies") is True
    assert app_instance.current_view_widget is sa_first
    assert sa_first.tabview.get() == "Registered Pharmacies"

    app_instance._on_login_success({
        "id": 2, "username": "owner", "role": "owner", "full_name": "Pharmacy Owner",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    owner_first = app_instance.current_view_widget
    assert app_instance.navigate("medicines") is True
    med_view = app_instance.current_view_widget
    assert app_instance.navigate("owner") is True
    assert app_instance.current_view_widget is owner_first
    assert not med_view.winfo_ismapped()

    app_instance._handle_logout()
    assert len(app_instance._view_cache) == 0


def test_mainwindow_error_boundary_recovery(app_instance):
    """Verify broken views show an interactive ErrorBoundaryCard instead of crashing."""
    from app.ui.components.error_boundary import ErrorBoundaryCard

    app_instance._on_login_success({
        "id": 2, "username": "owner", "role": "owner", "full_name": "Pharmacy Owner",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    orig_inst = app_instance._instantiate_view

    def _boom(_k, _r):
        raise RuntimeError("Injected module startup error")

    try:
        app_instance._instantiate_view = _boom
        assert app_instance.navigate("suppliers") is False
        assert isinstance(app_instance.current_view_widget, ErrorBoundaryCard)
    finally:
        app_instance._instantiate_view = orig_inst


def test_async_task_destroyed_widget_safety(app_instance):
    """Verify async background callbacks ignore widgets destroyed before task completion."""
    import time
    import customtkinter as ctk
    from app.ui.common.async_task import run_in_background

    temp = ctk.CTkFrame(app_instance.view_container)
    called = []
    temp.destroy()

    run_in_background(lambda: "payload", on_success=lambda res: called.append(res), widget=temp)
    time.sleep(0.12)
    app_instance.update()
    assert called == []


def test_pos_inventory_patient_users_ui_widgets(app_instance):
    """Verify commercial POS Save Bill UI, Smart Inventory alerts, Patient Profile & RBAC UsersView."""
    from datetime import date, timedelta
    from app.ui.billing.billing_view import BillingView
    from app.ui.inventory.inventory_view import InventoryView
    from app.ui.customers.customer_view import CustomerView
    from app.ui.users.users_view import UsersView

    app_instance._on_login_success({
        "id": 2,
        "username": "owner",
        "role": "owner",
        "full_name": "Pharmacy Owner",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    app_instance.update_idletasks()

    # 1. BillingView & POSCheckoutPanel calculation check
    assert app_instance.navigate("sales") is True
    bv = app_instance.current_view_widget
    assert isinstance(bv, BillingView)
    pos = bv.pos_panel
    assert pos.btn_save_bill.winfo_exists()
    pos.set_catalog_and_customers([
        {
            "id": "b1",
            "medicine_id": "m1",
            "medicine_name": "Amoxicillin 500mg",
            "medicine_code": "AMX500",
            "batch_number": "LOT-A1",
            "expiry_date": (date.today() + timedelta(days=90)).isoformat(),
            "quantity": 10,
            "selling_price": 20.0,
            "is_expired": False,
            "days_until_expiry": 90,
        }
    ], customers=[{"id": "c1", "name": "Test Patient", "phone": "99999"}], next_invoice="INV-2026-0099")
    pos._add_batch_to_cart(pos.available_batches[0])
    pos._add_batch_to_cart(pos.available_batches[0])  # qty 2 -> 40.00
    pos.entry_disc.delete(0, "end"); pos.entry_disc.insert(0, "10")
    pos.entry_tax.delete(0, "end"); pos.entry_tax.insert(0, "5")
    pos._recalc_totals()
    totals = pos._compute_totals()
    assert totals["subtotal"] == 40.0
    assert totals["disc_amt"] == 4.0
    assert totals["tax_amt"] == 1.8
    assert totals["grand"] == 37.8

    # 2. InventoryView smart alerts & sort options
    assert app_instance.navigate("inventory") is True
    iv = app_instance.current_view_widget
    assert isinstance(iv, InventoryView)
    for key in ("all", "low_stock", "out_of_stock", "near_expiry", "expired", "overstock"):
        assert key in iv.filter_buttons
    assert "Alphabetical (A-Z)" in iv.SORT_OPTIONS
    assert "Expiry Date (FEFO)" in iv.SORT_OPTIONS

    # 3. CustomerView clinical directory
    assert app_instance.navigate("customers") is True
    cv = app_instance.current_view_widget
    assert isinstance(cv, CustomerView)
    assert any(c["key"] == "patient_code" for c in cv.columns)

    # 4. UsersView & UserModal pinned controls (Save Employee, Confirm Password, Reset Form)
    assert app_instance.navigate("users") is True
    uv = app_instance.current_view_widget
    assert isinstance(uv, UsersView)
    assert uv.tabview.get() in ("Staff & User Directory", "User Activity & Audit Log")
    from app.ui.users.users_view import UserModal
    um = UserModal(app_instance, app_instance.api_client)
    try:
        assert um.btn_save.cget("text") == "Save Employee"
        assert um.entry_confirm_pass.winfo_exists()
        assert um.entry_address.winfo_exists()
        assert um.status_opt.winfo_exists()
        um.entry_name.insert(0, "Temp Name")
        um._reset_form()
        assert um.entry_name.get() == ""
    finally:
        um.destroy()

    # 5. InventoryView + AddStockModal button & fields
    assert app_instance.navigate("inventory") is True
    assert "+ Add Stock" in iv.page_header.btn_primary.cget("text")

    # 6. Cashier Create New Bill + Complete Payment button verification
    app_instance._on_login_success({
        "id": 4,
        "username": "cashier",
        "role": "cashier",
        "full_name": "Counter Cashier",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    app_instance.update_idletasks()
    from app.ui.cashier.cashier_view import CashierView
    assert isinstance(app_instance.current_view_widget, CashierView)
    cash_v = app_instance.current_view_widget
    assert "+ Create New Bill" in cash_v.page_header.btn_primary.cget("text")
    assert cash_v.pos_panel.btn_save_bill.winfo_exists()
    assert cash_v.pos_panel.btn_complete_payment.winfo_exists()
    cash_v.tabview.set("My Transaction History")
    cash_v._create_new_bill()
    assert cash_v.tabview.get() == "Point of Sale Register"
    assert hasattr(cash_v, "tbl_zreports")
    assert cash_v.ent_z_open.winfo_exists()
    assert cash_v.ent_z_counted.winfo_exists()

    # 7. Owner governance & procurement new tabs/widgets verification
    app_instance._on_login_success({
        "id": 2,
        "username": "owner",
        "role": "owner",
        "full_name": "Pharmacy Owner",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    assert app_instance.navigate("purchases") is True
    pv = app_instance.current_view_widget
    assert hasattr(pv, "ret_table")
    assert app_instance.navigate("tqm") is True
    tv = app_instance.current_view_widget
    assert hasattr(tv, "tbl_fmea") and hasattr(tv, "tbl_csat") and hasattr(tv, "chart_spc")
    assert app_instance.navigate("policies") is True
    pol_v = app_instance.current_view_widget
    assert pol_v.table.winfo_exists()
    assert app_instance.navigate("deliveries") is True
    dv = app_instance.current_view_widget
    assert isinstance(dv, DeliveryView)
    assert dv.btn_add_courier is not None
    assert "Add Delivery Person" in dv.btn_add_courier.cget("text")

    um_dlv = UserModal(app_instance, app_instance.api_client, default_role="delivery_personnel")
    try:
        assert um_dlv.title() == "Register New Delivery Person"
        assert um_dlv.role_var.get() == "Delivery Personnel"
    finally:
        um_dlv.destroy()

    # Delivery Personnel themselves should NOT see "+ Add Delivery Person"
    app_instance._on_login_success({
        "id": 8,
        "username": "delivery",
        "role": "delivery_personnel",
        "full_name": "Raju Courier",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    app_instance.update_idletasks()
    assert isinstance(app_instance.current_view_widget, DeliveryView)
    assert app_instance.current_view_widget.btn_add_courier is None

    # Restore owner session before settings check
    app_instance._on_login_success({
        "id": 2,
        "username": "owner",
        "role": "owner",
        "full_name": "Pharmacy Owner",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    assert app_instance.navigate("settings") is True
    sv = app_instance.current_view_widget
    assert sv.entry_min_shelf_life.winfo_exists() and sv.entry_supervisor_pin.winfo_exists()

    # 8. Inventory Manager Cycle Counts tab check
    app_instance._on_login_success({
        "id": 5,
        "username": "inventory",
        "role": "inventory_manager",
        "full_name": "Inventory Manager",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    imv = app_instance.current_view_widget
    assert hasattr(imv, "tbl_cycle_counts")

    app_instance._handle_logout()


def test_performance_in_place_sidebar_theme_and_delivery_navigation(app_instance):
    """
    Verify:
    - Sidebar toggle mutates existing buttons in-place (zero destroy/rebuild) & persists across nav
    - Theme switching preserves cached panels in-place (zero _view_cache wipe)
    - Dedicated Delivery Personnel sidebar routes & 10-section Owner Delivery Console
    """
    from app.ui.accessibility.accessibility_manager import accessibility_manager

    # 1. Owner login: verify in-place sidebar toggle + in-place theme switching
    app_instance._on_login_success({
        "id": 2,
        "username": "owner",
        "role": "owner",
        "full_name": "Pharmacy Owner",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    assert app_instance.navigate("deliveries") is True
    dv = app_instance.current_view_widget
    assert isinstance(dv, DeliveryView)
    for sec in ("dashboard", "all", "pending", "assigned", "out_for_delivery", "completed", "failed", "personnel", "reports", "settings"):
        assert sec in dv._section_buttons
        dv.set_section(sec, refresh_table=False)
        assert dv.active_section == sec

    # Verify sidebar collapse keeps exact same button widget instances (no rebuild/flicker)
    owner_btn_before = app_instance.nav_buttons["owner"]
    cache_id_before = id(dv)
    app_instance.toggle_sidebar(force_state=True, persist=False)
    assert app_instance.is_sidebar_collapsed is True
    assert app_instance.nav_buttons["owner"] is owner_btn_before

    # Navigating between panels preserves sidebar collapsed state
    assert app_instance.navigate("medicines") is True
    assert app_instance.is_sidebar_collapsed is True

    # Theme switching does NOT destroy _view_cache or cached DeliveryView
    orig_dark = accessibility_manager.is_dark()
    try:
        accessibility_manager.set_appearance_mode("light" if orig_dark else "dark")
        app_instance.update_idletasks()
        assert app_instance.navigate("deliveries") is True
        assert id(app_instance.current_view_widget) == cache_id_before
    finally:
        accessibility_manager.set_appearance_mode("dark" if orig_dark else "light")
        app_instance.toggle_sidebar(force_state=False, persist=False)

    # 2. Delivery Personnel dedicated sidebar navigation (single cached DeliveryView + RBAC)
    app_instance._on_login_success({
        "id": 8,
        "username": "delivery",
        "role": "delivery_personnel",
        "full_name": "Raju Courier",
        "pharmacy_name": "MediCare Central Pharmacy",
    })
    app_instance.update_idletasks()
    courier_dv = app_instance.current_view_widget
    assert isinstance(courier_dv, DeliveryView)
    assert courier_dv.active_section == "dashboard"
    for expected_route in (
        "delivery_personnel",
        "deliveries_all",
        "deliveries_assigned",
        "deliveries_out",
        "deliveries_completed",
        "deliveries_failed",
        "delivery_reports",
        "settings",
    ):
        assert expected_route in app_instance.nav_buttons
    assert "deliveries_pending" not in app_instance.nav_buttons
    assert "personnel" not in courier_dv._section_buttons

    # Switching delivery sidebar items reuses the same DeliveryView cleanly
    assert app_instance.navigate("deliveries_out") is True
    assert app_instance.current_view_widget is courier_dv
    assert courier_dv.active_section == "out_for_delivery"

    assert app_instance.navigate("delivery_reports") is True
    assert app_instance.current_view_widget is courier_dv
    assert courier_dv.active_section == "reports"

    # Verify Delivery Modals compatibility (BillingView sale_dict contract, EditDeliveryModal, StatusModal, OTP validation, Reset Filters)
    from app.ui.delivery.delivery_view import (
        CreateDeliveryModal,
        EditDeliveryModal,
        DeliveryStatusModal,
        VerifyOtpModal,
    )
    sample_sale = {
        "id": "sale-uuid-1",
        "invoice_number": "INV-2026-0001",
        "customer_name": "Asha Patient",
        "customer_phone": "9876543210",
        "customer_address": "123 Station Road, Pune",
        "subtotal": 400.0,
        "discount_amount": 0.0,
        "tax_amount": 50.0,
        "total_amount": 450.0,
        "amount_paid": 0.0,
        "balance_due": 450.0,
        "payment_status": "Pending",
        "items": [
            {"medicine_name": "Amoxicillin 500mg", "batch_number": "LOT-1", "quantity": 2, "unit_price": 200.0, "subtotal": 400.0}
        ],
    }
    cdm = CreateDeliveryModal(app_instance, app_instance.api_client, sale_dict=sample_sale)
    try:
        assert not hasattr(cdm, "ent_sale")
        assert cdm._selected_sale_id == "sale-uuid-1"
        assert cdm.ent_recipient.get() == "Asha Patient"
        assert cdm.ent_phone.get() == "9876543210"
        assert cdm.ent_addr.get() == "123 Station Road, Pune"
        assert cdm.mode_var.get() == "COD"
        assert "Amoxicillin 500mg" in cdm._selected_sale["items"][0]["medicine_name"]
    finally:
        try:
            cdm.grab_release()
        except Exception:
            pass
        cdm.destroy()

    sample_dlv = {
        "id": "dlv-uuid-1",
        "tracking_number": "DLV-2026-0001",
        "status": "Out for Delivery",
        "recipient_name": "Asha Patient",
        "contact_phone": "9876543210",
        "delivery_address": "123 Station Road, Pune",
        "cod_amount": 450.0,
        "requires_cold_chain": False,
    }
    edm = EditDeliveryModal(app_instance, app_instance.api_client, sample_dlv)
    try:
        assert edm.ent_name.get() == "Asha Patient"
        assert edm.ent_phone.get() == "9876543210"
    finally:
        try:
            edm.grab_release()
        except Exception:
            pass
        edm.destroy()

    dsm = DeliveryStatusModal(app_instance, app_instance.api_client, sample_dlv)
    try:
        assert dsm.stat_var.get() in ("Assigned", "Failed", "Cancelled", "Returned")
    finally:
        try:
            dsm.grab_release()
        except Exception:
            pass
        dsm.destroy()

    vom = VerifyOtpModal(app_instance, app_instance.api_client, sample_dlv)
    try:
        vom.ent_otp.insert(0, "ab")
        vom._submit()
        assert "4-digit" in vom.lbl_err.cget("text")
    finally:
        try:
            vom.grab_release()
        except Exception:
            pass
        vom.destroy()

    courier_dv.cmb_status.set("Delivered")
    courier_dv.cmb_date.set("Today")
    courier_dv._reset_filters()
    assert courier_dv.cmb_status.get() == "All"
    assert courier_dv.cmb_date.get() == "All Dates"

    app_instance._handle_logout()
