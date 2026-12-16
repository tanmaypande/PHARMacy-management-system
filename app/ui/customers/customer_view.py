"""
Patient & Customer Directory View.
Healthcare patient registration, clinical profiles, purchase timelines,
medicine history, prescriptions, outstanding balances & PDF export.
"""
import os
from tkinter import filedialog
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.badge import StatusBadge
from app.ui.components.dialogs import ConfirmDialog
from app.ui.components.data_table import DataTable
from app.ui.components.stat_card import StatCard
from app.ui.components.ui_primitives import PageHeader, ResponsiveGrid, SectionCard
from app.ui.components.validated_inputs import MobileNumberEntry


class CustomerModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, customer=None, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.customer = customer
        self.on_success = on_success

        self.title("Edit Patient Record" if customer else "Register New Patient")
        self.geometry("620x610")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()

    def _build_form(self):
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=22, pady=16)

        title = "Edit Patient Clinical Profile" if self.customer else "Register Healthcare Patient"
        ctk.CTkLabel(scroll, text=title, font=accessibility_manager.get_font(17, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(
            scroll,
            text="Captures demographic, contact, allergies & clinical history for safe dispensing",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(anchor="w", pady=(2, 12))

        grid = ctk.CTkFrame(scroll, fg_color="transparent")
        grid.pack(fill="x")
        grid.grid_columnconfigure((0, 1), weight=1)

        def _lbl(parent, text, r, c):
            ctk.CTkLabel(parent, text=text, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).grid(row=r, column=c, sticky="w", padx=4, pady=(4, 2))

        def _ent(parent, placeholder, r, c, key=None):
            e = ctk.CTkEntry(parent, placeholder_text=placeholder, height=34, **Theme.input_style(), font=accessibility_manager.get_font(12))
            e.grid(row=r, column=c, sticky="ew", padx=4, pady=(0, 6))
            if self.customer and key and self.customer.get(key) is not None:
                e.insert(0, str(self.customer.get(key)))
            return e

        _lbl(grid, "Patient Full Name *", 0, 0)
        _lbl(grid, "Mobile / Phone (10 digits) *", 0, 1)
        self.entry_name = _ent(grid, "e.g. Ananya Sharma", 1, 0, "name")
        self.entry_phone = MobileNumberEntry(
            grid,
            placeholder_text="10-digit mobile (e.g. 9876512345)",
            height=34,
            **Theme.input_style(),
            font=accessibility_manager.get_font(12),
            required=True,
            field_label="Mobile number",
        )
        self.entry_phone.grid(row=1, column=1, sticky="ew", padx=4, pady=(0, 6))
        if self.customer and self.customer.get("phone") is not None:
            self.entry_phone.set_value(str(self.customer.get("phone")))

        _lbl(grid, "Date of Birth (YYYY-MM-DD)", 2, 0)
        _lbl(grid, "Age (Years)", 2, 1)
        self.entry_dob = _ent(grid, "e.g. 1990-05-14", 3, 0, "date_of_birth")
        self.entry_age = _ent(grid, "Auto-calculated from DOB if blank", 3, 1, "age")

        _lbl(grid, "Gender", 4, 0)
        _lbl(grid, "Emergency Contact", 4, 1)
        self.gender_var = ctk.StringVar(value=(self.customer or {}).get("gender") or "Unspecified")
        ctk.CTkOptionMenu(
            grid,
            variable=self.gender_var,
            values=["Unspecified", "Female", "Male", "Other"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        ).grid(row=5, column=0, sticky="ew", padx=4, pady=(0, 6))
        self.entry_emergency = _ent(grid, "Name & phone (e.g. Spouse +91...)", 5, 1, "emergency_contact")

        _lbl(grid, "Email Address", 6, 0)
        _lbl(grid, "Patient Code (Optional)", 6, 1)
        self.entry_email = _ent(grid, "patient@example.com", 7, 0, "email")
        self.entry_code = _ent(grid, "Auto-generated PAT-YYYY-XXXX", 7, 1, "patient_code")

        ctk.CTkLabel(scroll, text="Residential Address", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=4, pady=(4, 2))
        self.entry_addr = ctk.CTkEntry(scroll, placeholder_text="House / Street / Locality", height=34, **Theme.input_style(), font=accessibility_manager.get_font(12))
        self.entry_addr.pack(fill="x", padx=4, pady=(0, 6))
        if self.customer and self.customer.get("address"):
            self.entry_addr.insert(0, self.customer["address"])

        ctk.CTkLabel(scroll, text="Known Drug Allergies / Contraindications", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT).pack(anchor="w", padx=4, pady=(4, 2))
        self.entry_allergies = ctk.CTkEntry(scroll, placeholder_text="e.g. Penicillin, Sulfa drugs, NSAIDs (leave blank if NKDA)", height=34, **Theme.input_style(), font=accessibility_manager.get_font(12))
        self.entry_allergies.pack(fill="x", padx=4, pady=(0, 6))
        if self.customer and self.customer.get("allergies"):
            self.entry_allergies.insert(0, self.customer["allergies"])

        ctk.CTkLabel(scroll, text="Medical History & Chronic Conditions", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=4, pady=(4, 2))
        self.txt_history = ctk.CTkTextbox(scroll, height=70, **Theme.textbox_style(), font=accessibility_manager.get_font(11))
        self.txt_history.pack(fill="x", padx=4, pady=(0, 8))
        if self.customer and self.customer.get("medical_history"):
            self.txt_history.insert("1.0", self.customer["medical_history"])

        self.lbl_err = ctk.CTkLabel(scroll, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        self.lbl_err.pack(anchor="w", padx=4, pady=(0, 6))
        self.entry_phone.set_error_label(self.lbl_err)

        btn_box = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_box.pack(fill="x", padx=4)
        self.btn_save = ctk.CTkButton(btn_box, text="Save Patient Record", height=38, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(13, weight="bold"), command=self._save)
        self.btn_save.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(btn_box, text="Cancel", height=38, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self.destroy).pack(side="right", padx=(6, 0))

    def _save(self):
        name = self.entry_name.get().strip()
        if not name:
            self.lbl_err.configure(text="Patient name is required.")
            return
        ok_ph, phone, _ = self.entry_phone.validate(required=True)
        if not ok_ph:
            return
        age_raw = self.entry_age.get().strip()
        age_val = None
        if age_raw:
            try:
                age_val = int(age_raw)
                if age_val < 0 or age_val > 130:
                    self.lbl_err.configure(text="Age must be between 0 and 130.")
                    return
            except ValueError:
                self.lbl_err.configure(text="Age must be a whole number.")
                return

        gender = self.gender_var.get()
        payload = {
            "name": name,
            "phone": phone or None,
            "email": self.entry_email.get().strip() or None,
            "address": self.entry_addr.get().strip() or None,
            "patient_code": self.entry_code.get().strip() or None,
            "date_of_birth": self.entry_dob.get().strip() or None,
            "age": age_val,
            "gender": None if gender == "Unspecified" else gender,
            "emergency_contact": self.entry_emergency.get().strip() or None,
            "allergies": self.entry_allergies.get().strip() or None,
            "medical_history": self.txt_history.get("1.0", "end").strip() or None,
        }

        self.btn_save.configure(state="disabled", text="Saving...")
        self.lbl_err.configure(text="")

        def _do():
            if self.customer:
                return self.api_client.update_customer(self.customer["id"], payload)
            return self.api_client.create_customer(payload)

        run_in_background(_do, on_success=lambda _: (self.on_success and self.on_success(), self.destroy()), on_error=self._on_err)

    def _on_err(self, err):
        self.btn_save.configure(state="normal", text="Save Patient Record")
        self.lbl_err.configure(text=str(err).replace("RuntimeError: ", ""))


class PatientProfileModal(ctk.CTkToplevel):
    """Comprehensive Patient Clinical Profile, Purchase Timeline, Medicines, Rx & PDF Export."""

    def __init__(self, master, api_client: APIClient, customer_id: str, on_receipt_preview=None):
        super().__init__(master)
        self.api_client = api_client
        self.customer_id = customer_id
        self.on_receipt_preview = on_receipt_preview
        self.profile_data: Optional[Dict[str, Any]] = None

        self.title("Patient Clinical Profile & Medication History")
        self.geometry("920x680")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        self._build_layout()
        self._load_profile()

    def _build_layout(self):
        root = ctk.CTkFrame(self, fg_color="transparent")
        root.pack(fill="both", expand=True, padx=18, pady=14)
        root.grid_rowconfigure(3, weight=1)
        root.grid_columnconfigure(0, weight=1)

        # Header
        hdr = ctk.CTkFrame(root, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        left_h = ctk.CTkFrame(hdr, fg_color="transparent")
        left_h.pack(side="left", fill="x", expand=True, padx=14, pady=10)
        self.lbl_name = ctk.CTkLabel(left_h, text="Loading Patient Profile...", font=accessibility_manager.get_font(17, weight="bold"), text_color=Theme.TEXT_MAIN, anchor="w")
        self.lbl_name.pack(fill="x")
        self.lbl_meta = ctk.CTkLabel(left_h, text="Fetching records from FastAPI...", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED, anchor="w")
        self.lbl_meta.pack(fill="x", pady=(2, 0))
        self.lbl_allergy = ctk.CTkLabel(left_h, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT, anchor="w")
        self.lbl_allergy.pack(fill="x", pady=(2, 0))

        right_h = ctk.CTkFrame(hdr, fg_color="transparent")
        right_h.pack(side="right", padx=12, pady=10)
        ctk.CTkButton(right_h, text="Export History PDF", width=140, height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(11, weight="bold"), command=self._export_pdf).pack(side="left", padx=(0, 6))
        ctk.CTkButton(right_h, text="Close", width=70, height=34, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self.destroy).pack(side="left")

        # 4 Summary KPI Cards
        kpi = ctk.CTkFrame(root, fg_color="transparent")
        kpi.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.kpi_visits = StatCard(kpi, title="Pharmacy Visits", value="0", subtitle="Completed invoices", icon_name="receipt", variant="info")
        self.kpi_spent = StatCard(kpi, title="Total Billed", value="₹0.00", subtitle="Cumulative spend", icon_name="dollar", variant="primary")
        self.kpi_due = StatCard(kpi, title="Balance Due", value="₹0.00", subtitle="Outstanding amount", icon_name="alert", variant="warning")
        self.kpi_rx = StatCard(kpi, title="Prescriptions", value="0", subtitle="Clinical Rx records", icon_name="clipboard", variant="navy")
        ResponsiveGrid(kpi, [self.kpi_visits, self.kpi_spent, self.kpi_due, self.kpi_rx], max_cols=4)

        self.lbl_status = ctk.CTkLabel(root, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT, anchor="w")
        self.lbl_status.grid(row=2, column=0, sticky="ew", pady=(0, 4))

        # Tabs
        self.tabs = ctk.CTkTabview(
            root,
            fg_color=Theme.BG_CARD,
            segmented_button_fg_color=Theme.BG_MUTED,
            segmented_button_selected_color=Theme.PRIMARY,
            segmented_button_selected_hover_color=Theme.PRIMARY_HOVER,
            segmented_button_unselected_color=Theme.BG_MUTED,
            segmented_button_unselected_hover_color=Theme.SECONDARY_HOVER,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.tabs.grid(row=3, column=0, sticky="nsew")
        t_inv = self.tabs.add("Purchase Timeline & Invoices")
        t_med = self.tabs.add("Dispensed Medicine Records")
        t_rx = self.tabs.add("Prescriptions & Medical Notes")
        t_khata = self.tabs.add("Udhar Khata & Payments")

        t_inv.grid_rowconfigure(0, weight=1)
        t_inv.grid_columnconfigure(0, weight=1)
        self.tbl_invoices = DataTable(
            t_inv,
            columns=[
                {"key": "invoice_number", "title": "Invoice #", "weight": 2},
                {"key": "date_fmt", "title": "Date", "weight": 2},
                {"key": "payment_method", "title": "Method", "weight": 1},
                {"key": "total_fmt", "title": "Total", "weight": 1, "align": "e"},
                {"key": "paid_fmt", "title": "Paid", "weight": 1, "align": "e"},
                {"key": "due_fmt", "title": "Balance Due", "weight": 1, "align": "e"},
                {"key": "payment_status", "title": "Status", "weight": 1, "badge": True},
            ],
            actions=[{"icon": "Receipt", "width": 72, "command": self._preview_invoice}],
            page_size=8,
            empty_title="No Invoices",
            empty_desc="Patient has no prior billing invoices.",
        )
        self.tbl_invoices.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        t_med.grid_rowconfigure(0, weight=1)
        t_med.grid_columnconfigure(0, weight=1)
        self.tbl_medicines = DataTable(
            t_med,
            columns=[
                {"key": "date_fmt", "title": "Date", "weight": 1},
                {"key": "invoice_number", "title": "Invoice #", "weight": 2},
                {"key": "medicine_name", "title": "Medicine", "weight": 3},
                {"key": "batch_number", "title": "Batch #", "weight": 1},
                {"key": "quantity", "title": "Qty", "weight": 1, "align": "e"},
                {"key": "subtotal_fmt", "title": "Amount", "weight": 1, "align": "e"},
            ],
            page_size=10,
            empty_title="No Medicines Dispensed",
            empty_desc="Dispensed medicines appear here after billing.",
        )
        self.tbl_medicines.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        t_rx.grid_rowconfigure(1, weight=1)
        t_rx.grid_columnconfigure(0, weight=1)
        self.sec_clinical = SectionCard(t_rx, title="Clinical History & Emergency Contact", subtitle="Allergies and chronic conditions")
        self.sec_clinical.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        self.lbl_clinical_body = ctk.CTkLabel(self.sec_clinical.body, text="—", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MAIN, justify="left", anchor="w", wraplength=820)
        self.lbl_clinical_body.pack(fill="x")

        self.tbl_rx = DataTable(
            t_rx,
            columns=[
                {"key": "prescription_number", "title": "Rx #", "weight": 2},
                {"key": "prescription_date", "title": "Date", "weight": 1},
                {"key": "doctor_name", "title": "Doctor", "weight": 2},
                {"key": "diagnosis", "title": "Diagnosis", "weight": 3},
                {"key": "status", "title": "Status", "weight": 1, "badge": True},
            ],
            page_size=6,
            empty_title="No Prescriptions",
            empty_desc="No linked prescriptions found.",
        )
        self.tbl_rx.grid(row=1, column=0, sticky="nsew", padx=8, pady=(4, 8))

        t_khata.grid_rowconfigure(1, weight=1)
        t_khata.grid_columnconfigure(0, weight=1)
        k_bar = ctk.CTkFrame(t_khata, fg_color="transparent")
        k_bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        self.lbl_khata_due = ctk.CTkLabel(k_bar, text="Outstanding Credit (Khata): ₹0.00", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_khata_due.pack(side="left")
        ctk.CTkButton(k_bar, text="💳 Collect Khata Payment", height=32, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(11, weight="bold"), command=self._open_collect_khata_modal).pack(side="right")

        self.tbl_khata = DataTable(
            t_khata,
            columns=[
                {"key": "receipt_number", "title": "Receipt #", "weight": 2},
                {"key": "paid_at", "title": "Date / Time", "weight": 2},
                {"key": "payment_method", "title": "Tender", "weight": 1},
                {"key": "payment_reference", "title": "UTR / Ref", "weight": 2},
                {"key": "amount_fmt", "title": "Paid (₹)", "weight": 1, "align": "e"},
                {"key": "collected_by", "title": "Collected By", "weight": 1},
            ],
            page_size=8,
            empty_title="No Khata Repayments",
            empty_desc="Credit settlements & partial repayments will appear here.",
        )
        self.tbl_khata.grid(row=1, column=0, sticky="nsew", padx=8, pady=(4, 8))

    def _load_profile(self):
        def _fetch():
            prof = self.api_client.get_patient_profile(self.customer_id)
            try:
                khata = self.api_client.get_customer_credit_ledger(self.customer_id)
            except Exception:
                khata = {}
            return prof, khata

        run_in_background(
            _fetch,
            on_success=self._populate,
            on_error=lambda e: self.lbl_status.configure(text=f"Error loading profile: {e}", text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _populate(self, result):
        data, khata = result if isinstance(result, tuple) else (result, {})
        self.profile_data = data
        self.khata_data = khata or {}
        p = data.get("patient") or {}
        s = data.get("summary") or {}

        self.lbl_name.configure(text=f"{p.get('name', 'Patient')}  ({p.get('patient_code', 'PAT')})")
        age_str = f"{p.get('age')}y" if p.get("age") is not None else "Age —"
        self.lbl_meta.configure(
            text=f"{age_str} • {p.get('gender') or 'Unspecified'} • Phone: {p.get('phone') or '—'} • Email: {p.get('email') or '—'} • Addr: {p.get('address') or '—'}"
        )
        allergies = p.get("allergies")
        self.lbl_allergy.configure(
            text=f"⚠ ALLERGY ALERT: {allergies}" if allergies else "✓ No documented drug allergies",
            text_color=Theme.DANGER_TEXT if allergies else Theme.SUCCESS_TEXT,
        )

        self.kpi_visits.update_value(str(s.get("total_visits", 0)))
        self.kpi_spent.update_value(f"₹{float(s.get('total_spent', 0) or 0):,.2f}")
        self.kpi_due.update_value(f"₹{float(s.get('outstanding_balance', 0) or 0):,.2f}")
        self.kpi_rx.update_value(str(s.get("prescriptions_count", 0)))

        self.lbl_clinical_body.configure(
            text=f"Emergency Contact: {p.get('emergency_contact') or '—'}\nMedical History: {p.get('medical_history') or 'No chronic medical history documented.'}"
        )

        inv_rows = [
            {
                **r,
                "date_fmt": str(r.get("created_at", ""))[:16].replace("T", " "),
                "total_fmt": f"₹{float(r.get('total_amount', 0) or 0):,.2f}",
                "paid_fmt": f"₹{float(r.get('amount_paid', 0) or 0):,.2f}",
                "due_fmt": f"₹{float(r.get('balance_due', 0) or 0):,.2f}",
            }
            for r in data.get("invoices", [])
        ]
        self.tbl_invoices.set_data(inv_rows)

        med_rows = [
            {
                **m,
                "date_fmt": str(m.get("date", ""))[:10],
                "subtotal_fmt": f"₹{float(m.get('subtotal', 0) or 0):,.2f}",
            }
            for m in data.get("medicine_records", [])
        ]
        self.tbl_medicines.set_data(med_rows)
        self.tbl_rx.set_data(data.get("prescriptions") or [])
        if hasattr(self, "lbl_khata_due"):
            due_val = float((self.khata_data or {}).get("outstanding_balance", s.get("outstanding_balance", 0)) or 0)
            self.lbl_khata_due.configure(
                text=f"Outstanding Credit (Khata): ₹{due_val:,.2f}",
                text_color=Theme.DANGER_TEXT if due_val > 0 else Theme.SUCCESS_TEXT,
            )
        if hasattr(self, "tbl_khata"):
            self.tbl_khata.set_data([
                {
                    **kp,
                    "payment_reference": kp.get("payment_reference") or "—",
                    "amount_fmt": f"₹{float(kp.get('amount', 0) or 0):,.2f}",
                }
                for kp in ((self.khata_data or {}).get("payment_history") or [])
            ])

    def _open_collect_khata_modal(self):
        due_val = float((getattr(self, "khata_data", None) or {}).get("outstanding_balance", 0) or 0)
        if due_val <= 0:
            self.lbl_status.configure(text="✓ Patient has zero outstanding Khata credit balance.", text_color=Theme.SUCCESS_TEXT)
            return
        win = ctk.CTkToplevel(self)
        win.title("Collect Customer Khata Credit Payment")
        win.geometry("420x350")
        Theme.style_modal(win)
        win.grab_set()

        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=14)
        ctk.CTkLabel(box, text=f"Outstanding Khata Balance: ₹{due_val:,.2f}", font=accessibility_manager.get_font(14, weight="bold"), text_color=Theme.PRIMARY).pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(box, text="Amount Received (₹) *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        ent_amt = ctk.CTkEntry(box, height=32)
        ent_amt.insert(0, f"{due_val:.2f}")
        ent_amt.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(box, text="Tender Method *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        cmb_m = ctk.CTkOptionMenu(box, values=["Cash", "UPI", "Card", "Bank Transfer"], height=32)
        cmb_m.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(box, text="UTR / Reference (Required for Digital)", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        ent_ref = ctk.CTkEntry(box, placeholder_text="e.g. UPI4299018821", height=32)
        ent_ref.pack(fill="x", pady=(2, 8))

        lbl_e = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(10))
        lbl_e.pack(anchor="w")

        def _pay():
            try:
                amt = float(ent_amt.get().strip())
                res = self.api_client.record_customer_credit_payment(self.customer_id, {
                    "amount": amt,
                    "payment_method": cmb_m.get(),
                    "payment_reference": ent_ref.get().strip() or None,
                })
                win.destroy()
                self.lbl_status.configure(text=f"✓ Recorded {res.get('receipt_number')} (Remaining: ₹{float(res.get('remaining_balance', 0)):.2f})", text_color=Theme.SUCCESS_TEXT)
                self._load_profile()
            except Exception as exc:
                lbl_e.configure(text=str(exc).replace("RuntimeError: ", "")[:85])

        ctk.CTkButton(box, text="Confirm Khata Payment (FIFO)", height=36, fg_color=Theme.PRIMARY, command=_pay).pack(fill="x", pady=(8, 0))

    def _preview_invoice(self, row: Dict[str, Any]):
        if self.on_receipt_preview and row.get("id"):
            try:
                sale = self.api_client.get_sale(row["id"])
                self.on_receipt_preview(sale)
            except Exception as exc:
                self.lbl_status.configure(text=f"Unable to load invoice: {exc}", text_color=Theme.DANGER_TEXT)

    def _export_pdf(self):
        if not self.profile_data:
            return
        os.makedirs("exports/patients", exist_ok=True)
        code = (self.profile_data.get("patient") or {}).get("patient_code", "PATIENT")
        default_path = os.path.join("exports", "patients", f"{code}_history.pdf")
        out_path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialdir=os.path.join("exports", "patients"),
            initialfile=f"{code}_history.pdf",
            filetypes=[("PDF files", "*.pdf")],
        ) or default_path
        try:
            from app.utils.pdf_utils import generate_patient_history_pdf
            saved = generate_patient_history_pdf(self.profile_data, out_path)
            self.lbl_status.configure(text=f"✓ Patient report exported: {saved}", text_color=Theme.SUCCESS_TEXT)
        except Exception as exc:
            self.lbl_status.configure(text=f"PDF export error: {exc}", text_color=Theme.DANGER_TEXT)


class CustomerView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.customers_list: List[Dict[str, Any]] = []

        self._build_ui()
        self.load_customers()

    def _build_ui(self):
        self.page_header = PageHeader(
            self,
            title="Patient & Customer Directory",
            subtitle="Healthcare patient profiles, medical allergies, purchase timelines & balances",
            primary_text="+ Register Patient",
            primary_command=self._open_add_modal,
            on_refresh=self.load_customers,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.lbl_count = self.page_header.lbl_sub

        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=15, pady=(0, 10))
        self.card_total = StatCard(kpi_row, title="Registered Patients", value="0", subtitle="Active directory", icon_name="users", variant="primary")
        self.card_loyalty = StatCard(kpi_row, title="Allergy / Alert Profiles", value="0", subtitle="Clinical allergy noted", icon_name="alert", variant="warning")
        self.card_verified = StatCard(kpi_row, title="Loyalty & Verified", value="0", subtitle="Active reward/email profiles", icon_name="shield", variant="success")
        self._kpi_grid = ResponsiveGrid(kpi_row, [self.card_total, self.card_loyalty, self.card_verified], max_cols=3)

        search_bar = ctk.CTkFrame(self, fg_color="transparent")
        search_bar.pack(fill="x", padx=20, pady=(0, 10))

        self.search_entry = ctk.CTkEntry(
            search_bar,
            placeholder_text="Search patient by name, PAT code, phone number, or email...",
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.input_style(),
            font=accessibility_manager.get_font(12)
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_entry.bind("<KeyRelease>", lambda _e: self._on_search())

        self.include_archived_var = ctk.StringVar(value="Active Patients")
        ctk.CTkOptionMenu(
            search_bar,
            variable=self.include_archived_var,
            values=["Active Patients", "Include Archived"],
            width=155,
            height=36,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self.load_customers(),
        ).pack(side="right")

        self.columns = [
            {"key": "patient_code", "title": "Patient ID", "weight": 2, "align": "w"},
            {"key": "name", "title": "Patient Name", "weight": 3, "align": "w"},
            {"key": "age_gender", "title": "Age / Gender", "weight": 2, "align": "center"},
            {"key": "phone", "title": "Phone", "weight": 2, "align": "w"},
            {"key": "allergies", "title": "Allergies", "weight": 2, "align": "w"},
            {"key": "status_badge", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        actions = [
            {"icon": "Profile", "width": 64, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": lambda r: self._view_customer(r["_raw"])},
            {"icon": "Edit", "width": 50, "command": lambda r: self._open_edit_modal(r["_raw"])},
            {"icon": "Archive", "width": 66, "fg_color": Theme.DANGER_BG, "hover_color": "#FCA5A5", "text_color": Theme.DANGER_TEXT, "command": lambda r: self._archive_or_delete_customer(r["_raw"])},
        ]
        self.table = DataTable(self, columns=self.columns, actions=actions, page_size=12, empty_title="No Patient Records Found", empty_desc="Click '+ Register Patient' above to add a patient record.")
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 15))

    def load_customers(self):
        self.lbl_count.configure(text="Fetching patients from database...")
        self.table.show_loading(4)
        inc = self.include_archived_var.get() == "Include Archived"
        run_in_background(
            lambda: self.api_client.list_customers(include_inactive=inc),
            on_success=self._on_loaded,
            on_error=lambda err: self.lbl_count.configure(text=f"Error: {err}", text_color=Theme.DANGER_TEXT)
        )

    def _on_loaded(self, customers):
        self.customers_list = customers or []
        allergy_cnt = sum(1 for c in self.customers_list if c.get("allergies"))
        verified_cnt = sum(1 for c in self.customers_list if c.get("email") or int(c.get("loyalty_points", 0) or 0) > 0)
        self.card_total.update_value(str(len(self.customers_list)))
        self.card_loyalty.update_value(str(allergy_cnt))
        self.card_verified.update_value(str(verified_cnt))
        self.lbl_count.configure(text=f"Total: {len(self.customers_list)} patient records")
        self._on_search()

    def _on_search(self):
        query = self.search_entry.get().strip().lower()
        if not query:
            self._render_table(self.customers_list)
            return

        filtered = [
            c for c in self.customers_list
            if query in c.get("name", "").lower()
            or query in (c.get("patient_code") or "").lower()
            or query in (c.get("phone") or "").lower()
            or query in (c.get("email") or "").lower()
        ]
        self._render_table(filtered)

    def _render_table(self, data):
        rows = []
        for c in data:
            age = c.get("age")
            gender = c.get("gender") or ""
            age_gender = f"{age}y / {gender}".strip(" /") if age is not None or gender else "—"
            rows.append({
                "patient_code": c.get("patient_code") or "—",
                "name": c.get("name", ""),
                "age_gender": age_gender,
                "phone": c.get("phone") or "—",
                "allergies": c.get("allergies") or "None",
                "status_badge": "Active" if c.get("is_active", True) else "Archived",
                "_raw": c
            })
        self.table.set_data(rows)

    def _view_customer(self, customer):
        from app.ui.billing.billing_view import CustomerReceiptModal
        PatientProfileModal(
            self.winfo_toplevel(),
            self.api_client,
            str(customer["id"]),
            on_receipt_preview=lambda sale: CustomerReceiptModal(self.winfo_toplevel(), sale),
        )

    def _open_add_modal(self):
        CustomerModal(self.winfo_toplevel(), self.api_client, on_success=self.load_customers)

    def _open_edit_modal(self, customer):
        CustomerModal(self.winfo_toplevel(), self.api_client, customer=customer, on_success=self.load_customers)

    def _archive_or_delete_customer(self, customer):
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Archive Patient Record",
            message=f"Archive '{customer['name']}'? Archiving preserves billing invoices and prescription history safely.",
            confirm_text="Archive Patient",
            is_destructive=True,
            on_confirm=lambda: run_in_background(
                lambda: self.api_client.archive_customer(customer["id"]),
                on_success=lambda _: self.load_customers()
            )
        )

    def on_viewport_resize(self, width: int):
        if hasattr(self, "_kpi_grid"):
            self._kpi_grid.update_for_width(width)
