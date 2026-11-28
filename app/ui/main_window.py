"""
MediCare Pharmacy Management System — Commercial Desktop Main Window.
Implements:
- Responsive desktop layout with collapsible left sidebar (240px <-> 68px)
- Pinned TopHeader bar with title, breadcrumbs, search, notification alerts bell, and theme switch
- Real-time connection monitoring with PostgreSQL 18
- Complete accessibility controls with global hotkeys (Ctrl+1..Ctrl+0, Ctrl+B, Ctrl+F, Esc)
- 11 domain modules with honest, transparent milestone indicators
"""
import threading
import time
from typing import Dict, Any, List, Optional
import customtkinter as ctk

from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import init_async, run_in_background, _gui_queue
from app.ui.components.header import TopHeader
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
        self.is_sidebar_collapsed = False

        # Default navigation specification
        self.nav_items = list(self.ROLE_NAV_CONFIGS["owner"])

        # Subscribe to accessibility updates
        accessibility_manager.subscribe(self._on_accessibility_change)

        # Initialize thread-safe async queue pump
        init_async(self)

        self._build_layout()
        self._bind_keyboard_shortcuts()
        self._start_connection_monitor()

        if self.current_user:
            self._on_login_success(self.current_user)
        else:
            self._handle_logout()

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

        # Brand Container
        self.brand_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.brand_frame.pack(fill="x", padx=14, pady=(16, 10))

        self.logo_row = ctk.CTkFrame(self.brand_frame, fg_color="transparent")
        self.logo_row.pack(anchor="w")

        # Teal logo badge
        self.logo_badge = ctk.CTkFrame(self.logo_row, fg_color=Theme.PRIMARY, width=36, height=36, corner_radius=8)
        self.logo_badge.pack(side="left", padx=(0, 10))
        self.logo_badge.pack_propagate(False)

        self.lbl_logo_icon = ctk.CTkLabel(
            self.logo_badge,
            text="🏥",
            font=accessibility_manager.get_font(18)
        )
        self.lbl_logo_icon.pack(expand=True)

        self.logo_titles = ctk.CTkFrame(self.logo_row, fg_color="transparent")
        self.logo_titles.pack(side="left")

        self.lbl_logo_text = ctk.CTkLabel(
            self.logo_titles,
            text="MediCare PMS",
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.TEXT_MAIN
        )
        self.lbl_logo_text.pack(anchor="w")

        self.lbl_logo_sub = ctk.CTkLabel(
            self.logo_titles,
            text="Clinical SaaS • TQM Q12",
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_logo_sub.pack(anchor="w")

        self.brand_sep = ctk.CTkFrame(self.sidebar, fg_color=Theme.BORDER, height=1)
        self.brand_sep.pack(fill="x", padx=14, pady=(8, 10))

        # Bottom Sidebar Connection Pill packed first at bottom so it never clips
        self.bot_frame = ctk.CTkFrame(self.sidebar, fg_color=Theme.BG_MUTED, corner_radius=10)
        self.bot_frame.pack(side="bottom", fill="x", padx=12, pady=12)

        self.lbl_sidebar_status = ctk.CTkLabel(
            self.bot_frame,
            text="⏳ Checking API...",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.SUCCESS_TEXT
        )
        self.lbl_sidebar_status.pack(anchor="w", padx=10, pady=(6, 1))

        self.lbl_sidebar_db = ctk.CTkLabel(
            self.bot_frame,
            text="PostgreSQL 18 • Port 5432",
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_sidebar_db.pack(anchor="w", padx=10, pady=(0, 6))

        # Scrollable Nav Buttons in the middle
        self.nav_scroll = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        self.nav_scroll.pack(side="top", fill="both", expand=True, padx=6, pady=0)
        self.nav_scroll.grid_columnconfigure(0, weight=1)

        self.nav_buttons = {}
        self.section_headers = []
        self._nav_row_counter = 0

        self._rebuild_nav_buttons()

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
            on_logout=self._handle_logout
        )
        self.top_header.grid(row=0, column=0, sticky="ew")

        # View Area
        self.view_container = ctk.CTkFrame(self.right_container, fg_color="transparent")
        self.view_container.grid(row=1, column=0, sticky="nsew")
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)

    def _rebuild_nav_buttons(self):
        for widget in self.nav_scroll.winfo_children():
            widget.destroy()
        self.nav_buttons.clear()
        self.section_headers.clear()
        self._nav_row_counter = 0

        accent = accessibility_manager.get_accent_color()
        for key, icon, label, _, _ in self.nav_items:
            btn_text = icon if self.is_sidebar_collapsed else f"  {icon}   {label}"
            btn_anchor = "center" if self.is_sidebar_collapsed else "w"
            btn_font = accessibility_manager.get_font(15 if self.is_sidebar_collapsed else 12)
            btn = ctk.CTkButton(
                self.nav_scroll,
                text=btn_text,
                height=38,
                corner_radius=10,
                anchor=btn_anchor,
                fg_color=accent if key == self.current_view_key else "transparent",
                text_color="#FFFFFF" if key == self.current_view_key else Theme.TEXT_MUTED,
                hover_color=Theme.SECONDARY_HOVER,
                font=btn_font,
                command=lambda k=key: self.navigate(k)
            )
            btn.grid(row=self._nav_row_counter, column=0, sticky="ew", pady=2, padx=2 if self.is_sidebar_collapsed else 4)
            self.nav_buttons[key] = btn
            self._nav_row_counter += 1

    def _on_login_success(self, user_data: Dict[str, Any]):
        self.current_user = user_data
        self.api_client.current_user = user_data
        role = str(user_data.get("role", "owner")).lower()
        self.nav_items = list(self.ROLE_NAV_CONFIGS.get(role, self.ROLE_NAV_CONFIGS["owner"]))

        # Restore sidebar
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        new_width = 68 if self.is_sidebar_collapsed else 240
        self.grid_columnconfigure(0, weight=0, minsize=new_width)

        # Update top header with full user identity + pharmacy scope
        self.top_header.set_user_visible(True)
        avatar = self.ROLE_ICONS.get(role, "🧑‍⚕️")
        name = user_data.get("full_name") or user_data.get("username", "Stakeholder")
        role_label = role.replace("_", " ").title()
        pharmacy_name = user_data.get("pharmacy_name") or ("Global Platform" if role == "super_admin" else "")
        self.top_header.set_user_info(name, role_label, avatar, pharmacy_name=pharmacy_name)

        self._rebuild_nav_buttons()

        # Navigate to first panel
        first_key = self.nav_items[0][0]
        self.navigate(first_key)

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
        self.top_header.set_title("MediCare Stakeholder Login", "Select or sign in with your stakeholder account")
        self.top_header.set_user_visible(False)

        if self.current_view_widget:
            self.current_view_widget.destroy()
            self.current_view_widget = None

        self.current_view_widget = LoginView(
            self.view_container,
            self.api_client,
            on_login_success=self._on_login_success
        )
        self.current_view_widget.grid(row=0, column=0, sticky="nsew")

    def toggle_sidebar(self):
        self.is_sidebar_collapsed = not self.is_sidebar_collapsed
        new_width = 68 if self.is_sidebar_collapsed else 240
        self.grid_columnconfigure(0, weight=0, minsize=new_width)
        self.sidebar.configure(width=new_width)

        if self.is_sidebar_collapsed:
            # 1. Collapse logo header to icon badge only, centered
            self.logo_titles.pack_forget()
            self.logo_badge.pack_configure(padx=0)
            self.logo_row.pack_configure(anchor="center")
            self.brand_frame.pack_configure(padx=4)

            # 2. Hide section headers cleanly (retaining grid positions)
            for hdr in self.section_headers:
                hdr.grid_remove()

            # 3. Collapse nav buttons to icon-only centered with prominent icon font
            for key, btn in self.nav_buttons.items():
                item = next((it for it in self.nav_items if it[0] == key), None)
                if item:
                    btn.configure(text=item[1], anchor="center", font=accessibility_manager.get_font(15))
                    btn.grid_configure(padx=2)

            # 4. Collapse bottom status pill to compact dot
            self.bot_frame.pack_configure(padx=6, pady=8)
            self.lbl_sidebar_db.pack_forget()
            self.lbl_sidebar_status.pack_configure(anchor="center", padx=0, pady=6)
            self.lbl_sidebar_status.configure(text="●", font=accessibility_manager.get_font(16))
        else:
            # 1. Expand logo header
            self.brand_frame.pack_configure(padx=14)
            self.logo_row.pack_configure(anchor="w")
            self.logo_badge.pack_configure(padx=(0, 10))
            self.logo_titles.pack(side="left")

            # 2. Restore all section headers in their exact original spots
            for hdr in self.section_headers:
                hdr.grid()

            # 3. Expand nav buttons to full icon + label
            for key, btn in self.nav_buttons.items():
                meta = next((it for it in self.nav_items if it[0] == key), None)
                if meta:
                    btn.configure(text=f"  {meta[1]}   {meta[2]}", anchor="w", font=accessibility_manager.get_font(12))
                    btn.grid_configure(padx=4)

            # 4. Expand bottom status pill to full text
            self.bot_frame.pack_configure(padx=12, pady=12)
            self.lbl_sidebar_status.pack_configure(anchor="w", padx=10, pady=(6, 1))
            self.lbl_sidebar_status.configure(font=accessibility_manager.get_font(11, weight="bold"))
            self.lbl_sidebar_db.pack(anchor="w", padx=10, pady=(0, 6))
            self._update_sidebar_health_display()

        # 5. Visual update on top header hamburger button
        if hasattr(self.top_header, "update_sidebar_button"):
            self.top_header.update_sidebar_button(self.is_sidebar_collapsed)

    def _bind_keyboard_shortcuts(self):
        # Universal dispatcher that handles all Ctrl keys, NumLock/CapsLock state, F-keys, and arrows
        self.bind_all("<Key>", self._on_global_key_press)

        # Redundant explicit bindings across root and all widgets for maximum responsiveness
        for pattern in [
            "<Control-b>", "<Control-B>", "<Control-Key-b>", "<Control-Key-B>",
        ]:
            self.bind_all(pattern, lambda e: (self.toggle_sidebar(), "break")[1])

        for pattern in ["<Control-f>", "<Control-F>", "<Control-Key-f>", "<Control-Key-F>"]:
            self.bind_all(pattern, lambda e: (self.focus_search(), "break")[1])

        for pattern in ["<Control-r>", "<Control-R>", "<Control-Key-r>", "<Control-Key-R>", "<F5>"]:
            self.bind_all(pattern, lambda e: (self.refresh_active_view(), "break")[1])

        for pattern in ["<Control-n>", "<Control-N>", "<Control-Key-n>", "<Control-Key-N>"]:
            self.bind_all(pattern, lambda e: (self.trigger_new_record(), "break")[1])

        for pattern in ["<F1>", "<Control-h>", "<Control-H>", "<Control-Key-h>", "<Control-Key-H>"]:
            self.bind_all(pattern, lambda e: (self.show_shortcuts_modal(), "break")[1])

        for pattern in ["<Control-u>", "<Control-U>", "<Control-Key-u>", "<Control-Key-U>"]:
            self.bind_all(pattern, lambda e: (self.navigate("users"), "break")[1])

        self.bind_all("<Escape>", lambda e: (self._handle_escape(), "break")[1])

        # Page jump hotkeys (Ctrl+1 .. Ctrl+0)
        for num in "1234567890":
            for pat in [f"<Control-Key-{num}>", f"<Control-{num}>", f"<Control-KP_{num}>"]:
                self.bind_all(pat, lambda e, n=num: (self._navigate_by_slot(n), "break")[1])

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

    def refresh_active_view(self):
        if not self.current_view_widget:
            return
        if hasattr(self.current_view_widget, "_load_data"):
            self.current_view_widget._load_data()
        elif hasattr(self.current_view_widget, "load_batches"):
            self.current_view_widget.load_batches()
        elif hasattr(self.current_view_widget, "_fetch_data"):
            self.current_view_widget._fetch_data()
        elif hasattr(self.current_view_widget, "_load_dashboard"):
            self.current_view_widget._load_dashboard()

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

        # Update TopHeader Title and Subtitle
        item_meta = next((item for item in self.nav_items if item[0] == key), None)
        if item_meta:
            _, _, _, title, subtitle = item_meta
            self.top_header.set_title(title, subtitle)

        # Highlight active sidebar button
        accent = accessibility_manager.get_accent_color()
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.configure(
                    fg_color=accent,
                    text_color="#FFFFFF" if accent != "#FACC15" else "#000000"
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=Theme.TEXT_MUTED
                )

        # Destroy old view
        if self.current_view_widget:
            self.current_view_widget.destroy()

        # Instantiate new view according to role + route key
        if key == "super_admin":
            self.current_view_widget = SuperAdminView(
                self.view_container,
                self.api_client,
                initial_tab="System Analytics & Overview"
            )
        elif key == "pharmacies":
            self.current_view_widget = SuperAdminView(
                self.view_container,
                self.api_client,
                initial_tab="Registered Pharmacies"
            )
        elif key == "licenses":
            self.current_view_widget = SuperAdminView(
                self.view_container,
                self.api_client,
                initial_tab="Licenses & Subscriptions"
            )
        elif key == "audit_logs":
            self.current_view_widget = SuperAdminView(
                self.view_container,
                self.api_client,
                initial_tab="System-Wide Audit Logs"
            )
        elif key == "owner":
            self.current_view_widget = OwnerView(
                self.view_container,
                self.api_client,
                on_navigate=self.navigate
            )
        elif key == "pharmacist":
            self.current_view_widget = PharmacistView(
                self.view_container,
                self.api_client
            )
        elif key == "cashier":
            self.current_view_widget = CashierView(
                self.view_container,
                self.api_client,
                initial_tab="Point of Sale Register"
            )
        elif key == "billing":
            self.current_view_widget = CashierView(
                self.view_container,
                self.api_client,
                initial_tab="Point of Sale Register"
            )
        elif key == "transactions":
            self.current_view_widget = CashierView(
                self.view_container,
                self.api_client,
                initial_tab="My Transaction History"
            )
        elif key == "inventory_manager":
            self.current_view_widget = InventoryManagerView(
                self.view_container,
                self.api_client
            )
        elif key == "supplier":
            self.current_view_widget = SupplierPortalView(
                self.view_container,
                self.api_client
            )
        elif key == "customer":
            self.current_view_widget = CustomerPortalView(
                self.view_container,
                self.api_client,
                initial_tab="Dashboard & Catalog"
            )
        elif key == "my_profile":
            self.current_view_widget = CustomerPortalView(
                self.view_container,
                self.api_client,
                initial_tab="My Profile"
            )
        elif key == "my_prescriptions":
            self.current_view_widget = CustomerPortalView(
                self.view_container,
                self.api_client,
                initial_tab="My Prescriptions"
            )
        elif key == "my_orders":
            self.current_view_widget = CustomerPortalView(
                self.view_container,
                self.api_client,
                initial_tab="My Orders & Invoices"
            )
        elif key == "dashboard":
            self.current_view_widget = DashboardView(
                self.view_container,
                self.api_client,
                on_navigate=self.navigate
            )
        elif key == "medicines":
            self.current_view_widget = MedicineView(
                self.view_container,
                self.api_client,
                read_only=(role in ("cashier", "customer"))
            )
        elif key == "categories":
            self.current_view_widget = CategoryView(
                self.view_container,
                self.api_client
            )
        elif key == "inventory":
            self.current_view_widget = InventoryView(
                self.view_container,
                self.api_client
            )
        elif key == "settings":
            if role == "super_admin":
                self.current_view_widget = SuperAdminView(
                    self.view_container,
                    self.api_client,
                    initial_tab="Global System Settings"
                )
            else:
                self.current_view_widget = SettingsView(
                    self.view_container,
                    api_client=self.api_client,
                    on_theme_change=self._on_accessibility_change
                )
        elif key == "sales":
            self.current_view_widget = BillingView(
                self.view_container,
                self.api_client
            )
        elif key == "purchases":
            self.current_view_widget = PurchaseView(
                self.view_container,
                self.api_client
            )
        elif key == "suppliers":
            self.current_view_widget = SupplierView(
                self.view_container,
                self.api_client
            )
        elif key == "customers":
            self.current_view_widget = CustomerView(
                self.view_container,
                self.api_client
            )
        elif key == "prescriptions":
            self.current_view_widget = PrescriptionView(
                self.view_container,
                self.api_client
            )
        elif key == "reports":
            if role == "super_admin":
                self.current_view_widget = SuperAdminView(
                    self.view_container,
                    self.api_client,
                    initial_tab="System Analytics & Overview"
                )
            else:
                self.current_view_widget = ReportsView(
                    self.view_container,
                    self.api_client
                )
        elif key == "stock_reports":
            self.current_view_widget = ReportsView(
                self.view_container,
                self.api_client,
                valuation_only=True
            )
        elif key == "tqm":
            self.current_view_widget = TQMView(
                self.view_container,
                self.api_client
            )
        elif key == "policies":
            self.current_view_widget = PolicyView(
                self.view_container,
                self.api_client
            )
        elif key == "users":
            self.current_view_widget = UsersView(
                self.view_container,
                self.api_client
            )

        self.current_view_widget.grid(row=0, column=0, sticky="nsew")
        if open_add:
            self.after(120, self.trigger_new_record)
        return True

    def _start_connection_monitor(self):
        def _loop():
            consecutive_offline = 0
            while self._monitor_running:
                try:
                    health = self.api_client.get_health()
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
                        except Exception:
                            alerts_list = []

                    if not self._monitor_running:
                        break
                    _gui_queue.put((self._render_health, (health, alerts_list), {}))
                except Exception:
                    consecutive_offline += 1
                    self._ensure_backend_process()
                    if not self._monitor_running:
                        break
                    _gui_queue.put((self._render_health, ({}, []), {}))

                # Fast 2s poll while offline/reconnecting, normal 10s poll when healthy
                poll_delay = 2 if consecutive_offline > 0 else 10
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

    def _on_accessibility_change(self, event="theme"):
        self.configure(fg_color=Theme.BG_APP)
        if event == "theme":
            self.navigate(self.current_view_key)
        else:
            self.update_idletasks()

    def destroy(self):
        self._monitor_running = False
        if hasattr(self, "_spawned_backend") and self._spawned_backend:
            try:
                self._spawned_backend.terminate()
            except Exception:
                pass
        super().destroy()


if __name__ == "__main__":
    app = MainWindow()
    app.mainloop()
