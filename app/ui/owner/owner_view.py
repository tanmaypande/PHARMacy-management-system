import customtkinter as ctk
from typing import Dict, Any, List, Optional, Callable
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
    MobileNumberEntry,
)
from app.ui.components.patient_messages_panel import PharmacyPatientMessagesPanel
from app.client.api_client import APIClient


class OwnerView(ctk.CTkFrame):
    """
    Panel 2: Pharmacy Owner Executive Dashboard.
    Business KPIs, 4 live Matplotlib financial/product charts, operational feed cards
    (Transactions, Low Stock, Near Expiry, Purchases, Employee Activity, Outstanding Payments),
    Quick Actions, P&L Statement, Expenses Ledger, and Dispensary Profile.
    """
    def __init__(
        self,
        parent,
        api_client: APIClient,
        on_navigate: Optional[Callable[[str], None]] = None,
        initial_tab: Optional[str] = None
    ):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.on_navigate = on_navigate
        self.initial_tab = initial_tab
        self._kpi_grid: Optional[ResponsiveGrid] = None
        self._charts_grid: Optional[ResponsiveGrid] = None
        self._feeds_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()
        if self.initial_tab:
            try:
                self.tabview.set(self.initial_tab)
            except Exception:
                pass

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
        pharm_name = user.get("pharmacy_name", "Pharmacy Operations")

        # 1. SaaS PageHeader + Quick Actions
        self.page_header = PageHeader(
            self,
            title=f"{pharm_name}",
            subtitle="Executive financial overview, inventory risk indicators & staff accountability",
            primary_text="+ Create Bill",
            primary_command=lambda: self._nav("sales"),
            on_refresh=self.load_data,
        )
        self.page_header.add_secondary_button("+ Employee", lambda: self._nav("users", open_add=True), width=102)
        self.page_header.add_secondary_button("+ Expense", self._open_expense_modal, width=96)
        self.page_header.add_secondary_button("+ Product", lambda: self._nav("medicines", open_add=True), width=94)
        self.page_header.add_secondary_button("+ Supplier", lambda: self._nav("suppliers", open_add=True), width=94)
        self.page_header.add_secondary_button("+ Customer", lambda: self._nav("customers", open_add=True), width=100)
        self.page_header.add_secondary_button("Reports", lambda: self._nav("reports"), width=82)
        self.btn_msg_shortcut = self.page_header.add_secondary_button(
            "Messages (0)",
            lambda: self.tabview.set("Patient Messages & Inquiries"),
            width=112,
        )
        self.page_header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))

        # 2. 6 Core Business KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=19, pady=(0, 8))

        self.card_today = StatCard(self.kpi_frame, title="Today's Sales", value="₹0.00", subtitle="Paid counter bills", icon_name="dollar", variant="primary")
        self.card_monthly = StatCard(self.kpi_frame, title="Monthly Revenue", value="₹0.00", subtitle="Month-to-date paid", icon_name="chart", variant="navy")
        self.card_products = StatCard(self.kpi_frame, title="Total Products", value="0", subtitle="Active pharmacy formulary", icon_name="pill", variant="info")
        self.card_customers = StatCard(self.kpi_frame, title="Total Customers", value="0", subtitle="Enrolled patients", icon_name="users", variant="info")
        self.card_low_stock = StatCard(self.kpi_frame, title="Low Stock Items", value="0", subtitle="Below reorder level", icon_name="alert", variant="warning")
        self.card_expiring = StatCard(self.kpi_frame, title="Expiring (30d)", value="0", subtitle="Near-expiry lots", icon_name="alert", variant="danger")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_today, self.card_monthly, self.card_products, self.card_customers, self.card_low_stock, self.card_expiring],
            max_cols=6,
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

        self.tab_overview = self.tabview.add("Business Overview & Analytics")
        self.tab_pnl = self.tabview.add("Profit & Loss Statement")
        self.tab_activity = self.tabview.add("Employee Activity")
        self.tab_expenses = self.tabview.add("Operating Expenses Ledger")
        self.tab_profile = self.tabview.add("Dispensary Profile & License")
        self.tab_messages = self.tabview.add("Patient Messages & Inquiries")

        self._build_overview_tab()
        self._build_pnl_tab()
        self._build_activity_tab()
        self._build_expenses_tab()
        self._build_profile_tab()
        self._build_messages_tab()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)
        if self._charts_grid:
            self._charts_grid.update_for_width(width)
        if self._feeds_grid:
            self._feeds_grid.update_for_width(width)

    def _build_overview_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_overview, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=6, pady=6)

        # Compact Net Profit & Team Ribbon
        ribbon = ctk.CTkFrame(scroll, fg_color=Theme.BG_MUTED, corner_radius=8, border_width=1, border_color=Theme.BORDER)
        ribbon.pack(fill="x", padx=4, pady=(2, 10))
        self.lbl_exec_ribbon = ctk.CTkLabel(
            ribbon,
            text="Loading pharmacy profitability & staffing summary...",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.lbl_exec_ribbon.pack(fill="x", padx=14, pady=9)

        # 2x2 Charts Grid
        charts_wrap = ctk.CTkFrame(scroll, fg_color="transparent")
        charts_wrap.pack(fill="x", pady=(0, 10))

        self.chart_daily = ChartCard(charts_wrap, title="Daily Sales Overview", subtitle="Last 14 days paid counter sales", height=220)
        self.chart_monthly = ChartCard(charts_wrap, title="Monthly Revenue Trends", subtitle="Trailing 6-month trajectory", height=220)
        self.chart_cat = ChartCard(charts_wrap, title="Sales by Category", subtitle="Revenue across therapeutic categories", height=220)
        self.chart_top_med = ChartCard(charts_wrap, title="Top-Selling Medicines", subtitle="Highest-grossing catalog formulations", height=220)

        self._charts_grid = ResponsiveGrid(
            charts_wrap,
            [self.chart_daily, self.chart_monthly, self.chart_cat, self.chart_top_med],
            max_cols=2,
        )

        # Operational Feeds Grid (6 structured SectionCards)
        feeds_wrap = ctk.CTkFrame(scroll, fg_color="transparent")
        feeds_wrap.pack(fill="x", pady=(0, 8))

        self.sec_tx = SectionCard(feeds_wrap, title="Recent Transactions", subtitle="Latest invoices settled", action_text="Open Sales", action_command=lambda: self._nav("sales"))
        self.sec_low = SectionCard(feeds_wrap, title="Low Stock Alerts", subtitle="Items at or below reorder level", action_text="Inventory", action_command=lambda: self._nav("inventory"))
        self.sec_exp = SectionCard(feeds_wrap, title="Near Expiry Medicines", subtitle="Batches expiring within 30 days", action_text="Batches", action_command=lambda: self._nav("inventory"))
        self.sec_po = SectionCard(feeds_wrap, title="Recent Purchases", subtitle="Inbound wholesale purchase orders", action_text="Purchases", action_command=lambda: self._nav("purchases"))
        self.sec_staff = SectionCard(feeds_wrap, title="Employee Activity", subtitle="Latest staff actions", action_text="Manage Staff", action_command=lambda: self._nav("users"))
        self.sec_out = SectionCard(feeds_wrap, title="Outstanding Payments", subtitle="Pending bills & open PO commitments", action_text="P&L", action_command=lambda: self.tabview.set("Profit & Loss Statement"))

        self._feeds_grid = ResponsiveGrid(
            feeds_wrap,
            [self.sec_tx, self.sec_low, self.sec_exp, self.sec_po, self.sec_staff, self.sec_out],
            max_cols=2,
        )

    def _build_pnl_tab(self):
        tab = self.tab_pnl
        tab.grid_columnconfigure((0, 1), weight=1)

        left_card = SectionCard(tab, title="Income & Margin Statement", subtitle="Cumulative pharmacy financial performance")
        left_card.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)

        self.lbl_pnl_sales = self._make_stat_row(left_card.body, "Gross Counter Sales (Revenue):", "₹0.00")
        self.lbl_pnl_cogs = self._make_stat_row(left_card.body, "Cost of Goods Procured (Purchases):", "₹0.00")
        self.lbl_pnl_margin = self._make_stat_row(left_card.body, "Gross Merchandise Margin:", "₹0.00")
        self.lbl_pnl_exp = self._make_stat_row(left_card.body, "Total Operating Overhead (Expenses):", "₹0.00")

        ctk.CTkFrame(left_card.body, height=1, fg_color=Theme.BORDER).pack(fill="x", padx=12, pady=8)

        self.lbl_pnl_net = self._make_stat_row(left_card.body, "Net Commercial Profit:", "₹0.00", is_bold=True)
        self.lbl_pnl_pct = self._make_stat_row(left_card.body, "Net Margin Percentage:", "0.0%", is_bold=True)

        right_card = SectionCard(tab, title="Expense Distribution by Category", subtitle="Operating overhead allocation")
        right_card.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)

        self.expense_breakdown_box = ctk.CTkFrame(right_card.body, fg_color="transparent")
        self.expense_breakdown_box.pack(fill="both", expand=True)

    def _make_stat_row(self, parent, label: str, val: str, is_bold: bool = False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=5)
        ctk.CTkLabel(row, text=label, font=accessibility_manager.get_font(12, weight="bold" if is_bold else "normal"), text_color=Theme.TEXT_MAIN).pack(side="left")
        lbl_val = ctk.CTkLabel(row, text=val, font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.PRIMARY if is_bold else Theme.TEXT_MAIN)
        lbl_val.pack(side="right")
        return lbl_val

    def _build_activity_tab(self):
        tab = self.tab_activity
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "timestamp", "title": "Timestamp", "weight": 2, "align": "w"},
            {"key": "username", "title": "Employee", "weight": 2, "align": "w"},
            {"key": "action", "title": "Action", "weight": 2, "align": "w"},
            {"key": "entity_type", "title": "Module", "weight": 1, "align": "w"},
            {"key": "details", "title": "Activity Details", "weight": 4, "align": "w"},
        ]
        self.tbl_activity = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search employee or action...")
        self.tbl_activity.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_expenses_tab(self):
        tab = self.tab_expenses
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 4))
        ctk.CTkLabel(toolbar, text="Dispensary Operating Overhead Ledger", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
        ctk.CTkButton(
            toolbar,
            text="+ Record Expense",
            height=30,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._open_expense_modal
        ).pack(side="right")

        cols = [
            {"key": "expense_date", "title": "Date", "weight": 2, "align": "center"},
            {"key": "category", "title": "Expense Category", "weight": 2, "align": "w"},
            {"key": "amount", "title": "Amount (₹)", "weight": 2, "align": "e"},
            {"key": "description", "title": "Justification / Details", "weight": 4, "align": "w"},
            {"key": "recorded_by", "title": "Recorded By", "weight": 2, "align": "w"},
        ]
        self.tbl_expenses = DataTable(
            tab,
            columns=cols,
            on_action_click=self._on_delete_expense,
            action_button_text="Delete",
            show_search=True,
            search_placeholder="Search expenses...",
            filter_key="category",
            filter_options=["All", "Rent", "Utilities", "Salaries", "Supplies", "Maintenance", "Other"],
        )
        self.tbl_expenses.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

    def _build_profile_tab(self):
        tab = self.tab_profile
        card = SectionCard(tab, title="Dispensary Commercial Profile", subtitle="Regulatory license & pharmacy contact metadata")
        card.pack(fill="x", padx=20, pady=20)

        self.txt_prof_name = self._make_input(card.body, "Pharmacy Trade Name", "")
        self.txt_prof_lic = self._make_input(card.body, "Drug Controller License No (Locked)", "", state="disabled")
        ctk.CTkLabel(card.body, text="Mobile Number (10 digits) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(6, 2))
        self.txt_prof_phone = MobileNumberEntry(
            card.body,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12),
            required=True,
            field_label="Pharmacy mobile number",
        )
        self.txt_prof_phone.pack(fill="x", pady=(0, 4))
        self.txt_prof_email = self._make_input(card.body, "Official Email", "")
        self.txt_prof_addr = self._make_input(card.body, "Physical Dispensary Address", "")

        self.lbl_prof_msg = ctk.CTkLabel(card.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_prof_msg.pack(anchor="w", pady=(4, 0))
        self.txt_prof_phone.set_error_label(self.lbl_prof_msg)

        ctk.CTkButton(
            card.body,
            text="Save Profile Updates",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._save_profile
        ).pack(anchor="e", pady=(12, 4))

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

    def _make_input(self, parent, label: str, val: str, state: str = "normal"):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(6, 2))
        entry = ctk.CTkEntry(
            parent,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12),
            state=state
        )
        entry.pack(fill="x", pady=(0, 4))
        entry.insert(0, val)
        return entry

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing dispensary KPIs, P&L & analytics...", text_color=Theme.TEXT_MUTED)

        def _fetch():
            msgs = []
            try:
                msgs = self.api_client.list_pharmacy_messages()
            except Exception:
                msgs = []
            return {
                "metrics": self.api_client.get_owner_dashboard(),
                "pnl": self.api_client.get_profit_and_loss(),
                "expenses": self.api_client.list_expenses(),
                "profile": self.api_client.get_pharmacy_profile(),
                "messages": msgs,
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"Error loading dashboard: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        metrics = payload.get("metrics") or {}
        self.card_today.update_value(f"₹{metrics.get('today_sales', 0):,.2f}")
        self.card_monthly.update_value(f"₹{metrics.get('monthly_revenue', 0):,.2f}")
        self.card_products.update_value(str(metrics.get("total_medicines", 0)))
        self.card_customers.update_value(str(metrics.get("total_customers", 0)))
        self.card_low_stock.update_value(str(metrics.get("low_stock_items", 0)))
        self.card_expiring.update_value(str(metrics.get("expiring_medicines", 0)))

        self.lbl_exec_ribbon.configure(
            text=(
                f"Net Profit: ₹{metrics.get('net_profit', 0):,.2f}   |   "
                f"Active Employees: {metrics.get('total_employees', 0)}   |   "
                f"Pending Purchase Orders: {metrics.get('pending_purchases', 0)}   |   "
                f"Pending Prescriptions: {metrics.get('pending_prescriptions', 0)}"
            )
        )

        self._render_charts(metrics)
        self._render_feeds(metrics)
        self.tbl_activity.set_data(metrics.get("employee_activity", []))

        pnl = payload.get("pnl") or {}
        self.lbl_pnl_sales.configure(text=f"₹{pnl.get('gross_sales', 0):,.2f}")
        self.lbl_pnl_cogs.configure(text=f"₹{pnl.get('cost_of_goods_sold', 0):,.2f}")
        self.lbl_pnl_margin.configure(text=f"₹{pnl.get('gross_margin', 0):,.2f}")
        self.lbl_pnl_exp.configure(text=f"₹{pnl.get('total_expenses', 0):,.2f}")
        self.lbl_pnl_net.configure(text=f"₹{pnl.get('net_profit', 0):,.2f}")
        self.lbl_pnl_pct.configure(text=f"{pnl.get('net_margin_percentage', 0):.1f}%")

        for w in self.expense_breakdown_box.winfo_children():
            w.destroy()
        for b in pnl.get("expenses_breakdown", []):
            row = ctk.CTkFrame(self.expense_breakdown_box, fg_color=Theme.BG_MUTED, corner_radius=6)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=f"{b['category']}", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=12, pady=7)
            ctk.CTkLabel(row, text=f"₹{b['amount']:,.2f}", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.PRIMARY).pack(side="right", padx=12, pady=7)

        self.tbl_expenses.set_data(payload.get("expenses") or [])

        prof = payload.get("profile") or {}
        self.txt_prof_name.delete(0, "end")
        self.txt_prof_name.insert(0, prof.get("name", ""))
        self.txt_prof_lic.configure(state="normal")
        self.txt_prof_lic.delete(0, "end")
        self.txt_prof_lic.insert(0, prof.get("license_number", ""))
        self.txt_prof_lic.configure(state="disabled")
        self.txt_prof_phone.set_value(prof.get("phone", ""))
        self.txt_prof_email.delete(0, "end")
        self.txt_prof_email.insert(0, prof.get("email", ""))
        self.txt_prof_addr.delete(0, "end")
        self.txt_prof_addr.insert(0, prof.get("address", ""))
        if hasattr(self, "messages_panel"):
            self.messages_panel.set_threads(payload.get("messages") or [])

    def _render_charts(self, metrics: Dict[str, Any]):
        daily = metrics.get("daily_sales_trend", [])
        monthly = metrics.get("monthly_revenue_trend", [])
        by_cat = metrics.get("sales_by_category", [])
        top_meds = metrics.get("top_selling_medicines", [])

        def _draw_daily(fig, p):
            if not daily:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [d["day"] for d in daily]
            vals = [d["amount"] for d in daily]
            ax.plot(labels, vals, marker="o", color=p["teal"], linewidth=2.2)
            ax.fill_between(range(len(vals)), vals, color=p["teal"], alpha=0.14)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        def _draw_monthly(fig, p):
            if not monthly:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [m["month"] for m in monthly]
            vals = [m["amount"] for m in monthly]
            ax.bar(labels, vals, color=p["navy"], width=0.5, alpha=0.9)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        def _draw_cat(fig, p):
            if not by_cat:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [c["category"][:14] for c in by_cat][::-1]
            vals = [c["amount"] for c in by_cat][::-1]
            ax.barh(labels, vals, color=p["blue"], height=0.55)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        def _draw_top(fig, p):
            if not top_meds:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [m["name"][:14] for m in top_meds][::-1]
            vals = [m["revenue"] for m in top_meds][::-1]
            ax.barh(labels, vals, color=p["teal"], height=0.55)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        self.chart_daily.render(_draw_daily, "No daily paid invoices recorded in the past 14 days.")
        self.chart_monthly.render(_draw_monthly, "No monthly revenue history yet.")
        self.chart_cat.render(_draw_cat, "No category revenue breakdown yet.")
        self.chart_top_med.render(_draw_top, "No product sales ranking yet.")

    def _populate_feed(self, card: SectionCard, rows: List[tuple], empty_msg: str):
        for w in card.body.winfo_children():
            w.destroy()
        if not rows:
            ctk.CTkLabel(card.body, text=empty_msg, font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=10)
            return
        for left_txt, badge_txt, badge_var in rows[:5]:
            r = ctk.CTkFrame(card.body, fg_color=Theme.BG_MUTED, corner_radius=6)
            r.pack(fill="x", pady=2)
            ctk.CTkLabel(r, text=left_txt, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN, anchor="w").pack(side="left", padx=10, pady=5)
            StatusBadge(r, text=badge_txt, variant=badge_var).pack(side="right", padx=8, pady=4)

    def _render_feeds(self, metrics: Dict[str, Any]):
        self._populate_feed(
            self.sec_tx,
            [(f"{t['invoice_number']} • {t['customer_name']}", f"₹{t['total_amount']:,.2f}", t.get("payment_status", "paid")) for t in metrics.get("recent_transactions", [])],
            "No recent transactions recorded."
        )
        self._populate_feed(
            self.sec_low,
            [(f"{m['name']} ({m['medicine_code']})", f"{m['stock']} / min {m['reorder_level']}", "low_stock") for m in metrics.get("low_stock_alerts", [])],
            "All active items are above reorder thresholds."
        )
        self._populate_feed(
            self.sec_exp,
            [(f"{b['medicine_name']} ({b['batch_number']})", f"Exp {b['expiry_date']}", "warning") for b in metrics.get("near_expiry_list", [])],
            "No batches expiring within the next 30 days."
        )
        self._populate_feed(
            self.sec_po,
            [(f"{p['po_number']} • {p['supplier_name']}", f"{p['status']} (₹{p['total_amount']:,.0f})", p.get("status", "pending")) for p in metrics.get("recent_purchases", [])],
            "No recent wholesale purchase orders."
        )
        self._populate_feed(
            self.sec_staff,
            [(f"{a['username']}: {a['action']}", a.get("entity_type", "Audit"), "info") for a in metrics.get("employee_activity", [])],
            "No recent staff activity logs."
        )
        out = metrics.get("outstanding_payments", {})
        self._populate_feed(
            self.sec_out,
            [
                (f"Pending Customer Invoices ({out.get('pending_customer_bills_count', 0)})", f"₹{out.get('pending_customer_amount', 0):,.2f}", "warning" if out.get("pending_customer_amount", 0) > 0 else "success"),
                (f"Open Supplier POs ({out.get('open_supplier_po_count', 0)})", f"₹{out.get('open_supplier_po_amount', 0):,.2f}", "info"),
            ],
            "No outstanding financial obligations."
        )

    def _open_expense_modal(self):
        AddExpenseModal(self.winfo_toplevel(), self.api_client, on_saved=self.load_data)

    def _on_delete_expense(self, row: Dict[str, Any]):
        e_id = row.get("id")
        if e_id:
            try:
                self.api_client.delete_expense(e_id)
                self.load_data()
            except Exception:
                pass

    def _save_profile(self):
        ok_ph, clean_phone, err_msg = self.txt_prof_phone.validate(required=True)
        if not ok_ph:
            self.lbl_prof_msg.configure(text=err_msg, text_color=Theme.DANGER_TEXT)
            return
        payload = {
            "name": self.txt_prof_name.get().strip(),
            "phone": clean_phone,
            "email": self.txt_prof_email.get().strip(),
            "address": self.txt_prof_addr.get().strip()
        }
        try:
            self.api_client.update_pharmacy_profile(payload)
            self.lbl_prof_msg.configure(text="✓ Pharmacy profile updated successfully.", text_color=Theme.SUCCESS_TEXT)
            self.load_data()
        except Exception as exc:
            self.lbl_prof_msg.configure(text=str(exc).replace("RuntimeError: ", "")[:80], text_color=Theme.DANGER_TEXT)


class AddExpenseModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_saved: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_saved = on_saved

        self.title("Record Operating Expense")
        self.geometry("440x430")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text="Record Operating Expense", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 12))

        ctk.CTkLabel(container, text="Expense Category *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.cmb_cat = ctk.CTkComboBox(container, values=["Rent", "Utilities", "Salaries", "Supplies", "Maintenance", "Other"], height=34, font=accessibility_manager.get_font(12))
        self.cmb_cat.pack(fill="x", padx=24, pady=(0, 8))

        ctk.CTkLabel(container, text="Amount (₹) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_amt = ctk.CTkEntry(container, placeholder_text="e.g. 5000.00", height=34, font=accessibility_manager.get_font(12))
        self.txt_amt.pack(fill="x", padx=24, pady=(0, 8))

        ctk.CTkLabel(container, text="Description / Justification *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_desc = ctk.CTkTextbox(container, height=84, font=accessibility_manager.get_font(12))
        self.txt_desc.pack(fill="x", padx=24, pady=(0, 8))

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(pady=2)

        ctk.CTkButton(
            container,
            text="Save Expense Record",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._save
        ).pack(fill="x", padx=24, pady=(4, 16))

    def _save(self):
        cat = self.cmb_cat.get()
        amt_str = self.txt_amt.get().strip()
        desc = self.txt_desc.get("1.0", "end").strip()

        if not amt_str or not desc:
            self.lbl_err.configure(text="Amount and description are required.")
            return

        try:
            amt = float(amt_str)
            if amt <= 0:
                self.lbl_err.configure(text="Amount must be greater than zero.")
                return
            self.api_client.add_expense(category=cat, amount=amt, description=desc)
            self.destroy()
            self.on_saved()
        except Exception as e:
            self.lbl_err.configure(text=str(e)[:45])
