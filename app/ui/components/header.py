import customtkinter as ctk
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.components.dialogs import AlertsModal


class TopHeader(ctk.CTkFrame):
    """
    Polished Healthcare SaaS Top Header Bar.
    Contains:
    - Sidebar collapse/expand toggle button
    - Dynamic page title and breadcrumbs
    - Quick search bar
    - Alert notifications bell with unread badge counter
    - Live database health pill
    - Theme toggle switch
    - Dr. Pharmacist profile card
    """
    def __init__(
        self,
        master,
        title: str = "Dashboard",
        subtitle: str = "Pharmacy Operational Management",
        api_client=None,
        on_toggle_theme=None,
        on_toggle_sidebar=None,
        on_search=None,
        on_logout=None,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=Theme.BG_CARD,
            height=66,
            corner_radius=0,
            border_width=0,
            **kwargs
        )
        self.api_client = api_client
        self.on_toggle_theme = on_toggle_theme
        self.on_toggle_sidebar = on_toggle_sidebar
        self.on_search = on_search
        self.on_logout = on_logout
        self.current_alerts = []

        self.pack_propagate(False)
        self._build_header(title, subtitle)

    def _build_header(self, title: str, subtitle: str):
        # Left Box: Collapse Toggle & Page Titles
        left_box = ctk.CTkFrame(self, fg_color="transparent")
        left_box.pack(side="left", padx=(16, 20), pady=10)

        # 1. Sidebar Toggle Button
        if self.on_toggle_sidebar:
            self.btn_collapse = ctk.CTkButton(
                left_box,
                text="☰",
                width=38,
                height=38,
                corner_radius=8,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.TEXT_MAIN,
                font=accessibility_manager.get_font(16, weight="bold"),
                cursor="hand2",
                command=self.on_toggle_sidebar
            )
            self.btn_collapse.pack(side="left", padx=(0, 14))

        titles_box = ctk.CTkFrame(left_box, fg_color="transparent")
        titles_box.pack(side="left")

        self.lbl_title = ctk.CTkLabel(
            titles_box,
            text=title,
            font=accessibility_manager.get_font(17, weight="bold"),
            text_color=Theme.TEXT_MAIN
        )
        self.lbl_title.pack(anchor="w")

        self.lbl_sub = ctk.CTkLabel(
            titles_box,
            text=f"MediCare PMS  /  {subtitle}",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_sub.pack(anchor="w")

        # Right Box: Global Search, Alerts Bell, Health Pill, Theme Switch, Profile
        right_box = ctk.CTkFrame(self, fg_color="transparent")
        right_box.pack(side="right", padx=16, pady=12)

        # 2. Search Field Box with Clear Button
        search_box = ctk.CTkFrame(right_box, fg_color="transparent")
        search_box.pack(side="left", padx=(0, 10))

        self.search_entry = ctk.CTkEntry(
            search_box,
            placeholder_text="🔍 Search (Ctrl+F)...",
            width=210,
            height=34,
            corner_radius=8,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.search_entry.pack(side="left", padx=(0, 4))
        self.search_entry.bind("<Return>", self._handle_search)
        self.search_entry.bind("<KeyRelease>", self._handle_search)

        self.btn_clear_search = ctk.CTkButton(
            search_box,
            text="✕",
            width=28,
            height=34,
            corner_radius=8,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MUTED,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._clear_search
        )
        self.btn_clear_search.pack(side="right")

        # 3. Notification Bell with Badge
        self.btn_bell = ctk.CTkButton(
            right_box,
            text="🔔 0",
            width=54,
            height=34,
            corner_radius=8,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._show_alerts
        )
        self.btn_bell.pack(side="left", padx=(0, 10))

        # 4. System Health Pill
        self.health_pill = ctk.CTkFrame(
            right_box,
            fg_color=Theme.BG_MUTED,
            corner_radius=8,
            height=34
        )
        self.health_pill.pack(side="left", padx=(0, 10))

        self.lbl_health = ctk.CTkLabel(
            self.health_pill,
            text="● API Online",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.SUCCESS_TEXT
        )
        self.lbl_health.pack(padx=10, pady=6)

        # 5. Theme Switcher Button (☀️ / 🌙)
        current_mode = accessibility_manager.config.get("appearance_mode", "light")
        theme_icon = "🌙 Dark" if current_mode == "light" else "☀️ Light"
        self.btn_theme = ctk.CTkButton(
            right_box,
            text=theme_icon,
            width=76,
            height=34,
            corner_radius=8,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._handle_theme_toggle
        )
        self.btn_theme.pack(side="left", padx=(0, 8))

        # 6. Shortcuts Help Button (⌨)
        self.btn_shortcuts = ctk.CTkButton(
            right_box,
            text="⌨ Hotkeys (F1)",
            width=96,
            height=34,
            corner_radius=8,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            cursor="hand2",
            command=self._show_shortcuts
        )
        self.btn_shortcuts.pack(side="left", padx=(0, 12))

        # 6. User Profile Card
        self.user_card = ctk.CTkFrame(
            right_box,
            fg_color=Theme.BG_MUTED,
            corner_radius=8,
            height=36
        )
        self.user_card.pack(side="left")

        self.lbl_avatar = ctk.CTkLabel(
            self.user_card,
            text="🧑‍⚕️",
            font=accessibility_manager.get_font(15)
        )
        self.lbl_avatar.pack(side="left", padx=(8, 4), pady=4)

        user_info = ctk.CTkFrame(self.user_card, fg_color="transparent")
        user_info.pack(side="left", padx=(2, 10), pady=4)

        self.lbl_user_name = ctk.CTkLabel(
            user_info,
            text="Dr. Pharmacist",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN
        )
        self.lbl_user_name.pack(anchor="w")

        self.lbl_user_role = ctk.CTkLabel(
            user_info,
            text="Admin Staff",
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_user_role.pack(anchor="w")

        # 7. Logout Button
        if self.on_logout:
            self.btn_logout = ctk.CTkButton(
                right_box,
                text="🚪 Logout",
                width=78,
                height=34,
                corner_radius=8,
                fg_color=Theme.DANGER_BG,
                hover_color=Theme.DANGER_HOVER,
                text_color=Theme.DANGER_TEXT,
                font=accessibility_manager.get_font(11, weight="bold"),
                cursor="hand2",
                command=self.on_logout
            )
            self.btn_logout.pack(side="left", padx=(8, 0))

    def set_user_info(
        self,
        name: str,
        role_title: str,
        avatar_icon: str = "🧑‍⚕️",
        pharmacy_name: str = ""
    ):
        if hasattr(self, "lbl_avatar"):
            self.lbl_avatar.configure(text=avatar_icon)
        if hasattr(self, "lbl_user_name"):
            self.lbl_user_name.configure(text=name)
        if hasattr(self, "lbl_user_role"):
            subtitle = f"{role_title} • {pharmacy_name}" if pharmacy_name else role_title
            self.lbl_user_role.configure(text=subtitle)

    def set_user_visible(self, visible: bool):
        if hasattr(self, "user_card"):
            if visible:
                self.user_card.pack(side="left")
            else:
                self.user_card.pack_forget()
        if hasattr(self, "btn_logout"):
            if visible:
                self.btn_logout.pack(side="left", padx=(8, 0))
            else:
                self.btn_logout.pack_forget()

    def set_title(self, title: str, subtitle: str):
        self.lbl_title.configure(text=title)
        self.lbl_sub.configure(text=f"MediCare PMS  /  {subtitle}")

    def update_health_status(self, is_online: bool, is_db_connected: bool):
        if is_online and is_db_connected:
            self.lbl_health.configure(text="● API & DB Online", text_color=Theme.SUCCESS_TEXT)
        elif is_online and not is_db_connected:
            self.lbl_health.configure(text="● DB Degraded", text_color=Theme.WARNING_TEXT)
        else:
            self.lbl_health.configure(text="● Backend Offline", text_color=Theme.DANGER_TEXT)

    def set_alerts(self, alerts: list):
        self.current_alerts = alerts or []
        count = len(self.current_alerts)
        if count > 0:
            self.btn_bell.configure(
                text=f"🔔 {count}",
                fg_color=Theme.WARNING_BG,
                text_color=Theme.WARNING_TEXT
            )
        else:
            self.btn_bell.configure(
                text="🔔 0",
                fg_color=Theme.SECONDARY,
                text_color=Theme.SECONDARY_TEXT
            )

    def _show_alerts(self):
        AlertsModal(self.winfo_toplevel(), alerts=self.current_alerts)

    def _show_shortcuts(self):
        from app.ui.components.dialogs import ShortcutsModal
        ShortcutsModal(self.winfo_toplevel())

    def _handle_search(self, event=None):
        query = self.search_entry.get().strip()
        if self.on_search:
            self.on_search(query)

    def _clear_search(self):
        self.search_entry.delete(0, "end")
        if self.on_search:
            self.on_search("")
        self.search_entry.focus_set()

    def _handle_theme_toggle(self):
        accessibility_manager.toggle_mode()
        current_mode = accessibility_manager.config.get("appearance_mode", "light")
        self.btn_theme.configure(text="🌙 Dark" if current_mode == "light" else "☀️ Light")
        if self.on_toggle_theme:
            self.on_toggle_theme("theme")

    def update_sidebar_button(self, is_collapsed: bool):
        if hasattr(self, "btn_collapse"):
            if is_collapsed:
                self.btn_collapse.configure(
                    fg_color=Theme.PRIMARY,
                    hover_color=Theme.PRIMARY_HOVER,
                    text_color="#FFFFFF"
                )
            else:
                self.btn_collapse.configure(
                    fg_color=Theme.SECONDARY,
                    hover_color=Theme.SECONDARY_HOVER,
                    text_color=Theme.TEXT_MAIN
                )
