"""
Error Boundary Card for MediCare TQM Desktop Views.
Prevents broken views or transient API failures from crashing the entire app
or leaving a blank content container.
"""
from typing import Callable, Optional
import customtkinter as ctk
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager


class ErrorBoundaryCard(ctk.CTkFrame):
    def __init__(
        self,
        master,
        module_name: str,
        error_message: str,
        traceback_text: str = "",
        on_retry: Optional[Callable[[], None]] = None,
        on_home: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        super().__init__(master, fg_color=Theme.BG_APP, **kwargs)

        card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.DANGER,
            width=540
        )
        card.place(relx=0.5, rely=0.45, anchor="center")

        ctk.CTkLabel(
            card,
            text="Module Failed to Render",
            font=accessibility_manager.get_font(17, weight="bold"),
            text_color=Theme.DANGER_TEXT
        ).pack(anchor="w", padx=24, pady=(20, 4))

        ctk.CTkLabel(
            card,
            text=f"An error occurred while loading '{module_name}': {error_message}",
            font=accessibility_manager.get_font(12),
            text_color=Theme.TEXT_MAIN,
            wraplength=490,
            justify="left"
        ).pack(anchor="w", padx=24, pady=(0, 10))

        if traceback_text:
            box = ctk.CTkTextbox(
                card,
                height=110,
                width=490,
                fg_color=Theme.BG_MUTED,
                text_color=Theme.TEXT_MUTED,
                font=ctk.CTkFont(family="Consolas", size=10)
            )
            box.pack(padx=24, pady=(0, 14))
            box.insert("1.0", traceback_text.strip()[-1200:])
            box.configure(state="disabled")

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=24, pady=(0, 20))

        if on_retry:
            ctk.CTkButton(
                btn_row,
                text="Retry Module",
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                text_color="#FFFFFF",
                font=accessibility_manager.get_font(12, weight="bold"),
                command=on_retry
            ).pack(side="left", padx=(0, 10))

        if on_home:
            ctk.CTkButton(
                btn_row,
                text="Return to Home",
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=on_home
            ).pack(side="left")
