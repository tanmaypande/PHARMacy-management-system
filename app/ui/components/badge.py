import customtkinter as ctk
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager


class StatusBadge(ctk.CTkFrame):
    """
    Standardized Healthcare SaaS Status Badge.
    Automatically maps semantic status strings (Active, Pending, Verified, Dispensed,
    Received, Suspended, Expired, Rejected, Low Stock, Paid, Unpaid) and pairs non-color glyphs.
    """
    VARIANT_MAP = {
        "success": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "active": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "valid": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "paid": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "verified": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "received": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "resolved": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "in stock": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "delivered": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "prepaid": ("● ", Theme.SUCCESS_BG, Theme.SUCCESS_TEXT),
        "warning": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "pending": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "packed": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "cod": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "expiring": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "low stock": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "low_stock": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "under review": ("▲ ", Theme.WARNING_BG, Theme.WARNING_TEXT),
        "danger": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "expired": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "suspended": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "rejected": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "failed": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "cancelled": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "returned": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "archived": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "error": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "refunded": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "critical": ("■ ", Theme.DANGER_BG, Theme.DANGER_TEXT),
        "info": ("", Theme.INFO_BG, Theme.INFO_TEXT),
        "dispensed": ("✓ ", Theme.INFO_BG, Theme.INFO_TEXT),
        "confirmed": ("● ", Theme.INFO_BG, Theme.INFO_TEXT),
        "assigned": ("● ", Theme.INFO_BG, Theme.INFO_TEXT),
        "dispatched": ("● ", Theme.INFO_BG, Theme.INFO_TEXT),
        "out for delivery": ("● ", Theme.INFO_BG, Theme.INFO_TEXT),
        "shipped": ("● ", Theme.INFO_BG, Theme.INFO_TEXT),
        "sku": ("", Theme.INFO_BG, Theme.INFO_TEXT),
    }

    def __init__(self, master, text: str, variant: str = "neutral", **kwargs):
        super().__init__(master, corner_radius=Theme.RADIUS_BADGE, **kwargs)
        self._apply_variant(variant)
        self.label = ctk.CTkLabel(
            self,
            text=f"{self.prefix}{text}",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=self._text_col
        )
        self.label.pack(padx=8, pady=2)

    def _apply_variant(self, variant: str):
        key = (variant or "neutral").strip().lower()
        if key in self.VARIANT_MAP:
            self.prefix, bg_col, text_col = self.VARIANT_MAP[key]
        else:
            self.prefix = "○ "
            bg_col = Theme.BG_MUTED
            text_col = Theme.TEXT_MUTED
        self._text_col = text_col
        self.configure(fg_color=bg_col)

    def update_text(self, text: str, variant: str = None):
        if variant is not None:
            self._apply_variant(variant)
            self.label.configure(text_color=self._text_col)
        self.label.configure(text=f"{self.prefix}{text}")
