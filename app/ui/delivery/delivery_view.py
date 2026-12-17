"""
Outbound Retail Patient Home Delivery Dashboard & Courier Operations Console.

Sections (instantly switchable via in-panel navigation OR Delivery Personnel sidebar):
- dashboard: Overview KPIs (Total, Pending, Assigned, Out for Delivery, Delivered, Failed/Cancelled) & Recent Queue
- all: Full searchable & filterable Delivery Operations Registry (Status, Courier, Date Range, Quick Actions)
- pending: Pending Dispatch Queue ('Packed')
- assigned: Assigned & Dispatched Orders
- out_for_delivery: Active Doorstep / Route Deliveries
- completed: Verified & Delivered Orders
- failed: Failed, Cancelled & Returned-to-Quarantine Orders
- personnel: Delivery Personnel Management & Live Workload Analytics (Owner / Admin / Staff)
- reports: Live Delivery Performance & COD Settlement Reports + CSV Export
- settings: Delivery Workflow SOPs, Cold-Chain 2-8°C Policy & OTP Configuration
"""
import csv
from datetime import date, datetime, timedelta
from tkinter import filedialog
from typing import Any, Dict, List, Optional
import customtkinter as ctk

from app.client.api_client import APIClient
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components import (
    ConfirmDialog,
    DataTable,
    DetailModal,
    MobileNumberEntry,
    PageHeader,
    ResponsiveGrid,
    SectionCard,
    StatCard,
    StatusBadge,
)
from app.services.delivery_service import ALLOWED_TRANSITIONS
from app.ui.theme import Theme


SECTION_TITLES = {
    "dashboard": ("Delivery Dashboard", "Live fulfillment metrics, dispatch queues & COD reconciliation"),
    "all": ("All Deliveries", "Complete outbound patient delivery ledger with date, status & courier filters"),
    "pending": ("Pending Deliveries", "Packed orders awaiting courier assignment & dispatch"),
    "assigned": ("Assigned Deliveries", "Orders assigned or dispatched to pharmacy couriers"),
    "out_for_delivery": ("Out for Delivery", "Active doorstep shipments awaiting 4-digit OTP confirmation"),
    "completed": ("Completed Deliveries", "OTP-verified customer handovers & settled COD deliveries"),
    "failed": ("Failed / Cancelled", "Failed attempts, cancelled orders & quarantined returns"),
    "personnel": ("Delivery Personnel", "Courier team roster, live workload metrics & account activation"),
    "reports": ("Delivery Reports", "Courier performance KPIs, fulfillment rate & COD settlement summary"),
    "settings": ("Delivery Settings", "Home-delivery workflow rules, OTP security & cold-chain SOPs"),
}


class DeliveryView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient, initial_section: str = "dashboard"):
        super().__init__(master, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.selected_delivery: Optional[Dict[str, Any]] = None
        self.selected_courier: Optional[Dict[str, Any]] = None
        self._all_deliveries: List[Dict[str, Any]] = []
        self.couriers_list: List[Dict[str, Any]] = []
        self._report_data: Dict[str, Any] = {}
        self.active_section: str = initial_section if initial_section in SECTION_TITLES else "dashboard"
        self._section_buttons: Dict[str, ctk.CTkButton] = {}
        self._kpi_grid: Optional[ResponsiveGrid] = None
        self._rep_kpi_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.set_section(self.active_section, refresh_table=False)
        self.load_data()

    def _is_courier(self) -> bool:
        role = str((self.api_client.current_user or {}).get("role") or "").lower()
        return role == "delivery_personnel"

    def _can_manage_couriers(self) -> bool:
        role = str((self.api_client.current_user or {}).get("role") or "").lower()
        return role in ("super_admin", "owner", "admin")

    def _build_ui(self):
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        title = "My Delivery Route & OTP Console" if self._is_courier() else "Outbound Patient Home Delivery"
        sub = "Track shipments, assign couriers, verify 4-digit customer OTPs & reconcile COD settlements"

        self.page_header = PageHeader(
            self,
            title=title,
            subtitle=sub,
            primary_text="✓ Verify OTP & Deliver",
            primary_command=self._open_otp_modal,
            on_refresh=self.load_data,
        )
        self.btn_add_courier: Optional[ctk.CTkButton] = None
        if not self._is_courier():
            self.page_header.add_secondary_button("+ New Delivery", self._open_create_delivery_modal, width=128)
            self.page_header.add_secondary_button("Assign / Reassign", self._open_assign_modal, width=132)
        if self._can_manage_couriers():
            self.btn_add_courier = self.page_header.add_secondary_button(
                "+ Add Delivery Person", self._open_add_courier_modal, width=156
            )
        self.page_header.add_secondary_button("Update Status", self._open_status_modal, width=116)
        self.page_header.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 6))

        # Section Quick-Nav Strip (instant switching without rebuilding any view)
        nav_strip = ctk.CTkFrame(
            self, fg_color=Theme.BG_CARD, corner_radius=8, border_width=1, border_color=Theme.BORDER
        )
        nav_strip.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
        nav_inner = ctk.CTkFrame(nav_strip, fg_color="transparent")
        nav_inner.pack(fill="x", padx=8, pady=6)

        sections_order = [
            ("dashboard", "Dashboard"),
            ("all", "All Deliveries"),
            ("pending", "Pending"),
            ("assigned", "Assigned"),
            ("out_for_delivery", "Out for Delivery"),
            ("completed", "Completed"),
            ("failed", "Failed / Cancelled"),
            ("personnel", "Personnel"),
            ("reports", "Reports"),
            ("settings", "Settings"),
        ]
        for key, lbl in sections_order:
            if self._is_courier() and key in ("pending", "personnel"):
                continue
            btn = ctk.CTkButton(
                nav_inner,
                text=lbl,
                height=28,
                width=0,
                corner_radius=6,
                fg_color="transparent",
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.TEXT_MUTED,
                font=accessibility_manager.get_font(11, weight="bold"),
                command=lambda k=key: self.set_section(k),
            )
            btn.pack(side="left", padx=2, ipadx=8)
            self._section_buttons[key] = btn

        # 6-Card Overview KPI Row
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=2, column=0, sticky="ew", padx=15, pady=(0, 8))

        self.card_total = StatCard(self.kpi_frame, title="Total Deliveries", value="0", subtitle="All delivery orders", icon_name="truck", variant="navy")
        self.card_pending = StatCard(self.kpi_frame, title="Pending Dispatch", value="0", subtitle="Packed / awaiting courier", icon_name="package", variant="warning")
        self.card_assigned = StatCard(self.kpi_frame, title="Assigned", value="0", subtitle="Assigned & dispatched", icon_name="clipboard", variant="info")
        self.card_out = StatCard(self.kpi_frame, title="Out for Delivery", value="0", subtitle="En route to patient", icon_name="truck", variant="primary")
        self.card_delivered = StatCard(self.kpi_frame, title="Delivered", value="0", subtitle="OTP-verified handovers", icon_name="shield", variant="success")
        self.card_failed = StatCard(self.kpi_frame, title="Failed / Cancelled", value="0", subtitle="Requires follow-up / return", icon_name="alert", variant="danger")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_total, self.card_pending, self.card_assigned, self.card_out, self.card_delivered, self.card_failed],
            max_cols=6,
        )

        # Stacked Page Area (3 lightweight sub-containers swapped cleanly via grid/grid_remove)
        self.content_stack = ctk.CTkFrame(self, fg_color="transparent")
        self.content_stack.grid(row=3, column=0, sticky="nsew", padx=20, pady=(0, 14))
        self.content_stack.grid_rowconfigure(0, weight=1)
        self.content_stack.grid_columnconfigure(0, weight=1)

        self._build_deliveries_pane()
        self._build_personnel_pane()
        self._build_reports_pane()
        self._build_settings_pane()

    def _build_deliveries_pane(self):
        self.pane_deliveries = ctk.CTkFrame(
            self.content_stack, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER
        )
        self.pane_deliveries.grid_rowconfigure(1, weight=1)
        self.pane_deliveries.grid_columnconfigure(0, weight=1)

        # Clean Filter Toolbar (Status + Date Preset + Courier + Cold-Chain + Operational Buttons)
        bar = ctk.CTkFrame(self.pane_deliveries, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))

        ctk.CTkLabel(bar, text="Status:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.cmb_status = ctk.CTkComboBox(
            bar,
            values=["All", "Pending", "Assigned", "Dispatched", "Out for Delivery", "Delivered", "Failed", "Cancelled", "Returned"],
            width=142,
            height=30,
            **Theme.combobox_style(),
            command=lambda _v: self._apply_local_filters(),
        )
        self.cmb_status.set("All")
        self.cmb_status.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(bar, text="Date:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED).pack(side="left", padx=(0, 4))
        self.cmb_date = ctk.CTkComboBox(
            bar,
            values=["All Dates", "Today", "Last 7 Days", "This Month"],
            width=118,
            height=30,
            **Theme.combobox_style(),
            command=lambda _v: self._apply_local_filters(),
        )
        self.cmb_date.set("All Dates")
        self.cmb_date.pack(side="left", padx=(0, 10))

        if not self._is_courier():
            ctk.CTkLabel(bar, text="Courier:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED).pack(side="left", padx=(0, 4))
            self.cmb_courier_filter = ctk.CTkComboBox(
                bar,
                values=["All Couriers"],
                width=165,
                height=30,
                **Theme.combobox_style(),
                command=lambda _v: self._apply_local_filters(),
            )
            self.cmb_courier_filter.set("All Couriers")
            self.cmb_courier_filter.pack(side="left", padx=(0, 8))

            ctk.CTkButton(
                bar, text="Reset", height=30, width=64,
                fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT, font=accessibility_manager.get_font(11, weight="bold"),
                command=self._reset_filters,
            ).pack(side="left", padx=(0, 8))

            ctk.CTkButton(
                bar, text="Reconcile COD", height=30, width=114,
                fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT, font=accessibility_manager.get_font(11, weight="bold"),
                command=self._reconcile_cod_selected,
            ).pack(side="right", padx=3)
            ctk.CTkButton(
                bar, text="Reset OTP", height=30, width=88,
                fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT, font=accessibility_manager.get_font(11, weight="bold"),
                command=self._regenerate_otp_selected,
            ).pack(side="right", padx=3)
        else:
            ctk.CTkButton(
                bar, text="Reset", height=30, width=64,
                fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT, font=accessibility_manager.get_font(11, weight="bold"),
                command=self._reset_filters,
            ).pack(side="left", padx=(0, 8))

        cols = [
            {"key": "tracking_number", "title": "Delivery ID", "weight": 2, "align": "w"},
            {"key": "invoice_number", "title": "Bill Ref", "weight": 2, "align": "w"},
            {"key": "recipient_name", "title": "Patient", "weight": 2, "align": "w"},
            {"key": "contact_phone", "title": "Mobile", "weight": 1, "align": "center"},
            {"key": "items_summary", "title": "Order Items", "weight": 2, "align": "w"},
            {"key": "short_address", "title": "Address", "weight": 2, "align": "w"},
            {"key": "amount_label", "title": "Amount", "weight": 1, "align": "e"},
            {"key": "courier_name", "title": "Courier", "weight": 2, "align": "w"},
            {"key": "created_at", "title": "Date / Time", "weight": 2, "align": "center"},
            {"key": "payment_label", "title": "Payment", "weight": 1, "align": "center"},
            {"key": "otp_status", "title": "OTP", "weight": 1, "align": "center", "badge": True},
            {"key": "status", "title": "Status", "weight": 2, "align": "center", "badge": True},
        ]
        actions = [
            {"icon": "Details", "width": 58, "command": lambda r: self._open_detail_modal(r)},
            {"icon": "Status", "width": 54, "command": lambda r: self._open_status_modal(r)},
            {
                "icon": "OTP", "width": 44,
                "fg_color": Theme.PRIMARY, "hover_color": Theme.PRIMARY_HOVER, "text_color": "#FFFFFF",
                "visible_fn": lambda r: r.get("status") not in ("Delivered", "Returned", "Cancelled"),
                "command": lambda r: self._open_otp_modal(r),
            },
        ]
        if not self._is_courier():
            actions.extend([
                {
                    "icon": "Edit", "width": 46,
                    "visible_fn": lambda r: r.get("status") not in ("Delivered", "Returned"),
                    "command": lambda r: self._open_edit_delivery_modal(r),
                },
                {
                    "icon": "Assign", "width": 56,
                    "visible_fn": lambda r: r.get("status") not in ("Delivered", "Returned"),
                    "command": lambda r: self._open_assign_modal(r),
                },
            ])

        self.tbl = DataTable(
            self.pane_deliveries,
            columns=cols,
            actions=actions,
            on_row_select=self._on_select,
            show_search=True,
            search_placeholder="Search Delivery ID, Bill Ref, Patient Name, Mobile, Address...",
            search_keys=[
                "tracking_number", "invoice_number", "recipient_name",
                "contact_phone", "delivery_address", "courier_name", "courier_username", "status",
            ],
            empty_title="No Matching Deliveries",
            empty_desc="No delivery records match the current queue or filter criteria.",
        )
        self.tbl.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

    def _build_personnel_pane(self):
        self.pane_personnel = ctk.CTkFrame(
            self.content_stack, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER
        )
        self.pane_personnel.grid_rowconfigure(1, weight=1)
        self.pane_personnel.grid_columnconfigure(0, weight=1)

        pbar = ctk.CTkFrame(self.pane_personnel, fg_color="transparent")
        pbar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        ctk.CTkLabel(
            pbar,
            text="Delivery Personnel & Workload Allocation",
            font=accessibility_manager.get_font(14, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(side="left")

        if self._can_manage_couriers():
            ctk.CTkButton(
                pbar, text="+ Add Delivery Person", height=30,
                fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, text_color="#FFFFFF",
                font=accessibility_manager.get_font(11, weight="bold"),
                command=self._open_add_courier_modal,
            ).pack(side="right", padx=4)

        p_cols = [
            {"key": "full_name", "title": "Courier Name", "weight": 2, "align": "w"},
            {"key": "username", "title": "Username", "weight": 1, "align": "w"},
            {"key": "phone", "title": "Mobile", "weight": 1, "align": "center"},
            {"key": "assigned_count", "title": "Assigned", "weight": 1, "align": "center"},
            {"key": "out_for_delivery_count", "title": "On Route", "weight": 1, "align": "center"},
            {"key": "delivered_count", "title": "Delivered", "weight": 1, "align": "center"},
            {"key": "failed_count", "title": "Failed", "weight": 1, "align": "center"},
            {"key": "rate_label", "title": "Success %", "weight": 1, "align": "center"},
            {"key": "active_label", "title": "Account", "weight": 1, "align": "center", "badge": True},
        ]
        p_actions = [
            {"icon": "Deliveries", "width": 72, "command": self._filter_deliveries_by_courier},
        ]
        if self._can_manage_couriers():
            p_actions.extend([
                {"icon": "Edit", "width": 48, "command": self._edit_courier_modal},
                {"icon": "Enable/Disable", "width": 98, "fg_color": Theme.WARNING_BG, "text_color": Theme.WARNING_TEXT, "command": self._toggle_courier_active},
                {"icon": "Delete", "width": 58, "fg_color": Theme.DANGER_BG, "hover_color": "#FCA5A5", "text_color": Theme.DANGER_TEXT, "command": self._delete_courier_modal},
            ])
        self.tbl_personnel = DataTable(
            self.pane_personnel,
            columns=p_cols,
            actions=p_actions,
            show_search=True,
            search_placeholder="Search courier name, username, or mobile...",
            empty_title="No Delivery Personnel Registered",
            empty_desc="Click '+ Add Delivery Person' to register a courier for your pharmacy.",
        )
        self.tbl_personnel.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

    def _build_reports_pane(self):
        self.pane_reports = ctk.CTkFrame(self.content_stack, fg_color="transparent")
        self.pane_reports.grid_rowconfigure(2, weight=1)
        self.pane_reports.grid_columnconfigure(0, weight=1)

        rbar = ctk.CTkFrame(
            self.pane_reports, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER
        )
        rbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        rbar_in = ctk.CTkFrame(rbar, fg_color="transparent")
        rbar_in.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(
            rbar_in,
            text="Delivery SLA, Fulfillment & COD Financial Reconciliation Report",
            font=accessibility_manager.get_font(14, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(side="left")
        ctk.CTkButton(
            rbar_in,
            text="⬇ Export CSV Report",
            height=30,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._export_delivery_csv,
        ).pack(side="right")

        rk_frame = ctk.CTkFrame(self.pane_reports, fg_color="transparent")
        rk_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        self.rcard_rate = StatCard(rk_frame, title="Fulfillment Success Rate", value="0.0%", subtitle="Delivered vs closed attempts", icon_name="shield", variant="success")
        self.rcard_cod_col = StatCard(rk_frame, title="COD Cash Collected", value="₹0.00", subtitle="Verified at customer doorstep", icon_name="dollar", variant="primary")
        self.rcard_cod_pend = StatCard(rk_frame, title="Pending COD Recon", value="₹0.00", subtitle="Awaiting cashier settlement", icon_name="alert", variant="warning")
        self.rcard_cold = StatCard(rk_frame, title="Cold-Chain Shipments", value="0", subtitle="2–8°C temperature-checked", icon_name="package", variant="info")

        self._rep_kpi_grid = ResponsiveGrid(
            rk_frame, [self.rcard_rate, self.rcard_cod_col, self.rcard_cod_pend, self.rcard_cold], max_cols=4
        )

        rep_card = ctk.CTkFrame(
            self.pane_reports, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER
        )
        rep_card.grid(row=2, column=0, sticky="nsew")
        rep_card.grid_rowconfigure(0, weight=1)
        rep_card.grid_columnconfigure(0, weight=1)

        self.tbl_report_couriers = DataTable(
            rep_card,
            columns=[
                {"key": "full_name", "title": "Courier", "weight": 2, "align": "w"},
                {"key": "phone", "title": "Phone", "weight": 1, "align": "center"},
                {"key": "total_deliveries", "title": "Total Assigned", "weight": 1, "align": "center"},
                {"key": "delivered_count", "title": "Delivered", "weight": 1, "align": "center"},
                {"key": "failed_count", "title": "Failed / Ret", "weight": 1, "align": "center"},
                {"key": "rate_label", "title": "Success Rate", "weight": 1, "align": "center"},
                {"key": "active_label", "title": "Status", "weight": 1, "align": "center", "badge": True},
            ],
            show_search=False,
            empty_title="No Courier Performance Data",
            empty_desc="Courier KPIs appear once deliveries are assigned and processed.",
        )
        self.tbl_report_couriers.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

    def _build_settings_pane(self):
        self.pane_settings = ctk.CTkScrollableFrame(
            self.content_stack, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER
        )
        sec_sop = SectionCard(
            self.pane_settings,
            title="Home Delivery Quality Standards & Operational Policies",
            subtitle="Verified safeguards enforced across API routes and courier handover",
        )
        sec_sop.pack(fill="x", padx=14, pady=(14, 10))

        policies = [
            ("4-Digit Customer Handover OTP", "Generated via CSPRNG & PBKDF2-hashed (24h expiry, 5-attempt lockout).", "Verified"),
            ("Cold-Chain 2–8°C Verification", "Auto-detected on refrigerated items; dispatch & doorstep confirmation mandatory.", "Active"),
            ("COD Settlement Reconciliation", "Collected cash automatically updates invoice paid balance & requires cashier recon.", "Active"),
            ("Undelivered Quarantine Gate", "Returned medicines route strictly into SalesReturn Quarantine for pharmacist QA.", "Verified"),
            ("Delivery Workflow Stages", "Pending (Packed) -> Assigned -> Dispatched -> Out for Delivery -> Delivered / Failed / Cancelled / Returned.", "Active"),
        ]
        for title, desc, badge_txt in policies:
            r = ctk.CTkFrame(sec_sop.body, fg_color=Theme.BG_MUTED, corner_radius=6)
            r.pack(fill="x", pady=4)
            StatusBadge(r, text=badge_txt, variant="success" if badge_txt == "Verified" else "info", width=84).pack(side="left", padx=10, pady=8)
            col = ctk.CTkFrame(r, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True, padx=4, pady=6)
            ctk.CTkLabel(col, text=title, font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
            ctk.CTkLabel(col, text=desc, font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(anchor="w")

        sec_pref = SectionCard(
            self.pane_settings,
            title="Display & Accessibility Quick Preferences",
            subtitle="Changes apply instantly across the entire desktop workspace",
        )
        sec_pref.pack(fill="x", padx=14, pady=(0, 14))
        row_btn = ctk.CTkFrame(sec_pref.body, fg_color="transparent")
        row_btn.pack(fill="x", pady=6)
        ctk.CTkButton(
            row_btn,
            text="Switch Light / Dark Mode",
            height=34,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            font=accessibility_manager.get_font(12, weight="bold"),
            command=accessibility_manager.toggle_mode,
        ).pack(side="left", padx=(0, 10))

    def set_section(self, section_key: str, refresh_table: bool = True):
        key = section_key if section_key in SECTION_TITLES else "dashboard"
        if self._is_courier() and key in ("pending", "personnel"):
            key = "dashboard"
        self.active_section = key

        # Update sub-nav active pill state immediately
        accent = accessibility_manager.get_accent_color()
        for k, btn in self._section_buttons.items():
            if k == key:
                btn.configure(
                    fg_color=accent,
                    hover_color=Theme.PRIMARY_HOVER,
                    text_color="#FFFFFF" if accent != "#FACC15" else "#000000",
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=Theme.SECONDARY_HOVER,
                    text_color=Theme.TEXT_MUTED,
                )

        title, sub = SECTION_TITLES[key]
        self.page_header.lbl_title.configure(text=title if not self._is_courier() else f"Courier — {title}")
        self.page_header.lbl_sub.configure(text=sub, text_color=Theme.TEXT_MUTED)

        # Toggle KPI strip visibility cleanly
        if key in ("dashboard", "all", "pending", "assigned", "out_for_delivery", "completed", "failed"):
            self.kpi_frame.grid(row=2, column=0, sticky="ew", padx=15, pady=(0, 8))
        else:
            self.kpi_frame.grid_remove()

        # Swap visible content pane without destroying children
        for pane in (self.pane_deliveries, self.pane_personnel, self.pane_reports, self.pane_settings):
            pane.grid_remove()

        if key == "personnel":
            self.pane_personnel.grid(row=0, column=0, sticky="nsew")
        elif key == "reports":
            self.pane_reports.grid(row=0, column=0, sticky="nsew")
        elif key == "settings":
            self.pane_settings.grid(row=0, column=0, sticky="nsew")
        else:
            self.pane_deliveries.grid(row=0, column=0, sticky="nsew")
            preset_map = {
                "dashboard": "All",
                "all": "All",
                "pending": "Pending",
                "assigned": "Assigned",
                "out_for_delivery": "Out for Delivery",
                "completed": "Delivered",
                "failed": "Failed / Cancelled",
            }
            target_status = preset_map.get(key, "All")
            if hasattr(self, "cmb_status") and key in preset_map:
                if target_status not in self.cmb_status.cget("values") and target_status == "Failed / Cancelled":
                    self.cmb_status.configure(
                        values=["All", "Pending", "Assigned", "Dispatched", "Out for Delivery", "Delivered", "Failed / Cancelled", "Failed", "Cancelled", "Returned"]
                    )
                self.cmb_status.set(target_status)
            if refresh_table:
                self._apply_local_filters()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)
        if self._rep_kpi_grid:
            self._rep_kpi_grid.update_for_width(width)

    def _on_select(self, row: Dict[str, Any]):
        self.selected_delivery = row

    def load_data(self):
        def _fetch():
            is_c = self._is_courier()
            deliveries = self.api_client.list_deliveries()
            couriers = [] if is_c else self.api_client.list_delivery_couriers(include_inactive=True)
            report = self.api_client.get_delivery_report()
            return {"rows": deliveries, "couriers": couriers, "report": report}

        run_in_background(_fetch, on_success=self._on_loaded, on_error=self._on_error, widget=self)

    def _on_error(self, exc: Exception):
        self.page_header.lbl_sub.configure(
            text=f"⚠ Delivery sync error: {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT
        )

    def _on_loaded(self, payload: Dict[str, Any]):
        rows = payload.get("rows") or []
        self._all_deliveries = rows
        self.couriers_list = payload.get("couriers") or []
        self._report_data = payload.get("report") or {}

        # 1. Overview KPIs directly from live DB rows
        total = len(rows)
        pending_cnt = sum(1 for r in rows if r.get("status") == "Packed")
        assigned_cnt = sum(1 for r in rows if r.get("status") in ("Assigned", "Dispatched"))
        out_cnt = sum(1 for r in rows if r.get("status") == "Out for Delivery")
        delivered_cnt = sum(1 for r in rows if r.get("status") == "Delivered")
        failed_cnt = sum(1 for r in rows if r.get("status") in ("Failed", "Cancelled", "Returned"))

        self.card_total.update_value(str(total))
        self.card_pending.update_value(str(pending_cnt))
        self.card_assigned.update_value(str(assigned_cnt))
        self.card_out.update_value(str(out_cnt))
        self.card_delivered.update_value(str(delivered_cnt))
        self.card_failed.update_value(str(failed_cnt))

        # 2. Courier dropdown choices
        if hasattr(self, "cmb_courier_filter"):
            c_vals = ["All Couriers", "Unassigned"] + [f"{c['full_name']} ({c['username']})" for c in self.couriers_list]
            self.cmb_courier_filter.configure(values=c_vals)
            if self.cmb_courier_filter.get() not in c_vals:
                self.cmb_courier_filter.set("All Couriers")

        # 3. Personnel workload table
        p_rows = []
        for c in self.couriers_list:
            term = int(c.get("delivered_count", 0)) + int(c.get("failed_count", 0))
            rate = f"{round((c.get('delivered_count', 0) / term) * 100.0, 1)}%" if term > 0 else "—"
            p_rows.append({
                **c,
                "phone": c.get("phone") or "—",
                "rate_label": rate,
                "active_label": "Active" if c.get("is_active", True) else "Disabled",
            })
        self.tbl_personnel.set_data(p_rows)

        # 4. Reports metrics & courier leaderboard
        rep = self._report_data
        self.rcard_rate.update_value(f"{float(rep.get('fulfillment_rate_pct', 0.0)):.1f}%")
        self.rcard_cod_col.update_value(f"₹{float(rep.get('cod_collected_total', 0.0)):,.2f}")
        self.rcard_cod_pend.update_value(f"₹{float(rep.get('cod_pending_recon', 0.0)):,.2f}")
        self.rcard_cold.update_value(str(rep.get("cold_chain_count", 0)))

        rep_couriers = []
        for c in (rep.get("courier_performance") or p_rows):
            rep_couriers.append({
                **c,
                "phone": c.get("phone") or "—",
                "rate_label": f"{float(c.get('success_rate_pct', 0.0)):.1f}%" if "success_rate_pct" in c else c.get("rate_label", "—"),
                "active_label": "Active" if c.get("is_active", True) else "Disabled",
            })
        self.tbl_report_couriers.set_data(rep_couriers)

        self._apply_local_filters()

    def _apply_local_filters(self):
        status_f = self.cmb_status.get() if hasattr(self, "cmb_status") else "All"
        date_f = self.cmb_date.get() if hasattr(self, "cmb_date") else "All Dates"
        courier_f = self.cmb_courier_filter.get() if hasattr(self, "cmb_courier_filter") else "All Couriers"

        today_str = date.today().isoformat()
        week_start = (date.today() - timedelta(days=7)).isoformat()
        month_prefix = date.today().strftime("%Y-%m")

        filtered = []
        for r in self._all_deliveries:
            st = r.get("status", "")
            if status_f == "Pending" and st != "Packed":
                continue
            elif status_f == "Failed / Cancelled" and st not in ("Failed", "Cancelled", "Returned"):
                continue
            elif status_f not in ("All", "Pending", "Failed / Cancelled") and st != status_f:
                continue

            dlv_date = r.get("delivery_date") or str(r.get("created_at") or "")[:10]
            if date_f == "Today" and dlv_date != today_str:
                continue
            elif date_f == "Last 7 Days" and dlv_date < week_start:
                continue
            elif date_f == "This Month" and not dlv_date.startswith(month_prefix):
                continue

            if courier_f == "Unassigned" and r.get("courier_id"):
                continue
            elif courier_f not in ("All Couriers", "Unassigned"):
                c_label = f"{r.get('courier_name', '')} ({r.get('courier_username', '')})"
                if c_label != courier_f:
                    continue

            addr = str(r.get("delivery_address") or "")
            short_addr = addr if len(addr) <= 28 else f"{addr[:26]}…"
            amt = float(r.get("order_amount") or 0)
            pmode = r.get("payment_mode", "Prepaid")
            pstat = r.get("payment_status", "Paid" if pmode == "Prepaid" else "Pending")
            filtered.append({
                **r,
                "short_address": short_addr,
                "amount_label": f"₹{amt:,.2f}",
                "payment_label": f"{pmode} ({pstat})",
            })

        self.tbl.set_data(filtered)
        if self.selected_delivery:
            sel_id = self.selected_delivery.get("id")
            self.selected_delivery = next((x for x in filtered if x.get("id") == sel_id), None)

    def _reset_filters(self):
        if hasattr(self, "cmb_status"):
            self.cmb_status.set("All")
        if hasattr(self, "cmb_date"):
            self.cmb_date.set("All Dates")
        if hasattr(self, "cmb_courier_filter"):
            self.cmb_courier_filter.set("All Couriers")
        if hasattr(self, "tbl") and hasattr(self.tbl, "search_bar"):
            self.tbl.search_bar.entry.delete(0, "end")
            self.tbl._search_text = ""
        self._apply_local_filters()

    def _filter_deliveries_by_courier(self, courier_row: Dict[str, Any]):
        self.set_section("all", refresh_table=False)
        if hasattr(self, "cmb_courier_filter"):
            target = f"{courier_row['full_name']} ({courier_row['username']})"
            if target in self.cmb_courier_filter.cget("values"):
                self.cmb_courier_filter.set(target)
        if hasattr(self, "cmb_status"):
            self.cmb_status.set("All")
        self._apply_local_filters()

    def _open_detail_modal(self, row: Optional[Dict[str, Any]] = None):
        r = row or self.selected_delivery
        if not r:
            return
        timeline_lines = [
            f"{ev.get('timestamp', '')} • {ev.get('status', '')} ({ev.get('actor', '')}): {ev.get('notes', '')}"
            for ev in (r.get("events") or [])
        ]
        items_lines = [
            f"• {it.get('medicine_name', 'Medicine')} (Lot {it.get('batch_number', '—')})  ×  {it.get('quantity', 0)}  @  ₹{float(it.get('unit_price', 0)):,.2f}  =  ₹{float(it.get('subtotal', 0)):,.2f}"
            for it in (r.get("order_items") or [])
        ]
        bill_breakdown = (
            f"Subtotal ₹{float(r.get('subtotal', 0)):,.2f}  |  "
            f"Disc ({float(r.get('discount_percent', 0)):.1f}%): -₹{float(r.get('discount_amount', 0)):,.2f}  |  "
            f"Tax ({float(r.get('tax_percent', 0)):.1f}%): +₹{float(r.get('tax_amount', 0)):,.2f}  |  "
            f"Total: ₹{float(r.get('order_amount', 0)):,.2f}  |  "
            f"Paid: ₹{float(r.get('amount_paid', 0)):,.2f}  |  Due: ₹{float(r.get('balance_due', 0)):,.2f}"
        )
        DetailModal(
            self.winfo_toplevel(),
            title=f"Delivery {r.get('tracking_number', '')}",
            subtitle=f"Bill Ref: {r.get('invoice_number', '—')} • Status: {r.get('status', '')}",
            data_dict={
                "Delivery ID": r.get("tracking_number") or "—",
                "Invoice / Bill Ref": f"{r.get('invoice_number') or '—'} ({r.get('invoice_date') or '—'})",
                "Order Items": "\n".join(items_lines) if items_lines else "No line items attached.",
                "Bill Breakdown": bill_breakdown,
                "Payment Mode / Status": f"{r.get('payment_mode', 'Prepaid')} ({r.get('payment_status', '—')})",
                "COD Due / Collected": f"₹{float(r.get('cod_amount', 0)):.2f} / ₹{float(r.get('cod_collected_amount', 0)):.2f} ({'Reconciled' if r.get('cod_reconciled') else 'Pending Recon'})",
                "Customer / Patient": r.get("recipient_name") or "—",
                "Contact Mobile": r.get("contact_phone") or "—",
                "Delivery Address": r.get("delivery_address") or "—",
                "Assigned Courier": f"{r.get('courier_name', 'Unassigned')} {('(' + r.get('courier_phone') + ')') if r.get('courier_phone') else ''}".strip(),
                "Cold-Chain 2–8°C": "Required" if r.get("requires_cold_chain") else "Ambient",
                "OTP Verification Status": (
                    f"{r.get('otp_status', 'Pending')}  •  "
                    f"Channel: {r.get('otp_channel', 'Patient Portal')}  •  "
                    f"Attempts: {r.get('otp_attempts', 0)}/5"
                    + (f"  •  Verified At: {r.get('otp_verified_at')}" if r.get("otp_verified_at") else f"  •  Expires: {r.get('otp_expires_at') or '—'}")
                ),
                "OTP Verification History": "\n".join(
                    f"{h.get('timestamp', '')} • {h.get('actor', '')}: {h.get('notes', '')}"
                    for h in (r.get("otp_verification_history") or [])
                ) or "No OTP events yet.",
                "Created / Dispatched": f"{r.get('created_at', '—')} / {r.get('dispatched_at') or '—'}",
                "Delivered To / Proof": f"{r.get('delivered_to_name') or '—'} • {r.get('proof_of_delivery_notes') or '—'}",
                "Failure / Cancel Reason": r.get("failure_reason") or "None",
                "Timeline": "\n".join(timeline_lines) if timeline_lines else "No events recorded.",
            },
        )

    def _open_create_delivery_modal(self):
        active_couriers = [c for c in self.couriers_list if c.get("is_active", True)]
        CreateDeliveryModal(
            self.winfo_toplevel(),
            self.api_client,
            couriers=active_couriers,
            on_done=self._on_delivery_created,
        )

    def _on_delivery_created(self, created: Optional[Dict[str, Any]] = None):
        if isinstance(created, dict):
            chan = created.get("otp_channel") or "Patient Portal (In-App)"
            self.page_header.lbl_sub.configure(
                text=f"✓ Delivery {created.get('tracking_number', '')} scheduled. Patient verification OTP dispatched via {chan}.",
                text_color=Theme.SUCCESS_TEXT,
            )
        self.load_data()

    def _open_edit_delivery_modal(self, row: Optional[Dict[str, Any]] = None):
        target = row or self.selected_delivery
        if not target:
            self.page_header.lbl_sub.configure(text="Select a delivery row first to edit details.", text_color=Theme.DANGER_TEXT)
            return
        EditDeliveryModal(self.winfo_toplevel(), self.api_client, target, on_done=self.load_data)

    def _open_add_courier_modal(self):
        from app.ui.users.users_view import UserModal
        UserModal(
            self.winfo_toplevel(),
            self.api_client,
            on_success=self._on_courier_created,
            default_role="delivery_personnel",
        )

    def _edit_courier_modal(self, courier_row: Dict[str, Any]):
        from app.ui.users.users_view import UserModal
        UserModal(
            self.winfo_toplevel(),
            self.api_client,
            user_row={**courier_row, "role": "delivery_personnel"},
            on_success=lambda _u: self.load_data(),
        )

    def _toggle_courier_active(self, courier_row: Dict[str, Any]):
        is_act = bool(courier_row.get("is_active", True))
        verb = "Disable" if is_act else "Enable"
        ConfirmDialog(
            self.winfo_toplevel(),
            title=f"{verb} Delivery Person",
            message=f"{verb} courier account '{courier_row.get('full_name')}' ({courier_row.get('username')})?",
            confirm_text=verb,
            is_destructive=is_act,
            on_confirm=lambda: run_in_background(
                lambda: self.api_client.toggle_user_active(courier_row["id"]),
                on_success=lambda _res: self.load_data(),
                on_error=self._on_error,
                widget=self,
            ),
        )

    def _delete_courier_modal(self, courier_row: Dict[str, Any]):
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Delete Delivery Person",
            message=(
                f"Permanently delete courier '{courier_row.get('full_name')}' ({courier_row.get('username')})?\n"
                "Note: Couriers with delivery history cannot be deleted and must be disabled instead."
            ),
            confirm_text="Delete Courier",
            is_destructive=True,
            on_confirm=lambda: run_in_background(
                lambda: self.api_client.delete_user(courier_row["id"]),
                on_success=lambda _res: (
                    self.page_header.lbl_sub.configure(
                        text=f"✓ Courier '{courier_row.get('full_name')}' deleted cleanly.",
                        text_color=Theme.SUCCESS_TEXT,
                    ),
                    self.load_data(),
                ),
                on_error=self._on_error,
                widget=self,
            ),
        )

    def _on_courier_created(self, saved_user: Dict[str, Any]):
        self.page_header.lbl_sub.configure(
            text=f"✓ Delivery person '{saved_user.get('full_name') or saved_user.get('username')}' added and ready for dispatch.",
            text_color=Theme.SUCCESS_TEXT,
        )
        self.load_data()

    def _open_assign_modal(self, row: Optional[Dict[str, Any]] = None):
        target = row or self.selected_delivery
        if not target:
            self.page_header.lbl_sub.configure(text="Select a delivery row first to assign or reassign a courier.", text_color=Theme.DANGER_TEXT)
            return
        active_couriers = [c for c in self.couriers_list if c.get("is_active", True)]
        AssignCourierModal(
            self.winfo_toplevel(),
            self.api_client,
            target,
            active_couriers,
            on_done=self.load_data,
            on_add_courier=self._open_add_courier_modal if self._can_manage_couriers() else None,
        )

    def _open_status_modal(self, row: Optional[Dict[str, Any]] = None):
        target = row or self.selected_delivery
        if not target:
            self.page_header.lbl_sub.configure(text="Select a delivery row first to update workflow status.", text_color=Theme.DANGER_TEXT)
            return
        DeliveryStatusModal(self.winfo_toplevel(), self.api_client, target, on_done=self.load_data)

    def _open_otp_modal(self, row: Optional[Dict[str, Any]] = None):
        target = row or self.selected_delivery
        if not target:
            self.page_header.lbl_sub.configure(text="Select an order first to verify 4-digit customer OTP.", text_color=Theme.DANGER_TEXT)
            return
        VerifyOtpModal(self.winfo_toplevel(), self.api_client, target, on_done=self.load_data)

    def _regenerate_otp_selected(self):
        if not self.selected_delivery:
            self.page_header.lbl_sub.configure(text="Select a delivery row first to regenerate customer OTP.", text_color=Theme.DANGER_TEXT)
            return
        dlv = self.selected_delivery
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Regenerate Customer OTP",
            message=f"Issue a fresh 4-digit delivery OTP for {dlv.get('tracking_number')} ({dlv.get('recipient_name')})?",
            confirm_text="Generate New OTP",
            on_confirm=lambda: self._do_regenerate_otp(dlv["id"]),
        )

    def _do_regenerate_otp(self, dlv_id: str):
        self.page_header.lbl_sub.configure(text="Issuing fresh 4-digit OTP...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: self.api_client.regenerate_delivery_otp(dlv_id),
            on_success=lambda res: (
                self.page_header.lbl_sub.configure(
                    text=f"✓ Fresh OTP generated for {res.get('tracking_number')} & dispatched via {res.get('otp_channel', 'Patient Portal')}.",
                    text_color=Theme.SUCCESS_TEXT,
                ),
                self.load_data(),
            ),
            on_error=self._on_error,
            widget=self,
        )

    def _reconcile_cod_selected(self):
        if not self.selected_delivery:
            self.page_header.lbl_sub.configure(text="Select a delivered COD order first to reconcile cash.", text_color=Theme.DANGER_TEXT)
            return
        dlv = self.selected_delivery
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Confirm COD Cash Reconciliation",
            message=f"Reconcile COD ₹{float(dlv.get('cod_collected_amount') or dlv.get('cod_amount') or 0):,.2f} for {dlv.get('tracking_number')}?",
            confirm_text="Reconcile COD",
            on_confirm=lambda: self._do_reconcile_cod(dlv["id"]),
        )

    def _do_reconcile_cod(self, dlv_id: str):
        self.page_header.lbl_sub.configure(text="Reconciling COD settlement...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: self.api_client.reconcile_delivery_cod(dlv_id),
            on_success=lambda _res: (
                self.page_header.lbl_sub.configure(text="✓ COD settlement reconciled cleanly.", text_color=Theme.SUCCESS_TEXT),
                self.load_data(),
            ),
            on_error=self._on_error,
            widget=self,
        )

    def _export_delivery_csv(self):
        if not self._all_deliveries:
            self.page_header.lbl_sub.configure(text="No delivery records to export yet.", text_color=Theme.WARNING_TEXT)
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"delivery_report_{datetime.now().strftime('%Y%m%d')}.csv",
        )
        if not path:
            return
        fields = [
            "tracking_number", "invoice_number", "recipient_name", "contact_phone", "delivery_address",
            "order_amount", "payment_mode", "payment_status", "cod_amount", "cod_collected_amount",
            "cod_reconciled", "courier_name", "status", "requires_cold_chain", "created_at", "delivered_at",
        ]
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for r in self._all_deliveries:
                writer.writerow({k: r.get(k, "") for k in fields})
        self.page_header.lbl_sub.configure(text=f"✓ Exported {len(self._all_deliveries)} delivery records to CSV.", text_color=Theme.SUCCESS_TEXT)


def _invoke_cb(cb, res=None):
    if not cb:
        return
    try:
        cb(res)
    except TypeError:
        cb()


class CreateDeliveryModal(ctk.CTkToplevel):
    """
    Structured 5-section Outbound Patient Delivery Scheduler:
    1. Selected Bill
    2. Customer Details (auto-fetched; manual overrides shown only when needed)
    3. Order Items (live product, batch, qty, rate & subtotal list from invoice)
    4. Payment Summary (subtotal, discount, tax, final total, paid, balance/COD)
    5. Delivery Information (address if missing/overridden, payment mode sync, courier, notes)
    """

    def __init__(
        self,
        parent,
        api_client: APIClient,
        couriers: Optional[List[Dict[str, Any]]] = None,
        on_done=None,
        preset_sale_id: str = "",
        sale_dict: Optional[Dict[str, Any]] = None,
        on_success=None,
    ):
        super().__init__(parent)
        self.api_client = api_client
        self.couriers = list(couriers) if couriers is not None else []
        self.on_done = on_done
        self.on_success = on_success
        self._sale_dict = sale_dict
        self._selected_sale_id: str = str(sale_dict.get("id")) if sale_dict and sale_dict.get("id") else (preset_sale_id or "")
        self._selected_sale: Optional[Dict[str, Any]] = sale_dict
        self._eligible_sales: List[Dict[str, Any]] = [sale_dict] if sale_dict else []
        self._sale_label_map: Dict[str, Dict[str, Any]] = {}
        self._manual_override_open: bool = False
        self._is_submitting: bool = False

        self.title("Schedule Outbound Patient Home Delivery")
        self.geometry("680x760")
        self.minsize(600, 640)
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        scroll = ctk.CTkScrollableFrame(self, fg_color=Theme.BG_CARD, corner_radius=10)
        scroll.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            scroll,
            text="Schedule Patient Delivery",
            font=accessibility_manager.get_font(17, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            scroll,
            text="Verify the customer, ordered medicines, and payment breakdown automatically loaded from the bill.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(anchor="w", padx=14, pady=(0, 8))

        # ================= 1. SELECTED BILL =================
        sec_bill = SectionCard(scroll, title="1. Selected Bill", subtitle="Choose an unscheduled pharmacy invoice")
        sec_bill.pack(fill="x", padx=12, pady=(0, 8))

        self.sale_pick_var = ctk.StringVar(value="Loading eligible bills...")
        self.opt_sale = ctk.CTkOptionMenu(
            sec_bill.body,
            variable=self.sale_pick_var,
            values=["Loading eligible bills..."],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=self._on_sale_selected,
        )
        self.opt_sale.pack(fill="x", pady=(0, 6))

        self.lbl_bill_meta = ctk.CTkLabel(
            sec_bill.body,
            text="Select a pharmacy invoice above to inspect bill date, items, and cold-chain status.",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.PRIMARY,
            anchor="w",
        )
        self.lbl_bill_meta.pack(fill="x")

        # ================= 2. CUSTOMER DETAILS =================
        sec_cust = SectionCard(
            scroll,
            title="2. Customer Details",
            subtitle="Linked automatically from invoice & patient profile (non-destructive delivery overrides available)",
        )
        sec_cust.pack(fill="x", padx=12, pady=(0, 8))

        cust_head = ctk.CTkFrame(sec_cust.body, fg_color=Theme.BG_MUTED, corner_radius=6)
        cust_head.pack(fill="x", pady=(0, 4))
        self.lbl_cust_summary = ctk.CTkLabel(
            cust_head,
            text="Patient: —   •   Mobile: —\nSaved Address: —",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            justify="left",
            anchor="w",
            wraplength=460,
        )
        self.lbl_cust_summary.pack(side="left", padx=10, pady=8, fill="x", expand=True)

        self.btn_toggle_override = ctk.CTkButton(
            cust_head,
            text="✎ Edit Contact / Address",
            width=156,
            height=28,
            corner_radius=6,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._toggle_manual_override,
        )
        self.btn_toggle_override.pack(side="right", padx=8, pady=6)

        # Contact override frame: hidden by default when invoice already provides name & 10-digit mobile
        self.contact_fields_frame = ctk.CTkFrame(sec_cust.body, fg_color="transparent")

        self.lbl_recip_cap = ctk.CTkLabel(self.contact_fields_frame, text="Recipient / Patient Name *", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN)
        self.ent_recipient = ctk.CTkEntry(self.contact_fields_frame, placeholder_text="Recipient full name", height=30, **Theme.input_style())

        self.lbl_phone_cap = ctk.CTkLabel(self.contact_fields_frame, text="Delivery Contact 10-Digit Mobile *", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN)
        self.ent_phone = MobileNumberEntry(
            self.contact_fields_frame, placeholder_text="10-digit Indian mobile", height=30, **Theme.input_style(), required=True, field_label="Delivery contact mobile"
        )

        # ================= 3. ORDER ITEMS =================
        sec_items = SectionCard(scroll, title="3. Order Items", subtitle="Exact medicines, batches, quantities & line subtotals from selected bill")
        sec_items.pack(fill="x", padx=12, pady=(0, 8))

        self.items_container = ctk.CTkFrame(sec_items.body, fg_color=Theme.BG_MUTED, corner_radius=6)
        self.items_container.pack(fill="x")
        ctk.CTkLabel(
            self.items_container,
            text="No bill selected yet.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(pady=10)

        # ================= 4. PAYMENT SUMMARY =================
        sec_pay = SectionCard(scroll, title="4. Payment Summary", subtitle="Live financial settlement breakdown from selected invoice")
        sec_pay.pack(fill="x", padx=12, pady=(0, 8))

        pay_box = ctk.CTkFrame(sec_pay.body, fg_color=Theme.BG_MUTED, corner_radius=6)
        pay_box.pack(fill="x")
        self.lbl_pay_lines = ctk.CTkLabel(
            pay_box,
            text="Subtotal: ₹0.00   |   Discount: -₹0.00   |   Tax/GST: +₹0.00\nFinal Bill Total: ₹0.00   |   Paid: ₹0.00   |   Status: —",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MAIN,
            justify="left",
            anchor="w",
        )
        self.lbl_pay_lines.pack(fill="x", padx=10, pady=(8, 2))
        self.lbl_cod_due = ctk.CTkLabel(
            pay_box,
            text="COD Balance Due: ₹0.00",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.PRIMARY,
            anchor="w",
        )
        self.lbl_cod_due.pack(fill="x", padx=10, pady=(0, 8))

        # ================= 5. DELIVERY INFORMATION =================
        sec_dlv = SectionCard(scroll, title="5. Delivery Information", subtitle="Destination, courier assignment & collection mode")
        sec_dlv.pack(fill="x", padx=12, pady=(0, 8))

        self.addr_field_frame = ctk.CTkFrame(sec_dlv.body, fg_color="transparent")
        self.lbl_addr_cap = ctk.CTkLabel(
            self.addr_field_frame,
            text="Delivery Address (Required when absent or overridden) *",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        )
        self.lbl_addr_cap.pack(anchor="w")
        self.ent_addr = ctk.CTkEntry(
            self.addr_field_frame,
            placeholder_text="House/Flat #, Street, Landmark, Pincode (min 5 chars)",
            height=32,
            **Theme.input_style(),
        )
        self.ent_addr.pack(fill="x", pady=(2, 6))

        row_dc = ctk.CTkFrame(sec_dlv.body, fg_color="transparent")
        row_dc.pack(fill="x", pady=(0, 6))
        row_dc.grid_columnconfigure((0, 1), weight=1)

        f_cour = ctk.CTkFrame(row_dc, fg_color="transparent")
        f_cour.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkLabel(f_cour, text="Assign Courier (Optional)", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.courier_var = ctk.StringVar(value="Unassigned (Pack Only)")
        self.opt_courier = ctk.CTkOptionMenu(
            f_cour, variable=self.courier_var, values=["Unassigned (Pack Only)"], height=32, **Theme.option_menu_style()
        )
        self.opt_courier.pack(fill="x", pady=(2, 0))
        self._populate_courier_options()

        f_mode = ctk.CTkFrame(row_dc, fg_color="transparent")
        f_mode.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        ctk.CTkLabel(f_mode, text="Delivery Collection Mode", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.mode_var = ctk.StringVar(value="Prepaid")
        self.opt_mode = ctk.CTkOptionMenu(
            f_mode, variable=self.mode_var, values=["Prepaid", "COD"], height=32, **Theme.option_menu_style()
        )
        self.opt_mode.pack(fill="x", pady=(2, 0))

        ctk.CTkLabel(sec_dlv.body, text="Delivery Instructions / Landmark Notes (Optional)", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.ent_notes = ctk.CTkEntry(
            sec_dlv.body,
            placeholder_text="e.g. Call on arrival, leave with security, insulated pack required",
            height=30,
            **Theme.input_style(),
        )
        self.ent_notes.pack(fill="x", pady=(2, 4))

        self.lbl_err = ctk.CTkLabel(scroll, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT, wraplength=600, justify="left")
        self.lbl_err.pack(anchor="w", padx=14, pady=4)

        self.btn_submit = ctk.CTkButton(
            scroll,
            text="Schedule Delivery & Issue Patient OTP",
            height=40,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(12, weight="bold"),
            command=self._submit,
        )
        self.btn_submit.pack(fill="x", padx=14, pady=(4, 14))

        if sale_dict:
            self._apply_sale_dict(sale_dict)
            self._refresh_specific_bill_preview(str(sale_dict.get("id", "")))
        elif preset_sale_id:
            self._refresh_specific_bill_preview(preset_sale_id)

        self._load_reference_data()

    def _toggle_manual_override(self):
        self._manual_override_open = not self._manual_override_open
        self.btn_toggle_override.configure(
            text="✓ Done Editing Contact/Address" if self._manual_override_open else "✎ Edit Contact / Address"
        )
        self._sync_field_visibility()

    def _sync_field_visibility(self):
        sale = self._selected_sale or {}
        cname = (sale.get("customer_name") or "").strip()
        ok_ph, _clean_ph, _err = self._check_raw_mobile(sale.get("customer_phone") or "")
        addr = (sale.get("customer_address") or "").strip()

        need_name = self._manual_override_open or not bool(cname) or cname.lower() in ("walk-in", "walk-in customer", "walk-in patient")
        need_phone = self._manual_override_open or not ok_ph
        need_addr = self._manual_override_open or len(addr) < 5

        if need_name or need_phone:
            if not self.contact_fields_frame.winfo_manager():
                self.contact_fields_frame.pack(fill="x", pady=(4, 0))
            if need_name:
                self.lbl_recip_cap.pack(anchor="w", pady=(2, 1))
                self.ent_recipient.pack(fill="x", pady=(0, 6))
            else:
                self.lbl_recip_cap.pack_forget()
                self.ent_recipient.pack_forget()
            if need_phone:
                self.lbl_phone_cap.pack(anchor="w", pady=(2, 1))
                self.ent_phone.pack(fill="x", pady=(0, 4))
            else:
                self.lbl_phone_cap.pack_forget()
                self.ent_phone.pack_forget()
        else:
            self.contact_fields_frame.pack_forget()

        if need_addr:
            if not self.addr_field_frame.winfo_manager():
                self.addr_field_frame.pack(fill="x", pady=(0, 4), before=self.opt_courier.master.master)
        else:
            self.addr_field_frame.pack_forget()

    @staticmethod
    def _check_raw_mobile(val: Any):
        from app.core.validators import validate_indian_mobile
        try:
            clean = validate_indian_mobile(str(val or ""), required=True, field_label="Mobile")
            return True, clean, ""
        except ValueError as e:
            return False, "", str(e)

    def _populate_courier_options(self):
        c_names = ["Unassigned (Pack Only)"] + [
            f"{c['full_name']} ({c['username']}) [{int(c.get('assigned_count', 0)) + int(c.get('out_for_delivery_count', 0))} active]"
            for c in self.couriers
            if c.get("is_active", True)
        ]
        self.opt_courier.configure(values=c_names)
        if self.courier_var.get() not in c_names:
            self.courier_var.set(c_names[0])

    def _load_reference_data(self):
        if not getattr(self.api_client, "auth_token", None):
            return

        def _fetch():
            sales = [self._selected_sale or self._sale_dict] if self._sale_dict else (self.api_client.list_eligible_delivery_sales() or [])
            couriers = self.couriers if self.couriers else (self.api_client.list_delivery_couriers() or [])
            return {"sales": sales, "couriers": couriers}

        run_in_background(_fetch, on_success=self._on_refs_loaded, on_error=lambda _e: None, widget=self)

    def _refresh_specific_bill_preview(self, sale_id: str):
        if not sale_id or not getattr(self.api_client, "auth_token", None):
            return
        if not hasattr(self.api_client, "get_delivery_bill_preview"):
            return

        def _fetch():
            return self.api_client.get_delivery_bill_preview(sale_id)

        run_in_background(
            _fetch,
            on_success=lambda full_sale: self._apply_sale_dict(full_sale) if full_sale else None,
            on_error=lambda _e: None,
            widget=self,
        )

    def _on_refs_loaded(self, payload: Dict[str, Any]):
        self.couriers = payload.get("couriers") or self.couriers
        self._populate_courier_options()

        self._eligible_sales = payload.get("sales") or []
        self._sale_label_map.clear()
        if self._eligible_sales:
            labels = []
            for s in self._eligible_sales:
                due = float(s.get("balance_due") or 0)
                st = s.get("payment_status") or ("Pending" if due > 0 else "Paid")
                lbl = (
                    f"{s.get('invoice_number', '')} | {s.get('customer_name', 'Walk-in')} | "
                    f"₹{float(s.get('total_amount', 0)):,.2f} ({st})"
                )
                labels.append(lbl)
                self._sale_label_map[lbl] = s
            self.opt_sale.configure(values=labels)
            target_lbl = next(
                (l for l, s in self._sale_label_map.items() if str(s.get("id")) == self._selected_sale_id),
                labels[0],
            )
            self.sale_pick_var.set(target_lbl)
            self._apply_sale_dict(self._sale_label_map[target_lbl])
        else:
            self.opt_sale.configure(values=["No unscheduled bills found"])
            self.sale_pick_var.set("No unscheduled bills found")
            self.lbl_bill_meta.configure(text="All non-refunded invoices already have deliveries scheduled.", text_color=Theme.WARNING_TEXT)

    def _on_sale_selected(self, label: str):
        sale = self._sale_label_map.get(label)
        if sale:
            self._manual_override_open = False
            self.btn_toggle_override.configure(text="✎ Edit Contact / Address")
            self._apply_sale_dict(sale)
            if not sale.get("items"):
                self._refresh_specific_bill_preview(str(sale.get("id", "")))

    def _render_order_items(self, items: List[Dict[str, Any]]):
        for w in self.items_container.winfo_children():
            w.destroy()
        if not items:
            ctk.CTkLabel(
                self.items_container,
                text="Line items will appear automatically once loaded from invoice.",
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MUTED,
            ).pack(pady=10)
            return

        hdr = ctk.CTkFrame(self.items_container, fg_color=Theme.SECONDARY, corner_radius=4)
        hdr.pack(fill="x", padx=6, pady=(6, 2))
        hdr.grid_columnconfigure(0, weight=4)
        hdr.grid_columnconfigure(1, weight=2)
        hdr.grid_columnconfigure(2, weight=1)
        hdr.grid_columnconfigure(3, weight=1)
        hdr.grid_columnconfigure(4, weight=2)
        for col_idx, (txt, anc) in enumerate([
            ("Medicine / Product", "w"),
            ("Batch #", "w"),
            ("Qty", "center"),
            ("Unit ₹", "e"),
            ("Subtotal ₹", "e"),
        ]):
            ctk.CTkLabel(
                hdr, text=txt, font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN, anchor=anc
            ).grid(row=0, column=col_idx, sticky="ew", padx=6, pady=4)

        for it in items:
            row = ctk.CTkFrame(self.items_container, fg_color=Theme.BG_CARD, corner_radius=4)
            row.pack(fill="x", padx=6, pady=2)
            row.grid_columnconfigure(0, weight=4)
            row.grid_columnconfigure(1, weight=2)
            row.grid_columnconfigure(2, weight=1)
            row.grid_columnconfigure(3, weight=1)
            row.grid_columnconfigure(4, weight=2)
            vals = [
                (str(it.get("medicine_name") or "Medicine"), "w"),
                (str(it.get("batch_number") or "—"), "w"),
                (str(it.get("quantity") or 0), "center"),
                (f"₹{float(it.get('unit_price') or 0):,.2f}", "e"),
                (f"₹{float(it.get('subtotal') or 0):,.2f}", "e"),
            ]
            for col_idx, (val, anc) in enumerate(vals):
                ctk.CTkLabel(
                    row, text=val, font=accessibility_manager.get_font(10, weight="bold" if col_idx in (0, 4) else "normal"),
                    text_color=Theme.TEXT_MAIN, anchor=anc
                ).grid(row=0, column=col_idx, sticky="ew", padx=6, pady=4)

    def _apply_sale_dict(self, sale: Dict[str, Any]):
        self._selected_sale = dict(sale)
        self._selected_sale_id = str(sale.get("id") or "")

        inv_no = sale.get("invoice_number") or "—"
        bill_dt = sale.get("created_at") or "—"
        cold_lbl = "Cold-Chain (2–8°C Required)" if sale.get("requires_cold_chain") else "Ambient"
        dup_warn = f"   •   ⚠ ALREADY SCHEDULED ({sale.get('existing_tracking_number')})" if sale.get("already_scheduled") else ""
        self.lbl_bill_meta.configure(
            text=f"Invoice: {inv_no}   •   Bill Date: {bill_dt}   •   Storage: {cold_lbl}{dup_warn}",
            text_color=Theme.DANGER_TEXT if sale.get("already_scheduled") else Theme.PRIMARY,
        )

        cname = (sale.get("customer_name") or "").strip()
        cphone = (sale.get("customer_phone") or "").strip()
        caddr = (sale.get("customer_address") or "").strip()

        self.ent_recipient.delete(0, "end")
        if cname:
            self.ent_recipient.insert(0, cname)
        self.ent_phone.set_value(cphone or "")
        self.ent_addr.delete(0, "end")
        if caddr:
            self.ent_addr.insert(0, caddr)

        self.lbl_cust_summary.configure(
            text=(
                f"Customer: {cname or 'Not specified'}   •   Mobile: {cphone or 'Missing — enter below'}\n"
                f"Saved Address: {caddr or 'No saved address on invoice — enter delivery address below'}"
            )
        )

        self._render_order_items(sale.get("items") or [])

        sub = float(sale.get("subtotal") if sale.get("subtotal") is not None else (sale.get("total_amount") or 0))
        disc_p = float(sale.get("discount_percent") or 0)
        disc_a = float(sale.get("discount_amount") or 0)
        tax_p = float(sale.get("tax_percent") or 0)
        tax_a = float(sale.get("tax_amount") or 0)
        tot = float(sale.get("total_amount") or 0)
        paid = float(sale.get("amount_paid") if sale.get("amount_paid") is not None else (tot - float(sale.get("balance_due") or 0)))
        due = float(sale.get("balance_due") or 0)
        p_stat = sale.get("payment_status") or ("Paid" if due == 0 else "Partial")
        if due == 0 and str(p_stat).lower() in ("pending", "unpaid"):
            due = tot

        self.lbl_pay_lines.configure(
            text=(
                f"Subtotal: ₹{sub:,.2f}   |   Discount ({disc_p:.1f}%): -₹{disc_a:,.2f}   |   Tax/GST ({tax_p:.1f}%): +₹{tax_a:,.2f}\n"
                f"Final Bill Total: ₹{tot:,.2f}   |   Amount Paid: ₹{paid:,.2f}   |   Status: {p_stat} ({sale.get('payment_method') or 'Cash'})"
            )
        )
        is_cod_due = due > 0 or str(p_stat).lower() in ("pending", "unpaid", "partial")
        self.lbl_cod_due.configure(
            text=f"COD Balance to Collect on Delivery: ₹{due:,.2f}" if is_cod_due else "Fully Settled (₹0.00 COD due — Prepaid Delivery)",
            text_color=Theme.WARNING_TEXT if is_cod_due else Theme.SUCCESS_TEXT,
        )
        self.mode_var.set("COD" if is_cod_due else "Prepaid")
        self.opt_mode.configure(state="disabled" if is_cod_due else "normal")
        self._sync_field_visibility()

    def _submit(self):
        if self._is_submitting:
            return
        sale_id = (self._selected_sale_id or "").strip()
        if not sale_id:
            self.lbl_err.configure(text="⚠ Select an eligible pharmacy bill before scheduling delivery.")
            return
        if self._selected_sale and self._selected_sale.get("already_scheduled"):
            self.lbl_err.configure(
                text=f"⚠ Delivery already scheduled for invoice {self._selected_sale.get('invoice_number')} ({self._selected_sale.get('existing_tracking_number')})."
            )
            return

        recip = self.ent_recipient.get().strip() or ((self._selected_sale or {}).get("customer_name") or "").strip()
        if not recip:
            self.lbl_err.configure(text="⚠ Recipient / patient name is missing on the invoice. Enter it above.")
            return

        raw_phone = self.ent_phone.get().strip() or ((self._selected_sale or {}).get("customer_phone") or "").strip()
        ok_ph, clean_ph, err_ph = self._check_raw_mobile(raw_phone)
        if not ok_ph:
            self._manual_override_open = True
            self._sync_field_visibility()
            self.lbl_err.configure(text=f"⚠ {err_ph}")
            return

        addr = self.ent_addr.get().strip() or ((self._selected_sale or {}).get("customer_address") or "").strip()
        if len(addr) < 5:
            self._sync_field_visibility()
            self.lbl_err.configure(text="⚠ A complete delivery address (min 5 characters) is required.")
            return

        c_lbl = self.courier_var.get()
        cid = next(
            (c["id"] for c in self.couriers if c_lbl.startswith(f"{c['full_name']} ({c['username']})")),
            None,
        )
        notes_txt = self.ent_notes.get().strip() or None
        payload = {
            "sale_id": sale_id,
            "recipient_name": recip,
            "delivery_address": addr,
            "contact_phone": clean_ph,
            "courier_id": cid,
            "payment_mode": self.mode_var.get(),
            "delivery_notes": notes_txt,
        }
        self._is_submitting = True
        self.btn_submit.configure(state="disabled", text="Scheduling Delivery...")
        self.lbl_err.configure(text="Creating delivery linked to invoice & issuing patient OTP...", text_color=Theme.TEXT_MUTED)

        def _done(created):
            self._is_submitting = False
            self.destroy()
            _invoke_cb(self.on_success, created)
            _invoke_cb(self.on_done, created)

        def _err(exc):
            self._is_submitting = False
            self.btn_submit.configure(state="normal", text="Schedule Delivery & Issue Patient OTP")
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

        run_in_background(lambda: self.api_client.create_delivery_order(payload), on_success=_done, on_error=_err, widget=self)


class EditDeliveryModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], on_done=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.on_done = on_done
        self.title(f"Edit Delivery Details — {delivery.get('tracking_number')}")
        self.geometry("480x420")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=10)
        f.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(f, text="Edit Recipient & Address Details", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=16, pady=(12, 8))
        ctk.CTkLabel(f, text="Recipient Name *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=16)
        self.ent_name = ctk.CTkEntry(f, height=32, **Theme.input_style())
        self.ent_name.pack(fill="x", padx=16, pady=(2, 8))
        self.ent_name.insert(0, delivery.get("recipient_name") or "")

        ctk.CTkLabel(f, text="Contact 10-Digit Mobile *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=16)
        self.ent_phone = MobileNumberEntry(f, height=32, **Theme.input_style(), required=True, field_label="Contact mobile")
        self.ent_phone.pack(fill="x", padx=16, pady=(2, 8))
        if delivery.get("contact_phone"):
            self.ent_phone.set_value(delivery.get("contact_phone"))

        ctk.CTkLabel(f, text="Delivery Address (min 5 chars) *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=16)
        self.ent_addr = ctk.CTkEntry(f, height=32, **Theme.input_style())
        self.ent_addr.pack(fill="x", padx=16, pady=(2, 8))
        self.ent_addr.insert(0, delivery.get("delivery_address") or "")

        ctk.CTkLabel(f, text="Delivery Note / Reschedule Comment", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=16)
        self.ent_notes = ctk.CTkEntry(f, placeholder_text="Reason for address/contact change", height=32, **Theme.input_style())
        self.ent_notes.pack(fill="x", padx=16, pady=(2, 8))

        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=16)
        self.btn_save = ctk.CTkButton(f, text="Save Delivery Changes", height=36, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._submit)
        self.btn_save.pack(fill="x", padx=16, pady=(8, 12))

    def _submit(self):
        name = self.ent_name.get().strip()
        addr = self.ent_addr.get().strip()
        if not name:
            self.lbl_err.configure(text="⚠ Recipient name is required.")
            return
        if len(addr) < 5:
            self.lbl_err.configure(text="⚠ Delivery address must be at least 5 characters.")
            return
        ok_ph, clean_ph, err_ph = self.ent_phone.validate(required=True)
        if not ok_ph:
            self.lbl_err.configure(text=f"⚠ {err_ph}")
            return

        payload = {
            "recipient_name": name,
            "contact_phone": clean_ph,
            "delivery_address": addr,
            "notes": self.ent_notes.get().strip() or None,
        }
        self.btn_save.configure(state="disabled", text="Saving...")
        self.lbl_err.configure(text="Saving changes...", text_color=Theme.TEXT_MUTED)

        def _done(_res):
            self.destroy()
            _invoke_cb(self.on_done)

        def _err(exc):
            self.btn_save.configure(state="normal", text="Save Delivery Changes")
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

        run_in_background(lambda: self.api_client.update_delivery(self.delivery["id"], payload), on_success=_done, on_error=_err, widget=self)


class AssignCourierModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], couriers: List[Dict[str, Any]], on_done=None, on_add_courier=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.couriers = [c for c in (couriers or []) if c.get("is_active", True)]
        self.on_done = on_done
        self.on_add_courier = on_add_courier
        self.title(f"Assign / Reassign Courier — {delivery.get('tracking_number')}")
        self.geometry("440x280" if on_add_courier else "440x240")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=10)
        f.pack(fill="both", expand=True, padx=16, pady=16)

        self._label_to_id: Dict[str, str] = {}
        names = []
        current_sel = None
        for c in self.couriers:
            load = int(c.get("assigned_count", 0)) + int(c.get("out_for_delivery_count", 0))
            lbl = f"{c['full_name']} ({c['username']}) — {load} active"
            names.append(lbl)
            self._label_to_id[lbl] = c["id"]
            if c.get("id") == delivery.get("courier_id"):
                current_sel = lbl
        if not names:
            names = ["No active couriers available"]

        self.var = ctk.StringVar(value=current_sel or names[0])
        ctk.CTkLabel(f, text="Select Active Delivery Personnel:", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=14, pady=(14, 6))
        ctk.CTkOptionMenu(f, variable=self.var, values=names, height=34, **Theme.option_menu_style()).pack(fill="x", padx=14, pady=(0, 8))
        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=14)
        self.btn_assign = ctk.CTkButton(f, text="Assign / Reassign Courier", height=36, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._submit)
        self.btn_assign.pack(fill="x", padx=14, pady=(8, 6))
        if self.delivery.get("status") in ("Delivered", "Returned"):
            self.btn_assign.configure(state="disabled")
            self.lbl_err.configure(text=f"⚠ Finalized ({self.delivery.get('status')}) order cannot be reassigned.")
        if on_add_courier:
            ctk.CTkButton(
                f,
                text="+ Register New Delivery Person",
                height=32,
                fg_color=Theme.SECONDARY,
                text_color=Theme.SECONDARY_TEXT,
                hover_color=Theme.SECONDARY_HOVER,
                command=self._trigger_add_courier,
            ).pack(fill="x", padx=14, pady=(0, 10))

    def _trigger_add_courier(self):
        cb = self.on_add_courier
        self.destroy()
        if cb:
            cb()

    def _submit(self):
        sel = self.var.get()
        cid = self._label_to_id.get(sel)
        if not cid:
            self.lbl_err.configure(text="⚠ No active courier selected.")
            return
        self.btn_assign.configure(state="disabled", text="Assigning...")
        self.lbl_err.configure(text="Updating courier assignment...", text_color=Theme.TEXT_MUTED)

        def _done(_res):
            self.destroy()
            _invoke_cb(self.on_done)

        def _err(exc):
            self.btn_assign.configure(state="normal", text="Assign / Reassign Courier")
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

        run_in_background(lambda: self.api_client.assign_delivery_courier(self.delivery["id"], cid), on_success=_done, on_error=_err, widget=self)


class DeliveryStatusModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], on_done=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.on_done = on_done
        self.title(f"Update Status / Reschedule — {delivery.get('tracking_number')}")
        self.geometry("460x370")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=10)
        f.pack(fill="both", expand=True, padx=16, pady=16)

        cur_status = str(delivery.get("status") or "Packed")
        allowed = sorted(ALLOWED_TRANSITIONS.get(cur_status, set()) - {"Delivered"})
        preferred_order = ["Out for Delivery", "Dispatched", "Assigned", "Packed", "Failed", "Cancelled", "Returned"]
        choices = [s for s in preferred_order if s in allowed] or ["Finalized (No transitions)"]

        ctk.CTkLabel(f, text=f"Current Status: {cur_status}", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=14, pady=(12, 6))
        self.stat_var = ctk.StringVar(value=choices[0])
        ctk.CTkOptionMenu(f, variable=self.stat_var, values=choices, height=34, **Theme.option_menu_style()).pack(fill="x", padx=14, pady=(0, 8))

        self.var_cold = ctk.BooleanVar(value=bool(delivery.get("cold_chain_dispatch_checked")))
        ctk.CTkCheckBox(f, text="Cold-Chain Dispatch Check Confirmed (Gel-pack 2–8°C)", variable=self.var_cold).pack(anchor="w", padx=14, pady=(0, 8))

        self.ent_notes = ctk.CTkEntry(f, placeholder_text="Status, reschedule slot, cancellation, or failure reason", height=34, **Theme.input_style())
        self.ent_notes.pack(fill="x", padx=14, pady=(0, 8))

        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=14)
        self.btn_save = ctk.CTkButton(f, text="Save Status Update", height=36, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._submit)
        self.btn_save.pack(fill="x", padx=14, pady=(8, 12))
        if not allowed:
            self.btn_save.configure(state="disabled")
            self.lbl_err.configure(text=f"Delivery is '{cur_status}' (finalized). No status changes allowed.")
        elif cur_status == "Out for Delivery":
            self.lbl_err.configure(text="Tip: Use '✓ Verify OTP & Deliver' to mark Delivered.", text_color=Theme.TEXT_MUTED)

    def _submit(self):
        st = self.stat_var.get()
        if st.startswith("Finalized"):
            return
        txt = self.ent_notes.get().strip()
        if st in ("Failed", "Cancelled") and len(txt) < 4:
            self.lbl_err.configure(text=f"⚠ Enter a clear {st.lower()} reason (min 4 characters).", text_color=Theme.DANGER_TEXT)
            return
        if st in ("Cancelled", "Returned"):
            ConfirmDialog(
                self,
                title=f"Confirm {st} Status",
                message=f"Mark delivery {self.delivery.get('tracking_number')} as '{st}'?",
                confirm_text=f"Confirm {st}",
                is_destructive=True,
                on_confirm=lambda: self._execute(st, txt),
            )
            return
        self._execute(st, txt)

    def _execute(self, st: str, txt: str):
        self.btn_save.configure(state="disabled", text="Updating Status...")
        self.lbl_err.configure(text="Persisting status update...", text_color=Theme.TEXT_MUTED)

        def _done(_res):
            self.destroy()
            _invoke_cb(self.on_done)

        def _err(exc):
            self.btn_save.configure(state="normal", text="Save Status Update")
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

        run_in_background(
            lambda: self.api_client.update_delivery_status(
                self.delivery["id"],
                status=st,
                cold_chain_checked=bool(self.var_cold.get()),
                failure_reason=txt if st in ("Failed", "Cancelled", "Returned") else None,
                notes=txt or ("Rescheduled delivery attempt" if st == "Assigned" else None),
            ),
            on_success=_done,
            on_error=_err,
            widget=self,
        )


class VerifyOtpModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], on_done=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.on_done = on_done
        self.title(f"Verify Handover OTP — {delivery.get('tracking_number')}")
        self.geometry("460x410")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=10)
        f.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(f, text=f"Recipient: {delivery.get('recipient_name')} ({delivery.get('contact_phone')})", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=14, pady=(12, 4))
        ctk.CTkLabel(f, text="4-Digit Customer OTP *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=14)
        self.ent_otp = ctk.CTkEntry(f, placeholder_text="Enter 4-digit OTP", height=34, **Theme.input_style())
        self.ent_otp.pack(fill="x", padx=14, pady=(2, 8))

        ctk.CTkLabel(f, text="Received By Name *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=14)
        self.ent_recv = ctk.CTkEntry(f, height=32, **Theme.input_style())
        self.ent_recv.pack(fill="x", padx=14, pady=(2, 8))
        self.ent_recv.insert(0, delivery.get("recipient_name") or "")

        ctk.CTkLabel(f, text=f"COD Collected (Due ₹{float(delivery.get('cod_amount', 0)):.2f})", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=14)
        self.ent_cod = ctk.CTkEntry(f, height=32, **Theme.input_style())
        self.ent_cod.pack(fill="x", padx=14, pady=(2, 8))
        self.ent_cod.insert(0, f"{float(delivery.get('cod_amount', 0)):.2f}")

        self.var_cold = ctk.BooleanVar(value=not bool(delivery.get("requires_cold_chain")))
        if delivery.get("requires_cold_chain"):
            self.var_cold.set(False)
        ctk.CTkCheckBox(f, text="Cold-Chain Doorstep Handover Verified (2–8°C intact)", variable=self.var_cold).pack(anchor="w", padx=14, pady=(0, 6))

        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=14)
        self.btn_verify = ctk.CTkButton(f, text="✓ Confirm OTP & Mark Delivered", height=36, fg_color=Theme.SUCCESS_TEXT, command=self._submit)
        self.btn_verify.pack(fill="x", padx=14, pady=(8, 12))

    def _submit(self):
        otp = self.ent_otp.get().strip()
        if not otp.isdigit() or not (4 <= len(otp) <= 6):
            self.lbl_err.configure(text="⚠ Enter a valid 4-digit numeric customer OTP.")
            return
        recv = self.ent_recv.get().strip()
        if not recv:
            self.lbl_err.configure(text="⚠ Receiver name is required for proof of delivery.")
            return
        try:
            cod_val = float(self.ent_cod.get().strip() or 0)
        except ValueError:
            self.lbl_err.configure(text="⚠ COD collected amount must be a valid number.")
            return

        self.btn_verify.configure(state="disabled", text="Verifying OTP...")
        self.lbl_err.configure(text="Validating handover OTP...", text_color=Theme.TEXT_MUTED)

        def _done(_res):
            self.destroy()
            _invoke_cb(self.on_done)

        def _err(exc):
            self.btn_verify.configure(state="normal", text="✓ Confirm OTP & Mark Delivered")
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

        run_in_background(
            lambda: self.api_client.verify_delivery_otp(
                self.delivery["id"],
                otp_code=otp,
                delivered_to_name=recv,
                cold_chain_handover_checked=bool(self.var_cold.get()),
                cod_collected_amount=cod_val,
            ),
            on_success=_done,
            on_error=_err,
            widget=self,
        )
