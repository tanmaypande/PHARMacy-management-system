"""
TQM Pharmacy ERP Design System & Visual Tokens.
Commercial Healthcare SaaS visual system inspired by Stripe, Linear, and Vercel:
- Deep Medical Navy (#142D4E) brand authority
- Professional Teal (#0D9488) interactive actions & active states
- Medical Blue (#2563EB) informational & clinical highlights
- Crisp Light Canvas (#F5F8FC) & Dark Slate Canvas (#0B1220)
- Minimal 1px borders (#E2E8F0 / #253349), clean hierarchy, zero excessive motion
"""
import customtkinter as ctk


class Theme:
    # Brand & Accent Palette
    NAVY = ("#142D4E", "#1E3A5F")               # Deep Medical Navy
    TEAL = ("#0D9488", "#14B8A6")               # Professional Teal
    BLUE = ("#2563EB", "#3B82F6")               # Medical Blue

    # Surface & Backgrounds (Light mode, Dark mode)
    BG_APP = ("#F5F8FC", "#0B1220")             # Clean SaaS light canvas / Deep dark slate
    BG_SIDEBAR = ("#FFFFFF", "#0F172A")         # Crisp white rail / Slate navy sidebar
    BG_CARD = ("#FFFFFF", "#141E30")            # Clean elevated card / Dark surface
    BG_CARD_HOVER = ("#F8FAFC", "#1C2940")      # Subtle card hover
    BG_INPUT = ("#FFFFFF", "#0F172A")           # Form input surface
    BG_MUTED = ("#F1F5F9", "#1E293B")           # Subtle slate surface / table header
    BG_ROW_ALT = ("#F8FAFC", "#111A2B")         # Alternating table rows
    BG_ROW_HOVER = ("#EFF6FF", "#1E293B")       # Clean table row hover

    # Executive Banner Surface (Deep Medical Navy)
    BG_BANNER = ("#142D4E", "#0F213B")          # Deep Medical Navy header banner
    BG_BANNER_ACCENT = ("#1D3F6E", "#162E52")   # Secondary navy accent

    # Borders & Dividers
    BORDER = ("#E2E8F0", "#253349")             # Minimal 1px border
    BORDER_FOCUS = ("#0D9488", "#14B8A6")       # Teal focus ring
    DIVIDER = ("#E2E8F0", "#1E293B")

    # Interactive Brand Colors
    PRIMARY = ("#0D9488", "#0D9488")            # Professional Teal primary CTA
    PRIMARY_HOVER = ("#0F766E", "#14B8A6")
    PRIMARY_LIGHT = ("#F0FDFA", "#133534")
    PRIMARY_TEXT = ("#FFFFFF", "#FFFFFF")

    ACCENT_BLUE = ("#2563EB", "#3B82F6")
    ACCENT_BLUE_HOVER = ("#1D4ED8", "#2563EB")

    # Backwards-compatible accent tokens updated to clean SaaS Teal
    ACCENT_LIME = ("#0D9488", "#14B8A6")
    ACCENT_LIME_HOVER = ("#0F766E", "#0D9488")
    ACCENT_LIME_TEXT = ("#FFFFFF", "#FFFFFF")

    # Secondary Button & Neutral Elements
    SECONDARY = ("#F1F5F9", "#1E293B")
    SECONDARY_HOVER = ("#E2E8F0", "#334155")
    SECONDARY_TEXT = ("#172B4D", "#F1F5F9")

    # Typography Colors
    TEXT_MAIN = ("#172B4D", "#F1F5F9")          # Crisp Navy-Ink / Soft White
    TEXT_MUTED = ("#64748B", "#94A3B8")         # Secondary Slate
    TEXT_LIGHT = ("#94A3B8", "#64748B")         # Subtle metadata text
    TEXT_NAV_ACTIVE = ("#FFFFFF", "#FFFFFF")
    TEXT_NAV_INACTIVE = ("#64748B", "#94A3B8")

    # Semantic Status Colors
    SUCCESS_BG = ("#DCFCE7", "#064E3B")
    SUCCESS_TEXT = ("#15803D", "#4ADE80")
    SUCCESS = ("#16A34A", "#22C55E")

    WARNING_BG = ("#FEF3C7", "#78350F")
    WARNING_TEXT = ("#B45309", "#FBBF24")
    WARNING = ("#D97706", "#F59E0B")

    DANGER_BG = ("#FEE2E2", "#7F1D1D")
    DANGER_TEXT = ("#B91C1C", "#F87171")
    DANGER = ("#DC2626", "#EF4444")
    DANGER_HOVER = ("#B91C1C", "#DC2626")

    INFO_BG = ("#DBEAFE", "#1E3A8A")
    INFO_TEXT = ("#1D4ED8", "#60A5FA")
    INFO = ("#2563EB", "#3B82F6")

    # High Contrast Overrides (WCAG AAA)
    HC_CARD = "#000000"
    HC_TEXT = "#FFFFFF"
    HC_ACCENT = "#FACC15"
    HC_BORDER = "#FACC15"

    # Spacing & Geometry Scale
    SPACE_XS = 4
    SPACE_SM = 8
    SPACE_MD = 12
    SPACE_LG = 16
    SPACE_XL = 24

    RADIUS_CARD = 10
    RADIUS_BUTTON = 8
    RADIUS_INPUT = 8
    RADIUS_BADGE = 6
    RADIUS_PILL = 16

    @staticmethod
    def resolve(token) -> str:
        """Resolve a (light, dark) tuple token to a single hex string for Matplotlib/Tk."""
        if isinstance(token, tuple):
            is_dark = ctk.get_appearance_mode().lower() == "dark"
            return token[1] if is_dark else token[0]
        return str(token)

    @classmethod
    def input_style(cls) -> dict:
        """Consistent Light/Dark styling kwargs for CTkEntry fields."""
        return {
            "fg_color": cls.BG_INPUT,
            "border_color": cls.BORDER,
            "text_color": cls.TEXT_MAIN,
        }

    @classmethod
    def textbox_style(cls) -> dict:
        """Consistent Light/Dark styling kwargs for CTkTextbox fields."""
        return {
            "fg_color": cls.BG_INPUT,
            "border_color": cls.BORDER,
            "border_width": 1,
            "text_color": cls.TEXT_MAIN,
        }

    @classmethod
    def option_menu_style(cls) -> dict:
        """Consistent Light/Dark styling kwargs for CTkOptionMenu dropdowns."""
        return {
            "fg_color": cls.BG_INPUT,
            "button_color": cls.SECONDARY,
            "button_hover_color": cls.SECONDARY_HOVER,
            "text_color": cls.TEXT_MAIN,
            "dropdown_fg_color": cls.BG_CARD,
            "dropdown_hover_color": cls.BG_MUTED,
            "dropdown_text_color": cls.TEXT_MAIN,
        }

    @classmethod
    def combobox_style(cls) -> dict:
        """Consistent Light/Dark styling kwargs for CTkComboBox widgets."""
        return {
            "fg_color": cls.BG_INPUT,
            "border_color": cls.BORDER,
            "button_color": cls.SECONDARY,
            "button_hover_color": cls.SECONDARY_HOVER,
            "text_color": cls.TEXT_MAIN,
            "dropdown_fg_color": cls.BG_CARD,
            "dropdown_hover_color": cls.BG_MUTED,
            "dropdown_text_color": cls.TEXT_MAIN,
        }

    @classmethod
    def style_modal(cls, win: ctk.CTkToplevel):
        """Apply unified Light/Dark background surface cleanly without taskbar flicker."""
        win.configure(fg_color=cls.BG_APP)
        try:
            if win.master is not None:
                win.transient(win.master.winfo_toplevel())
        except Exception:
            pass
