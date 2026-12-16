import customtkinter as ctk
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime, timezone
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components import (
    StatCard,
    ChartCard,
    DataTable,
    PageHeader,
    SectionCard,
    StatusBadge,
    ResponsiveGrid,
)
from app.client.api_client import APIClient


class InventoryManagerView(ctk.CTkFrame):
    """
    Panel 5: Inventory Manager Commercial Dashboard.
    5 KPIs (Items, Low Stock, Expiring, Pending POs, Suppliers), Stock Health Chart,
    Expiry Alerts & Recent Stock Updates cards, Wholesale POs, Movement Audit Trail,
    Batch Lots table, and Supplier Directory.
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
        self.selected_po = None
        self._kpi_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()

    def _nav(self, route: str, open_add: bool = False):
        if self.on_navigate:
            try:
                self.on_navigate(route, open_add=open_add)
            except TypeError:
                self.on_navigate(route)

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "Warehouse Operations")

        # 1. SaaS PageHeader + Quick Actions
        self.page_header = PageHeader(
            self,
            title=f"Inventory Control — {pharm_name}",
            subtitle="Stock levels, FEFO expiration alerts, wholesale purchase orders & cycle counts",
            primary_text="+ Create Purchase Order",
            primary_command=self._open_create_po_modal,
            on_refresh=self.load_data,
        )
        self.page_header.add_secondary_button("+ Add Stock", self._open_add_stock_modal, width=98)
        self.page_header.add_secondary_button("Update Inventory", self._open_adjustment_modal, width=122)
        self.page_header.add_secondary_button("View Suppliers", lambda: self._nav("suppliers"), width=110)
        self.page_header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))

        # 2. 5 KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=19, pady=(0, 8))

        self.card_units = StatCard(self.kpi_frame, title="Total Inventory Items", value="0", subtitle="0 stock units available", icon_name="package", variant="primary")
        self.card_reorders = StatCard(self.kpi_frame, title="Low Stock Items", value="0", subtitle="Below reorder level", icon_name="alert", variant="warning")
        self.card_expired = StatCard(self.kpi_frame, title="Expiring Medicines", value="0", subtitle="0 expired quarantined", icon_name="alert", variant="danger")
        self.card_pos = StatCard(self.kpi_frame, title="Pending Purchase Orders", value="0", subtitle="Open wholesale orders", icon_name="shopping_cart", variant="info")
        self.card_suppliers = StatCard(self.kpi_frame, title="Total Suppliers", value="0", subtitle="Active distributors", icon_name="truck", variant="navy")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_units, self.card_reorders, self.card_expired, self.card_pos, self.card_suppliers],
            max_cols=5,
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

        self.tab_overview = self.tabview.add("Inventory Status & Alerts")
        self.tab_pos = self.tabview.add("Wholesale Purchase Orders")
        self.tab_cycle_counts = self.tabview.add("Cycle Counts")
        self.tab_movements = self.tabview.add("Stock Movement History")
        self.tab_inventory = self.tabview.add("Batch Inventory & Lots")
        self.tab_suppliers = self.tabview.add("Supplier Overview")

        self._build_overview_tab()
        self._build_po_tab()
        self._build_cycle_counts_tab()
        self._build_movements_tab()
        self._build_inventory_tab()
        self._build_suppliers_tab()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)

    def _build_overview_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_overview, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=6, pady=6)

        self.chart_stock_status = ChartCard(scroll, title="Inventory Status Breakdown", subtitle="Healthy lots vs Low-Stock, Expiring & Expired alerts", height=220)
        self.chart_stock_status.pack(fill="x", padx=4, pady=(4, 10))

        cols_row = ctk.CTkFrame(scroll, fg_color="transparent")
        cols_row.pack(fill="x", padx=4, pady=(0, 8))
        cols_row.grid_columnconfigure((0, 1), weight=1)

        self.sec_expiry_alerts = SectionCard(
            cols_row,
            title="Expiry Alerts",
            subtitle="Batches expiring within 30 days or quarantined",
            action_text="All Lots",
            action_command=lambda: self.tabview.set("Batch Inventory & Lots"),
        )
        self.sec_expiry_alerts.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.sec_recent_updates = SectionCard(
            cols_row,
            title="Recent Stock Updates",
            subtitle="Latest physical counts, PO receipts & adjustments",
            action_text="Full Ledger",
            action_command=lambda: self.tabview.set("Stock Movement History"),
        )
        self.sec_recent_updates.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

    def _build_po_tab(self):
        tab = self.tab_pos
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 8))

        ctk.CTkLabel(toolbar, text="Order Status:", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=(0, 8))
        self.cmb_po_status = ctk.CTkComboBox(toolbar, values=["All", "Draft", "Pending", "Confirmed", "Shipped", "Received", "Rejected"], width=130, **Theme.combobox_style(), command=lambda _v: self.load_data())
        self.cmb_po_status.pack(side="left")

        ctk.CTkButton(
            toolbar,
            text="Receive Selected PO",
            height=32,
            corner_radius=6,
            font=accessibility_manager.get_font(11, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._on_receive_selected_po
        ).pack(side="right")

        ctk.CTkButton(
            toolbar,
            text="🔄 Auto-PO Drafts",
            height=32,
            corner_radius=6,
            font=accessibility_manager.get_font(11, weight="bold"),
            fg_color=Theme.SECONDARY,
            text_color=Theme.SECONDARY_TEXT,
            hover_color=Theme.SECONDARY_HOVER,
            command=self._generate_auto_po_drafts
        ).pack(side="right", padx=(0, 8))

        cols = [
            {"key": "po_number", "title": "PO #", "weight": 1, "align": "w"},
            {"key": "supplier_name", "title": "Supplier", "weight": 2, "align": "w"},
            {"key": "order_date", "title": "Ordered Date", "weight": 1, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "total_amount", "title": "Total (₹)", "weight": 1, "align": "e"},
            {"key": "items_count", "title": "Lines", "weight": 1, "align": "center"},
            {"key": "notes", "title": "Notes", "weight": 2, "align": "w"},
        ]
        po_actions = [
            {"icon": "Submit", "width": 64, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": self._submit_po_draft},
            {"icon": "Receive", "width": 70, "fg_color": Theme.SUCCESS_BG, "text_color": Theme.SUCCESS_TEXT, "command": lambda r: ReceiveGoodsModal(self.winfo_toplevel(), self.api_client, r, on_received=self.load_data)},
        ]
        self.tbl_pos = DataTable(tab, columns=cols, actions=po_actions, on_row_select=self._on_select_po, show_search=True, search_placeholder="Search PO # or supplier...")
        self.tbl_pos.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_cycle_counts_tab(self):
        tab = self.tab_cycle_counts
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 8))
        self.lbl_cc_info = ctk.CTkLabel(
            bar,
            text="Scheduled physical stock cycle counts & variance reconciliation",
            font=accessibility_manager.get_font(12),
            text_color=Theme.TEXT_MUTED,
        )
        self.lbl_cc_info.pack(side="left")
        ctk.CTkButton(
            bar,
            text="+ Schedule Cycle Count",
            height=32,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._create_cycle_count,
        ).pack(side="right")

        cols = [
            {"key": "count_number", "title": "Count #", "weight": 2, "align": "w"},
            {"key": "scheduled_date", "title": "Scheduled Date", "weight": 1, "align": "center"},
            {"key": "items_count", "title": "Batches", "weight": 1, "align": "center"},
            {"key": "total_absolute_variance", "title": "Abs Variance", "weight": 1, "align": "e"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "created_by", "title": "Scheduled By", "weight": 1, "align": "w"},
        ]
        actions = [
            {"icon": "Count / Reconcile", "width": 120, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._open_reconcile_cc_modal},
        ]
        self.tbl_cycle_counts = DataTable(tab, columns=cols, actions=actions, show_search=True, search_placeholder="Search cycle count #...")
        self.tbl_cycle_counts.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_movements_tab(self):
        tab = self.tab_movements
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "timestamp", "title": "Timestamp", "weight": 2, "align": "center"},
            {"key": "medicine_name", "title": "Medicine", "weight": 2, "align": "w"},
            {"key": "batch_number", "title": "Batch #", "weight": 1, "align": "w"},
            {"key": "movement_type", "title": "Type", "weight": 1, "align": "center", "badge": True},
            {"key": "quantity_change", "title": "Change", "weight": 1, "align": "e"},
            {"key": "balance_after", "title": "Balance", "weight": 1, "align": "e"},
            {"key": "performed_by", "title": "Actor", "weight": 1, "align": "w"},
            {"key": "reason", "title": "Justification", "weight": 3, "align": "w"},
        ]
        self.tbl_movements = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search medicine, batch, actor, or reason...")
        self.tbl_movements.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_inventory_tab(self):
        tab = self.tab_inventory
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "medicine_name", "title": "Medicine Formulation", "weight": 3, "align": "w"},
            {"key": "batch_number", "title": "Batch Lot #", "weight": 2, "align": "w"},
            {"key": "cost_price", "title": "Unit Cost (₹)", "weight": 1, "align": "e"},
            {"key": "selling_price", "title": "Retail MRP (₹)", "weight": 1, "align": "e"},
            {"key": "current_stock", "title": "Units", "weight": 1, "align": "e"},
            {"key": "expiry_date", "title": "Expiry Date", "weight": 1, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_inventory = DataTable(
            tab,
            columns=cols,
            show_search=True,
            search_placeholder="Search batches...",
            filter_key="status",
            filter_options=["All", "In Stock", "Expiring", "Expired"],
        )
        self.tbl_inventory.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_suppliers_tab(self):
        tab = self.tab_suppliers
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        cols = [
            {"key": "name", "title": "Supplier Company", "weight": 3, "align": "w"},
            {"key": "contact_person", "title": "Contact Person", "weight": 2, "align": "w"},
            {"key": "phone", "title": "Phone", "weight": 2, "align": "w"},
            {"key": "email", "title": "Email", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_suppliers = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search distributors...")
        self.tbl_suppliers.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing batch stock, expiry & wholesale orders...", text_color=Theme.TEXT_MUTED)
        st = self.cmb_po_status.get()

        def _fetch():
            return {
                "metrics": self.api_client.get_inventory_manager_dashboard(),
                "supps": self.api_client.list_suppliers(),
                "orders": self.api_client.list_purchase_orders(status=st),
                "cycle_counts": self.api_client.list_cycle_counts(),
                "movements": self.api_client.list_stock_movements(),
                "batches": self.api_client.list_inventory_register(),
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"Inventory sync error: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        metrics = payload.get("metrics") or {}
        self.card_units.update_value(
            str(metrics.get("total_inventory_items", 0)),
            subtitle=f"{metrics.get('total_stock_units', 0):,} warehouse units"
        )
        self.card_reorders.update_value(str(metrics.get("low_stock_products", 0)))
        self.card_expired.update_value(
            str(metrics.get("expiring_products", 0)),
            subtitle=f"{metrics.get('expired_batches', 0)} quarantined expired"
        )
        self.card_pos.update_value(str(metrics.get("pending_purchase_orders", 0)))
        self.card_suppliers.update_value(str(metrics.get("active_suppliers", 0)))

        sh = metrics.get("stock_health", {})
        def _draw_status(fig, p):
            vals = [sh.get("healthy", 0), sh.get("low_stock", 0), sh.get("expiring", 0), sh.get("expired", 0)]
            if sum(vals) == 0:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = ["Healthy Lots", "Low Stock Items", "Expiring (30d)", "Expired Lots"]
            colors = [p["teal"], p["amber"], p["blue"], p["red"]]
            ax.bar(labels, vals, color=colors, width=0.45)
            ax.tick_params(colors=p["muted"], labelsize=9)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        self.chart_stock_status.render(_draw_status, "No inventory lots recorded yet.")

        for w in self.sec_expiry_alerts.body.winfo_children():
            w.destroy()
        exp_list = metrics.get("expiry_alerts", [])
        if not exp_list:
            ctk.CTkLabel(self.sec_expiry_alerts.body, text="No expiring or expired lots detected.", font=accessibility_manager.get_font(11), text_color=Theme.SUCCESS_TEXT).pack(pady=10)
        else:
            for b in exp_list[:6]:
                r = ctk.CTkFrame(self.sec_expiry_alerts.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                r.pack(fill="x", pady=2)
                ctk.CTkLabel(r, text=f"{b['medicine_name']} ({b['batch_number']}) • {b['quantity']}u", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=5)
                StatusBadge(r, text=f"{b['status']} {b['expiry_date']}", variant=b["status"].lower()).pack(side="right", padx=8, pady=4)

        for w in self.sec_recent_updates.body.winfo_children():
            w.destroy()
        movs = metrics.get("recent_movements", [])
        if not movs:
            ctk.CTkLabel(self.sec_recent_updates.body, text="No stock movement updates logged yet.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=10)
        else:
            for m in movs[:6]:
                r = ctk.CTkFrame(self.sec_recent_updates.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                r.pack(fill="x", pady=2)
                sign = "+" if int(m.get("quantity_change", 0)) > 0 else ""
                ctk.CTkLabel(r, text=f"{m['medicine_name']} ({m['batch_number']}) {sign}{m['quantity_change']}", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=5)
                StatusBadge(r, text=m.get("movement_type", "UPDATE"), variant="info").pack(side="right", padx=8, pady=4)

        supps = payload.get("supps") or []
        self.tbl_suppliers.set_data([
            {
                "name": s.get("name", ""),
                "contact_person": s.get("contact_person") or "—",
                "phone": s.get("phone") or "—",
                "email": s.get("email") or "—",
                "status": "Active" if s.get("is_active") else "Inactive",
            }
            for s in supps
        ])

        self.tbl_pos.set_data(payload.get("orders") or [])
        if hasattr(self, "tbl_cycle_counts"):
            self.tbl_cycle_counts.set_data(payload.get("cycle_counts") or [])
        self.tbl_movements.set_data(payload.get("movements") or [])

        batches = payload.get("batches") or []
        b_data = []
        for b in batches:
            is_exp = b.get("is_expired", False)
            has_batch = b.get("has_batch", True)
            days = int(b.get("days_until_expiry", 999) or 999)
            alert = "Expired" if (has_batch and is_exp) else ("Expiring" if (has_batch and days <= 30) else ("In Stock" if int(b.get("quantity", 0) or 0) > 0 else "Out of Stock"))
            b_data.append({
                "medicine_name": b.get("medicine_name") or "Medicine",
                "batch_number": b.get("batch_number") or "UNSTOCKED",
                "cost_price": f"₹{float(b.get('cost_price') or 0):.2f}",
                "selling_price": f"₹{float(b.get('selling_price') or 0):.2f}",
                "current_stock": b.get("quantity", 0),
                "expiry_date": "—" if str(b.get("expiry_date", "")) == "9999-12-31" else str(b.get("expiry_date", "")),
                "status": alert
            })
        self.tbl_inventory.set_data(b_data)

    def _on_select_po(self, row: Dict[str, Any]):
        self.selected_po = row

    def _open_create_po_modal(self):
        CreatePurchaseOrderModal(self.winfo_toplevel(), self.api_client, on_created=self.load_data)

    def _on_receive_selected_po(self):
        if not self.selected_po:
            return
        ReceiveGoodsModal(self.winfo_toplevel(), self.api_client, self.selected_po, on_received=self.load_data)

    def _open_add_stock_modal(self):
        from app.ui.inventory.inventory_view import AddStockModal
        AddStockModal(self.winfo_toplevel(), self.api_client, on_success=self.load_data)

    def _open_adjustment_modal(self):
        AdjustStockModal(self.winfo_toplevel(), self.api_client, on_adjusted=self.load_data)

    def _generate_auto_po_drafts(self):
        run_in_background(
            lambda: self.api_client.generate_auto_po_drafts(),
            on_success=lambda res: (
                self.page_header.lbl_sub.configure(
                    text=f"✓ Auto-PO scanner generated {res.get('drafts_created', 0)} Draft Purchase Order(s).",
                    text_color=Theme.SUCCESS_TEXT,
                ),
                self.load_data(),
            ),
            on_error=lambda err: self.page_header.lbl_sub.configure(text=str(err).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _submit_po_draft(self, row: Dict[str, Any]):
        if str(row.get("status", "")) != "Draft":
            self.page_header.lbl_sub.configure(text="Only 'Draft' POs can be submitted to suppliers.", text_color=Theme.WARNING_TEXT)
            return
        run_in_background(
            lambda: self.api_client.submit_po_draft(row["id"]),
            on_success=lambda _r: self.load_data(),
            on_error=lambda err: self.page_header.lbl_sub.configure(text=str(err).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _create_cycle_count(self):
        run_in_background(
            lambda: self.api_client.create_cycle_count({"notes": "Scheduled audit cycle count"}),
            on_success=lambda res: (
                self.lbl_cc_info.configure(text=f"✓ Created Cycle Count {res.get('count_number')}", text_color=Theme.SUCCESS_TEXT),
                self.load_data(),
            ),
            on_error=lambda err: self.lbl_cc_info.configure(text=str(err).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT),
            widget=self,
        )

    def _open_reconcile_cc_modal(self, row: Dict[str, Any]):
        items = row.get("items") or []
        if not items or str(row.get("status", "")) == "Completed":
            self.lbl_cc_info.configure(text=f"Cycle count {row.get('count_number')} is already finalized.", text_color=Theme.TEXT_MUTED)
            return
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title(f"Reconcile Cycle Count — {row.get('count_number')}")
        win.geometry("560x480")
        Theme.style_modal(win)
        win.grab_set()

        ctk.CTkLabel(win, text=f"Physical Count Verification ({row.get('count_number')})", font=accessibility_manager.get_font(15, weight="bold")).pack(anchor="w", padx=18, pady=(14, 6))
        scroll = ctk.CTkScrollableFrame(win, fg_color=Theme.BG_MUTED)
        scroll.pack(fill="both", expand=True, padx=16, pady=6)

        inputs = []
        for it in items[:25]:
            rf = ctk.CTkFrame(scroll, fg_color=Theme.BG_CARD, corner_radius=6)
            rf.pack(fill="x", pady=3, padx=4)
            ctk.CTkLabel(rf, text=f"{it['medicine_name']} ({it['batch_number']}) | Sys: {it['system_quantity']}", font=accessibility_manager.get_font(11, weight="bold"), anchor="w").pack(side="left", padx=8, pady=6)
            ent = ctk.CTkEntry(rf, width=80, height=28)
            ent.insert(0, str(it["system_quantity"]))
            ent.pack(side="right", padx=8, pady=4)
            inputs.append((it["id"], ent))

        lbl_e = ctk.CTkLabel(win, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        lbl_e.pack()

        def _commit():
            try:
                entries = [{"item_id": iid, "counted_quantity": int(e.get().strip()), "variance_reason": "Cycle count verification"} for iid, e in inputs]
                self.api_client.reconcile_cycle_count(row["id"], entries, auto_reconcile=True)
                win.destroy()
                self.load_data()
            except Exception as exc:
                lbl_e.configure(text=str(exc).replace("RuntimeError: ", "")[:75])

        ctk.CTkButton(win, text="Save & Reconcile Variances", height=36, fg_color=Theme.PRIMARY, command=_commit).pack(fill="x", padx=16, pady=(6, 14))


class CreatePurchaseOrderModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_created: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_created = on_created

        self.title("Create Wholesale Purchase Order")
        self.geometry("500x520")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text="Issue Purchase Order", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 12))

        ctk.CTkLabel(container, text="Select Distributor / Supplier *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.suppliers = self.api_client.list_suppliers()
        supp_names = [s.get("name", "Supplier") for s in self.suppliers] or ["No Suppliers Registered"]
        self.cmb_supplier = ctk.CTkComboBox(container, values=supp_names, height=34, font=accessibility_manager.get_font(12))
        self.cmb_supplier.pack(fill="x", padx=24, pady=(0, 6))

        ctk.CTkLabel(container, text="Select Medicine Formulation *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.medicines = self.api_client.list_medicines()
        med_names = [m.get("name", "Medicine") for m in self.medicines] or ["No Medicines"]
        self.cmb_medicine = ctk.CTkComboBox(container, values=med_names, height=34, font=accessibility_manager.get_font(12))
        self.cmb_medicine.pack(fill="x", padx=24, pady=(0, 6))

        row = ctk.CTkFrame(container, fg_color="transparent")
        row.pack(fill="x", padx=24, pady=4)

        col1 = ctk.CTkFrame(row, fg_color="transparent")
        col1.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(col1, text="Order Units *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.txt_qty = ctk.CTkEntry(col1, placeholder_text="e.g. 200", height=34)
        self.txt_qty.pack(fill="x")

        col2 = ctk.CTkFrame(row, fg_color="transparent")
        col2.pack(side="left", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(col2, text="Expected Unit Cost (₹) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.txt_cost = ctk.CTkEntry(col2, placeholder_text="e.g. 18.50", height=34)
        self.txt_cost.pack(fill="x")

        ctk.CTkLabel(container, text="Order Notes / Delivery Instructions", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(8, 2))
        self.txt_notes = ctk.CTkEntry(container, placeholder_text="Delivery by Friday, temperature controlled", height=34)
        self.txt_notes.pack(fill="x", padx=24, pady=(0, 10))

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(pady=2)

        ctk.CTkButton(
            container,
            text="Generate & Transmit Purchase Order",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(13, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=24, pady=(8, 16))

    def _submit(self):
        supp_name = self.cmb_supplier.get()
        med_name = self.cmb_medicine.get()
        qty_str = self.txt_qty.get().strip()
        cost_str = self.txt_cost.get().strip()

        if not qty_str or not cost_str:
            self.lbl_err.configure(text="Quantity and cost price are required.")
            return

        supp_id = next((s["id"] for s in self.suppliers if s.get("name") == supp_name), None)
        med_id = next((m["id"] for m in self.medicines if m.get("name") == med_name), None)

        if not supp_id or not med_id:
            self.lbl_err.configure(text="Please select valid supplier and medicine.")
            return

        try:
            qty = int(qty_str)
            cost = float(cost_str)
            self.api_client.create_purchase_order({
                "supplier_id": supp_id,
                "items": [{"medicine_id": med_id, "quantity": qty, "unit_cost_price": cost}],
                "notes": self.txt_notes.get().strip()
            })
            self.destroy()
            self.on_created()
        except Exception as e:
            self.lbl_err.configure(text=str(e)[:45])


class ReceiveGoodsModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, po_data: Dict[str, Any], on_received: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.po_data = po_data
        self.on_received = on_received

        self.title(f"Receive Goods Delivery for {po_data.get('po_number')}")
        self.geometry("480x440")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text=f"Receive PO: {self.po_data.get('po_number')}", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(16, 4))
        ctk.CTkLabel(container, text=f"Supplier: {self.po_data.get('supplier_name')} | Value: ₹{float(self.po_data.get('total_amount') or 0):,.2f}", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=24, pady=(0, 10))

        ctk.CTkLabel(container, text="Batch / Lot Number Stamped *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_lot = ctk.CTkEntry(container, placeholder_text=f"LOT-{datetime.now(timezone.utc).strftime('%m%d%H%M')}", height=34)
        self.txt_lot.pack(fill="x", padx=24, pady=(0, 6))

        ctk.CTkLabel(container, text="Quantity Received *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_qty = ctk.CTkEntry(container, placeholder_text="100", height=34)
        self.txt_qty.pack(fill="x", padx=24, pady=(0, 6))

        ctk.CTkLabel(container, text="Expiry Date (YYYY-MM-DD) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_exp = ctk.CTkEntry(container, placeholder_text="2028-12-31", height=34)
        self.txt_exp.pack(fill="x", padx=24, pady=(0, 6))
        self.txt_exp.insert(0, "2028-12-31")

        self.lbl_rcv_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(10), text_color=Theme.DANGER_TEXT, wraplength=400)
        self.lbl_rcv_err.pack(anchor="w", padx=24)

        ctk.CTkButton(
            container,
            text="Confirm Goods Receiving & Restock Inventory",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=24, pady=(8, 16))

    def _submit(self):
        po_id = self.po_data.get("id")
        lot = self.txt_lot.get().strip() or f"LOT-{datetime.now(timezone.utc).strftime('%m%d%H%M')}"
        qty_str = self.txt_qty.get().strip() or "100"
        exp = self.txt_exp.get().strip() or "2028-12-31"

        try:
            po_details = self.api_client.get_purchase_order_details(po_id)
            items = po_details.get("items", [])
            med_id = items[0]["medicine_id"] if items else None
            cost = items[0]["unit_cost_price"] if items else 20.0

            if not med_id:
                meds = self.api_client.list_medicines()
                med_id = meds[0]["id"] if meds else None

            batches_payload = [{
                "medicine_id": med_id,
                "quantity": int(qty_str),
                "cost_price": float(cost),
                "selling_price": float(cost) * 1.25,
                "batch_number": lot,
                "expiry_date": exp
            }]

            self.api_client.receive_purchase_order_goods(po_id, batches_payload)
            self.destroy()
            self.on_received()
        except Exception as e:
            if hasattr(self, "lbl_rcv_err"):
                self.lbl_rcv_err.configure(text=str(e).replace("RuntimeError: ", "")[:90])


class AdjustStockModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_adjusted: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_adjusted = on_adjusted

        self.title("Physical Stock Count Adjustment")
        self.geometry("450x420")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text="Stock Count Adjustment", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 12))

        ctk.CTkLabel(container, text="Select Medicine Batch *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.batches = self.api_client.list_batches()
        b_names = [f"{b.get('medicine_name')} ({b.get('batch_number')}) — Qty: {b.get('quantity')}" for b in self.batches] or ["No Batches"]
        self.cmb_batch = ctk.CTkComboBox(container, values=b_names, height=34, font=accessibility_manager.get_font(12))
        self.cmb_batch.pack(fill="x", padx=24, pady=(0, 6))

        ctk.CTkLabel(container, text="Verified Physical Quantity * (≥ 0)", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_qty = ctk.CTkEntry(container, placeholder_text="Enter counted physical quantity", height=34)
        self.txt_qty.pack(fill="x", padx=24, pady=(0, 6))

        ctk.CTkLabel(container, text="Mandatory TQM Audit Reason *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.cmb_reason = ctk.CTkComboBox(container, values=["Physical cycle count discrepancy", "Damaged packaging / broken vials", "Quality audit sample extraction", "Found misplaced stock in secondary rack"], height=34, font=accessibility_manager.get_font(12))
        self.cmb_reason.pack(fill="x", padx=24, pady=(0, 10))

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(pady=2)

        ctk.CTkButton(
            container,
            text="Record Stock Adjustment in Audit Ledger",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=24, pady=(10, 16))

    def _submit(self):
        qty_str = self.txt_qty.get().strip()
        reason = self.cmb_reason.get()

        if not qty_str:
            self.lbl_err.configure(text="Please enter the verified physical count.")
            return

        try:
            qty = int(qty_str)
            if qty < 0:
                self.lbl_err.configure(text="TQM Rule: Stock cannot be negative.")
                return

            sel_idx = self.cmb_batch._values.index(self.cmb_batch.get()) if self.cmb_batch.get() in self.cmb_batch._values else 0
            batch_id = self.batches[sel_idx]["id"]

            self.api_client.adjust_inventory_stock(batch_id, qty, reason)
            self.destroy()
            self.on_adjusted()
        except ValueError:
            self.lbl_err.configure(text="Invalid quantity number entered.")
        except Exception as e:
            self.lbl_err.configure(text=str(e)[:45])
