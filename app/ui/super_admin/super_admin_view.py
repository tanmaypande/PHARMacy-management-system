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
from app.client.api_client import APIClient


class SuperAdminView(ctk.CTkFrame):
    """
    Panel 1: Super Admin Commercial SaaS Console.
    Provides platform-wide KPIs, 4 live Matplotlib telemetry charts, approval requests,
    recent tenant registrations, audit logs, subscription management, and global settings.
    """
    DATE_RANGE_MAP = {
        "Today": "today",
        "This Week": "this_week",
        "This Month": "this_month",
        "This Year": "this_year",
        "All Time": "all_time",
    }

    def __init__(
        self,
        parent,
        api_client: APIClient,
        initial_tab: Optional[str] = None,
        on_navigate: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.initial_tab = initial_tab
        self.on_navigate = on_navigate
        self._kpi_grid: Optional[ResponsiveGrid] = None
        self._charts_grid: Optional[ResponsiveGrid] = None
        self._date_range_label = "All Time"
        self._pharmacies_cache: List[Dict[str, Any]] = []

        self._build_ui()
        self.load_data()
        if self.initial_tab:
            try:
                self.tabview.set(self.initial_tab)
            except Exception:
                pass

    def _build_ui(self):
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # 1. SaaS PageHeader + Quick Actions
        self.page_header = PageHeader(
            self,
            title="Platform Administration",
            subtitle="Multi-tenant governance, platform fee revenue, licenses & audit trails",
            primary_text="+ Register Pharmacy",
            primary_command=self._open_register_modal,
            on_refresh=self.load_data,
        )
        self.page_header.add_secondary_button("+ Record Fee", self._open_record_fee_modal)
        self.page_header.add_secondary_button("Manage Users", lambda: self._quick_nav("users"))
        self.page_header.add_secondary_button("Review Apps", lambda: self.tabview.set("Registered Pharmacies"))
        self.page_header.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 8))

        # 1b. Date Filter Bar
        filter_bar = ctk.CTkFrame(self, fg_color="transparent")
        filter_bar.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))
        ctk.CTkLabel(
            filter_bar,
            text="Revenue Period:",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MUTED,
        ).pack(side="left", padx=(0, 8))
        self.seg_date_filter = ctk.CTkSegmentedButton(
            filter_bar,
            values=list(self.DATE_RANGE_MAP.keys()),
            selected_color=Theme.PRIMARY,
            selected_hover_color=Theme.PRIMARY_HOVER,
            unselected_color=Theme.BG_CARD,
            unselected_hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._on_date_filter_changed,
        )
        self.seg_date_filter.set("All Time")
        self.seg_date_filter.pack(side="left")

        self.lbl_period_note = ctk.CTkLabel(
            filter_bar,
            text="Showing All Time • System Revenue = TQM platform fees only (excludes pharmacy sales)",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        )
        self.lbl_period_note.pack(side="right")

        # 2. 5 Platform KPI Cards (System Revenue strictly separated from Total Pharmacy Sales)
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=2, column=0, sticky="ew", padx=19, pady=(0, 8))

        self.card_total_p = StatCard(self.kpi_frame, title="Registered Pharmacies", value="0", subtitle="Total SaaS tenants", icon_name="building", variant="navy")
        self.card_active_p = StatCard(self.kpi_frame, title="Active Pharmacies", value="0", subtitle="Licensed & operational", icon_name="shield", variant="success")
        self.card_users = StatCard(self.kpi_frame, title="Total Users", value="0", subtitle="Across all pharmacies", icon_name="users", variant="info")
        self.card_rev = StatCard(self.kpi_frame, title="System Revenue", value="₹0.00", subtitle="Paid TQM platform fees", icon_name="dollar", variant="primary")
        self.card_pharm_sales = StatCard(self.kpi_frame, title="Total Pharmacy Sales", value="₹0.00", subtitle="Pharmacy retail sales (separate)", icon_name="receipt", variant="navy")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_total_p, self.card_active_p, self.card_users, self.card_rev, self.card_pharm_sales],
            max_cols=5,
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
        self.tabview.grid(row=3, column=0, sticky="nsew", padx=24, pady=(0, 18))

        self.tab_analytics = self.tabview.add("System Analytics & Overview")
        self.tab_fees = self.tabview.add("Platform Fees & Billing")
        self.tab_pharmacies = self.tabview.add("Registered Pharmacies")
        self.tab_subs = self.tabview.add("Licenses & Subscriptions")
        self.tab_tickets = self.tabview.add("Support Tickets")
        self.tab_audit = self.tabview.add("System-Wide Audit Logs")
        self.tab_settings = self.tabview.add("Global System Settings")

        self._build_analytics_tab()
        self._build_platform_fees_tab()
        self._build_pharmacies_tab()
        self._build_subs_tab()
        self._build_tickets_tab()
        self._build_audit_tab()
        self._build_settings_tab()

    def _on_date_filter_changed(self, label: str):
        self._date_range_label = label
        self.load_data()

    def _quick_nav(self, route: str):
        if self.on_navigate:
            self.on_navigate(route)

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)
        if self._charts_grid:
            self._charts_grid.update_for_width(width)

    def _build_analytics_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_analytics, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=8, pady=6)

        # Quick status summary bar
        info_bar = ctk.CTkFrame(scroll, fg_color=Theme.BG_MUTED, corner_radius=8, border_width=1, border_color=Theme.BORDER)
        info_bar.pack(fill="x", padx=4, pady=(4, 12))
        self.lbl_reg_stats = ctk.CTkLabel(
            info_bar,
            text="Loading platform telemetry...",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.lbl_reg_stats.pack(fill="x", padx=14, pady=9)

        # System Revenue Breakdown Card (TQM Platform Fees ONLY)
        self.sec_rev_breakdown = SectionCard(
            scroll,
            title="System Revenue Breakdown (TQM Platform Fees)",
            subtitle="Confirmed paid fees collected by TQM (net of refunds). Pharmacy retail sales are excluded.",
            action_text="Fee Ledger →",
            action_command=lambda: self.tabview.set("Platform Fees & Billing"),
        )
        self.sec_rev_breakdown.pack(fill="x", padx=4, pady=(0, 12))

        rev_grid = ctk.CTkFrame(self.sec_rev_breakdown.body, fg_color="transparent")
        rev_grid.pack(fill="x")
        for c in range(6):
            rev_grid.grid_columnconfigure(c, weight=1)

        self._rev_tile_labels: Dict[str, ctk.CTkLabel] = {}
        tile_specs = [
            ("total_system_revenue", "Total System Revenue", Theme.PRIMARY),
            ("subscription_fees", "Subscription Fees", Theme.SUCCESS_TEXT),
            ("registration_fees", "Registration Fees", Theme.BLUE),
            ("other_fees_total", "Other Platform Fees", Theme.TEXT_MAIN),
            ("pending_platform_payments", "Pending Payments", Theme.WARNING_TEXT),
            ("refunded_platform_fees", "Refunded Fees", Theme.DANGER_TEXT),
        ]
        for idx, (k, title_txt, clr) in enumerate(tile_specs):
            tile = ctk.CTkFrame(rev_grid, fg_color=Theme.BG_MUTED, corner_radius=8, border_width=1, border_color=Theme.BORDER)
            tile.grid(row=0, column=idx, sticky="nsew", padx=4, pady=2)
            ctk.CTkLabel(tile, text=title_txt, font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=10, pady=(8, 2))
            val_lbl = ctk.CTkLabel(tile, text="₹0.00", font=accessibility_manager.get_font(15, weight="bold"), text_color=clr)
            val_lbl.pack(anchor="w", padx=10, pady=(0, 8))
            self._rev_tile_labels[k] = val_lbl

        # 2x2 Charts Grid
        charts_wrap = ctk.CTkFrame(scroll, fg_color="transparent")
        charts_wrap.pack(fill="x", pady=(0, 10))

        self.chart_reg_growth = ChartCard(charts_wrap, title="Pharmacy Registration Growth", subtitle="Monthly onboarded dispensaries", height=220)
        self.chart_rev_trend = ChartCard(charts_wrap, title="TQM System Revenue Trend", subtitle="Monthly net platform fees collected", height=220)
        self.chart_perf_cmp = ChartCard(charts_wrap, title="Pharmacy Sales Comparison", subtitle="Retail medicine sales by pharmacy (separate)", height=220)
        self.chart_user_growth = ChartCard(charts_wrap, title="User Growth Analytics", subtitle="Registered accounts over time", height=220)

        self._charts_grid = ResponsiveGrid(
            charts_wrap,
            [self.chart_reg_growth, self.chart_rev_trend, self.chart_perf_cmp, self.chart_user_growth],
            max_cols=2,
        )

        # Recent Pharmacies + System Health Row
        mid_row = ctk.CTkFrame(scroll, fg_color="transparent")
        mid_row.pack(fill="x", padx=4, pady=(4, 12))
        mid_row.grid_columnconfigure((0, 1), weight=1)

        self.sec_recent_pharm = SectionCard(
            mid_row,
            title="Recently Registered & Approval Queue",
            subtitle="Latest dispensaries and pending requests",
            action_text="View Directory",
            action_command=lambda: self.tabview.set("Registered Pharmacies"),
        )
        self.sec_recent_pharm.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.sec_health = SectionCard(
            mid_row,
            title="System Health & Activity Snapshot",
            subtitle="Live infrastructure & subscription status",
            action_text="Full Audit Log",
            action_command=lambda: self.tabview.set("System-Wide Audit Logs"),
        )
        self.sec_health.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        # Performance Table
        perf_sec = SectionCard(scroll, title="Tenant Performance Matrix", subtitle="Users, catalog, retail pharmacy sales, and TQM platform fees per pharmacy")
        perf_sec.pack(fill="x", padx=4, pady=(0, 8))

        cols = [
            {"key": "name", "title": "Pharmacy Name", "weight": 3, "align": "w"},
            {"key": "license_number", "title": "License No", "weight": 2, "align": "w"},
            {"key": "plan", "title": "Plan Tier", "weight": 2, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "users", "title": "Users", "weight": 1, "align": "e"},
            {"key": "medicines", "title": "Catalog", "weight": 1, "align": "e"},
            {"key": "transactions", "title": "Counter Sales", "weight": 1, "align": "e"},
            {"key": "pharmacy_sales_fmt", "title": "Pharmacy Sales (₹)", "weight": 2, "align": "e"},
            {"key": "platform_fees_fmt", "title": "Platform Fees Paid (₹)", "weight": 2, "align": "e"},
        ]
        self.tbl_analytics = DataTable(perf_sec.body, columns=cols, show_search=True, search_placeholder="Search pharmacy performance...", height=260)
        self.tbl_analytics.pack(fill="both", expand=True)

    def _build_platform_fees_tab(self):
        tab = self.tab_fees
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            toolbar,
            text="TQM Platform Fee Transactions (Subscriptions, Registrations & Platform Usage)",
            font=accessibility_manager.get_font(13, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(side="left")
        ctk.CTkButton(
            toolbar,
            text="+ Record Platform Fee",
            height=32,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._open_record_fee_modal,
        ).pack(side="right")

        cols = [
            {"key": "transaction_reference", "title": "Reference", "weight": 2, "align": "w"},
            {"key": "pharmacy_name", "title": "Pharmacy", "weight": 2, "align": "w"},
            {"key": "fee_type_label", "title": "Fee Type", "weight": 2, "align": "center"},
            {"key": "amount_fmt", "title": "Gross (₹)", "weight": 1, "align": "e"},
            {"key": "refunded_fmt", "title": "Refunded (₹)", "weight": 1, "align": "e"},
            {"key": "net_fmt", "title": "Net Revenue (₹)", "weight": 1, "align": "e"},
            {"key": "payment_status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "effective_date", "title": "Date", "weight": 2, "align": "center"},
        ]
        actions = [
            {"icon": "Mark Paid", "width": 78, "fg_color": Theme.SUCCESS_BG, "text_color": Theme.SUCCESS_TEXT, "command": self._mark_fee_paid},
            {"icon": "Refund", "width": 64, "fg_color": Theme.DANGER_BG, "text_color": Theme.DANGER_TEXT, "command": self._open_refund_fee_modal},
        ]
        self.tbl_platform_fees = DataTable(
            tab,
            columns=cols,
            actions=actions,
            show_search=True,
            search_placeholder="Search fee reference, pharmacy, or description...",
            filter_key="payment_status",
            filter_options=["All", "paid", "partially_refunded", "pending", "failed", "refunded", "cancelled", "reversed"],
        )
        self.tbl_platform_fees.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

    def _build_pharmacies_tab(self):
        tab = self.tab_pharmacies
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "name", "title": "Dispensary Trade Name", "weight": 3, "align": "w"},
            {"key": "license_number", "title": "Drug License No", "weight": 2, "align": "w"},
            {"key": "owner_name", "title": "Proprietor", "weight": 2, "align": "w"},
            {"key": "phone", "title": "Contact Phone", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "subscription_plan", "title": "Plan Tier", "weight": 1, "align": "center"},
        ]

        actions = [
            {"icon": "Approve", "width": 66, "fg_color": Theme.SUCCESS_BG, "text_color": Theme.SUCCESS_TEXT, "command": lambda r: self._set_status(r, "active")},
            {"icon": "Suspend", "width": 66, "fg_color": Theme.WARNING_BG, "text_color": Theme.WARNING_TEXT, "command": lambda r: self._set_status(r, "suspended")},
            {"icon": "Reject", "width": 56, "fg_color": Theme.DANGER_BG, "text_color": Theme.DANGER_TEXT, "command": lambda r: self._set_status(r, "rejected")},
        ]

        self.tbl_pharmacies = DataTable(
            tab,
            columns=cols,
            actions=actions,
            show_search=True,
            search_placeholder="Search pharmacies by name, license, or owner...",
            filter_key="status",
            filter_options=["All", "active", "pending", "suspended", "rejected"],
        )
        self.tbl_pharmacies.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_subs_tab(self):
        tab = self.tab_subs
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "pharmacy_name", "title": "Pharmacy Name", "weight": 3, "align": "w"},
            {"key": "license_number", "title": "License No", "weight": 2, "align": "w"},
            {"key": "plan_name", "title": "Plan Tier", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "price", "title": "Fee ($)", "weight": 1, "align": "e"},
            {"key": "end_date", "title": "Expires", "weight": 2, "align": "center"},
        ]
        actions = [
            {"icon": "Edit Plan", "width": 84, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": self._open_sub_modal}
        ]
        self.tbl_subs = DataTable(
            tab,
            columns=cols,
            actions=actions,
            show_search=True,
            search_placeholder="Filter licenses...",
            filter_key="status",
            filter_options=["All", "active", "suspended", "expired"],
        )
        self.tbl_subs.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_tickets_tab(self):
        tab = self.tab_tickets
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "ticket_number", "title": "Ticket #", "weight": 1, "align": "w"},
            {"key": "pharmacy_name", "title": "Tenant / Sender", "weight": 2, "align": "w"},
            {"key": "subject", "title": "Subject", "weight": 3, "align": "w"},
            {"key": "priority", "title": "Priority", "weight": 1, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "created_at", "title": "Received", "weight": 2, "align": "center"},
        ]
        self.tbl_tickets = DataTable(
            tab,
            columns=cols,
            on_action_click=self._on_ticket_action,
            action_button_text="Reply",
            show_search=True,
            search_placeholder="Search tickets...",
        )
        self.tbl_tickets.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_audit_tab(self):
        tab = self.tab_audit
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "timestamp", "title": "Timestamp (UTC)", "weight": 2, "align": "w"},
            {"key": "username", "title": "Actor", "weight": 2, "align": "w"},
            {"key": "action", "title": "Security Action", "weight": 2, "align": "w"},
            {"key": "entity_type", "title": "Entity", "weight": 1, "align": "w"},
            {"key": "details", "title": "Audit Event Log", "weight": 4, "align": "w"},
        ]
        self.tbl_audit = DataTable(tab, columns=cols, show_search=True, search_placeholder="Search actor, action, or details...")
        self.tbl_audit.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_settings_tab(self):
        tab = self.tab_settings
        box = SectionCard(tab, title="Global Platform Governance", subtitle="Configure defaults across all newly registered pharmacy tenants")
        box.pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(box.body, text="Platform Name", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(4, 2))
        self.txt_plat_name = ctk.CTkEntry(box.body, height=36, corner_radius=Theme.RADIUS_INPUT, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER)
        self.txt_plat_name.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(box.body, text="Default Trial Days", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(4, 2))
        self.txt_trial_days = ctk.CTkEntry(box.body, height=36, corner_radius=Theme.RADIUS_INPUT, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER)
        self.txt_trial_days.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(box.body, text="Support Helpdesk Email", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", pady=(4, 2))
        self.txt_support_email = ctk.CTkEntry(box.body, height=36, corner_radius=Theme.RADIUS_INPUT, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER)
        self.txt_support_email.pack(fill="x", pady=(0, 12))

        self.lbl_settings_status = ctk.CTkLabel(box.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_settings_status.pack(anchor="w")

        ctk.CTkButton(
            box.body,
            text="Save Global Settings",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(12, weight="bold"),
            command=self._save_global_settings
        ).pack(anchor="e", pady=(8, 4))

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = self._default_sub if hasattr(self, "_default_sub") else self.page_header.lbl_sub.cget("text")
        self.page_header.lbl_sub.configure(text="Syncing platform analytics & tenant records...", text_color=Theme.TEXT_MUTED)
        date_range = self.DATE_RANGE_MAP.get(self._date_range_label, "all_time")

        def _fetch():
            return {
                "analytics": self.api_client.get_super_admin_analytics(date_range=date_range),
                "fees": self.api_client.list_platform_fees(date_range=date_range),
                "pharmacies": self.api_client.list_pharmacies(),
                "subs": self.api_client.list_subscriptions(),
                "tickets": self.api_client.list_support_tickets(),
                "logs": self.api_client.get_super_admin_audit_logs(),
                "settings": self.api_client.get_global_settings(),
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"Error loading platform console: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        analytics = payload.get("analytics") or {}
        metrics = analytics.get("summary", {})
        breakdown = metrics.get("system_revenue_breakdown") or {}

        self.card_total_p.update_value(str(metrics.get("total_registered_pharmacies", 0)))
        self.card_active_p.update_value(str(metrics.get("active_pharmacies", 0)))
        self.card_users.update_value(str(metrics.get("total_system_users", 0)))
        self.card_rev.update_value(f"₹{float(metrics.get('total_system_revenue', metrics.get('system_wide_revenue', 0)) or 0):,.2f}")
        self.card_pharm_sales.update_value(f"₹{float(metrics.get('total_pharmacy_sales', 0) or 0):,.2f}")

        self.lbl_period_note.configure(
            text=f"Showing {self._date_range_label} • System Revenue = Paid TQM platform fees only (excludes ₹{float(metrics.get('total_pharmacy_sales', 0) or 0):,.2f} pharmacy sales)"
        )

        for key, lbl in self._rev_tile_labels.items():
            lbl.configure(text=f"₹{float(breakdown.get(key, 0) or 0):,.2f}")

        reg_parts = [f"{s['plan']}: {s['count']}" for s in metrics.get("registration_stats", [])]
        self.lbl_reg_stats.configure(
            text=(
                f"System Inventory: {metrics.get('total_system_medicines', 0)} active formulations  |  "
                f"{metrics.get('total_system_stock_units', 0):,} stock units  |  "
                f"Pharmacy Counter Invoices: {metrics.get('total_system_transactions', 0)}  |  "
                f"Active Plans: {', '.join(reg_parts) or 'N/A'}"
            )
        )

        self._render_charts(analytics)
        self._render_recent_and_health(analytics, metrics)

        perf_rows = [
            {
                **r,
                "pharmacy_sales_fmt": f"₹{float(r.get('pharmacy_sales', r.get('revenue', 0)) or 0):,.2f}",
                "platform_fees_fmt": f"₹{float(r.get('platform_fees_paid', 0) or 0):,.2f}",
            }
            for r in analytics.get("pharmacy_performance", [])
        ]
        self.tbl_analytics.set_data(perf_rows)

        fee_rows = [
            {
                **f,
                "fee_type_label": str(f.get("fee_type", "other")).replace("_", " ").title(),
                "amount_fmt": f"₹{float(f.get('amount', 0) or 0):,.2f}",
                "refunded_fmt": f"₹{float(f.get('refunded_amount', 0) or 0):,.2f}",
                "net_fmt": f"₹{float(f.get('net_amount', 0) or 0):,.2f}",
            }
            for f in (payload.get("fees") or [])
        ]
        self.tbl_platform_fees.set_data(fee_rows)

        self._pharmacies_cache = payload.get("pharmacies") or []
        self.tbl_pharmacies.set_data(self._pharmacies_cache)
        self.tbl_subs.set_data(payload.get("subs") or [])
        self.tbl_tickets.set_data(payload.get("tickets") or [])
        self.tbl_audit.set_data(payload.get("logs") or [])

        gs = payload.get("settings") or {}
        self.txt_plat_name.delete(0, "end")
        self.txt_plat_name.insert(0, gs.get("platform_name", "MediCare TQM Pharmacy SaaS"))
        self.txt_trial_days.delete(0, "end")
        self.txt_trial_days.insert(0, gs.get("default_trial_days", "30"))
        self.txt_support_email.delete(0, "end")
        self.txt_support_email.insert(0, gs.get("support_email", "support@medicare-tqm.io"))

    def _render_charts(self, analytics: Dict[str, Any]):
        reg = analytics.get("registration_growth", [])
        rev = analytics.get("revenue_trend", [])
        perf = analytics.get("pharmacy_performance", [])
        usr = analytics.get("user_growth", [])

        def _draw_reg(fig, p):
            if not reg:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [r["month"] for r in reg]
            vals = [r["count"] for r in reg]
            ax.bar(labels, vals, color=p["navy"], width=0.5, alpha=0.9)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        def _draw_rev(fig, p):
            if not rev:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [r["month"] for r in rev]
            vals = [r["revenue"] for r in rev]
            ax.plot(labels, vals, marker="o", color=p["teal"], linewidth=2.2)
            ax.fill_between(range(len(vals)), vals, color=p["teal"], alpha=0.14)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        def _draw_perf(fig, p):
            if not perf:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            top_p = sorted(perf, key=lambda x: x.get("revenue", 0), reverse=True)[:6]
            labels = [x["name"][:14] for x in top_p]
            vals = [x.get("revenue", 0) for x in top_p]
            ax.barh(labels[::-1], vals[::-1], color=p["blue"], height=0.55)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        def _draw_usr(fig, p):
            if not usr:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = [u["month"] for u in usr]
            vals = [u["count"] for u in usr]
            ax.plot(labels, vals, marker="s", color=p["blue"], linewidth=2.0)
            ax.fill_between(range(len(vals)), vals, color=p["blue"], alpha=0.12)
            ax.tick_params(colors=p["muted"], labelsize=8)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        self.chart_reg_growth.render(_draw_reg, "No pharmacy registration timeline yet.")
        self.chart_rev_trend.render(_draw_rev, "No revenue timeline recorded yet.")
        self.chart_perf_cmp.render(_draw_perf, "No tenant sales to compare yet.")
        self.chart_user_growth.render(_draw_usr, "No user growth timeline yet.")

    def _render_recent_and_health(self, analytics: Dict[str, Any], metrics: Dict[str, Any]):
        for w in self.sec_recent_pharm.body.winfo_children():
            w.destroy()
        recent = analytics.get("recent_pharmacies", [])
        pending = analytics.get("pending_approvals", [])
        combined = (pending + [p for p in recent if p["id"] not in {x["id"] for x in pending}])[:5]
        if not combined:
            ctk.CTkLabel(self.sec_recent_pharm.body, text="No registered pharmacies found.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=12)
        else:
            for p in combined:
                row = ctk.CTkFrame(self.sec_recent_pharm.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                row.pack(fill="x", pady=3)
                ctk.CTkLabel(row, text=f"{p.get('name')} ({p.get('subscription_plan', '')})", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=6)
                StatusBadge(row, text=str(p.get("status", "active")).title(), variant=p.get("status", "active")).pack(side="right", padx=8, pady=4)

        for w in self.sec_health.body.winfo_children():
            w.destroy()
        health_rows = [
            ("Active Subscriptions", str(metrics.get("total_active_subscriptions", 0)), "success"),
            ("Suspended / Pending Tenants", f"{metrics.get('suspended_pharmacies', 0)} / {metrics.get('pending_pharmacies', 0)}", "warning"),
            ("Open Support Tickets", str(metrics.get("pending_support_tickets", 0)), "info"),
        ]
        for k, v, var in health_rows:
            r = ctk.CTkFrame(self.sec_health.body, fg_color=Theme.BG_MUTED, corner_radius=6)
            r.pack(fill="x", pady=3)
            ctk.CTkLabel(r, text=k, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=6)
            StatusBadge(r, text=v, variant=var).pack(side="right", padx=8, pady=4)

        for log in (metrics.get("recent_audit_trail") or [])[:3]:
            lr = ctk.CTkFrame(self.sec_health.body, fg_color="transparent")
            lr.pack(fill="x", pady=1)
            ctk.CTkLabel(
                lr,
                text=f"• [{log.get('action')}] {log.get('username')} — {str(log.get('details', ''))[:55]}",
                font=accessibility_manager.get_font(10),
                text_color=Theme.TEXT_MUTED,
                anchor="w"
            ).pack(fill="x", padx=4)

    def _save_global_settings(self):
        try:
            self.api_client.update_global_settings({
                "platform_name": self.txt_plat_name.get().strip(),
                "default_trial_days": self.txt_trial_days.get().strip(),
                "support_email": self.txt_support_email.get().strip(),
            })
            self.lbl_settings_status.configure(text="✓ Global platform settings saved.")
        except Exception as e:
            self.lbl_settings_status.configure(text=f"Error: {e}")

    def _set_status(self, row: Dict[str, Any], new_status: str):
        p_id = row.get("id")
        if p_id:
            try:
                self.api_client.set_pharmacy_status(p_id, new_status)
                self.load_data()
            except Exception:
                pass

    def _open_sub_modal(self, row: Dict[str, Any]):
        EditSubscriptionModal(self.winfo_toplevel(), self.api_client, row, on_saved=self.load_data)

    def _on_ticket_action(self, row: Dict[str, Any]):
        t_id = row.get("id")
        if t_id:
            ReplyTicketModal(self.winfo_toplevel(), self.api_client, row, on_replied=self.load_data)

    def _open_register_modal(self):
        RegisterPharmacyModal(self.winfo_toplevel(), self.api_client, on_registered=self.load_data)

    def _open_record_fee_modal(self):
        RecordPlatformFeeModal(
            self.winfo_toplevel(),
            self.api_client,
            pharmacies=self._pharmacies_cache,
            on_saved=self.load_data,
        )

    def _mark_fee_paid(self, row: Dict[str, Any]):
        fee_id = row.get("id")
        if not fee_id or str(row.get("payment_status", "")).lower() == "paid":
            return
        try:
            self.api_client.update_platform_fee_status(fee_id, {"payment_status": "paid"})
            self.load_data()
        except Exception:
            pass

    def _open_refund_fee_modal(self, row: Dict[str, Any]):
        if not row.get("id") or float(row.get("net_amount", 0) or 0) <= 0:
            return
        RefundPlatformFeeModal(self.winfo_toplevel(), self.api_client, row, on_refunded=self.load_data)


class EditSubscriptionModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, sub_data: Dict[str, Any], on_saved: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.sub_data = sub_data
        self.on_saved = on_saved
        self.title("Manage License & Subscription")
        self.geometry("420x350")
        self.resizable(False, False)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())
        self._build_ui()

    def _build_ui(self):
        box = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        box.pack(fill="both", expand=True, padx=20, pady=20)
        ctk.CTkLabel(box, text=f"License: {self.sub_data.get('pharmacy_name')}", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 12))

        ctk.CTkLabel(box, text="Plan Tier", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=24)
        self.cmb_plan = ctk.CTkComboBox(box, values=["Enterprise", "Professional", "Starter"])
        self.cmb_plan.set(self.sub_data.get("plan_name", "Enterprise"))
        self.cmb_plan.pack(fill="x", padx=24, pady=(2, 8))

        ctk.CTkLabel(box, text="License Status", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=24)
        self.cmb_status = ctk.CTkComboBox(box, values=["active", "suspended", "expired"])
        self.cmb_status.set(self.sub_data.get("status", "active"))
        self.cmb_status.pack(fill="x", padx=24, pady=(2, 8))

        ctk.CTkLabel(box, text="Fee ($)", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=24)
        self.txt_price = ctk.CTkEntry(box)
        self.txt_price.insert(0, str(self.sub_data.get("price", 299.0)))
        self.txt_price.pack(fill="x", padx=24, pady=(2, 12))

        ctk.CTkButton(box, text="Save License Changes", height=36, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._save).pack(fill="x", padx=24)

    def _save(self):
        try:
            self.api_client.update_subscription(self.sub_data["id"], {
                "plan_name": self.cmb_plan.get(),
                "status": self.cmb_status.get(),
                "price": float(self.txt_price.get().strip())
            })
            self.destroy()
            self.on_saved()
        except Exception:
            pass


class RegisterPharmacyModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_registered: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_registered = on_registered
        self._is_submitting = False

        self.title("Onboard New Pharmacy Tenant")
        self.geometry("520x660")
        self.minsize(480, 560)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)
        self.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        scroll.grid(row=0, column=0, sticky="nsew", padx=18, pady=(16, 8))

        ctk.CTkLabel(scroll, text="🏥 Register Pharmacy Tenant", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(12, 10))

        self.txt_name = self._make_field(scroll, "Dispensary Name *", "MediCare Pharmacy")
        self.txt_lic = self._make_field(scroll, "Drug License Number *", "DL-2026-STATE-09")
        self.txt_owner = self._make_field(scroll, "Proprietor / Owner Name *", "Dr. Rajesh Varma")
        ctk.CTkLabel(scroll, text="Registered Mobile Number (10 digits) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        self.txt_phone = MobileNumberEntry(
            scroll,
            placeholder_text="10-digit mobile (e.g. 9876543210)",
            height=34,
            font=accessibility_manager.get_font(12),
            required=True,
            field_label="Registered phone",
        )
        self.txt_phone.pack(fill="x", padx=24, pady=(0, 4))
        self.txt_email = self._make_field(scroll, "Correspondence Email *", "owner@pharmacy.com")
        self.txt_user = self._make_field(scroll, "Owner Username *", "pharmacy_owner")
        self.txt_pwd = self._make_field(scroll, "Owner Password *", "Secure password", show="●")

        footer = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        footer.grid(row=1, column=0, sticky="ew")

        self.lbl_err = ctk.CTkLabel(footer, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT, wraplength=460)
        self.lbl_err.pack(fill="x", padx=20, pady=(8, 4))
        self.txt_phone.set_error_label(self.lbl_err)

        self.btn_submit = ctk.CTkButton(
            footer,
            text="Confirm & Provision Pharmacy",
            height=38,
            font=accessibility_manager.get_font(13, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        )
        self.btn_submit.pack(fill="x", padx=20, pady=(0, 14))

    def _make_field(self, parent, label: str, placeholder: str, show: Optional[str] = None):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=24, pady=(4, 2))
        entry = ctk.CTkEntry(parent, placeholder_text=placeholder, height=34, show=show, font=accessibility_manager.get_font(12))
        entry.pack(fill="x", padx=24, pady=(0, 4))
        return entry

    def _submit(self):
        if self._is_submitting:
            return
        name = self.txt_name.get().strip()
        lic = self.txt_lic.get().strip()
        owner = self.txt_owner.get().strip()
        ok_ph, phone, _ = self.txt_phone.validate(required=True)
        if not ok_ph:
            return
        email = self.txt_email.get().strip()
        u = self.txt_user.get().strip()
        p = self.txt_pwd.get().strip()

        if not all([name, lic, owner, phone, email, u, p]):
            self.lbl_err.configure(text="All required fields must be completed.", text_color=Theme.DANGER_TEXT)
            return

        self._is_submitting = True
        self.btn_submit.configure(state="disabled", text="Provisioning...")
        try:
            self.api_client.register_pharmacy({
                "name": name,
                "license_number": lic,
                "owner_name": owner,
                "phone": phone,
                "email": email,
                "address": "Registered Dispensary",
                "subscription_plan": "Enterprise",
                "owner_username": u,
                "owner_password": p
            })
            self.destroy()
            self.on_registered()
        except Exception as e:
            self._is_submitting = False
            self.btn_submit.configure(state="normal", text="Confirm & Provision Pharmacy")
            self.lbl_err.configure(text=str(e).replace("RuntimeError: ", "")[:100], text_color=Theme.DANGER_TEXT)


class ReplyTicketModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, ticket_data: Dict[str, Any], on_replied: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.ticket_data = ticket_data
        self.on_replied = on_replied

        self.title(f"Reply to Support Ticket: {ticket_data.get('ticket_number')}")
        self.geometry("480x420")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text=f"🎫 {self.ticket_data.get('ticket_number')} — {self.ticket_data.get('subject')}", font=accessibility_manager.get_font(14, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(16, 6))

        msg_box = ctk.CTkTextbox(container, height=90, font=accessibility_manager.get_font(12), fg_color=Theme.BG_MUTED)
        msg_box.pack(fill="x", padx=20, pady=(0, 10))
        msg_box.insert("1.0", f"Sender: {self.ticket_data.get('sender_name')} ({self.ticket_data.get('sender_email')})\n\n{self.ticket_data.get('message')}")
        msg_box.configure(state="disabled")

        ctk.CTkLabel(container, text="Resolution / Administrator Response *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_response = ctk.CTkTextbox(container, height=90, font=accessibility_manager.get_font(12))
        self.txt_response.pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkButton(
            container,
            text="Send Response & Mark Resolved",
            height=36,
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._send_reply
        ).pack(fill="x", padx=20, pady=(4, 16))

    def _send_reply(self):
        resp_text = self.txt_response.get("1.0", "end").strip()
        if not resp_text:
            return
        t_id = self.ticket_data.get("id")
        try:
            self.api_client.reply_support_ticket(t_id, resp_text, "Resolved")
            self.destroy()
            self.on_replied()
        except Exception:
            pass


class RecordPlatformFeeModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, pharmacies: List[Dict[str, Any]], on_saved: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_saved = on_saved
        self._pharm_map: Dict[str, str] = {
            f"{p.get('name')} ({p.get('license_number', '')})": str(p.get("id"))
            for p in (pharmacies or [])
        }
        self._is_submitting = False

        self.title("Record TQM Platform Fee")
        self.geometry("480x540")
        self.minsize(440, 480)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())
        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)
        self.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        scroll.grid(row=0, column=0, sticky="nsew", padx=18, pady=(16, 8))

        ctk.CTkLabel(scroll, text="Record Platform Fee Transaction", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(12, 8))

        ctk.CTkLabel(scroll, text="Pharmacy Tenant *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        labels = list(self._pharm_map.keys()) or ["No pharmacy available"]
        self.cmb_pharm = ctk.CTkOptionMenu(scroll, values=labels, height=34, **Theme.option_menu_style(), font=accessibility_manager.get_font(12))
        self.cmb_pharm.set(labels[0])
        self.cmb_pharm.pack(fill="x", padx=20, pady=(0, 6))

        ctk.CTkLabel(scroll, text="Fee Type *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.cmb_type = ctk.CTkOptionMenu(
            scroll,
            values=["subscription", "registration", "platform_usage", "other"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        )
        self.cmb_type.set("subscription")
        self.cmb_type.pack(fill="x", padx=20, pady=(0, 6))

        ctk.CTkLabel(scroll, text="Amount (₹) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_amount = ctk.CTkEntry(scroll, placeholder_text="e.g. 299.00", height=34, font=accessibility_manager.get_font(12))
        self.txt_amount.pack(fill="x", padx=20, pady=(0, 6))

        ctk.CTkLabel(scroll, text="Payment Status *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.cmb_status = ctk.CTkOptionMenu(
            scroll,
            values=["paid", "pending", "failed", "cancelled"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        )
        self.cmb_status.set("paid")
        self.cmb_status.pack(fill="x", padx=20, pady=(0, 6))

        ctk.CTkLabel(scroll, text="Payment Method", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.cmb_method = ctk.CTkOptionMenu(
            scroll,
            values=["Bank Transfer", "UPI", "Card", "NetBanking", "Manual"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        )
        self.cmb_method.set("Bank Transfer")
        self.cmb_method.pack(fill="x", padx=20, pady=(0, 6))

        ctk.CTkLabel(scroll, text="Description", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_desc = ctk.CTkEntry(scroll, placeholder_text="e.g. Monthly Enterprise platform fee", height=34, font=accessibility_manager.get_font(12))
        self.txt_desc.pack(fill="x", padx=20, pady=(0, 8))

        footer = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        footer.grid(row=1, column=0, sticky="ew")

        self.lbl_err = ctk.CTkLabel(footer, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(fill="x", padx=20, pady=(8, 4))

        self.btn_save = ctk.CTkButton(
            footer,
            text="Save Platform Fee",
            height=38,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(13, weight="bold"),
            command=self._save,
        )
        self.btn_save.pack(fill="x", padx=20, pady=(0, 14))

    def _save(self):
        if self._is_submitting:
            return
        p_id = self._pharm_map.get(self.cmb_pharm.get())
        if not p_id:
            self.lbl_err.configure(text="Select a valid pharmacy.")
            return
        try:
            amt = float(self.txt_amount.get().strip())
            if amt <= 0:
                raise ValueError()
        except ValueError:
            self.lbl_err.configure(text="Enter a valid positive fee amount.")
            return

        self._is_submitting = True
        self.btn_save.configure(state="disabled", text="Saving...")
        try:
            self.api_client.record_platform_fee({
                "pharmacy_id": p_id,
                "fee_type": self.cmb_type.get(),
                "amount": amt,
                "payment_status": self.cmb_status.get(),
                "payment_method": self.cmb_method.get(),
                "description": self.txt_desc.get().strip(),
            })
            self.destroy()
            self.on_saved()
        except Exception as exc:
            self._is_submitting = False
            self.btn_save.configure(state="normal", text="Save Platform Fee")
            self.lbl_err.configure(text=str(exc).replace("RuntimeError: ", "")[:90])


class RefundPlatformFeeModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, fee_row: Dict[str, Any], on_refunded: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.fee_row = fee_row
        self.on_refunded = on_refunded

        self.title(f"Refund Fee: {fee_row.get('transaction_reference', '')}")
        self.geometry("420x320")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())
        self._build_ui()

    def _build_ui(self):
        box = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        box.pack(fill="both", expand=True, padx=20, pady=20)

        net_avail = float(self.fee_row.get("net_amount", 0) or 0)
        ctk.CTkLabel(box, text=f"Refund Platform Fee (Net Paid: ₹{net_avail:,.2f})", font=accessibility_manager.get_font(14, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(16, 8))

        ctk.CTkLabel(box, text="Refund Amount (₹) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_amt = ctk.CTkEntry(box, height=34, font=accessibility_manager.get_font(12))
        self.txt_amt.insert(0, f"{net_avail:.2f}")
        self.txt_amt.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(box, text="Reason", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_reason = ctk.CTkEntry(box, placeholder_text="Optional refund note", height=34, font=accessibility_manager.get_font(12))
        self.txt_reason.pack(fill="x", padx=20, pady=(0, 8))

        self.lbl_err = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=20, pady=(0, 6))

        ctk.CTkButton(
            box,
            text="Confirm Refund",
            height=36,
            fg_color=Theme.DANGER,
            hover_color=Theme.DANGER_HOVER,
            font=accessibility_manager.get_font(12, weight="bold"),
            command=self._submit,
        ).pack(fill="x", padx=20, pady=(4, 14))

    def _submit(self):
        try:
            amt = float(self.txt_amt.get().strip())
            if amt <= 0:
                raise ValueError()
        except ValueError:
            self.lbl_err.configure(text="Enter a valid positive refund amount.")
            return
        try:
            self.api_client.update_platform_fee_status(
                self.fee_row["id"],
                {"refund_amount": amt, "reason": self.txt_reason.get().strip()},
            )
            self.destroy()
            self.on_refunded()
        except Exception as exc:
            self.lbl_err.configure(text=str(exc).replace("RuntimeError: ", "")[:80])
