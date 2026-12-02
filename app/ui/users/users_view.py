"""
Role-Based Access Control (RBAC) & Employees / Users Management View.
Allows Super Admin (system-wide) or Pharmacy Owner (pharmacy-scoped) to provision staff logins,
assign roles, toggle active status, and remove employees.
"""
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.data_table import DataTable


class UserModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.on_success = on_success

        self.title("Provision New Staff / Stakeholder Account")
        self.geometry("460x480")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()

    def _build_form(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            container,
            text="Create User Account",
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w")

        ctk.CTkLabel(
            container,
            text="Permissions strictly enforce data isolation to your pharmacy",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        ).pack(anchor="w", pady=(0, 12))

        ctk.CTkLabel(container, text="Login Username *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_username = ctk.CTkEntry(container, placeholder_text="e.g. jdoe_pharmacist", height=34)
        self.entry_username.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(container, text="Full Staff Name *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_name = ctk.CTkEntry(container, placeholder_text="e.g. John Doe, PharmD", height=34)
        self.entry_name.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(container, text="Email", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_email = ctk.CTkEntry(container, placeholder_text="staff@pharmacy.com", height=34)
        self.entry_email.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(container, text="Password *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_pass = ctk.CTkEntry(container, placeholder_text="••••••••", show="•", height=34)
        self.entry_pass.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(container, text="System Role & Authority *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        current_role = (self.api_client.current_user or {}).get("role", "owner").lower()
        roles_choices = (
            ["super_admin", "owner", "pharmacist", "inventory_manager", "cashier", "customer"]
            if current_role == "super_admin"
            else ["pharmacist", "inventory_manager", "cashier", "owner"]
        )
        self.role_var = ctk.StringVar(value="pharmacist")
        self.role_opt = ctk.CTkOptionMenu(
            container,
            variable=self.role_var,
            values=roles_choices,
            height=34
        )
        self.role_opt.pack(fill="x", pady=(2, 12))

        self.lbl_err = ctk.CTkLabel(container, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        self.lbl_err.pack(anchor="w", pady=(0, 6))

        btn_box = ctk.CTkFrame(container, fg_color="transparent")
        btn_box.pack(fill="x")

        self.btn_save = ctk.CTkButton(
            btn_box,
            text="Create User",
            height=36,
            fg_color=Theme.PRIMARY,
            command=self._save
        )
        self.btn_save.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            btn_box,
            text="Cancel",
            height=36,
            fg_color=Theme.SECONDARY,
            text_color=Theme.SECONDARY_TEXT,
            command=self.destroy
        ).pack(side="right", padx=(6, 0))

    def _save(self):
        u = self.entry_username.get().strip()
        n = self.entry_name.get().strip()
        e = self.entry_email.get().strip() or None
        p = self.entry_pass.get().strip()
        r = self.role_var.get()

        if not u or not n or not p:
            self.lbl_err.configure(text="Username, Full Name, and Password are required.")
            return

        payload = {
            "username": u,
            "full_name": n,
            "email": e,
            "password": p,
            "role": r
        }

        self.btn_save.configure(state="disabled", text="Creating...")

        def _do():
            return self.api_client.create_user(payload)

        run_in_background(
            _do,
            on_success=lambda _: self._on_done(),
            on_error=lambda err: self._on_err(err)
        )

    def _on_done(self):
        if self.on_success:
            self.on_success()
        self.destroy()

    def _on_err(self, err):
        self.btn_save.configure(state="normal", text="Create User")
        self.lbl_err.configure(text=str(err).replace("RuntimeError: ", ""))


class UsersView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.users_list = []

        self._build_ui()
        self.load_users()

    def _build_ui(self):
        from app.ui.components import PageHeader, ConfirmDialog
        self._ConfirmDialog = ConfirmDialog
        current_user = self.api_client.current_user or {}
        scope_label = "Platform-Wide Users & Permissions" if current_user.get("role") == "super_admin" else f"Pharmacy Employees — {current_user.get('pharmacy_name', 'Assigned Dispensary')}"

        self.page_header = PageHeader(
            self,
            title=scope_label,
            subtitle="Provision staff logins, assign stakeholder roles & manage account access",
            primary_text="+ Add Employee / User",
            primary_command=self._open_add_modal,
            on_refresh=self.load_users,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.lbl_count = self.page_header.lbl_sub

        self.columns = [
            {"key": "username", "title": "Username", "weight": 2, "align": "w"},
            {"key": "full_name", "title": "Full Name", "weight": 2, "align": "w"},
            {"key": "role", "title": "Role", "weight": 2, "align": "center"},
            {"key": "pharmacy_name", "title": "Pharmacy Scope", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        actions = [
            {
                "icon": "Toggle Active",
                "width": 92,
                "fg_color": Theme.WARNING_BG,
                "text_color": Theme.WARNING_TEXT,
                "command": self._toggle_user
            },
            {
                "icon": "Delete",
                "width": 62,
                "fg_color": Theme.DANGER_BG,
                "text_color": Theme.DANGER_TEXT,
                "command": self._delete_user
            }
        ]
        self.table = DataTable(
            self,
            columns=self.columns,
            rows_per_page=12,
            actions=actions,
            show_search=True,
            search_placeholder="Search username, full name, role, or pharmacy...",
            filter_key="status",
            filter_options=["All", "Active", "Disabled"],
        )
        self.table.pack(fill="both", expand=True, padx=20, pady=(4, 15))

    def load_users(self):
        self.lbl_count.configure(text="Fetching accounts...")
        run_in_background(
            lambda: self.api_client.list_users(),
            on_success=self._on_loaded,
            on_error=lambda err: self.lbl_count.configure(text=f"Error: {err}")
        )

    def _on_loaded(self, users):
        self.users_list = users or []
        self.lbl_count.configure(text=f"Total: {len(self.users_list)} authorized user(s)")
        rows = []
        for u in self.users_list:
            rows.append({
                "id": u.get("id"),
                "username": u.get("username", ""),
                "full_name": u.get("full_name", ""),
                "role": u.get("role", "cashier").upper(),
                "pharmacy_name": u.get("pharmacy_name", "Global System"),
                "status": "Active" if u.get("is_active") else "Disabled",
            })
        self.table.set_data(rows)

    def _open_add_modal(self):
        UserModal(self.winfo_toplevel(), self.api_client, on_success=self.load_users)

    def _toggle_user(self, row: Dict[str, Any]):
        uid = row.get("id")
        if uid:
            run_in_background(
                lambda: self.api_client.toggle_user_active(uid),
                on_success=lambda _: self.load_users()
            )

    def _delete_user(self, row: Dict[str, Any]):
        uid = row.get("id")
        if uid:
            self._ConfirmDialog(
                self,
                title="Delete User Account",
                message=f"Permanently delete user '{row.get('username', '')}'? This action cannot be undone.",
                confirm_text="Delete",
                is_destructive=True,
                on_confirm=lambda: run_in_background(
                    lambda: self.api_client.delete_user(uid),
                    on_success=lambda _: self.load_users(),
                    on_error=lambda err: self.lbl_count.configure(
                        text=f"Cannot delete: {str(err).replace('RuntimeError: ', '')}"
                    )
                )
            )
