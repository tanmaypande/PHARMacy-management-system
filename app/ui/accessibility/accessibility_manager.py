import json
import os
import tkinter as tk
from typing import Dict, Any, Callable, List, Optional
import customtkinter as ctk

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "accessibility_config.json")


class AccessibilityManager:
    """
    Singleton Manager for TQM Q12 Accessibility Standards.
    Manages:
    - Default Light mode with Dark mode and High-Contrast options
    - Dynamic font scaling across all UI elements
    - Focus indicators and readable color palettes
    - Persistent local configuration
    """
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(AccessibilityManager, cls).__new__(cls)
            cls._instance._init_manager()
        return cls._instance

    def _init_manager(self):
        self.listeners: List[Callable[..., None]] = []
        self._font_cache: Dict[tuple, ctk.CTkFont] = {}
        self._color_theme_initialized = False
        self.config: Dict[str, Any] = {
            "appearance_mode": "light",     # light by default, dark, high-contrast
            "font_scale": 1.0,              # 1.0 (normal), 1.15 (large), 1.3 (extra large)
            "high_contrast": False,
            "large_buttons": True,
            "reduced_motion": True,
            "sidebar_collapsed": False,
        }
        self.load_config()

    def load_config(self):
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    self.config.update(saved)
            except Exception:
                pass
        self._apply_ctk_mode()

    def save_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2)
        except Exception:
            pass

    def _apply_ctk_mode(self):
        mode = self.config.get("appearance_mode", "light")
        target = "dark" if mode == "high-contrast" else mode
        if ctk.get_appearance_mode().lower() != target.lower():
            ctk.set_appearance_mode(target)
        if not getattr(self, "_color_theme_initialized", False):
            ctk.set_default_color_theme("blue")
            self._color_theme_initialized = True

    def set_appearance_mode(self, mode: str):
        if mode == self.config.get("appearance_mode"):
            return
        self.config["appearance_mode"] = mode
        self.config["high_contrast"] = (mode == "high-contrast")
        self._apply_ctk_mode()
        self.save_config()
        self.notify_listeners("theme")

    def is_sidebar_collapsed(self) -> bool:
        return bool(self.config.get("sidebar_collapsed", False))

    def set_sidebar_collapsed(self, collapsed: bool):
        val = bool(collapsed)
        if bool(self.config.get("sidebar_collapsed", False)) == val:
            return
        self.config["sidebar_collapsed"] = val
        self.save_config()

    def toggle_mode(self):
        current = self.config.get("appearance_mode", "light")
        new_mode = "dark" if current == "light" else "light"
        self.set_appearance_mode(new_mode)

    def set_font_scale(self, scale: float):
        scale = round(float(scale), 2)
        self.config["font_scale"] = scale
        self.save_config()

        # Dynamically reconfigure live shared CTkFont objects scoped to the active Tk root
        active_root_id = id(tk._default_root) if tk._default_root is not None else 0
        for cache_key, font_obj in list(self._font_cache.items()):
            root_id, _family, base_size, _weight, _slant = cache_key
            if root_id != active_root_id:
                self._font_cache.pop(cache_key, None)
                continue
            try:
                new_size = self.get_font_size(base_size)
                font_obj.configure(size=new_size)
            except Exception:
                self._font_cache.pop(cache_key, None)

        self.notify_listeners("font_scale")

    def get_font_size(self, base_size: int) -> int:
        scale = self.config.get("font_scale", 1.0)
        return int(base_size * scale)

    def get_font(
        self,
        base_size: int = 14,
        weight: str = "normal",
        slant: str = "roman",
        family: str = "Segoe UI"
    ) -> ctk.CTkFont:
        root_id = id(tk._default_root) if tk._default_root is not None else 0
        key = (root_id, family, base_size, weight, slant)
        if key in self._font_cache:
            return self._font_cache[key]

        font_obj = ctk.CTkFont(
            family=family,
            size=self.get_font_size(base_size),
            weight=weight,
            slant=slant
        )
        self._font_cache[key] = font_obj
        return font_obj

    def clear_root_fonts(self, root_id: Optional[int] = None) -> None:
        if root_id is None:
            self._font_cache.clear()
            return
        for key in [k for k in self._font_cache if k[0] == root_id]:
            self._font_cache.pop(key, None)

    def get_card_fg(self):
        if self.config.get("appearance_mode") == "high-contrast":
            return "#0A0A0A"
        return ("#FFFFFF", "#141E30")

    def get_accent_color(self):
        if self.config.get("appearance_mode") == "high-contrast":
            return "#FACC15"
        return ("#0D9488", "#0D9488")

    def is_dark(self) -> bool:
        return self.config.get("appearance_mode", "light") in ("dark", "high-contrast")

    def subscribe(self, callback: Callable[[], None]):
        if callback not in self.listeners:
            self.listeners.append(callback)

    def unsubscribe(self, callback: Callable[[], None]):
        if callback in self.listeners:
            self.listeners.remove(callback)

    def notify_listeners(self, event: str = "general"):
        import inspect
        for listener in list(self.listeners):
            try:
                sig = inspect.signature(listener)
                if len(sig.parameters) > 0:
                    listener(event)
                else:
                    listener()
            except Exception:
                pass


accessibility_manager = AccessibilityManager()
