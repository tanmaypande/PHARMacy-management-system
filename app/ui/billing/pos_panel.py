"""
Commercial Pharmacy Point-of-Sale (POS) Checkout Panel.
Shared between BillingView (Owner/Pharmacist) and CashierView (Cashier POS)
so every dispensing counter has full commercial billing capabilities:
- Auto-generated sequential Invoice # preview, live timestamp, cashier & customer picker
- Product search across name, brand/manufacturer, SKU/barcode, product ID & batch #
- Expiry highlighting (Near-Expiry <=30d amber warning, Expired/Zero blocked)
- Multi-item cart with quantity steppers & stock limit enforcement
- Product subtotals, Discount %, GST/Tax %, Grand Total, Amount Paid, Balance Due & Change Returned
- Prominent Save Bill button with duplicate-submission idempotency lock
- Preview Invoice, Print Bill, Download PDF, Clear Bill & Cancel Bill (ConfirmDialog)
"""
import os
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
import customtkinter as ctk

from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.badge import StatusBadge
from app.ui.components.dialogs import ConfirmDialog
from app.ui.components.ui_primitives import SectionCard
from app.ui.components.validated_inputs import MobileNumberEntry


class POSCheckoutPanel(ctk.CTkFrame):
    def __init__(
        self,
        master,
        api_client: APIClient,
        on_sale_saved: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_preview_sale: Optional[Callable[[Dict[str, Any]], None]] = None,
        can_discount: bool = True,
    ):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.on_sale_saved = on_sale_saved
        self.on_preview_sale = on_preview_sale
        self.can_discount = can_discount

        self.available_batches: List[Dict[str, Any]] = []
        self.customers_map: Dict[str, Dict[str, Any]] = {}
        self.cart_items: List[Dict[str, Any]] = []
        self.held_bills: List[Dict[str, Any]] = []
        self.last_saved_sale: Optional[Dict[str, Any]] = None
        self._draft_idempotency_key: str = uuid.uuid4().hex[:24]
        self._paid_manually_edited: bool = False
        self._is_submitting: bool = False

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=5)
        self.grid_columnconfigure(1, weight=6)

        self._build_ui()

    def _build_ui(self):
        user = self.api_client.current_user or {}
        operator_name = user.get("full_name") or user.get("username") or "Pharmacist"
        operator_role = str(user.get("role") or "staff").replace("_", " ").title()

        # ================= TOP BILL HEADER BAR =================
        info_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
        )
        info_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=(4, 8))
        info_card.grid_columnconfigure((0, 1, 2, 3), weight=1)

        # Col 0: Next Invoice #
        c0 = ctk.CTkFrame(info_card, fg_color="transparent")
        c0.grid(row=0, column=0, sticky="w", padx=14, pady=10)
        ctk.CTkLabel(c0, text="INVOICE NUMBER", font=accessibility_manager.get_font(9, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.lbl_invoice_no = ctk.CTkLabel(
            c0,
            text=f"INV-{datetime.now().strftime('%Y%m%d')}-NEW",
            font=accessibility_manager.get_font(13, weight="bold", family="Consolas"),
            text_color=Theme.PRIMARY,
        )
        self.lbl_invoice_no.pack(anchor="w")

        # Col 1: Date & Cashier
        c1 = ctk.CTkFrame(info_card, fg_color="transparent")
        c1.grid(row=0, column=1, sticky="w", padx=10, pady=10)
        ctk.CTkLabel(c1, text="DATE & OPERATOR", font=accessibility_manager.get_font(9, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.lbl_bill_meta = ctk.CTkLabel(
            c1,
            text=f"{datetime.now().strftime('%d %b %Y, %I:%M %p')}  •  {operator_name} ({operator_role})",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        )
        self.lbl_bill_meta.pack(anchor="w")

        # Col 2: Registered Patient Picker
        c2 = ctk.CTkFrame(info_card, fg_color="transparent")
        c2.grid(row=0, column=2, sticky="ew", padx=10, pady=8)
        ctk.CTkLabel(c2, text="SELECT REGISTERED PATIENT", font=accessibility_manager.get_font(9, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.cust_select_var = ctk.StringVar(value="Walk-in Patient")
        self.opt_customer = ctk.CTkOptionMenu(
            c2,
            variable=self.cust_select_var,
            values=["Walk-in Patient"],
            height=30,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=self._on_customer_selected,
        )
        self.opt_customer.pack(fill="x", pady=(2, 0))

        # Col 3: Manual Name + Phone
        c3 = ctk.CTkFrame(info_card, fg_color="transparent")
        c3.grid(row=0, column=3, sticky="ew", padx=(8, 14), pady=8)
        ctk.CTkLabel(c3, text="PATIENT NAME & CONTACT", font=accessibility_manager.get_font(9, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        row_np = ctk.CTkFrame(c3, fg_color="transparent")
        row_np.pack(fill="x", pady=(2, 0))
        self.entry_cust_name = ctk.CTkEntry(row_np, placeholder_text="Walk-in Patient", height=30, **Theme.input_style(), font=accessibility_manager.get_font(11))
        self.entry_cust_name.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.entry_cust_name.insert(0, "Walk-in Patient")
        self.entry_cust_phone = MobileNumberEntry(
            row_np,
            placeholder_text="10-digit mobile",
            width=120,
            height=30,
            **Theme.input_style(),
            font=accessibility_manager.get_font(11),
            required=False,
            field_label="Customer mobile number",
        )
        self.entry_cust_phone.pack(side="right")

        # ================= LEFT PANE: PRODUCT / BATCH PICKER =================
        left_card = SectionCard(
            self,
            title="1. Product & Batch Selection",
            subtitle="Search name, brand, SKU, barcode, or batch # (FEFO sorted)",
        )
        left_card.grid(row=1, column=0, sticky="nsew", padx=(6, 4), pady=(0, 6))

        s_bar = ctk.CTkFrame(left_card.body, fg_color="transparent")
        s_bar.pack(fill="x", pady=(0, 8))
        self.entry_pos_search = ctk.CTkEntry(
            s_bar,
            placeholder_text="Search medicine name, brand, SKU, barcode, product ID...",
            height=34,
            **Theme.input_style(),
            font=accessibility_manager.get_font(12),
        )
        self.entry_pos_search.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry_pos_search.bind("<KeyRelease>", lambda _e: self._render_catalog_list())
        self.entry_pos_search.bind("<Return>", self._quick_add_first)

        ctk.CTkButton(
            s_bar,
            text="📷 Scan GS1",
            width=82,
            height=34,
            corner_radius=6,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._scan_gs1_barcode,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            s_bar,
            text="Clear",
            width=56,
            height=34,
            corner_radius=6,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._clear_pos_search,
        ).pack(side="right")

        self.catalog_scroll = ctk.CTkScrollableFrame(left_card.body, fg_color="transparent")
        self.catalog_scroll.pack(fill="both", expand=True)

        # ================= RIGHT PANE: BILL CART & SETTLEMENT =================
        right_card = SectionCard(
            self,
            title="2. Current Bill Cart & Settlement",
            subtitle="Adjust quantities, discount, GST, tender & complete payment",
        )
        right_card.grid(row=1, column=1, sticky="nsew", padx=(4, 6), pady=(0, 6))
        right_card.body.grid_rowconfigure(0, weight=1)
        right_card.body.grid_columnconfigure(0, weight=1)

        self.cart_scroll = ctk.CTkScrollableFrame(right_card.body, fg_color=Theme.BG_MUTED, corner_radius=8, height=130)
        self.cart_scroll.grid(row=0, column=0, sticky="nsew", pady=(0, 8))

        # Discount, Tax & Payment Row
        calc_frame = ctk.CTkFrame(right_card.body, fg_color=Theme.BG_MUTED, corner_radius=8)
        calc_frame.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        calc_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)

        # Discount %
        f_disc = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_disc.grid(row=0, column=0, sticky="ew", padx=8, pady=6)
        ctk.CTkLabel(f_disc, text="Discount %", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.entry_disc = ctk.CTkEntry(f_disc, height=30, **Theme.input_style(), font=accessibility_manager.get_font(11))
        self.entry_disc.pack(fill="x")
        self.entry_disc.insert(0, "0")
        self.entry_disc.bind("<KeyRelease>", lambda _e: self._recalc_totals())
        if not self.can_discount:
            self.entry_disc.configure(state="disabled")

        # Tax / GST %
        f_tax = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_tax.grid(row=0, column=1, sticky="ew", padx=6, pady=6)
        ctk.CTkLabel(f_tax, text="GST / Tax %", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.entry_tax = ctk.CTkEntry(f_tax, height=30, **Theme.input_style(), font=accessibility_manager.get_font(11))
        self.entry_tax.pack(fill="x")
        self.entry_tax.insert(0, "5")
        self.entry_tax.bind("<KeyRelease>", lambda _e: self._recalc_totals())

        # Payment Method
        f_pay = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_pay.grid(row=0, column=2, sticky="ew", padx=6, pady=6)
        ctk.CTkLabel(f_pay, text="Payment Method", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.payment_var = ctk.StringVar(value="Cash")
        self.opt_payment = ctk.CTkOptionMenu(
            f_pay,
            variable=self.payment_var,
            values=["Cash", "UPI", "Card", "Debit Card", "Insurance", "Other"],
            height=30,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
        )
        self.opt_payment.pack(fill="x")

        # Amount Paid
        f_paid = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_paid.grid(row=0, column=3, sticky="ew", padx=(6, 8), pady=6)
        ctk.CTkLabel(f_paid, text="Amount Paid (₹)", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.entry_paid = ctk.CTkEntry(f_paid, height=30, **Theme.input_style(), font=accessibility_manager.get_font(11, weight="bold"))
        self.entry_paid.pack(fill="x")
        self.entry_paid.insert(0, "0.00")
        self.entry_paid.bind("<KeyRelease>", self._on_paid_edited)

        # Row 1: Prescription Link, UTR / Payment Ref, Clinical Check Button
        f_rx = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_rx.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 6))
        ctk.CTkLabel(f_rx, text="Verified Rx UUID (Required if Rx Drug)", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.entry_rx_id = ctk.CTkEntry(f_rx, placeholder_text="Paste/select verified Rx UUID (for Rx drugs)", height=28, **Theme.input_style(), font=accessibility_manager.get_font(10))
        self.entry_rx_id.pack(fill="x")

        f_utr = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_utr.grid(row=1, column=2, sticky="ew", padx=6, pady=(0, 6))
        ctk.CTkLabel(f_utr, text="UPI / Card Txn Ref (UTR)", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.entry_payment_ref = ctk.CTkEntry(f_utr, placeholder_text="Optional for Cash; UTR for UPI/Card", height=28, **Theme.input_style(), font=accessibility_manager.get_font(10))
        self.entry_payment_ref.pack(fill="x")

        f_cdss = ctk.CTkFrame(calc_frame, fg_color="transparent")
        f_cdss.grid(row=1, column=3, sticky="ew", padx=(6, 8), pady=(0, 6))
        ctk.CTkLabel(f_cdss, text="Clinical Safety", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.btn_cdss_check = ctk.CTkButton(
            f_cdss,
            text="🛡 CDSS Check",
            height=28,
            corner_radius=6,
            fg_color=Theme.INFO_BG,
            hover_color="#BFDBFE",
            text_color=Theme.INFO_TEXT,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._run_clinical_check_ui,
        )
        self.btn_cdss_check.pack(fill="x")

        # Totals Summary Ribbon
        tot_box = ctk.CTkFrame(right_card.body, fg_color="transparent")
        tot_box.grid(row=2, column=0, sticky="ew", pady=(0, 4))
        self.lbl_subtotal_info = ctk.CTkLabel(
            tot_box,
            text="Subtotal: ₹0.00  |  Disc: -₹0.00  |  GST: +₹0.00",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED,
            anchor="w",
        )
        self.lbl_subtotal_info.pack(side="left")

        self.lbl_net_total = ctk.CTkLabel(
            tot_box,
            text="Grand Total: ₹0.00",
            font=accessibility_manager.get_font(16, weight="bold"),
            text_color=Theme.PRIMARY,
            anchor="e",
        )
        self.lbl_net_total.pack(side="right")

        bal_box = ctk.CTkFrame(right_card.body, fg_color="transparent")
        bal_box.grid(row=3, column=0, sticky="ew", pady=(0, 4))
        self.lbl_balance_info = ctk.CTkLabel(
            bal_box,
            text="Remaining Balance: ₹0.00   •   Change Returned: ₹0.00",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="e",
        )
        self.lbl_balance_info.pack(side="right")

        self.lbl_pos_status = ctk.CTkLabel(
            right_card.body,
            text="",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.DANGER_TEXT,
            anchor="w",
        )
        self.lbl_pos_status.grid(row=4, column=0, sticky="ew", pady=(0, 4))

        # Primary Payment / Save Action Row
        act_row = ctk.CTkFrame(right_card.body, fg_color="transparent")
        act_row.grid(row=5, column=0, sticky="ew", pady=(0, 5))

        self.btn_save_bill = ctk.CTkButton(
            act_row,
            text="💾 Save Bill",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            font=accessibility_manager.get_font(12, weight="bold"),
            cursor="hand2",
            command=self.save_bill,
        )
        self.btn_save_bill.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.btn_complete_payment = ctk.CTkButton(
            act_row,
            text="✓ Complete Payment",
            height=38,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SUCCESS_TEXT,
            hover_color="#059669",
            text_color="#FFFFFF",
            font=accessibility_manager.get_font(12, weight="bold"),
            cursor="hand2",
            command=self.complete_payment,
        )
        self.btn_complete_payment.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # Secondary Utilities Row: Preview, Print Invoice, Download PDF, Clear Bill, Cancel Bill
        util_row = ctk.CTkFrame(right_card.body, fg_color="transparent")
        util_row.grid(row=6, column=0, sticky="ew")

        self.btn_preview = ctk.CTkButton(
            util_row,
            text="Preview",
            width=72,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._preview_invoice,
        )
        self.btn_preview.pack(side="left", padx=(0, 4))

        self.btn_print = ctk.CTkButton(
            util_row,
            text="Print Invoice",
            width=96,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._print_bill,
        )
        self.btn_print.pack(side="left", padx=3)

        self.btn_pdf = ctk.CTkButton(
            util_row,
            text="Download PDF",
            width=102,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._download_pdf,
        )
        self.btn_pdf.pack(side="left", padx=3)

        self.btn_hold = ctk.CTkButton(
            util_row,
            text="Hold (F8)",
            width=82,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.WARNING_BG,
            hover_color="#FDE68A",
            text_color=Theme.WARNING_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._toggle_hold_resume,
        )
        self.btn_hold.pack(side="left", padx=3)

        self.after(200, self._bind_pos_shortcuts)

        self.btn_cancel = ctk.CTkButton(
            util_row,
            text="Cancel Bill",
            width=82,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.DANGER_BG,
            hover_color="#FCA5A5",
            text_color=Theme.DANGER_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._confirm_cancel_bill,
        )
        self.btn_cancel.pack(side="right", padx=(4, 0))

        self.btn_clear = ctk.CTkButton(
            util_row,
            text="Clear Bill",
            width=76,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MUTED,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self.clear_bill,
        )
        self.btn_clear.pack(side="right", padx=3)

        self._render_cart()

    # ================= PUBLIC DATA HOOKS =================
    def set_catalog_and_customers(
        self,
        batches: List[Dict[str, Any]],
        customers: Optional[List[Dict[str, Any]]] = None,
        next_invoice: Optional[str] = None,
    ):
        self.available_batches = batches or []
        if next_invoice and hasattr(self, "lbl_invoice_no"):
            self.lbl_invoice_no.configure(text=next_invoice)
        if customers is not None:
            self.customers_map = {}
            labels = ["Walk-in Patient"]
            for c in customers:
                name = c.get("name") or "Patient"
                phone = c.get("phone") or ""
                lbl = f"{name} ({phone})" if phone else name
                if lbl in self.customers_map:
                    lbl = f"{lbl} [{str(c.get('id', ''))[:4]}]"
                self.customers_map[lbl] = c
                labels.append(lbl)
            self.opt_customer.configure(values=labels)
        self.lbl_bill_meta.configure(
            text=f"{datetime.now().strftime('%d %b %Y, %I:%M %p')}  •  "
            f"{(self.api_client.current_user or {}).get('full_name') or (self.api_client.current_user or {}).get('username', 'Pharmacist')}"
        )
        self._render_catalog_list()

    def set_customer(self, customer_dict: Dict[str, Any]):
        self.entry_cust_name.delete(0, "end")
        self.entry_cust_name.insert(0, customer_dict.get("name", "Walk-in Patient"))
        self.entry_cust_phone.set_value(customer_dict.get("phone"))
        for lbl, rec in self.customers_map.items():
            if str(rec.get("id")) == str(customer_dict.get("id")):
                self.cust_select_var.set(lbl)
                break

    def _on_customer_selected(self, label: str):
        if label == "Walk-in Patient" or label not in self.customers_map:
            self.entry_cust_name.delete(0, "end")
            self.entry_cust_name.insert(0, "Walk-in Patient")
            self.entry_cust_phone.delete(0, "end")
            return
        cust = self.customers_map[label]
        self.entry_cust_name.delete(0, "end")
        self.entry_cust_name.insert(0, cust.get("name", ""))
        self.entry_cust_phone.set_value(cust.get("phone"))

    # ================= CATALOG & CART =================
    def _clear_pos_search(self):
        self.entry_pos_search.delete(0, "end")
        self._render_catalog_list()

    def _filtered_batches(self) -> List[Dict[str, Any]]:
        q = self.entry_pos_search.get().strip().lower()
        res = []
        for b in self.available_batches:
            if not q:
                res.append(b)
            else:
                hay = " ".join([
                    str(b.get("medicine_name", "")),
                    str(b.get("medicine_code", "")),
                    str(b.get("manufacturer", "")),
                    str(b.get("batch_number", "")),
                    str(b.get("medicine_id", "")),
                ]).lower()
                if q in hay:
                    res.append(b)
        return res[:40]

    def _render_catalog_list(self):
        for w in self.catalog_scroll.winfo_children():
            w.destroy()
        items = self._filtered_batches()
        if not items:
            ctk.CTkLabel(
                self.catalog_scroll,
                text="No medicines matching search criteria.",
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MUTED,
            ).pack(pady=24)
            return

        for b in items:
            qty_avail = int(b.get("quantity", 0) or 0)
            is_exp = bool(b.get("is_expired", False))
            days_left = int(b.get("days_until_expiry", 999) or 999)
            near_exp = (not is_exp) and days_left <= 30

            row = ctk.CTkFrame(
                self.catalog_scroll,
                fg_color=Theme.DANGER_BG if is_exp else (Theme.WARNING_BG if near_exp else Theme.BG_MUTED),
                corner_radius=8,
            )
            row.pack(fill="x", pady=3, padx=2)

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=10, pady=6)
            brand_tag = f" • {b.get('manufacturer')}" if b.get("manufacturer") else ""
            ctk.CTkLabel(
                info,
                text=f"{b.get('medicine_name', 'Medicine')} ({b.get('medicine_code') or 'SKU'}){brand_tag}",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w",
            ).pack(fill="x")

            exp_tag = "EXPIRED (BLOCKED)" if is_exp else (f"EXPIRING IN {days_left}d" if near_exp else f"Exp: {b.get('expiry_date')}")
            ctk.CTkLabel(
                info,
                text=f"Batch: {b.get('batch_number')}  •  {exp_tag}  •  Stock: {qty_avail}u",
                font=accessibility_manager.get_font(10),
                text_color=Theme.DANGER_TEXT if is_exp else (Theme.WARNING_TEXT if near_exp else Theme.TEXT_MUTED),
                anchor="w",
            ).pack(fill="x")

            right = ctk.CTkFrame(row, fg_color="transparent")
            right.pack(side="right", padx=8, pady=6)
            ctk.CTkLabel(
                right,
                text=f"₹{float(b.get('selling_price', 0) or 0):.2f}",
                font=accessibility_manager.get_font(12, weight="bold"),
                text_color=Theme.PRIMARY,
            ).pack(side="left", padx=(0, 8))

            can_add = (not is_exp) and qty_avail > 0
            ctk.CTkButton(
                right,
                text="+ Add" if can_add else ("Expired" if is_exp else "Out"),
                width=58,
                height=28,
                corner_radius=6,
                fg_color=Theme.PRIMARY if can_add else Theme.SECONDARY,
                hover_color=Theme.PRIMARY_HOVER if can_add else Theme.SECONDARY,
                text_color="#FFFFFF" if can_add else Theme.TEXT_MUTED,
                state="normal" if can_add else "disabled",
                font=accessibility_manager.get_font(11, weight="bold"),
                command=lambda batch=b: self._add_batch_to_cart(batch),
            ).pack(side="left")

    def _quick_add_first(self, _e=None):
        for b in self._filtered_batches():
            if not b.get("is_expired") and int(b.get("quantity", 0) or 0) > 0:
                self._add_batch_to_cart(b)
                return

    def _add_batch_to_cart(self, batch: Dict[str, Any]):
        if batch.get("is_expired"):
            self.lbl_pos_status.configure(text="Blocked: Expired medicine batch cannot be billed.", text_color=Theme.DANGER_TEXT)
            return
        b_id = str(batch.get("id") or batch.get("batch_id"))
        max_qty = int(batch.get("quantity") if batch.get("quantity") is not None else (batch.get("available_quantity") or 0))
        if max_qty <= 0:
            self.lbl_pos_status.configure(text="Out of stock for selected batch.", text_color=Theme.DANGER_TEXT)
            return
        price = float(batch.get("selling_price", 0) or 0)

        for it in self.cart_items:
            if it["batch_id"] == b_id:
                if it["quantity"] + 1 > max_qty:
                    self.lbl_pos_status.configure(
                        text=f"Stock cap reached: {it['medicine_name']} only has {max_qty} units left.",
                        text_color=Theme.DANGER_TEXT,
                    )
                    return
                it["quantity"] += 1
                it["subtotal"] = round(it["quantity"] * it["unit_price"], 2)
                self._refresh_rx_warning()
                self._render_cart()
                self._recalc_totals()
                return

        self.cart_items.append({
            "batch_id": b_id,
            "medicine_name": batch.get("medicine_name", "Medicine"),
            "medicine_code": batch.get("medicine_code", ""),
            "batch_number": batch.get("batch_number", ""),
            "expiry_date": str(batch.get("expiry_date", "")),
            "unit_price": price,
            "quantity": 1,
            "max_qty": max_qty,
            "prescription_required": bool(batch.get("prescription_required", False)),
            "subtotal": round(price, 2),
        })
        self._refresh_rx_warning()
        self._render_cart()
        self._recalc_totals()

    def _refresh_rx_warning(self):
        rx_meds = [it["medicine_name"] for it in self.cart_items if it.get("prescription_required")]
        if rx_meds:
            self.lbl_pos_status.configure(
                text=f"⚕ Rx-Only item(s) in cart ({', '.join(rx_meds[:2])}) — Verify doctor prescription before billing.",
                text_color=Theme.WARNING_TEXT,
            )
        else:
            self.lbl_pos_status.configure(text="")

    def _bind_pos_shortcuts(self):
        try:
            top = self.winfo_toplevel()
            top.bind("<F2>", lambda _e: self.entry_pos_search.focus_set() if self.winfo_ismapped() else None, add="+")
            top.bind("<F8>", lambda _e: self._toggle_hold_resume() if self.winfo_ismapped() else None, add="+")
            top.bind("<F9>", lambda _e: self.complete_payment() if self.winfo_ismapped() else None, add="+")
        except Exception:
            pass

    def _toggle_hold_resume(self):
        if self.cart_items:
            draft = {
                "cart_items": list(self.cart_items),
                "cust_label": self.cust_select_var.get(),
                "cust_name": self.entry_cust_name.get(),
                "cust_phone": self.entry_cust_phone.get(),
                "disc": self.entry_disc.get(),
                "tax": self.entry_tax.get(),
            }
            self.held_bills.append(draft)
            self.clear_bill()
            self.btn_hold.configure(text=f"Resume ({len(self.held_bills)})")
            self.lbl_pos_status.configure(
                text=f"Draft bill parked on Hold ({len(self.held_bills)} held).",
                text_color=Theme.WARNING_TEXT,
            )
        elif self.held_bills:
            draft = self.held_bills.pop()
            self.cart_items = list(draft["cart_items"])
            self.cust_select_var.set(draft.get("cust_label", "Walk-in Patient"))
            self.entry_cust_name.delete(0, "end")
            self.entry_cust_name.insert(0, draft.get("cust_name", "Walk-in Patient"))
            self.entry_cust_phone.set_value(draft.get("cust_phone", ""))
            if self.can_discount:
                self.entry_disc.delete(0, "end")
                self.entry_disc.insert(0, draft.get("disc", "0"))
            self.entry_tax.delete(0, "end")
            self.entry_tax.insert(0, draft.get("tax", "5"))
            self.btn_hold.configure(text=f"Resume ({len(self.held_bills)})" if self.held_bills else "Hold (F8)")
            self._render_cart()
            self._recalc_totals()
            self._refresh_rx_warning()
        else:
            self.lbl_pos_status.configure(text="No active items to hold and no held bills queued.", text_color=Theme.TEXT_MUTED)

    def _step_qty(self, idx: int, delta: int):
        if not (0 <= idx < len(self.cart_items)):
            return
        it = self.cart_items[idx]
        nxt = it["quantity"] + delta
        if nxt <= 0:
            self.cart_items.pop(idx)
        elif nxt > it["max_qty"]:
            self.lbl_pos_status.configure(
                text=f"Cannot exceed {it['max_qty']} available units for {it['medicine_name']}.",
                text_color=Theme.DANGER_TEXT,
            )
            return
        else:
            it["quantity"] = nxt
            it["subtotal"] = round(nxt * it["unit_price"], 2)
            self.lbl_pos_status.configure(text="")
        self._render_cart()
        self._recalc_totals()

    def _render_cart(self):
        for w in self.cart_scroll.winfo_children():
            w.destroy()
        if not self.cart_items:
            ctk.CTkLabel(
                self.cart_scroll,
                text="Cart is empty. Select medicines on the left to build a bill.",
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MUTED,
            ).pack(pady=32)
            self._recalc_totals()
            return

        for idx, it in enumerate(self.cart_items):
            row = ctk.CTkFrame(self.cart_scroll, fg_color=Theme.BG_CARD, corner_radius=6)
            row.pack(fill="x", pady=2, padx=4)
            ctk.CTkLabel(
                row,
                text=f"{it['medicine_name']} ({it['batch_number']}) • Max {it['max_qty']}u",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w",
            ).pack(side="left", padx=8, pady=6, fill="x", expand=True)

            ctrl = ctk.CTkFrame(row, fg_color="transparent")
            ctrl.pack(side="right", padx=6, pady=4)
            ctk.CTkButton(ctrl, text="-", width=26, height=24, fg_color=Theme.SECONDARY, text_color=Theme.TEXT_MAIN, command=lambda i=idx: self._step_qty(i, -1)).pack(side="left", padx=2)
            ctk.CTkLabel(ctrl, text=str(it["quantity"]), width=28, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
            ctk.CTkButton(ctrl, text="+", width=26, height=24, fg_color=Theme.SECONDARY, text_color=Theme.TEXT_MAIN, command=lambda i=idx: self._step_qty(i, 1)).pack(side="left", padx=2)
            ctk.CTkLabel(ctrl, text=f"₹{it['subtotal']:.2f}", width=74, anchor="e", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.PRIMARY).pack(side="left", padx=(6, 4))
            ctk.CTkButton(ctrl, text="✕", width=26, height=24, fg_color=Theme.DANGER_BG, hover_color="#FCA5A5", text_color=Theme.DANGER_TEXT, command=lambda i=idx: self._step_qty(i, -it["quantity"])).pack(side="left", padx=2)

        self._recalc_totals()

    def _on_paid_edited(self, _e=None):
        self._paid_manually_edited = True
        self._recalc_totals(update_paid_default=False)

    def _compute_totals(self) -> Dict[str, float]:
        sub = round(sum(float(it["subtotal"]) for it in self.cart_items), 2)
        try:
            disc_p = max(0.0, min(100.0, float(self.entry_disc.get().strip() or 0)))
        except ValueError:
            disc_p = 0.0
        try:
            tax_p = max(0.0, min(100.0, float(self.entry_tax.get().strip() or 0)))
        except ValueError:
            tax_p = 0.0
        disc_a = round(sub * (disc_p / 100.0), 2)
        taxable = max(0.0, sub - disc_a)
        tax_a = round(taxable * (tax_p / 100.0), 2)
        grand = round(taxable + tax_a, 2)
        try:
            paid = max(0.0, float(self.entry_paid.get().strip() or 0))
        except ValueError:
            paid = 0.0
        balance = round(max(0.0, grand - paid), 2)
        change = round(max(0.0, paid - grand), 2)
        return {
            "subtotal": sub,
            "disc_pct": disc_p,
            "disc_amt": disc_a,
            "tax_pct": tax_p,
            "tax_amt": tax_a,
            "grand": grand,
            "paid": paid,
            "balance": balance,
            "change": change,
        }

    def _recalc_totals(self, update_paid_default: bool = True):
        # Compute base grand total first so Amount Paid can track Grand Total automatically
        sub = round(sum(float(it["subtotal"]) for it in self.cart_items), 2)
        try:
            disc_p = max(0.0, min(100.0, float(self.entry_disc.get().strip() or 0)))
        except ValueError:
            disc_p = 0.0
        try:
            tax_p = max(0.0, min(100.0, float(self.entry_tax.get().strip() or 0)))
        except ValueError:
            tax_p = 0.0
        disc_a = round(sub * (disc_p / 100.0), 2)
        taxable = max(0.0, sub - disc_a)
        tax_a = round(taxable * (tax_p / 100.0), 2)
        grand = round(taxable + tax_a, 2)

        if update_paid_default and not self._paid_manually_edited:
            self.entry_paid.delete(0, "end")
            self.entry_paid.insert(0, f"{grand:.2f}")

        t = self._compute_totals()
        self.lbl_subtotal_info.configure(text=f"Subtotal: ₹{t['subtotal']:.2f}  |  Disc: -₹{t['disc_amt']:.2f}  |  GST: +₹{t['tax_amt']:.2f}")
        self.lbl_net_total.configure(text=f"Grand Total: ₹{t['grand']:.2f}")
        self.lbl_balance_info.configure(text=f"Remaining Balance: ₹{t['balance']:.2f}   •   Change Returned: ₹{t['change']:.2f}")

    # ================= ACTIONS: SAVE / PREVIEW / PDF / PRINT / CLEAR / CANCEL =================
    def clear_bill(self):
        self.cart_items.clear()
        self._draft_idempotency_key = uuid.uuid4().hex[:24]
        self._paid_manually_edited = False
        self.cust_select_var.set("Walk-in Patient")
        self.entry_cust_name.delete(0, "end")
        self.entry_cust_name.insert(0, "Walk-in Patient")
        self.entry_cust_phone.delete(0, "end")
        if self.can_discount:
            self.entry_disc.delete(0, "end")
            self.entry_disc.insert(0, "0")
        if hasattr(self, "entry_rx_id"):
            self.entry_rx_id.delete(0, "end")
        if hasattr(self, "entry_payment_ref"):
            self.entry_payment_ref.delete(0, "end")
        self._pending_clinical_override = None
        self._pending_fefo_override = None
        self.lbl_pos_status.configure(text="")
        self._render_cart()

    def _scan_gs1_barcode(self):
        code = self.entry_pos_search.get().strip()
        if not code:
            self.lbl_pos_status.configure(text="Enter or scan a GS1-128 / SKU / batch barcode first.", text_color=Theme.WARNING_TEXT)
            return
        try:
            res = self.api_client.scan_barcode(code)
            batch_info = res.get("batch")
            if batch_info:
                match = next((b for b in self.available_batches if str(b.get("id")) == str(batch_info["id"])), None)
                if match:
                    self._add_to_cart(match)
                    self.lbl_pos_status.configure(
                        text=f"✓ Scanned {res.get('parsed', {}).get('format', 'CODE')}: added {match.get('medicine_name')} ({match.get('batch_number')})",
                        text_color=Theme.SUCCESS_TEXT,
                    )
                    return
            med_info = res.get("medicine")
            if med_info:
                self.entry_pos_search.delete(0, "end")
                self.entry_pos_search.insert(0, med_info.get("medicine_code") or med_info.get("name") or "")
                self._render_catalog_list()
                self.lbl_pos_status.configure(text=f"✓ Matched catalog item: {med_info.get('name')}", text_color=Theme.INFO_TEXT)
            else:
                self.lbl_pos_status.configure(text=f"No active inventory matched barcode '{code}'.", text_color=Theme.DANGER_TEXT)
        except Exception as exc:
            self.lbl_pos_status.configure(text=f"Scan error: {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

    def _run_clinical_check_ui(self):
        if not self.cart_items:
            self.lbl_pos_status.configure(text="Add medicines to cart before running CDSS safety screening.", text_color=Theme.TEXT_MUTED)
            return
        selected_cust = self.customers_map.get(self.cust_select_var.get())
        cust_id = selected_cust.get("id") if selected_cust else None
        med_ids = [str(it.get("medicine_id")) for it in self.cart_items if it.get("medicine_id")]
        med_names = [str(it.get("medicine_name")) for it in self.cart_items if it.get("medicine_name")]
        rx_txt = self.entry_rx_id.get().strip() if hasattr(self, "entry_rx_id") else ""
        try:
            res = self.api_client.run_clinical_check(
                customer_id=cust_id,
                medicine_ids=med_ids,
                medicine_names=med_names,
                prescription_id=rx_txt or None,
            )
            alerts = []
            for a in res.get("allergy_alerts", []):
                alerts.append(a["message"])
            for d in res.get("ddi_alerts", []):
                alerts.append(f"DDI [{d['severity']}]: {d['ingredient_pair']}")
            for l in res.get("lasa_warnings", []):
                alerts.append(l["message"])
            if not alerts and not res.get("rx_warnings"):
                self.lbl_pos_status.configure(text="✓ CDSS Check Clean: No allergies, interactions, or LASA warnings.", text_color=Theme.SUCCESS_TEXT)
            elif res.get("contraindicated_hard_stop") or res.get("requires_pharmacist_override"):
                self.lbl_pos_status.configure(text="⛔ CLINICAL ALERT: " + " | ".join(alerts[:2]), text_color=Theme.DANGER_TEXT)
            else:
                self.lbl_pos_status.configure(text="⚠ CDSS Advisory: " + " | ".join(alerts[:2]), text_color=Theme.WARNING_TEXT)
        except Exception as exc:
            self.lbl_pos_status.configure(text=f"CDSS error: {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)

    def _confirm_cancel_bill(self):
        if not self.cart_items:
            self.clear_bill()
            return
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Cancel Current Bill?",
            message="Discard all medicines and reset the current draft bill?",
            confirm_text="Cancel Bill",
            is_destructive=True,
            on_confirm=self.clear_bill,
        )

    def _build_preview_dict(self) -> Dict[str, Any]:
        t = self._compute_totals()
        user = self.api_client.current_user or {}
        return {
            "invoice_number": self.lbl_invoice_no.cget("text"),
            "customer_name": self.entry_cust_name.get().strip() or "Walk-in Patient",
            "customer_phone": self.entry_cust_phone.get().strip() or None,
            "payment_method": self.payment_var.get(),
            "payment_status": "DRAFT (UNSAVED)" if t["grand"] > 0 else "DRAFT",
            "subtotal": t["subtotal"],
            "discount_percent": t["disc_pct"],
            "discount_amount": t["disc_amt"],
            "tax_percent": t["tax_pct"],
            "tax_amount": t["tax_amt"],
            "total_amount": t["grand"],
            "amount_paid": t["paid"],
            "balance_due": t["balance"],
            "change_returned": t["change"],
            "cashier_name": user.get("full_name") or user.get("username") or "Pharmacist",
            "created_at": datetime.now().isoformat(),
            "items": list(self.cart_items),
        }

    def _preview_invoice(self):
        target = self._build_preview_dict() if self.cart_items else self.last_saved_sale
        if not target:
            self.lbl_pos_status.configure(text="Add items or save a bill first to preview invoice.", text_color=Theme.DANGER_TEXT)
            return
        if self.on_preview_sale:
            self.on_preview_sale(target)

    def _download_pdf(self):
        target = self.last_saved_sale or (self._build_preview_dict() if self.cart_items else None)
        if not target:
            self.lbl_pos_status.configure(text="Nothing to export. Add items or save a bill first.", text_color=Theme.DANGER_TEXT)
            return
        try:
            from app.utils.pdf_utils import generate_invoice_pdf
            inv_no = target.get("invoice_number", "INV-DRAFT")
            os.makedirs("exports/invoices", exist_ok=True)
            out_path = os.path.join("exports", "invoices", f"{inv_no}.pdf")
            saved_path = generate_invoice_pdf(target, out_path)
            self.lbl_pos_status.configure(text=f"✓ PDF saved: {saved_path}", text_color=Theme.SUCCESS_TEXT)
        except Exception as exc:
            self.lbl_pos_status.configure(text=f"PDF export error: {exc}", text_color=Theme.DANGER_TEXT)

    def _print_bill(self):
        target = self.last_saved_sale or (self._build_preview_dict() if self.cart_items else None)
        if not target:
            self.lbl_pos_status.configure(text="Nothing to print. Save or add items first.", text_color=Theme.DANGER_TEXT)
            return
        try:
            from app.utils.pdf_utils import generate_invoice_pdf
            inv_no = target.get("invoice_number", "INV-DRAFT")
            os.makedirs("exports/invoices", exist_ok=True)
            out_path = os.path.abspath(os.path.join("exports", "invoices", f"{inv_no}.pdf"))
            generate_invoice_pdf(target, out_path)
            self.lbl_pos_status.configure(text=f"✓ Print-ready invoice exported: {out_path}", text_color=Theme.SUCCESS_TEXT)
            if os.name == "nt" and not os.environ.get("PYTEST_CURRENT_TEST"):
                try:
                    os.startfile(out_path)
                except Exception:
                    pass
        except Exception as exc:
            self.lbl_pos_status.configure(text=f"Print error: {exc}", text_color=Theme.DANGER_TEXT)

    def complete_payment(self):
        if not self.cart_items:
            self.lbl_pos_status.configure(text="Add at least one medicine before completing payment.", text_color=Theme.DANGER_TEXT)
            return
        totals = self._compute_totals()
        if totals["paid"] < totals["grand"]:
            self.entry_paid.delete(0, "end")
            self.entry_paid.insert(0, f"{totals['grand']:.2f}")
            self._paid_manually_edited = False
            self._recalc_totals(update_paid_default=False)
        self.save_bill()

    def save_bill(self):
        if self._is_submitting:
            return
        if not self.cart_items:
            self.lbl_pos_status.configure(text="Cannot save an empty bill. Add at least one medicine.", text_color=Theme.DANGER_TEXT)
            return

        try:
            disc_pct = float(self.entry_disc.get().strip() or 0)
            tax_pct = float(self.entry_tax.get().strip() or 0)
            paid_amt = float(self.entry_paid.get().strip() or 0)
        except ValueError:
            self.lbl_pos_status.configure(text="Invalid discount, GST, or amount paid numeric value.", text_color=Theme.DANGER_TEXT)
            return

        if disc_pct < 0 or disc_pct > 100 or tax_pct < 0 or tax_pct > 100 or paid_amt < 0:
            self.lbl_pos_status.configure(text="Discount/GST must be 0–100% and Amount Paid cannot be negative.", text_color=Theme.DANGER_TEXT)
            return

        ok_ph, cust_phone, err_msg = self.entry_cust_phone.validate(required=False)
        if not ok_ph:
            self.lbl_pos_status.configure(text=err_msg, text_color=Theme.DANGER_TEXT)
            return

        selected_cust = self.customers_map.get(self.cust_select_var.get())
        user = self.api_client.current_user or {}
        rx_val = self.entry_rx_id.get().strip() if hasattr(self, "entry_rx_id") else ""
        utr_val = self.entry_payment_ref.get().strip() if hasattr(self, "entry_payment_ref") else ""
        ovr = getattr(self, "_pending_clinical_override", None) or {}
        fefo_ovr = getattr(self, "_pending_fefo_override", None) or {}
        payload = {
            "customer_id": selected_cust.get("id") if selected_cust else None,
            "customer_name": self.entry_cust_name.get().strip() or "Walk-in Patient",
            "customer_phone": cust_phone,
            "payment_method": self.payment_var.get(),
            "payment_reference": utr_val or None,
            "discount_percent": disc_pct,
            "tax_percent": tax_pct,
            "amount_paid": paid_amt,
            "prescription_id": rx_val or None,
            "fefo_override_reason": fefo_ovr.get("reason"),
            "supervisor_pin": fefo_ovr.get("supervisor_pin"),
            "clinical_override_reason": ovr.get("reason"),
            "pharmacist_username": ovr.get("pharmacist_username"),
            "pharmacist_pin": ovr.get("pharmacist_pin"),
            "idempotency_key": self._draft_idempotency_key,
            "cashier_name": user.get("full_name") or user.get("username") or "Pharmacist",
            "items": [
                {
                    "batch_id": it["batch_id"],
                    "quantity": it["quantity"],
                    "unit_price": it["unit_price"],
                }
                for it in self.cart_items
            ],
        }

        self._is_submitting = True
        self.btn_save_bill.configure(state="disabled", text="Saving Bill...")
        self.btn_complete_payment.configure(state="disabled")
        self.lbl_pos_status.configure(text="Committing bill & deducting stock...", text_color=Theme.TEXT_MUTED)

        run_in_background(
            lambda: self.api_client.create_sale(payload),
            on_success=self._on_save_success,
            on_error=self._on_save_error,
            widget=self,
        )

    def _on_save_success(self, created_sale: Dict[str, Any]):
        self._is_submitting = False
        self.btn_save_bill.configure(state="normal", text="💾 Save Bill")
        self.btn_complete_payment.configure(state="normal")
        self.last_saved_sale = created_sale
        self.clear_bill()
        self.lbl_pos_status.configure(
            text=f"✓ Bill {created_sale.get('invoice_number')} saved & inventory updated (Total ₹{float(created_sale.get('total_amount', 0)):.2f}).",
            text_color=Theme.SUCCESS_TEXT,
        )
        if self.on_sale_saved:
            self.on_sale_saved(created_sale)

    def _on_save_error(self, exc: Exception):
        self._is_submitting = False
        self.btn_save_bill.configure(state="normal", text="💾 Save Bill")
        self.btn_complete_payment.configure(state="normal")
        clean_err = str(exc).replace("RuntimeError: ", "")
        if "FEFO BLOCK" in clean_err:
            self._prompt_fefo_override(clean_err)
        self.lbl_pos_status.configure(text=f"⚠ {clean_err}", text_color=Theme.DANGER_TEXT)

    def _prompt_fefo_override(self, message: str):
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title("FEFO Supervisor PIN Override")
        win.geometry("430x290")
        win.resizable(False, False)
        Theme.style_modal(win)
        win.grab_set()
        win.bind("<Escape>", lambda _e: win.destroy())

        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=14)
        ctk.CTkLabel(box, text="FEFO Batch Exception Authorization", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.WARNING_TEXT).pack(anchor="w")
        ctk.CTkLabel(box, text=message, font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED, wraplength=390, justify="left").pack(anchor="w", pady=(4, 10))

        ctk.CTkLabel(box, text="Supervisor PIN *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        ent_pin = ctk.CTkEntry(box, show="•", height=32, **Theme.input_style())
        ent_pin.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(box, text="Mandatory Override Reason *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        ent_reason = ctk.CTkEntry(box, placeholder_text="e.g. Patient requested intact outer carton", height=32, **Theme.input_style())
        ent_reason.pack(fill="x", pady=(2, 8))

        lbl_e = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(10))
        lbl_e.pack(anchor="w")

        def _apply():
            pin = ent_pin.get().strip()
            rsn = ent_reason.get().strip()
            if len(pin) < 4 or len(rsn) < 3:
                lbl_e.configure(text="Enter valid Supervisor PIN and reason (min 3 chars).")
                return
            self._pending_fefo_override = {"supervisor_pin": pin, "reason": rsn}
            win.destroy()
            self.save_bill()

        ctk.CTkButton(box, text="Authorize & Retry Save Bill", height=36, fg_color=Theme.PRIMARY, command=_apply).pack(fill="x", pady=(8, 0))
