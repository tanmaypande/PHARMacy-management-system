"""
Medicines Formulary Catalog View.
Integrated with responsive DataTable, multi-criteria filtering, pagination, DetailModal, and MedicineModal.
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
from app.ui.components.dialogs import ConfirmDialog, DetailModal
from app.ui.components.data_table import DataTable
from app.ui.components.stat_card import StatCard
from app.ui.components.ui_primitives import PageHeader, ResponsiveGrid


class MedicineModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, medicine=None, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.medicine = medicine
        self.on_success = on_success
        self.categories_map = {}

        self.title("Edit Medicine" if medicine else "Register New Medicine")
        self.geometry("560x640")
        self.minsize(500, 520)
        Theme.style_modal(self)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()
        self._load_categories()

    def _build_form(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 4))
        title_text = "Edit Pharmaceutical Product" if self.medicine else "Register New Medicine Catalog Item"
        ctk.CTkLabel(
            hdr,
            text=title_text,
            font=accessibility_manager.get_font(18, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", pady=(0, 2))
        ctk.CTkLabel(
            hdr,
            text="Automatically synchronized with Inventory for immediate stock tracking",
            font=accessibility_manager.get_font(12),
            text_color=Theme.TEXT_MUTED
        ).pack(anchor="w")

        container = ctk.CTkScrollableFrame(self, fg_color="transparent")
        container.grid(row=1, column=0, sticky="nsew", padx=20, pady=4)

        # Medicine Code
        ctk.CTkLabel(container, text="Medicine Code / SKU *", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_code = ctk.CTkEntry(container, placeholder_text="e.g. MED-PARA-500", height=38, border_color=Theme.BORDER, font=accessibility_manager.get_font(13))
        self.entry_code.pack(fill="x", pady=(2, 8))
        if self.medicine:
            self.entry_code.insert(0, self.medicine.get("medicine_code", ""))

        # Brand Name
        ctk.CTkLabel(container, text="Trade / Brand Name *", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_name = ctk.CTkEntry(container, placeholder_text="e.g. Paracetamol Extra 500mg", height=38, border_color=Theme.BORDER, font=accessibility_manager.get_font(13))
        self.entry_name.pack(fill="x", pady=(2, 8))
        if self.medicine:
            self.entry_name.insert(0, self.medicine.get("name", ""))

        # Generic Name
        ctk.CTkLabel(container, text="Generic Chemical Compound", font=accessibility_manager.get_font(13), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_generic = ctk.CTkEntry(container, placeholder_text="e.g. Acetaminophen", height=38, border_color=Theme.BORDER, font=accessibility_manager.get_font(13))
        self.entry_generic.pack(fill="x", pady=(2, 8))
        if self.medicine and self.medicine.get("generic_name"):
            self.entry_generic.insert(0, self.medicine.get("generic_name", ""))

        # Category Dropdown with Live Search Bar
        cat_hdr = ctk.CTkFrame(container, fg_color="transparent")
        cat_hdr.pack(fill="x", pady=(0, 2))
        ctk.CTkLabel(cat_hdr, text="Therapeutic Category *", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
        self.lbl_cat_match = ctk.CTkLabel(cat_hdr, text="Loading categories...", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED)
        self.lbl_cat_match.pack(side="right")

        cat_search_box = ctk.CTkFrame(container, fg_color="transparent")
        cat_search_box.pack(fill="x", pady=(2, 4))

        self.entry_cat_search = ctk.CTkEntry(
            cat_search_box,
            placeholder_text="🔍 Search category (e.g. Analgesics, Antibiotics, Cardiac)...",
            height=36,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.entry_cat_search.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry_cat_search.bind("<KeyRelease>", self._filter_categories)
        self.entry_cat_search.bind("<Return>", self._on_cat_search_enter)

        self.btn_clear_cat = ctk.CTkButton(
            cat_search_box,
            text="✕",
            width=36,
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_MUTED,
            hover_color=Theme.BORDER,
            text_color=Theme.TEXT_MUTED,
            font=accessibility_manager.get_font(12, weight="bold"),
            command=self._clear_cat_search
        )
        self.btn_clear_cat.pack(side="right")

        self.category_var = ctk.StringVar(value="Loading categories...")
        self.category_opt = ctk.CTkOptionMenu(
            container,
            variable=self.category_var,
            values=["Loading..."],
            height=38,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12)
        )
        self.category_opt.pack(fill="x", pady=(0, 8))

        # 2 Columns for Manufacturer & Unit
        row1 = ctk.CTkFrame(container, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 8))

        col_mfg = ctk.CTkFrame(row1, fg_color="transparent")
        col_mfg.pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkLabel(col_mfg, text="Manufacturer", font=accessibility_manager.get_font(13), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_mfg = ctk.CTkEntry(col_mfg, placeholder_text="e.g. GSK, Pfizer", height=38, **Theme.input_style(), font=accessibility_manager.get_font(13))
        self.entry_mfg.pack(fill="x", pady=(2, 0))
        if self.medicine and self.medicine.get("manufacturer"):
            self.entry_mfg.insert(0, self.medicine.get("manufacturer", ""))

        col_unit = ctk.CTkFrame(row1, fg_color="transparent")
        col_unit.pack(side="right", expand=True, fill="x", padx=(6, 0))
        ctk.CTkLabel(col_unit, text="Unit of Measure", font=accessibility_manager.get_font(13), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.unit_var = ctk.StringVar(value=self.medicine.get("unit_of_measurement", "Tablets") if self.medicine else "Tablets")
        self.unit_opt = ctk.CTkOptionMenu(
            col_unit,
            variable=self.unit_var,
            values=["Tablets", "Capsules", "Syrup (Bottle)", "Strip", "Vial", "Ointment (Tube)", "Drops", "Inhaler"],
            height=38,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(13)
        )
        self.unit_opt.pack(fill="x", pady=(2, 0))

        # Clinical Strength, HSN, GST & MRP
        row2 = ctk.CTkFrame(container, fg_color="transparent")
        row2.pack(fill="x", pady=(0, 8))

        c_str = ctk.CTkFrame(row2, fg_color="transparent")
        c_str.pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkLabel(c_str, text="Strength", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_strength = ctk.CTkEntry(c_str, placeholder_text="e.g. 500mg", height=34, **Theme.input_style())
        self.entry_strength.pack(fill="x")
        if self.medicine and self.medicine.get("strength"):
            self.entry_strength.insert(0, str(self.medicine["strength"]))

        c_hsn = ctk.CTkFrame(row2, fg_color="transparent")
        c_hsn.pack(side="left", expand=True, fill="x", padx=4)
        ctk.CTkLabel(c_hsn, text="HSN Code", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_hsn = ctk.CTkEntry(c_hsn, placeholder_text="e.g. 3004", height=34, **Theme.input_style())
        self.entry_hsn.pack(fill="x")
        if self.medicine and self.medicine.get("hsn_code"):
            self.entry_hsn.insert(0, str(self.medicine["hsn_code"]))

        c_gst = ctk.CTkFrame(row2, fg_color="transparent")
        c_gst.pack(side="left", expand=True, fill="x", padx=4)
        ctk.CTkLabel(c_gst, text="GST %", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_gst = ctk.CTkEntry(c_gst, placeholder_text="12", height=34, **Theme.input_style())
        self.entry_gst.pack(fill="x")
        self.entry_gst.insert(0, str(self.medicine.get("gst_rate", 12) if self.medicine else 12))

        c_mrp = ctk.CTkFrame(row2, fg_color="transparent")
        c_mrp.pack(side="right", expand=True, fill="x", padx=(4, 0))
        ctk.CTkLabel(c_mrp, text="MRP Ceiling (₹)", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.entry_mrp = ctk.CTkEntry(c_mrp, placeholder_text="e.g. 45.00", height=34, **Theme.input_style())
        self.entry_mrp.pack(fill="x")
        if self.medicine and self.medicine.get("mrp") is not None:
            self.entry_mrp.insert(0, str(self.medicine["mrp"]))

        # Checkboxes row
        checks_row = ctk.CTkFrame(container, fg_color="transparent")
        checks_row.pack(fill="x", pady=(6, 10))

        self.rx_var = ctk.BooleanVar(value=self.medicine.get("prescription_required", False) if self.medicine else False)
        ctk.CTkCheckBox(checks_row, text="Prescription Required (Rx Only)", variable=self.rx_var, font=accessibility_manager.get_font(12)).pack(side="left")

        self.active_var = ctk.BooleanVar(value=self.medicine.get("is_active", True) if self.medicine else True)
        ctk.CTkCheckBox(checks_row, text="Active in Catalog", variable=self.active_var, font=accessibility_manager.get_font(12)).pack(side="right")

        footer = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        footer.grid(row=2, column=0, sticky="ew")

        self.lbl_error = ctk.CTkLabel(footer, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(12))
        self.lbl_error.pack(anchor="w", padx=24, pady=(8, 4))

        # Buttons pinned at bottom
        btn_frame = ctk.CTkFrame(footer, fg_color="transparent")
        btn_frame.pack(fill="x", padx=24, pady=(0, 14))

        self.btn_save = ctk.CTkButton(
            btn_frame,
            text="Save Product",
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

    def _load_categories(self):
        run_in_background(
            lambda: self.api_client.list_categories(limit=1000),
            on_success=self._populate_categories,
            on_error=lambda e: self._on_err(f"Failed loading categories: {e}")
        )

    def _populate_categories(self, categories):
        if not categories:
            self.category_opt.configure(values=["No categories found - Add one first"])
            self.category_var.set("No categories found - Add one first")
            self.lbl_cat_match.configure(text="0 categories")
            return

        self.raw_categories = categories
        self.categories_map = {c["name"]: c["id"] for c in categories}
        cat_names = list(self.categories_map.keys())
        self.category_opt.configure(values=cat_names)
        self.lbl_cat_match.configure(text=f"{len(cat_names)} categories")

        if self.medicine and self.medicine.get("category_name") in self.categories_map:
            self.category_var.set(self.medicine["category_name"])
        else:
            self.category_var.set(cat_names[0])

    def _filter_categories(self, event=None):
        q = self.entry_cat_search.get().strip().lower()
        if not hasattr(self, "raw_categories") or not self.raw_categories:
            return

        if not q:
            matches = list(self.categories_map.keys())
            self.lbl_cat_match.configure(text=f"{len(matches)} categories")
        else:
            matches = [
                c["name"] for c in self.raw_categories
                if q in c["name"].lower() or (c.get("description") and q in c["description"].lower())
            ]
            self.lbl_cat_match.configure(text=f"{len(matches)} matching" if matches else "0 matches")

        if matches:
            self.category_opt.configure(values=matches)
            if self.category_var.get() not in matches:
                self.category_var.set(matches[0])
        else:
            self.category_opt.configure(values=["No matching categories found"])
            self.category_var.set("No matching categories found")

    def _on_cat_search_enter(self, event=None):
        if hasattr(self, "entry_mfg"):
            self.entry_mfg.focus_set()

    def _clear_cat_search(self):
        self.entry_cat_search.delete(0, "end")
        self._filter_categories()
        self.entry_cat_search.focus_set()

    def _save(self):
        code = self.entry_code.get().strip().upper()
        name = self.entry_name.get().strip()
        generic = self.entry_generic.get().strip() or None
        cat_name = self.category_var.get()
        mfg = self.entry_mfg.get().strip() or None
        unit = self.unit_var.get()
        rx = self.rx_var.get()
        active = self.active_var.get()

        if not code or not name:
            self.lbl_error.configure(text="Medicine Code and Brand Name are required.")
            return

        if cat_name not in self.categories_map:
            self.lbl_error.configure(text="Please select a valid Category.")
            return

        try:
            gst_val = float(self.entry_gst.get().strip() or 12.0)
        except ValueError:
            self.lbl_error.configure(text="GST % must be a valid number (0-100).")
            return
        mrp_raw = self.entry_mrp.get().strip()
        mrp_val = None
        if mrp_raw:
            try:
                mrp_val = float(mrp_raw)
            except ValueError:
                self.lbl_error.configure(text="MRP Ceiling must be a valid number.")
                return

        payload = {
            "medicine_code": code,
            "name": name,
            "generic_name": generic,
            "category_id": self.categories_map[cat_name],
            "manufacturer": mfg,
            "strength": self.entry_strength.get().strip() or None,
            "hsn_code": self.entry_hsn.get().strip() or None,
            "gst_rate": gst_val,
            "mrp": mrp_val,
            "unit_of_measurement": unit,
            "reorder_level": 10,
            "prescription_required": rx,
            "is_active": active
        }

        self.btn_save.configure(state="disabled", text="Saving...")
        self.lbl_error.configure(text="")

        def _do():
            if self.medicine:
                return self.api_client.update_medicine(self.medicine["id"], payload)
            else:
                return self.api_client.create_medicine(payload)

        run_in_background(_do, on_success=lambda _: self._on_done(), on_error=self._on_err)

    def _on_done(self):
        if self.on_success:
            self.on_success()
        self.destroy()

    def _on_err(self, msg: Any):
        self.btn_save.configure(state="normal", text="Save Product")
        clean_msg = str(msg).replace("RuntimeError: ", "")
        self.lbl_error.configure(text=clean_msg)


class MedicineView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient, read_only: Optional[bool] = None):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        if read_only is None:
            role = ((api_client.current_user or {}).get("role") or "").lower()
            self.read_only = role in ("cashier", "customer")
        else:
            self.read_only = read_only
        self.raw_medicines: List[Dict[str, Any]] = []

        self._build_ui()
        self.load_medicines()

    def _build_ui(self):
        # 1. Clean SaaS PageHeader
        self.page_header = PageHeader(
            self,
            title="Medicines Formulary",
            subtitle="Master pharmaceutical catalog, SKUs, stock thresholds & formulations",
            primary_text="+ Add Medicine" if not self.read_only else None,
            primary_command=self._open_add_modal if not self.read_only else None,
            on_refresh=self.load_medicines,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.lbl_count = self.page_header.lbl_sub

        # 2. 3 KPI Summary Cards
        cards_row = ctk.CTkFrame(self, fg_color="transparent")
        cards_row.pack(fill="x", padx=15, pady=(0, 10))

        self.card_total = StatCard(cards_row, title="Total Products", value="—", subtitle="Catalog master items", icon_name="pill", variant="primary")
        self.card_low = StatCard(cards_row, title="Low Stock Items", value="—", subtitle="At or below reorder level", icon_name="alert", variant="warning")
        self.card_out = StatCard(cards_row, title="Out of Stock", value="—", subtitle="Requires immediate PO", icon_name="package", variant="danger")
        self._kpi_grid = ResponsiveGrid(cards_row, [self.card_total, self.card_low, self.card_out], max_cols=3)

        # 3. Search & Filter Bar
        filter_bar = ctk.CTkFrame(self, fg_color="transparent")
        filter_bar.pack(fill="x", padx=20, pady=(0, 10))

        self.search_entry = ctk.CTkEntry(
            filter_bar,
            placeholder_text="Search brand name, SKU, or generic composition...",
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.search_entry.bind("<KeyRelease>", self._apply_filters)

        self.btn_clear_search = ctk.CTkButton(
            filter_bar,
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

        self.cat_filter_var = ctk.StringVar(value="All Categories")
        self.cat_filter_opt = ctk.CTkOptionMenu(
            filter_bar,
            variable=self.cat_filter_var,
            values=["All Categories"],
            height=36,
            width=160,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=lambda _v: self._apply_filters()
        )
        self.cat_filter_opt.pack(side="left", padx=(0, 8))

        self.stock_filter_var = ctk.StringVar(value="All Stock Levels")
        self.stock_filter_opt = ctk.CTkOptionMenu(
            filter_bar,
            variable=self.stock_filter_var,
            values=["All Stock Levels", "In Stock Only", "Low Stock (≤Reorder)", "Out of Stock (0)", "Overstock"],
            height=36,
            width=155,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=lambda _v: self._apply_filters()
        )
        self.stock_filter_opt.pack(side="left", padx=(0, 8))

        self.sort_var = ctk.StringVar(value="Name (A-Z)")
        self.sort_opt = ctk.CTkOptionMenu(
            filter_bar,
            variable=self.sort_var,
            values=["Name (A-Z)", "Name (Z-A)", "Category-wise", "Brand-wise", "Stock (Low-High)", "Stock (High-Low)"],
            height=36,
            width=145,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=lambda _v: self._apply_filters(),
        )
        self.sort_opt.pack(side="left", padx=(0, 8))

        self.status_filter_var = ctk.StringVar(value="All Statuses")
        self.status_filter_opt = ctk.CTkOptionMenu(
            filter_bar,
            variable=self.status_filter_var,
            values=["All Statuses", "Active Only", "Inactive Only"],
            height=36,
            width=120,
            corner_radius=Theme.RADIUS_INPUT,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
            command=lambda _v: self._apply_filters()
        )
        self.status_filter_opt.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            filter_bar,
            text="Export CSV",
            width=84,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._export_csv,
        ).pack(side="left", padx=(0, 4))

        if not self.read_only:
            ctk.CTkButton(
                filter_bar,
                text="Import CSV",
                width=84,
                height=36,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(11, weight="bold"),
                command=self._import_csv,
            ).pack(side="left")

        # DataTable
        columns = [
            {"key": "medicine_code", "title": "SKU Code", "weight": 2, "sortable": True, "formatter": self._format_sku},
            {"key": "name", "title": "Product / Brand Name", "weight": 3, "sortable": True},
            {"key": "category_name", "title": "Therapeutic Class", "weight": 2, "sortable": True},
            {"key": "unit_of_measurement", "title": "Unit", "weight": 1, "sortable": True},
            {"key": "total_stock", "title": "In Stock", "weight": 2, "sortable": True, "formatter": self._format_stock},
            {"key": "is_active", "title": "Status", "weight": 1, "sortable": True, "formatter": self._format_status}
        ]

        if self.read_only:
            actions = [
                {"icon": "👁 View", "width": 58, "command": self._view_details},
            ]
        else:
            actions = [
                {"icon": "👁 View", "width": 58, "command": self._view_details},
                {"icon": "✏ Edit", "width": 54, "command": self._open_edit_modal},
                {"icon": "🗑 Delete", "width": 68, "fg_color": Theme.DANGER_BG, "hover_color": "#FCA5A5", "text_color": Theme.DANGER_TEXT, "command": self._prompt_delete}
            ]

        self.table = DataTable(
            self,
            columns=columns,
            actions=actions,
            page_size=10,
            empty_title="No Medicines Match Criteria",
            empty_desc="Try clearing the search or category filters, or click '➕ New Medicine' to register a new product."
        )
        self.table.pack(fill="both", expand=True, padx=20, pady=(0, 15))

    def _format_sku(self, parent, val, row):
        return ctk.CTkLabel(
            parent,
            text=str(val or "—"),
            font=accessibility_manager.get_font(12, weight="bold", family="Consolas"),
            text_color=Theme.PRIMARY,
            anchor="w"
        )

    def _format_stock(self, parent, val, row):
        stock = val if val is not None else 0
        reorder = row.get("reorder_level", 10)
        unit = row.get("unit_of_measurement", "Units")

        if stock == 0:
            return StatusBadge(parent, text=f"0 {unit} (Out of Stock)", variant="danger")
        elif stock <= reorder:
            return StatusBadge(parent, text=f"{stock} {unit} (Low)", variant="warning")
        else:
            return StatusBadge(parent, text=f"{stock} {unit}", variant="success")

    def _format_status(self, parent, val, row):
        if val:
            return StatusBadge(parent, text="Active", variant="success")
        return StatusBadge(parent, text="Inactive", variant="neutral")

    def _view_details(self, medicine):
        details = {
            "Product Name": medicine.get("name"),
            "SKU / Code": medicine.get("medicine_code"),
            "Generic Composition": medicine.get("generic_name") or "None Specified",
            "Category": medicine.get("category_name") or "Unclassified",
            "Formulation Unit": medicine.get("unit_of_measurement"),
            "Manufacturer": medicine.get("manufacturer") or "Unlisted",
            "Physical Stock": f"{medicine.get('total_stock', 0)} Units On-Hand",
            "Reorder Threshold": f"{medicine.get('reorder_level', 10)} Units",
            "Prescription Required": "Yes (Rx Required)" if medicine.get("prescription_required") else "No (Over The Counter)",
            "Catalog Active": "Active in Formulary" if medicine.get("is_active") else "Inactive / Archived",
            "Record ID": medicine.get("id")
        }
        DetailModal(self.winfo_toplevel(), title="Medicine Formulary Details", subtitle="Clinical Master Specification", data_dict=details)

    def _open_add_modal(self):
        MedicineModal(self.winfo_toplevel(), self.api_client, on_success=self._on_medicine_saved)

    def _on_medicine_saved(self):
        self.load_medicines()
        self.lbl_count.configure(
            text="✓ Product saved to formulary and synchronized with Inventory.",
            text_color=Theme.SUCCESS_TEXT,
        )

    def _open_edit_modal(self, medicine):
        MedicineModal(self.winfo_toplevel(), self.api_client, medicine=medicine, on_success=self.load_medicines)

    def _prompt_delete(self, medicine):
        ConfirmDialog(
            self.winfo_toplevel(),
            title=f"Delete '{medicine['name']}'?",
            message="Are you sure you want to remove this product? If it has no stock batches, it will be deleted permanently. If it has historical batches, it will be deactivated.",
            confirm_text="Delete Product",
            is_destructive=True,
            on_confirm=lambda: self._execute_delete(medicine["id"])
        )

    def _execute_delete(self, med_id: str):
        self.lbl_count.configure(text="⏳ Removing product from catalog...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: self.api_client.delete_medicine(med_id),
            on_success=lambda _: self.load_medicines(),
            on_error=lambda e: self.lbl_count.configure(text=f"Error removing product: {e}", text_color=Theme.DANGER_TEXT)
        )

    def _apply_filters(self, event=None):
        q = self.search_entry.get().strip().lower()
        cat_filter = self.cat_filter_var.get()
        stock_filter = self.stock_filter_var.get()
        status_filter = self.status_filter_var.get()
        sort_choice = self.sort_var.get() if hasattr(self, "sort_var") else "Name (A-Z)"

        def match(m):
            if q:
                hay = " ".join([
                    str(m.get("name", "")),
                    str(m.get("medicine_code", "")),
                    str(m.get("generic_name", "")),
                    str(m.get("category_name", "")),
                    str(m.get("manufacturer", "")),
                ]).lower()
                if q not in hay:
                    return False

            if cat_filter != "All Categories" and m.get("category_name") != cat_filter:
                return False

            stock = int(m.get("total_stock", 0) or 0)
            reorder = int(m.get("reorder_level", 10) or 10)
            over_lim = max(reorder * 10, 300)
            if stock_filter == "In Stock Only" and stock <= 0:
                return False
            if stock_filter.startswith("Low Stock") and (stock > reorder or stock == 0):
                return False
            if stock_filter == "Out of Stock (0)" and stock > 0:
                return False
            if stock_filter == "Overstock" and stock < over_lim:
                return False

            if status_filter == "Active Only" and not m.get("is_active"):
                return False
            if status_filter == "Inactive Only" and m.get("is_active"):
                return False

            return True

        filtered = [m for m in self.raw_medicines if match(m)]
        sort_keys = {
            "Name (A-Z)": lambda m: (m.get("name") or "").lower(),
            "Name (Z-A)": lambda m: (m.get("name") or "").lower(),
            "Category-wise": lambda m: ((m.get("category_name") or "zzz").lower(), (m.get("name") or "").lower()),
            "Brand-wise": lambda m: ((m.get("manufacturer") or "zzz").lower(), (m.get("name") or "").lower()),
            "Stock (Low-High)": lambda m: int(m.get("total_stock", 0) or 0),
            "Stock (High-Low)": lambda m: int(m.get("total_stock", 0) or 0),
        }
        filtered.sort(key=sort_keys.get(sort_choice, sort_keys["Name (A-Z)"]), reverse=sort_choice in ("Name (Z-A)", "Stock (High-Low)"))
        self.table.set_data(filtered)

    def _export_csv(self):
        os.makedirs("exports", exist_ok=True)
        default_path = os.path.join("exports", f"medicines_formulary_{date.today().isoformat()}.csv")
        out_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialdir="exports",
            initialfile=f"medicines_formulary_{date.today().isoformat()}.csv",
            filetypes=[("CSV files", "*.csv")],
        ) or default_path

        def _do():
            csv_text = self.api_client.export_medicines_csv()
            with open(out_path, "w", encoding="utf-8", newline="") as fh:
                fh.write(csv_text)
            return out_path

        run_in_background(
            _do,
            on_success=lambda p: self.lbl_count.configure(text=f"✓ Exported formulary CSV: {p}", text_color=Theme.SUCCESS_TEXT),
            on_error=lambda e: self.lbl_count.configure(text=f"CSV export error: {e}", text_color=Theme.DANGER_TEXT),
        )

    def _import_csv(self):
        path = filedialog.askopenfilename(title="Select Medicines CSV", filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                rows = []
                for r in reader:
                    code = (r.get("medicine_code") or r.get("sku") or "").strip()
                    name = (r.get("name") or "").strip()
                    if not code or not name:
                        continue
                    rows.append({
                        "medicine_code": code,
                        "name": name,
                        "generic_name": (r.get("generic_name") or "").strip() or None,
                        "category_name": (r.get("category_name") or r.get("category") or "Tablets").strip() or "Tablets",
                        "manufacturer": (r.get("manufacturer") or r.get("brand") or "").strip() or None,
                        "unit_of_measurement": (r.get("unit_of_measurement") or r.get("unit") or "Tablets").strip() or "Tablets",
                        "reorder_level": int(r.get("reorder_level") or 10),
                        "prescription_required": str(r.get("prescription_required", "")).lower() in ("true", "1", "yes"),
                    })
            if not rows:
                self.lbl_count.configure(text="CSV contained no valid medicine_code + name rows.", text_color=Theme.DANGER_TEXT)
                return
            self.lbl_count.configure(text=f"⏳ Importing {len(rows)} medicines...", text_color=Theme.TEXT_MUTED)
            run_in_background(
                lambda: self.api_client.bulk_import_medicines(rows),
                on_success=lambda res: (
                    self.lbl_count.configure(
                        text=f"✓ Import complete: {res.get('created', 0)} created, {res.get('updated', 0)} updated, {res.get('skipped', 0)} skipped.",
                        text_color=Theme.SUCCESS_TEXT,
                    ),
                    self.load_medicines(),
                ),
                on_error=lambda e: self.lbl_count.configure(text=f"Import error: {e}", text_color=Theme.DANGER_TEXT),
            )
        except Exception as exc:
            self.lbl_count.configure(text=f"CSV parse error: {exc}", text_color=Theme.DANGER_TEXT)

    def _clear_search(self):
        self.search_entry.delete(0, "end")
        self._apply_filters()
        self.search_entry.focus()

    def load_medicines(self):
        self.lbl_count.configure(text="⏳ Querying database via FastAPI...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: self.api_client.list_medicines(limit=1000),
            on_success=self._render_medicines,
            on_error=lambda e: self.lbl_count.configure(text=f"API Error: {e}", text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _render_medicines(self, medicines):
        self.raw_medicines = medicines or []
        total = len(self.raw_medicines)
        low_count = sum(1 for m in self.raw_medicines if 0 < (m.get("total_stock") or 0) <= m.get("reorder_level", 10))
        out_count = sum(1 for m in self.raw_medicines if (m.get("total_stock") or 0) <= 0)
        active_count = sum(1 for m in self.raw_medicines if m.get("is_active"))

        # Update KPI Summary Cards
        self.card_total.update_value(str(total), f"{active_count} active items")
        self.card_low.update_value(str(low_count), "At or below reorder level")
        self.card_out.update_value(str(out_count), "Zero physical stock")

        # Update categories list in filter menu
        cats = sorted(list(set(m.get("category_name") for m in self.raw_medicines if m.get("category_name"))))
        if cats:
            current = self.cat_filter_var.get()
            self.cat_filter_opt.configure(values=["All Categories"] + cats)
            if current in cats or current == "All Categories":
                self.cat_filter_var.set(current)
            else:
                self.cat_filter_var.set("All Categories")

        self.lbl_count.configure(
            text=f"Total: {total} products registered in PostgreSQL formulary",
            text_color=Theme.TEXT_MUTED
        )
        self.table.set_data(self.raw_medicines)
        if self.search_entry.get().strip() or self.cat_filter_var.get() != "All Categories" or self.stock_filter_var.get() != "All Stock Levels" or self.status_filter_var.get() != "All Statuses":
            self._apply_filters()

    def on_viewport_resize(self, width: int):
        if hasattr(self, "_kpi_grid"):
            self._kpi_grid.update_for_width(width)
