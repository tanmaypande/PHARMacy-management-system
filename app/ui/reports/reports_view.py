"""
TQM Quality Analytics & Financial Reports View.
Features live ChartCard performance trend & warehouse valuation charts synced to light/dark themes,
responsive KPI cards, and CSV export.
"""
from typing import Optional
import customtkinter as ctk

from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components import StatCard, ChartCard, PageHeader, ResponsiveGrid


class ReportsView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient, valuation_only: bool = False):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.valuation_only = valuation_only
        self._kpi_grid: Optional[ResponsiveGrid] = None
        self._charts_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()

    def _build_ui(self):
        hdr_text = "Inventory Stock & Valuation Reports" if self.valuation_only else "TQM Quality Analytics & Financial Reports"
        sub_text = "Real-time batch cost, retail valuation & projected warehouse margin" if self.valuation_only else "Financial trend telemetry, stock valuation & exportable reports"

        self.page_header = PageHeader(
            self,
            title=hdr_text,
            subtitle=sub_text,
            primary_text="Export Sales CSV" if not self.valuation_only else None,
            primary_command=self._export_csv if not self.valuation_only else None,
            on_refresh=self.load_data,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.btn_export = getattr(self.page_header, "btn_primary", None)
        if not self.valuation_only and hasattr(self.page_header, "actions_frame"):
            ctk.CTkButton(
                self.page_header.actions_frame,
                text="🏦 Shift Z-Reports",
                height=34,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=self._open_zreports_modal,
            ).pack(side="left", padx=(0, 8))

        # Stat Cards Grid (4 Cards)
        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="x", padx=15, pady=(0, 10))

        if self.valuation_only:
            self.card_rev = StatCard(cards_frame, title="Active Stock Lots", value="0", subtitle="Tracked warehouse lots", icon_name="package", variant="primary")
            self.card_profit = StatCard(cards_frame, title="Physical Stock Units", value="0", subtitle="Sellable units on hand", icon_name="layers", variant="success")
        else:
            self.card_rev = StatCard(cards_frame, title="30-Day Revenue", value="₹0.00", subtitle="Gross paid invoices", icon_name="dollar", variant="primary")
            self.card_profit = StatCard(cards_frame, title="Estimated Gross Margin", value="₹0.00", subtitle="Net of unit cost", icon_name="chart", variant="success")

        self.card_inventory = StatCard(cards_frame, title="Stock Cost Valuation", value="₹0.00", subtitle="Wholesale cost basis", icon_name="package", variant="info")
        self.card_retail = StatCard(cards_frame, title="Stock Retail Potential", value="₹0.00", subtitle="Projected retail value", icon_name="receipt", variant="warning")

        self._kpi_grid = ResponsiveGrid(
            cards_frame,
            [self.card_rev, self.card_profit, self.card_inventory, self.card_retail],
            max_cols=4,
        )

        # Charts Grid
        charts_wrap = ctk.CTkFrame(self, fg_color="transparent")
        charts_wrap.pack(fill="both", expand=True, padx=15, pady=(0, 14))

        if self.valuation_only:
            self.chart_val = ChartCard(charts_wrap, title="Warehouse Cost vs Retail Valuation", subtitle="Potential margin comparison", height=290)
            self._charts_grid = ResponsiveGrid(charts_wrap, [self.chart_val], max_cols=1)
        else:
            self.chart_trend = ChartCard(charts_wrap, title="30-Day Revenue Trend", subtitle="Daily paid invoice collection", height=290)
            self.chart_val = ChartCard(charts_wrap, title="Inventory Cost vs Retail Valuation", subtitle="Capital invested vs projected retail", height=290)
            self._charts_grid = ResponsiveGrid(charts_wrap, [self.chart_trend, self.chart_val], max_cols=2)

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)
        if self._charts_grid:
            self._charts_grid.update_for_width(width)

    def load_data(self):
        def _fetch():
            inv_val = self.api_client.get_inventory_valuation()
            if self.valuation_only:
                return {}, inv_val
            sales_rep = self.api_client.get_sales_report(days=30)
            return sales_rep, inv_val

        run_in_background(
            _fetch,
            on_success=self._on_loaded,
            on_error=lambda err: (
                self.page_header.lbl_sub.configure(text=f"⚠ Report load failed: {err}", text_color=Theme.DANGER_TEXT)
                if hasattr(self, "page_header") else None
            ),
        )

    def _on_loaded(self, result):
        sales_rep, inv_val = result

        if self.valuation_only:
            self.card_rev.update_value(str(inv_val.get("total_batches", 0)))
            self.card_profit.update_value(str(inv_val.get("total_units", 0)))
        else:
            self.card_rev.update_value(f"₹{sales_rep.get('total_revenue', 0):,.2f}")
            self.card_profit.update_value(f"₹{sales_rep.get('total_profit', 0):,.2f}")

        cost_v = float(inv_val.get("total_cost_value", 0) or 0)
        retail_v = float(inv_val.get("total_retail_value", 0) or 0)
        margin_v = float(inv_val.get("potential_margin", retail_v - cost_v) or 0)

        self.card_inventory.update_value(f"₹{cost_v:,.2f}")
        self.card_retail.update_value(f"₹{retail_v:,.2f}")

        def _draw_val(fig, p):
            if cost_v <= 0 and retail_v <= 0:
                return False
            ax = fig.add_subplot(111)
            ax.set_facecolor(p["bg"])
            labels = ["Cost Basis", "Retail Value", "Est. Margin"]
            vals = [cost_v, retail_v, max(0.0, margin_v)]
            ax.bar(labels, vals, color=[p["navy"], p["teal"], p["blue"]], width=0.45)
            ax.tick_params(colors=p["muted"], labelsize=9)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("bottom", "left"):
                ax.spines[s].set_color(p["border"])
            return True

        self.chart_val.render(_draw_val, "No active stock batches to compute valuation.")

        if not self.valuation_only:
            daily_trend = sales_rep.get("daily_trend", [])

            def _draw_trend(fig, p):
                if not daily_trend:
                    return False
                ax = fig.add_subplot(111)
                ax.set_facecolor(p["bg"])
                dates = [d["date"][-5:] for d in daily_trend]
                amounts = [d["amount"] for d in daily_trend]
                ax.plot(dates, amounts, color=p["teal"], linewidth=2.2, marker="o", markersize=5)
                ax.fill_between(range(len(amounts)), amounts, color=p["teal"], alpha=0.14)
                ax.tick_params(colors=p["muted"], labelsize=8)
                for s in ("top", "right"):
                    ax.spines[s].set_visible(False)
                for s in ("bottom", "left"):
                    ax.spines[s].set_color(p["border"])
                return True

            self.chart_trend.render(_draw_trend, "No paid sales recorded in the trailing 30 days.")

    def _export_csv(self):
        if self.btn_export:
            self.btn_export.configure(state="disabled", text="Exporting...")

        def _do():
            return self.api_client.export_sales_csv(days=30)

        def _done(res):
            if self.btn_export:
                self.btn_export.configure(state="normal", text="Export Sales CSV")
            import tkinter.messagebox as msg
            msg.showinfo("Export Successful", f"Sales report exported to:\n{res.get('file_path')}")

        run_in_background(
            _do,
            on_success=_done,
            on_error=lambda _err: self.btn_export.configure(state="normal", text="Export Sales CSV") if self.btn_export else None
        )

    def _open_zreports_modal(self):
        from app.ui.components.data_table import DataTable
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title("Cashier Shift Z-Reports & Drawer Reconciliation")
        win.geometry("780x460")
        Theme.style_modal(win)
        win.grab_set()

        cols = [
            {"key": "report_number", "title": "Z-Report #", "weight": 2},
            {"key": "shift_date", "title": "Date", "weight": 1},
            {"key": "cashier_username", "title": "Cashier", "weight": 1},
            {"key": "expected_fmt", "title": "Expected", "weight": 1, "align": "e"},
            {"key": "counted_fmt", "title": "Counted", "weight": 1, "align": "e"},
            {"key": "var_fmt", "title": "Variance", "weight": 1, "align": "e"},
            {"key": "status", "title": "Status", "weight": 1, "badge": True},
        ]

        def _verify(r):
            try:
                self.api_client.verify_z_report(r["id"])
                _reload()
            except Exception:
                pass

        tbl = DataTable(win, columns=cols, actions=[{"icon": "Verify", "width": 66, "command": _verify}], page_size=10)
        tbl.pack(fill="both", expand=True, padx=16, pady=16)

        def _reload():
            rows = self.api_client.list_z_reports() or []
            tbl.set_data([
                {
                    **z,
                    "expected_fmt": f"₹{float(z.get('expected_closing_cash', 0)):,.2f}",
                    "counted_fmt": f"₹{float(z.get('actual_counted_cash', 0)):,.2f}",
                    "var_fmt": f"₹{float(z.get('cash_variance', 0)):+.2f}",
                }
                for z in rows
            ])

        _reload()
