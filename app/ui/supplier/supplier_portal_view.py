import customtkinter as ctk
from typing import Dict, Any, Callable
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.stat_card import StatCard
from app.ui.components.data_table import DataTable
from app.ui.components.ui_primitives import PageHeader, ResponsiveGrid
from app.client.api_client import APIClient


class SupplierPortalView(ctk.CTkFrame):
    """
    Panel 6: Supplier / Wholesale Distributor Panel
    View assigned wholesale purchase orders, confirm/ship/reject with dispatch notes,
    track fulfillment status, view supplied catalog, and inspect payment ledger.
    """
    def __init__(self, parent, api_client: APIClient):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client

        self._build_ui()
        self.load_data()

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # 1. SaaS Page Header
        self.page_header = PageHeader(
            self,
            title="Wholesale Distributor & Supplier Portal",
            subtitle="Inbound purchase orders, dispatch confirmation & payment settlement ledger",
            primary_text="Respond to Selected PO",
            primary_command=self._on_respond_po,
            on_refresh=self.load_data,
        )
        self.page_header.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 10))

        # 2. Responsive KPI Grid
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 14))

        self.card_orders = StatCard(self.kpi_frame, title="Assigned Orders", value="0", subtitle="Total POs issued", icon_name="purchases", variant="navy")
        self.card_pending = StatCard(self.kpi_frame, title="Awaiting Acceptance", value="0", subtitle="Action required", icon_name="alert", variant="warning")
        self.card_fulfilled = StatCard(self.kpi_frame, title="Delivered & Received", value="0", subtitle="Stock accepted by pharmacy", icon_name="tqm", variant="success")
        self.card_business = StatCard(self.kpi_frame, title="Total Invoiced Value", value="₹0.00", subtitle="Gross trade volume", icon_name="billing", variant="primary")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_orders, self.card_pending, self.card_fulfilled, self.card_business],
            max_cols=4,
        )

        # 3. Tab Navigation
        self.tabview = ctk.CTkTabview(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 20))

        self.tab_orders = self.tabview.add("Inbound Purchase Orders")
        self.tab_catalog = self.tabview.add("Supplied Medicine Catalog")
        self.tab_ledger = self.tabview.add("Payment & Invoicing Ledger")

        self._build_orders_tab()
        self._build_catalog_tab()
        self._build_ledger_tab()

    def on_viewport_resize(self, width: int):
        if hasattr(self, "_kpi_grid"):
            self._kpi_grid.update_for_width(width)

    def _build_orders_tab(self):
        tab = self.tab_orders
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 10))

        ctk.CTkLabel(
            toolbar,
            text="Purchase Orders Assigned to Your Distribution Firm",
            font=accessibility_manager.get_font(13, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(side="left")

        ctk.CTkButton(
            toolbar,
            text="Respond / Confirm Selected PO",
            font=accessibility_manager.get_font(11, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._on_respond_po,
        ).pack(side="right")

        ctk.CTkButton(
            toolbar,
            text="📊 My OTIF Scorecard",
            font=accessibility_manager.get_font(11, weight="bold"),
            fg_color=Theme.SECONDARY,
            text_color=Theme.SECONDARY_TEXT,
            hover_color=Theme.SECONDARY_HOVER,
            command=self._view_my_scorecard,
        ).pack(side="right", padx=(0, 8))

        cols = [
            {"key": "po_number", "title": "PO Number", "width": 110, "anchor": "w"},
            {"key": "order_date", "title": "Date Issued", "width": 110, "anchor": "center"},
            {"key": "status", "title": "Fulfillment Status", "width": 120, "anchor": "center", "badge": True},
            {"key": "total_amount", "title": "Order Value (₹)", "width": 120, "anchor": "e"},
            {"key": "items_count", "title": "Items", "width": 80, "anchor": "center"},
            {"key": "notes", "title": "Pharmacy Instructions", "width": 200, "anchor": "w"},
            {"key": "supplier_notes", "title": "Your Quotation / Dispatch Note", "width": 220, "anchor": "w"},
        ]
        self.tbl_orders = DataTable(
            tab,
            columns=cols,
            on_row_select=self._on_select_order,
            show_search=True,
            search_placeholder="Search PO number, status, or notes...",
        )
        self.tbl_orders.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.selected_order = None

    def _build_catalog_tab(self):
        tab = self.tab_catalog
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "medicine_name", "title": "Pharmaceutical Item Supplied", "width": 240, "anchor": "w"},
            {"key": "batch_number", "title": "Manufacturer Lot #", "width": 140, "anchor": "w"},
            {"key": "cost_price", "title": "Contract Supply Price (₹)", "width": 150, "anchor": "e"},
            {"key": "current_stock", "title": "Dispensary On-Hand", "width": 130, "anchor": "e"},
            {"key": "expiry_date", "title": "Batch Expiry Date", "width": 120, "anchor": "center"},
        ]
        self.tbl_catalog = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search medicine or batch...")
        self.tbl_catalog.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_ledger_tab(self):
        tab = self.tab_ledger
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "purchase_date", "title": "Billing Date", "weight": 1, "align": "center"},
            {"key": "invoice_number", "title": "Vendor Bill Number", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Invoice Total (₹)", "weight": 1, "align": "e"},
            {"key": "amount_paid", "title": "Paid / DN Credit (₹)", "weight": 1, "align": "e"},
            {"key": "balance_due", "title": "Balance Due (₹)", "weight": 1, "align": "e"},
            {"key": "payment_reference", "title": "UTR / Ref", "weight": 1, "align": "w"},
            {"key": "payment_status", "title": "Settlement Status", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_ledger = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search vendor bill #...")
        self.tbl_ledger.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing inbound purchase orders & settlement ledger...", text_color=Theme.TEXT_MUTED)

        def _fetch():
            metrics = self.api_client.get_supplier_portal_dashboard()
            orders = self.api_client.list_supplier_portal_orders()
            catalog = self.api_client.get_supplier_catalog()
            ledger = self.api_client.get_supplier_payment_ledger()
            return metrics, orders, catalog, ledger

        run_in_background(_fetch, on_success=self._on_loaded, on_error=self._on_error, widget=self)

    def _on_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"Supplier portal sync error: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_loaded(self, payload):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        metrics, orders, catalog, ledger = payload
        self.card_orders.update_value(str(metrics.get("assigned_orders", 0)))
        self.card_pending.update_value(str(metrics.get("pending_confirmation", 0)))
        self.card_fulfilled.update_value(str(metrics.get("completed_orders", 0)))
        self.card_business.update_value(f"₹{metrics.get('total_business_value', 0):,.2f}")
        self.tbl_orders.set_data(orders or [])
        self.tbl_catalog.set_data(catalog or [])
        self.tbl_ledger.set_data([
            {
                **r,
                "total_amount": f"₹{float(r.get('total_amount', 0) or 0):,.2f}",
                "amount_paid": f"₹{float(r.get('amount_paid', 0) or 0):,.2f}",
                "balance_due": f"₹{float(r.get('balance_due', 0) or 0):,.2f}",
                "payment_reference": r.get("payment_reference") or "—",
            }
            for r in (ledger or [])
        ])

    def _on_select_order(self, row: Dict[str, Any]):
        self.selected_order = row

    def _on_respond_po(self):
        if not self.selected_order:
            return
        RespondPOModal(self.winfo_toplevel(), self.api_client, self.selected_order, on_responded=self.load_data)

    def _view_my_scorecard(self):
        from app.ui.components.dialogs import DetailModal
        try:
            sc = self.api_client.get_my_supplier_scorecard()
            DetailModal(
                self.winfo_toplevel(),
                title="Distributor OTIF Performance Scorecard",
                subtitle="On-Time In-Full delivery accuracy & quality metrics",
                data_dict={
                    "Overall Grade": sc.get("overall_grade", "N/A"),
                    "OTIF Composite": f"{sc.get('otif_score_pct', 0)}%",
                    "On-Time Delivery": f"{sc.get('on_time_rate_pct', 0)}% (Avg Delay {sc.get('avg_delay_days', 0)}d)",
                    "In-Full Rate": f"{sc.get('in_full_rate_pct', 0)}% (Short Qty {sc.get('short_quantity_units', 0)}u)",
                    "Quality Returns": f"{sc.get('quality_returns_count', 0)} ({sc.get('quality_score_pct', 100)}%)",
                },
            )
        except Exception as exc:
            self.page_header.lbl_sub.configure(text=str(exc).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT)


class RespondPOModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, po_data: Dict[str, Any], on_responded: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.po_data = po_data
        self.on_responded = on_responded

        self.title(f"Respond to Purchase Order: {po_data.get('po_number')}")
        self.geometry("460x380")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text=f"🚚 Respond to {self.po_data.get('po_number')}", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(16, 6))
        ctk.CTkLabel(container, text=f"Value: ₹{self.po_data.get('total_amount', 0):,.2f} | Notes: {self.po_data.get('notes') or 'None'}", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=20, pady=(0, 10))

        ctk.CTkLabel(container, text="Fulfillment Response *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.cmb_status = ctk.CTkComboBox(container, values=["Confirmed", "Shipped", "Rejected"], height=32, font=accessibility_manager.get_font(12))
        self.cmb_status.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(container, text="Quotation & Delivery Notes *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_notes = ctk.CTkTextbox(container, height=80, font=accessibility_manager.get_font(12))
        self.txt_notes.pack(fill="x", padx=20, pady=(0, 12))
        self.txt_notes.insert("1.0", "Confirmed. Dispatched via temperature-monitored courier.")

        ctk.CTkButton(
            container,
            text="Transmit Response to Pharmacy",
            height=36,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=20, pady=(4, 16))

    def _submit(self):
        st = self.cmb_status.get()
        notes = self.txt_notes.get("1.0", "end").strip()
        po_id = self.po_data.get("id")
        try:
            self.api_client.respond_supplier_order(po_id, st, notes)
            self.destroy()
            self.on_responded()
        except Exception:
            pass
