import customtkinter as ctk
from typing import Dict, Any, List, Optional, Callable
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.components.stat_card import StatCard
from app.ui.components.data_table import DataTable
from app.ui.billing.billing_view import CustomerReceiptModal
from app.client.api_client import APIClient


class CustomerPortalView(ctk.CTkFrame):
    """
    Panel 6/7: Customer / Patient Portal
    Strictly scoped to the logged-in customer's own account & assigned pharmacy:
    Personal Dashboard, Loyalty Points, Profile Editor, Available Pharmacy Catalog,
    Prescription Upload & Status Tracking, and Downloadable/Printable Invoices.
    """
    def __init__(self, parent, api_client: APIClient, initial_tab: Optional[str] = None):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.initial_tab = initial_tab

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

        # 1. Header Banner
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "MediCare Pharmacy")
        cust_name = user.get("full_name", "Patient")

        ctk.CTkLabel(
            header,
            text=f"👤 {cust_name} — Patient Portal ({pharm_name})",
            font=accessibility_manager.get_font(18, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(side="left")

        actions_box = ctk.CTkFrame(header, fg_color="transparent")
        actions_box.pack(side="right")

        ctk.CTkButton(
            actions_box,
            text="📋 Upload Prescription",
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._open_upload_modal
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions_box,
            text="↻ Refresh",
            width=80,
            font=accessibility_manager.get_font(12),
            fg_color=Theme.BG_MUTED,
            text_color=Theme.TEXT_MAIN,
            command=self.load_data
        ).pack(side="left")

        # 2. KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))
        for col in range(4):
            self.kpi_frame.grid_columnconfigure(col, weight=1)

        self.card_rx = StatCard(self.kpi_frame, title="My Prescriptions", value="0", subtitle="Uploaded / verified", icon="📋")
        self.card_rx.grid(row=0, column=0, sticky="nsew", padx=5)

        self.card_orders = StatCard(self.kpi_frame, title="Total Purchases", value="0", subtitle="Completed orders", icon="🧾")
        self.card_orders.grid(row=0, column=1, sticky="nsew", padx=5)

        self.card_spend = StatCard(self.kpi_frame, title="Total Spend", value="₹0.00", subtitle="Cumulative invoices", icon="💳")
        self.card_spend.grid(row=0, column=2, sticky="nsew", padx=5)

        self.card_loyalty = StatCard(self.kpi_frame, title="Loyalty Points", value="0", subtitle="Reward balance", icon="🌟")
        self.card_loyalty.grid(row=0, column=3, sticky="nsew", padx=5)

        # 3. Tab Navigation
        self.tabview = ctk.CTkTabview(self, fg_color=Theme.BG_CARD, corner_radius=12)
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 18))

        self.tab_overview = self.tabview.add("Dashboard & Catalog")
        self.tab_profile = self.tabview.add("My Profile")
        self.tab_prescriptions = self.tabview.add("My Prescriptions")
        self.tab_invoices = self.tabview.add("My Orders & Invoices")
        self.tab_contact = self.tabview.add("Contact Pharmacy")

        self._build_catalog_tab()
        self._build_profile_tab()
        self._build_prescriptions_tab()
        self._build_invoices_tab()
        self._build_contact_tab()

    def _build_catalog_tab(self):
        tab = self.tab_overview
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        search_bar = ctk.CTkFrame(tab, fg_color="transparent")
        search_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 10))

        ctk.CTkLabel(search_bar, text="Search Assigned Pharmacy Catalog:", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=(0, 8))
        self.txt_catalog_search = ctk.CTkEntry(search_bar, placeholder_text="Enter Brand or Generic Name (e.g. Paracetamol)...", width=320)
        self.txt_catalog_search.pack(side="left", padx=(0, 8))
        self.txt_catalog_search.bind("<Return>", lambda e: self.load_data())

        ctk.CTkButton(
            search_bar,
            text="🔍 Search Catalog",
            width=120,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            command=self.load_data
        ).pack(side="left")

        cols = [
            {"key": "name", "title": "Medicine Trade Name", "weight": 3, "align": "w"},
            {"key": "generic_name", "title": "Active Ingredient", "weight": 2, "align": "w"},
            {"key": "category", "title": "Therapeutic Class", "weight": 2, "align": "w"},
            {"key": "price", "title": "Price / Unit (₹)", "weight": 1, "align": "e"},
            {"key": "rx_flag", "title": "Prescription Needed?", "weight": 2, "align": "center"},
            {"key": "stock_status", "title": "Availability", "weight": 1, "align": "center"},
        ]
        self.tbl_catalog = DataTable(tab, columns=cols)
        self.tbl_catalog.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_profile_tab(self):
        tab = self.tab_profile
        box = ctk.CTkFrame(tab, fg_color=Theme.BG_MUTED, corner_radius=10)
        box.pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(box, text="👤 Personal Account & Loyalty Details", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(16, 10))

        self.txt_prof_name = self._make_input(box, "Full Name", "")
        self.txt_prof_phone = self._make_input(box, "Phone Number", "")
        self.txt_prof_email = self._make_input(box, "Email Address", "")
        self.txt_prof_addr = self._make_input(box, "Delivery / Residential Address", "")

        self.lbl_prof_meta = ctk.CTkLabel(box, text="Loyalty Points: 0", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.PRIMARY)
        self.lbl_prof_meta.pack(anchor="w", padx=20, pady=(6, 4))

        self.lbl_prof_msg = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_prof_msg.pack(anchor="w", padx=20)

        ctk.CTkButton(
            box,
            text="Save My Profile",
            height=36,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            command=self._save_profile
        ).pack(anchor="e", padx=20, pady=(6, 16))

    def _build_prescriptions_tab(self):
        tab = self.tab_prescriptions
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "rx_number", "title": "Rx Reference", "weight": 2, "align": "w"},
            {"key": "doctor_name", "title": "Prescribing Doctor", "weight": 2, "align": "w"},
            {"key": "status", "title": "Verification Status", "weight": 2, "align": "center"},
            {"key": "notes", "title": "Medications & Dosage", "weight": 3, "align": "w"},
            {"key": "dispensing_notes", "title": "Pharmacist Feedback", "weight": 3, "align": "w"},
            {"key": "created_at", "title": "Uploaded Date", "weight": 2, "align": "center"},
        ]
        self.tbl_prescriptions = DataTable(tab, columns=cols)
        self.tbl_prescriptions.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_invoices_tab(self):
        tab = self.tab_invoices
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 10))
        ctk.CTkLabel(toolbar, text="My Purchase History & Printable Invoices", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")

        cols = [
            {"key": "sale_date", "title": "Invoice Date", "weight": 2, "align": "center"},
            {"key": "invoice_number", "title": "Invoice Number", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Total Paid (₹)", "weight": 1, "align": "e"},
            {"key": "payment_method", "title": "Payment Mode", "weight": 1, "align": "center"},
            {"key": "payment_status", "title": "Payment Status", "weight": 1, "align": "center"},
            {"key": "items_count", "title": "Items", "weight": 1, "align": "center"},
        ]
        actions = [
            {"icon": "🧾 View Invoice", "width": 100, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._view_invoice}
        ]
        self.tbl_invoices = DataTable(tab, columns=cols, actions=actions)
        self.tbl_invoices.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_contact_tab(self):
        tab = self.tab_contact
        tab.grid_columnconfigure(0, weight=1)

        container = ctk.CTkFrame(tab, fg_color=Theme.BG_MUTED, corner_radius=10, width=540)
        container.pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(container, text="💬 Contact Pharmacy Dispensary / Submit Inquiry", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(16, 10))

        self.txt_contact_name = self._make_input(container, "Your Name *", "")
        self.txt_contact_email = self._make_input(container, "Email Address *", "")
        self.txt_contact_subj = self._make_input(container, "Inquiry Subject *", "Question about dosage / refill")

        ctk.CTkLabel(container, text="Message / Details *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_contact_msg = ctk.CTkTextbox(container, height=90, font=accessibility_manager.get_font(12))
        self.txt_contact_msg.pack(fill="x", padx=20, pady=(0, 10))

        self.lbl_contact_res = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_contact_res.pack(pady=2)

        ctk.CTkButton(
            container,
            text="Transmit Inquiry to Dispensary",
            height=36,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit_contact_ticket
        ).pack(anchor="e", padx=20, pady=(6, 16))

    def _make_input(self, parent, label: str, val: str):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        entry = ctk.CTkEntry(parent, height=32, font=accessibility_manager.get_font(12))
        entry.pack(fill="x", padx=20, pady=(0, 4))
        if val:
            entry.insert(0, val)
        return entry

    def load_data(self):
        try:
            metrics = self.api_client.get_customer_dashboard()
            self.card_rx.update_value(str(metrics.get("active_prescriptions", 0)))
            self.card_orders.update_value(str(metrics.get("completed_orders", 0)))
            self.card_spend.update_value(f"₹{metrics.get('total_spent', 0):,.2f}")
            self.card_loyalty.update_value(str(metrics.get("loyalty_points", 0)))

            # Profile
            prof = self.api_client.get_customer_profile()
            self.txt_prof_name.delete(0, "end")
            self.txt_prof_name.insert(0, prof.get("name", ""))
            self.txt_prof_phone.delete(0, "end")
            self.txt_prof_phone.insert(0, prof.get("phone", ""))
            self.txt_prof_email.delete(0, "end")
            self.txt_prof_email.insert(0, prof.get("email", ""))
            self.txt_prof_addr.delete(0, "end")
            self.txt_prof_addr.insert(0, prof.get("address", ""))
            self.lbl_prof_meta.configure(
                text=f"🌟 Loyalty Balance: {prof.get('loyalty_points', 0)} pts  •  Pharmacy: {prof.get('pharmacy_name', '')}  •  Member Since: {prof.get('member_since', '')}"
            )
            if not self.txt_contact_name.get():
                self.txt_contact_name.insert(0, prof.get("name", ""))
            if not self.txt_contact_email.get():
                self.txt_contact_email.insert(0, prof.get("email", ""))

            # Catalog (pharmacy-scoped!)
            search = self.txt_catalog_search.get().strip() or None
            catalog = self.api_client.get_customer_catalog(search=search)
            catalog_rows = []
            for item in catalog:
                rx_text = "⚠️ YES (Doctor Rx)" if item.get("prescription_required") else "🟢 NO (OTC)"
                stock_text = "🟢 In Stock" if item.get("in_stock") else "🔴 Out of Stock"
                catalog_rows.append({
                    "name": item.get("name"),
                    "generic_name": item.get("generic_name"),
                    "category": item.get("category"),
                    "price": f"₹{item.get('price', 0):.2f}",
                    "rx_flag": rx_text,
                    "stock_status": stock_text
                })
            self.tbl_catalog.set_data(catalog_rows)

            rxs = self.api_client.list_my_prescriptions()
            self.tbl_prescriptions.set_data(rxs)

            invoices = self.api_client.list_my_orders()
            self.tbl_invoices.set_data([
                {**inv, "total_amount": f"₹{inv.get('total_amount', 0):,.2f}"}
                for inv in invoices
            ])
        except Exception:
            pass

    def _save_profile(self):
        try:
            self.api_client.update_customer_profile({
                "name": self.txt_prof_name.get().strip(),
                "phone": self.txt_prof_phone.get().strip(),
                "email": self.txt_prof_email.get().strip(),
                "address": self.txt_prof_addr.get().strip()
            })
            self.lbl_prof_msg.configure(text="✓ Profile updated successfully.", text_color=Theme.SUCCESS_TEXT)
            self.load_data()
        except Exception as e:
            self.lbl_prof_msg.configure(text=str(e)[:60], text_color=Theme.DANGER_TEXT)

    def _view_invoice(self, row: Dict[str, Any]):
        sale_id = row.get("id")
        if not sale_id:
            return
        try:
            detail = self.api_client.get_my_invoice_detail(sale_id)
            CustomerReceiptModal(self.winfo_toplevel(), detail)
        except Exception:
            pass

    def _open_upload_modal(self):
        UploadPrescriptionModal(self.winfo_toplevel(), self.api_client, on_uploaded=self.load_data)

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

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text="📋 Upload Prescription for Verification", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 12))

        ctk.CTkLabel(container, text="Prescribing Doctor Name *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_doc = ctk.CTkEntry(container, placeholder_text="e.g. Dr. Ramesh Gupta", height=32, font=accessibility_manager.get_font(12))
        self.txt_doc.pack(fill="x", padx=24, pady=(0, 8))

        ctk.CTkLabel(container, text="Medical Council Reg # (Optional)", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_reg = ctk.CTkEntry(container, placeholder_text="e.g. MCI-98112", height=32, font=accessibility_manager.get_font(12))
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
