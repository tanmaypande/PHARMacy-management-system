"""
MediCare Pharmacy Management System — Commercial Desktop Main Window.
Implements:
- Responsive desktop layout with collapsible left sidebar (240px <-> 68px)
- Pinned TopHeader bar with title, breadcrumbs, search, notification alerts bell, and theme switch
- Real-time connection monitoring with PostgreSQL 18
- Complete accessibility controls with global hotkeys (Ctrl+1..Ctrl+0, Ctrl+B, Ctrl+F, Esc)
- 11 domain modules with honest, transparent milestone indicators
"""
import logging
import os
import threading
import time
import traceback
from typing import Dict, Any, List, Optional
import customtkinter as ctk

from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import init_async, stop_async, dispatch_to_ui, run_in_background
from app.ui.components.header import TopHeader
from app.ui.components.error_boundary import ErrorBoundaryCard
from app.ui.components.icon_factory import get_lucide_icon, clear_icon_cache
from app.ui.components.ui_primitives import Tooltip
from app.ui.dashboard.dashboard_view import DashboardView
from app.ui.categories.category_view import CategoryView
from app.ui.medicines.medicine_view import MedicineView
from app.ui.inventory.inventory_view import InventoryView
from app.ui.billing.billing_view import BillingView
from app.ui.purchases.purchase_view import PurchaseView
from app.ui.suppliers.supplier_view import SupplierView
from app.ui.customers.customer_view import CustomerView
from app.ui.prescriptions.prescription_view import PrescriptionView
from app.ui.reports.reports_view import ReportsView
from app.ui.tqm.tqm_view import TQMView
from app.ui.policies.policy_view import PolicyView
from app.ui.users.users_view import UsersView
from app.ui.settings.settings_view import SettingsView

from app.ui.auth.login_view import LoginView
from app.ui.super_admin.super_admin_view import SuperAdminView
from app.ui.owner.owner_view import OwnerView
from app.ui.pharmacist.pharmacist_view import PharmacistView
from app.ui.cashier.cashier_view import CashierView
from app.ui.inventory_manager.inventory_manager_view import InventoryManagerView
from app.ui.supplier.supplier_portal_view import SupplierPortalView
from app.ui.customer.customer_portal_view import CustomerPortalView
from app.ui.delivery.delivery_view import DeliveryView


class MainWindow(ctk.CTk):
    ROLE_ICONS = {
        "super_admin": "👑",
        "owner": "🏢",
        "admin": "🏢",
        "pharmacist": "🩺",
        "cashier": "💳",
        "inventory_manager": "📦",
        "supplier": "🚚",
        "customer": "👤",
        "delivery_personnel": "🛵",
    }

    ROLE_NAV_CONFIGS = {
        "super_admin": [
            ("super_admin", "👑", "Dashboard", "Super Admin Console", "System-wide KPIs, multi-tenant revenue & analytics"),
            ("pharmacies", "🏥", "Pharmacies", "Registered Pharmacies", "Approve, suspend, reject & manage pharmacies"),
            ("users", "👤", "Pharmacy Owners", "System User Directory", "Manage pharmacy owners, global users & roles"),
            ("licenses", "🎫", "Licenses", "Licenses & Subscriptions", "Manage pharmacy plans, expirations & statuses"),
            ("reports", "📈", "System Reports", "System Analytics & Revenue", "Cross-pharmacy sales, inventory & analytics"),
            ("audit_logs", "📜", "Audit Logs", "System-Wide Audit Logs", "Track all cross-tenant operational events"),
            ("settings", "⚙", "Settings", "Global System Settings", "Platform configuration & preferences"),
        ],
        "owner": [
            ("owner", "🏢", "Dashboard", "Executive Business Dashboard", "P&L, operating expenses, and financial health"),
            ("dashboard", "📊", "Operations", "Operational Dashboard", "Clinical KPIs & TQM Quality Safeguards"),
            ("medicines", "💊", "Medicines", "Medicines Formulary", "Master pharmaceutical items and formulations"),
            ("categories", "🗂", "Categories", "Drug Categories", "Therapeutic and clinical class grouping"),
            ("inventory", "📦", "Inventory", "Batch Inventory", "Lot tracking, expiry controls, and physical stock"),
            ("suppliers", "🏢", "Suppliers", "Wholesale Suppliers", "Pharmaceutical distributor registry"),
            ("customers", "👥", "Customers", "Patient Records", "Patient directory and medication profiles"),
            ("sales", "🧾", "Sales", "Point of Sale & Dispensing", "Prescription fulfillment and counter billing"),
            ("deliveries", "🚚", "Deliveries", "Patient Home Delivery", "Outbound dispatch, courier assignment & OTP handover"),
            ("purchases", "🛒", "Purchases", "Inbound Purchases", "Wholesale purchase orders and receiving"),
            ("prescriptions", "📋", "Prescriptions", "Clinical Prescriptions", "Prescriber registry and Rx profile links"),
            ("users", "👤", "Employees", "Employees & Permissions", "Manage pharmacy staff, roles & audit log"),
            ("reports", "📈", "Reports", "Financial & Sales Reports", "Sales summaries, inventory valuation, and exports"),
            ("tqm", "🛡️", "TQM Quality", "Total Quality Management", "Quality audits, CAPA actions, and compliance KPIs"),
            ("policies", "📜", "Policies & SOP", "Pharmacy Governance", "Standard Operating Procedures and storage rules"),
            ("settings", "⚙", "Settings", "Pharmacy Settings", "Dispensary profile, license & accessibility"),
        ],
        "admin": [
            ("owner", "🏢", "Dashboard", "Executive Business Dashboard", "P&L, operating expenses, and financial health"),
            ("dashboard", "📊", "Operations", "Operational Dashboard", "Clinical KPIs & TQM Quality Safeguards"),
            ("medicines", "💊", "Medicines", "Medicines Formulary", "Master pharmaceutical items and formulations"),
            ("categories", "🗂", "Categories", "Drug Categories", "Therapeutic and clinical class grouping"),
            ("inventory", "📦", "Inventory", "Batch Inventory", "Lot tracking, expiry controls, and physical stock"),
            ("suppliers", "🏢", "Suppliers", "Wholesale Suppliers", "Pharmaceutical distributor registry"),
            ("customers", "👥", "Customers", "Patient Records", "Patient directory and medication profiles"),
            ("sales", "🧾", "Sales", "Point of Sale & Dispensing", "Prescription fulfillment and counter billing"),
            ("deliveries", "🚚", "Deliveries", "Patient Home Delivery", "Outbound dispatch, courier assignment & OTP handover"),
            ("purchases", "🛒", "Purchases", "Inbound Purchases", "Wholesale purchase orders and receiving"),
            ("prescriptions", "📋", "Prescriptions", "Clinical Prescriptions", "Prescriber registry and Rx profile links"),
            ("users", "👤", "Employees", "Employees & Permissions", "Manage pharmacy staff, roles & audit log"),
            ("reports", "📈", "Reports", "Financial & Sales Reports", "Sales summaries, inventory valuation, and exports"),
            ("tqm", "🛡️", "TQM Quality", "Total Quality Management", "Quality audits, CAPA actions, and compliance KPIs"),
            ("policies", "📜", "Policies & SOP", "Pharmacy Governance", "Standard Operating Procedures and storage rules"),
            ("settings", "⚙", "Settings", "Pharmacy Settings", "Dispensary profile, license & accessibility"),
        ],
        "pharmacist": [
            ("pharmacist", "🩺", "Dashboard", "Pharmacist Clinical Station", "Prescription verification, safety review, and dispensing"),
            ("medicines", "💊", "Medicines", "Medicines Formulary", "Formulations, indications, and drug catalog"),
            ("inventory", "📦", "Stock & Expiry", "Batch Inventory", "Batch expiry alerts & stock inspection"),
            ("customers", "👥", "Patients", "Patient Directory", "Patient medication history and profiles"),
            ("prescriptions", "📋", "Prescriptions", "Clinical Prescriptions", "Prescription archive and formulary links"),
            ("sales", "🧾", "Dispensing", "Sales & Dispensing", "Dispense verified prescriptions & billing"),
            ("deliveries", "🚚", "Deliveries", "Patient Home Delivery", "Outbound dispatch, courier assignment & OTP handover"),
            ("tqm", "🛡️", "TQM Quality", "Total Quality Management", "Quality audits, CAPA actions, and compliance KPIs"),
            ("policies", "📜", "Policies & SOP", "Pharmacy Governance", "Standard Operating Procedures and storage rules"),
            ("settings", "⚙", "Settings", "System Settings", "System preferences and accessibility"),
        ],
        "inventory_manager": [
            ("inventory_manager", "📦", "Dashboard", "Inventory Control & POs", "Stock levels, expiry tracking & wholesale purchase orders"),
            ("medicines", "💊", "Medicines", "Medicines Formulary", "Master pharmaceutical items and formulations"),
            ("categories", "🗂", "Categories", "Drug Categories", "Therapeutic and clinical class grouping"),
            ("inventory", "📊", "Stock Management", "Batch Inventory", "Lot tracking, expiry controls, and physical stock"),
            ("suppliers", "🏢", "Suppliers", "Wholesale Suppliers", "Pharmaceutical distributor registry"),
            ("purchases", "🛒", "Purchases", "Inbound Purchases", "Wholesale purchase orders and receiving"),
            ("stock_reports", "📈", "Stock Reports", "Inventory Valuation Reports", "Stock movement, expiry & valuation analysis"),
            ("settings", "⚙", "Settings", "System Settings", "System preferences"),
        ],
        "cashier": [
            ("cashier", "💳", "Dashboard", "Cashier & POS Station", "Counter billing, discounts, receipts & personal register"),
            ("billing", "🧾", "Billing / POS", "Point of Sale Register", "Fast customer checkout & invoice creation"),
            ("sales", "📑", "Sales", "Invoices & Receipts", "Print receipts and manage counter sales"),
            ("customers", "👥", "Customers", "Customer Lookup", "Customer directory & loyalty points"),
            ("transactions", "📜", "Transactions", "My Transaction History", "Your processed bills and collection total"),
            ("deliveries", "🚚", "Deliveries", "Patient Home Delivery", "Outbound dispatch, courier assignment & OTP handover"),
            ("settings", "⚙", "Settings", "System Settings", "System preferences"),
        ],
        "supplier": [
            ("supplier", "🚚", "Distributor Portal", "Supplier / Distributor Portal", "Assigned purchase orders, confirmations, and settlement history"),
            ("settings", "⚙", "Settings", "System Settings", "System preferences"),
        ],
        "customer": [
            ("customer", "👤", "Dashboard", "Patient & Customer Portal", "Your medicines, orders, prescriptions & loyalty rewards"),
            ("my_profile", "🪪", "My Profile", "Personal Profile", "Manage your contact details & address"),
            ("my_prescriptions", "📋", "My Prescriptions", "My Prescriptions", "Upload and track verified pharmacy prescriptions"),
            ("my_orders", "🛍️", "My Orders", "My Orders & Bills", "Track orders and view your digital receipts"),
            ("settings", "⚙", "Settings", "System Settings", "System preferences"),
        ],
        "delivery_personnel": [
            ("delivery_personnel", "🛵", "Delivery Dashboard", "Delivery Dashboard", "Overview metrics, active dispatch queues & COD summary"),
            ("deliveries_all", "📋", "All Deliveries", "All My Deliveries", "Search and filter all assigned patient shipments"),
            ("deliveries_assigned", "📦", "Assigned", "Assigned Deliveries", "Orders assigned for pickup and dispatch"),
            ("deliveries_out", "🚚", "Out for Delivery", "Out for Delivery", "Active doorstep routes awaiting 4-digit customer OTP"),
            ("deliveries_completed", "✅", "Completed", "Completed Deliveries", "OTP-verified customer handovers & COD settlements"),
            ("deliveries_failed", "⚠️", "Failed / Cancelled", "Failed & Cancelled", "Failed attempts, cancellations & quarantined returns"),
            ("delivery_reports", "📈", "Delivery Reports", "Delivery Reports", "Personal delivery success rate & COD collection summary"),
            ("settings", "⚙", "Delivery Settings", "Delivery & App Settings", "Preferences, theme controls & delivery SOPs"),
        ],
    }

    def __init__(self, initial_user: Optional[Dict[str, Any]] = None):
        super().__init__()

        self.title("MediCare Pharmacy Management System — Commercial & Multi-Stakeholder Enterprise Edition")
        self.geometry("1240x800")
        self.minsize(1020, 660)
        self.configure(fg_color=Theme.BG_APP)

        # Isolated API Client
        self.api_client = APIClient(base_url="http://127.0.0.1:8000")
        self.current_user = initial_user
        self.current_view_key = "dashboard"
        self.current_view_widget = None
        self._monitor_running = True
        self.is_sidebar_collapsed = False if os.environ.get("PYTEST_CURRENT_TEST") else accessibility_manager.is_sidebar_collapsed()

        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        self.section_headers: List[ctk.CTkLabel] = []
        self._nav_tooltips: List[Tooltip] = []
        self._nav_meta: Dict[str, tuple] = {}
        self._active_nav_key: Optional[str] = None
        self._view_cache: Dict[str, ctk.CTkFrame] = {}
        self._auto_collapsed = False
        self._resize_after_id = None
        self._last_resize_w = 0

        # Default navigation specification
        self.nav_items = list(self.ROLE_NAV_CONFIGS["owner"])

        # Subscribe to accessibility updates & restore persisted theme cleanly
        accessibility_manager._apply_ctk_mode()
        accessibility_manager.subscribe(self._on_accessibility_change)

        # Initialize thread-safe async queue pump
        init_async(self)

        self._build_layout()
        self._sync_theme_controls()
        self._bind_keyboard_shortcuts()
        self.bind("<Configure>", self._on_window_resize, add="+")
        self._start_connection_monitor()

        if self.current_user:
            self._on_login_success(self.current_user)
        else:
            self._handle_logout()

    ROUTE_GROUPS = {
        "super_admin": "OVERVIEW",
        "owner": "OVERVIEW",
        "dashboard": "OVERVIEW",
        "pharmacist": "OVERVIEW",
        "inventory_manager": "OVERVIEW",
        "cashier": "OVERVIEW",
        "supplier": "OVERVIEW",
        "customer": "OVERVIEW",
        "delivery_personnel": "OVERVIEW",
        "deliveries_all": "DELIVERY QUEUES",
        "deliveries_assigned": "DELIVERY QUEUES",
        "deliveries_out": "DELIVERY QUEUES",
        "deliveries_completed": "DELIVERY QUEUES",
        "deliveries_failed": "DELIVERY QUEUES",
        "delivery_reports": "ANALYTICS & QUALITY",
        "pharmacies": "PLATFORM",
        "licenses": "PLATFORM",
        "audit_logs": "GOVERNANCE",
        "medicines": "CATALOG & STOCK",
        "categories": "CATALOG & STOCK",
        "inventory": "CATALOG & STOCK",
        "suppliers": "SUPPLY CHAIN",
        "purchases": "SUPPLY CHAIN",
        "customers": "CLINICAL & SALES",
        "prescriptions": "CLINICAL & SALES",
        "sales": "CLINICAL & SALES",
        "deliveries": "CLINICAL & SALES",
        "billing": "CLINICAL & SALES",
        "transactions": "CLINICAL & SALES",
        "my_profile": "ACCOUNT",
        "my_prescriptions": "CLINICAL & SALES",
        "my_orders": "CLINICAL & SALES",
        "reports": "ANALYTICS & QUALITY",
        "stock_reports": "ANALYTICS & QUALITY",
        "tqm": "ANALYTICS & QUALITY",
        "policies": "GOVERNANCE",
        "users": "GOVERNANCE",
        "settings": "SYSTEM",
    }

    def _build_layout(self):
        self.grid_columnconfigure(0, weight=0, minsize=240)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================= 1. Left Sidebar Navigation =================
        self.sidebar = ctk.CTkFrame(
            self,
            width=240,
            corner_radius=0,
            fg_color=Theme.BG_SIDEBAR,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.pack_propagate(False)

        # Brand Container (TQM Deep Medical Navy + Teal)
        self.brand_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.brand_frame.pack(fill="x", padx=14, pady=(14, 10))

        self.logo_row = ctk.CTkFrame(self.brand_frame, fg_color="transparent")
        self.logo_row.pack(anchor="w")

        self.logo_badge = ctk.CTkFrame(self.logo_row, fg_color=Theme.NAVY, width=36, height=36, corner_radius=8)
        self.logo_badge.pack(side="left", padx=(0, 10))
        self.logo_badge.pack_propagate(False)

        self.lbl_logo_icon = ctk.CTkLabel(
            self.logo_badge,
            text="TQM",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color="#FFFFFF"
        )
        self.lbl_logo_icon.pack(expand=True)

        self.logo_titles = ctk.CTkFrame(self.logo_row, fg_color="transparent")
        self.logo_titles.pack(side="left")

        self.lbl_logo_text = ctk.CTkLabel(
            self.logo_titles,
            text="TQM Pharmacy ERP",
            font=accessibility_manager.get_font(14, weight="bold"),
            text_color=Theme.TEXT_MAIN
        )
        self.lbl_logo_text.pack(anchor="w")

        self.lbl_logo_sub = ctk.CTkLabel(
            self.logo_titles,
            text="Enterprise Healthcare",
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_logo_sub.pack(anchor="w")

        self.brand_sep = ctk.CTkFrame(self.sidebar, fg_color=Theme.DIVIDER, height=1)
        self.brand_sep.pack(fill="x", padx=14, pady=(6, 8))

        # Bottom Sidebar User Profile + Theme + Logout + Health Dock
        self.bot_frame = ctk.CTkFrame(
            self.sidebar,
            fg_color=Theme.BG_MUTED,
            corner_radius=10,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.bot_frame.pack(side="bottom", fill="x", padx=12, pady=12)

        self.sb_profile_row = ctk.CTkFrame(self.bot_frame, fg_color="transparent")
        self.sb_profile_row.pack(fill="x", padx=10, pady=(8, 4))

        sb_txt_col = ctk.CTkFrame(self.sb_profile_row, fg_color="transparent")
        sb_txt_col.pack(side="left", fill="x", expand=True)

        self.lbl_sb_user = ctk.CTkLabel(
            sb_txt_col,
            text="Stakeholder",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.lbl_sb_user.pack(fill="x")

        self.lbl_sb_role = ctk.CTkLabel(
            sb_txt_col,
            text="Signed In",
            font=accessibility_manager.get_font(9),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        )
        self.lbl_sb_role.pack(fill="x")

        self.sb_controls_row = ctk.CTkFrame(self.bot_frame, fg_color="transparent")
        self.sb_controls_row.pack(fill="x", padx=10, pady=(2, 6))

        self.btn_sb_theme = ctk.CTkButton(
            self.sb_controls_row,
            text="🌙 Dark",
            height=26,
            corner_radius=6,
            fg_color=Theme.BG_CARD,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            border_width=1,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._toggle_theme_from_sidebar
        )
        self.btn_sb_theme.pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.btn_sb_logout = ctk.CTkButton(
            self.sb_controls_row,
            text="Logout",
            width=64,
            height=26,
            corner_radius=6,
            fg_color=Theme.DANGER_BG,
            hover_color=Theme.DANGER_HOVER,
            text_color=Theme.DANGER_TEXT,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._handle_logout
        )
        self.btn_sb_logout.pack(side="right")

        ctk.CTkFrame(self.bot_frame, fg_color=Theme.DIVIDER, height=1).pack(fill="x", padx=8, pady=(0, 4))

        self.lbl_sidebar_status = ctk.CTkLabel(
            self.bot_frame,
            text="⏳ Checking API...",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.SUCCESS_TEXT
        )
        self.lbl_sidebar_status.pack(anchor="w", padx=10, pady=(2, 0))

        self.lbl_sidebar_db = ctk.CTkLabel(
            self.bot_frame,
            text="PostgreSQL 18 • FastAPI",
            font=accessibility_manager.get_font(9),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_sidebar_db.pack(anchor="w", padx=10, pady=(0, 6))

        # Scrollable Nav Buttons in the middle
        self.nav_scroll = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        self.nav_scroll.pack(side="top", fill="both", expand=True, padx=8, pady=0)
        self.nav_scroll.grid_columnconfigure(0, weight=1)

        self._nav_row_counter = 0
        self._rebuild_nav_buttons()
        if self.is_sidebar_collapsed:
            self._apply_sidebar_dock_state()

        # ================= 2. Main Right Container =================
        self.right_container = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.right_container.grid(row=0, column=1, sticky="nsew")
        self.right_container.grid_rowconfigure(1, weight=1)
        self.right_container.grid_columnconfigure(0, weight=1)

        # Top Header Bar
        self.top_header = TopHeader(
            self.right_container,
            title="Operational Dashboard",
            subtitle="Clinical KPIs & Quality Safeguards",
            api_client=self.api_client,
            on_toggle_theme=self._on_accessibility_change,
            on_toggle_sidebar=self.toggle_sidebar,
            on_search=self._handle_global_search,
            on_logout=self._handle_logout,
            on_open_settings=lambda: self.navigate("settings") if self.is_route_allowed("settings") else None,
        )
        self.top_header.grid(row=0, column=0, sticky="ew")

        # View Area
        self.view_container = ctk.CTkFrame(self.right_container, fg_color="transparent")
        self.view_container.grid(row=1, column=0, sticky="nsew")
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)

    def _toggle_theme_from_sidebar(self):
        accessibility_manager.toggle_mode()
        self._sync_theme_controls()

    def _sync_theme_controls(self):
        is_dark = accessibility_manager.is_dark()
        if hasattr(self, "btn_sb_theme"):
            self.btn_sb_theme.configure(text=("☀" if is_dark else "🌙") if self.is_sidebar_collapsed else ("☀️ Light" if is_dark else "🌙 Dark"))
        if hasattr(self.top_header, "btn_theme"):
            self.top_header.btn_theme.configure(text="☀️" if is_dark else "🌙")

    def _rebuild_nav_buttons(self):
        for widget in self.nav_scroll.winfo_children():
            widget.destroy()
        self.nav_buttons.clear()
        self.section_headers.clear()
        self._nav_tooltips.clear()
        self._nav_meta.clear()
        self._active_nav_key = None
        self._nav_row_counter = 0

        accent = accessibility_manager.get_accent_color()
        last_group = None
        for key, icon, label, _, _ in self.nav_items:
            grp = self.ROUTE_GROUPS.get(key, "WORKSPACE")
            if grp != last_group:
                last_group = grp
                hdr = ctk.CTkLabel(
                    self.nav_scroll,
                    text=grp,
                    font=accessibility_manager.get_font(9, weight="bold"),
                    text_color=Theme.TEXT_LIGHT,
                    anchor="w"
                )
                hdr.grid(row=self._nav_row_counter, column=0, sticky="ew", padx=10, pady=(10, 3))
                if self.is_sidebar_collapsed:
                    hdr.grid_remove()
                self.section_headers.append(hdr)
                self._nav_row_counter += 1

            is_active = (key == self.current_view_key)
            lucide_img = get_lucide_icon(
                key,
                "#FFFFFF" if is_active else "#64748B",
                "#FFFFFF" if is_active else "#94A3B8",
                size=16,
            )
            btn_text = "" if (self.is_sidebar_collapsed and lucide_img) else (icon if self.is_sidebar_collapsed else f"  {label}" if lucide_img else f"  {icon}   {label}")
            btn_anchor = "center" if self.is_sidebar_collapsed else "w"
            btn_font = accessibility_manager.get_font(12, weight="bold" if is_active else "normal")
            btn = ctk.CTkButton(
                self.nav_scroll,
                text=btn_text,
                image=lucide_img,
                compound="center" if self.is_sidebar_collapsed else "left",
                height=36,
                corner_radius=8,
                anchor=btn_anchor,
                fg_color=accent if is_active else "transparent",
                text_color="#FFFFFF" if is_active else Theme.TEXT_NAV_INACTIVE,
                hover_color=Theme.PRIMARY_HOVER if is_active else Theme.SECONDARY_HOVER,
                font=btn_font,
                cursor="hand2",
                command=lambda k=key: self.navigate(k)
            )
            btn.grid(row=self._nav_row_counter, column=0, sticky="ew", pady=1, padx=2 if self.is_sidebar_collapsed else 4)
            tip = Tooltip(btn, label, enabled_fn=lambda: self.is_sidebar_collapsed)
            self._nav_tooltips.append(tip)
            self.nav_buttons[key] = btn
            self._nav_meta[key] = (icon, label)
            self._nav_row_counter += 1

    def _apply_sidebar_mode_in_place(self):
        """Collapse/expand existing sidebar buttons & section headers in-place without destroying widgets."""
        for hdr in self.section_headers:
            try:
                if self.is_sidebar_collapsed:
                    hdr.grid_remove()
                else:
                    hdr.grid()
            except Exception:
                pass

        for key, btn in self.nav_buttons.items():
            icon, label = self._nav_meta.get(key, ("•", key))
            has_img = btn.cget("image") is not None
            btn_text = "" if (self.is_sidebar_collapsed and has_img) else (icon if self.is_sidebar_collapsed else f"  {label}" if has_img else f"  {icon}   {label}")
            btn.configure(
                text=btn_text,
                compound="center" if self.is_sidebar_collapsed else "left",
                anchor="center" if self.is_sidebar_collapsed else "w",
            )
            btn.grid_configure(padx=2 if self.is_sidebar_collapsed else 4)

    def _update_nav_highlights(self, force_all: bool = False):
        """Update active sidebar button highlight in O(1) (only previous & current buttons unless force_all)."""
        accent = accessibility_manager.get_accent_color()
        target_keys = list(self.nav_buttons.keys()) if force_all else [
            k for k in {self._active_nav_key, self.current_view_key} if k in self.nav_buttons
        ]
        for k in target_keys:
            btn = self.nav_buttons[k]
            is_act = (k == self.current_view_key)
            img = get_lucide_icon(
                k,
                "#FFFFFF" if is_act else "#64748B",
                "#FFFFFF" if is_act else "#94A3B8",
                size=16,
            )
            if is_act:
                btn.configure(
                    fg_color=accent,
                    hover_color=Theme.PRIMARY_HOVER,
                    text_color="#FFFFFF" if accent != "#FACC15" else "#000000",
                    image=img,
                    font=accessibility_manager.get_font(12, weight="bold"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=Theme.SECONDARY_HOVER,
                    text_color=Theme.TEXT_NAV_INACTIVE,
                    image=img,
                    font=accessibility_manager.get_font(12, weight="normal"),
                )
        self._active_nav_key = self.current_view_key

    def _configure_quick_actions(self, role: str):
        qa: Dict[str, Any] = {}
        if role == "super_admin":
            qa = {
                "🏥 Register Pharmacy": lambda: self.navigate("pharmacies"),
                "👤 Manage Users": lambda: self.navigate("users"),
                "🎫 Review Licenses": lambda: self.navigate("licenses"),
                "📈 Platform Reports": lambda: self.navigate("reports"),
            }
        elif role in ("owner", "admin"):
            qa = {
                "🧾 Create Counter Bill": lambda: self.navigate("sales"),
                "💊 Add Medicine": lambda: self.navigate("medicines", open_add=True),
                "🏢 Add Supplier": lambda: self.navigate("suppliers", open_add=True),
                "👥 Add Customer": lambda: self.navigate("customers", open_add=True),
                "🚚 Home Deliveries": lambda: self.navigate("deliveries"),
                "📈 View Financial Reports": lambda: self.navigate("reports"),
            }
        elif role == "pharmacist":
            qa = {
                "📋 Review Prescriptions": lambda: self.navigate("prescriptions"),
                "💊 Search Formulary": lambda: self.navigate("medicines"),
                "🧾 Counter Dispensing": lambda: self.navigate("sales"),
                "👥 Patient Records": lambda: self.navigate("customers"),
            }
        elif role == "inventory_manager":
            qa = {
                "📦 Receive Batch Stock": lambda: self.navigate("inventory", open_add=True),
                "🛒 Purchase Orders": lambda: self.navigate("purchases"),
                "🏢 View Suppliers": lambda: self.navigate("suppliers"),
                "📈 Stock Valuation": lambda: self.navigate("stock_reports"),
            }
        elif role == "cashier":
            qa = {
                "💳 Open POS Register": lambda: self.navigate("billing"),
                "📑 Recent Invoices": lambda: self.navigate("transactions"),
                "👥 Lookup Customer": lambda: self.navigate("customers"),
            }
        elif role == "customer":
            qa = {
                "📋 My Prescriptions": lambda: self.navigate("my_prescriptions"),
                "🛍️ My Orders & Bills": lambda: self.navigate("my_orders"),
                "🪪 Update My Profile": lambda: self.navigate("my_profile"),
            }
        elif role == "delivery_personnel":
            qa = {
                "🚚 Out for Delivery": lambda: self.navigate("deliveries_out"),
                "✅ Completed Deliveries": lambda: self.navigate("deliveries_completed"),
                "📈 Delivery Reports": lambda: self.navigate("delivery_reports"),
            }
        self.top_header.set_quick_actions(qa)

    def _on_login_success(self, user_data: Dict[str, Any]):
        self._clear_view_cache()
        self.current_user = user_data
        self.api_client.current_user = user_data
        role = str(user_data.get("role", "owner")).lower()
        self.nav_items = list(self.ROLE_NAV_CONFIGS.get(role, self.ROLE_NAV_CONFIGS["owner"]))

        # Restore sidebar
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        new_width = 68 if self.is_sidebar_collapsed else 240
        self.grid_columnconfigure(0, weight=0, minsize=new_width)

        # Update top header + sidebar user footer
        self.top_header.set_user_visible(True)
        avatar = self.ROLE_ICONS.get(role, "🧑‍⚕️")
        name = user_data.get("full_name") or user_data.get("username", "Stakeholder")
        role_label = role.replace("_", " ").title()
        pharmacy_name = user_data.get("pharmacy_name") or ("Global Platform" if role == "super_admin" else "")
        self.top_header.set_user_info(name, role_label, avatar, pharmacy_name=pharmacy_name)

        self.lbl_sb_user.configure(text=name)
        self.lbl_sb_role.configure(text=f"{role_label}" if not pharmacy_name else f"{role_label} • {pharmacy_name}")
        self._sync_theme_controls()
        self._configure_quick_actions(role)
        self._rebuild_nav_buttons()

        # Navigate to first panel
        first_key = self.nav_items[0][0]
        self.navigate(first_key)
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            run_in_background(
                lambda: self.top_header.refresh_notifications(),
                on_success=lambda _r: None,
                widget=self,
            )

        if user_data.get("must_change_password"):
            self.after(150, self._prompt_forced_password_rotation)

    def _prompt_forced_password_rotation(self):
        from app.ui.users.users_view import ForceChangePasswordModal
        ForceChangePasswordModal(
            self,
            self.api_client,
            mandatory=True,
            on_changed=lambda u: setattr(self, "current_user", u),
        )

    def _clear_view_cache(self):
        for w in list(self._view_cache.values()):
            try:
                if w.winfo_exists():
                    w.destroy()
            except Exception:
                pass
        self._view_cache.clear()
        if self.current_view_widget is not None:
            try:
                if self.current_view_widget.winfo_exists():
                    self.current_view_widget.destroy()
            except Exception:
                pass
            self.current_view_widget = None

    def _handle_logout(self):
        try:
            if getattr(self.api_client, "auth_token", None):
                self.api_client.logout()
        except Exception:
            pass
        self.current_user = None
        self.nav_items = []
        self.api_client.current_user = None
        self.api_client.set_auth_token(None)
        self.sidebar.grid_remove()
        self.grid_columnconfigure(0, weight=0, minsize=0)
        self.top_header.set_title("Sign In", "Multi-Stakeholder Healthcare Workspace")
        self.top_header.set_user_visible(False)

        self._clear_view_cache()

        self.current_view_widget = LoginView(
            self.view_container,
            self.api_client,
            on_login_success=self._on_login_success
        )
        self.current_view_widget.grid(row=0, column=0, sticky="nsew")

    def _apply_sidebar_dock_state(self):
        new_width = 68 if self.is_sidebar_collapsed else 240
        self.grid_columnconfigure(0, weight=0, minsize=new_width)
        self.sidebar.configure(width=new_width)

        if self.is_sidebar_collapsed:
            self.logo_titles.pack_forget()
            self.logo_badge.pack_configure(padx=0)
            self.logo_row.pack_configure(anchor="center")
            self.brand_frame.pack_configure(padx=4)
            self.sb_profile_row.pack_forget()
            self.btn_sb_logout.pack_forget()
            self.btn_sb_theme.pack_configure(padx=0)
            self.bot_frame.pack_configure(padx=6, pady=8)
            self.lbl_sidebar_db.pack_forget()
            self.lbl_sidebar_status.pack_configure(anchor="center", padx=0, pady=4)
        else:
            self.brand_frame.pack_configure(padx=14)
            self.logo_row.pack_configure(anchor="w")
            self.logo_badge.pack_configure(padx=(0, 10))
            self.logo_titles.pack(side="left")
            self.bot_frame.pack_configure(padx=12, pady=12)
            self.sb_profile_row.pack(fill="x", padx=10, pady=(8, 4), before=self.sb_controls_row)
            self.btn_sb_theme.pack_configure(padx=(0, 4))
            self.btn_sb_logout.pack(side="right")
            self.lbl_sidebar_status.pack_configure(anchor="w", padx=10, pady=(2, 0))
            self.lbl_sidebar_db.pack(anchor="w", padx=10, pady=(0, 6))

    def toggle_sidebar(self, force_state: Optional[bool] = None, *, persist: bool = True):
        target = (not self.is_sidebar_collapsed) if force_state is None else force_state
        if target == self.is_sidebar_collapsed and force_state is not None:
            return
        self.is_sidebar_collapsed = target
        if persist and not self._auto_collapsed:
            accessibility_manager.set_sidebar_collapsed(target)

        new_width = 68 if self.is_sidebar_collapsed else 240
        self._apply_sidebar_dock_state()

        self._sync_theme_controls()
        self._update_sidebar_health_display()
        self._apply_sidebar_mode_in_place()

        if hasattr(self.top_header, "update_sidebar_button"):
            self.top_header.update_sidebar_button(self.is_sidebar_collapsed)

        if hasattr(self.current_view_widget, "on_viewport_resize"):
            try:
                cur_w = self.winfo_width() or 1240
                self.current_view_widget.on_viewport_resize(cur_w - new_width)
            except Exception:
                pass

    def _on_window_resize(self, event):
        if event.widget is not self or not self.current_user:
            return
        try:
            if self.state() == "iconic":
                return
        except Exception:
            pass
        w = int(getattr(event, "width", 0) or 0)
        if w <= 100 or abs(w - self._last_resize_w) < 6:
            return
        if self._resize_after_id:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
        self._resize_after_id = self.after(40, lambda width=w: self._apply_responsive_shell(width))

    def _apply_responsive_shell(self, width: int):
        self._resize_after_id = None
        if width <= 100:
            return
        self._last_resize_w = width
        if width < 1040 and not self.is_sidebar_collapsed:
            self._auto_collapsed = True
            self.toggle_sidebar(force_state=True, persist=False)
        elif width >= 1180 and self._auto_collapsed and self.is_sidebar_collapsed:
            self._auto_collapsed = False
            self.toggle_sidebar(force_state=False, persist=False)
        if hasattr(self.current_view_widget, "on_viewport_resize"):
            try:
                self.current_view_widget.on_viewport_resize(width - (68 if self.is_sidebar_collapsed else 240))
            except Exception:
                pass

    def _bind_keyboard_shortcuts(self):
        # Single universal dispatcher avoids redundant per-keystroke bind_all overhead
        self.bind_all("<KeyPress>", self._on_global_key_press)

    def _navigate_by_slot(self, slot: str):
        idx = 9 if slot == "0" else (int(slot) - 1)
        if 0 <= idx < len(self.nav_items):
            self.navigate(self.nav_items[idx][0])

    def _is_entry_focused(self) -> bool:
        try:
            focused = self.focus_get()
            if not focused:
                return False
            cls = focused.winfo_class().lower()
            return "entry" in cls or "text" in cls
        except Exception:
            return False

    def _on_global_key_press(self, event):
        keysym = event.keysym
        is_ctrl = bool(event.state & 4)
        is_entry = self._is_entry_focused()

        # Handle global hotkeys that ignore text focus:
        if is_ctrl:
            k = keysym.lower()
            if k == 'b':
                self.toggle_sidebar()
                return "break"
            elif k == 'f':
                self.focus_search()
                return "break"
            elif k == 'r':
                self.refresh_active_view()
                return "break"
            elif k == 'n':
                self.trigger_new_record()
                return "break"
            elif k == 'h':
                self.show_shortcuts_modal()
                return "break"
            elif k == 'u':
                self.navigate("users")
                return "break"
            elif k in "1234567890":
                self._navigate_by_slot(k)
                return "break"

        # Keypad numbers with Ctrl
        if is_ctrl and keysym.startswith("KP_"):
            kp_digit = keysym.replace("KP_", "")
            if kp_digit in "1234567890":
                self._navigate_by_slot(kp_digit)
                return "break"

        if keysym == "F1":
            self.show_shortcuts_modal()
            return "break"
        elif keysym == "F5":
            self.refresh_active_view()
            return "break"
        elif keysym == "Escape":
            self._handle_escape()
            return "break"
        elif keysym == "Up" and not is_entry:
            self._navigate_sidebar_arrow(-1)
            return "break"
        elif keysym == "Down" and not is_entry:
            self._navigate_sidebar_arrow(1)
            return "break"

    def focus_search(self):
        if hasattr(self, "top_header") and hasattr(self.top_header, "search_entry"):
            self.top_header.search_entry.focus_set()
            try:
                self.top_header.search_entry.select_range(0, "end")
            except Exception:
                pass

    def refresh_active_view(self, widget=None):
        target = widget or self.current_view_widget
        if not target:
            return
        for method_name in (
            "load_data",
            "_load_data",
            "refresh_dashboard",
            "load_batches",
            "load_medicines",
            "load_suppliers",
            "load_customers",
            "load_users",
            "_fetch_data",
            "_load_dashboard",
        ):
            fn = getattr(target, method_name, None)
            if callable(fn):
                fn()
                return

    def trigger_new_record(self):
        if not self.current_view_widget:
            return
        if hasattr(self.current_view_widget, "_open_add_modal"):
            self.current_view_widget._open_add_modal()
        elif hasattr(self.current_view_widget, "_open_receive_modal"):
            self.current_view_widget._open_receive_modal()
        elif hasattr(self.current_view_widget, "_open_new_bill_modal"):
            self.current_view_widget._open_new_bill_modal()
        elif self.current_view_key == "dashboard":
            self.navigate("medicines")
            if hasattr(self.current_view_widget, "_open_add_modal"):
                self.current_view_widget._open_add_modal()

    def show_shortcuts_modal(self):
        from app.ui.components.dialogs import ShortcutsModal
        ShortcutsModal(self)

    def _handle_escape(self):
        try:
            focused = self.focus_get()
            if focused:
                self.focus_set()
        except Exception:
            pass

    def _navigate_sidebar_arrow(self, direction: int):
        keys = [item[0] for item in self.nav_items]
        try:
            curr_idx = keys.index(self.current_view_key)
        except ValueError:
            curr_idx = 0
        new_idx = (curr_idx + direction) % len(keys)
        self.navigate(keys[new_idx])

    def _handle_global_search(self, query: str):
        if hasattr(self.current_view_widget, "search_entry"):
            self.current_view_widget.search_entry.delete(0, "end")
            self.current_view_widget.search_entry.insert(0, query)
            if hasattr(self.current_view_widget, "_apply_filters"):
                self.current_view_widget._apply_filters()
            elif hasattr(self.current_view_widget, "_on_search"):
                self.current_view_widget._on_search()
        elif self.is_route_allowed("medicines"):
            self.navigate("medicines")
            if hasattr(self.current_view_widget, "search_entry"):
                self.current_view_widget.search_entry.delete(0, "end")
                self.current_view_widget.search_entry.insert(0, query)
                if hasattr(self.current_view_widget, "_apply_filters"):
                    self.current_view_widget._apply_filters()
                elif hasattr(self.current_view_widget, "_on_search"):
                    self.current_view_widget._on_search()

    def is_route_allowed(self, key: str) -> bool:
        """Verify current logged-in stakeholder is permitted to open a sidebar route."""
        if not self.current_user:
            return False
        allowed_keys = {item[0] for item in getattr(self, "nav_items", [])}
        return key in allowed_keys

    def navigate(self, key: str, open_add: bool = False) -> bool:
        if self.current_user and not self.is_route_allowed(key):
            return False

        self.current_view_key = key
        role = str((self.current_user or {}).get("role", "owner")).lower()

        # Update TopHeader Breadcrumb + Title
        role_label = role.replace("_", " ").title()
        item_meta = next((item for item in self.nav_items if item[0] == key), None)
        if item_meta:
            _, _, _, title, subtitle = item_meta
            self.top_header.set_title(title, subtitle, role_label=role_label)

        # Highlight active sidebar button cleanly in-place
        self._update_nav_highlights()

        # Hide cached previous view cleanly instead of destroying; destroy non-cached views (Login/ErrorBoundary)
        prev = self.current_view_widget
        cache_key, tab_name = self._resolve_cache_target(key, role)

        cached = self._view_cache.get(cache_key)
        is_cached_reuse = False
        if cached is not None:
            try:
                is_cached_reuse = bool(cached.winfo_exists())
            except Exception:
                is_cached_reuse = False
            if not is_cached_reuse:
                self._view_cache.pop(cache_key, None)

        try:
            if is_cached_reuse:
                widget = cached
                if getattr(widget, "_theme_dirty", False):
                    widget._theme_dirty = False
                    self._refresh_charts_recursive(widget)
                if tab_name and hasattr(widget, "tabview"):
                    try:
                        widget.tabview.set(tab_name)
                    except Exception:
                        pass
                if cache_key == "__delivery__" and tab_name and hasattr(widget, "set_section"):
                    widget.set_section(tab_name)
            else:
                widget = self._instantiate_view(key, role)
                self._view_cache[cache_key] = widget

            if prev is not None and prev is not widget:
                if prev in self._view_cache.values():
                    prev.grid_remove()
                else:
                    prev.destroy()

            self.current_view_widget = widget
            self.current_view_widget.grid(row=0, column=0, sticky="nsew")
            if hasattr(self.current_view_widget, "on_viewport_resize"):
                try:
                    w = self.winfo_width() or 1240
                    self.current_view_widget.on_viewport_resize(w - (68 if self.is_sidebar_collapsed else 240))
                except Exception:
                    pass
            if open_add:
                self.after(120, self.trigger_new_record)
            return True
        except Exception as exc:
            logging.getLogger("pharmacy.ui").exception("Error navigating to module '%s': %s", key, exc)
            if prev is not None and prev not in self._view_cache.values():
                try:
                    prev.destroy()
                except Exception:
                    pass
            elif prev is not None:
                prev.grid_remove()
            home_key = self.nav_items[0][0] if self.nav_items else "dashboard"
            self.current_view_widget = ErrorBoundaryCard(
                self.view_container,
                module_name=key,
                error_message=str(exc),
                traceback_text=traceback.format_exc(),
                on_retry=lambda k=key: self.navigate(k),
                on_home=(lambda h=home_key: self.navigate(h)) if key != home_key else None,
            )
            self.current_view_widget.grid(row=0, column=0, sticky="nsew")
            return False

    def _resolve_cache_target(self, key: str, role: str) -> tuple[str, Optional[str]]:
        if key == "super_admin" or (role == "super_admin" and key in ("reports",)):
            return "__super_admin__", "System Analytics & Overview"
        if key == "pharmacies":
            return "__super_admin__", "Registered Pharmacies"
        if key == "licenses":
            return "__super_admin__", "Licenses & Subscriptions"
        if key == "audit_logs":
            return "__super_admin__", "System-Wide Audit Logs"
        if key == "settings" and role == "super_admin":
            return "__super_admin__", "Global System Settings"
        if key in ("cashier", "billing"):
            return "__cashier__", "Point of Sale Register"
        if key == "transactions":
            return "__cashier__", "My Transaction History"
        if key == "customer":
            return "__customer__", "Dashboard & Catalog"
        if key == "my_profile":
            return "__customer__", "My Profile"
        if key == "my_prescriptions":
            return "__customer__", "My Prescriptions"
        if key == "my_orders":
            return "__customer__", "My Orders & Invoices"
        delivery_section_map = {
            "delivery_personnel": "dashboard",
            "deliveries": "dashboard",
            "deliveries_all": "all",
            "deliveries_pending": "pending",
            "deliveries_assigned": "assigned",
            "deliveries_out": "out_for_delivery",
            "deliveries_completed": "completed",
            "deliveries_failed": "failed",
            "deliveries_personnel": "personnel",
            "delivery_reports": "reports",
        }
        if key in delivery_section_map:
            return "__delivery__", delivery_section_map[key]
        return key, None

    def _instantiate_view(self, key: str, role: str) -> ctk.CTkFrame:
        if key == "super_admin":
            return SuperAdminView(self.view_container, self.api_client, initial_tab="System Analytics & Overview", on_navigate=self.navigate)
        elif key == "pharmacies":
            return SuperAdminView(self.view_container, self.api_client, initial_tab="Registered Pharmacies", on_navigate=self.navigate)
        elif key == "licenses":
            return SuperAdminView(self.view_container, self.api_client, initial_tab="Licenses & Subscriptions", on_navigate=self.navigate)
        elif key == "audit_logs":
            return SuperAdminView(self.view_container, self.api_client, initial_tab="System-Wide Audit Logs", on_navigate=self.navigate)
        elif key == "owner":
            return OwnerView(self.view_container, self.api_client, on_navigate=self.navigate)
        elif key == "pharmacist":
            return PharmacistView(self.view_container, self.api_client, on_navigate=self.navigate)
        elif key in ("cashier", "billing"):
            return CashierView(self.view_container, self.api_client, initial_tab="Point of Sale Register")
        elif key == "transactions":
            return CashierView(self.view_container, self.api_client, initial_tab="My Transaction History")
        elif key == "inventory_manager":
            return InventoryManagerView(self.view_container, self.api_client, on_navigate=self.navigate)
        elif key == "supplier":
            return SupplierPortalView(self.view_container, self.api_client)
        elif key in (
            "delivery_personnel",
            "deliveries",
            "deliveries_all",
            "deliveries_pending",
            "deliveries_assigned",
            "deliveries_out",
            "deliveries_completed",
            "deliveries_failed",
            "deliveries_personnel",
            "delivery_reports",
        ):
            _, sec = self._resolve_cache_target(key, role)
            return DeliveryView(self.view_container, self.api_client, initial_section=sec or "dashboard")
        elif key == "customer":
            return CustomerPortalView(self.view_container, self.api_client, initial_tab="Dashboard & Catalog")
        elif key == "my_profile":
            return CustomerPortalView(self.view_container, self.api_client, initial_tab="My Profile")
        elif key == "my_prescriptions":
            return CustomerPortalView(self.view_container, self.api_client, initial_tab="My Prescriptions")
        elif key == "my_orders":
            return CustomerPortalView(self.view_container, self.api_client, initial_tab="My Orders & Invoices")
        elif key == "dashboard":
            return DashboardView(self.view_container, self.api_client, on_navigate=self.navigate)
        elif key == "medicines":
            return MedicineView(self.view_container, self.api_client, read_only=(role in ("cashier", "customer")))
        elif key == "categories":
            return CategoryView(self.view_container, self.api_client)
        elif key == "inventory":
            return InventoryView(self.view_container, self.api_client)
        elif key == "settings":
            if role == "super_admin":
                return SuperAdminView(self.view_container, self.api_client, initial_tab="Global System Settings", on_navigate=self.navigate)
            return SettingsView(self.view_container, api_client=self.api_client, on_theme_change=self._on_accessibility_change)
        elif key == "sales":
            return BillingView(self.view_container, self.api_client)
        elif key == "purchases":
            return PurchaseView(self.view_container, self.api_client)
        elif key == "suppliers":
            return SupplierView(self.view_container, self.api_client)
        elif key == "customers":
            return CustomerView(self.view_container, self.api_client)
        elif key == "prescriptions":
            return PrescriptionView(self.view_container, self.api_client)
        elif key == "reports":
            if role == "super_admin":
                return SuperAdminView(self.view_container, self.api_client, initial_tab="System Analytics & Overview", on_navigate=self.navigate)
            return ReportsView(self.view_container, self.api_client)
        elif key == "stock_reports":
            return ReportsView(self.view_container, self.api_client, valuation_only=True)
        elif key == "tqm":
            return TQMView(self.view_container, self.api_client)
        elif key == "policies":
            return PolicyView(self.view_container, self.api_client)
        elif key == "users":
            return UsersView(self.view_container, self.api_client)
        raise ValueError(f"Unknown navigation route: {key}")

    def _start_connection_monitor(self):
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return

        def _loop():
            consecutive_offline = 0
            while self._monitor_running:
                try:
                    health = self.api_client.get_health()
                    if not isinstance(health, dict):
                        health = {}
                    is_api_up = health.get("api_service") == "running"
                    if not is_api_up:
                        consecutive_offline += 1
                        self._ensure_backend_process()
                    else:
                        consecutive_offline = 0

                    alerts_list = []
                    cur_role = str((self.current_user or {}).get("role", "")).lower()
                    cur_perms = set((self.current_user or {}).get("permissions", []) or [])
                    can_poll_metrics = (
                        bool(self.current_user)
                        and bool(getattr(self.api_client, "auth_token", None))
                        and ("dashboard:view" in cur_perms or cur_role in ("owner", "admin", "pharmacist", "inventory_manager"))
                    )
                    if can_poll_metrics:
                        try:
                            metrics = self.api_client.get_dashboard_metrics()
                            low_stock = metrics.get("low_stock_medicines", 0)
                            exp_soon = metrics.get("expiring_soon_batches", 0)
                            if low_stock > 0:
                                alerts_list.append({
                                    "title": "Low Stock Notice",
                                    "badge": "REORDER",
                                    "variant": "danger",
                                    "message": f"{low_stock} pharmaceutical items have fallen below minimum reorder thresholds."
                                })
                            if exp_soon > 0:
                                alerts_list.append({
                                    "title": "Near Expiry Batches",
                                    "badge": "EXPIRING",
                                    "variant": "warning",
                                    "message": f"{exp_soon} batches will expire within the next 30 days."
                                })
                        except Exception as metric_exc:
                            logging.getLogger("pharmacy.ui.monitor").debug("Alert metric poll skipped: %s", metric_exc)
                            alerts_list = []

                    if not self._monitor_running:
                        break
                    dispatch_to_ui(self._render_health, health, alerts_list, widget=self)
                except Exception as exc:
                    logging.getLogger("pharmacy.ui.monitor").warning("Health poll error: %s", exc)
                    consecutive_offline += 1
                    self._ensure_backend_process()
                    if not self._monitor_running:
                        break
                    dispatch_to_ui(self._render_health, {}, [], widget=self)

                poll_delay = 3 if consecutive_offline > 0 else 10
                time.sleep(poll_delay)

        threading.Thread(target=_loop, daemon=True).start()

    def _ensure_backend_process(self):
        """Self-healing watchdog: auto-spawns uvicorn if backend stops unexpectedly."""
        try:
            import subprocess
            import sys
            from pathlib import Path
            from app.core.config import settings

            if not hasattr(self, "_spawned_backend") or self._spawned_backend is None or self._spawned_backend.poll() is not None:
                project_root = Path(__file__).resolve().parent.parent.parent
                venv_py = project_root / ".venv" / "Scripts" / "python.exe"
                py_exec = str(venv_py) if venv_py.exists() else sys.executable
                cmd = [
                    py_exec,
                    "-m",
                    "uvicorn",
                    "app.main_api:app",
                    "--host",
                    str(settings.API_HOST),
                    "--port",
                    str(settings.API_PORT),
                ]
                self._spawned_backend = subprocess.Popen(
                    cmd,
                    cwd=str(project_root),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
        except Exception:
            pass

    def _render_health(self, health: dict, alerts: list):
        if not self.winfo_exists():
            return
        self._last_api_ok = health.get("api_service") == "running"
        self._last_db_ok = health.get("database", {}).get("database_connected", False)

        # Update TopHeader
        self.top_header.update_health_status(self._last_api_ok, self._last_db_ok)
        self.top_header.set_alerts(alerts)

        # Update Sidebar
        self._update_sidebar_health_display()

    def _update_sidebar_health_display(self):
        api_ok = getattr(self, "_last_api_ok", False)
        db_ok = getattr(self, "_last_db_ok", False)
        if not self.is_sidebar_collapsed:
            if api_ok and db_ok:
                self.lbl_sidebar_status.configure(text="● API & DB Online", text_color="#34D399")
            elif api_ok and not db_ok:
                self.lbl_sidebar_status.configure(text="● DB Degraded", text_color="#F87171")
            else:
                self.lbl_sidebar_status.configure(text="● Backend Offline", text_color="#EF4444")
        else:
            dot_color = "#34D399" if (api_ok and db_ok) else ("#F87171" if api_ok else "#EF4444")
            self.lbl_sidebar_status.configure(text="●", text_color=dot_color)

    def _refresh_charts_recursive(self, widget):
        """Re-theme live ChartCard widgets in-place without destroying the panel."""
        if widget is None:
            return
        try:
            if not widget.winfo_exists():
                return
        except Exception:
            return
        if hasattr(widget, "refresh_theme") and callable(widget.refresh_theme):
            try:
                widget.refresh_theme()
            except Exception:
                pass
            return
        for child in widget.winfo_children():
            self._refresh_charts_recursive(child)

    def _on_accessibility_change(self, event="theme"):
        if not self.winfo_exists():
            return
        self.configure(fg_color=Theme.BG_APP)
        self._sync_theme_controls()
        if event == "theme":
            # In-place theme sync: preserve cached panels & scroll state instead of destroying widgets
            if self.current_user:
                self._update_nav_highlights(force_all=True)
                self._update_sidebar_health_display()
            for w in self._view_cache.values():
                if w is not self.current_view_widget:
                    w._theme_dirty = True
            if self.current_view_widget is not None:
                self._refresh_charts_recursive(self.current_view_widget)
        self.update_idletasks()

    def destroy(self):
        self._monitor_running = False
        accessibility_manager.unsubscribe(self._on_accessibility_change)
        stop_async()
        self._clear_view_cache()
        rid = id(self)
        clear_icon_cache(rid)
        accessibility_manager.clear_root_fonts(rid)
        try:
            for aid in self.tk.call("after", "info"):
                self.after_cancel(aid)
        except Exception:
            pass
        if hasattr(self, "_spawned_backend") and self._spawned_backend:
            try:
                self._spawned_backend.terminate()
            except Exception:
                pass
        super().destroy()


if __name__ == "__main__":
    app = MainWindow()
    app.mainloop()
