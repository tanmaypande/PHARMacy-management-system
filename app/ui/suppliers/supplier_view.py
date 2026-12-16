"""
Wholesale Pharmaceutical Suppliers Management View.
Integrated with live search, data table, add/edit modals, and accessibility standards.
"""
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.badge import StatusBadge
from app.ui.components.dialogs import ConfirmDialog, DetailModal
from app.ui.components.data_table import DataTable
from app.ui.components.stat_card import StatCard
from app.ui.components.ui_primitives import PageHeader, ResponsiveGrid
from app.ui.components.validated_inputs import MobileNumberEntry


class SupplierModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, supplier=None, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.supplier = supplier
        self.on_success = on_success

        self.title("Edit Supplier" if supplier else "Register New Supplier")
        self.geometry("500x560")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()

    def _build_form(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=20)

        title = "Edit Supplier Details" if self.supplier else "Register Pharmaceutical Distributor"
        ctk.CTkLabel(
            container,
            text=title,
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", pady=(0, 2))

        ctk.CTkLabel(
            container,
            text="Licensed wholesale vendor for inbound batch procurement",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        ).pack(anchor="w", pady=(0, 14))

        # Name
        ctk.CTkLabel(container, text="Supplier Company Name *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_name = ctk.CTkEntry(container, placeholder_text="e.g. Apex Pharma Distributors", height=36)
        self.entry_name.pack(fill="x", pady=(2, 8))
        if self.supplier:
            self.entry_name.insert(0, self.supplier.get("name", ""))

        # Contact Person & Phone
        row = ctk.CTkFrame(container, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))

        c1 = ctk.CTkFrame(row, fg_color="transparent")
        c1.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(c1, text="Contact Person", font=accessibility_manager.get_font(12)).pack(anchor="w")
        self.entry_contact = ctk.CTkEntry(c1, placeholder_text="e.g. Rajesh Kumar", height=36)
        self.entry_contact.pack(fill="x", pady=(2, 0))
        if self.supplier and self.supplier.get("contact_person"):
            self.entry_contact.insert(0, self.supplier["contact_person"])

        c2 = ctk.CTkFrame(row, fg_color="transparent")
        c2.pack(side="right", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(c2, text="Mobile Number (10 digits)", font=accessibility_manager.get_font(12)).pack(anchor="w")
        self.entry_phone = MobileNumberEntry(
            c2,
            placeholder_text="e.g. 9876500000",
            height=36,
            required=False,
            field_label="Supplier mobile number",
        )
        self.entry_phone.pack(fill="x", pady=(2, 0))
        if self.supplier and self.supplier.get("phone"):
            self.entry_phone.set_value(self.supplier["phone"])

        # Email
        ctk.CTkLabel(container, text="Email Address", font=accessibility_manager.get_font(12)).pack(anchor="w")
        self.entry_email = ctk.CTkEntry(container, placeholder_text="e.g. orders@apexpharma.com", height=36)
        self.entry_email.pack(fill="x", pady=(2, 8))
        if self.supplier and self.supplier.get("email"):
            self.entry_email.insert(0, self.supplier["email"])

        # Address
        ctk.CTkLabel(container, text="Warehouse / Depot Address", font=accessibility_manager.get_font(12)).pack(anchor="w")
        self.entry_addr = ctk.CTkEntry(container, placeholder_text="e.g. Plot 42, Pharma Industrial Estate", height=36, **Theme.input_style())
        self.entry_addr.pack(fill="x", pady=(2, 8))
        if self.supplier and self.supplier.get("address"):
            self.entry_addr.insert(0, self.supplier["address"])

        # GSTIN & Drug License #
        reg_row = ctk.CTkFrame(container, fg_color="transparent")
        reg_row.pack(fill="x", pady=(0, 10))
        g1 = ctk.CTkFrame(reg_row, fg_color="transparent")
        g1.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(g1, text="GSTIN", font=accessibility_manager.get_font(12)).pack(anchor="w")
        self.entry_gstin = ctk.CTkEntry(g1, placeholder_text="e.g. 27ABCDE1234F1Z5", height=36, **Theme.input_style())
        self.entry_gstin.pack(fill="x", pady=(2, 0))
        if self.supplier and self.supplier.get("gstin"):
            self.entry_gstin.insert(0, self.supplier["gstin"])

        g2 = ctk.CTkFrame(reg_row, fg_color="transparent")
        g2.pack(side="right", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(g2, text="Wholesale Drug License #", font=accessibility_manager.get_font(12)).pack(anchor="w")
        self.entry_dl = ctk.CTkEntry(g2, placeholder_text="e.g. DL-20B-2026-091", height=36, **Theme.input_style())
        self.entry_dl.pack(fill="x", pady=(2, 0))
        if self.supplier and self.supplier.get("drug_license_number"):
            self.entry_dl.insert(0, self.supplier["drug_license_number"])

        self.lbl_err = ctk.CTkLabel(container, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        self.lbl_err.pack(anchor="w", pady=(0, 8))
        self.entry_phone.set_error_label(self.lbl_err)

        btn_box = ctk.CTkFrame(container, fg_color="transparent")
        btn_box.pack(fill="x")

        self.btn_save = ctk.CTkButton(
            btn_box,
            text="Save Supplier",
            height=38,
            fg_color=Theme.PRIMARY,
            command=self._save
        )
        self.btn_save.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            btn_box,
            text="Cancel",
            height=38,
            fg_color=Theme.SECONDARY,
            text_color=Theme.SECONDARY_TEXT,
            command=self.destroy
        ).pack(side="right", padx=(6, 0))

    def _save(self):
        name = self.entry_name.get().strip()
        if not name:
            self.lbl_err.configure(text="Supplier company name is required.")
            return
        ok_ph, phone_val, _ = self.entry_phone.validate(required=False)
        if not ok_ph:
            return

        payload = {
            "name": name,
            "contact_person": self.entry_contact.get().strip() or None,
            "phone": phone_val,
            "email": self.entry_email.get().strip() or None,
            "address": self.entry_addr.get().strip() or None,
            "gstin": self.entry_gstin.get().strip() or None,
            "drug_license_number": self.entry_dl.get().strip() or None,
            "is_active": True
        }

        self.btn_save.configure(state="disabled", text="Saving...")

        def _do():
            if self.supplier:
                return self.api_client.update_supplier(self.supplier["id"], payload)
            else:
                return self.api_client.create_supplier(payload)

        run_in_background(
            _do,
            on_success=lambda _: self._on_done(),
            on_error=lambda err: self._on_err(err)
        )

    def _on_done(self):
        if self.on_success:
            self.on_success()
        self.destroy()

    def _on_err(self, err):
        self.btn_save.configure(state="normal", text="Save Supplier")
        self.lbl_err.configure(text=str(err).replace("RuntimeError: ", ""))


class SupplierView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.suppliers_list = []

        self._build_ui()
        self.load_suppliers()

    def _build_ui(self):
        self.page_header = PageHeader(
            self,
            title="Wholesale Pharmaceutical Suppliers",
            subtitle="Manage verified drug distributors, procurement contacts & depot addresses",
            primary_text="+ New Supplier",
            primary_command=self._open_add_modal,
            on_refresh=self.load_suppliers,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.lbl_count = self.page_header.lbl_sub

        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=15, pady=(0, 10))
        self.card_total = StatCard(kpi_row, title="Total Suppliers", value="0", subtitle="Registered distributors", icon_name="truck", variant="primary")
        self.card_active = StatCard(kpi_row, title="Active Partners", value="0", subtitle="Verified for PO issue", icon_name="shield", variant="success")
        self.card_emails = StatCard(kpi_row, title="Portal Contacts", value="0", subtitle="With verified email", icon_name="users", variant="info")
        self._kpi_grid = ResponsiveGrid(kpi_row, [self.card_total, self.card_active, self.card_emails], max_cols=3)

        search_bar = ctk.CTkFrame(self, fg_color="transparent")
        search_bar.pack(fill="x", padx=20, pady=(0, 10))

        self.search_entry = ctk.CTkEntry(
            search_bar,
            placeholder_text="Search supplier by name, contact person, email or phone...",
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<KeyRelease>", lambda _e: self._on_search())

        self.columns = [
            {"key": "name", "title": "Supplier Name", "weight": 3, "align": "w"},
            {"key": "contact_person", "title": "Contact Person", "weight": 2, "align": "w"},
            {"key": "phone", "title": "Phone", "weight": 2, "align": "w"},
            {"key": "email", "title": "Email", "weight": 2, "align": "w"},
            {"key": "address", "title": "Depot Address", "weight": 3, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        actions = [
            {"icon": "View", "width": 52, "command": lambda r: self._view_supplier(r["_raw"])},
            {"icon": "Ledger", "width": 62, "command": lambda r: self._view_ledger(r["_raw"])},
            {"icon": "OTIF", "width": 56, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": lambda r: self._view_scorecard(r["_raw"])},
            {"icon": "Edit", "width": 50, "command": lambda r: self._open_edit_modal(r["_raw"])},
            {"icon": "Delete", "width": 58, "fg_color": Theme.DANGER_BG, "hover_color": "#FCA5A5", "text_color": Theme.DANGER_TEXT, "command": lambda r: self._delete_supplier(r["_raw"])},
        ]
        self.table = DataTable(self, columns=self.columns, actions=actions, page_size=12, empty_title="No Suppliers Registered", empty_desc="Click '+ New Supplier' above to add a pharmaceutical distributor.")
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 15))

    def load_suppliers(self):
        self.lbl_count.configure(text="Fetching suppliers from database...")
        self.table.show_loading(4)
        run_in_background(
            lambda: self.api_client.list_suppliers(),
            on_success=self._on_loaded,
            on_error=lambda err: self.lbl_count.configure(text=f"Error: {err}")
        )

    def _on_loaded(self, suppliers):
        self.suppliers_list = suppliers or []
        active_cnt = sum(1 for s in self.suppliers_list if s.get("is_active", True))
        email_cnt = sum(1 for s in self.suppliers_list if s.get("email"))
        self.card_total.update_value(str(len(self.suppliers_list)))
        self.card_active.update_value(str(active_cnt))
        self.card_emails.update_value(str(email_cnt))
        self.lbl_count.configure(text=f"Total: {len(self.suppliers_list)} verified distributors")
        self._render_table(self.suppliers_list)

    def _on_search(self):
        query = self.search_entry.get().strip().lower()
        if not query:
            self._render_table(self.suppliers_list)
            return

        filtered = [
            s for s in self.suppliers_list
            if query in s.get("name", "").lower()
            or query in (s.get("contact_person") or "").lower()
            or query in (s.get("phone") or "").lower()
            or query in (s.get("email") or "").lower()
        ]
        self._render_table(filtered)

    def _render_table(self, data):
        rows = []
        for s in data:
            rows.append({
                "name": s.get("name", ""),
                "contact_person": s.get("contact_person") or "—",
                "phone": s.get("phone") or "—",
                "email": s.get("email") or "—",
                "address": s.get("address") or "—",
                "status": "Active" if s.get("is_active", True) else "Inactive",
                "_raw": s
            })
        self.table.set_data(rows)

    def _view_supplier(self, supplier):
        DetailModal(
            self.winfo_toplevel(),
            title=supplier.get("name", "Supplier"),
            subtitle="Wholesale Pharmaceutical Distributor Record",
            data_dict={
                "Company Name": supplier.get("name"),
                "Contact Person": supplier.get("contact_person") or "—",
                "Phone": supplier.get("phone") or "—",
                "Email": supplier.get("email") or "—",
                "Address": supplier.get("address") or "—",
                "GSTIN": supplier.get("gstin") or "—",
                "Drug License #": supplier.get("drug_license_number") or "—",
                "Status": "Active" if supplier.get("is_active", True) else "Inactive",
                "Supplier ID": supplier.get("id"),
            }
        )

    def _view_ledger(self, supplier):
        def _fetch():
            return self.api_client.get_supplier_ledger(supplier["id"])

        def _show(ledger):
            data = {
                "Supplier": ledger.get("supplier_name"),
                "GSTIN": ledger.get("gstin") or "—",
                "Drug License #": ledger.get("drug_license_number") or "—",
                "Inbound Invoices": str(ledger.get("total_purchases_count", 0)),
                "Wholesale POs": str(ledger.get("total_pos_count", 0)),
                "Total Billed": f"₹{float(ledger.get('total_billed', 0)):,.2f}",
                "Total Paid": f"₹{float(ledger.get('total_paid', 0)):,.2f}",
                "Outstanding Balance Due": f"₹{float(ledger.get('balance_due', 0)):,.2f}",
            }
            DetailModal(
                self.winfo_toplevel(),
                title=f"Accounts Payable Ledger — {supplier.get('name')}",
                subtitle="Purchase summary & supplier outstanding balance",
                data_dict=data,
            )

        run_in_background(
            _fetch,
            on_success=_show,
            on_error=lambda err: self.lbl_count.configure(text=f"Ledger error: {err}", text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _view_scorecard(self, supplier):
        def _fetch():
            return self.api_client.get_supplier_scorecard(supplier["id"])

        def _show(sc):
            data = {
                "Supplier": sc.get("supplier_name"),
                "Performance Grade": sc.get("overall_grade", "N/A"),
                "Total POs / Received": f"{sc.get('total_orders', 0)} / {sc.get('received_orders', 0)}",
                "OTIF Composite Rate": f"{sc.get('otif_score_pct', 0)}% ({sc.get('otif_orders', 0)} POs)",
                "On-Time Delivery Rate": f"{sc.get('on_time_rate_pct', 0)}% (Avg Delay: {sc.get('avg_delay_days', 0)}d)",
                "In-Full Fill Rate": f"{sc.get('in_full_rate_pct', 0)}% (Short Qty: {sc.get('short_quantity_units', 0)}u)",
                "Quality Return Incidents": f"{sc.get('quality_returns_count', 0)} ({sc.get('quality_returned_units', 0)}u / ₹{float(sc.get('quality_defect_value', 0)):,.2f})",
                "Quality Acceptance Score": f"{sc.get('quality_score_pct', 100.0)}%",
            }
            DetailModal(
                self.winfo_toplevel(),
                title=f"Supplier OTIF Performance Scorecard — {supplier.get('name')}",
                subtitle="On-Time In-Full delivery reliability, short shipments & quality returns",
                data_dict=data,
            )

        run_in_background(
            _fetch,
            on_success=_show,
            on_error=lambda err: self.lbl_count.configure(text=f"Scorecard error: {err}", text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _open_add_modal(self):
        SupplierModal(self.winfo_toplevel(), self.api_client, on_success=self.load_suppliers)

    def _open_edit_modal(self, supplier):
        SupplierModal(self.winfo_toplevel(), self.api_client, supplier=supplier, on_success=self.load_suppliers)

    def _delete_supplier(self, supplier):
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Delete Supplier",
            message=f"Are you sure you want to delete supplier '{supplier['name']}'?",
            confirm_text="Delete",
            is_destructive=True,
            on_confirm=lambda: run_in_background(
                lambda: self.api_client.delete_supplier(supplier["id"]),
                on_success=lambda _: self.load_suppliers()
            )
        )

    def on_viewport_resize(self, width: int):
        if hasattr(self, "_kpi_grid"):
            self._kpi_grid.update_for_width(width)
