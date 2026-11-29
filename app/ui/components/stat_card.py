import customtkinter as ctk
from typing import Optional
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.components.icon_factory import get_lucide_icon


class StatCard(ctk.CTkFrame):
    """
    Minimal Healthcare SaaS KPI Card (Stripe / Linear aesthetic).
    Clean 1px border, subtle tinted icon square with Lucide vector icon,
    compact uppercase metric label, crisp numeral, and semantic contextual footer.
    """
    VARIANT_ACCENTS = {
        "primary": (Theme.PRIMARY, Theme.PRIMARY_LIGHT, "#0D9488", "#2DD4BF"),
        "navy": (Theme.NAVY, Theme.BG_MUTED, "#142D4E", "#93C5FD"),
        "info": (Theme.INFO, Theme.INFO_BG, "#2563EB", "#60A5FA"),
        "success": (Theme.SUCCESS, Theme.SUCCESS_BG, "#15803D", "#4ADE80"),
        "warning": (Theme.WARNING, Theme.WARNING_BG, "#B45309", "#FBBF24"),
        "danger": (Theme.DANGER, Theme.DANGER_BG, "#DC2626", "#F87171"),
    }

    def __init__(
        self,
        master,
        title: str,
        value: str,
        subtitle: str = "",
        icon: str = "📊",
        icon_name: Optional[str] = None,
        accent_color=None,
        variant: Optional[str] = None,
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
        v_key = (variant or "primary").lower()
        bar_col, pill_bg, icon_l, icon_d = self.VARIANT_ACCENTS.get(v_key, self.VARIANT_ACCENTS["primary"])
        self.accent_color = accent_color or bar_col

        # Subtle top row: label left + crisp icon box right (Stripe/Vercel metric rhythm)
        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.pack(fill="x", padx=16, pady=(14, 4))

        ctk.CTkLabel(
            top_row,
            text=title.upper(),
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        ).pack(side="left", fill="x", expand=True)

        icon_box = ctk.CTkFrame(
            top_row,
            fg_color=pill_bg,
            width=30,
            height=30,
            corner_radius=8
        )
        icon_box.pack(side="right")
        icon_box.pack_propagate(False)

        lucide_img = get_lucide_icon(icon_name or self._infer_icon(title, icon), icon_l, icon_d, size=15)
        if lucide_img is not None:
            ctk.CTkLabel(icon_box, text="", image=lucide_img).pack(expand=True)
        else:
            ctk.CTkLabel(
                icon_box,
                text=icon,
                font=accessibility_manager.get_font(14)
            ).pack(expand=True)

        # Primary Numeric Value (crisp 22px, uncluttered)
        self.val_label = ctk.CTkLabel(
            self,
            text=str(value),
            font=accessibility_manager.get_font(22, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w"
        )
        self.val_label.pack(fill="x", padx=16, pady=(2, 2))

        # Contextual Subtitle
        self.sub_label = ctk.CTkLabel(
            self,
            text=subtitle,
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
            anchor="w"
        )
        self.sub_label.pack(fill="x", padx=16, pady=(0, 12))

    @staticmethod
    def _infer_icon(title: str, fallback: str) -> str:
        t = title.lower()
        if "pharmac" in t:
            return "building"
        if "user" in t or "customer" in t or "employee" in t or "patient" in t or "staff" in t:
            return "users"
        if "revenue" in t or "sales" in t or "profit" in t or "collection" in t or "spend" in t or "cost" in t:
            return "dollar"
        if "prescription" in t or "rx" in t or "verified" in t:
            return "clipboard"
        if "expir" in t or "low stock" in t or "alert" in t or "quarantin" in t or "pending payment" in t:
            return "alert"
        if "supplier" in t:
            return "truck"
        if "order" in t or "purchase" in t or "batch" in t or "inventory" in t or "unit" in t:
            return "package"
        if "medicine" in t or "product" in t:
            return "pill"
        if "bill" in t or "transaction" in t or "invoice" in t:
            return "receipt"
        return "chart"

    def update_value(self, value: str, subtitle: Optional[str] = None):
        self.val_label.configure(text=str(value))
        if subtitle is not None:
            self.sub_label.configure(text=subtitle)

    def set_value(self, value: str, subtitle: Optional[str] = None):
        self.update_value(value, subtitle)
