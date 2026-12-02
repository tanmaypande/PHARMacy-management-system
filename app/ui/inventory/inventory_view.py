"""
Batch Inventory Management View.
Integrated with responsive DataTable, segmented filters, pagination, DetailModal, and BatchModal with TQM date validation.
"""
import csv
import os
import threading
from datetime import date
from tkinter import filedialog
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.badge import StatusBadge
from app.ui.components.dialogs import DetailModal
from app.ui.components.data_table import DataTable
from app.ui.components.stat_card import StatCard
from app.ui.components.ui_primitives import PageHeader, ResponsiveGrid


class BatchModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.on_success = on_success
        self.medicines_map = {}

        self.title("Receive Inventory Batch")
        self.geometry("500x600")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()
        self._load_medicines()

    def _build_form(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=28, pady=20)

        ctk.CTkLabel(
            container,
            text="Receive Inventory Batch",
            font=accessibility_manager.get_font(18, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", pady=(0, 2))

        ctk.CTkLabel(
            container,
            text="TQM Control: Verifies expiry dates and records physical lots into stock",
            font=accessibility_manager.get_font(12),
            text_color=Theme.TEXT_MUTED
        ).pack(anchor="w", pady=(0, 14))

        # Target Medicine
        ctk.CTkLabel(container, text="Target Medicine Product *", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.med_var = ctk.StringVar(value="Loading medicines...")
        self.med_opt = ctk.CTkOptionMenu(container, variable=self.med_var, values=["Loading..."], height=38, **Theme.option_menu_style(), font=accessibility_manager.get_font(13))
        self.med_opt.pack(fill="x", pady=(2, 8))

        # Batch Number
        ctk.CTkLabel(container, text="Batch / Lot Number *", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_batch = ctk.CTkEntry(container, placeholder_text="e.g. LOT-2026-A1", height=38, **Theme.input_style(), font=accessibility_manager.get_font(13))
        self.entry_batch.pack(fill="x", pady=(2, 8))

        # Expiry Date
        ctk.CTkLabel(container, text="Expiry Date * (YYYY-MM-DD)", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_exp = ctk.CTkEntry(container, placeholder_text="e.g. 2027-12-31", height=38, **Theme.input_style(), font=accessibility_manager.get_font(13))
        self.entry_exp.pack(fill="x", pady=(2, 8))

        # Quantity
        ctk.CTkLabel(container, text="Received Quantity (Units) *", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_qty = ctk.CTkEntry(container, placeholder_text="e.g. 100", height=38, border_color=Theme.BORDER, font=accessibility_manager.get_font(13))
        self.entry_qty.pack(fill="x", pady=(2, 8))

        # Pricing Row
        row = ctk.CTkFrame(container, fg_color="transparent")
        row.pack(fill="x", pady=(0, 10))

        col_cost = ctk.CTkFrame(row, fg_color="transparent")
        col_cost.pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkLabel(col_cost, text="Cost Price (₹)", font=accessibility_manager.get_font(13), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_cost = ctk.CTkEntry(col_cost, placeholder_text="0.00", height=38, border_color=Theme.BORDER, font=accessibility_manager.get_font(13))
        self.entry_cost.pack(fill="x", pady=(2, 0))

        col_sell = ctk.CTkFrame(row, fg_color="transparent")
        col_sell.pack(side="right", expand=True, fill="x", padx=(6, 0))
        ctk.CTkLabel(col_sell, text="Retail Selling Price (₹)", font=accessibility_manager.get_font(13), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_sell = ctk.CTkEntry(col_sell, placeholder_text="0.00", height=38, border_color=Theme.BORDER, font=accessibility_manager.get_font(13))
        self.entry_sell.pack(fill="x", pady=(2, 0))

        self.lbl_error = ctk.CTkLabel(container, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(12))
        self.lbl_error.pack(anchor="w", pady=(0, 10))

        # Buttons
        btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        btn_frame.pack(fill="x")

        self.btn_save = ctk.CTkButton(
            btn_frame,
            text="Commit Batch to Stock",
            height=40,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._save,
            font=accessibility_manager.get_font(13, weight="bold")
        )
        self.btn_save.pack(side="left", expand=True, fill="x", padx=(0, 10))

        ctk.CTkButton(
            btn_frame,
            text="Cancel (Esc)",
            height=40,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            command=self.destroy,
            font=accessibility_manager.get_font(13)
        ).pack(side="right", padx=(10, 0))

    def _load_medicines(self):
        run_in_background(
            lambda: self.api_client.list_medicines(is_active=True),
            on_success=self._populate_medicines,
            on_error=lambda e: self._on_err(f"Failed loading medicines: {e}")
        )

    def _populate_medicines(self, medicines):
        if not medicines:
            self.med_opt.configure(values=["No active medicines in formulary"])
            self.med_var.set("No active medicines in formulary")
            return

        self.medicines_map = {f"{m['name']} ({m['medicine_code']})": m["id"] for m in medicines}
        med_names = list(self.medicines_map.keys())
        self.med_opt.configure(values=med_names)
        self.med_var.set(med_names[0])

    def _save(self):
        med_key = self.med_var.get()
        batch_no = self.entry_batch.get().strip().upper()
        exp_str = self.entry_exp.get().strip()
        qty_str = self.entry_qty.get().strip()
        cost_str = self.entry_cost.get().strip() or "0.00"
        sell_str = self.entry_sell.get().strip() or "0.00"

        if med_key not in self.medicines_map:
            self.lbl_error.configure(text="Please select an active medicine.")
            return

        if not batch_no or not exp_str or not qty_str:
            self.lbl_error.configure(text="Batch number, expiry date, and quantity are required.")
            return

        try:
            exp_date = date.fromisoformat(exp_str)
            if exp_date <= date.today():
                self.lbl_error.configure(text="TQM Poka-Yoke: Expiry date must be strictly in the future.")
                return
        except ValueError:
            self.lbl_error.configure(text="Invalid expiry date format. Use YYYY-MM-DD.")
            return

        try:
            qty = int(qty_str)
            if qty <= 0:
                self.lbl_error.configure(text="Quantity must be greater than zero.")
                return
        except ValueError:
            self.lbl_error.configure(text="Quantity must be a valid whole number.")
            return

        payload = {
            "medicine_id": self.medicines_map[med_key],
            "batch_number": batch_no,
            "expiry_date": exp_str,
            "quantity": qty,
            "cost_price": cost_str,
            "selling_price": sell_str
        }

        self.btn_save.configure(state="disabled", text="Committing Batch...")
        self.lbl_error.configure(text="")

        run_in_background(
            lambda: self.api_client.create_batch(payload),
            on_success=lambda _: self._on_done(),
            on_error=self._on_err
        )

    def _on_done(self):
        if self.on_success:
            self.on_success()
        self.destroy()

    def _on_err(self, msg: Any):
        self.btn_save.configure(state="normal", text="Commit Batch to Stock")
        clean_msg = str(msg).replace("RuntimeError: ", "")
        self.lbl_error.configure(text=clean_msg)


class StockAdjustModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, batch: Dict[str, Any], on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.batch = batch
        self.on_success = on_success

        self.title(f"Adjust Stock — {batch.get('batch_number', 'Batch')}")
        self.geometry("440x360")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=24, pady=18)

        ctk.CTkLabel(box, text="Stock Level Adjustment", font=accessibility_manager.get_font(17, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(
            box,
            text=f"{batch.get('medicine_name', 'Medicine')} • Lot {batch.get('batch_number')} (Current: {batch.get('quantity', 0)})",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(anchor="w", pady=(2, 14))

        ctk.CTkLabel(box, text="New Physical Quantity *", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_qty = ctk.CTkEntry(box, height=36, **Theme.input_style(), font=accessibility_manager.get_font(12))
        self.entry_qty.pack(fill="x", pady=(4, 10))
        self.entry_qty.insert(0, str(batch.get("quantity", 0)))

        ctk.CTkLabel(box, text="Adjustment Reason *", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_reason = ctk.CTkEntry(box, placeholder_text="e.g., Physical cycle count, damaged blister pack, supplier credit", height=36, **Theme.input_style(), font=accessibility_manager.get_font(12))
        self.entry_reason.pack(fill="x", pady=(4, 8))

        self.lbl_err = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", pady=(0, 8))

        self.btn_save = ctk.CTkButton(box, text="Save Adjustment", height=38, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(13, weight="bold"), command=self._submit)
        self.btn_save.pack(fill="x", pady=(4, 0))

    def _submit(self):
        try:
            qty = int(self.entry_qty.get().strip())
            if qty < 0:
                self.lbl_err.configure(text="Quantity cannot be negative.")
                return
        except ValueError:
            self.lbl_err.configure(text="Enter a valid whole number.")
            return
        reason = self.entry_reason.get().strip()
        if len(reason) < 3:
            self.lbl_err.configure(text="Enter a brief audit reason (min 3 chars).")
            return
        self.btn_save.configure(state="disabled", text="Saving...")
        run_in_background(
            lambda: self.api_client.adjust_inventory_stock(str(self.batch["id"]), qty, reason),
            on_success=lambda _: (self.on_success and self.on_success(), self.destroy()),
            on_error=lambda e: (self.btn_save.configure(state="normal", text="Save Adjustment"), self.lbl_err.configure(text=str(e)[:80])),
        )


class StockHistoryModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master)
        self.api_client = api_client
        self.title("Stock Adjustment & Movement History")
        self.geometry("760x480")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=20, pady=16)

        ctk.CTkLabel(box, text="Stock Audit & Movement Ledger", font=accessibility_manager.get_font(17, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(box, text="Tracks receipts, cycle-count adjustments & batch updates", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(anchor="w", pady=(2, 10))

        cols = [
            {"key": "timestamp", "title": "Date / Time", "weight": 2},
            {"key": "medicine_name", "title": "Medicine", "weight": 2},
            {"key": "batch_number", "title": "Lot #", "weight": 1},
            {"key": "movement_type", "title": "Type", "weight": 1},
            {"key": "quantity_change", "title": "Delta", "weight": 1, "align": "e"},
            {"key": "balance_after", "title": "Balance", "weight": 1, "align": "e"},
            {"key": "reason", "title": "Reason", "weight": 3},
        ]
        self.table = DataTable(box, columns=cols, page_size=8, empty_title="No Adjustments Recorded", empty_desc="Stock adjustments will appear here.")
        self.table.pack(fill="both", expand=True)

        run_in_background(
            lambda: self.api_client.list_stock_movements(),
            on_success=lambda rows: self.table.set_data(rows or []) if self.winfo_exists() else None,
            widget=self,
        )


class InventoryView(ctk.CTkFrame):
    SORT_OPTIONS = {
        "Expiry Date (FEFO)": "expiry_fefo",
        "Alphabetical (A-Z)": "alpha_asc",
        "Alphabetical (Z-A)": "alpha_desc",
        "Category-wise": "category",
        "Brand / Manufacturer": "brand",
        "Batch / Lot #": "batch",
        "Stock Qty (Low-High)": "qty_asc",
        "Stock Qty (High-Low)": "qty_desc",
        "Supplier-wise": "supplier",
    }

    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.raw_batches: List[Dict[str, Any]] = []
        self.current_filter = "all"

        self._build_ui()
        self.load_batches()

    def _build_ui(self):
        # 1. Clean SaaS PageHeader
        self.page_header = PageHeader(
            self,
            title="Pharmaceutical Batch Inventory",
            subtitle="Lot traceability, smart FEFO arrangement, alerts & CSV export",
            primary_text="+ Receive Batch",
            primary_command=self._open_receive_modal,
            on_refresh=self.load_batches,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.lbl_count = self.page_header.lbl_sub

        # 2. Batch Health KPI Cards (including Overstock & Out-of-Stock summary)
        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=15, pady=(0, 8))

        self.card_total_lots = StatCard(kpi_row, title="Total Active Batches", value="0", subtitle="Physical stock lots", icon_name="package", variant="primary")
        self.card_low_stock = StatCard(kpi_row, title="Low / Out of Stock", value="0", subtitle="Needs replenishment", icon_name="alert", variant="warning")
        self.card_expiring_lots = StatCard(kpi_row, title="Expiring (<30d)", value="0", subtitle="Priority FEFO clearance", icon_name="alert", variant="info")
        self.card_expired_lots = StatCard(kpi_row, title="Expired / Overstock", value="0", subtitle="Quarantine & excess alerts", icon_name="shield", variant="danger")
        self._kpi_grid = ResponsiveGrid(kpi_row, [self.card_total_lots, self.card_low_stock, self.card_expiring_lots, self.card_expired_lots], max_cols=4)

        # 3. Search, Smart Arrangement Sort & Utility Row
        top_controls = ctk.CTkFrame(self, fg_color="transparent")
        top_controls.pack(fill="x", padx=20, pady=(0, 6))

        self.search_entry = ctk.CTkEntry(
            top_controls,
            placeholder_text="Search medicine, category, brand, supplier, or batch #...",
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.input_style(),
            font=accessibility_manager.get_font(12)
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.search_entry.bind("<KeyRelease>", self._apply_filters)

        self.btn_clear_search = ctk.CTkButton(
            top_controls,
            text="✕",
            width=34,
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MUTED,
            font=accessibility_manager.get_font(12, weight="bold"),
            command=self._clear_search
        )
        self.btn_clear_search.pack(side="left", padx=(0, 8))

        ctk.CTkLabel(top_controls, text="Arrange:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.sort_var = ctk.StringVar(value="Expiry Date (FEFO)")
        self.sort_opt = ctk.CTkOptionMenu(
            top_controls,
            variable=self.sort_var,
            values=list(self.SORT_OPTIONS.keys()),
            width=180,
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self.load_batches(),
        )
        self.sort_opt.pack(side="left", padx=(0, 8))

        self.cat_var = ctk.StringVar(value="All Categories")
        self.cat_opt = ctk.CTkOptionMenu(
            top_controls,
            variable=self.cat_var,
            values=["All Categories"],
            width=150,
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self._apply_filters(),
        )
        self.cat_opt.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            top_controls,
            text="History",
            width=76,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=lambda: StockHistoryModal(self.winfo_toplevel(), self.api_client),
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            top_controls,
            text="Export CSV",
            width=92,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._export_inventory_csv,
        ).pack(side="left")

        # 4. Smart Alert Filter Pills Row (5 Smart Alerts + All)
        alert_bar = ctk.CTkFrame(self, fg_color="transparent")
        alert_bar.pack(fill="x", padx=20, pady=(0, 8))

        self.filter_buttons = {}
        filters = [
            ("all", "All Stock"),
            ("low_stock", "Low Stock"),
            ("out_of_stock", "Out-of-Stock"),
            ("near_expiry", "Near-Expiry (<30d)"),
            ("expired", "Expired"),
            ("overstock", "Overstock"),
        ]
        seg_frame = ctk.CTkFrame(alert_bar, fg_color=Theme.BG_MUTED, corner_radius=8, height=34)
        seg_frame.pack(side="left")

        for key, label in filters:
            btn = ctk.CTkButton(
                seg_frame,
                text=label,
                height=28,
                corner_radius=6,
                fg_color=Theme.PRIMARY if key == "all" else "transparent",
                hover_color=Theme.PRIMARY_HOVER,
                text_color="#FFFFFF" if key == "all" else Theme.TEXT_MUTED,
                font=accessibility_manager.get_font(11, weight="bold"),
                command=lambda k=key: self._set_filter(k)
            )
            btn.pack(side="left", padx=2, pady=3)
            self.filter_buttons[key] = btn

        # DataTable
        columns = [
            {"key": "batch_number", "title": "Batch / Lot #", "weight": 2, "sortable": True, "formatter": self._format_batch_no},
            {"key": "medicine_name", "title": "Medicine", "weight": 3, "sortable": True},
            {"key": "category_name", "title": "Category", "weight": 2, "sortable": True},
            {"key": "quantity", "title": "Units", "weight": 1, "align": "center", "sortable": True, "formatter": self._format_units},
            {"key": "selling_price", "title": "Retail", "weight": 1, "formatter": lambda p, v, r: ctk.CTkLabel(p, text=f"₹{float(v or 0):.2f}", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN)},
            {"key": "expiry_date", "title": "Expiry Date", "weight": 2, "sortable": True, "formatter": self._format_expiry_date},
            {"key": "stock_status", "title": "Alert Status", "weight": 2, "formatter": self._format_compliance}
        ]

        user_role = str((self.api_client.current_user or {}).get("role", "")).lower()
        actions = [
            {"icon": "👁 Inspect", "width": 74, "command": self._view_details},
        ]
        if user_role in ("super_admin", "owner", "inventory_manager"):
            actions.append({"icon": "Adjust", "width": 64, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": self._open_adjust_modal})

        self.table = DataTable(
            self,
            columns=columns,
            actions=actions,
            page_size=10,
            empty_title="No Inventory Batches Found",
            empty_desc="Click '➕ Receive Batch' above to record inbound pharmaceutical shipments into stock."
        )
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 15))

    def _format_batch_no(self, parent, val, row):
        return ctk.CTkLabel(
            parent,
            text=str(val or "—"),
            font=accessibility_manager.get_font(12, weight="bold", family="Consolas"),
            text_color=Theme.PRIMARY,
            anchor="w"
        )

    def _format_units(self, parent, val, row):
        qty = val if val is not None else 0
        return ctk.CTkLabel(
            parent,
            text=f"{qty} Units",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="center"
        )

    def _format_expiry_date(self, parent, val, row):
        days = row.get("days_until_expiry", 0)
        tag = f" ({days}d remaining)" if days > 0 else " (EXPIRED)"
        return ctk.CTkLabel(
            parent,
            text=f"{val}{tag}",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )

    def _format_compliance(self, parent, val, row):
        is_exp = row.get("is_expired", False)
        days = row.get("days_until_expiry", 0)
        qty = int(row.get("quantity", 0) or 0)
        reorder = int(row.get("reorder_level", 10) or 10)
        status_label = row.get("stock_status")

        if is_exp or days <= 0:
            return StatusBadge(parent, text="Expired", variant="danger")
        if qty <= 0:
            return StatusBadge(parent, text="Out-of-Stock", variant="danger")
        if days <= 30:
            return StatusBadge(parent, text=f"Exp in {days}d", variant="warning")
        if qty <= reorder or status_label == "Low Stock":
            return StatusBadge(parent, text="Low Stock", variant="warning")
        if qty >= max(reorder * 10, 300) or status_label == "Overstock":
            return StatusBadge(parent, text="Overstock", variant="info")
        return StatusBadge(parent, text="Healthy", variant="success")

    def _open_adjust_modal(self, batch):
        StockAdjustModal(self.winfo_toplevel(), self.api_client, batch, on_success=self.load_batches)

    def _export_inventory_csv(self):
        rows = self.table.filtered_data or self.raw_batches
        if not rows:
            self.lbl_count.configure(text="Nothing to export.", text_color=Theme.DANGER_TEXT)
            return
        os.makedirs("exports", exist_ok=True)
        default_path = os.path.join("exports", f"inventory_report_{date.today().isoformat()}.csv")
        out_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialdir="exports",
            initialfile=f"inventory_report_{date.today().isoformat()}.csv",
            filetypes=[("CSV files", "*.csv")],
        ) or default_path
        try:
            with open(out_path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["Batch #", "Medicine", "SKU", "Category", "Brand", "Supplier", "Quantity", "Cost Price", "Selling Price", "Expiry Date", "Status"])
                for r in rows:
                    writer.writerow([
                        r.get("batch_number", ""),
                        r.get("medicine_name", ""),
                        r.get("medicine_code", ""),
                        r.get("category_name", ""),
                        r.get("manufacturer", ""),
                        r.get("supplier_name", ""),
                        r.get("quantity", 0),
                        r.get("cost_price", 0),
                        r.get("selling_price", 0),
                        r.get("expiry_date", ""),
                        r.get("stock_status", ""),
                    ])
            self.lbl_count.configure(text=f"✓ Exported {len(rows)} rows to {out_path}", text_color=Theme.SUCCESS_TEXT)
        except Exception as exc:
            self.lbl_count.configure(text=f"CSV export error: {exc}", text_color=Theme.DANGER_TEXT)

    def _view_details(self, batch):
        details = {
            "Batch / Lot #": batch.get("batch_number"),
            "Medicine Name": batch.get("medicine_name") or "Unspecified",
            "Medicine SKU": batch.get("medicine_code") or "—",
            "Category": batch.get("category_name") or "—",
            "Manufacturer": batch.get("manufacturer") or "—",
            "Physical Quantity": f"{batch.get('quantity', 0)} Units",
            "Cost Price": f"₹{float(batch.get('cost_price', 0) or 0):.2f}",
            "Selling Retail Price": f"₹{float(batch.get('selling_price', 0) or 0):.2f}",
            "Expiry Date": str(batch.get("expiry_date")),
            "Days Until Expiry": f"{batch.get('days_until_expiry', 0)} Days",
            "Alert Status": batch.get("stock_status", "Healthy"),
            "Supplier": batch.get("supplier_name") or "Direct Inbound Shipment",
            "Record ID": batch.get("id")
        }
        DetailModal(self.winfo_toplevel(), title=f"Lot {batch.get('batch_number')}", subtitle="Batch Quality & Audit Record", data_dict=details)

    def _open_receive_modal(self):
        BatchModal(self.winfo_toplevel(), self.api_client, on_success=self.load_batches)

    def _set_filter(self, key: str):
        self.current_filter = key
        for k, btn in self.filter_buttons.items():
            if k == key:
                btn.configure(fg_color=Theme.PRIMARY, text_color="#FFFFFF")
            else:
                btn.configure(fg_color="transparent", text_color=Theme.TEXT_MUTED)
        self._apply_filters()

    def _apply_filters(self, event=None):
        q = self.search_entry.get().strip().lower()
        cat_filter = self.cat_var.get()

        def match(b):
            if q:
                hay = " ".join([
                    str(b.get("batch_number", "")),
                    str(b.get("medicine_name", "")),
                    str(b.get("medicine_code", "")),
                    str(b.get("category_name", "")),
                    str(b.get("manufacturer", "")),
                    str(b.get("supplier_name", "")),
                ]).lower()
                if q not in hay:
                    return False

            if cat_filter != "All Categories" and (b.get("category_name") or "") != cat_filter:
                return False

            is_exp = bool(b.get("is_expired", False))
            days = int(b.get("days_until_expiry", 0) or 0)
            qty = int(b.get("quantity", 0) or 0)
            reorder = int(b.get("reorder_level", 10) or 10)
            over_lim = max(reorder * 10, 300)

            if self.current_filter == "low_stock":
                return (not is_exp) and (0 < qty <= reorder)
            if self.current_filter == "out_of_stock":
                return qty <= 0
            if self.current_filter == "near_expiry":
                return (not is_exp) and (0 < days <= 30) and qty > 0
            if self.current_filter == "expired":
                return is_exp or days <= 0
            if self.current_filter == "overstock":
                return (not is_exp) and qty >= over_lim
            return True

        self.table.filter(match)

    def _clear_search(self):
        self.search_entry.delete(0, "end")
        self._apply_filters()
        self.search_entry.focus()

    def load_batches(self):
        self.lbl_count.configure(text="⏳ Querying database via FastAPI...", text_color=Theme.TEXT_MUTED)
        sort_code = self.SORT_OPTIONS.get(self.sort_var.get(), "expiry_fefo")
        run_in_background(
            lambda: self.api_client.list_batches(sort_by=sort_code),
            on_success=self._render_batches,
            on_error=lambda e: self.lbl_count.configure(text=f"API Error: {e}", text_color=Theme.DANGER_TEXT)
        )

    def _render_batches(self, batches):
        self.raw_batches = batches or []
        tot_units = sum(int(b.get("quantity", 0) or 0) for b in self.raw_batches)
        low_or_out = sum(
            1 for b in self.raw_batches
            if int(b.get("quantity", 0) or 0) <= int(b.get("reorder_level", 10) or 10) and not b.get("is_expired")
        )
        expiring_cnt = sum(1 for b in self.raw_batches if not b.get("is_expired") and 0 < int(b.get("days_until_expiry", 999) or 999) <= 30)
        expired_cnt = sum(1 for b in self.raw_batches if b.get("is_expired") or int(b.get("days_until_expiry", 999) or 999) <= 0)
        over_cnt = sum(
            1 for b in self.raw_batches
            if not b.get("is_expired") and int(b.get("quantity", 0) or 0) >= max(int(b.get("reorder_level", 10) or 10) * 10, 300)
        )

        self.card_total_lots.update_value(str(len(self.raw_batches)), subtitle=f"{tot_units:,} physical units")
        self.card_low_stock.update_value(str(low_or_out))
        self.card_expiring_lots.update_value(str(expiring_cnt))
        self.card_expired_lots.update_value(f"{expired_cnt} / {over_cnt}", subtitle="Expired / Overstock lots")

        cats = sorted({b.get("category_name") for b in self.raw_batches if b.get("category_name")})
        cur_cat = self.cat_var.get()
        self.cat_opt.configure(values=["All Categories"] + cats)
        if cur_cat not in cats and cur_cat != "All Categories":
            self.cat_var.set("All Categories")

        self.lbl_count.configure(
            text=f"Total: {len(self.raw_batches)} active batches ({tot_units:,} units) • Sorted by {self.sort_var.get()}",
            text_color=Theme.TEXT_MUTED
        )
        self.table.set_data(self.raw_batches)
        if self.current_filter != "all" or self.search_entry.get().strip() or self.cat_var.get() != "All Categories":
            self._apply_filters()

    def on_viewport_resize(self, width: int):
        if hasattr(self, "_kpi_grid"):
            self._kpi_grid.update_for_width(width)
