import customtkinter as ctk
from typing import Dict, Any, List, Optional
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.billing.billing_view import CustomerReceiptModal
from app.ui.billing.pos_panel import POSCheckoutPanel
from app.ui.components import (
    StatCard,
    DataTable,
    PageHeader,
    SectionCard,
    StatusBadge,
    ResponsiveGrid,
)
from app.client.api_client import APIClient


class CashierView(ctk.CTkFrame):
    """
    Panel 5: Commercial Cashier & Fast POS Register.
    High-speed counter checkout with barcode/SKU search, live cart steppers,
    permission-checked discounts, tax calculation, receipt preview/PDF print,
    own transaction history, pending payments, and customer quick-select.
    """
    def __init__(self, parent, api_client: APIClient, initial_tab: Optional[str] = None):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.initial_tab = initial_tab
        self._kpi_grid: Optional[ResponsiveGrid] = None
        self._today_tx_val: int = 0
        self._today_rev_val: float = 0.0
        self._total_bills_val: int = 0
        self._pending_cnt_val: int = 0
        self._recent_sales_raw: List[Dict[str, Any]] = []

        self._build_ui()
        self.load_data()
        if self.initial_tab:
            try:
                self.tabview.set(self.initial_tab)
            except Exception:
                pass

    def _can_apply_discount(self) -> bool:
        user = self.api_client.current_user or {}
        role = str(user.get("role", "cashier")).lower()
        perms = set(user.get("permissions", []) or [])
        if not perms:
            return role in ("owner", "admin", "super_admin", "cashier", "pharmacist")
        return "sales:apply_discount" in perms or role in ("owner", "admin", "super_admin")

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "Pharmacy Counter")
        cashier_name = user.get("full_name", "Cashier")

        # 1. Header
        self.page_header = PageHeader(
            self,
            title=f"Cashier POS — {pharm_name}",
            subtitle=f"Operator: {cashier_name} • Fast counter checkout, barcode entry & receipts",
            primary_text="+ Create New Bill",
            primary_command=self._create_new_bill,
            on_refresh=self.load_data,
        )
        self.page_header.add_secondary_button("Transaction History", lambda: self.tabview.set("My Transaction History"), width=136)
        self.page_header.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 8))

        # 2. 4 Cashier KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 8))

        self.card_today_tx = StatCard(self.kpi_frame, title="Today's Transactions", value="0", subtitle="Your bills today", icon_name="receipt", variant="info")
        self.card_today_rev = StatCard(self.kpi_frame, title="Today's Sales", value="₹0.00", subtitle="Cash, Card & UPI", icon_name="dollar", variant="primary")
        self.card_pending = StatCard(self.kpi_frame, title="Pending Payments", value="0", subtitle="Awaiting settlement", icon_name="alert", variant="warning")
        self.card_total_bills = StatCard(self.kpi_frame, title="Bills Generated", value="0", subtitle="Total counter receipts", icon_name="chart", variant="navy")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_today_tx, self.card_today_rev, self.card_pending, self.card_total_bills],
            max_cols=4,
        )

        # 3. Tabs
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
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 14))

        self.tab_pos = self.tabview.add("Point of Sale Register")
        self.tab_history = self.tabview.add("My Transaction History")
        self.tab_customers = self.tabview.add("Customers & Pending Bills")
        self.tab_zreport = self.tabview.add("Shift Z-Report & UTR")

        self._build_pos_tab()
        self._build_history_tab()
        self._build_customers_tab()
        self._build_zreport_tab()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)

    def _build_pos_tab(self):
        tab = self.tab_pos
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        self.pos_panel = POSCheckoutPanel(
            tab,
            self.api_client,
            on_sale_saved=self._on_pos_sale_saved,
            on_preview_sale=lambda d: CustomerReceiptModal(self.winfo_toplevel(), d),
            can_discount=self._can_apply_discount(),
        )
        self.pos_panel.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

    @property
    def available_batches(self) -> List[Dict[str, Any]]:
        return self.pos_panel.available_batches if hasattr(self, "pos_panel") else []

    @property
    def cart_items(self) -> List[Dict[str, Any]]:
        return self.pos_panel.cart_items if hasattr(self, "pos_panel") else []

    def _on_pos_sale_saved(self, sale: Dict[str, Any]):
        if sale:
            sid = str(sale.get("id") or "")
            if not any(str(r.get("id") or "") == sid for r in self._recent_sales_raw):
                self._recent_sales_raw.insert(0, sale)
                self._today_tx_val += 1
                self._total_bills_val += 1
                self._today_rev_val += float(sale.get("total_amount", 0) or 0)
                if str(sale.get("payment_status", "")).lower() not in ("paid", "refunded"):
                    self._pending_cnt_val += 1
                self.card_today_tx.update_value(str(self._today_tx_val))
                self.card_today_rev.update_value(f"₹{self._today_rev_val:,.2f}")
                self.card_total_bills.update_value(str(self._total_bills_val))
                self.card_pending.update_value(str(self._pending_cnt_val))
                rows = [
                    {**r, "total_amount": f"₹{float(r.get('total_amount', 0) or 0):,.2f}"}
                    for r in self._recent_sales_raw[:50]
                ]
                self.tbl_tx.set_data(rows)
                self._render_pending_bills()
        CustomerReceiptModal(self.winfo_toplevel(), sale)

    def _build_history_tab(self):
        tab = self.tab_history
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        cols = [
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "align": "w"},
            {"key": "customer_name", "title": "Customer", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Total Paid (₹)", "weight": 1, "align": "e"},
            {"key": "payment_method", "title": "Tender", "weight": 1, "align": "center"},
            {"key": "payment_status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "created_at", "title": "Timestamp", "weight": 2, "align": "center"},
        ]
        actions = [
            {"icon": "Invoice", "width": 70, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._view_sale_receipt},
            {"icon": "Verify UTR", "width": 84, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": self._prompt_verify_utr},
        ]
        self.tbl_tx = DataTable(tab, columns=cols, actions=actions, show_search=True, search_placeholder="Search invoice # or customer...")
        self.tbl_tx.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_customers_tab(self):
        tab = self.tab_customers
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        self.sec_pending_bills = SectionCard(tab, title="Pending Payments", subtitle="Unsettled counter invoices requiring collection")
        self.sec_pending_bills.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))

        cols = [
            {"key": "name", "title": "Customer Name", "weight": 3, "align": "w"},
            {"key": "phone", "title": "Phone", "weight": 2, "align": "w"},
            {"key": "email", "title": "Email", "weight": 2, "align": "w"},
            {"key": "loyalty_points", "title": "Loyalty Pts", "weight": 1, "align": "e"},
        ]
        actions = [
            {"icon": "Select for Bill", "width": 105, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._select_customer_for_pos},
        ]
        self.tbl_customers = DataTable(tab, columns=cols, actions=actions, show_search=True, search_placeholder="Find customer by name or phone...")
        self.tbl_customers.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

    def _build_zreport_tab(self):
        tab = self.tab_zreport
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        form = SectionCard(tab, title="Close Cashier Shift & Generate Z-Report", subtitle="Reconcile opening float, cash/digital sales, Khata cash & refunds")
        form.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 6))
        row = ctk.CTkFrame(form.body, fg_color="transparent")
        row.pack(fill="x", pady=4)

        ctk.CTkLabel(row, text="Opening Cash (₹):", font=accessibility_manager.get_font(11, weight="bold")).pack(side="left", padx=(0, 4))
        self.ent_z_open = ctk.CTkEntry(row, width=90, height=30)
        self.ent_z_open.insert(0, "1000.00")
        self.ent_z_open.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row, text="Counted Closing Cash (₹):", font=accessibility_manager.get_font(11, weight="bold")).pack(side="left", padx=(0, 4))
        self.ent_z_counted = ctk.CTkEntry(row, width=100, height=30, placeholder_text="0.00")
        self.ent_z_counted.insert(0, "0.00")
        self.ent_z_counted.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row, text="Cash Expenses (₹):", font=accessibility_manager.get_font(11, weight="bold")).pack(side="left", padx=(0, 4))
        self.ent_z_exp = ctk.CTkEntry(row, width=85, height=30)
        self.ent_z_exp.insert(0, "0.00")
        self.ent_z_exp.pack(side="left", padx=(0, 10))

        ctk.CTkButton(row, text="Preview Expected", width=115, height=30, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self._preview_z_report).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="Close Shift Z-Report", width=140, height=30, fg_color=Theme.PRIMARY, font=accessibility_manager.get_font(11, weight="bold"), command=self._close_z_report).pack(side="right")

        self.lbl_z_status = ctk.CTkLabel(form.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED)
        self.lbl_z_status.pack(anchor="w", pady=(4, 0))

        z_cols = [
            {"key": "report_number", "title": "Z-Report #", "weight": 2, "align": "w"},
            {"key": "shift_date", "title": "Shift Date", "weight": 1, "align": "center"},
            {"key": "opening_fmt", "title": "Opening", "weight": 1, "align": "e"},
            {"key": "cash_sales_fmt", "title": "Cash Sales", "weight": 1, "align": "e"},
            {"key": "expected_fmt", "title": "Expected", "weight": 1, "align": "e"},
            {"key": "counted_fmt", "title": "Counted", "weight": 1, "align": "e"},
            {"key": "var_fmt", "title": "Variance", "weight": 1, "align": "e"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        self.tbl_zreports = DataTable(tab, columns=z_cols, show_search=True, search_placeholder="Search Z-Report #...")
        self.tbl_zreports.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _create_new_bill(self):
        self.tabview.set("Point of Sale Register")
        if hasattr(self, "pos_panel"):
            self.pos_panel.clear_bill()
            run_in_background(
                lambda: (self.api_client.get_next_invoice_number() or {}).get("invoice_number"),
                on_success=lambda inv: inv and self.pos_panel.lbl_invoice_no.configure(text=inv) if self.winfo_exists() else None,
                widget=self,
            )
            try:
                self.pos_panel.entry_pos_search.focus_set()
            except Exception:
                pass

    def _reset_pos(self):
        self._create_new_bill()

    def _view_sale_receipt(self, row: Dict[str, Any]):
        s_id = row.get("id")
        if not s_id:
            return
        try:
            sale = self.api_client.get_sale(s_id)
            CustomerReceiptModal(self.winfo_toplevel(), sale)
        except Exception:
            pass

    def _select_customer_for_pos(self, row: Dict[str, Any]):
        self.pos_panel.set_customer(row)
        self.tabview.set("Point of Sale Register")

    def _prompt_verify_utr(self, row: Dict[str, Any]):
        sale_id = row.get("id")
        if not sale_id:
            return
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title(f"Verify UTR — {row.get('invoice_number')}")
        win.geometry("390x210")
        Theme.style_modal(win)
        win.grab_set()
        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=14)
        ctk.CTkLabel(box, text=f"Invoice {row.get('invoice_number')} ({row.get('payment_method')})", font=accessibility_manager.get_font(13, weight="bold")).pack(anchor="w", pady=(0, 8))
        ent_utr = ctk.CTkEntry(box, placeholder_text="Enter 6+ char UTR / Card Auth Code", height=32)
        ent_utr.pack(fill="x", pady=(0, 8))
        lbl_e = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(10))
        lbl_e.pack(anchor="w")

        def _ok():
            try:
                self.api_client.verify_sale_payment(sale_id, ent_utr.get().strip())
                win.destroy()
                self.load_data()
            except Exception as exc:
                lbl_e.configure(text=str(exc).replace("RuntimeError: ", "")[:75])

        ctk.CTkButton(box, text="Verify & Reconcile UTR", height=34, fg_color=Theme.PRIMARY, command=_ok).pack(fill="x", pady=(8, 0))

    def _preview_z_report(self):
        try:
            op = float(self.ent_z_open.get().strip() or 0)
            exp = float(self.ent_z_exp.get().strip() or 0)
            res = self.api_client.preview_z_report(opening_cash=op, cash_expenses=exp)
            self.lbl_z_status.configure(
                text=f"Expected Drawer: ₹{res.get('expected_closing_cash', 0):,.2f} | Cash Sales: ₹{res.get('cash_sales', 0):,.2f} | Digital: ₹{res.get('digital_sales', 0):,.2f} | Refunds: ₹{res.get('cash_refunds', 0):,.2f}",
                text_color=Theme.PRIMARY,
            )
            if float(self.ent_z_counted.get().strip() or 0) == 0.0:
                self.ent_z_counted.delete(0, "end")
                self.ent_z_counted.insert(0, f"{res.get('expected_closing_cash', 0):.2f}")
        except Exception as exc:
            self.lbl_z_status.configure(text=str(exc).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT)

    def _close_z_report(self):
        try:
            op = float(self.ent_z_open.get().strip() or 0)
            cnt = float(self.ent_z_counted.get().strip() or 0)
            exp = float(self.ent_z_exp.get().strip() or 0)
            res = self.api_client.close_shift_z_report({
                "opening_cash": op,
                "actual_counted_cash": cnt,
                "cash_expenses": exp,
            })
            self.lbl_z_status.configure(
                text=f"✓ Closed {res.get('report_number')} — Variance: ₹{float(res.get('cash_variance', 0)):+.2f}",
                text_color=Theme.SUCCESS_TEXT,
            )
            self.load_data()
        except Exception as exc:
            self.lbl_z_status.configure(text=str(exc).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT)

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing POS stock register & transactions...", text_color=Theme.TEXT_MUTED)

        def _fetch():
            next_inv = None
            try:
                next_inv = (self.api_client.get_next_invoice_number() or {}).get("invoice_number")
            except Exception:
                pass
            return {
                "dash": self.api_client.get_cashier_dashboard(),
                "batches": self.api_client.list_batches(active_only=True) or [],
                "customers": self.api_client.list_customers() or [],
                "zreports": self.api_client.list_z_reports() or [],
                "next_inv": next_inv,
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"POS sync error: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        dash = payload.get("dash") or {}
        self._today_tx_val = int(dash.get("today_transactions", 0) or 0)
        self._today_rev_val = float(dash.get("today_revenue", 0) or 0)
        self._total_bills_val = int(dash.get("total_bills_generated", 0) or 0)
        self._pending_cnt_val = int(dash.get("pending_payments", 0) or 0)
        self._recent_sales_raw = list(dash.get("recent_sales", []) or [])

        self.card_today_tx.update_value(str(self._today_tx_val))
        self.card_today_rev.update_value(f"₹{self._today_rev_val:,.2f}")
        self.card_total_bills.update_value(str(self._total_bills_val))
        self.card_pending.update_value(str(self._pending_cnt_val))

        rows = [
            {**r, "total_amount": f"₹{float(r.get('total_amount', 0) or 0):,.2f}"}
            for r in self._recent_sales_raw
        ]
        self.tbl_tx.set_data(rows)
        self._render_pending_bills()

        custs = payload.get("customers") or []
        self.pos_panel.set_catalog_and_customers(
            payload.get("batches") or [],
            customers=custs,
            next_invoice=payload.get("next_inv"),
        )

        if hasattr(self, "tbl_zreports"):
            self.tbl_zreports.set_data([
                {
                    **z,
                    "opening_fmt": f"₹{float(z.get('opening_cash', 0)):,.2f}",
                    "cash_sales_fmt": f"₹{float(z.get('cash_sales', 0)):,.2f}",
                    "expected_fmt": f"₹{float(z.get('expected_closing_cash', 0)):,.2f}",
                    "counted_fmt": f"₹{float(z.get('actual_counted_cash', 0)):,.2f}",
                    "var_fmt": f"₹{float(z.get('cash_variance', 0)):+.2f}",
                }
                for z in (payload.get("zreports") or [])
            ])

        self.tbl_customers.set_data([
            {
                "id": c.get("id"),
                "name": c.get("name", ""),
                "phone": c.get("phone") or "—",
                "email": c.get("email") or "—",
                "loyalty_points": c.get("loyalty_points", 0),
            }
            for c in custs
        ])

    def _render_pending_bills(self):
        for w in self.sec_pending_bills.body.winfo_children():
            w.destroy()
        pending_rows = [
            r for r in self._recent_sales_raw
            if str(r.get("payment_status", "")).lower() not in ("paid", "refunded")
        ]
        if not pending_rows:
            ctk.CTkLabel(
                self.sec_pending_bills.body,
                text="All recent counter invoices are paid and settled.",
                font=accessibility_manager.get_font(11),
                text_color=Theme.SUCCESS_TEXT,
            ).pack(pady=8)
            return
        for p in pending_rows[:5]:
            rf = ctk.CTkFrame(self.sec_pending_bills.body, fg_color=Theme.BG_MUTED, corner_radius=6)
            rf.pack(fill="x", pady=2)
            ctk.CTkLabel(
                rf,
                text=f"{p.get('invoice_number')} • {p.get('customer_name')} (₹{float(p.get('total_amount', 0) or 0):,.2f})",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
            ).pack(side="left", padx=10, pady=5)
            StatusBadge(rf, text="Pending", variant="pending").pack(side="right", padx=8, pady=4)
