import os
import customtkinter as ctk
from typing import Dict, Any, List, Optional, Callable
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.billing.billing_view import CustomerReceiptModal
from app.ui.components import (
    StatCard,
    DataTable,
    PageHeader,
    SectionCard,
    StatusBadge,
    ResponsiveGrid,
    MobileNumberEntry,
)
from app.client.api_client import APIClient


class CustomerPortalView(ctk.CTkFrame):
    """
    Panel 6/7: Customer / Patient Portal.
    Strictly scoped to the authenticated customer and assigned pharmacy:
    Welcome summary, KPI strip (Rx, Purchases, Spend, Loyalty Points), Recent Purchases,
    Full Purchase History & PDF Invoice downloads, Prescription Tracking, Profile Editor,
    Assigned Pharmacy Catalog, and Pharmacy Support Inquiries.
    """
    def __init__(self, parent, api_client: APIClient, initial_tab: Optional[str] = None):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.initial_tab = initial_tab
        self._kpi_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()
        if self.initial_tab:
            try:
                self.tabview.set(self.initial_tab)
            except Exception:
                pass

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "MediCare Pharmacy")
        cust_name = user.get("full_name", "Patient")

        # 1. Welcome PageHeader
        self.page_header = PageHeader(
            self,
            title=f"Welcome back, {cust_name}",
            subtitle=f"Assigned Pharmacy: {pharm_name} • Prescriptions, digital invoices & loyalty rewards",
            primary_text="+ Upload Prescription",
            primary_command=self._open_upload_modal,
            on_refresh=self.load_data,
        )
        self.page_header.add_secondary_button("My Invoices", lambda: self.tabview.set("My Orders & Invoices"), width=102)
        self.btn_header_deliveries = self.page_header.add_secondary_button(
            "Deliveries & OTP",
            lambda: self.tabview.set("My Deliveries & OTP"),
            width=122,
        )
        self.btn_header_messages = self.page_header.add_secondary_button(
            "Messages",
            lambda: self.tabview.set("Contact Pharmacy"),
            width=98,
        )
        self.page_header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))

        # 2. 4 Personal KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=19, pady=(0, 8))

        self.card_rx = StatCard(self.kpi_frame, title="My Prescriptions", value="0", subtitle="Uploaded / verified", icon_name="clipboard", variant="info")
        self.card_orders = StatCard(self.kpi_frame, title="Total Purchases", value="0", subtitle="Completed pharmacy orders", icon_name="receipt", variant="primary")
        self.card_spend = StatCard(self.kpi_frame, title="Total Spend", value="₹0.00", subtitle="Cumulative invoices", icon_name="dollar", variant="navy")
        self.card_loyalty = StatCard(self.kpi_frame, title="Loyalty Points", value="0", subtitle="Active reward balance", icon_name="shield", variant="success")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_rx, self.card_orders, self.card_spend, self.card_loyalty],
            max_cols=4,
        )

        # 3. Tab Navigation
        self.tabview = ctk.CTkTabview(
            self,
            fg_color=Theme.BG_CARD,
            segmented_button_fg_color=Theme.BG_MUTED,
            segmented_button_selected_color=Theme.PRIMARY,
            segmented_button_selected_hover_color=Theme.PRIMARY_HOVER,
            segmented_button_unselected_color=Theme.BG_MUTED,
            segmented_button_unselected_hover_color=Theme.SECONDARY_HOVER,
            corner_radius=10,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 18))

        self.tab_overview = self.tabview.add("Dashboard & Catalog")
        self.tab_profile = self.tabview.add("My Profile")
        self.tab_prescriptions = self.tabview.add("My Prescriptions")
        self.tab_invoices = self.tabview.add("My Orders & Invoices")
        self.tab_deliveries = self.tabview.add("My Deliveries & OTP")
        self.tab_contact = self.tabview.add("Contact Pharmacy")

        self._build_overview_tab()
        self._build_profile_tab()
        self._build_prescriptions_tab()
        self._build_invoices_tab()
        self._build_deliveries_tab()
        self._build_contact_tab()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)

    def _build_overview_tab(self):
        tab = self.tab_overview
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        # Top split cards: Recent Purchases & Recent Prescriptions Status
        top_row = ctk.CTkFrame(tab, fg_color="transparent")
        top_row.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 8))
        top_row.grid_columnconfigure((0, 1), weight=1)

        self.sec_recent_orders = SectionCard(
            top_row,
            title="Recent Purchases",
            subtitle="Latest counter bills & receipts",
            action_text="All Invoices",
            action_command=lambda: self.tabview.set("My Orders & Invoices"),
        )
        self.sec_recent_orders.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.sec_rx_status = SectionCard(
            top_row,
            title="Prescription Status",
            subtitle="Pharmacist clinical review status",
            action_text="All Prescriptions",
            action_command=lambda: self.tabview.set("My Prescriptions"),
        )
        self.sec_rx_status.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        # Pharmacy Catalog Card
        cat_card = SectionCard(tab, title="Pharmacy Medicine Availability", subtitle="Live formulary availability at your registered pharmacy")
        cat_card.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        cat_card.body.grid_rowconfigure(1, weight=1)
        cat_card.body.grid_columnconfigure(0, weight=1)

        search_bar = ctk.CTkFrame(cat_card.body, fg_color="transparent")
        search_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.txt_catalog_search = ctk.CTkEntry(
            search_bar,
            placeholder_text="Search brand or generic ingredient (e.g. Paracetamol)...",
            height=34,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.txt_catalog_search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.txt_catalog_search.bind("<Return>", lambda _e: self.load_data())

        ctk.CTkButton(
            search_bar,
            text="Search Catalog",
            width=120,
            height=34,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self.load_data
        ).pack(side="right")

        cols = [
            {"key": "name", "title": "Medicine Trade Name", "weight": 3, "align": "w"},
            {"key": "generic_name", "title": "Active Ingredient", "weight": 2, "align": "w"},
            {"key": "category", "title": "Therapeutic Class", "weight": 2, "align": "w"},
            {"key": "price", "title": "Price (₹)", "weight": 1, "align": "e"},
            {"key": "rx_flag", "title": "Prescription", "weight": 2, "align": "center"},
            {"key": "stock_status", "title": "Availability", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_catalog = DataTable(cat_card.body, columns=cols)
        self.tbl_catalog.grid(row=1, column=0, sticky="nsew")

    def _build_profile_tab(self):
        tab = self.tab_profile
        box = SectionCard(tab, title="Personal Information & Loyalty", subtitle="Maintain your verified contact & delivery address")
        box.pack(fill="x", padx=20, pady=20)

        self.txt_prof_name = self._make_input(box.body, "Full Name", "")
        ctk.CTkLabel(box.body, text="Mobile Number (10 digits) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(6, 2))
        self.txt_prof_phone = MobileNumberEntry(
            box.body,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12),
            required=True,
            field_label="Mobile number",
        )
        self.txt_prof_phone.pack(fill="x", pady=(0, 4))
        self.txt_prof_email = self._make_input(box.body, "Email Address", "")
        self.txt_prof_addr = self._make_input(box.body, "Delivery / Residential Address", "")

        self.lbl_prof_meta = ctk.CTkLabel(box.body, text="Loyalty Points: 0", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.PRIMARY)
        self.lbl_prof_meta.pack(anchor="w", pady=(8, 4))

        self.lbl_prof_msg = ctk.CTkLabel(box.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_prof_msg.pack(anchor="w")
        self.txt_prof_phone.set_error_label(self.lbl_prof_msg)

        ctk.CTkButton(
            box.body,
            text="Save My Profile",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._save_profile
        ).pack(anchor="e", pady=(8, 4))

    def _build_prescriptions_tab(self):
        tab = self.tab_prescriptions
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "rx_number", "title": "Rx Reference", "weight": 2, "align": "w"},
            {"key": "doctor_name", "title": "Prescribing Doctor", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "notes", "title": "Medications & Dosage", "weight": 3, "align": "w"},
            {"key": "dispensing_notes", "title": "Pharmacist Feedback", "weight": 3, "align": "w"},
            {"key": "created_at", "title": "Uploaded Date", "weight": 2, "align": "center"},
        ]
        self.tbl_prescriptions = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search Rx reference or doctor...")
        self.tbl_prescriptions.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_invoices_tab(self):
        tab = self.tab_invoices
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 4))
        ctk.CTkLabel(toolbar, text="My Purchase History & Digital Invoices", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
        ctk.CTkButton(toolbar, text="💳 Repay Khata Credit", height=28, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(11, weight="bold"), command=self._open_khata_repay_modal).pack(side="right", padx=(8, 0))
        self.lbl_invoice_msg = ctk.CTkLabel(toolbar, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_invoice_msg.pack(side="right")

        cols = [
            {"key": "sale_date", "title": "Invoice Date", "weight": 2, "align": "center"},
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Total Paid (₹)", "weight": 1, "align": "e"},
            {"key": "payment_method", "title": "Tender", "weight": 1, "align": "center"},
            {"key": "payment_status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "items_count", "title": "Items", "weight": 1, "align": "center"},
        ]
        actions = [
            {"icon": "View Bill", "width": 74, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._view_invoice},
            {"icon": "Track Delivery", "width": 98, "fg_color": Theme.BG_MUTED, "text_color": Theme.TEXT_MAIN, "command": self._track_delivery},
            {"icon": "⭐ Rate Order", "width": 90, "fg_color": Theme.WARNING_BG, "text_color": Theme.WARNING_TEXT, "command": self._open_csat_modal},
            {"icon": "PDF", "width": 52, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": self._download_invoice_pdf},
        ]
        self.tbl_invoices = DataTable(tab, columns=cols, actions=actions, show_search=True, search_placeholder="Search invoice # or date...")
        self.tbl_invoices.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

    def _build_deliveries_tab(self):
        tab = self.tab_deliveries
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        info = ctk.CTkFrame(tab, fg_color=Theme.INFO_BG, corner_radius=8)
        info.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 6))
        self.lbl_dlv_channel_info = ctk.CTkLabel(
            info,
            text="Delivery Verification Security: Share your 4-digit OTP with the courier ONLY when your medicines are handed over.",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.INFO_TEXT,
            anchor="w",
        )
        self.lbl_dlv_channel_info.pack(side="left", padx=12, pady=8, fill="x", expand=True)
        ctk.CTkButton(
            info,
            text="Refresh OTP & Status",
            width=142,
            height=28,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self.load_data,
        ).pack(side="right", padx=10, pady=6)

        self.scroll_patient_deliveries = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        self.scroll_patient_deliveries.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.lbl_dlv_tab_status = ctk.CTkLabel(
            tab, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT, anchor="w"
        )
        self.lbl_dlv_tab_status.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 6))

    def _build_contact_tab(self):
        tab = self.tab_contact
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=4)
        tab.grid_columnconfigure(1, weight=6)
        self._is_sending_msg = False
        self._is_sending_followup = False
        self.patient_threads: List[Dict[str, Any]] = []
        self.selected_patient_thread: Optional[Dict[str, Any]] = None

        # Left Card: Compose & Send Message
        compose_card = SectionCard(
            tab,
            title="Message Your Pharmacy",
            subtitle="Ask a pharmacist about refills, dosing, side effects, or delivery",
        )
        compose_card.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)

        self.txt_contact_name = self._make_input(compose_card.body, "Your Name *", "")
        self.txt_contact_email = self._make_input(compose_card.body, "Email Address *", "")
        self.txt_contact_subj = self._make_input(compose_card.body, "Subject *", "Question about dosage / refill")

        ctk.CTkLabel(compose_card.body, text="Message *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(6, 2))
        self.txt_contact_msg = ctk.CTkTextbox(compose_card.body, height=110, font=accessibility_manager.get_font(12))
        self.txt_contact_msg.pack(fill="x", pady=(0, 8))

        self.lbl_contact_res = ctk.CTkLabel(compose_card.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT, wraplength=340, justify="left")
        self.lbl_contact_res.pack(anchor="w", pady=2)

        self.btn_send_message = ctk.CTkButton(
            compose_card.body,
            text="Send Message",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit_contact_ticket,
        )
        self.btn_send_message.pack(fill="x", pady=(6, 4))

        # Right Card: Message History & Pharmacy Replies
        hist_card = SectionCard(
            tab,
            title="Message History & Pharmacy Replies",
            subtitle="Select a conversation below to read replies or send a follow-up",
            action_text="Refresh",
            action_command=self._refresh_patient_messages,
        )
        hist_card.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        hist_card.body.grid_rowconfigure(0, weight=2)
        hist_card.body.grid_rowconfigure(2, weight=3)
        hist_card.body.grid_columnconfigure(0, weight=1)

        self.scroll_msg_threads = ctk.CTkScrollableFrame(hist_card.body, fg_color=Theme.BG_MUTED, corner_radius=6, height=130)
        self.scroll_msg_threads.grid(row=0, column=0, sticky="nsew", pady=(0, 6))

        th_bar = ctk.CTkFrame(hist_card.body, fg_color="transparent")
        th_bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self.lbl_pat_thread_title = ctk.CTkLabel(
            th_bar,
            text="Conversation Timeline",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w",
        )
        self.lbl_pat_thread_title.pack(side="left", fill="x", expand=True)
        self.btn_pat_mark_read = ctk.CTkButton(
            th_bar,
            text="Mark Read",
            width=88,
            height=24,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._mark_selected_patient_msg_read,
        )
        self.btn_pat_mark_read.pack(side="right")

        self.scroll_msg_timeline = ctk.CTkScrollableFrame(hist_card.body, fg_color=Theme.BG_MUTED, corner_radius=6, height=150)
        self.scroll_msg_timeline.grid(row=2, column=0, sticky="nsew", pady=(0, 6))

        fup_row = ctk.CTkFrame(hist_card.body, fg_color="transparent")
        fup_row.grid(row=3, column=0, sticky="ew")
        self.entry_pat_followup = ctk.CTkEntry(
            fup_row,
            placeholder_text="Write a follow-up reply in this conversation...",
            height=34,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(11),
        )
        self.entry_pat_followup.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry_pat_followup.bind("<Return>", lambda _e: self._send_patient_followup())
        self.btn_send_followup = ctk.CTkButton(
            fup_row,
            text="Send Reply",
            width=102,
            height=34,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._send_patient_followup,
        )
        self.btn_send_followup.pack(side="right")

    def _make_input(self, parent, label: str, val: str):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(6, 2))
        entry = ctk.CTkEntry(
            parent,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        entry.pack(fill="x", pady=(0, 4))
        if val:
            entry.insert(0, val)
        return entry

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing prescriptions, orders & profile...", text_color=Theme.TEXT_MUTED)
        search = self.txt_catalog_search.get().strip() or None

        def _fetch():
            deliveries = []
            try:
                deliveries = self.api_client.list_my_deliveries()
            except Exception:
                deliveries = []
            messages = []
            try:
                messages = self.api_client.list_my_messages()
            except Exception:
                messages = []
            return {
                "metrics": self.api_client.get_customer_dashboard(),
                "prof": self.api_client.get_customer_profile(),
                "catalog": self.api_client.get_customer_catalog(search=search),
                "rxs": self.api_client.list_my_prescriptions(),
                "invoices": self.api_client.list_my_orders(),
                "deliveries": deliveries,
                "messages": messages,
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"Portal sync error: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        metrics = payload.get("metrics") or {}
        self.card_rx.update_value(str(metrics.get("active_prescriptions", 0)))
        self.card_orders.update_value(str(metrics.get("completed_orders", 0)))
        self.card_spend.update_value(f"₹{metrics.get('total_spent', 0):,.2f}")
        self.card_loyalty.update_value(str(metrics.get("loyalty_points", 0)))

        prof = payload.get("prof") or {}
        self.txt_prof_name.delete(0, "end")
        self.txt_prof_name.insert(0, prof.get("name", ""))
        self.txt_prof_phone.set_value(prof.get("phone", ""))
        self.txt_prof_email.delete(0, "end")
        self.txt_prof_email.insert(0, prof.get("email", ""))
        self.txt_prof_addr.delete(0, "end")
        self.txt_prof_addr.insert(0, prof.get("address", ""))
        self.lbl_prof_meta.configure(
            text=f"Loyalty Balance: {prof.get('loyalty_points', 0)} pts  •  Pharmacy: {prof.get('pharmacy_name', '')}  •  Member Since: {prof.get('member_since', '')}"
        )
        if not self.txt_contact_name.get():
            self.txt_contact_name.insert(0, prof.get("name", ""))
        if not self.txt_contact_email.get():
            self.txt_contact_email.insert(0, prof.get("email", ""))

        catalog = payload.get("catalog") or []
        catalog_rows = []
        for item in catalog:
            rx_text = "Doctor Rx" if item.get("prescription_required") else "OTC"
            stock_text = "In Stock" if item.get("in_stock") else "Out of Stock"
            catalog_rows.append({
                "name": item.get("name"),
                "generic_name": item.get("generic_name"),
                "category": item.get("category"),
                "price": f"₹{float(item.get('price') or 0):.2f}",
                "rx_flag": rx_text,
                "stock_status": stock_text
            })
        self.tbl_catalog.set_data(catalog_rows)

        rxs = payload.get("rxs") or []
        self.tbl_prescriptions.set_data(rxs)

        invoices = payload.get("invoices") or []
        self.tbl_invoices.set_data([
            {**inv, "total_amount": f"₹{inv.get('total_amount', 0):,.2f}"}
            for inv in invoices
        ])

        for w in self.sec_recent_orders.body.winfo_children():
            w.destroy()
        if not invoices:
            ctk.CTkLabel(self.sec_recent_orders.body, text="No past pharmacy purchases yet.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=8)
        else:
            for inv in invoices[:4]:
                rf = ctk.CTkFrame(self.sec_recent_orders.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                rf.pack(fill="x", pady=2)
                ctk.CTkLabel(rf, text=f"{inv.get('invoice_number')} • ₹{inv.get('total_amount', 0):,.2f} ({inv.get('sale_date', '')})", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=5)
                ctk.CTkButton(rf, text="View", width=52, height=24, fg_color=Theme.PRIMARY, font=accessibility_manager.get_font(10, weight="bold"), command=lambda r=inv: self._view_invoice(r)).pack(side="right", padx=6, pady=3)

        for w in self.sec_rx_status.body.winfo_children():
            w.destroy()
        if not rxs:
            ctk.CTkLabel(self.sec_rx_status.body, text="No prescriptions uploaded yet.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=8)
        else:
            for rx in rxs[:4]:
                rf = ctk.CTkFrame(self.sec_rx_status.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                rf.pack(fill="x", pady=2)
                ctk.CTkLabel(rf, text=f"{rx.get('rx_number')} • {rx.get('doctor_name')}", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=5)
                StatusBadge(rf, text=rx.get("status", "Pending"), variant=rx.get("status", "pending")).pack(side="right", padx=6, pady=3)

        self._render_patient_deliveries(payload.get("deliveries") or [])
        self._render_patient_messages(payload.get("messages") or [])
        self._sync_header_bell()

    def _save_profile(self):
        ok_ph, clean_phone, err_msg = self.txt_prof_phone.validate(required=True)
        if not ok_ph:
            self.lbl_prof_msg.configure(text=err_msg, text_color=Theme.DANGER_TEXT)
            return
        try:
            self.api_client.update_customer_profile({
                "name": self.txt_prof_name.get().strip(),
                "phone": clean_phone,
                "email": self.txt_prof_email.get().strip(),
                "address": self.txt_prof_addr.get().strip()
            })
            self.lbl_prof_msg.configure(text="✓ Profile updated successfully.", text_color=Theme.SUCCESS_TEXT)
            self.load_data()
        except Exception as e:
            self.lbl_prof_msg.configure(text=str(e).replace("RuntimeError: ", "")[:80], text_color=Theme.DANGER_TEXT)

    def _view_invoice(self, row: Dict[str, Any]):
        sale_id = row.get("id")
        if not sale_id:
            return
        try:
            detail = self.api_client.get_my_invoice_detail(sale_id)
            CustomerReceiptModal(self.winfo_toplevel(), detail)
        except Exception:
            pass

    def _track_delivery(self, row: Dict[str, Any]):
        sale_id = row.get("id")
        if not sale_id:
            return
        try:
            tracking = self.api_client.track_my_order_delivery(sale_id)
            CustomerDeliveryTrackModal(self.winfo_toplevel(), tracking, api_client=self.api_client, on_updated=self.load_data)
        except Exception as e:
            err_msg = str(e).replace("RuntimeError: ", "")
            if "No home delivery" in err_msg or "404" in err_msg:
                CustomerDeliveryTrackModal(
                    self.winfo_toplevel(),
                    {"has_delivery": False, "invoice_number": row.get("invoice_number"), "message": "No home delivery is scheduled for this invoice (counter pickup)."},
                )
            else:
                self.lbl_invoice_msg.configure(text=err_msg[:75], text_color=Theme.DANGER_TEXT)

    def _download_invoice_pdf(self, row: Dict[str, Any]):
        sale_id = row.get("id")
        if not sale_id:
            return
        try:
            from app.utils.pdf_utils import generate_invoice_pdf
            detail = self.api_client.get_my_invoice_detail(sale_id)
            os.makedirs("exports/invoices", exist_ok=True)
            out_path = os.path.join("exports", "invoices", f"{detail.get('invoice_number', 'invoice')}.pdf")
            saved = generate_invoice_pdf(detail, out_path)
            self.lbl_invoice_msg.configure(text=f"✓ Saved PDF: {saved}", text_color=Theme.SUCCESS_TEXT)
        except Exception as e:
            self.lbl_invoice_msg.configure(text=f"PDF Error: {str(e)[:40]}", text_color=Theme.DANGER_TEXT)

    def _open_upload_modal(self):
        UploadPrescriptionModal(self.winfo_toplevel(), self.api_client, on_uploaded=self.load_data)

    def _open_csat_modal(self, row: Dict[str, Any]):
        sale_id = row.get("id")
        inv_no = row.get("invoice_number", "")
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title(f"Post-Billing CSAT Feedback — {inv_no}")
        win.geometry("450x440")
        Theme.style_modal(win)
        win.grab_set()

        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=14)
        ctk.CTkLabel(box, text=f"Rate Your Experience ({inv_no})", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.PRIMARY).pack(anchor="w", pady=(0, 8))

        def _rating_row(label: str, default: str = "5"):
            rf = ctk.CTkFrame(box, fg_color="transparent")
            rf.pack(fill="x", pady=4)
            ctk.CTkLabel(rf, text=label, font=accessibility_manager.get_font(11, weight="bold")).pack(side="left")
            opt = ctk.CTkOptionMenu(rf, values=["5", "4", "3", "2", "1"], width=90, height=28)
            opt.set(default)
            opt.pack(side="right")
            return opt

        r_ov = _rating_row("Overall Satisfaction (1–5) *:")
        r_bl = _rating_row("Billing Speed & Accuracy:")
        r_ds = _rating_row("Pharmacist Dispensing & Safety:")
        r_dl = _rating_row("Home Delivery Experience:")

        ctk.CTkLabel(box, text="Category:", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", pady=(6, 2))
        cmb_cat = ctk.CTkOptionMenu(box, values=["Service", "Billing", "Dispensing", "Delivery", "Complaint"], height=30)
        cmb_cat.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(box, text="Comments / Suggestions (ratings ≤ 2 auto-log TQM CAPA):", font=accessibility_manager.get_font(11)).pack(anchor="w", pady=(4, 2))
        txt_com = ctk.CTkTextbox(box, height=70)
        txt_com.pack(fill="x", pady=(0, 6))

        lbl_e = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(10))
        lbl_e.pack(anchor="w")

        def _submit():
            try:
                res = self.api_client.submit_my_feedback({
                    "sale_id": sale_id,
                    "overall_rating": int(r_ov.get()),
                    "billing_rating": int(r_bl.get()),
                    "dispensing_rating": int(r_ds.get()),
                    "delivery_rating": int(r_dl.get()),
                    "category": cmb_cat.get(),
                    "comment": txt_com.get("1.0", "end").strip(),
                })
                win.destroy()
                msg = (
                    "✓ CSAT recorded & escalated to TQM CAPA for quality follow-up."
                    if res.get("escalated_to_capa")
                    else "✓ Thank you! CSAT feedback submitted."
                )
                self.lbl_invoice_msg.configure(text=msg, text_color=Theme.SUCCESS_TEXT)
            except Exception as exc:
                lbl_e.configure(text=str(exc).replace("RuntimeError: ", "")[:85])

        ctk.CTkButton(box, text="Submit CSAT Feedback", height=36, fg_color=Theme.PRIMARY, command=_submit).pack(fill="x", pady=(6, 0))

    def _open_khata_repay_modal(self):
        try:
            ledger = self.api_client.get_my_credit_ledger()
        except Exception as exc:
            self.lbl_invoice_msg.configure(text=str(exc).replace("RuntimeError: ", "")[:70], text_color=Theme.DANGER_TEXT)
            return
        due = float(ledger.get("outstanding_balance") or 0)
        if due <= 0:
            self.lbl_invoice_msg.configure(text="✓ Zero outstanding Khata balance.", text_color=Theme.SUCCESS_TEXT)
            return

        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title("Pay Outstanding Credit (Udhar Khata)")
        win.geometry("430x340")
        Theme.style_modal(win)
        win.grab_set()
        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=14)
        ctk.CTkLabel(box, text=f"Total Credit Balance Due: ₹{due:,.2f}", font=accessibility_manager.get_font(14, weight="bold"), text_color=Theme.PRIMARY).pack(anchor="w", pady=(0, 8))
        ctk.CTkLabel(box, text="Amount to Pay (₹) *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        ent_amt = ctk.CTkEntry(box, height=32)
        ent_amt.insert(0, f"{due:.2f}")
        ent_amt.pack(fill="x", pady=(2, 8))
        ctk.CTkLabel(box, text="Digital Payment Method *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        cmb_m = ctk.CTkOptionMenu(box, values=["UPI", "Card", "Bank Transfer"], height=32)
        cmb_m.pack(fill="x", pady=(2, 8))
        ctk.CTkLabel(box, text="UPI / Bank UTR Reference *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        ent_utr = ctk.CTkEntry(box, placeholder_text="e.g. UTR6234890123", height=32)
        ent_utr.pack(fill="x", pady=(2, 8))
        lbl_e = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(10))
        lbl_e.pack(anchor="w")

        def _submit():
            try:
                res = self.api_client.pay_my_credit_balance({
                    "amount": float(ent_amt.get().strip()),
                    "payment_method": cmb_m.get(),
                    "payment_reference": ent_utr.get().strip(),
                })
                win.destroy()
                self.lbl_invoice_msg.configure(text=f"✓ Paid {res.get('receipt_number')} (Bal: ₹{float(res.get('remaining_balance', 0)):.2f})", text_color=Theme.SUCCESS_TEXT)
                self.load_data()
            except Exception as exc:
                lbl_e.configure(text=str(exc).replace("RuntimeError: ", "")[:75])

        ctk.CTkButton(box, text="Submit Repayment", height=36, fg_color=Theme.PRIMARY, command=_submit).pack(fill="x", pady=(8, 0))

    def _render_patient_deliveries(self, deliveries: List[Dict[str, Any]]):
        if not hasattr(self, "scroll_patient_deliveries"):
            return
        for w in self.scroll_patient_deliveries.winfo_children():
            w.destroy()

        active_otp_cnt = sum(1 for d in deliveries if d.get("otp_status") == "Pending" and d.get("customer_delivery_otp"))
        if hasattr(self, "btn_header_deliveries") and self.btn_header_deliveries.winfo_exists():
            self.btn_header_deliveries.configure(
                text=f"Deliveries & OTP ({active_otp_cnt})" if active_otp_cnt > 0 else "Deliveries & OTP",
                fg_color=Theme.WARNING_BG if active_otp_cnt > 0 else Theme.SECONDARY,
                text_color=Theme.WARNING_TEXT if active_otp_cnt > 0 else Theme.SECONDARY_TEXT,
            )

        if not deliveries:
            ctk.CTkLabel(
                self.scroll_patient_deliveries,
                text="No scheduled home deliveries yet.\nWhen pharmacy dispatches an order for delivery, your tracking status and 4-digit OTP appear here.",
                font=accessibility_manager.get_font(12),
                text_color=Theme.TEXT_MUTED,
                justify="center",
            ).pack(pady=36)
            return

        for d in deliveries:
            card = ctk.CTkFrame(
                self.scroll_patient_deliveries,
                fg_color=Theme.BG_CARD,
                corner_radius=8,
                border_width=1,
                border_color=Theme.BORDER,
            )
            card.pack(fill="x", pady=5, padx=2)

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=14, pady=(10, 4))
            ctk.CTkLabel(
                top,
                text=f"{d.get('tracking_number', '')}  •  Bill {d.get('invoice_number', '')}",
                font=accessibility_manager.get_font(13, weight="bold"),
                text_color=Theme.PRIMARY,
            ).pack(side="left")
            StatusBadge(top, text=d.get("status", "Packed"), variant=d.get("status", "info")).pack(side="right")

            ctk.CTkLabel(
                card,
                text=f"Courier: {d.get('courier_name') or 'Pending assignment'}  •  Address: {d.get('delivery_address') or '-'}",
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MAIN,
                anchor="w",
            ).pack(fill="x", padx=14)

            otp_st = d.get("otp_status", "Pending")
            otp_val = d.get("customer_delivery_otp")
            otp_bar = ctk.CTkFrame(
                card,
                fg_color=Theme.SUCCESS_BG if otp_st == "Verified" else (Theme.WARNING_BG if otp_st == "Pending" else Theme.DANGER_BG),
                corner_radius=6,
            )
            otp_bar.pack(fill="x", padx=14, pady=(8, 4))

            if otp_st == "Pending" and otp_val:
                otp_txt = f"Your 4-Digit Handover OTP:  {otp_val}   •   Expires: {d.get('otp_expires_at') or '—'}   •   Channel: {d.get('otp_channel', 'Patient Portal')}"
            elif otp_st == "Verified":
                otp_txt = f"✓ Delivery OTP Verified at {d.get('otp_verified_at') or d.get('delivered_at') or ''} (OTP invalidated after use)"
            else:
                otp_txt = f"OTP Status: {otp_st}. Click 'Resend OTP' to receive a fresh 4-digit code."

            ctk.CTkLabel(
                otp_bar,
                text=otp_txt,
                font=accessibility_manager.get_font(12, weight="bold"),
                text_color=Theme.SUCCESS_TEXT if otp_st == "Verified" else (Theme.WARNING_TEXT if otp_st == "Pending" else Theme.DANGER_TEXT),
                anchor="w",
            ).pack(side="left", padx=10, pady=8, fill="x", expand=True)

            btn_row = ctk.CTkFrame(card, fg_color="transparent")
            btn_row.pack(fill="x", padx=14, pady=(2, 10))
            ctk.CTkLabel(
                btn_row,
                text=d.get("otp_channel_notice", ""),
                font=accessibility_manager.get_font(10),
                text_color=Theme.TEXT_MUTED,
                wraplength=540,
                justify="left",
            ).pack(side="left", fill="x", expand=True)

            ctk.CTkButton(
                btn_row,
                text="Timeline & Details",
                width=120,
                height=28,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(11, weight="bold"),
                command=lambda dlv=d: CustomerDeliveryTrackModal(
                    self.winfo_toplevel(), dlv, api_client=self.api_client, on_updated=self.load_data
                ),
            ).pack(side="right", padx=(6, 0))

            if d.get("status") not in ("Delivered", "Returned", "Cancelled"):
                ctk.CTkButton(
                    btn_row,
                    text="Resend OTP",
                    width=102,
                    height=28,
                    fg_color=Theme.PRIMARY,
                    hover_color=Theme.PRIMARY_HOVER,
                    font=accessibility_manager.get_font(11, weight="bold"),
                    command=lambda did=d["id"]: self._resend_patient_otp(did),
                ).pack(side="right")

    def _resend_patient_otp(self, delivery_id: str):
        self.lbl_dlv_tab_status.configure(text="Requesting a fresh 4-digit OTP...", text_color=Theme.TEXT_MUTED)

        def _done(updated):
            self.lbl_dlv_tab_status.configure(
                text=f"✓ Fresh OTP generated for {updated.get('tracking_number')}: {updated.get('customer_delivery_otp') or 'Updated'}",
                text_color=Theme.SUCCESS_TEXT,
            )
            self.load_data()

        def _err(exc):
            self.lbl_dlv_tab_status.configure(
                text=f"⚠ {str(exc).replace('RuntimeError: ', '')}",
                text_color=Theme.DANGER_TEXT,
            )

        run_in_background(
            lambda: self.api_client.resend_my_delivery_otp(delivery_id),
            on_success=_done,
            on_error=_err,
            widget=self,
        )

    def _refresh_patient_messages(self):
        run_in_background(
            lambda: self.api_client.list_my_messages(),
            on_success=self._render_patient_messages,
            on_error=lambda exc: self.lbl_contact_res.configure(
                text=str(exc).replace("RuntimeError: ", "")[:75],
                text_color=Theme.DANGER_TEXT,
            ),
            widget=self,
        )

    def _render_patient_messages(self, threads: List[Dict[str, Any]]):
        self.patient_threads = threads or []
        unread = sum(1 for t in self.patient_threads if not t.get("is_read_by_customer", True))
        if hasattr(self, "btn_header_messages") and self.btn_header_messages.winfo_exists():
            self.btn_header_messages.configure(
                text=f"Messages ({unread})" if unread > 0 else "Messages",
                fg_color=Theme.WARNING_BG if unread > 0 else Theme.SECONDARY,
                text_color=Theme.WARNING_TEXT if unread > 0 else Theme.SECONDARY_TEXT,
            )

        for w in self.scroll_msg_threads.winfo_children():
            w.destroy()

        if not self.patient_threads:
            ctk.CTkLabel(
                self.scroll_msg_threads,
                text="No messages sent yet. Use the form on the left to contact your pharmacy.",
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MUTED,
            ).pack(pady=24)
            self.selected_patient_thread = None
            self._render_patient_thread_timeline()
            return

        sel_id = str(self.selected_patient_thread.get("id")) if self.selected_patient_thread else None
        matched = next((t for t in self.patient_threads if str(t.get("id")) == sel_id), None)
        self.selected_patient_thread = matched or self.patient_threads[0]

        for t in self.patient_threads:
            is_sel = bool(self.selected_patient_thread and str(t.get("id")) == str(self.selected_patient_thread.get("id")))
            has_unread_reply = not bool(t.get("is_read_by_customer", True))
            bg = Theme.PRIMARY_LIGHT if is_sel else (Theme.WARNING_BG if has_unread_reply else Theme.BG_CARD)
            card = ctk.CTkFrame(self.scroll_msg_threads, fg_color=bg, corner_radius=6)
            card.pack(fill="x", pady=3, padx=4)

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=8, pady=(5, 2))
            ctk.CTkLabel(
                top,
                text=f"{t.get('subject', 'Inquiry')}  •  {t.get('ticket_number', '')}",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            StatusBadge(
                top,
                text="New Reply" if has_unread_reply else t.get("status", "Open"),
                variant="warning" if has_unread_reply else t.get("status", "info"),
            ).pack(side="right")

            ctk.CTkLabel(
                card,
                text=f"{t.get('last_message_preview', '')}  •  {t.get('updated_at', t.get('created_at', ''))}",
                font=accessibility_manager.get_font(10),
                text_color=Theme.TEXT_MUTED,
                anchor="w",
            ).pack(fill="x", padx=8, pady=(0, 5))

            for w in card.winfo_children() + [card]:
                w.bind("<Button-1>", lambda _e, th=t: self._select_patient_thread(th), add="+")

        self._render_patient_thread_timeline()

    def _select_patient_thread(self, thread: Dict[str, Any]):
        self.selected_patient_thread = thread
        self._render_patient_thread_timeline()
        if not thread.get("is_read_by_customer", True):
            self._mark_selected_patient_msg_read()

    def _render_patient_thread_timeline(self):
        for w in self.scroll_msg_timeline.winfo_children():
            w.destroy()
        t = self.selected_patient_thread
        if not t:
            self.lbl_pat_thread_title.configure(text="Conversation Timeline")
            return
        self.lbl_pat_thread_title.configure(text=f"{t.get('subject', '')} ({t.get('status', 'Open')})")
        for m in (t.get("messages") or []):
            is_cust = m.get("sender_role") == "customer"
            bubble = ctk.CTkFrame(
                self.scroll_msg_timeline,
                fg_color=Theme.BG_CARD if is_cust else Theme.INFO_BG,
                corner_radius=6,
            )
            bubble.pack(fill="x", padx=4, pady=3)
            who = "You" if is_cust else f"Pharmacy ({m.get('sender_name', 'Staff')})"
            ctk.CTkLabel(
                bubble,
                text=f"{who}  •  {m.get('created_at', '')}",
                font=accessibility_manager.get_font(10, weight="bold"),
                text_color=Theme.TEXT_MAIN if is_cust else Theme.PRIMARY,
                anchor="w",
            ).pack(fill="x", padx=8, pady=(5, 1))
            ctk.CTkLabel(
                bubble,
                text=m.get("body", ""),
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MAIN,
                wraplength=440,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=8, pady=(0, 5))

    def _mark_selected_patient_msg_read(self):
        if not self.selected_patient_thread:
            return
        tid = str(self.selected_patient_thread.get("id"))
        try:
            updated = self.api_client.mark_my_message_read(tid)
            for idx, item in enumerate(self.patient_threads):
                if str(item.get("id")) == tid:
                    self.patient_threads[idx] = updated
                    break
            self.selected_patient_thread = updated
            self._render_patient_messages(self.patient_threads)
            self._sync_header_bell()
        except Exception:
            pass

    def _send_patient_followup(self):
        if self._is_sending_followup or not self.selected_patient_thread:
            return
        body = self.entry_pat_followup.get().strip()
        if not body:
            self.lbl_contact_res.configure(text="Enter a follow-up message before clicking Send Reply.", text_color=Theme.DANGER_TEXT)
            return
        tid = str(self.selected_patient_thread.get("id"))
        self._is_sending_followup = True
        self.btn_send_followup.configure(state="disabled", text="Sending...")

        def _done(updated):
            self._is_sending_followup = False
            self.btn_send_followup.configure(state="normal", text="Send Reply")
            self.entry_pat_followup.delete(0, "end")
            for idx, item in enumerate(self.patient_threads):
                if str(item.get("id")) == tid:
                    self.patient_threads[idx] = updated
                    break
            self.selected_patient_thread = updated
            self._render_patient_messages(self.patient_threads)
            self.lbl_contact_res.configure(text="✓ Follow-up sent to pharmacy.", text_color=Theme.SUCCESS_TEXT)

        def _err(exc):
            self._is_sending_followup = False
            self.btn_send_followup.configure(state="normal", text="Send Reply")
            self.lbl_contact_res.configure(text=str(exc).replace("RuntimeError: ", "")[:80], text_color=Theme.DANGER_TEXT)

        run_in_background(
            lambda: self.api_client.reply_my_message(tid, body),
            on_success=_done,
            on_error=_err,
            widget=self,
        )

    def _sync_header_bell(self):
        try:
            top = self.winfo_toplevel()
            hdr = getattr(top, "top_header", None)
            if hdr and hasattr(hdr, "refresh_notifications"):
                hdr.refresh_notifications()
        except Exception:
            pass

    def _submit_contact_ticket(self):
        if getattr(self, "_is_sending_msg", False):
            return
        name = self.txt_contact_name.get().strip()
        email = self.txt_contact_email.get().strip()
        subj = self.txt_contact_subj.get().strip()
        msg = self.txt_contact_msg.get("1.0", "end").strip()

        if not msg or not subj:
            self.lbl_contact_res.configure(text="Please enter both a subject and a message before sending.", text_color=Theme.DANGER_TEXT)
            return

        self._is_sending_msg = True
        self.btn_send_message.configure(state="disabled", text="Sending...")
        self.lbl_contact_res.configure(text="Sending message to pharmacy...", text_color=Theme.TEXT_MUTED)

        def _done(created):
            self._is_sending_msg = False
            self.btn_send_message.configure(state="normal", text="Send Message")
            self.lbl_contact_res.configure(
                text=f"✓ Message sent ({created.get('ticket_number', '')}). Pharmacy staff have been notified.",
                text_color=Theme.SUCCESS_TEXT,
            )
            self.txt_contact_msg.delete("1.0", "end")
            self.selected_patient_thread = created
            self._refresh_patient_messages()
            self._sync_header_bell()

        def _err(exc):
            self._is_sending_msg = False
            self.btn_send_message.configure(state="normal", text="Send Message")
            self.lbl_contact_res.configure(text=str(exc).replace("RuntimeError: ", "")[:85], text_color=Theme.DANGER_TEXT)

        run_in_background(
            lambda: self.api_client.send_message_to_pharmacy({
                "sender_name": name or None,
                "sender_email": email or None,
                "subject": subj,
                "message": msg,
            }),
            on_success=_done,
            on_error=_err,
            widget=self,
        )


class UploadPrescriptionModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_uploaded: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_uploaded = on_uploaded

        self.title("Upload Doctor Prescription")
        self.geometry("460x420")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text="Upload Prescription for Verification", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 12))

        ctk.CTkLabel(container, text="Prescribing Doctor Name *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_doc = ctk.CTkEntry(container, placeholder_text="e.g. Dr. Ramesh Gupta", height=34, font=accessibility_manager.get_font(12))
        self.txt_doc.pack(fill="x", padx=24, pady=(0, 8))

        ctk.CTkLabel(container, text="Medical Council Reg # (Optional)", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_reg = ctk.CTkEntry(container, placeholder_text="e.g. MCI-98112", height=34, font=accessibility_manager.get_font(12))
        self.txt_reg.pack(fill="x", padx=24, pady=(0, 8))

        ctk.CTkLabel(container, text="Prescribed Medicines & Dosage Instructions *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_notes = ctk.CTkTextbox(container, height=90, font=accessibility_manager.get_font(12))
        self.txt_notes.pack(fill="x", padx=24, pady=(0, 8))

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(pady=2)

        ctk.CTkButton(
            container,
            text="Submit to Pharmacy Verification Queue",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=24, pady=(4, 16))

    def _submit(self):
        doc = self.txt_doc.get().strip()
        reg = self.txt_reg.get().strip()
        notes = self.txt_notes.get("1.0", "end").strip()

        if not doc or not notes:
            self.lbl_err.configure(text="Doctor name and prescribed medicines are required.")
            return

        try:
            self.api_client.upload_patient_prescription({
                "doctor_name": doc,
                "doctor_registration": reg or None,
                "notes": notes
            })
            self.destroy()
            self.on_uploaded()
        except Exception as e:
            self.lbl_err.configure(text=str(e)[:45])


class CustomerDeliveryTrackModal(ctk.CTkToplevel):
    """Patient-facing outbound home delivery status, secure 4-digit OTP box, resend action & timeline modal."""

    def __init__(self, parent, tracking: Dict[str, Any], api_client: Optional[APIClient] = None, on_updated: Optional[Callable[[], None]] = None):
        super().__init__(parent)
        self.tracking = tracking
        self.api_client = api_client
        self.on_updated = on_updated
        self.title(f"Delivery Tracking & Handover OTP — {tracking.get('tracking_number') or tracking.get('invoice_number') or 'Order'}")
        self.geometry("580x590")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        box = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        box.pack(fill="both", expand=True, padx=16, pady=16)

        if tracking.get("has_delivery") is False:
            ctk.CTkLabel(box, text="Counter Pickup / Delivery Not Scheduled", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(36, 8))
            ctk.CTkLabel(box, text=tracking.get("message", "No home delivery record exists for this order."), font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MUTED, wraplength=420).pack(pady=4)
            ctk.CTkButton(box, text="Close", width=110, fg_color=Theme.PRIMARY, command=self.destroy).pack(pady=24)
            return

        ctk.CTkLabel(box, text=f"{tracking.get('tracking_number', '')}  •  Status: {tracking.get('status', '')}", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.PRIMARY).pack(anchor="w", padx=18, pady=(14, 4))
        ctk.CTkLabel(box, text=f"Courier: {tracking.get('courier_name') or 'Pending assignment'}  •  Contact: {tracking.get('contact_phone') or ''}", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=18)
        ctk.CTkLabel(box, text=f"Address: {tracking.get('delivery_address') or '-'}", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED, wraplength=520, justify="left").pack(anchor="w", padx=18, pady=(2, 8))

        # Patient-Only Secure Handover OTP Panel
        otp_st = tracking.get("otp_status", "Pending")
        otp_val = tracking.get("customer_delivery_otp")
        otp_card = ctk.CTkFrame(
            box,
            fg_color=Theme.SUCCESS_BG if otp_st == "Verified" else (Theme.WARNING_BG if otp_st == "Pending" else Theme.DANGER_BG),
            corner_radius=8,
        )
        otp_card.pack(fill="x", padx=18, pady=(0, 8))
        self.lbl_modal_otp = ctk.CTkLabel(
            otp_card,
            text=(
                f"🔐 Delivery Handover OTP:   {otp_val}   (Expires: {tracking.get('otp_expires_at') or '—'})"
                if (otp_st == "Pending" and otp_val)
                else (
                    f"✓ OTP Verified at {tracking.get('otp_verified_at') or tracking.get('delivered_at') or ''} — Single-use OTP invalidated"
                    if otp_st == "Verified"
                    else f"OTP Status: {otp_st} — Click 'Resend OTP' to receive a new code."
                )
            ),
            font=accessibility_manager.get_font(13, weight="bold"),
            text_color=Theme.SUCCESS_TEXT if otp_st == "Verified" else (Theme.WARNING_TEXT if otp_st == "Pending" else Theme.DANGER_TEXT),
            anchor="w",
        )
        self.lbl_modal_otp.pack(anchor="w", padx=12, pady=(8, 2))
        ctk.CTkLabel(
            otp_card,
            text=tracking.get("otp_security_warning", "Share this OTP with the delivery person ONLY when your order is received."),
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            wraplength=510,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 2))
        ctk.CTkLabel(
            otp_card,
            text=f"Delivery Channel: {tracking.get('otp_channel', 'Patient Portal (In-App)')}  •  {tracking.get('otp_channel_notice', '')}",
            font=accessibility_manager.get_font(9),
            text_color=Theme.TEXT_MUTED,
            wraplength=510,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 8))

        if float(tracking.get("cod_amount") or 0) > 0:
            cod_txt = f"COD Amount: ₹{float(tracking.get('cod_amount', 0)):.2f} ({'Collected & Settled' if tracking.get('cod_reconciled') or tracking.get('otp_verified') else 'Payable on Delivery'})"
            ctk.CTkLabel(box, text=cod_txt, font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.WARNING_TEXT).pack(anchor="w", padx=18, pady=(0, 6))

        if tracking.get("requires_cold_chain"):
            ctk.CTkLabel(
                box,
                text=f"Cold-Chain Safeguard: Dispatch Check={'Yes' if tracking.get('cold_chain_dispatch_checked') else 'Pending'} • Handover Check={'Yes' if tracking.get('cold_chain_handover_checked') else 'Pending'}",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.INFO_TEXT,
            ).pack(anchor="w", padx=18, pady=(0, 8))

        ctk.CTkLabel(box, text="Live Delivery Timeline", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=18, pady=(4, 4))
        scroll = ctk.CTkScrollableFrame(box, fg_color=Theme.BG_MUTED, corner_radius=8, height=180)
        scroll.pack(fill="both", expand=True, padx=18, pady=(0, 8))

        events = tracking.get("events") or []
        if not events:
            ctk.CTkLabel(scroll, text="No tracking events recorded yet.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=12)
        else:
            for ev in events:
                row = ctk.CTkFrame(scroll, fg_color=Theme.BG_CARD, corner_radius=6)
                row.pack(fill="x", pady=3, padx=4)
                ctk.CTkLabel(row, text=f"{ev.get('status')} — {ev.get('timestamp', '')}", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=8, pady=(4, 0))
                if ev.get("notes"):
                    ctk.CTkLabel(row, text=ev.get("notes"), font=accessibility_manager.get_font(10), text_color=Theme.TEXT_MUTED, wraplength=480, justify="left").pack(anchor="w", padx=8, pady=(0, 4))

        self.lbl_modal_msg = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_modal_msg.pack(anchor="w", padx=18)

        act_bar = ctk.CTkFrame(box, fg_color="transparent")
        act_bar.pack(fill="x", padx=18, pady=(4, 14))
        if self.api_client and tracking.get("id") and tracking.get("status") not in ("Delivered", "Returned", "Cancelled"):
            self.btn_modal_resend = ctk.CTkButton(
                act_bar,
                text="Resend Delivery OTP",
                width=154,
                height=32,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(11, weight="bold"),
                command=self._resend_otp,
            )
            self.btn_modal_resend.pack(side="left")
        ctk.CTkButton(act_bar, text="Close (Esc)", width=110, height=32, fg_color=Theme.PRIMARY, command=self.destroy).pack(side="right")

    def _resend_otp(self):
        if not self.api_client or not self.tracking.get("id"):
            return
        self.btn_modal_resend.configure(state="disabled", text="Sending...")
        try:
            updated = self.api_client.resend_my_delivery_otp(self.tracking["id"])
            self.tracking = updated
            self.lbl_modal_otp.configure(
                text=f"🔐 Delivery Handover OTP:   {updated.get('customer_delivery_otp')}   (Expires: {updated.get('otp_expires_at') or '—'})",
                text_color=Theme.WARNING_TEXT,
            )
            self.lbl_modal_msg.configure(text="✓ Fresh OTP generated and updated above.", text_color=Theme.SUCCESS_TEXT)
            if self.on_updated:
                self.on_updated()
        except Exception as exc:
            self.lbl_modal_msg.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)
        finally:
            if hasattr(self, "btn_modal_resend") and self.btn_modal_resend.winfo_exists():
                self.btn_modal_resend.configure(state="normal", text="Resend Delivery OTP")
