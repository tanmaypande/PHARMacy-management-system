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


class AddStockModal(ctk.CTkToplevel):
    """Comprehensive Add New Stock / Increase Existing Batch Stock Modal."""

    def __init__(
        self,
        master,
        api_client: APIClient,
        on_success=None,
        preselected_medicine_id: Optional[str] = None,
        preselected_batch: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(master)
        self.api_client = api_client
        self.on_success = on_success
        self.preselected_medicine_id = preselected_medicine_id
        self.preselected_batch = preselected_batch
        self.medicines_map: Dict[str, Dict[str, Any]] = {}
        self.suppliers_map: Dict[str, str] = {}
        self.existing_batches_map: Dict[str, Dict[str, Any]] = {}

        self.title("Add / Increase Inventory Stock")
        self.geometry("620x660")
        self.minsize(540, 520)
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        self._build_form()
        self._load_reference_data()

    def _build_form(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=22, pady=(14, 6))
        ctk.CTkLabel(hdr, text="Add or Increase Medicine Stock", font=accessibility_manager.get_font(17, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(
            hdr,
            text="Add a new batch lot or top-up an existing batch with full audit history",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(anchor="w")

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=1, column=0, sticky="nsew", padx=18, pady=4)
        scroll.grid_columnconfigure((0, 1), weight=1)

        def _lbl(text, r, c, colspan=1):
            ctk.CTkLabel(scroll, text=text, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).grid(row=r, column=c, columnspan=colspan, sticky="w", padx=6, pady=(6, 2))

        def _ent(placeholder, r, c, colspan=1, val=None):
            e = ctk.CTkEntry(scroll, placeholder_text=placeholder, height=34, **Theme.input_style(), font=accessibility_manager.get_font(12))
            e.grid(row=r, column=c, columnspan=colspan, sticky="ew", padx=6, pady=(0, 4))
            if val is not None:
                e.insert(0, str(val))
            return e

        _lbl("Medicine Product *", 0, 0)
        _lbl("SKU / Product ID", 0, 1)
        self.med_var = ctk.StringVar(value="Loading medicines...")
        self.med_opt = ctk.CTkOptionMenu(
            scroll,
            variable=self.med_var,
            values=["Loading..."],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=self._on_medicine_selected,
        )
        self.med_opt.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 4))

        self.entry_sku = _ent("Auto-filled SKU", 1, 1)
        self.entry_sku.configure(state="disabled")

        _lbl("Stock Action Mode", 2, 0)
        _lbl("Existing Batch (Optional Top-Up)", 2, 1)
        self.mode_var = ctk.StringVar(
            value="Increase Existing Batch" if (self.preselected_batch and self.preselected_batch.get("id")) else "Add New Batch"
        )
        self.mode_opt = ctk.CTkOptionMenu(
            scroll,
            variable=self.mode_var,
            values=["Add New Batch", "Increase Existing Batch"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=self._on_mode_changed,
        )
        self.mode_opt.grid(row=3, column=0, sticky="ew", padx=6, pady=(0, 4))

        self.existing_batch_var = ctk.StringVar(value="— New Batch Number Below —")
        self.existing_batch_opt = ctk.CTkOptionMenu(
            scroll,
            variable=self.existing_batch_var,
            values=["— New Batch Number Below —"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=self._on_existing_batch_chosen,
        )
        self.existing_batch_opt.grid(row=3, column=1, sticky="ew", padx=6, pady=(0, 4))

        _lbl("Batch / Lot Number *", 4, 0)
        _lbl("Quantity to Add * (Units > 0)", 4, 1)
        self.entry_batch = _ent("e.g. LOT-2026-A1", 5, 0)
        self.entry_qty = _ent("e.g. 50", 5, 1)

        _lbl("Purchase Cost Price (₹)", 6, 0)
        _lbl("Retail Selling Price (₹)", 6, 1)
        self.entry_cost = _ent("0.00", 7, 0, val="0.00")
        self.entry_sell = _ent("0.00", 7, 1, val="0.00")

        _lbl("Manufacturing Date (YYYY-MM-DD)", 8, 0)
        _lbl("Expiry Date * (YYYY-MM-DD)", 8, 1)
        self.entry_mfg = _ent("Optional (e.g. 2026-01-15)", 9, 0)
        self.entry_exp = _ent("e.g. 2028-12-31", 9, 1, val=(date.today().replace(year=date.today().year + 2)).isoformat())

        _lbl("Supplier / Distributor", 10, 0)
        _lbl("Supplier Name Override (Optional)", 10, 1)
        self.supplier_var = ctk.StringVar(value="Direct / Unlisted")
        self.supplier_opt = ctk.CTkOptionMenu(
            scroll,
            variable=self.supplier_var,
            values=["Direct / Unlisted"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        )
        self.supplier_opt.grid(row=11, column=0, sticky="ew", padx=6, pady=(0, 4))
        self.entry_supp_name = _ent("Custom supplier name if not listed", 11, 1)

        _lbl("Invoice / Purchase Reference", 12, 0)
        _lbl("Stock Entry Date (YYYY-MM-DD)", 12, 1)
        self.entry_ref = _ent("e.g. PO-2026-104 or INV-881", 13, 0)
        self.entry_date = _ent(date.today().isoformat(), 13, 1, val=date.today().isoformat())

        _lbl("Notes (Optional)", 14, 0, colspan=2)
        self.entry_notes = _ent("e.g. Verified sealed cartons received in cold chain", 15, 0, colspan=2)

        # Sticky Footer
        footer = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        footer.grid(row=2, column=0, sticky="ew")

        self.lbl_error = ctk.CTkLabel(footer, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11, weight="bold"), anchor="w", wraplength=560)
        self.lbl_error.pack(fill="x", padx=20, pady=(8, 4))

        btn_frame = ctk.CTkFrame(footer, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=(0, 14))

        self.btn_save = ctk.CTkButton(
            btn_frame,
            text="Save Stock Entry",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            command=self._save,
            font=accessibility_manager.get_font(13, weight="bold")
        )
        self.btn_save.pack(side="left", expand=True, fill="x", padx=(0, 10))

        ctk.CTkButton(
            btn_frame,
            text="Cancel (Esc)",
            width=110,
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            command=self.destroy,
            font=accessibility_manager.get_font(12)
        ).pack(side="right")

    def _load_reference_data(self):
        def _fetch():
            return {
                "meds": self.api_client.list_medicines(is_active=True, limit=2000) or [],
                "supps": self.api_client.list_suppliers() or [],
                "batches": self.api_client.list_batches(active_only=True) or [],
            }

        run_in_background(_fetch, on_success=self._populate_refs, on_error=lambda e: self._on_err(f"Failed loading references: {e}"))

    def _populate_refs(self, payload: Dict[str, Any]):
        if not self.winfo_exists():
            return
        meds = payload.get("meds") or []
        supps = payload.get("supps") or []
        self._all_batches = payload.get("batches") or []

        self.suppliers_map = {"Direct / Unlisted": ""}
        s_labels = ["Direct / Unlisted"]
        for s in supps:
            nm = s.get("name") or "Supplier"
            self.suppliers_map[nm] = str(s["id"])
            s_labels.append(nm)
        self.supplier_opt.configure(values=s_labels)

        if not meds:
            self.med_opt.configure(values=["No active medicines — Add in Medicines tab first"])
            self.med_var.set("No active medicines — Add in Medicines tab first")
            return

        self.medicines_map = {}
        med_labels = []
        selected_label = None
        target_med_id = self.preselected_medicine_id or (
            str(self.preselected_batch.get("medicine_id")) if self.preselected_batch else None
        )
        for m in meds:
            lbl = f"{m['name']} ({m['medicine_code']})"
            self.medicines_map[lbl] = m
            med_labels.append(lbl)
            if target_med_id and str(m["id"]) == str(target_med_id):
                selected_label = lbl

        self.med_opt.configure(values=med_labels)
        self.med_var.set(selected_label or med_labels[0])
        self._on_medicine_selected(self.med_var.get())

        if self.preselected_batch and self.preselected_batch.get("id"):
            for lbl, b in self.existing_batches_map.items():
                if str(b.get("id")) == str(self.preselected_batch.get("id")):
                    self.mode_var.set("Increase Existing Batch")
                    self.existing_batch_var.set(lbl)
                    self._on_existing_batch_chosen(lbl)
                    break

    def _on_medicine_selected(self, med_label: str):
        med = self.medicines_map.get(med_label)
        if not med:
            return
        self.entry_sku.configure(state="normal")
        self.entry_sku.delete(0, "end")
        self.entry_sku.insert(0, med.get("medicine_code", ""))
        self.entry_sku.configure(state="disabled")

        med_id = str(med["id"])
        matching = [b for b in getattr(self, "_all_batches", []) if str(b.get("medicine_id")) == med_id]
        self.existing_batches_map = {}
        b_labels = ["— New Batch Number Below —"]
        for b in matching:
            lbl = f"{b.get('batch_number')} (Curr: {b.get('quantity', 0)}u • Exp {b.get('expiry_date')})"
            self.existing_batches_map[lbl] = b
            b_labels.append(lbl)
        self.existing_batch_opt.configure(values=b_labels)
        if len(b_labels) == 1:
            self.existing_batch_var.set(b_labels[0])
            self.mode_var.set("Add New Batch")
            self.entry_batch.delete(0, "end")
            self.entry_batch.insert(0, f"LOT-{date.today().strftime('%y%m')}-{str(med.get('medicine_code', 'M'))[:4].upper()}")

    def _on_mode_changed(self, mode_val: str):
        if mode_val == "Add New Batch":
            self.existing_batch_var.set("— New Batch Number Below —")
        elif len(self.existing_batches_map) > 0:
            first_lbl = next(iter(self.existing_batches_map.keys()))
            self.existing_batch_var.set(first_lbl)
            self._on_existing_batch_chosen(first_lbl)

    def _on_existing_batch_chosen(self, batch_label: str):
        b = self.existing_batches_map.get(batch_label)
        if not b:
            return
        self.mode_var.set("Increase Existing Batch")
        self.entry_batch.delete(0, "end")
        self.entry_batch.insert(0, b.get("batch_number", ""))
        self.entry_exp.delete(0, "end")
        if b.get("expiry_date"):
            self.entry_exp.insert(0, str(b["expiry_date"]))
        self.entry_cost.delete(0, "end")
        self.entry_cost.insert(0, str(b.get("cost_price", "0.00")))
        self.entry_sell.delete(0, "end")
        self.entry_sell.insert(0, str(b.get("selling_price", "0.00")))

    def _save(self):
        med = self.medicines_map.get(self.med_var.get())
        if not med:
            self.lbl_error.configure(text="Please select a medicine product.")
            return
        batch_no = self.entry_batch.get().strip().upper()
        exp_str = self.entry_exp.get().strip()
        qty_str = self.entry_qty.get().strip()
        cost_str = self.entry_cost.get().strip() or "0.00"
        sell_str = self.entry_sell.get().strip() or cost_str

        if not batch_no or not qty_str:
            self.lbl_error.configure(text="Batch Number and Quantity to Add are required.")
            return
        try:
            qty = int(qty_str)
            if qty <= 0:
                self.lbl_error.configure(text="Quantity to add must be greater than zero.")
                return
        except ValueError:
            self.lbl_error.configure(text="Quantity must be a valid whole number.")
            return

        try:
            cost_val = float(cost_str)
            sell_val = float(sell_str)
            if cost_val < 0 or sell_val < 0:
                self.lbl_error.configure(text="Prices cannot be negative.")
                return
        except ValueError:
            self.lbl_error.configure(text="Cost/Selling price must be numeric.")
            return

        if not exp_str:
            self.lbl_error.configure(text="Expiry Date (YYYY-MM-DD) is required.")
            return
        try:
            exp_d = date.fromisoformat(exp_str)
            if exp_d <= date.today():
                self.lbl_error.configure(text="TQM Error Prevention: Expiry date must be in the future.")
                return
        except ValueError:
            self.lbl_error.configure(text="Invalid expiry date format. Use YYYY-MM-DD.")
            return

        mfg_str = self.entry_mfg.get().strip() or None
        if mfg_str:
            try:
                date.fromisoformat(mfg_str)
            except ValueError:
                self.lbl_error.configure(text="Invalid manufacturing date. Use YYYY-MM-DD.")
                return

        entry_dt = self.entry_date.get().strip() or date.today().isoformat()
        try:
            date.fromisoformat(entry_dt)
        except ValueError:
            self.lbl_error.configure(text="Invalid stock entry date. Use YYYY-MM-DD.")
            return

        selected_existing = self.existing_batches_map.get(self.existing_batch_var.get()) if self.mode_var.get() == "Increase Existing Batch" else None
        supp_lbl = self.supplier_var.get()
        supp_id = self.suppliers_map.get(supp_lbl) or None
        supp_name = self.entry_supp_name.get().strip() or (None if supp_lbl == "Direct / Unlisted" else supp_lbl)

        payload = {
            "medicine_id": str(med["id"]),
            "batch_id": str(selected_existing["id"]) if selected_existing else None,
            "batch_number": batch_no,
            "quantity_to_add": qty,
            "cost_price": cost_val,
            "selling_price": sell_val,
            "expiry_date": exp_str,
            "manufacturing_date": mfg_str,
            "supplier_id": supp_id,
            "supplier_name": supp_name,
            "purchase_reference": self.entry_ref.get().strip() or None,
            "stock_entry_date": entry_dt,
            "notes": self.entry_notes.get().strip() or None,
        }

        self.btn_save.configure(state="disabled", text="Saving Stock...")
        self.lbl_error.configure(text="Updating database & stock audit trail...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: self.api_client.add_stock(payload),
            on_success=lambda res: (self.on_success and self.on_success(), self.destroy()),
            on_error=self._on_err,
        )

    def _on_err(self, msg: Any):
        self.btn_save.configure(state="normal", text="Save Stock Entry")
        self.lbl_error.configure(text=f"⚠ {str(msg).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)


BatchModal = AddStockModal


class StockAdjustModal(ctk.CTkToplevel):
    """Supports both Stock Reduction (with reason) and Exact Physical Count Adjustment."""

    def __init__(self, master, api_client: APIClient, batch: Dict[str, Any], on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.batch = batch
        self.on_success = on_success

        self.title(f"Adjust / Reduce Stock — {batch.get('batch_number', 'Batch')}")
        self.geometry("470x420")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=24, pady=18)

        ctk.CTkLabel(box, text="Stock Reduction / Cycle Adjustment", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(
            box,
            text=f"{batch.get('medicine_name', 'Medicine')} • Lot {batch.get('batch_number')} (Current: {batch.get('quantity', 0)}u)",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(anchor="w", pady=(2, 12))

        ctk.CTkLabel(box, text="Operation Type", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.op_var = ctk.StringVar(value="Reduce Stock By Quantity")
        ctk.CTkOptionMenu(
            box,
            variable=self.op_var,
            values=["Reduce Stock By Quantity", "Set Exact Physical Quantity"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=self._on_op_changed,
        ).pack(fill="x", pady=(4, 10))

        self.lbl_qty = ctk.CTkLabel(box, text="Quantity to Reduce * (> 0)", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN)
        self.lbl_qty.pack(anchor="w")
        self.entry_qty = ctk.CTkEntry(box, placeholder_text="e.g. 5", height=36, **Theme.input_style(), font=accessibility_manager.get_font(12))
        self.entry_qty.pack(fill="x", pady=(4, 10))

        ctk.CTkLabel(box, text="Mandatory Reason *", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_reason = ctk.CTkEntry(box, placeholder_text="e.g., Damaged blister pack, quality sample, audit correction", height=36, **Theme.input_style(), font=accessibility_manager.get_font(12))
        self.entry_reason.pack(fill="x", pady=(4, 8))

        self.lbl_err = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT, wraplength=410, justify="left")
        self.lbl_err.pack(anchor="w", pady=(0, 8))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack(fill="x", pady=(4, 0))
        self.btn_save = ctk.CTkButton(btns, text="Commit Stock Update", height=38, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(13, weight="bold"), command=self._submit)
        self.btn_save.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(btns, text="Cancel", width=85, height=38, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self.destroy).pack(side="right")

    def _on_op_changed(self, op: str):
        self.entry_qty.delete(0, "end")
        if op == "Set Exact Physical Quantity":
            self.lbl_qty.configure(text="New Physical Quantity * (≥ 0)")
            self.entry_qty.insert(0, str(self.batch.get("quantity", 0)))
        else:
            self.lbl_qty.configure(text="Quantity to Reduce * (> 0)")

    def _submit(self):
        try:
            qty = int(self.entry_qty.get().strip())
        except ValueError:
            self.lbl_err.configure(text="Enter a valid whole number.")
            return
        reason = self.entry_reason.get().strip()
        if len(reason) < 3:
            self.lbl_err.configure(text="Enter an audit reason (min 3 chars).")
            return

        if self.op_var.get() == "Reduce Stock By Quantity":
            if qty <= 0:
                self.lbl_err.configure(text="Reduction quantity must be greater than zero.")
                return
            if qty > int(self.batch.get("quantity", 0) or 0):
                self.lbl_err.configure(text=f"Cannot reduce {qty}; only {self.batch.get('quantity', 0)} units in stock.")
                return
            fn = lambda: self.api_client.reduce_stock(str(self.batch["id"]), qty, reason)
        else:
            if qty < 0:
                self.lbl_err.configure(text="Quantity cannot be negative.")
                return
            fn = lambda: self.api_client.adjust_inventory_stock(str(self.batch["id"]), qty, reason)

        self.btn_save.configure(state="disabled", text="Saving...")
        run_in_background(
            fn,
            on_success=lambda _: (self.on_success and self.on_success(), self.destroy()),
            on_error=lambda e: (self.btn_save.configure(state="normal", text="Commit Stock Update"), self.lbl_err.configure(text=str(e).replace("RuntimeError: ", "")[:90])),
        )


class StockHistoryModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master)
        self.api_client = api_client
        self.title("Stock Movement & Audit History")
        self.geometry("940x520")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=20, pady=16)

        ctk.CTkLabel(box, text="Stock Audit & Movement Ledger", font=accessibility_manager.get_font(17, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(box, text="Complete trace of stock additions, increases, sales deductions, reductions & cycle counts", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(anchor="w", pady=(2, 10))

        cols = [
            {"key": "timestamp", "title": "Date / Time", "weight": 2},
            {"key": "medicine_name", "title": "Medicine", "weight": 2},
            {"key": "batch_number", "title": "Batch #", "weight": 1},
            {"key": "previous_quantity", "title": "Prev", "weight": 1, "align": "e"},
            {"key": "quantity_change", "title": "Delta", "weight": 1, "align": "e"},
            {"key": "balance_after", "title": "New Qty", "weight": 1, "align": "e"},
            {"key": "movement_type", "title": "Type", "weight": 1},
            {"key": "supplier_or_ref", "title": "Supplier / Ref", "weight": 2},
            {"key": "reason", "title": "Reason", "weight": 2},
            {"key": "performed_by", "title": "User", "weight": 1},
        ]
        self.table = DataTable(box, columns=cols, page_size=10, show_search=True, search_placeholder="Search medicine, batch, user, or reason...", empty_title="No Stock Movements", empty_desc="Stock additions and sales will appear here.")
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
        user_role = str((self.api_client.current_user or {}).get("role", "")).lower()
        can_write = user_role in ("super_admin", "owner", "inventory_manager")
        self.page_header = PageHeader(
            self,
            title="Pharmaceutical Inventory & Stock Control",
            subtitle="Synchronized medicine catalog, batch quantities, smart FEFO alerts & stock history",
            primary_text="+ Add Stock" if can_write else None,
            primary_command=self._open_add_stock_modal if can_write else None,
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
            actions.append({"icon": "+ Stock", "width": 68, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._open_add_stock_for_row})
            actions.append({"icon": "Adjust", "width": 64, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": self._open_adjust_modal})

        self.table = DataTable(
            self,
            columns=columns,
            actions=actions,
            page_size=10,
            empty_title="No Inventory Records Found",
            empty_desc="Click '+ Add Stock' above to receive stock for any medicine in your formulary."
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
        if not row.get("has_batch", True) or str(val) == "9999-12-31":
            return ctk.CTkLabel(parent, text="No Stock Received", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED, anchor="w")
        days = int(row.get("days_until_expiry", 0) or 0)
        tag = f" ({days}d remaining)" if days > 0 else " (EXPIRED)"
        return ctk.CTkLabel(
            parent,
            text=f"{val}{tag}",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )

    def _format_compliance(self, parent, val, row):
        if not row.get("has_batch", True) or int(row.get("quantity", 0) or 0) <= 0:
            return StatusBadge(parent, text="Out-of-Stock", variant="danger")
        is_exp = row.get("is_expired", False)
        days = int(row.get("days_until_expiry", 0) or 0)
        qty = int(row.get("quantity", 0) or 0)
        reorder = int(row.get("reorder_level", 10) or 10)
        status_label = row.get("stock_status")

        if is_exp or days <= 0:
            return StatusBadge(parent, text="Expired", variant="danger")
        if days <= 30:
            return StatusBadge(parent, text=f"Exp in {days}d", variant="warning")
        if qty <= reorder or status_label == "Low Stock":
            return StatusBadge(parent, text="Low Stock", variant="warning")
        if qty >= max(reorder * 10, 300) or status_label == "Overstock":
            return StatusBadge(parent, text="Overstock", variant="info")
        return StatusBadge(parent, text="Healthy", variant="success")

    def _open_add_stock_modal(self):
        AddStockModal(self.winfo_toplevel(), self.api_client, on_success=self._on_stock_updated)

    def _open_add_stock_for_row(self, row: Dict[str, Any]):
        AddStockModal(
            self.winfo_toplevel(),
            self.api_client,
            on_success=self._on_stock_updated,
            preselected_medicine_id=str(row.get("medicine_id")) if row.get("medicine_id") else None,
            preselected_batch=row if row.get("id") else None,
        )

    def _on_stock_updated(self):
        self.load_batches()

    def _open_adjust_modal(self, batch):
        if not batch.get("id"):
            self._open_add_stock_for_row(batch)
            return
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
        self._open_add_stock_modal()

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
        self.lbl_count.configure(text="⏳ Syncing medicines & stock register...", text_color=Theme.TEXT_MUTED)
        sort_code = self.SORT_OPTIONS.get(self.sort_var.get(), "expiry_fefo")
        run_in_background(
            lambda: self.api_client.list_inventory_register(sort_by=sort_code),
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
        expiring_cnt = sum(1 for b in self.raw_batches if b.get("has_batch", True) and not b.get("is_expired") and 0 < int(b.get("days_until_expiry", 999) or 999) <= 30)
        expired_cnt = sum(1 for b in self.raw_batches if b.get("has_batch", True) and (b.get("is_expired") or int(b.get("days_until_expiry", 999) or 999) <= 0))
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
