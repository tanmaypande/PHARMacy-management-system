"""
Role-Based Access Control (RBAC) & Employees / Users Management View.
Allows Super Admin (system-wide) or Pharmacy Owner (pharmacy-scoped) to provision staff logins,
assign permitted roles, edit user details, initiate secure password resets (must_change_password),
toggle active status, and monitor scoped user activity audit logs.
"""
import re
from typing import Optional, Dict, Any, List, Callable
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.data_table import DataTable
from app.ui.components.dialogs import DetailModal
from app.ui.components.validated_inputs import MobileNumberEntry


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
    """Scrollable Employee & User Registration / Edit Modal with pinned Save, Reset & Cancel footer."""

    ROLE_DISPLAY_TO_KEY = {
        "Pharmacist": "pharmacist",
        "Cashier": "cashier",
        "Inventory Manager": "inventory_manager",
        "Delivery Personnel": "delivery_personnel",
        "Customer": "customer",
        "Owner": "owner",
        "Supplier": "supplier",
        "Super Admin": "super_admin",
    }
    KEY_TO_DISPLAY = {v: k for k, v in ROLE_DISPLAY_TO_KEY.items()}

    def __init__(
        self,
        master,
        api_client: APIClient,
        user_row: Optional[Dict[str, Any]] = None,
        on_success=None,
        default_role: Optional[str] = None,
    ):
        super().__init__(master)
        self.api_client = api_client
        self.user_row = user_row
        self.on_success = on_success
        self.default_role = (default_role or "").strip().lower() or None
        self._username_manually_edited = False

        if user_row:
            self.title("Edit Employee / User")
        elif self.default_role == "delivery_personnel":
            self.title("Register New Delivery Person")
        else:
            self.title("Register New Employee")
        self.geometry("540x640")
        self.minsize(480, 520)
        Theme.style_modal(self)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()

    def _build_form(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=22, pady=(16, 6))
        ctk.CTkLabel(
            hdr,
            text="Update Employee Details" if self.user_row else "Employee Registration",
            font=accessibility_manager.get_font(17, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(anchor="w")
        ctk.CTkLabel(
            hdr,
            text="Scoped strictly to your pharmacy • Password is encrypted via bcrypt/PBKDF2",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
        ).pack(anchor="w")

        # Scrollable Form Fields
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=1, column=0, sticky="nsew", padx=18, pady=4)
        scroll.grid_columnconfigure((0, 1), weight=1)

        def _lbl(text, r, c, colspan=1):
            ctk.CTkLabel(
                scroll,
                text=text,
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
            ).grid(row=r, column=c, columnspan=colspan, sticky="w", padx=6, pady=(6, 2))

        def _ent(placeholder, r, c, colspan=1, val=None, show=None):
            e = ctk.CTkEntry(
                scroll,
                placeholder_text=placeholder,
                height=34,
                show=show,
                **Theme.input_style(),
                font=accessibility_manager.get_font(12),
            )
            e.grid(row=r, column=c, columnspan=colspan, sticky="ew", padx=6, pady=(0, 4))
            if val:
                e.insert(0, str(val))
            return e

        _lbl("Full Name *", 0, 0)
        _lbl("Login Username *", 0, 1)
        self.entry_name = _ent("e.g. Dr. Ananya Patel", 1, 0, val=(self.user_row or {}).get("full_name"))
        self.entry_username = _ent("e.g. ananya_pharm", 1, 1, val=(self.user_row or {}).get("username"))
        if self.user_row:
            self.entry_username.configure(state="disabled")
        else:
            self.entry_name.bind("<KeyRelease>", self._auto_suggest_username)
            self.entry_username.bind("<KeyRelease>", lambda _e: setattr(self, "_username_manually_edited", bool(self.entry_username.get().strip())))

        _lbl("Email Address *", 2, 0)
        _lbl("Mobile Number (10 digits) *", 2, 1)
        self.entry_email = _ent("staff@pharmacy.com", 3, 0, val=(self.user_row or {}).get("email"))
        self.entry_phone = MobileNumberEntry(
            scroll,
            placeholder_text="10-digit mobile (e.g. 9876543210)",
            height=34,
            **Theme.input_style(),
            font=accessibility_manager.get_font(12),
            required=True,
            field_label="Mobile number",
        )
        self.entry_phone.grid(row=3, column=1, sticky="ew", padx=6, pady=(0, 4))
        if (self.user_row or {}).get("phone"):
            self.entry_phone.set_value((self.user_row or {}).get("phone"))

        _lbl("Employee Role *", 4, 0)
        _lbl("Account Status *", 4, 1)
        cur = self.api_client.current_user or {}
        current_role = str(cur.get("role", "owner")).lower()
        roles_display = (
            ["Pharmacist", "Cashier", "Inventory Manager", "Delivery Personnel", "Customer", "Owner", "Supplier", "Super Admin"]
            if current_role == "super_admin"
            else ["Pharmacist", "Cashier", "Inventory Manager", "Delivery Personnel", "Customer"]
        )
        fallback_role = self.default_role or "pharmacist"
        cur_target_role = self.KEY_TO_DISPLAY.get(str((self.user_row or {}).get("role", fallback_role)).lower(), "Pharmacist")
        self.role_var = ctk.StringVar(value=cur_target_role if cur_target_role in roles_display else roles_display[0])
        self.role_opt = ctk.CTkOptionMenu(
            scroll,
            variable=self.role_var,
            values=roles_display,
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        )
        self.role_opt.grid(row=5, column=0, sticky="ew", padx=6, pady=(0, 4))
        if self.user_row and self.user_row.get("username") == cur.get("username"):
            self.role_opt.configure(state="disabled")

        self.status_var = ctk.StringVar(
            value="Active" if (self.user_row is None or self.user_row.get("is_active", True)) else "Inactive"
        )
        self.status_opt = ctk.CTkOptionMenu(
            scroll,
            variable=self.status_var,
            values=["Active", "Inactive"],
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(12),
        )
        self.status_opt.grid(row=5, column=1, sticky="ew", padx=6, pady=(0, 4))

        next_row = 6
        if not self.user_row:
            _lbl("Password * (min 6 chars)", next_row, 0)
            _lbl("Confirm Password *", next_row, 1)
            self.entry_pass = _ent("••••••••", next_row + 1, 0, show="•")
            self.entry_confirm_pass = _ent("••••••••", next_row + 1, 1, show="•")
            next_row += 2

        _lbl("Address (Optional)", next_row, 0, colspan=2)
        self.entry_address = _ent("Residential or dispensary branch address", next_row + 1, 0, colspan=2, val=(self.user_row or {}).get("address"))

        # Fixed Bottom Footer (Status + Save Employee / Reset Form / Cancel)
        footer = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        footer.grid(row=2, column=0, sticky="ew")

        self.lbl_err = ctk.CTkLabel(footer, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11, weight="bold"), anchor="w", wraplength=490)
        self.lbl_err.pack(fill="x", padx=20, pady=(8, 4))
        self.entry_phone.set_error_label(self.lbl_err)

        btn_box = ctk.CTkFrame(footer, fg_color="transparent")
        btn_box.pack(fill="x", padx=20, pady=(0, 14))

        self.btn_save = ctk.CTkButton(
            btn_box,
            text="Save Changes" if self.user_row else "Save Employee",
            height=38,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            font=accessibility_manager.get_font(13, weight="bold"),
            cursor="hand2",
            command=self._save,
        )
        self.btn_save.pack(side="left", fill="x", expand=True, padx=(0, 6))

        if not self.user_row:
            ctk.CTkButton(
                btn_box,
                text="Reset Form",
                width=100,
                height=38,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=self._reset_form,
            ).pack(side="left", padx=4)

        ctk.CTkButton(
            btn_box,
            text="Cancel",
            width=86,
            height=38,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(12),
            command=self.destroy,
        ).pack(side="right", padx=(6, 0))

    def _auto_suggest_username(self, _event=None):
        if self._username_manually_edited or self.user_row:
            return
        raw = self.entry_name.get().strip().lower()
        slug = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")[:24]
        self.entry_username.delete(0, "end")
        if slug:
            self.entry_username.insert(0, slug)

    def _reset_form(self):
        self._username_manually_edited = False
        for ent in (self.entry_name, self.entry_username, self.entry_email, self.entry_phone, self.entry_address):
            ent.delete(0, "end")
        if hasattr(self, "entry_pass"):
            self.entry_pass.delete(0, "end")
            self.entry_confirm_pass.delete(0, "end")
        self.role_var.set("Pharmacist")
        self.status_var.set("Active")
        self.lbl_err.configure(text="")

    def _save(self):
        n = self.entry_name.get().strip()
        e = self.entry_email.get().strip()
        ph = self.entry_phone.get().strip()
        addr = self.entry_address.get().strip() or None
        r = self.ROLE_DISPLAY_TO_KEY.get(self.role_var.get(), "pharmacist")
        is_act = self.status_var.get() == "Active"

        if not n:
            self.lbl_err.configure(text="Full Name is required.", text_color=Theme.DANGER_TEXT)
            return
        if e and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", e):
            self.lbl_err.configure(text="Please enter a valid Email Address.", text_color=Theme.DANGER_TEXT)
            return
        ok_ph, ph, _ = self.entry_phone.validate(required=(not self.user_row))
        if not ok_ph:
            return

        if self.user_row:
            payload: Dict[str, Any] = {
                "full_name": n,
                "email": e or None,
                "phone": ph or None,
                "address": addr,
                "is_active": is_act,
            }
            if str(self.user_row.get("role", "")).lower() != r and self.user_row.get("username") != (self.api_client.current_user or {}).get("username"):
                payload["role"] = r
            self.btn_save.configure(state="disabled", text="Saving...")
            self.lbl_err.configure(text="Saving changes to database...", text_color=Theme.TEXT_MUTED)
            run_in_background(
                lambda: self.api_client.update_user(str(self.user_row["id"]), payload),
                on_success=self._on_done,
                on_error=self._on_err,
            )
            return

        u = self.entry_username.get().strip()
        p = self.entry_pass.get().strip()
        cp = self.entry_confirm_pass.get().strip()
        if not u or len(u) < 3:
            self.lbl_err.configure(text="Username must be at least 3 characters.", text_color=Theme.DANGER_TEXT)
            return
        if not e:
            self.lbl_err.configure(text="Email Address is required.", text_color=Theme.DANGER_TEXT)
            return
        if not ph:
            self.lbl_err.configure(text="Mobile Number is required and must be 10 digits.", text_color=Theme.DANGER_TEXT)
            return
        if len(p) < 6:
            self.lbl_err.configure(text="Password must be at least 6 characters long.", text_color=Theme.DANGER_TEXT)
            return
        if p != cp:
            self.lbl_err.configure(text="Password and Confirm Password do not match.", text_color=Theme.DANGER_TEXT)
            return

        payload = {
            "username": u,
            "full_name": n,
            "email": e,
            "phone": ph,
            "password": p,
            "role": r,
            "address": addr,
            "is_active": is_act,
        }
        self.btn_save.configure(state="disabled", text="Saving Employee...")
        self.lbl_err.configure(text="Saving employee to PostgreSQL...", text_color=Theme.TEXT_MUTED)
        run_in_background(
            lambda: self.api_client.create_user(payload),
            on_success=self._on_done,
            on_error=self._on_err,
        )

    def _on_done(self, saved_user: Dict[str, Any]):
        if self.on_success:
            self.on_success(saved_user)
        self.destroy()

    def _on_err(self, err):
        self.btn_save.configure(state="normal", text="Save Changes" if self.user_row else "Save Employee")
        self.lbl_err.configure(text=f"⚠ {str(err).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)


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
            values=["All Roles", "OWNER", "PHARMACIST", "CASHIER", "INVENTORY_MANAGER", "DELIVERY_PERSONNEL", "CUSTOMER", "SUPPLIER", "SUPER_ADMIN"],
            width=180,
            height=32,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self._render_users(),
        ).pack(side="left")

        self.columns = [
            {"key": "username", "title": "Username", "weight": 2, "align": "w"},
            {"key": "full_name", "title": "Full Name", "weight": 2, "align": "w"},
            {"key": "email", "title": "Email", "weight": 2, "align": "w"},
            {"key": "phone", "title": "Mobile", "weight": 2, "align": "w"},
            {"key": "role", "title": "Role", "weight": 2, "align": "center"},
            {"key": "status", "title": "Status", "weight": 1, "align": "center", "badge": True},
        ]
        actions = [
            {"icon": "View", "width": 50, "command": lambda r: self._view_user(r["_raw"])},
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
                "email": u.get("email") or "—",
                "phone": u.get("phone") or "—",
                "role": role_upper,
                "pharmacy_name": u.get("pharmacy_name", "Global System"),
                "status": "Active" if u.get("is_active") else "Disabled",
                "_raw": u,
            })
        self.table.set_data(rows)

    def _on_employee_saved(self, saved: Dict[str, Any]):
        self.load_users()
        self.lbl_count.configure(
            text=f"✓ Saved employee '{saved.get('full_name') or saved.get('username')}' ({str(saved.get('role', '')).upper()}) to PostgreSQL.",
            text_color=Theme.SUCCESS_TEXT,
        )

    def _view_user(self, u: Dict[str, Any]):
        DetailModal(
            self.winfo_toplevel(),
            title=u.get("full_name") or u.get("username", "Employee"),
            subtitle=f"Role: {str(u.get('role', '')).replace('_', ' ').title()}",
            data_dict={
                "Full Name": u.get("full_name") or "—",
                "Username": u.get("username") or "—",
                "Role": str(u.get("role", "")).upper(),
                "Email": u.get("email") or "—",
                "Mobile": u.get("phone") or "—",
                "Address": u.get("address") or "—",
                "Pharmacy Scope": u.get("pharmacy_name") or "Global System",
                "Status": "Active" if u.get("is_active") else "Disabled",
                "Last Login": str(u.get("last_login") or "Never"),
            },
        )

    def _open_add_modal(self):
        UserModal(self.winfo_toplevel(), self.api_client, on_success=self._on_employee_saved)

    def _open_edit_modal(self, user_row: Dict[str, Any]):
        UserModal(self.winfo_toplevel(), self.api_client, user_row=user_row, on_success=self._on_employee_saved)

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
