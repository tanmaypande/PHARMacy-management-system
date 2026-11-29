import customtkinter as ctk
from typing import Optional
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.components.icon_factory import get_lucide_icon


class EmptyState(ctk.CTkFrame):
    """
    Clean SaaS Empty State widget for data tables, charts, and queues.
    """
    def __init__(
        self,
        master,
        icon: str = "🔍",
        icon_name: Optional[str] = "search",
        title: str = "No Records Found",
        description: str = "There are currently no items matching your criteria.",
        action_text: str = None,
        action_command=None,
        **kwargs
    ):
        super().__init__(master, fg_color="transparent", **kwargs)

        badge = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_MUTED,
            width=52,
            height=52,
            corner_radius=12
        )
        badge.pack(pady=(28, 10))
        badge.pack_propagate(False)

        img = get_lucide_icon(icon_name, "#64748B", "#94A3B8", size=24) if icon_name else None
        if img is not None:
            ctk.CTkLabel(badge, text="", image=img).pack(expand=True)
        else:
            ctk.CTkLabel(
                badge,
                text=icon,
                font=accessibility_manager.get_font(22)
            ).pack(expand=True)

        ctk.CTkLabel(
            self,
            text=title,
            font=accessibility_manager.get_font(14, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(pady=(0, 4))

        ctk.CTkLabel(
            self,
            text=description,
            font=accessibility_manager.get_font(12),
            text_color=Theme.TEXT_MUTED,
            justify="center",
            wraplength=360
        ).pack(pady=(0, 14))

        if action_text and action_command:
            ctk.CTkButton(
                self,
                text=action_text,
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=action_command
            ).pack(pady=(0, 18))
