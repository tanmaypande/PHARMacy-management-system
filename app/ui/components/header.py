import tkinter as tk
from typing import Callable, Dict, Optional
import customtkinter as ctk
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.components.dialogs import AlertsModal
from app.ui.components.icon_factory import get_lucide_icon


class UserProfileMenu(ctk.CTkToplevel):
    """Lightweight popover menu anchored below the header user profile chip."""
    def __init__(
        self,
        anchor_widget,
        user_name: str,
        role_title: str,
        pharmacy_name: str,
        on_settings: Optional[Callable[[], None]] = None,
        on_toggle_theme: Optional[Callable[[], None]] = None,
        on_logout: Optional[Callable[[], None]] = None,
    ):
        super().__init__(anchor_widget.winfo_toplevel())
        self.wm_overrideredirect(True)
        self.configure(fg_color=Theme.BG_CARD)

        x = max(20, anchor_widget.winfo_rootx() + anchor_widget.winfo_width() - 230)
        y = anchor_widget.winfo_rooty() + anchor_widget.winfo_height() + 6
        self.wm_geometry(f"230x196+{x}+{y}")

        card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=10,
            border_width=1,
            border_color=Theme.BORDER
        )
        card.pack(fill="both", expand=True)

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(fill="x", padx=14, pady=(12, 8))

        ctk.CTkLabel(
            info,
            text=user_name,
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        ).pack(fill="x")

        sub = f"{role_title} • {pharmacy_name}" if pharmacy_name else role_title
        ctk.CTkLabel(
            info,
            text=sub,
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        ).pack(fill="x")

        ctk.CTkFrame(card, fg_color=Theme.DIVIDER, height=1).pack(fill="x", padx=10, pady=4)

        def _act(fn):
            self.destroy()
            if fn:
                fn()

        for label, cmd, is_danger in [
            ("Preferences & Theme", on_settings, False),
            ("Switch Light / Dark Mode", on_toggle_theme, False),
            ("Sign Out of Session", on_logout, True),
        ]:
            ctk.CTkButton(
                card,
                text=label,
                height=30,
                anchor="w",
                corner_radius=6,
                fg_color="transparent",
                hover_color=Theme.DANGER_BG if is_danger else Theme.SECONDARY_HOVER,
                text_color=Theme.DANGER_TEXT if is_danger else Theme.TEXT_MAIN,
                font=accessibility_manager.get_font(11, weight="bold" if is_danger else "normal"),
                command=lambda f=cmd: _act(f)
            ).pack(fill="x", padx=8, pady=2)

        self._close_after_id = None
        self.bind("<FocusOut>", self._schedule_close)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.focus_set()

    def _schedule_close(self, _e=None):
        if self._close_after_id:
            try:
                self.after_cancel(self._close_after_id)
            except Exception:
                pass
        try:
            self._close_after_id = self.after(100, self._safe_close)
        except Exception:
            self._close_after_id = None

    def _safe_close(self):
        self._close_after_id = None
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass

    def destroy(self):
        if getattr(self, "_close_after_id", None):
            try:
                self.after_cancel(self._close_after_id)
            except Exception:
                pass
            self._close_after_id = None
        super().destroy()


class TopHeader(ctk.CTkFrame):
    """
    Compact Commercial Healthcare SaaS Top Navigation Bar.
    Includes:
    - Sidebar collapse toggle
    - Breadcrumb navigation & crisp module title
    - Global search field (Ctrl+F)
    - Role-scoped Quick Action menu
    - Notification bell with badge
    - Pharmacy workspace pill
    - Theme toggle + User Profile Dropdown + Sign Out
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
        on_open_settings=None,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=Theme.BG_CARD,
            height=58,
            corner_radius=0,
            border_width=0,
            **kwargs
        )
        self.api_client = api_client
        self.on_toggle_theme = on_toggle_theme
        self.on_toggle_sidebar = on_toggle_sidebar
        self.on_search = on_search
        self.on_logout = on_logout
        self.on_open_settings = on_open_settings
        self.current_alerts = []
        self._quick_actions: Dict[str, Callable[[], None]] = {}
        self._current_user_meta = {"name": "User", "role": "Staff", "pharmacy": ""}

        self.pack_propagate(False)
        self._build_header(title, subtitle)

    def _build_header(self, title: str, subtitle: str):
        # Main horizontal strip + 1px bottom divider
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="both", expand=True)
        ctk.CTkFrame(self, fg_color=Theme.BORDER, height=1).pack(side="bottom", fill="x")

        # Left Box: Collapse Toggle & Breadcrumb + Page Title
        left_box = ctk.CTkFrame(bar, fg_color="transparent")
        left_box.pack(side="left", padx=(14, 12), pady=8)

        if self.on_toggle_sidebar:
            self.btn_collapse = ctk.CTkButton(
                left_box,
                text="☰",
                width=34,
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.TEXT_MAIN,
                font=accessibility_manager.get_font(15, weight="bold"),
                cursor="hand2",
                command=self.on_toggle_sidebar
            )
            self.btn_collapse.pack(side="left", padx=(0, 12))

        titles_box = ctk.CTkFrame(left_box, fg_color="transparent")
        titles_box.pack(side="left")

        self.lbl_sub = ctk.CTkLabel(
            titles_box,
            text=f"TQM ERP  /  {subtitle}",
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        )
        self.lbl_sub.pack(anchor="w")

        self.lbl_title = ctk.CTkLabel(
            titles_box,
            text=title,
            font=accessibility_manager.get_font(15, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.lbl_title.pack(anchor="w")

        # Right Box: Pharmacy Pill, Global Search, Quick Action, Alerts, Health, Theme, User
        right_box = ctk.CTkFrame(bar, fg_color="transparent")
        right_box.pack(side="right", padx=14, pady=8)

        # Pharmacy context pill
        self.pharmacy_pill = ctk.CTkFrame(
            right_box,
            fg_color=Theme.PRIMARY_LIGHT,
            corner_radius=Theme.RADIUS_BADGE,
            border_width=1,
            border_color=Theme.BORDER,
            height=32
        )
        self.lbl_pharmacy_ctx = ctk.CTkLabel(
            self.pharmacy_pill,
            text="MediCare Central",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.PRIMARY
        )
        self.lbl_pharmacy_ctx.pack(padx=10, pady=4)

        # Global Search Field
        search_box = ctk.CTkFrame(right_box, fg_color="transparent")
        search_box.pack(side="left", padx=(8, 8))

        self.search_entry = ctk.CTkEntry(
            search_box,
            placeholder_text="🔍 Search (Ctrl+F)...",
            width=190,
            height=32,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(11)
        )
        self._search_after_id = None
        self.search_entry.pack(side="left", padx=(0, 3))
        self.search_entry.bind("<Return>", self._handle_search)
        self.search_entry.bind("<KeyRelease>", self._schedule_search)
        self.search_entry.bind("<Destroy>", self._cancel_search, add="+")

        self.btn_clear_search = ctk.CTkButton(
            search_box,
            text="✕",
            width=26,
            height=32,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MUTED,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._clear_search
        )
        self.btn_clear_search.pack(side="right")

        # Quick Action Menu
        self._qa_var = ctk.StringVar(value="⚡ Quick Action")
        self.opt_quick_action = ctk.CTkOptionMenu(
            right_box,
            variable=self._qa_var,
            values=["⚡ Quick Action"],
            width=130,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.NAVY,
            button_color=Theme.NAVY,
            button_hover_color=Theme.BG_BANNER_ACCENT,
            text_color="#FFFFFF",
            dropdown_fg_color=Theme.BG_CARD,
            dropdown_hover_color=Theme.BG_MUTED,
            dropdown_text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._handle_quick_action
        )

        # Notification Bell with Badge
        bell_img = get_lucide_icon("bell", "#172B4D", "#F1F5F9", size=14)
        self.btn_bell = ctk.CTkButton(
            right_box,
            text="0" if bell_img else "🔔 0",
            image=bell_img,
            compound="left",
            width=50,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(11, weight="bold"),
            cursor="hand2",
            command=self._show_alerts
        )
        self.btn_bell.pack(side="left", padx=(0, 6))

        # Compact Live Health Dot Pill
        self.health_pill = ctk.CTkFrame(
            right_box,
            fg_color=Theme.BG_MUTED,
            corner_radius=Theme.RADIUS_BADGE,
            height=32
        )
        self.health_pill.pack(side="left", padx=(0, 6))

        self.lbl_health = ctk.CTkLabel(
            self.health_pill,
            text="● API Online",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.SUCCESS_TEXT
        )
        self.lbl_health.pack(padx=9, pady=5)

        # Theme Switcher Button
        current_mode = accessibility_manager.config.get("appearance_mode", "light")
        theme_icon = "🌙" if current_mode == "light" else "☀️"
        self.btn_theme = ctk.CTkButton(
            right_box,
            text=theme_icon,
            width=34,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(13, weight="bold"),
            cursor="hand2",
            command=self._handle_theme_toggle
        )
        self.btn_theme.pack(side="left", padx=(0, 6))

        # Keep Hotkeys button lightweight
        self.btn_shortcuts = ctk.CTkButton(
            right_box,
            text="?",
            width=30,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(12, weight="bold"),
            cursor="hand2",
            command=self._show_shortcuts
        )
        self.btn_shortcuts.pack(side="left", padx=(0, 8))

        # User Profile Chip (clickable dropdown)
        self.user_card = ctk.CTkFrame(
            right_box,
            fg_color=Theme.BG_MUTED,
            corner_radius=Theme.RADIUS_BUTTON,
            border_width=1,
            border_color=Theme.BORDER,
            height=34
        )
        self.user_card.pack(side="left")

        self.lbl_avatar = ctk.CTkLabel(
            self.user_card,
            text="🧑‍⚕️",
            font=accessibility_manager.get_font(14)
        )
        self.lbl_avatar.pack(side="left", padx=(8, 4), pady=3)

        user_info = ctk.CTkFrame(self.user_card, fg_color="transparent")
        user_info.pack(side="left", padx=(2, 8), pady=2)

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
            font=accessibility_manager.get_font(9),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_user_role.pack(anchor="w")

        for w in (self.user_card, self.lbl_avatar, user_info, self.lbl_user_name, self.lbl_user_role):
            w.bind("<Button-1>", lambda _e: self._open_profile_menu(), add="+")

        # Direct Logout Button
        if self.on_logout:
            self.btn_logout = ctk.CTkButton(
                right_box,
                text="Logout",
                width=64,
                height=32,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.DANGER_BG,
                hover_color=Theme.DANGER_HOVER,
                text_color=Theme.DANGER_TEXT,
                font=accessibility_manager.get_font(11, weight="bold"),
                cursor="hand2",
                command=self.on_logout
            )
            self.btn_logout.pack(side="left", padx=(6, 0))

    def set_quick_actions(self, actions_map: Dict[str, Callable[[], None]]):
        self._quick_actions = dict(actions_map or {})
        if self._quick_actions:
            values = ["⚡ Quick Action"] + list(self._quick_actions.keys())
            self.opt_quick_action.configure(values=values)
            self._qa_var.set("⚡ Quick Action")
            self.opt_quick_action.pack(side="left", padx=(0, 8), before=self.btn_bell)
        else:
            self.opt_quick_action.pack_forget()

    def _handle_quick_action(self, choice: str):
        self._qa_var.set("⚡ Quick Action")
        fn = self._quick_actions.get(choice)
        if fn:
            fn()

    def _open_profile_menu(self):
        UserProfileMenu(
            self.user_card,
            user_name=self._current_user_meta["name"],
            role_title=self._current_user_meta["role"],
            pharmacy_name=self._current_user_meta["pharmacy"],
            on_settings=self.on_open_settings,
            on_toggle_theme=self._handle_theme_toggle,
            on_logout=self.on_logout,
        )

    def set_user_info(
        self,
        name: str,
        role_title: str,
        avatar_icon: str = "🧑‍⚕️",
        pharmacy_name: str = ""
    ):
        self._current_user_meta = {
            "name": name,
            "role": role_title,
            "pharmacy": pharmacy_name,
        }
        if hasattr(self, "lbl_avatar"):
            self.lbl_avatar.configure(text=avatar_icon)
        if hasattr(self, "lbl_user_name"):
            self.lbl_user_name.configure(text=name)
        if hasattr(self, "lbl_user_role"):
            subtitle = f"{role_title} • {pharmacy_name}" if pharmacy_name else role_title
            self.lbl_user_role.configure(text=subtitle)
        if hasattr(self, "lbl_pharmacy_ctx"):
            if pharmacy_name:
                self.lbl_pharmacy_ctx.configure(text=f"🏥 {pharmacy_name}")
                if not self.pharmacy_pill.winfo_ismapped():
                    self.pharmacy_pill.pack(side="left", padx=(0, 6), before=self.search_entry.master)
            else:
                self.pharmacy_pill.pack_forget()

    def set_user_visible(self, visible: bool):
        if hasattr(self, "user_card"):
            if visible:
                self.user_card.pack(side="left")
            else:
                self.user_card.pack_forget()
                self.pharmacy_pill.pack_forget()
                self.opt_quick_action.pack_forget()
        if hasattr(self, "btn_logout"):
            if visible:
                self.btn_logout.pack(side="left", padx=(6, 0))
            else:
                self.btn_logout.pack_forget()

    def set_title(self, title: str, subtitle: str, role_label: Optional[str] = None):
        self.lbl_title.configure(text=title)
        if role_label:
            self.lbl_sub.configure(text=f"TQM ERP  /  {role_label}  /  {title}")
        else:
            self.lbl_sub.configure(text=f"TQM ERP  /  {subtitle}")

    def update_health_status(self, is_online: bool, is_db_connected: bool):
        if is_online and is_db_connected:
            self.lbl_health.configure(text="● API Online", text_color=Theme.SUCCESS_TEXT)
        elif is_online and not is_db_connected:
            self.lbl_health.configure(text="● DB Issue", text_color=Theme.WARNING_TEXT)
        else:
            self.lbl_health.configure(text="● Offline", text_color=Theme.DANGER_TEXT)

    def set_alerts(self, alerts: list):
        self.current_alerts = alerts or []
        count = sum(1 for a in self.current_alerts if not a.get("is_read", False)) if any("is_read" in a for a in self.current_alerts if isinstance(a, dict)) else len(self.current_alerts)
        self.update_unread_count(count)

    def update_unread_count(self, count: int):
        if count > 0:
            self.btn_bell.configure(
                text=f"{count}",
                fg_color=Theme.WARNING_BG,
                text_color=Theme.WARNING_TEXT
            )
        else:
            self.btn_bell.configure(
                text="0",
                fg_color=Theme.SECONDARY,
                text_color=Theme.SECONDARY_TEXT
            )

    def refresh_notifications(self):
        if not self.api_client or not getattr(self.api_client, "auth_token", None):
            return
        try:
            rows = self.api_client.list_notifications(unread_only=False, sync=False) or []
            self.set_alerts(rows)
        except Exception:
            pass

    def _show_alerts(self):
        AlertsModal(
            self.winfo_toplevel(),
            alerts=self.current_alerts,
            api_client=self.api_client,
            on_changed=self.refresh_notifications,
        )

    def _show_shortcuts(self):
        from app.ui.components.dialogs import ShortcutsModal
        ShortcutsModal(self.winfo_toplevel())

    def _cancel_search(self, _e=None):
        if getattr(self, "_search_after_id", None):
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
            self._search_after_id = None

    def _schedule_search(self, _e=None):
        self._cancel_search()
        try:
            self._search_after_id = self.after(150, self._handle_search)
        except Exception:
            self._search_after_id = None

    def _handle_search(self, event=None):
        self._search_after_id = None
        if not self.winfo_exists():
            return
        query = self.search_entry.get().strip()
        if self.on_search:
            self.on_search(query)

    def _clear_search(self):
        self._cancel_search()
        self.search_entry.delete(0, "end")
        if self.on_search:
            self.on_search("")
        self.search_entry.focus_set()

    def _handle_theme_toggle(self):
        accessibility_manager.toggle_mode()
        current_mode = accessibility_manager.config.get("appearance_mode", "light")
        self.btn_theme.configure(text="🌙" if current_mode == "light" else "☀️")
        if self.on_toggle_theme and self.on_toggle_theme not in accessibility_manager.listeners:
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
