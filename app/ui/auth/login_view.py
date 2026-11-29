import customtkinter as ctk
from typing import Callable, Dict, Any, Optional
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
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
            text="Enter your credentials or select a demo stakeholder below.",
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
            anchor="w"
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
            text="QUICK STAKEHOLDER DEMO ACCESS",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        ).pack(fill="x", pady=(4, 6))

        pills_frame = ctk.CTkFrame(auth_col, fg_color="transparent")
        pills_frame.pack(fill="x", pady=(0, 12))

        stakeholder_demos = [
            ("👑 Super Admin", "superadmin", "super123"),
            ("🏢 Owner A", "owner", "owner123"),
            ("🏥 Owner B", "owner_b", "owner123"),
            ("💊 Pharmacist", "pharmacist", "pharma123"),
            ("🧾 Cashier", "cashier", "cashier123"),
            ("📦 Inventory", "inventory", "stock123"),
            ("👤 Patient A", "customer", "patient123"),
            ("👥 Patient B", "customer_b", "patient123"),
        ]

        row1 = ctk.CTkFrame(pills_frame, fg_color="transparent")
        row1.pack(fill="x", pady=3)
        row2 = ctk.CTkFrame(pills_frame, fg_color="transparent")
        row2.pack(fill="x", pady=3)

        for i, (title, u, p) in enumerate(stakeholder_demos):
            parent_row = row1 if i < 4 else row2
            btn = ctk.CTkButton(
                parent_row,
                text=title,
                width=110,
                height=30,
                corner_radius=6,
                font=accessibility_manager.get_font(11, weight="bold"),
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                border_width=1,
                border_color=Theme.BORDER,
                cursor="hand2",
                command=lambda user=u, pwd=p: self._fill_and_login(user, pwd)
            )
            btn.pack(side="left", expand=True, fill="x", padx=2)

        footer_frame = ctk.CTkFrame(auth_col, fg_color="transparent")
        footer_frame.pack(fill="x", pady=(2, 0))
        ctk.CTkButton(
            footer_frame,
            text="New Patient? Self-Register Account →",
            fg_color="transparent",
            text_color=Theme.BLUE,
            hover=False,
            font=accessibility_manager.get_font(12, weight="bold"),
            cursor="hand2",
            command=self._open_patient_registration
        ).pack(anchor="w")

    def _fill_and_login(self, username: str, password: str):
        self.txt_username.delete(0, "end")
        self.txt_username.insert(0, username)
        self.txt_password.delete(0, "end")
        self.txt_password.insert(0, password)
        self._handle_login()

    def _handle_login(self):
        username = self.txt_username.get().strip()
        password = self.txt_password.get().strip()

        if not username or not password:
            self.lbl_error.configure(text="Please enter both username and password.")
            return

        try:
            user_data = self.api_client.login(username, password)
            self.lbl_error.configure(text="")
            self.on_login_success(user_data)
        except Exception as e:
            err_msg = str(e)
            if "401" in err_msg or "Invalid" in err_msg:
                self.lbl_error.configure(text="Invalid username or password.")
            elif "deactivated" in err_msg.lower() or "inactive" in err_msg.lower() or "suspended" in err_msg.lower():
                self.lbl_error.configure(text="Account or pharmacy is currently suspended.")
            else:
                self.lbl_error.configure(text=f"Authentication error: {err_msg[:50]}")

    def _open_patient_registration(self):
        RegisterPatientModal(self.winfo_toplevel(), self.api_client, on_registered=self._fill_and_login)


class RegisterPatientModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, on_registered: Callable[[str, str], None]):
        super().__init__(parent)
        self.api_client = api_client
        self.on_registered = on_registered
        self._pharmacy_map: Dict[str, str] = {}

        self.title("Patient Self-Registration")
        self.geometry("460x580")
        self.resizable(False, False)
        self.configure(fg_color=Theme.BG_APP)
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            container,
            text="Patient Portal Registration",
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(anchor="w", padx=26, pady=(18, 2))
        ctk.CTkLabel(
            container,
            text="Create a personal account linked to your preferred pharmacy.",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        ).pack(anchor="w", padx=26, pady=(0, 12))

        ctk.CTkLabel(container, text="Select Registered Pharmacy *", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=26, pady=(4, 2))
        pharmacy_labels: list[str] = []
        try:
            pharmacies = self.api_client.list_active_pharmacies_public() or []
            for p in pharmacies:
                label = f"{p.get('name', 'Pharmacy')} ({p.get('address', '')})".strip()
                self._pharmacy_map[label] = str(p.get("id", ""))
                pharmacy_labels.append(label)
        except Exception:
            pass
        if not pharmacy_labels:
            pharmacy_labels = ["MediCare Central Pharmacy (Default)"]

        self.cmb_pharmacy = ctk.CTkOptionMenu(
            container,
            values=pharmacy_labels,
            height=34,
            fg_color=Theme.BG_INPUT,
            button_color=Theme.SECONDARY,
            button_hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(12)
        )
        self.cmb_pharmacy.set(pharmacy_labels[0])
        self.cmb_pharmacy.pack(fill="x", padx=26, pady=(0, 6))

        self.txt_name = self._make_field(container, "Full Name *", "Patient full name")
        self.txt_phone = self._make_field(container, "Phone Number *", "+91 98765 43210")
        self.txt_email = self._make_field(container, "Email Address *", "patient@email.com")
        self.txt_address = self._make_field(container, "Residential Address", "Street and city")
        self.txt_pwd = self._make_field(container, "Password *", "Choose secure password", show="●")

        self.lbl_err = ctk.CTkLabel(container, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=26, pady=4)

        btn_reg = ctk.CTkButton(
            container,
            text="Complete Patient Registration",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            font=accessibility_manager.get_font(13, weight="bold"),
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            command=self._submit
        )
        btn_reg.pack(fill="x", padx=26, pady=(8, 16))

    def _make_field(self, parent, label: str, placeholder: str, show: Optional[str] = None):
        ctk.CTkLabel(parent, text=label, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w", padx=26, pady=(4, 2))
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
        entry.pack(fill="x", padx=26, pady=(0, 4))
        return entry

    def _submit(self):
        name = self.txt_name.get().strip()
        phone = self.txt_phone.get().strip()
        email = self.txt_email.get().strip()
        address = self.txt_address.get().strip()
        password = self.txt_pwd.get().strip()
        pharmacy_label = self.cmb_pharmacy.get()
        pharmacy_id = self._pharmacy_map.get(pharmacy_label)

        if not name or not phone or not email or not password:
            self.lbl_err.configure(text="Please complete all required fields.")
            return

        try:
            payload: Dict[str, Any] = {
                "name": name,
                "phone": phone,
                "email": email,
                "address": address,
                "password": password
            }
            if pharmacy_id:
                payload["pharmacy_id"] = pharmacy_id
            self.api_client.register_patient_account(payload)
            self.destroy()
            self.on_registered(email, password)
        except Exception as e:
            self.lbl_err.configure(text=str(e)[:50])
