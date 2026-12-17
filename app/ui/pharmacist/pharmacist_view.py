import customtkinter as ctk
from typing import Dict, Any, List, Optional, Callable
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components import (
    StatCard,
    DataTable,
    PageHeader,
    SectionCard,
    StatusBadge,
    ResponsiveGrid,
)
from app.ui.components.patient_messages_panel import PharmacyPatientMessagesPanel
from app.client.api_client import APIClient


class PharmacistView(ctk.CTkFrame):
    """
    Panel 3: Registered Pharmacist Clinical Station.
    Features clinical KPIs, Quick Actions (Verify, Dispense, Search Medicine, View Customers),
    Prescription Verification Queue, Recent Dispensing Activities, Near Expiry Medicines,
    Medicine Availability table, Patient Medication Profiles, and Recent Sales.
    """
    def __init__(
        self,
        parent,
        api_client: APIClient,
        on_navigate: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.on_navigate = on_navigate
        self.selected_rx = None
        self._kpi_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()

    def _nav(self, route: str):
        if self.on_navigate:
            self.on_navigate(route)

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "Clinical Pharmacy")

        # 1. SaaS PageHeader + Quick Actions
        self.page_header = PageHeader(
            self,
            title=f"Clinical Pharmacy — {pharm_name}",
            subtitle="Prescription verification, dosage review, safe dispensing & patient profiles",
            primary_text="✓ Verify Selected Rx",
            primary_command=self._on_verify_click,
            on_refresh=self.load_data,
        )
        self.page_header.add_secondary_button("Dispense Rx", self._on_dispense_click, width=106)
        self.page_header.add_secondary_button("Search Medicine", lambda: self._nav("medicines"), width=124)
        self.page_header.add_secondary_button("View Customers", lambda: self._nav("customers"), width=120)
        self.btn_msg_shortcut = self.page_header.add_secondary_button(
            "Messages (0)",
            lambda: self.tabview.set("Patient Messages & Inquiries"),
            width=114,
        )
        self.page_header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))

        # 2. 4 Clinical KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=19, pady=(0, 8))

        self.card_pending = StatCard(self.kpi_frame, title="Pending Prescriptions", value="0", subtitle="Awaiting pharmacist review", icon_name="clipboard", variant="warning")
        self.card_verified = StatCard(self.kpi_frame, title="Verified Prescriptions", value="0", subtitle="Cleared for counter release", icon_name="shield", variant="info")
        self.card_dispensed = StatCard(self.kpi_frame, title="Medicines Dispensed Today", value="0", subtitle="Cumulative total updated", icon_name="pill", variant="success")
        self.card_low_stock = StatCard(self.kpi_frame, title="Low Stock Medicines", value="0", subtitle="Near-expiry & reorder alerts", icon_name="alert", variant="danger")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_pending, self.card_verified, self.card_dispensed, self.card_low_stock],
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

        self.tab_queue = self.tabview.add("Prescriptions Verification Queue")
        self.tab_activity = self.tabview.add("Dispensing & Clinical Alerts")
        self.tab_availability = self.tabview.add("Medicine Availability & Expiry")
        self.tab_history = self.tabview.add("Patient Medication Profiles")
        self.tab_recent_sales = self.tabview.add("Recent Sales")
        self.tab_clinical_cdss = self.tabview.add("CDSS & Clinical Audit")
        self.tab_messages = self.tabview.add("Patient Messages & Inquiries")

        self._build_queue_tab()
        self._build_activity_tab()
        self._build_availability_tab()
        self._build_history_tab()
        self._build_recent_sales_tab()
        self._build_clinical_cdss_tab()
        self._build_messages_tab()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)

    def _build_queue_tab(self):
        tab = self.tab_queue
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 8))

        ctk.CTkLabel(toolbar, text="Clinical Status:", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=(0, 8))
        self.cmb_status_filter = ctk.CTkComboBox(toolbar, values=["All", "Pending", "Verified", "Dispensed", "Rejected"], width=130, **Theme.combobox_style(), command=lambda _v: self.load_data())
        self.cmb_status_filter.pack(side="left")

        actions_box = ctk.CTkFrame(toolbar, fg_color="transparent")
        actions_box.pack(side="right")

        ctk.CTkButton(actions_box, text="✓ Verify Rx", height=32, corner_radius=6, font=accessibility_manager.get_font(11, weight="bold"), fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._on_verify_click).pack(side="left", padx=4)
        ctk.CTkButton(actions_box, text="✕ Reject Rx", height=32, corner_radius=6, font=accessibility_manager.get_font(11, weight="bold"), fg_color=Theme.DANGER, hover_color=Theme.DANGER_HOVER, command=self._on_reject_click).pack(side="left", padx=4)
        ctk.CTkButton(actions_box, text="Dispense", height=32, corner_radius=6, font=accessibility_manager.get_font(11, weight="bold"), fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, text_color=Theme.SECONDARY_TEXT, command=self._on_dispense_click).pack(side="left", padx=4)

        cols = [
            {"key": "rx_number", "title": "Rx #", "weight": 1, "align": "w"},
            {"key": "patient_name", "title": "Patient", "weight": 2, "align": "w"},
            {"key": "doctor_name", "title": "Prescriber", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "notes", "title": "Rx Instructions", "weight": 3, "align": "w"},
            {"key": "dispensing_notes", "title": "Pharmacist Notes", "weight": 2, "align": "w"},
            {"key": "created_at", "title": "Date", "weight": 2, "align": "center"},
        ]
        rx_actions = [
            {"icon": "Verify", "width": 58, "fg_color": Theme.SUCCESS_BG, "text_color": Theme.SUCCESS_TEXT, "command": lambda r: VerifyPrescriptionModal(self.winfo_toplevel(), self.api_client, r, on_done=self.load_data)},
            {"icon": "Dispense", "width": 70, "fg_color": Theme.INFO_BG, "text_color": Theme.INFO_TEXT, "command": lambda r: self._dispense_row(r)},
        ]
        self.tbl_queue = DataTable(tab, columns=cols, actions=rx_actions, on_row_select=self._on_select_rx, show_search=True, search_placeholder="Search Rx #, patient, or doctor...")
        self.tbl_queue.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_activity_tab(self):
        tab = self.tab_activity
        tab.grid_columnconfigure((0, 1), weight=1)
        tab.grid_rowconfigure(0, weight=1)

        self.sec_dispensing = SectionCard(tab, title="Recent Dispensing Activities", subtitle="Latest verified & dispensed prescriptions")
        self.sec_dispensing.grid(row=0, column=0, sticky="nsew", padx=(10, 6), pady=10)

        self.sec_near_expiry = SectionCard(tab, title="Near Expiry Medicines (30d)", subtitle="Clinical quarantine & FEFO watch")
        self.sec_near_expiry.grid(row=0, column=1, sticky="nsew", padx=(6, 10), pady=10)

    def _build_availability_tab(self):
        tab = self.tab_availability
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "medicine_code", "title": "SKU Code", "weight": 1, "align": "w"},
            {"key": "name", "title": "Medicine Formulation", "weight": 3, "align": "w"},
            {"key": "generic_name", "title": "Generic Composition", "weight": 2, "align": "w"},
            {"key": "stock", "title": "Available Units", "weight": 1, "align": "e"},
            {"key": "reorder_level", "title": "Min Reorder", "weight": 1, "align": "e"},
            {"key": "status", "title": "Availability", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_availability = DataTable(
            tab,
            columns=cols,
            show_search=True,
            search_placeholder="Search formulation or generic...",
            filter_key="status",
            filter_options=["All", "Available", "Low Stock", "Out of Stock"],
        )
        self.tbl_availability.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_history_tab(self):
        tab = self.tab_history
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        search_bar = ctk.CTkFrame(tab, fg_color="transparent")
        search_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 10))

        ctk.CTkLabel(search_bar, text="Search Patient Medication Record:", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=(0, 8))
        self.txt_patient_search = ctk.CTkEntry(search_bar, placeholder_text="Enter Patient Name or Phone...", width=260, height=34, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER)
        self.txt_patient_search.pack(side="left", padx=(0, 8))
        self.txt_patient_search.bind("<Return>", lambda _e: self._search_patient_history())

        ctk.CTkButton(
            search_bar,
            text="Search Profile",
            width=110,
            height=34,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._search_patient_history
        ).pack(side="left")

        cols = [
            {"key": "date", "title": "Dispensed Date", "weight": 2, "align": "center"},
            {"key": "invoice_number", "title": "Bill Reference #", "weight": 2, "align": "w"},
            {"key": "medicine_name", "title": "Pharmaceutical Item", "weight": 3, "align": "w"},
            {"key": "batch_number", "title": "Batch / Lot", "weight": 2, "align": "w"},
            {"key": "quantity", "title": "Dispensed Qty", "weight": 1, "align": "e"},
            {"key": "payment_status", "title": "Fulfillment", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_history = DataTable(tab, columns=cols)
        self.tbl_history.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_recent_sales_tab(self):
        tab = self.tab_recent_sales
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        cols = [
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "align": "w"},
            {"key": "customer_name", "title": "Patient", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Amount (₹)", "weight": 1, "align": "e"},
            {"key": "payment_status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "created_at", "title": "Date", "weight": 2, "align": "center"},
        ]
        self.tbl_recent_sales = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search recent invoices...")
        self.tbl_recent_sales.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_clinical_cdss_tab(self):
        tab = self.tab_clinical_cdss
        tab.grid_columnconfigure((0, 1), weight=1)
        tab.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            tab,
            text="Validated Drug-Drug Interaction Reference (CDSS) & Clinical Safety Audit Trail",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 6))

        ddi_cols = [
            {"key": "ingredient_a", "title": "Drug A", "weight": 2, "align": "w"},
            {"key": "ingredient_b", "title": "Drug B", "weight": 2, "align": "w"},
            {"key": "severity", "title": "Severity", "weight": 1, "align": "center", "badge": True},
            {"key": "clinical_effect", "title": "Clinical Effect", "weight": 4, "align": "w"},
        ]
        self.tbl_ddi_ref = DataTable(tab, columns=ddi_cols, show_search=True, search_placeholder="Filter interactions...")
        self.tbl_ddi_ref.grid(row=1, column=0, sticky="nsew", padx=(10, 6), pady=(0, 10))

        log_cols = [
            {"key": "created_at", "title": "Timestamp", "weight": 2, "align": "center"},
            {"key": "alert_type", "title": "Alert", "weight": 1, "align": "center"},
            {"key": "action_taken", "title": "Action", "weight": 1, "align": "center", "badge": True},
            {"key": "summary", "title": "Clinical Safety Summary", "weight": 4, "align": "w"},
            {"key": "authorizing_pharmacist", "title": "Pharmacist", "weight": 2, "align": "w"},
        ]
        self.tbl_clin_logs = DataTable(tab, columns=log_cols, show_search=True, search_placeholder="Filter safety audit logs...")
        self.tbl_clin_logs.grid(row=1, column=1, sticky="nsew", padx=(6, 10), pady=(0, 10))

    def _build_messages_tab(self):
        tab = self.tab_messages
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        self.messages_panel = PharmacyPatientMessagesPanel(
            tab,
            self.api_client,
            on_unread_changed=self._update_unread_msg_badge,
        )
        self.messages_panel.grid(row=0, column=0, sticky="nsew")

    def _update_unread_msg_badge(self, unread_cnt: int):
        if hasattr(self, "btn_msg_shortcut") and self.btn_msg_shortcut.winfo_exists():
            self.btn_msg_shortcut.configure(
                text=f"Messages ({unread_cnt})",
                fg_color=Theme.WARNING_BG if unread_cnt > 0 else Theme.SECONDARY,
                text_color=Theme.WARNING_TEXT if unread_cnt > 0 else Theme.SECONDARY_TEXT,
            )

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing clinical verification queue & dispensary stock...", text_color=Theme.TEXT_MUTED)
        status_f = self.cmb_status_filter.get()

        def _fetch():
            msgs = []
            try:
                msgs = self.api_client.list_pharmacy_messages()
            except Exception:
                msgs = []
            return {
                "metrics": self.api_client.get_pharmacist_dashboard(),
                "rxs": self.api_client.list_pharmacist_prescriptions(status=status_f),
                "ddis": self.api_client.list_drug_interactions(),
                "clin_logs": self.api_client.list_clinical_safety_logs(limit=80),
                "messages": msgs,
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"Clinical sync error: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        metrics = payload.get("metrics") or {}
        self.card_pending.update_value(str(metrics.get("pending_prescriptions", 0)))
        self.card_verified.update_value(str(metrics.get("verified_prescriptions", 0)))
        disp_today = metrics.get("dispensed_today", metrics.get("dispensed_prescriptions", 0))
        self.card_dispensed.update_value(
            str(disp_today),
            subtitle=f"Total dispensed: {metrics.get('dispensed_prescriptions', 0)}"
        )
        self.card_low_stock.update_value(
            str(metrics.get("low_stock_alerts", 0)),
            subtitle=f"Near expiry (30d): {metrics.get('near_expiry_batches', 0)}"
        )

        self.tbl_recent_sales.set_data([
            {**s, "total_amount": f"₹{s.get('total_amount', 0):,.2f}"}
            for s in metrics.get("recent_sales", [])
        ])
        self.tbl_availability.set_data(metrics.get("medicine_availability", []))

        for w in self.sec_dispensing.body.winfo_children():
            w.destroy()
        disp_rows = metrics.get("recent_dispensing", [])
        if not disp_rows:
            ctk.CTkLabel(self.sec_dispensing.body, text="No dispensing activity recorded yet.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=12)
        else:
            for d in disp_rows[:6]:
                r = ctk.CTkFrame(self.sec_dispensing.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                r.pack(fill="x", pady=3)
                ctk.CTkLabel(r, text=f"{d['rx_number']} • {d['patient_name']} ({d['doctor_name']})", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=6)
                StatusBadge(r, text=d["status"], variant=d["status"]).pack(side="right", padx=8, pady=4)

        for w in self.sec_near_expiry.body.winfo_children():
            w.destroy()
        exp_rows = metrics.get("near_expiry_list", [])
        if not exp_rows:
            ctk.CTkLabel(self.sec_near_expiry.body, text="No batches nearing expiration within 30 days.", font=accessibility_manager.get_font(11), text_color=Theme.SUCCESS_TEXT).pack(pady=12)
        else:
            for b in exp_rows[:6]:
                r = ctk.CTkFrame(self.sec_near_expiry.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                r.pack(fill="x", pady=3)
                ctk.CTkLabel(r, text=f"{b['medicine_name']} ({b['batch_number']}) • {b['quantity']} units", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=6)
                StatusBadge(r, text=f"Exp {b['expiry_date']}", variant="warning").pack(side="right", padx=8, pady=4)

        self.tbl_queue.set_data(payload.get("rxs") or [])
        if hasattr(self, "tbl_ddi_ref"):
            self.tbl_ddi_ref.set_data(payload.get("ddis") or [])
        if hasattr(self, "tbl_clin_logs"):
            self.tbl_clin_logs.set_data(payload.get("clin_logs") or [])
        if hasattr(self, "messages_panel"):
            self.messages_panel.set_threads(payload.get("messages") or [])

    def _on_select_rx(self, row: Dict[str, Any]):
        self.selected_rx = row

    def _on_verify_click(self):
        if not self.selected_rx:
            return
        VerifyPrescriptionModal(self.winfo_toplevel(), self.api_client, self.selected_rx, on_done=self.load_data)

    def _on_reject_click(self):
        if not self.selected_rx:
            return
        RejectPrescriptionModal(self.winfo_toplevel(), self.api_client, self.selected_rx, on_done=self.load_data)

    def _on_dispense_click(self):
        if self.selected_rx:
            self._dispense_row(self.selected_rx)

    def _dispense_row(self, row: Dict[str, Any]):
        rx_id = row.get("id")
        if not rx_id:
            return
        try:
            self.api_client.dispense_prescription(rx_id)
            self.page_header.lbl_sub.configure(text=f"✓ Prescription {row.get('rx_number')} dispensed cleanly.", text_color=Theme.SUCCESS_TEXT)
            self.load_data()
        except Exception as exc:
            self.page_header.lbl_sub.configure(text=f"⚠ Dispense blocked: {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

    def _search_patient_history(self):
        cust_query = self.txt_patient_search.get().strip()
        if not cust_query:
            return
        try:
            customers = self.api_client.list_customers()
            target_id = None
            for c in customers:
                if cust_query.lower() in c.get("name", "").lower() or cust_query in str(c.get("phone", "")):
                    target_id = c.get("id")
                    break
            if target_id:
                history = self.api_client.get_patient_medication_history(target_id)
                self.tbl_history.set_data(history)
            else:
                self.tbl_history.set_data([])
        except Exception:
            pass


class VerifyPrescriptionModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, rx_data: Dict[str, Any], on_done: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.rx_data = rx_data
        self.on_done = on_done

        self.title("Verify Clinical Prescription & CDSS Review")
        self.geometry("540x520")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()
        self._load_clinical_preview()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkLabel(container, text=f"Verify Rx: {self.rx_data.get('rx_number')}", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=18, pady=(14, 6))

        info_text = (
            f"Patient: {self.rx_data.get('patient_name')}\n"
            f"Doctor: {self.rx_data.get('doctor_name')} ({self.rx_data.get('doctor_registration') or 'Reg N/A'})\n"
            f"Medicine: {self.rx_data.get('medicine_name') or 'See notes'} | Strength: {self.rx_data.get('strength') or '—'}\n"
            f"Notes: {self.rx_data.get('notes')}"
        )
        info_box = ctk.CTkTextbox(container, height=74, font=accessibility_manager.get_font(11), fg_color=Theme.BG_MUTED)
        info_box.pack(fill="x", padx=18, pady=(0, 8))
        info_box.insert("1.0", info_text)
        info_box.configure(state="disabled")

        ctk.CTkLabel(container, text="CDSS Clinical Check (Allergies, DDI & LASA):", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=18)
        self.cdss_box = ctk.CTkTextbox(container, height=78, font=accessibility_manager.get_font(11), fg_color=Theme.BG_MUTED)
        self.cdss_box.pack(fill="x", padx=18, pady=(2, 8))
        self.cdss_box.insert("1.0", "Running clinical safety screening...")
        self.cdss_box.configure(state="disabled")

        self.var_override = ctk.BooleanVar(value=False)
        self.chk_override = ctk.CTkCheckBox(container, text="Pharmacist Clinical Override (required if allergy/DDI warning exists)", variable=self.var_override, font=accessibility_manager.get_font(11, weight="bold"))
        self.chk_override.pack(anchor="w", padx=18, pady=(0, 4))

        self.entry_override_reason = ctk.CTkEntry(container, placeholder_text="Clinical override reason (e.g. Confirmed tolerance with prescriber)", height=32, font=accessibility_manager.get_font(11))
        self.entry_override_reason.pack(fill="x", padx=18, pady=(0, 8))

        ctk.CTkLabel(container, text="Pharmacist Verification & Dispensing Instructions *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=18, pady=(2, 2))
        self.txt_notes = ctk.CTkTextbox(container, height=62, font=accessibility_manager.get_font(11))
        self.txt_notes.pack(fill="x", padx=18, pady=(0, 6))
        self.txt_notes.insert("1.0", "Verified for therapeutic dosage and lack of contraindications.")

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=18, pady=(0, 4))

        ctk.CTkButton(
            container,
            text="✓ Approve & Authorize Dispensing",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=18, pady=(2, 12))

    def _load_clinical_preview(self):
        rx_id = self.rx_data.get("id")
        if not rx_id:
            return
        try:
            res = self.api_client.check_prescription_clinical_safety(rx_id)
            lines = []
            for a in res.get("allergy_alerts", []):
                lines.append(f"⛔ ALLERGY: {a['message']}")
            for d in res.get("ddi_alerts", []):
                lines.append(f"⚠ DDI [{d['severity']}]: {d['ingredient_pair']} — {d['clinical_effect']}")
            for l in res.get("lasa_warnings", []):
                lines.append(f"ℹ LASA: {l['message']}")
            if not lines:
                lines.append("✓ No allergy, DDI, or LASA hazards detected for this patient profile.")
            self.cdss_box.configure(state="normal")
            self.cdss_box.delete("1.0", "end")
            self.cdss_box.insert("1.0", "\n".join(lines))
            self.cdss_box.configure(state="disabled")
        except Exception as exc:
            self.lbl_err.configure(text=f"Clinical pre-check note: {exc}")

    def _submit(self):
        notes = self.txt_notes.get("1.0", "end").strip()
        rx_id = self.rx_data.get("id")
        try:
            self.api_client.verify_prescription(
                rx_id,
                notes,
                override_clinical=bool(self.var_override.get()),
                override_reason=self.entry_override_reason.get().strip() or None,
            )
            self.destroy()
            self.on_done()
        except Exception as exc:
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}")


class RejectPrescriptionModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, rx_data: Dict[str, Any], on_done: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.rx_data = rx_data
        self.on_done = on_done

        self.title("Reject Prescription")
        self.geometry("440x300")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text=f"Reject Rx: {self.rx_data.get('rx_number')}", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.DANGER_TEXT).pack(anchor="w", padx=20, pady=(16, 8))

        ctk.CTkLabel(container, text="Clinical Rejection Reason *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_reason = ctk.CTkTextbox(container, height=84, font=accessibility_manager.get_font(12))
        self.txt_reason.pack(fill="x", padx=20, pady=(0, 12))
        self.txt_reason.insert("1.0", "Illegible dosage instructions / suspected contraindication.")

        self.lbl_rej_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_rej_err.pack(anchor="w", padx=20, pady=(0, 4))

        ctk.CTkButton(
            container,
            text="Confirm Rejection",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.DANGER,
            hover_color=Theme.DANGER_HOVER,
            command=self._submit
        ).pack(fill="x", padx=20, pady=(4, 16))

    def _submit(self):
        reason = self.txt_reason.get("1.0", "end").strip()
        rx_id = self.rx_data.get("id")
        try:
            self.api_client.reject_prescription(rx_id, reason)
            self.destroy()
            self.on_done()
        except Exception as exc:
            self.lbl_rej_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}")
