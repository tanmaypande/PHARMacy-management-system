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
        self.tab_contact = self.tabview.add("Contact Pharmacy")

        self._build_overview_tab()
        self._build_profile_tab()
        self._build_prescriptions_tab()
        self._build_invoices_tab()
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

    def _build_contact_tab(self):
        tab = self.tab_contact
        container = SectionCard(tab, title="Contact Pharmacy Dispensary", subtitle="Ask a licensed pharmacist about refills, dosing, or delivery")
        container.pack(fill="x", padx=20, pady=20)

        self.txt_contact_name = self._make_input(container.body, "Your Name *", "")
        self.txt_contact_email = self._make_input(container.body, "Email Address *", "")
        self.txt_contact_subj = self._make_input(container.body, "Inquiry Subject *", "Question about dosage / refill")

        ctk.CTkLabel(container.body, text="Message / Details *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(6, 2))
        self.txt_contact_msg = ctk.CTkTextbox(container.body, height=90, font=accessibility_manager.get_font(12))
        self.txt_contact_msg.pack(fill="x", pady=(0, 10))

        self.lbl_contact_res = ctk.CTkLabel(container.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_contact_res.pack(pady=2)

        ctk.CTkButton(
            container.body,
            text="Transmit Inquiry to Dispensary",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit_contact_ticket
        ).pack(anchor="e", pady=(6, 4))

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
            return {
                "metrics": self.api_client.get_customer_dashboard(),
                "prof": self.api_client.get_customer_profile(),
                "catalog": self.api_client.get_customer_catalog(search=search),
                "rxs": self.api_client.list_my_prescriptions(),
                "invoices": self.api_client.list_my_orders(),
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
            CustomerDeliveryTrackModal(self.winfo_toplevel(), tracking)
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

    def _submit_contact_ticket(self):
        name = self.txt_contact_name.get().strip()
        email = self.txt_contact_email.get().strip()
        subj = self.txt_contact_subj.get().strip()
        msg = self.txt_contact_msg.get("1.0", "end").strip()

        if not all([name, email, subj, msg]):
            self.lbl_contact_res.configure(text="Please complete all inquiry fields.", text_color=Theme.DANGER_TEXT)
            return

        try:
            self.api_client.submit_customer_support_ticket({
                "sender_name": name,
                "sender_email": email,
                "subject": subj,
                "message": msg
            })
            self.lbl_contact_res.configure(text="✓ Inquiry submitted successfully. Dispensary staff will follow up.", text_color=Theme.SUCCESS_TEXT)
            self.txt_contact_subj.delete(0, "end")
            self.txt_contact_msg.delete("1.0", "end")
        except Exception as e:
            self.lbl_contact_res.configure(text=str(e)[:45], text_color=Theme.DANGER_TEXT)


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
    """Patient-facing outbound home delivery status & timeline modal."""

    def __init__(self, parent, tracking: Dict[str, Any]):
        super().__init__(parent)
        self.tracking = tracking
        self.title(f"Delivery Tracking — {tracking.get('tracking_number') or tracking.get('invoice_number') or 'Order'}")
        self.geometry("540x480")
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

        ctk.CTkLabel(box, text=f"{tracking.get('tracking_number', '')}  •  Status: {tracking.get('status', '')}", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.PRIMARY).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(box, text=f"Courier: {tracking.get('courier_name') or 'Pending assignment'}  •  Contact: {tracking.get('contact_phone') or ''}", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=18)
        ctk.CTkLabel(box, text=f"Address: {tracking.get('delivery_address') or '-'}", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED, wraplength=480, justify="left").pack(anchor="w", padx=18, pady=(2, 8))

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
        scroll = ctk.CTkScrollableFrame(box, fg_color=Theme.BG_MUTED, corner_radius=8, height=220)
        scroll.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        events = tracking.get("events") or []
        if not events:
            ctk.CTkLabel(scroll, text="No tracking events recorded yet.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=12)
        else:
            for ev in events:
                row = ctk.CTkFrame(scroll, fg_color=Theme.BG_CARD, corner_radius=6)
                row.pack(fill="x", pady=3, padx=4)
                ctk.CTkLabel(row, text=f"{ev.get('status')} — {ev.get('timestamp', '')}", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=8, pady=(4, 0))
                if ev.get("notes"):
                    ctk.CTkLabel(row, text=ev.get("notes"), font=accessibility_manager.get_font(10), text_color=Theme.TEXT_MUTED, wraplength=440, justify="left").pack(anchor="w", padx=8, pady=(0, 4))

        ctk.CTkButton(box, text="Close (Esc)", width=110, fg_color=Theme.PRIMARY, command=self.destroy).pack(pady=(0, 14))
