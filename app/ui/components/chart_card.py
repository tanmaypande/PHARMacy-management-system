"""
Reusable ChartCard Component for TQM Pharmacy Management System.
Provides unified Stripe/Linear-styled card framing around Matplotlib figures with:
- Automatic light/dark surface & grid colors synced with Theme.resolve()
- Zero-flicker rendering & responsive canvas sizing
- Clean empty state fallback when a query returns no series points
"""
from typing import Callable, Optional
import customtkinter as ctk
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager


class ChartCard(ctk.CTkFrame):
    def __init__(
        self,
        master,
        title: str,
        subtitle: str = "",
        height: int = 260,
        figsize: tuple = (5.2, 2.7),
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
        self.figsize = figsize
        self.chart_height = height
        self._mpl_canvas: Optional[FigureCanvasTkAgg] = None
        self._last_drawer: Optional[Callable] = None
        self._last_empty_msg: str = "No analytics records available yet."

        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 4))

        title_col = ctk.CTkFrame(hdr, fg_color="transparent")
        title_col.pack(side="left", fill="x", expand=True)

        self.lbl_title = ctk.CTkLabel(
            title_col,
            text=title,
            font=accessibility_manager.get_font(13, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.lbl_title.pack(anchor="w")

        self.lbl_sub = ctk.CTkLabel(
            title_col,
            text=subtitle,
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        )
        if subtitle:
            self.lbl_sub.pack(anchor="w")

        # Body container for canvas / empty state
        self.body = ctk.CTkFrame(self, fg_color="transparent", height=height)
        self.body.pack(fill="both", expand=True, padx=12, pady=(2, 10))
        self.body.pack_propagate(False)

        self.lbl_placeholder = ctk.CTkLabel(
            self.body,
            text="Loading telemetry...",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_placeholder.pack(expand=True)

    def render(self, drawer_fn: Callable[[Figure, dict], bool], empty_message: str = "No analytics records available yet."):
        """
        Render chart via `drawer_fn(fig, palette) -> bool`.
        Return False from drawer_fn when series is empty to display a clean empty state.
        """
        self._last_drawer = drawer_fn
        self._last_empty_msg = empty_message

        self._cleanup_canvas()
        for child in self.body.winfo_children():
            child.destroy()

        palette = {
            "bg": Theme.resolve(Theme.BG_CARD),
            "text": Theme.resolve(Theme.TEXT_MAIN),
            "muted": Theme.resolve(Theme.TEXT_MUTED),
            "border": Theme.resolve(Theme.BORDER),
            "navy": Theme.resolve(Theme.NAVY),
            "teal": Theme.resolve(Theme.TEAL),
            "blue": Theme.resolve(Theme.BLUE),
            "amber": Theme.resolve(Theme.WARNING),
            "red": Theme.resolve(Theme.DANGER),
            "green": Theme.resolve(Theme.SUCCESS),
        }

        fig = Figure(figsize=self.figsize, dpi=96)
        fig.patch.set_facecolor(palette["bg"])

        has_data = False
        try:
            has_data = bool(drawer_fn(fig, palette))
        except Exception as exc:
            has_data = False
            empty_message = f"Unable to render chart: {str(exc)[:60]}"

        if not has_data:
            ctk.CTkLabel(
                self.body,
                text=empty_message,
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MUTED
            ).pack(expand=True)
            return

        if not self.winfo_exists() or not self.body.winfo_exists():
            return

        fig.tight_layout(pad=1.2)
        prev_focus = self.focus_get()
        canvas = FigureCanvasTkAgg(fig, master=self.body)
        canvas.draw()
        widget = canvas.get_tk_widget()
        widget.configure(background=palette["bg"], highlightthickness=0, takefocus=0)

        # Guard focus methods so CustomTkinter theme redraws never raise TclError after view destruction
        _orig_focus = widget.focus
        def _safe_focus(*args, _w=widget, _fn=_orig_focus, **kwargs):
            try:
                if _w.winfo_exists():
                    return _fn(*args, **kwargs)
            except Exception:
                return None
        widget.focus = _safe_focus
        widget.focus_set = lambda *a, **kw: None

        widget.pack(fill="both", expand=True)
        # Restore focus off the canvas cleanly
        try:
            target_focus = prev_focus if (prev_focus and prev_focus.winfo_exists() and prev_focus is not widget) else self.winfo_toplevel()
            target_focus.focus_set()
        except Exception:
            pass
        self._mpl_canvas = canvas

    def _cleanup_canvas(self):
        canvas = getattr(self, "_mpl_canvas", None)
        if canvas is None:
            return
        try:
            tkc = getattr(canvas, "_tkcanvas", None)
            if tkc is not None and tkc.winfo_exists():
                for aid_attr in ("_idle_draw_id", "_event_loop_id"):
                    aid = getattr(canvas, aid_attr, None)
                    if aid:
                        try:
                            tkc.after_cancel(aid)
                        except Exception:
                            pass
            fig = getattr(canvas, "figure", None)
            if fig is not None:
                fig.clear()
        except Exception:
            pass
        self._mpl_canvas = None

    def destroy(self):
        self._cleanup_canvas()
        super().destroy()

    def refresh_theme(self):
        if self._last_drawer:
            self.render(self._last_drawer, self._last_empty_msg)
