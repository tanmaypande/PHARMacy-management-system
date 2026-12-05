import customtkinter as ctk
from typing import Callable, Dict, Any, Optional
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.validated_inputs import MobileNumberEntry
from app.core.validators import validate_email_address
from app.client.api_client import APIClient


class LoginView(ctk.CTkFrame):
    """
    Commercial Healthcare SaaS Authentication View.
    Split-panel enterprise layout (brand highlight panel + clean credential form),
    1-click stakeholder quick-switch demo pills, and tenant-aware patient registration.
    """
    def __init__(self, parent, api_client: APIClient, on_login_success: Callable[[Dict[str, Any]], None]):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.on_login_success = on_login_success

        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        shell = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER
        )
        shell.grid(row=0, column=0, padx=24, pady=24)

        shell.grid_rowconfigure(0, weight=1)

        # Left Brand Column (Deep Medical Navy)
        brand_col = ctk.CTkFrame(
            shell,
            fg_color=Theme.NAVY,
            corner_radius=10,
            width=310
        )
        brand_col.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        brand_col.pack_propagate(False)

        brand_inner = ctk.CTkFrame(brand_col, fg_color="transparent")
        brand_inner.pack(fill="both", expand=True, padx=26, pady=28)

        logo_chip = ctk.CTkFrame(brand_inner, fg_color=Theme.TEAL, width=42, height=42, corner_radius=8)
        logo_chip.pack(anchor="w", pady=(0, 14))
        logo_chip.pack_propagate(False)
        ctk.CTkLabel(
            logo_chip,
            text="TQM",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color="#FFFFFF"
        ).pack(expand=True)

        ctk.CTkLabel(
            brand_inner,
            text="TQM Pharmacy ERP",
            font=accessibility_manager.get_font(20, weight="bold"),
            text_color="#FFFFFF",
            anchor="w"
        ).pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(
            brand_inner,
            text="Multi-tenant clinical dispensing, inventory traceability, financial intelligence, and compliance platform.",
            font=accessibility_manager.get_font(12),
            text_color="#CBD5E1",
            justify="left",
            wraplength=255
        ).pack(anchor="w", pady=(0, 24))

        for feat in [
            "✓  Strict Pharmacy-Scoped RBAC",
            "✓  Expiry & Batch Lot Compliance",
            "✓  High-Speed Counter POS & GST",
            "✓  Real-Time P&L & Audit Ledger",
        ]:
            ctk.CTkLabel(
                brand_inner,
                text=feat,
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color="#E2E8F0",
                anchor="w"
            ).pack(fill="x", pady=4)

        ctk.CTkLabel(
            brand_inner,
            text="Enterprise Security • JWT + PostgreSQL",
            font=accessibility_manager.get_font(10),
            text_color="#94A3B8",
            anchor="w"
        ).pack(side="bottom", anchor="w")

        # Right Auth Column
        auth_col = ctk.CTkFrame(shell, fg_color="transparent", width=480)
        auth_col.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)

        ctk.CTkLabel(
            auth_col,
            text="Sign in to your workspace",
            font=accessibility_manager.get_font(18, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        ).pack(fill="x", pady=(4, 2))

        ctk.CTkLabel(
            auth_col,
            text="Enter your registered username or email and password.",
            font=accessibility_manager.get_font(12),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        ).pack(fill="x", pady=(0, 18))

        ctk.CTkLabel(
            auth_col,
            text="Username or Email",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        ).pack(fill="x", pady=(0, 4))
        self.txt_username = ctk.CTkEntry(
            auth_col,
            placeholder_text="e.g. owner, pharmacist, cashier...",
            height=38,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.txt_username.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            auth_col,
            text="Password",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        ).pack(fill="x", pady=(0, 4))
        self.txt_password = ctk.CTkEntry(
            auth_col,
            placeholder_text="Enter password...",
            show="●",
            height=38,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.txt_password.pack(fill="x", pady=(0, 8))
        self.txt_password.bind("<Return>", lambda _e: self._handle_login())

        self.lbl_error = ctk.CTkLabel(
            auth_col,
            text="",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.DANGER_TEXT,
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.lbl_error.pack(fill="x", pady=(0, 8))

        btn_login = ctk.CTkButton(
            auth_col,
            text="Sign In to TQM ERP →",
            height=40,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(13, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            cursor="hand2",
            command=self._handle_login
        )
        btn_login.pack(fill="x", pady=(0, 14))

        ctk.CTkFrame(auth_col, height=1, fg_color=Theme.DIVIDER).pack(fill="x", pady=8)

        ctk.CTkLabel(
            auth_col,
            text="SECURE ROLE-BASED WORKSPACE ACCESS",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        ).pack(fill="x", pady=(4, 4))

        ctk.CTkLabel(
            auth_col,
            text="Super Admin, Pharmacy Owners, Pharmacists, Cashiers, Inventory Managers & Patients sign in with their assigned credentials.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(fill="x", pady=(0, 12))

        footer_frame = ctk.CTkFrame(auth_col, fg_color="transparent")
        footer_frame.pack(fill="x", pady=(2, 0))
        ctk.CTkButton(
            footer_frame,
            text="New Patient? Register Account →",
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.BLUE,
            border_width=1,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12, weight="bold"),
            cursor="hand2",
            command=self._open_patient_registration
        ).pack(fill="x")

    def _fill_and_login(self, username: str, password: str):
        self.txt_username.delete(0, "end")
        self.txt_username.insert(0, username)
        self.txt_password.delete(0, "end")
        self.txt_password.insert(0, password)
        self.lbl_error.configure(
            text="✓ Patient account registered! Signing in...",
            text_color=Theme.SUCCESS_TEXT,
        )
        self._handle_login()

    def _handle_login(self):
        username = self.txt_username.get().strip()
        password = self.txt_password.get().strip()

        if not username or not password:
            self.lbl_error.configure(text="Please enter both username/email and password.", text_color=Theme.DANGER_TEXT)
            return

        try:
            user_data = self.api_client.login(username, password)
            self.lbl_error.configure(text="", text_color=Theme.DANGER_TEXT)
            self.on_login_success(user_data)
        except Exception as e:
            err_msg = str(e).replace("RuntimeError: ", "")
            if "401" in err_msg or "Invalid" in err_msg:
                self.lbl_error.configure(text="Invalid username/email or password.", text_color=Theme.DANGER_TEXT)
            elif "deactivated" in err_msg.lower() or "inactive" in err_msg.lower() or "suspended" in err_msg.lower():
                self.lbl_error.configure(text="Account or pharmacy is currently suspended.", text_color=Theme.DANGER_TEXT)
            else:
                self.lbl_error.configure(text=f"Authentication error: {err_msg}", text_color=Theme.DANGER_TEXT)

    def _open_patient_registration(self):
        RegisterPatientModal(self.winfo_toplevel(), self.api_client, on_registered=self._fill_and_login)


class RegisterPatientModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_registered: Callable[[str, str], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_registered = on_registered
        self._pharmacy_map: Dict[str, str] = {}
        self._is_submitting = False

        self.title("Patient Self-Registration")
        self.geometry("500x660")
        self.minsize(460, 560)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)
        self.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        scroll.grid(row=0, column=0, sticky="nsew", padx=18, pady=(16, 8))

        ctk.CTkLabel(
            scroll,
            text="Patient Portal Registration",
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", padx=20, pady=(12, 2))
        ctk.CTkLabel(
            scroll,
            text="Create a personal patient account linked to your pharmacy.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        ).pack(anchor="w", padx=20, pady=(0, 12))

        ctk.CTkLabel(
            scroll,
            text="Select Registered Pharmacy *",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", padx=20, pady=(4, 2))
        pharmacy_labels: list[str] = []
        try:
            pharmacies = self.api_client.list_active_pharmacies_public() or []
            for p in pharmacies:
                addr = (p.get("address") or "").strip()
                label = f"{p.get('name', 'Pharmacy')} ({addr})" if addr else str(p.get("name", "Pharmacy"))
                self._pharmacy_map[label] = str(p.get("id", ""))
                pharmacy_labels.append(label)
        except Exception:
            pass
        if not pharmacy_labels:
            pharmacy_labels = ["No active pharmacy available"]

        self.cmb_pharmacy = ctk.CTkOptionMenu(
            scroll,
            values=pharmacy_labels,
            height=34,
            fg_color=Theme.BG_INPUT,
            button_color=Theme.SECONDARY,
            button_hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(12)
        )
        self.cmb_pharmacy.set(pharmacy_labels[0])
        self.cmb_pharmacy.pack(fill="x", padx=20, pady=(0, 6))

        self.txt_name = self._make_field(scroll, "Full Name *", "Patient full name")

        ctk.CTkLabel(
            scroll,
            text="Mobile Number (10 digits) *",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_phone = MobileNumberEntry(
            scroll,
            placeholder_text="10-digit mobile (e.g. 9876543210)",
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12),
            required=True,
            field_label="Mobile number",
        )
        self.txt_phone.pack(fill="x", padx=20, pady=(0, 4))

        self.txt_email = self._make_field(scroll, "Email Address *", "patient@email.com")
        self.txt_address = self._make_field(scroll, "Residential Address", "Street and city")
        self.txt_pwd = self._make_field(scroll, "Password * (min 6 chars)", "Choose secure password", show="●")
        self.txt_confirm_pwd = self._make_field(scroll, "Confirm Password *", "Re-enter password", show="●")

        # Pinned Bottom Footer so Register/Save button is ALWAYS visible
        footer = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=0, border_width=1, border_color=Theme.BORDER)
        footer.grid(row=1, column=0, sticky="ew")

        self.lbl_err = ctk.CTkLabel(
            footer,
            text="",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.DANGER_TEXT,
            anchor="w",
            justify="left",
            wraplength=450,
        )
        self.lbl_err.pack(fill="x", padx=20, pady=(8, 4))
        self.txt_phone.set_error_label(self.lbl_err)

        btn_row = ctk.CTkFrame(footer, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 14))

        self.btn_reg = ctk.CTkButton(
            btn_row,
            text="Save & Register Patient",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(13, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            cursor="hand2",
            command=self._submit
        )
        self.btn_reg.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Cancel",
            width=90,
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(12),
            command=self.destroy
        ).pack(side="right")

    def _make_field(self, parent, label: str, placeholder: str, show: Optional[str] = None):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=20, pady=(4, 2))
        entry = ctk.CTkEntry(
            parent,
            placeholder_text=placeholder,
            height=34,
            show=show,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        entry.pack(fill="x", padx=20, pady=(0, 4))
        return entry

    def _submit(self):
        if self._is_submitting:
            return

        name = self.txt_name.get().strip()
        email = self.txt_email.get().strip()
        address = self.txt_address.get().strip()
        password = self.txt_pwd.get().strip()
        confirm_password = self.txt_confirm_pwd.get().strip()
        pharmacy_label = self.cmb_pharmacy.get()
        pharmacy_id = self._pharmacy_map.get(pharmacy_label)

        if not name:
            self.lbl_err.configure(text="Full name is required.", text_color=Theme.DANGER_TEXT)
            return

        ok_ph, phone, _ = self.txt_phone.validate(required=True)
        if not ok_ph:
            return

        try:
            clean_email = validate_email_address(email, required=True, field_label="Email address").lower()
        except ValueError as exc:
            self.lbl_err.configure(text=str(exc), text_color=Theme.DANGER_TEXT)
            return

        if len(password) < 6:
            self.lbl_err.configure(text="Password must be at least 6 characters long.", text_color=Theme.DANGER_TEXT)
            return
        if password != confirm_password:
            self.lbl_err.configure(text="Password and Confirm Password do not match.", text_color=Theme.DANGER_TEXT)
            return

        if self._pharmacy_map and not pharmacy_id:
            self.lbl_err.configure(text="Please select a valid registered pharmacy.", text_color=Theme.DANGER_TEXT)
            return

        payload: Dict[str, Any] = {
            "name": name,
            "phone": phone,
            "email": clean_email,
            "address": address,
            "password": password
        }
        if pharmacy_id:
            payload["pharmacy_id"] = pharmacy_id

        self._is_submitting = True
        self.btn_reg.configure(state="disabled", text="Registering Patient...")
        self.lbl_err.configure(text="Saving patient registration...", text_color=Theme.TEXT_MUTED)

        run_in_background(
            lambda: self.api_client.register_patient_account(payload),
            on_success=lambda _res: self._on_registered_success(clean_email, password),
            on_error=self._on_registered_error,
            widget=self,
        )

    def _on_registered_success(self, email: str, password: str):
        self._is_submitting = False
        self.lbl_err.configure(text="✓ Patient registered successfully!", text_color=Theme.SUCCESS_TEXT)
        self.destroy()
        self.on_registered(email, password)

    def _on_registered_error(self, err: Exception):
        self._is_submitting = False
        self.btn_reg.configure(state="normal", text="Save & Register Patient")
        self.lbl_err.configure(
            text=f"⚠ {str(err).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )
