import customtkinter as ctk
from typing import Dict, Any, List, Optional, Callable
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.components.stat_card import StatCard
from app.ui.components.data_table import DataTable
from app.client.api_client import APIClient


class SuperAdminView(ctk.CTkFrame):
    """
    Panel 1: Super Admin Panel
    Software owner controlling all registered pharmacies, licenses,
    system-wide revenue/transactions/analytics, subscriptions, support tickets,
    audit logs, and global settings.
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

        # 1. Header Banner
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))

        ctk.CTkLabel(
            header,
            text="👑 Super Administrator — Global Platform Console",
            font=accessibility_manager.get_font(20, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(side="left")

        btns = ctk.CTkFrame(header, fg_color="transparent")
        btns.pack(side="right")

        ctk.CTkButton(
            btns,
            text="↻ Refresh",
            width=90,
            font=accessibility_manager.get_font(12),
            fg_color=Theme.BG_MUTED,
            text_color=Theme.TEXT_MAIN,
            command=self.load_data
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btns,
            text="+ Onboard New Pharmacy",
            font=accessibility_manager.get_font(12, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._open_register_modal
        ).pack(side="left")

        # 2. System-Wide KPI Cards (6 cards in 3x2 or single row of 6)
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))
        for col in range(5):
            self.kpi_frame.grid_columnconfigure(col, weight=1)

        self.card_total_p = StatCard(self.kpi_frame, title="Total Pharmacies", value="0", subtitle="Registered tenants", icon="🏥")
        self.card_total_p.grid(row=0, column=0, sticky="nsew", padx=4)

        self.card_active_p = StatCard(self.kpi_frame, title="Active Pharmacies", value="0", subtitle="Licensed & active", icon="✅")
        self.card_active_p.grid(row=0, column=1, sticky="nsew", padx=4)

        self.card_users = StatCard(self.kpi_frame, title="Platform Users", value="0", subtitle="Across all tenants", icon="👥")
        self.card_users.grid(row=0, column=2, sticky="nsew", padx=4)

        self.card_tx = StatCard(self.kpi_frame, title="System Transactions", value="0", subtitle="Total counter bills", icon="🧾")
        self.card_tx.grid(row=0, column=3, sticky="nsew", padx=4)

        self.card_rev = StatCard(self.kpi_frame, title="System-Wide Revenue", value="₹0.00", subtitle="Aggregate paid sales", icon="💰")
        self.card_rev.grid(row=0, column=4, sticky="nsew", padx=4)

        # 3. Tab Navigation
        self.tabview = ctk.CTkTabview(self, fg_color=Theme.BG_CARD, corner_radius=12)
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 18))

        self.tab_analytics = self.tabview.add("System Analytics & Overview")
        self.tab_pharmacies = self.tabview.add("Registered Pharmacies")
        self.tab_subs = self.tabview.add("Licenses & Subscriptions")
        self.tab_tickets = self.tabview.add("Support Tickets")
        self.tab_audit = self.tabview.add("System-Wide Audit Logs")
        self.tab_settings = self.tabview.add("Global System Settings")

        self._build_analytics_tab()
        self._build_pharmacies_tab()
        self._build_subs_tab()
        self._build_tickets_tab()
        self._build_audit_tab()
        self._build_settings_tab()

    def _build_analytics_tab(self):
        tab = self.tab_analytics
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        info_bar = ctk.CTkFrame(tab, fg_color=Theme.BG_MUTED, corner_radius=8)
        info_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 10))
        self.lbl_reg_stats = ctk.CTkLabel(
            info_bar,
            text="Loading platform analytics and pharmacy registration statistics...",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN
        )
        self.lbl_reg_stats.pack(anchor="w", padx=14, pady=10)

        cols = [
            {"key": "name", "title": "Pharmacy Name", "weight": 3, "align": "w"},
            {"key": "license_number", "title": "License No", "weight": 2, "align": "w"},
            {"key": "plan", "title": "Plan Tier", "weight": 2, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center"},
            {"key": "users", "title": "Users", "weight": 1, "align": "e"},
            {"key": "medicines", "title": "Catalog Items", "weight": 1, "align": "e"},
            {"key": "transactions", "title": "Sales Count", "weight": 1, "align": "e"},
            {"key": "revenue", "title": "Revenue (₹)", "weight": 2, "align": "e"},
        ]
        self.tbl_analytics = DataTable(tab, columns=cols)
        self.tbl_analytics.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_pharmacies_tab(self):
        tab = self.tab_pharmacies
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 10))

        ctk.CTkLabel(toolbar, text="Multi-Tenant Pharmacy Directory & Approvals", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")

        cols = [
            {"key": "name", "title": "Dispensary Trade Name", "weight": 3, "align": "w"},
            {"key": "license_number", "title": "Drug License No", "weight": 2, "align": "w"},
            {"key": "owner_name", "title": "Proprietor", "weight": 2, "align": "w"},
            {"key": "phone", "title": "Contact Phone", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center"},
            {"key": "subscription_plan", "title": "Plan Tier", "weight": 1, "align": "center"},
        ]

        actions = [
            {"icon": "Approve", "width": 70, "fg_color": Theme.SUCCESS_BG, "text_color": Theme.SUCCESS_TEXT, "command": lambda r: self._set_status(r, "active")},
            {"icon": "Suspend", "width": 70, "fg_color": Theme.WARNING_BG, "text_color": Theme.WARNING_TEXT, "command": lambda r: self._set_status(r, "suspended")},
            {"icon": "Reject", "width": 60, "fg_color": Theme.DANGER_BG, "text_color": Theme.DANGER_TEXT, "command": lambda r: self._set_status(r, "rejected")},
        ]

        self.tbl_pharmacies = DataTable(tab, columns=cols, actions=actions)
        self.tbl_pharmacies.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _build_subs_tab(self):
        tab = self.tab_subs
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        cols = [
            {"key": "pharmacy_name", "title": "Pharmacy Name", "weight": 3, "align": "w"},
            {"key": "license_number", "title": "License No", "weight": 2, "align": "w"},
            {"key": "plan_name", "title": "Plan Tier", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center"},
            {"key": "price", "title": "Fee ($)", "weight": 1, "align": "e"},
            {"key": "end_date", "title": "Expires", "weight": 2, "align": "center"},
        ]
        actions = [
            {"icon": "Upgrade/Edit", "width": 95, "fg_color": Theme.SECONDARY, "text_color": Theme.TEXT_MAIN, "command": self._open_sub_modal}
        ]
        self.tbl_subs = DataTable(tab, columns=cols, actions=actions)
        self.tbl_subs.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_tickets_tab(self):
        tab = self.tab_tickets
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(tab, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 10))
        ctk.CTkLabel(toolbar, text="Inbound Support Tickets & Inquiries", font=accessibility_manager.get_font(13, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")

        cols = [
            {"key": "ticket_number", "title": "Ticket #", "weight": 1, "align": "w"},
            {"key": "pharmacy_name", "title": "Tenant / Sender", "weight": 2, "align": "w"},
            {"key": "subject", "title": "Subject", "weight": 3, "align": "w"},
            {"key": "priority", "title": "Priority", "weight": 1, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center"},
            {"key": "created_at", "title": "Received", "weight": 2, "align": "center"},
        ]
        self.tbl_tickets = DataTable(
            tab,
            columns=cols,
            on_action_click=self._on_ticket_action,
            action_button_text="Reply"
        )
        self.tbl_tickets.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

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
        self.tbl_audit = DataTable(tab, columns=cols)
        self.tbl_audit.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_settings_tab(self):
        tab = self.tab_settings
        box = ctk.CTkFrame(tab, fg_color=Theme.BG_MUTED, corner_radius=10)
        box.pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(box, text="⚙️ Global System Governance Settings", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(16, 10))

        ctk.CTkLabel(box, text="Platform Name", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_plat_name = ctk.CTkEntry(box, height=34)
        self.txt_plat_name.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(box, text="Default Trial Days", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_trial_days = ctk.CTkEntry(box, height=34)
        self.txt_trial_days.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(box, text="Support Helpdesk Email", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_support_email = ctk.CTkEntry(box, height=34)
        self.txt_support_email.pack(fill="x", padx=20, pady=(0, 12))

        self.lbl_settings_status = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT)
        self.lbl_settings_status.pack(anchor="w", padx=20)

        ctk.CTkButton(
            box,
            text="Save Global Settings",
            height=36,
            fg_color=Theme.PRIMARY,
            command=self._save_global_settings
        ).pack(anchor="e", padx=20, pady=(8, 16))

    def load_data(self):
        try:
            analytics = self.api_client.get_super_admin_analytics()
            metrics = analytics.get("summary", {})
            self.card_total_p.update_value(str(metrics.get("total_registered_pharmacies", 0)))
            self.card_active_p.update_value(str(metrics.get("active_pharmacies", 0)))
            self.card_users.update_value(str(metrics.get("total_system_users", 0)))
            self.card_tx.update_value(str(metrics.get("total_system_transactions", 0)))
            self.card_rev.update_value(f"₹{metrics.get('system_wide_revenue', 0):,.2f}")

            reg_parts = [f"{s['plan']}: {s['count']}" for s in metrics.get("registration_stats", [])]
            self.lbl_reg_stats.configure(
                text=f"System Inventory: {metrics.get('total_system_medicines', 0)} active products / {metrics.get('total_system_stock_units', 0)} stock units  |  Plans: {', '.join(reg_parts) or 'N/A'}"
            )

            perf_rows = []
            for r in analytics.get("pharmacy_performance", []):
                perf_rows.append({
                    **r,
                    "revenue": f"₹{r.get('revenue', 0):,.2f}"
                })
            self.tbl_analytics.set_data(perf_rows)

            pharmacies = self.api_client.list_pharmacies()
            self.tbl_pharmacies.set_data(pharmacies)

            subs = self.api_client.list_subscriptions()
            self.tbl_subs.set_data(subs)

            tickets = self.api_client.list_support_tickets()
            self.tbl_tickets.set_data(tickets)

            logs = self.api_client.get_super_admin_audit_logs()
            self.tbl_audit.set_data(logs)

            gs = self.api_client.get_global_settings()
            self.txt_plat_name.delete(0, "end")
            self.txt_plat_name.insert(0, gs.get("platform_name", "MediCare TQM Pharmacy SaaS"))
            self.txt_trial_days.delete(0, "end")
            self.txt_trial_days.insert(0, gs.get("default_trial_days", "30"))
            self.txt_support_email.delete(0, "end")
            self.txt_support_email.insert(0, gs.get("support_email", "support@medicare-tqm.io"))
        except Exception:
            pass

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


class EditSubscriptionModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, sub_data: Dict[str, Any], on_saved: Callable[[], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.sub_data = sub_data
        self.on_saved = on_saved
        self.title("Manage License & Subscription")
        self.geometry("420x340")
        self.resizable(False, False)
        self.grab_set()
        self._build_ui()

    def _build_ui(self):
        box = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12)
        box.pack(fill="both", expand=True, padx=20, pady=20)
        ctk.CTkLabel(box, text=f"License: {self.sub_data.get('pharmacy_name')}", font=accessibility_manager.get_font(15, weight="bold")).pack(pady=(16, 12))

        ctk.CTkLabel(box, text="Plan Tier").pack(anchor="w", padx=24)
        self.cmb_plan = ctk.CTkComboBox(box, values=["Enterprise", "Professional", "Starter"])
        self.cmb_plan.set(self.sub_data.get("plan_name", "Enterprise"))
        self.cmb_plan.pack(fill="x", padx=24, pady=(2, 8))

        ctk.CTkLabel(box, text="License Status").pack(anchor="w", padx=24)
        self.cmb_status = ctk.CTkComboBox(box, values=["active", "suspended", "expired"])
        self.cmb_status.set(self.sub_data.get("status", "active"))
        self.cmb_status.pack(fill="x", padx=24, pady=(2, 8))

        ctk.CTkLabel(box, text="Fee ($)").pack(anchor="w", padx=24)
        self.txt_price = ctk.CTkEntry(box)
        self.txt_price.insert(0, str(self.sub_data.get("price", 299.0)))
        self.txt_price.pack(fill="x", padx=24, pady=(2, 12))

        ctk.CTkButton(box, text="Save License Changes", fg_color=Theme.PRIMARY, command=self._save).pack(fill="x", padx=24)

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

        self.title("Onboard New Pharmacy Tenant")
        self.geometry("500x620")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(container, text="🏥 Register Pharmacy Tenant", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(pady=(16, 10))

        self.txt_name = self._make_field(container, "Dispensary Name *", "MediCare Pharmacy")
        self.txt_lic = self._make_field(container, "Drug License Number *", "DL-2026-STATE-09")
        self.txt_owner = self._make_field(container, "Proprietor / Owner Name *", "Dr. Rajesh Varma")
        self.txt_phone = self._make_field(container, "Registered Phone *", "+91 98765 43210")
        self.txt_email = self._make_field(container, "Correspondence Email *", "owner@pharmacy.com")
        self.txt_user = self._make_field(container, "Owner Username *", "pharmacy_owner")
        self.txt_pwd = self._make_field(container, "Owner Password *", "Secure password", show="●")

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(pady=4)

        ctk.CTkButton(
            container,
            text="Confirm & Provision Pharmacy",
            height=38,
            font=accessibility_manager.get_font(13, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        ).pack(fill="x", padx=30, pady=(8, 16))

    def _make_field(self, parent, label: str, placeholder: str, show: Optional[str] = None):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=30, pady=(3, 1))
        entry = ctk.CTkEntry(parent, placeholder_text=placeholder, height=30, show=show, font=accessibility_manager.get_font(12))
        entry.pack(fill="x", padx=30, pady=(0, 2))
        return entry

    def _submit(self):
        name = self.txt_name.get().strip()
        lic = self.txt_lic.get().strip()
        owner = self.txt_owner.get().strip()
        phone = self.txt_phone.get().strip()
        email = self.txt_email.get().strip()
        u = self.txt_user.get().strip()
        p = self.txt_pwd.get().strip()

        if not all([name, lic, owner, phone, email, u, p]):
            self.lbl_err.configure(text="All required fields must be completed.")
            return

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
            self.lbl_err.configure(text=str(e)[:45])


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
