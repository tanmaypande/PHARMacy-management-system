import customtkinter as ctk
from typing import Dict, Any, Optional
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.billing.billing_view import BillingView
from app.ui.components.stat_card import StatCard
from app.ui.components.data_table import DataTable
from app.client.api_client import APIClient


class CashierView(ctk.CTkFrame):
    """
    Panel 5: Cashier / Sales Staff Panel
    Dedicated Cashier Dashboard (Today's transactions, total bills generated,
    pending payments, recent own sales) paired with high-speed POS counter billing.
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

        # 1. Cashier Header Bar
        top_bar = ctk.CTkFrame(self, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "Pharmacy Counter")
        cashier_name = user.get("full_name", "Cashier")

        ctk.CTkLabel(
            top_bar,
            text=f"💳 {pharm_name} — Cashier Station ({cashier_name})",
            font=accessibility_manager.get_font(18, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(side="left")

        btns = ctk.CTkFrame(top_bar, fg_color="transparent")
        btns.pack(side="right")

        ctk.CTkButton(
            btns,
            text="🧾 Quick New Bill",
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            command=lambda: self.tabview.set("Point of Sale Register")
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btns,
            text="↻ Refresh",
            width=80,
            font=accessibility_manager.get_font(12),
            fg_color=Theme.BG_MUTED,
            text_color=Theme.TEXT_MAIN,
            command=self.load_data
        ).pack(side="left")

        # 2. Cashier KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        for col in range(4):
            self.kpi_frame.grid_columnconfigure(col, weight=1)

        self.card_today_tx = StatCard(self.kpi_frame, title="Today's Transactions", value="0", subtitle="Your counter bills today", icon="🧾")
        self.card_today_tx.grid(row=0, column=0, sticky="nsew", padx=5)

        self.card_today_rev = StatCard(self.kpi_frame, title="Today's Collection", value="₹0.00", subtitle="Cash, UPI & Card settled", icon="💵")
        self.card_today_rev.grid(row=0, column=1, sticky="nsew", padx=5)

        self.card_total_bills = StatCard(self.kpi_frame, title="Total Bills Generated", value="0", subtitle="Your cumulative invoices", icon="📊")
        self.card_total_bills.grid(row=0, column=2, sticky="nsew", padx=5)

        self.card_pending = StatCard(self.kpi_frame, title="Pending Payments", value="0", subtitle="Awaiting settlement", icon="⏳")
        self.card_pending.grid(row=0, column=3, sticky="nsew", padx=5)

        # 3. Tabs: Cashier Dashboard & Own Transactions vs POS Register
        self.tabview = ctk.CTkTabview(self, fg_color=Theme.BG_CARD, corner_radius=12)
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 16))

        self.tab_pos = self.tabview.add("Point of Sale Register")
        self.tab_history = self.tabview.add("My Transaction History")

        self.tab_pos.grid_rowconfigure(0, weight=1)
        self.tab_pos.grid_columnconfigure(0, weight=1)
        self.billing_view = BillingView(self.tab_pos, self.api_client)
        self.billing_view.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        self.tab_history.grid_rowconfigure(1, weight=1)
        self.tab_history.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self.tab_history,
            text="Recent Counter Bills Processed by Your Account",
            font=accessibility_manager.get_font(13, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 6))

        cols = [
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "align": "w"},
            {"key": "customer_name", "title": "Customer", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Total Paid (₹)", "weight": 1, "align": "e"},
            {"key": "payment_method", "title": "Tender", "weight": 1, "align": "center"},
            {"key": "payment_status", "title": "Status", "weight": 1, "align": "center"},
            {"key": "created_at", "title": "Timestamp", "weight": 2, "align": "center"},
        ]
        self.tbl_tx = DataTable(self.tab_history, columns=cols)
        self.tbl_tx.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

    def load_data(self):
        try:
            dash = self.api_client.get_cashier_dashboard()
            self.card_today_tx.update_value(str(dash.get("today_transactions", 0)))
            self.card_today_rev.update_value(f"₹{dash.get('today_revenue', 0):,.2f}")
            self.card_total_bills.update_value(str(dash.get("total_bills_generated", 0)))
            self.card_pending.update_value(str(dash.get("pending_payments", 0)))

            rows = [
                {**r, "total_amount": f"₹{r.get('total_amount', 0):,.2f}"}
                for r in dash.get("recent_sales", [])
            ]
            self.tbl_tx.set_data(rows)
        except Exception:
            pass
