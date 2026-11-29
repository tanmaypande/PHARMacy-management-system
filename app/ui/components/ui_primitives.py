"""
Reusable SaaS UI Primitives for TQM Pharmacy Management System:
- PageHeader: Clean heading, short description, primary & secondary actions
- SectionCard: Unified 1px-bordered card container with optional title bar
- SearchBar: Debounced search field with clear button
- FilterDropdown: Labeled dropdown filter
- FormField: Labeled input with required indicator & inline validation
- LoadingSkeleton: Crisp skeleton placeholder rows
- Tooltip: Zero-focus hover tooltip for collapsed sidebar rail
- ResponsiveGrid: Debounced width-aware grid reflow helper
"""
from typing import Optional, Callable, List, Sequence
import customtkinter as ctk
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.components.icon_factory import get_lucide_icon


class Tooltip:
    """Lightweight borderless hover tooltip bound safely to any Tk/CTk widget."""
    def __init__(self, widget, text: str, enabled_fn: Optional[Callable[[], bool]] = None):
        self.widget = widget
        self.text = text
        self.enabled_fn = enabled_fn
        self._tip_win: Optional[ctk.CTkToplevel] = None
        self._after_id = None

        widget.bind("<Enter>", self._schedule_show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def set_text(self, text: str):
        self.text = text

    def _schedule_show(self, _event=None):
        if self.enabled_fn and not self.enabled_fn():
            return
        self._cancel()
        self._after_id = self.widget.after(160, self._show)

    def _show(self):
        if not self.text or self._tip_win is not None:
            return
        try:
            x = self.widget.winfo_rootx() + self.widget.winfo_width() + 8
            y = self.widget.winfo_rooty() + max(0, (self.widget.winfo_height() - 26) // 2)
            win = ctk.CTkToplevel(self.widget)
            win.wm_overrideredirect(True)
            win.wm_geometry(f"+{x}+{y}")
            try:
                win.attributes("-topmost", True)
            except Exception:
                pass
            lbl = ctk.CTkLabel(
                win,
                text=f"  {self.text}  ",
                fg_color=Theme.NAVY,
                text_color="#FFFFFF",
                corner_radius=6,
                height=26,
                font=accessibility_manager.get_font(11, weight="bold")
            )
            lbl.pack()
            self._tip_win = win
        except Exception:
            self._tip_win = None

    def _cancel(self):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _hide(self, _event=None):
        self._cancel()
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None


class PageHeader(ctk.CTkFrame):
    """Consistent SaaS Page Title + Subtitle + Action Button Bar."""
    def __init__(
        self,
        master,
        title: str,
        subtitle: str = "",
        primary_text: Optional[str] = None,
        primary_command: Optional[Callable[[], None]] = None,
        on_refresh: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        super().__init__(master, fg_color="transparent", **kwargs)

        left = ctk.CTkFrame(self, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)

        self.lbl_title = ctk.CTkLabel(
            left,
            text=title,
            font=accessibility_manager.get_font(18, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.lbl_title.pack(anchor="w")

        if subtitle:
            self.lbl_sub = ctk.CTkLabel(
                left,
                text=subtitle,
                font=accessibility_manager.get_font(12),
                text_color=Theme.TEXT_MUTED,
                anchor="w"
            )
            self.lbl_sub.pack(anchor="w", pady=(1, 0))

        self.actions_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.actions_frame.pack(side="right")

        if on_refresh:
            self.btn_refresh = ctk.CTkButton(
                self.actions_frame,
                text="↻ Refresh",
                width=88,
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.SECONDARY_TEXT,
                font=accessibility_manager.get_font(12, weight="bold"),
                cursor="hand2",
                command=on_refresh
            )
            self.btn_refresh.pack(side="left", padx=(0, 8))

        if primary_text and primary_command:
            self.btn_primary = ctk.CTkButton(
                self.actions_frame,
                text=primary_text,
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                text_color=Theme.PRIMARY_TEXT,
                font=accessibility_manager.get_font(12, weight="bold"),
                cursor="hand2",
                command=primary_command
            )
            self.btn_primary.pack(side="left")

    def add_secondary_button(self, text: str, command: Callable[[], None], width: int = 110) -> ctk.CTkButton:
        btn = ctk.CTkButton(
            self.actions_frame,
            text=text,
            width=width,
            height=34,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(12, weight="bold"),
            cursor="hand2",
            command=command
        )
        btn.pack(side="left", padx=(0, 8))
        return btn


class SectionCard(ctk.CTkFrame):
    """Unified bordered card container with optional header row."""
    def __init__(
        self,
        master,
        title: Optional[str] = None,
        subtitle: Optional[str] = None,
        action_text: Optional[str] = None,
        action_command: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
            **kwargs
        )
        if title:
            hdr = ctk.CTkFrame(self, fg_color="transparent")
            hdr.pack(fill="x", padx=16, pady=(14, 8))

            t_col = ctk.CTkFrame(hdr, fg_color="transparent")
            t_col.pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                t_col,
                text=title,
                font=accessibility_manager.get_font(13, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w"
            ).pack(anchor="w")

            if subtitle:
                ctk.CTkLabel(
                    t_col,
                    text=subtitle,
                    font=accessibility_manager.get_font(11),
                    text_color=Theme.TEXT_MUTED,
                    anchor="w"
                ).pack(anchor="w")

            if action_text and action_command:
                ctk.CTkButton(
                    hdr,
                    text=action_text,
                    height=28,
                    corner_radius=6,
                    fg_color=Theme.SECONDARY,
                    hover_color=Theme.SECONDARY_HOVER,
                    text_color=Theme.SECONDARY_TEXT,
                    font=accessibility_manager.get_font(11, weight="bold"),
                    command=action_command
                ).pack(side="right")

            ctk.CTkFrame(self, fg_color=Theme.DIVIDER, height=1).pack(fill="x", padx=16, pady=(0, 8))

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=16, pady=(0, 14))


class SearchBar(ctk.CTkFrame):
    """Debounced search field with clean clear button."""
    def __init__(
        self,
        master,
        placeholder: str = "Search records...",
        on_change: Optional[Callable[[str], None]] = None,
        width: int = 260,
        **kwargs
    ):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.on_change = on_change
        self._after_id = None

        self.entry = ctk.CTkEntry(
            self,
            placeholder_text=placeholder,
            width=width,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<KeyRelease>", self._schedule)
        self.entry.bind("<Return>", self._fire_now)
        self.bind("<Destroy>", self._cancel, add="+")

        self.btn_clear = ctk.CTkButton(
            self,
            text="✕",
            width=28,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MUTED,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self.clear
        )
        self.btn_clear.pack(side="left", padx=(4, 0))

    def get(self) -> str:
        return self.entry.get().strip()

    def clear(self):
        self.entry.delete(0, "end")
        if self.on_change:
            self.on_change("")

    def _cancel(self, _e=None):
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _schedule(self, _e=None):
        self._cancel()
        self._after_id = self.after(140, self._fire_now)

    def _fire_now(self, _e=None):
        self._after_id = None
        if not self.winfo_exists():
            return
        if self.on_change:
            self.on_change(self.get())


class FilterDropdown(ctk.CTkFrame):
    """Clean labeled option menu for table and chart filtering."""
    def __init__(
        self,
        master,
        label: str,
        values: List[str],
        on_change: Optional[Callable[[str], None]] = None,
        width: int = 140,
        **kwargs
    ):
        super().__init__(master, fg_color="transparent", **kwargs)
        ctk.CTkLabel(
            self,
            text=label,
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MUTED
        ).pack(side="left", padx=(0, 6))

        self.var = ctk.StringVar(value=values[0] if values else "All")
        self.menu = ctk.CTkOptionMenu(
            self,
            variable=self.var,
            values=values,
            width=width,
            height=34,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            button_color=Theme.SECONDARY,
            button_hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(12),
            command=on_change
        )
        self.menu.pack(side="left")

    def get(self) -> str:
        return self.var.get()

    def set(self, value: str):
        self.var.set(value)


class FormField(ctk.CTkFrame):
    """Standardized SaaS Form Field with required marker and inline validation."""
    def __init__(
        self,
        master,
        label: str,
        required: bool = False,
        placeholder: str = "",
        show: Optional[str] = None,
        initial_value: str = "",
        **kwargs
    ):
        super().__init__(master, fg_color="transparent", **kwargs)

        lbl_row = ctk.CTkFrame(self, fg_color="transparent")
        lbl_row.pack(fill="x", pady=(0, 3))

        ctk.CTkLabel(
            lbl_row,
            text=label,
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.TEXT_MAIN
        ).pack(side="left")

        if required:
            ctk.CTkLabel(
                lbl_row,
                text=" *",
                font=accessibility_manager.get_font(12, weight="bold"),
                text_color=Theme.DANGER_TEXT
            ).pack(side="left")

        self.entry = ctk.CTkEntry(
            self,
            placeholder_text=placeholder,
            show=show,
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.entry.pack(fill="x")
        if initial_value:
            self.entry.insert(0, str(initial_value))

        self.entry.bind("<FocusIn>", lambda _e: self.entry.configure(border_color=Theme.BORDER_FOCUS), add="+")
        self.entry.bind("<FocusOut>", lambda _e: self.entry.configure(border_color=Theme.BORDER), add="+")

        self.lbl_error = ctk.CTkLabel(
            self,
            text="",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.DANGER_TEXT,
            anchor="w"
        )

    def get(self) -> str:
        return self.entry.get().strip()

    def set(self, value: str):
        self.entry.delete(0, "end")
        if value:
            self.entry.insert(0, str(value))

    def show_error(self, message: str):
        self.entry.configure(border_color=Theme.DANGER)
        self.lbl_error.configure(text=message)
        if not self.lbl_error.winfo_ismapped():
            self.lbl_error.pack(fill="x", pady=(2, 0))

    def clear_error(self):
        self.entry.configure(border_color=Theme.BORDER)
        if self.lbl_error.winfo_ismapped():
            self.lbl_error.pack_forget()


class LoadingSkeleton(ctk.CTkFrame):
    """Non-animated neutral placeholder rows displayed during initial HTTP fetch."""
    def __init__(self, master, rows: int = 5, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        for i in range(rows):
            bar = ctk.CTkFrame(
                self,
                fg_color=Theme.BG_MUTED,
                height=34,
                corner_radius=6
            )
            bar.pack(fill="x", padx=8, pady=4)


class ResponsiveGrid:
    """Packs or grids a list of child cards responsively across desktop/laptop/narrow widths."""
    def __init__(self, container: ctk.CTkFrame, widgets: Sequence[ctk.CTkBaseClass], max_cols: int = 4):
        self.container = container
        self.widgets = list(widgets)
        self.max_cols = max_cols
        self._last_cols = None
        self.apply_columns(max_cols)

    def update_for_width(self, width: int):
        if width <= 0:
            return
        if width >= 1120:
            cols = self.max_cols
        elif width >= 780:
            cols = min(2, self.max_cols)
        else:
            cols = 1
        if cols != self._last_cols:
            self.apply_columns(cols)

    def apply_columns(self, cols: int):
        try:
            if not self.container.winfo_exists():
                return
        except Exception:
            return
        self._last_cols = cols
        cols = max(1, cols)
        for c in range(max(cols, self.max_cols)):
            self.container.grid_columnconfigure(c, weight=1 if c < cols else 0)
        for idx, w in enumerate(self.widgets):
            r = idx // cols
            c = idx % cols
            w.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)
