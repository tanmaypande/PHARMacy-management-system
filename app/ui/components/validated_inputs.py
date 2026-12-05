"""
Reusable CustomTkinter validated input components and helpers for global consistency.
"""
from typing import Optional, Tuple
import customtkinter as ctk

from app.core.validators import (
    INDIAN_MOBILE_LENGTH,
    MOBILE_VALIDATION_ERROR,
    sanitize_mobile_digits,
    validate_indian_mobile,
)
from app.ui.theme import Theme


def validate_mobile_field(
    value: Optional[str],
    *,
    required: bool = True,
    field_label: str = "Mobile number",
    error_label: Optional[ctk.CTkLabel] = None,
    entry: Optional[ctk.CTkEntry] = None,
) -> Tuple[bool, Optional[str], str]:
    """
    Validate a mobile input field before form submission using the shared backend rule.
    Updates border color and error label automatically when provided.
    Returns (is_valid, cleaned_value, error_message).
    """
    raw = (value or "") if value is not None else ""
    try:
        cleaned = validate_indian_mobile(raw, required=required, field_label=field_label)
        if entry is not None:
            try:
                entry.configure(border_color=Theme.BORDER)
            except Exception:
                pass
        if error_label is not None:
            try:
                error_label.configure(text="")
            except Exception:
                pass
        return True, cleaned, ""
    except ValueError as exc:
        msg = str(exc)
        if entry is not None:
            try:
                entry.configure(border_color=Theme.DANGER_TEXT)
            except Exception:
                pass
        if error_label is not None:
            try:
                error_label.configure(text=msg, text_color=Theme.DANGER_TEXT)
            except Exception:
                pass
        return False, None, msg


class MobileNumberEntry(ctk.CTkEntry):
    """
    Global reusable Indian 10-digit mobile number input widget.
    - Enforces numeric-only input (0-9) at keystroke/paste time
    - Hard-caps length at exactly 10 digits
    - Rejects letters, spaces, and special characters
    - Preserves CustomTkinter placeholder text cleanly
    """

    def __init__(
        self,
        master,
        *,
        placeholder_text: str = "10-digit mobile number (e.g. 9876543210)",
        required: bool = True,
        field_label: str = "Mobile number",
        error_label: Optional[ctk.CTkLabel] = None,
        **kwargs,
    ):
        self._required = required
        self._field_label = field_label
        self._error_label = error_label
        self._default_border_color = kwargs.get("border_color", Theme.BORDER)
        super().__init__(master, placeholder_text=placeholder_text, **kwargs)
        self._attach_numeric_filter()

    def _attach_numeric_filter(self):
        vcmd = (self.register(self._on_tk_validate), "%d", "%P")
        self._entry.configure(validate="key", validatecommand=vcmd)
        self.bind("<KeyRelease>", self._on_key_or_blur, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")

    def _on_tk_validate(self, action: str, proposed_value: str) -> bool:
        if getattr(self, "_placeholder_text_active", False):
            return True
        if action == "0":  # deletion always allowed
            return True
        if proposed_value == "":
            return True
        if proposed_value.isascii() and proposed_value.isdigit() and len(proposed_value) <= INDIAN_MOBILE_LENGTH:
            return True
        self._show_hint(MOBILE_VALIDATION_ERROR)
        return False

    def _show_hint(self, msg: str):
        try:
            self.configure(border_color=Theme.DANGER_TEXT)
        except Exception:
            pass
        if self._error_label is not None:
            try:
                self._error_label.configure(text=msg, text_color=Theme.DANGER_TEXT)
            except Exception:
                pass

    def _on_key_or_blur(self, _event=None):
        val = self.get()
        if not val:
            try:
                self.configure(border_color=self._default_border_color)
            except Exception:
                pass
            return
        if len(val) == INDIAN_MOBILE_LENGTH and val.isdigit():
            try:
                self.configure(border_color=Theme.BORDER)
            except Exception:
                pass
            if self._error_label is not None:
                try:
                    if self._error_label.cget("text") in (
                        MOBILE_VALIDATION_ERROR,
                        f"{self._field_label} must be exactly 10 digits.",
                    ) or "10 digits" in (self._error_label.cget("text") or ""):
                        self._error_label.configure(text="")
                except Exception:
                    pass

    def _on_focus_out(self, _event=None):
        val = self.get()
        if val and len(val) != INDIAN_MOBILE_LENGTH:
            self._show_hint(f"{self._field_label} must be exactly 10 digits ({len(val)}/10 entered).")

    def set_error_label(self, error_label: Optional[ctk.CTkLabel]):
        self._error_label = error_label

    def set_value(self, raw: Optional[str]):
        """Safely populate existing value (sanitizing legacy formatted numbers if needed)."""
        digits = sanitize_mobile_digits(raw)
        self.delete(0, "end")
        if digits:
            self.insert(0, digits)

    def validate(self, required: Optional[bool] = None) -> Tuple[bool, Optional[str], str]:
        req = self._required if required is None else required
        return validate_mobile_field(
            self.get(),
            required=req,
            field_label=self._field_label,
            error_label=self._error_label,
            entry=self,
        )
