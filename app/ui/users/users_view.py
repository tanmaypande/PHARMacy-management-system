"""
Role-Based Access Control (RBAC) & Employees / Users Management View.
Allows Super Admin (system-wide) or Pharmacy Owner (pharmacy-scoped) to provision staff logins,
assign permitted roles, edit user details, initiate secure password resets (must_change_password),
toggle active status, and monitor scoped user activity audit logs.
"""
from typing import Optional, Dict, Any, List, Callable
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.data_table import DataTable


class ForceChangePasswordModal(ctk.CTkToplevel):
    """Mandatory or user-initiated password rotation modal (supports must_change_password enforcement)."""

    def __init__(
        self,
        master,
        api_client: APIClient,
        mandatory: bool = False,
        on_changed: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        super().__init__(master)
        self.api_client = api_client
        self.mandatory = mandatory
        self.on_changed = on_changed

        self.title("Password Rotation Required" if mandatory else "Change Account Password")
        self.geometry("440x390")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()
        if mandatory:
            self.protocol("WM_DELETE_WINDOW", lambda: None)
        else:
            self.bind("<Escape>", lambda e: self.destroy())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            box,
            text="Temporary Password Rotation Required" if mandatory else "Change Password",
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(anchor="w")
        ctk.CTkLabel(
            box,
            text="Your administrator reset your password. Choose a personal password (min 6 chars) to continue." if mandatory else "Update your login credentials.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
            wraplength=390,
            justify="left",
        ).pack(anchor="w", pady=(2, 12))

        ctk.CTkLabel(box, text="Current / Temporary Password *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_cur = ctk.CTkEntry(box, show="•", height=34, **Theme.input_style())
        self.entry_cur.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(box, text="New Password *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_new = ctk.CTkEntry(box, show="•", height=34, **Theme.input_style())
        self.entry_new.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(box, text="Confirm New Password *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_conf = ctk.CTkEntry(box, show="•", height=34, **Theme.input_style())
        self.entry_conf.pack(fill="x", pady=(2, 8))

        self.lbl_err = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        self.lbl_err.pack(anchor="w", pady=(0, 8))

        self.btn_save = ctk.CTkButton(box, text="Update Password", height=38, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(13, weight="bold"), command=self._submit)
        self.btn_save.pack(fill="x")

    def _submit(self):
        cur = self.entry_cur.get().strip()
        nw = self.entry_new.get().strip()
        cf = self.entry_conf.get().strip()
        if not cur or len(nw) < 6:
            self.lbl_err.configure(text="Enter current password and a new password (min 6 chars).")
            return
        if nw != cf:
            self.lbl_err.configure(text="New password and confirmation do not match.")
            return
        self.btn_save.configure(state="disabled", text="Updating...")
        run_in_background(
            lambda: self.api_client.change_my_password(cur, nw),
            on_success=self._done,
            on_error=lambda e: (self.btn_save.configure(state="normal", text="Update Password"), self.lbl_err.configure(text=str(e).replace("RuntimeError: ", ""))),
        )

    def _done(self, updated_user: Dict[str, Any]):
        self.api_client.current_user = updated_user
        if self.on_changed:
            self.on_changed(updated_user)
        self.destroy()


class ResetPasswordModal(ctk.CTkToplevel):
    """Admin/Owner temporary password reset dialog (never shows plaintext current password)."""

    def __init__(self, master, api_client: APIClient, user_row: Dict[str, Any], on_done=None):
        super().__init__(master)
        self.api_client = api_client
        self.user_row = user_row
        self.on_done = on_done

        self.title(f"Reset Password — {user_row.get('username')}")
        self.geometry("470x360")
        self.resizable(False, False)
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(box, text=f"Initiate Password Reset: {user_row.get('username')}", font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(
            box,
            text="Old passwords are encrypted and never visible. Issuing a reset invalidates active logins and forces password change on next sign-in.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(2, 12))

        ctk.CTkLabel(box, text="Temporary Password (leave blank to auto-generate)", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_temp = ctk.CTkEntry(box, placeholder_text="Leave blank for secure random temporary password", height=36, **Theme.input_style())
        self.entry_temp.pack(fill="x", pady=(4, 10))

        self.lbl_status = ctk.CTkLabel(box, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.SUCCESS_TEXT, wraplength=420, justify="left")
        self.lbl_status.pack(anchor="w", pady=(0, 6))

        self.entry_issued = ctk.CTkEntry(box, height=34, **Theme.input_style(), font=accessibility_manager.get_font(12, weight="bold", family="Consolas"))
        self.entry_issued.configure(state="disabled")
        self.entry_issued.pack(fill="x", pady=(0, 12))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack(fill="x")
        self.btn_reset = ctk.CTkButton(btns, text="Issue Temporary Password", height=38, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=accessibility_manager.get_font(12, weight="bold"), command=self._submit)
        self.btn_reset.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(btns, text="Close", width=80, height=38, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self.destroy).pack(side="right")

    def _submit(self):
        custom = self.entry_temp.get().strip() or None
        if custom and len(custom) < 6:
            self.lbl_status.configure(text="Custom temporary password must be at least 6 characters.", text_color=Theme.DANGER_TEXT)
            return
        self.btn_reset.configure(state="disabled", text="Resetting...")
        run_in_background(
            lambda: self.api_client.reset_user_password(str(self.user_row["id"]), custom),
            on_success=self._on_reset_ok,
            on_error=lambda e: (self.btn_reset.configure(state="normal", text="Issue Temporary Password"), self.lbl_status.configure(text=str(e).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT)),
        )

    def _on_reset_ok(self, res: Dict[str, Any]):
        temp_pw = res.get("temporary_password", "")
        self.entry_issued.configure(state="normal")
        self.entry_issued.delete(0, "end")
        self.entry_issued.insert(0, f"Temp Password: {temp_pw}")
        self.lbl_status.configure(text="✓ Copy and share securely. User must change it on next login.", text_color=Theme.SUCCESS_TEXT)
        self.btn_reset.configure(text="Reset Complete", state="disabled")
        if self.on_done:
            self.on_done()


class UserModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, user_row: Optional[Dict[str, Any]] = None, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.user_row = user_row
        self.on_success = on_success

        self.title("Edit User / Employee" if user_row else "Provision New Staff / Stakeholder Account")
        self.geometry("470x520")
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
            text="Update Staff / User Account" if self.user_row else "Create User Account",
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
        self.entry_username = ctk.CTkEntry(container, placeholder_text="e.g. jdoe_pharmacist", height=34, **Theme.input_style())
        self.entry_username.pack(fill="x", pady=(2, 8))
        if self.user_row:
            self.entry_username.insert(0, self.user_row.get("username", ""))
            self.entry_username.configure(state="disabled")

        ctk.CTkLabel(container, text="Full Staff Name *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_name = ctk.CTkEntry(container, placeholder_text="e.g. John Doe, PharmD", height=34, **Theme.input_style())
        self.entry_name.pack(fill="x", pady=(2, 8))
        if self.user_row:
            self.entry_name.insert(0, self.user_row.get("full_name", ""))

        ctk.CTkLabel(container, text="Email", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_email = ctk.CTkEntry(container, placeholder_text="staff@pharmacy.com", height=34, **Theme.input_style())
        self.entry_email.pack(fill="x", pady=(2, 8))
        if self.user_row and self.user_row.get("email"):
            self.entry_email.insert(0, self.user_row["email"])

        ctk.CTkLabel(container, text="Phone", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        self.entry_phone = ctk.CTkEntry(container, placeholder_text="+91 ...", height=34, **Theme.input_style())
        self.entry_phone.pack(fill="x", pady=(2, 8))
        if self.user_row and self.user_row.get("phone"):
            self.entry_phone.insert(0, self.user_row["phone"])

        if not self.user_row:
            ctk.CTkLabel(container, text="Initial Password *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
            self.entry_pass = ctk.CTkEntry(container, placeholder_text="••••••••", show="•", height=34, **Theme.input_style())
            self.entry_pass.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(container, text="System Role & Authority *", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w")
        cur = self.api_client.current_user or {}
        current_role = str(cur.get("role", "owner")).lower()
        roles_choices = (
            ["super_admin", "owner", "pharmacist", "inventory_manager", "cashier", "supplier", "customer"]
            if current_role == "super_admin"
            else ["pharmacist", "cashier", "inventory_manager", "customer"]
        )
        cur_target_role = str((self.user_row or {}).get("role", "pharmacist")).lower()
        self.role_var = ctk.StringVar(value=cur_target_role if cur_target_role in roles_choices else roles_choices[0])
        self.role_opt = ctk.CTkOptionMenu(
            container,
            variable=self.role_var,
            values=roles_choices,
            height=34,
            **Theme.option_menu_style(),
        )
        self.role_opt.pack(fill="x", pady=(2, 10))
        if self.user_row and self.user_row.get("username") == cur.get("username"):
            self.role_opt.configure(state="disabled")

        self.lbl_err = ctk.CTkLabel(container, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        self.lbl_err.pack(anchor="w", pady=(0, 6))

        btn_box = ctk.CTkFrame(container, fg_color="transparent")
        btn_box.pack(fill="x")

        self.btn_save = ctk.CTkButton(
            btn_box,
            text="Save Changes" if self.user_row else "Create User",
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
        n = self.entry_name.get().strip()
        e = self.entry_email.get().strip() or None
        ph = self.entry_phone.get().strip() or None
        r = self.role_var.get()

        if self.user_row:
            if not n:
                self.lbl_err.configure(text="Full Name is required.")
                return
            payload = {"full_name": n, "email": e, "phone": ph}
            if str(self.user_row.get("role", "")).lower() != r and self.user_row.get("username") != (self.api_client.current_user or {}).get("username"):
                payload["role"] = r
            self.btn_save.configure(state="disabled", text="Saving...")
            run_in_background(
                lambda: self.api_client.update_user(str(self.user_row["id"]), payload),
                on_success=lambda _: self._on_done(),
                on_error=lambda err: self._on_err(err),
            )
            return

        u = self.entry_username.get().strip()
        p = self.entry_pass.get().strip()
        if not u or not n or not p:
            self.lbl_err.configure(text="Username, Full Name, and Password are required.")
            return

        payload = {"username": u, "full_name": n, "email": e, "phone": ph, "password": p, "role": r}
        self.btn_save.configure(state="disabled", text="Creating...")
        run_in_background(
            lambda: self.api_client.create_user(payload),
            on_success=lambda _: self._on_done(),
            on_error=lambda err: self._on_err(err),
        )

    def _on_done(self):
        if self.on_success:
            self.on_success()
        self.destroy()

    def _on_err(self, err):
        self.btn_save.configure(state="normal", text="Save Changes" if self.user_row else "Create User")
        self.lbl_err.configure(text=str(err).replace("RuntimeError: ", ""))


class UsersView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.users_list: List[Dict[str, Any]] = []

        self._build_ui()
        self.load_users()

    def _build_ui(self):
        from app.ui.components import PageHeader, ConfirmDialog
        self._ConfirmDialog = ConfirmDialog
        current_user = self.api_client.current_user or {}
        is_sa = str(current_user.get("role", "")).lower() == "super_admin"
        scope_label = "Platform-Wide Users & Permissions" if is_sa else f"Pharmacy Employees — {current_user.get('pharmacy_name', 'Assigned Dispensary')}"

        self.page_header = PageHeader(
            self,
            title=scope_label,
            subtitle="Role-based provisioning, password resets & pharmacy-scoped audit trail",
            primary_text="+ Add Employee / User",
            primary_command=self._open_add_modal,
            on_refresh=self.load_users,
        )
        self.page_header.pack(fill="x", padx=20, pady=(16, 10))
        self.lbl_count = self.page_header.lbl_sub

        self.tabview = ctk.CTkTabview(
            self,
            fg_color=Theme.BG_CARD,
            segmented_button_fg_color=Theme.BG_MUTED,
            segmented_button_selected_color=Theme.PRIMARY,
            segmented_button_selected_hover_color=Theme.PRIMARY_HOVER,
            segmented_button_unselected_color=Theme.BG_MUTED,
            segmented_button_unselected_hover_color=Theme.SECONDARY_HOVER,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.tabview.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        tab_dir = self.tabview.add("Staff & User Directory")
        tab_audit = self.tabview.add("User Activity & Audit Log")

        # Tab 1: Staff Directory
        tab_dir.grid_rowconfigure(1, weight=1)
        tab_dir.grid_columnconfigure(0, weight=1)

        ctrl = ctk.CTkFrame(tab_dir, fg_color="transparent")
        ctrl.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        ctk.CTkLabel(ctrl, text="Filter Role:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED).pack(side="left", padx=(0, 6))
        self.role_filter_var = ctk.StringVar(value="All Roles")
        ctk.CTkOptionMenu(
            ctrl,
            variable=self.role_filter_var,
            values=["All Roles", "OWNER", "PHARMACIST", "CASHIER", "INVENTORY_MANAGER", "CUSTOMER", "SUPPLIER", "SUPER_ADMIN"],
            width=180,
            height=32,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self._render_users(),
        ).pack(side="left")

        self.columns = [
            {"key": "username", "title": "Username", "weight": 2, "align": "w"},
            {"key": "full_name", "title": "Full Name", "weight": 2, "align": "w"},
            {"key": "role", "title": "Role", "weight": 2, "align": "center"},
            {"key": "pharmacy_name", "title": "Pharmacy Scope", "weight": 2, "align": "w"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        actions = [
            {"icon": "Edit", "width": 50, "command": lambda r: self._open_edit_modal(r["_raw"])},
            {"icon": "Reset PW", "width": 74, "fg_color": Theme.SECONDARY, "text_color": Theme.SECONDARY_TEXT, "command": lambda r: self._reset_password(r["_raw"])},
            {"icon": "Toggle", "width": 62, "fg_color": Theme.WARNING_BG, "text_color": Theme.WARNING_TEXT, "command": self._toggle_user},
            {"icon": "Delete", "width": 60, "fg_color": Theme.DANGER_BG, "hover_color": "#FCA5A5", "text_color": Theme.DANGER_TEXT, "command": self._delete_user},
        ]
        self.table = DataTable(
            tab_dir,
            columns=self.columns,
            rows_per_page=12,
            actions=actions,
            show_search=True,
            search_placeholder="Search username, full name, role, or pharmacy...",
            filter_key="status",
            filter_options=["All", "Active", "Disabled"],
        )
        self.table.grid(row=1, column=0, sticky="nsew", padx=8, pady=6)

        # Tab 2: Scoped Activity Audit Log
        tab_audit.grid_rowconfigure(0, weight=1)
        tab_audit.grid_columnconfigure(0, weight=1)
        self.tbl_audit = DataTable(
            tab_audit,
            columns=[
                {"key": "timestamp", "title": "Timestamp", "weight": 2},
                {"key": "username", "title": "User", "weight": 2},
                {"key": "action", "title": "Action", "weight": 2},
                {"key": "entity_type", "title": "Module", "weight": 1},
                {"key": "details", "title": "Details", "weight": 4},
            ],
            page_size=14,
            show_search=True,
            search_placeholder="Filter audit trail by user, action, or details...",
            empty_title="No Activity Logs Yet",
            empty_desc="User logins, password resets & account updates are recorded here.",
        )
        self.tbl_audit.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

    def load_users(self):
        self.lbl_count.configure(text="Fetching accounts & audit trail...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: {
                "users": self.api_client.list_users(),
                "logs": self.api_client.list_auth_audit_logs(limit=100),
            },
            on_success=self._on_loaded,
            on_error=lambda err: self.lbl_count.configure(text=f"Error: {err}", text_color=Theme.DANGER_TEXT)
        )

    def _on_loaded(self, payload):
        self.users_list = (payload or {}).get("users") or []
        logs = (payload or {}).get("logs") or []
        self.lbl_count.configure(text=f"Total: {len(self.users_list)} authorized user(s) • {len(logs)} audit entries")
        self._render_users()
        self.tbl_audit.set_data(logs)

    def _render_users(self):
        role_f = self.role_filter_var.get()
        rows = []
        for u in self.users_list:
            role_upper = str(u.get("role", "cashier")).upper()
            if role_f != "All Roles" and role_upper != role_f:
                continue
            rows.append({
                "id": u.get("id"),
                "username": u.get("username", ""),
                "full_name": u.get("full_name", ""),
                "role": role_upper,
                "pharmacy_name": u.get("pharmacy_name", "Global System"),
                "status": "Active" if u.get("is_active") else "Disabled",
                "_raw": u,
            })
        self.table.set_data(rows)

    def _open_add_modal(self):
        UserModal(self.winfo_toplevel(), self.api_client, on_success=self.load_users)

    def _open_edit_modal(self, user_row: Dict[str, Any]):
        UserModal(self.winfo_toplevel(), self.api_client, user_row=user_row, on_success=self.load_users)

    def _reset_password(self, user_row: Dict[str, Any]):
        ResetPasswordModal(self.winfo_toplevel(), self.api_client, user_row=user_row, on_done=self.load_users)

    def _toggle_user(self, row: Dict[str, Any]):
        uid = row.get("id")
        if uid:
            run_in_background(
                lambda: self.api_client.toggle_user_active(uid),
                on_success=lambda _: self.load_users(),
                on_error=lambda err: self.lbl_count.configure(text=str(err).replace("RuntimeError: ", ""), text_color=Theme.DANGER_TEXT),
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
                        text=f"Cannot delete: {str(err).replace('RuntimeError: ', '')}",
                        text_color=Theme.DANGER_TEXT,
                    )
                )
            )
