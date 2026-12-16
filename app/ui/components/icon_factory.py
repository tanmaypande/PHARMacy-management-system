"""
Crisp Lucide-inspired Vector Icon Factory for CustomTkinter.
Renders anti-aliased stroke icons at 2x supersampling into cached dual-theme
CTkImage instances (light & dark color pairs) with zero external icon-pack deps.
"""
from typing import Dict, Tuple, Optional
import tkinter as tk
from PIL import Image, ImageDraw
import customtkinter as ctk

_IMAGE_CACHE: Dict[Tuple[int, str, str, str, int], ctk.CTkImage] = {}


def _draw_lucide_glyph(name: str, color: str, scale: int = 36) -> Image.Image:
    """Draw a minimal, crisp Lucide-style stroke icon on a transparent canvas."""
    img = Image.new("RGBA", (scale, scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(2, round(scale * 0.085))
    s = scale
    p = s * 0.18
    q = s * 0.82
    m = s * 0.50

    if name in ("dashboard", "layout", "deliveries_all"):
        d.rounded_rectangle([p, p, m - 2, m - 2], radius=3, outline=color, width=w)
        d.rounded_rectangle([m + 2, p, q, s * 0.38], radius=3, outline=color, width=w)
        d.rounded_rectangle([m + 2, s * 0.48, q, q], radius=3, outline=color, width=w)
        d.rounded_rectangle([p, m + 2, m - 2, q], radius=3, outline=color, width=w)
    elif name in ("building", "pharmacies", "owner", "pharmacy"):
        d.rounded_rectangle([s * 0.22, s * 0.16, s * 0.78, q], radius=3, outline=color, width=w)
        d.line([(s * 0.36, s * 0.32), (s * 0.44, s * 0.32)], fill=color, width=w)
        d.line([(s * 0.56, s * 0.32), (s * 0.64, s * 0.32)], fill=color, width=w)
        d.line([(s * 0.36, s * 0.50), (s * 0.44, s * 0.50)], fill=color, width=w)
        d.line([(s * 0.56, s * 0.50), (s * 0.64, s * 0.50)], fill=color, width=w)
        d.rectangle([s * 0.43, s * 0.64, s * 0.57, q], outline=color, width=w)
    elif name in ("pill", "medicines"):
        d.rounded_rectangle([s * 0.22, s * 0.32, s * 0.78, s * 0.68], radius=8, outline=color, width=w)
        d.line([(m, s * 0.32), (m, s * 0.68)], fill=color, width=w)
    elif name in ("layers", "categories"):
        d.polygon([(m, p), (q, s * 0.38), (m, s * 0.56), (p, s * 0.38)], outline=color, width=w)
        d.line([(p, s * 0.54), (m, s * 0.70), (q, s * 0.54)], fill=color, width=w)
        d.line([(p, s * 0.68), (m, q), (q, s * 0.68)], fill=color, width=w)
    elif name in ("package", "inventory", "inventory_manager", "deliveries_pending"):
        d.polygon([(m, p), (q, s * 0.34), (q, s * 0.68), (m, q), (p, s * 0.68), (p, s * 0.34)], outline=color, width=w)
        d.line([(p, s * 0.34), (m, s * 0.50), (q, s * 0.34)], fill=color, width=w)
        d.line([(m, s * 0.50), (m, q)], fill=color, width=w)
    elif name in ("truck", "suppliers", "supplier", "deliveries", "delivery_personnel", "deliveries_out"):
        d.rounded_rectangle([p, s * 0.28, s * 0.64, s * 0.68], radius=2, outline=color, width=w)
        d.polygon([(s * 0.64, s * 0.38), (s * 0.78, s * 0.38), (s * 0.84, s * 0.52), (s * 0.84, s * 0.68), (s * 0.64, s * 0.68)], outline=color, width=w)
        d.ellipse([s * 0.26, s * 0.66, s * 0.42, s * 0.82], outline=color, width=w)
        d.ellipse([s * 0.66, s * 0.66, s * 0.82, s * 0.82], outline=color, width=w)
    elif name in ("users", "customers", "customer", "deliveries_personnel"):
        d.ellipse([s * 0.28, p, s * 0.56, s * 0.46], outline=color, width=w)
        d.arc([p, s * 0.52, s * 0.66, s * 0.92], start=180, end=360, fill=color, width=w)
        d.ellipse([s * 0.58, s * 0.24, s * 0.78, s * 0.44], outline=color, width=w)
        d.arc([s * 0.56, s * 0.52, s * 0.86, s * 0.86], start=210, end=360, fill=color, width=w)
    elif name in ("user", "my_profile", "profile"):
        d.ellipse([s * 0.34, p, s * 0.66, s * 0.50], outline=color, width=w)
        d.arc([s * 0.22, s * 0.54, s * 0.78, s * 0.96], start=180, end=360, fill=color, width=w)
    elif name in ("receipt", "sales", "billing", "cashier", "my_orders", "transactions"):
        d.rounded_rectangle([s * 0.24, p, s * 0.76, q], radius=3, outline=color, width=w)
        d.line([(s * 0.36, s * 0.36), (s * 0.64, s * 0.36)], fill=color, width=w)
        d.line([(s * 0.36, s * 0.50), (s * 0.64, s * 0.50)], fill=color, width=w)
        d.line([(s * 0.36, s * 0.64), (s * 0.54, s * 0.64)], fill=color, width=w)
    elif name in ("shopping_cart", "purchases"):
        d.line([(s * 0.16, s * 0.24), (s * 0.28, s * 0.24), (s * 0.36, s * 0.62), (s * 0.76, s * 0.62), (s * 0.82, s * 0.34), (s * 0.32, s * 0.34)], fill=color, width=w)
        d.ellipse([s * 0.36, s * 0.70, s * 0.48, s * 0.82], outline=color, width=w)
        d.ellipse([s * 0.64, s * 0.70, s * 0.76, s * 0.82], outline=color, width=w)
    elif name in ("clipboard", "prescriptions", "pharmacist", "my_prescriptions", "deliveries_assigned"):
        d.rounded_rectangle([s * 0.24, s * 0.22, s * 0.76, q], radius=3, outline=color, width=w)
        d.rounded_rectangle([s * 0.38, p * 0.8, s * 0.62, s * 0.28], radius=2, outline=color, width=w)
        d.line([(s * 0.36, s * 0.46), (s * 0.64, s * 0.46)], fill=color, width=w)
        d.line([(s * 0.36, s * 0.62), (s * 0.56, s * 0.62)], fill=color, width=w)
    elif name in ("chart", "reports", "stock_reports", "delivery_reports"):
        d.line([(p, p), (p, q), (q, q)], fill=color, width=w)
        d.line([(s * 0.30, s * 0.66), (s * 0.46, s * 0.46), (s * 0.60, s * 0.56), (s * 0.78, s * 0.28)], fill=color, width=w)
    elif name in ("shield", "tqm", "super_admin", "deliveries_completed"):
        d.polygon([(m, p), (s * 0.78, s * 0.28), (s * 0.74, s * 0.62), (m, q), (s * 0.26, s * 0.62), (s * 0.22, s * 0.28)], outline=color, width=w)
        d.line([(s * 0.38, s * 0.50), (s * 0.47, s * 0.59), (s * 0.64, s * 0.40)], fill=color, width=w)
    elif name in ("book", "policies", "audit_logs", "licenses"):
        d.rounded_rectangle([s * 0.24, p, s * 0.76, q], radius=3, outline=color, width=w)
        d.line([(s * 0.36, p), (s * 0.36, q)], fill=color, width=w)
        d.line([(s * 0.46, s * 0.36), (s * 0.66, s * 0.36)], fill=color, width=w)
        d.line([(s * 0.46, s * 0.52), (s * 0.66, s * 0.52)], fill=color, width=w)
    elif name in ("settings",):
        d.ellipse([s * 0.26, s * 0.26, s * 0.74, s * 0.74], outline=color, width=w)
        d.ellipse([s * 0.40, s * 0.40, s * 0.60, s * 0.60], outline=color, width=w)
    elif name in ("bell",):
        d.arc([s * 0.28, p, s * 0.72, s * 0.68], start=180, end=360, fill=color, width=w)
        d.line([(s * 0.28, s * 0.42), (s * 0.22, s * 0.68), (s * 0.78, s * 0.68), (s * 0.72, s * 0.42)], fill=color, width=w)
        d.line([(s * 0.44, s * 0.78), (s * 0.56, s * 0.78)], fill=color, width=w)
    elif name in ("search",):
        d.ellipse([p, p, s * 0.66, s * 0.66], outline=color, width=w)
        d.line([(s * 0.60, s * 0.60), (q, q)], fill=color, width=w)
    elif name in ("sun",):
        d.ellipse([s * 0.34, s * 0.34, s * 0.66, s * 0.66], outline=color, width=w)
        for dx, dy in [(0, -1), (0, 1), (-1, 0), (1, 0)]:
            d.line([(m + dx * s * 0.24, m + dy * s * 0.24), (m + dx * s * 0.34, m + dy * s * 0.34)], fill=color, width=w)
    elif name in ("moon",):
        d.arc([s * 0.22, s * 0.20, s * 0.78, s * 0.78], start=35, end=295, fill=color, width=w)
    elif name in ("logout",):
        d.line([(s * 0.50, p), (s * 0.24, p), (s * 0.24, q), (s * 0.50, q)], fill=color, width=w)
        d.line([(s * 0.44, m), (q, m)], fill=color, width=w)
        d.line([(s * 0.68, s * 0.36), (q, m), (s * 0.68, s * 0.64)], fill=color, width=w)
    elif name in ("dollar",):
        d.line([(m, p), (m, q)], fill=color, width=w)
        d.rounded_rectangle([s * 0.30, s * 0.30, s * 0.70, s * 0.70], radius=5, outline=color, width=w)
    elif name in ("alert", "deliveries_failed"):
        d.polygon([(m, p), (q, q), (p, q)], outline=color, width=w)
        d.line([(m, s * 0.40), (m, s * 0.58)], fill=color, width=w)
        d.point((m, s * 0.70), fill=color)
    elif name in ("activity",):
        d.line([(p, m), (s * 0.34, m), (s * 0.44, s * 0.24), (s * 0.56, s * 0.76), (s * 0.68, m), (q, m)], fill=color, width=w)
    else:
        d.rounded_rectangle([p, p, q, q], radius=4, outline=color, width=w)

    return img


def get_lucide_icon(
    name: str,
    light_color: str = "#64748B",
    dark_color: str = "#94A3B8",
    size: int = 16,
) -> Optional[ctk.CTkImage]:
    """Return a cached dual-theme CTkImage scoped cleanly to the active Tk root."""
    root_id = id(tk._default_root) if tk._default_root is not None else 0
    key = (root_id, name, light_color, dark_color, size)
    if key in _IMAGE_CACHE:
        return _IMAGE_CACHE[key]
    try:
        render_size = max(32, size * 2)
        light_img = _draw_lucide_glyph(name, light_color, render_size).resize((size, size), Image.LANCZOS)
        dark_img = _draw_lucide_glyph(name, dark_color, render_size).resize((size, size), Image.LANCZOS)
        ctk_img = ctk.CTkImage(light_image=light_img, dark_image=dark_img, size=(size, size))
        _IMAGE_CACHE[key] = ctk_img
        return ctk_img
    except Exception:
        return None


def clear_icon_cache(root_id: Optional[int] = None) -> None:
    """Release cached CTkImage objects for a destroyed Tk root."""
    if root_id is None:
        _IMAGE_CACHE.clear()
        return
    for key in [k for k in _IMAGE_CACHE if k[0] == root_id]:
        _IMAGE_CACHE.pop(key, None)
