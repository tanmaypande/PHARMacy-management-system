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
        self._catalog_page: int = 1
        self._catalog_page_size: int = 20
        self._search_after_id = None
        self._totals_after_id = None
        self._last_catalog_sig = None
        self._catalog_row_pool: List[Dict[str, Any]] = []
        self._catalog_empty_lbl: Optional[ctk.CTkLabel] = None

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
        self.entry_pos_search.bind("<KeyRelease>", self._schedule_catalog_filter)
        self.entry_pos_search.bind("<Return>", self._quick_add_first)
        self.entry_pos_search.bind("<Destroy>", self._cancel_timers, add="+")

        self.cat_filter_var = ctk.StringVar(value="All Categories")
        self.opt_cat_filter = ctk.CTkOptionMenu(
            s_bar,
            variable=self.cat_filter_var,
            values=["All Categories"],
            width=128,
            height=34,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self._on_catalog_filter_change(),
        )
        self.opt_cat_filter.pack(side="left", padx=(0, 6))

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
            width=52,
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

        # Compact Catalog Pager Footer (keeps rendering snappy even with 500+ medicines)
        cat_pager = ctk.CTkFrame(left_card.body, fg_color="transparent")
        cat_pager.pack(fill="x", pady=(6, 0))
        self.lbl_catalog_count = ctk.CTkLabel(
            cat_pager,
            text="0 medicines loaded",
            font=accessibility_manager.get_font(10),
            text_color=Theme.TEXT_MUTED,
        )
        self.lbl_catalog_count.pack(side="left")
        self.btn_cat_next = ctk.CTkButton(
            cat_pager, text="Next ▶", width=60, height=24, corner_radius=5,
            fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT, font=accessibility_manager.get_font(10, weight="bold"),
            command=self._next_catalog_page,
        )
        self.btn_cat_next.pack(side="right", padx=(4, 0))
        self.lbl_cat_page = ctk.CTkLabel(
            cat_pager, text="1 / 1", width=44,
            font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN,
        )
        self.lbl_cat_page.pack(side="right")
        self.btn_cat_prev = ctk.CTkButton(
            cat_pager, text="◀ Prev", width=60, height=24, corner_radius=5,
            fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT, font=accessibility_manager.get_font(10, weight="bold"),
            command=self._prev_catalog_page,
        )
        self.btn_cat_prev.pack(side="right", padx=(0, 4))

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
        self._last_catalog_sig = None
        if hasattr(self, "opt_cat_filter"):
            cats = sorted({str(b.get("category_name")).strip() for b in self.available_batches if b.get("category_name")})
            vals = ["All Categories"] + cats
            self.opt_cat_filter.configure(values=vals)
            if self.cat_filter_var.get() not in vals:
                self.cat_filter_var.set("All Categories")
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
    def _cancel_timers(self, _e=None):
        for attr in ("_search_after_id", "_totals_after_id"):
            aid = getattr(self, attr, None)
            if aid:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)

    def _schedule_catalog_filter(self, _e=None):
        if self._search_after_id:
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
        self._search_after_id = self.after(110, self._on_catalog_filter_change)

    def _on_catalog_filter_change(self):
        self._search_after_id = None
        if not self.winfo_exists():
            return
        self._catalog_page = 1
        self._render_catalog_list()

    def _prev_catalog_page(self):
        if self._catalog_page > 1:
            self._catalog_page -= 1
            self._render_catalog_list(force=True)

    def _next_catalog_page(self):
        total = len(self._filtered_batches())
        total_pages = max(1, (total + self._catalog_page_size - 1) // self._catalog_page_size)
        if self._catalog_page < total_pages:
            self._catalog_page += 1
            self._render_catalog_list(force=True)

    def _clear_pos_search(self):
        self.entry_pos_search.delete(0, "end")
        if hasattr(self, "cat_filter_var"):
            self.cat_filter_var.set("All Categories")
        self._catalog_page = 1
        self._render_catalog_list(force=True)

    def _filtered_batches(self) -> List[Dict[str, Any]]:
        q = self.entry_pos_search.get().strip().lower()
        cat_f = self.cat_filter_var.get() if hasattr(self, "cat_filter_var") else "All Categories"
        res = []
        for b in self.available_batches:
            if cat_f and cat_f != "All Categories":
                if str(b.get("category_name") or "").strip().lower() != cat_f.lower():
                    continue
            if not q:
                res.append(b)
            else:
                if (
                    q in str(b.get("medicine_name") or "").lower()
                    or q in str(b.get("generic_name") or "").lower()
                    or q in str(b.get("category_name") or "").lower()
                    or q in str(b.get("medicine_code") or "").lower()
                    or q in str(b.get("manufacturer") or "").lower()
                    or q in str(b.get("batch_number") or "").lower()
                    or q in str(b.get("medicine_id") or "").lower()
                ):
                    res.append(b)
        # Prioritize eligible batches first (Active + Non-expired + In-stock), keeping FEFO order inside each tier
        res.sort(
            key=lambda b: (
                0 if (b.get("is_active", True) and not b.get("is_expired") and int(b.get("quantity") if b.get("quantity") is not None else (b.get("available_quantity") or 0)) > 0) else 1,
                str(b.get("expiry_date") or "9999-12-31"),
            )
        )
        return res

    def _render_catalog_list(self, force: bool = False):
        items_all = self._filtered_batches()
        total = len(items_all)
        total_pages = max(1, (total + self._catalog_page_size - 1) // self._catalog_page_size)
        if self._catalog_page > total_pages:
            self._catalog_page = total_pages
        start = (self._catalog_page - 1) * self._catalog_page_size
        end = min(start + self._catalog_page_size, total)
        page_items = items_all[start:end]

        sig = (
            self._catalog_page,
            tuple(
                (
                    str(b.get("id") or b.get("batch_id")),
                    int(b.get("quantity") if b.get("quantity") is not None else (b.get("available_quantity") or 0)),
                    bool(b.get("is_expired", False)),
                    bool(b.get("is_active", True)),
                )
                for b in page_items
            ),
        )
        if not force and sig == self._last_catalog_sig:
            return
        self._last_catalog_sig = sig

        if hasattr(self, "lbl_catalog_count"):
            if total == 0:
                self.lbl_catalog_count.configure(text="0 matching lots")
            else:
                self.lbl_catalog_count.configure(text=f"Showing {start + 1}–{end} of {total} lots")
            self.lbl_cat_page.configure(text=f"{self._catalog_page} / {total_pages}")
            self.btn_cat_prev.configure(state="normal" if self._catalog_page > 1 else "disabled")
            self.btn_cat_next.configure(state="normal" if self._catalog_page < total_pages else "disabled")

        if not page_items:
            for slot in self._catalog_row_pool:
                slot["btn"].configure(text="")
                slot["row"].pack_forget()
            if self._catalog_empty_lbl is None or not self._catalog_empty_lbl.winfo_exists():
                self._catalog_empty_lbl = ctk.CTkLabel(
                    self.catalog_scroll,
                    text="No medicines matching search or category filter.",
                    font=accessibility_manager.get_font(11),
                    text_color=Theme.TEXT_MUTED,
                )
            self._catalog_empty_lbl.pack(pady=24)
            return

        if self._catalog_empty_lbl is not None and self._catalog_empty_lbl.winfo_exists():
            self._catalog_empty_lbl.pack_forget()

        font_title = accessibility_manager.get_font(11, weight="bold")
        font_meta = accessibility_manager.get_font(10)
        font_price = accessibility_manager.get_font(12, weight="bold")
        font_btn = accessibility_manager.get_font(11, weight="bold")

        for idx, b in enumerate(page_items):
            qty_avail = int(b.get("quantity") if b.get("quantity") is not None else (b.get("available_quantity") or 0))
            is_exp = bool(b.get("is_expired", False))
            is_act = bool(b.get("is_active", True))
            days_left = int(b.get("days_until_expiry", 999) or 999)
            near_exp = (not is_exp) and is_act and qty_avail > 0 and days_left <= 30
            reorder_lvl = int(b.get("reorder_level", 10) or 10)
            low_stock = (not is_exp) and is_act and 0 < qty_avail <= reorder_lvl
            can_add = is_act and (not is_exp) and qty_avail > 0

            row_bg = Theme.DANGER_BG if (is_exp or not is_act) else (Theme.WARNING_BG if (near_exp or qty_avail <= 0) else Theme.BG_MUTED)
            med_title = str(b.get("medicine_name") or "Medicine")
            sku = str(b.get("medicine_code") or "SKU")
            brand_tag = f" • {b.get('manufacturer')}" if b.get("manufacturer") else ""
            full_title = f"{med_title} ({sku}){brand_tag}"
            if len(full_title) > 54:
                full_title = full_title[:52] + "…"
            rx_prefix = "Rx " if b.get("prescription_required") else ""
            exp_tag = "EXPIRED (BLOCKED)" if is_exp else ("INACTIVE LOT" if not is_act else (f"EXPIRING {days_left}d" if near_exp else f"Exp: {b.get('expiry_date')}"))
            stock_tag = "OUT OF STOCK (0u)" if qty_avail <= 0 else (f"LOW STOCK: {qty_avail}u" if low_stock else f"Stock: {qty_avail}u")
            cat_tag = f"{b.get('category_name')} • " if b.get("category_name") else ""
            meta_text = f"{cat_tag}Lot: {b.get('batch_number')} • {exp_tag} • {stock_tag}"
            meta_color = Theme.DANGER_TEXT if (is_exp or not is_act or qty_avail <= 0) else (Theme.WARNING_TEXT if (near_exp or low_stock) else Theme.TEXT_MUTED)
            btn_label = "+ Add" if can_add else ("Expired" if is_exp else ("Inactive" if not is_act else "Out"))

            if idx >= len(self._catalog_row_pool):
                # Create lightweight flat row once & reuse cleanly across searches/pages
                row = ctk.CTkFrame(self.catalog_scroll, fg_color=row_bg, corner_radius=0)
                row.grid_columnconfigure(0, weight=1)
                row.grid_columnconfigure(1, weight=0, minsize=68)
                row.grid_columnconfigure(2, weight=0, minsize=76)
                lbl_t = ctk.CTkLabel(row, text="", font=font_title, text_color=Theme.TEXT_MAIN, anchor="w")
                lbl_t.grid(row=0, column=0, sticky="ew", padx=(10, 6), pady=(5, 0))
                lbl_m = ctk.CTkLabel(row, text="", font=font_meta, text_color=Theme.TEXT_MUTED, anchor="w")
                lbl_m.grid(row=1, column=0, sticky="ew", padx=(10, 6), pady=(0, 5))
                lbl_p = ctk.CTkLabel(row, text="", font=font_price, text_color=Theme.PRIMARY, anchor="e")
                lbl_p.grid(row=0, column=1, rowspan=2, sticky="e", padx=(2, 6), pady=4)
                btn_a = ctk.CTkButton(row, text="", width=68, height=28, corner_radius=4, font=font_btn)
                btn_a.grid(row=0, column=2, rowspan=2, sticky="e", padx=(2, 10), pady=4)
                self._catalog_row_pool.append({
                    "row": row, "title": lbl_t, "meta": lbl_m, "price": lbl_p, "btn": btn_a,
                    "last_bg": None, "last_meta_color": None, "last_can_add": None,
                })

            slot = self._catalog_row_pool[idx]
            if slot["last_bg"] != row_bg:
                slot["row"].configure(fg_color=row_bg)
                slot["last_bg"] = row_bg
            slot["title"].configure(text=f"{rx_prefix}{full_title}")
            if slot["last_meta_color"] != meta_color:
                slot["meta"].configure(text=meta_text, text_color=meta_color)
                slot["last_meta_color"] = meta_color
            else:
                slot["meta"].configure(text=meta_text)
            slot["price"].configure(text=f"₹{float(b.get('selling_price', 0) or 0):.2f}")
            if slot["last_can_add"] != can_add:
                slot["btn"].configure(
                    text=btn_label,
                    fg_color=Theme.PRIMARY if can_add else Theme.SECONDARY,
                    hover_color=Theme.PRIMARY_HOVER if can_add else Theme.SECONDARY_HOVER,
                    text_color="#FFFFFF" if can_add else Theme.DANGER_TEXT,
                    command=lambda batch=b: self._add_batch_to_cart(batch),
                )
                slot["last_can_add"] = can_add
            else:
                slot["btn"].configure(
                    text=btn_label,
                    command=lambda batch=b: self._add_batch_to_cart(batch),
                )
            if slot["row"].winfo_manager() != "pack":
                slot["row"].pack(fill="x", pady=2, padx=2)

        for extra_idx in range(len(page_items), len(self._catalog_row_pool)):
            slot = self._catalog_row_pool[extra_idx]
            slot["btn"].configure(text="")
            if slot["row"].winfo_manager():
                slot["row"].pack_forget()

    def _quick_add_first(self, _e=None):
        if self._search_after_id:
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
            self._search_after_id = None
            self._render_catalog_list()
        for b in self._filtered_batches():
            qty_avail = int(b.get("quantity") if b.get("quantity") is not None else (b.get("available_quantity") or 0))
            if b.get("is_active", True) and not b.get("is_expired") and qty_avail > 0:
                self._add_batch_to_cart(b)
                return
        self.lbl_pos_status.configure(text="No eligible in-stock medicine matched your search to add.", text_color=Theme.WARNING_TEXT)

    def _add_batch_to_cart(self, batch: Dict[str, Any]):
        if not batch.get("is_active", True):
            self.lbl_pos_status.configure(
                text=f"Blocked: {batch.get('medicine_name', 'Medicine')} lot {batch.get('batch_number', '')} is inactive.",
                text_color=Theme.DANGER_TEXT,
            )
            return
        if batch.get("is_expired"):
            self.lbl_pos_status.configure(
                text=f"Blocked: {batch.get('medicine_name', 'Medicine')} lot {batch.get('batch_number', '')} expired on {batch.get('expiry_date')}.",
                text_color=Theme.DANGER_TEXT,
            )
            return
        b_id = str(batch.get("id") or batch.get("batch_id"))
        max_qty = int(batch.get("quantity") if batch.get("quantity") is not None else (batch.get("available_quantity") or 0))
        if max_qty <= 0:
            self.lbl_pos_status.configure(
                text=f"Out of stock: {batch.get('medicine_name', 'Medicine')} (Lot {batch.get('batch_number', '')}) has 0 units available.",
                text_color=Theme.DANGER_TEXT,
            )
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
                return

        self.cart_items.append({
            "batch_id": b_id,
            "medicine_id": str(batch.get("medicine_id") or ""),
            "medicine_name": batch.get("medicine_name", "Medicine"),
            "medicine_code": batch.get("medicine_code", ""),
            "category_name": batch.get("category_name") or "",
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
        self._refresh_rx_warning()
        self._render_cart()

    def _on_paid_edited(self, _event=None):
        self._paid_manually_edited = True
        self._recalc_totals(update_paid_default=False)

    def _render_cart(self):
        for w in self.cart_scroll.winfo_children():
            w.destroy()

        if not self.cart_items:
            ctk.CTkLabel(
                self.cart_scroll,
                text="Cart is empty.\nClick '+ Add' on any eligible medicine on the left.",
                font=accessibility_manager.get_font(12),
                text_color=Theme.TEXT_MUTED,
                justify="center",
            ).pack(pady=36)
            self._recalc_totals()
            return

        for idx, it in enumerate(self.cart_items):
            row = ctk.CTkFrame(
                self.cart_scroll,
                fg_color=Theme.BG_MUTED if idx % 2 == 0 else Theme.BG_CARD,
                corner_radius=0,
            )
            row.pack(fill="x", padx=2, pady=2)
            row.grid_columnconfigure(0, weight=1)
            row.grid_columnconfigure(1, minsize=96)
            row.grid_columnconfigure(2, minsize=82)
            row.grid_columnconfigure(3, minsize=28)

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.grid(row=0, column=0, sticky="ew", padx=(8, 4), pady=5)
            rx_tag = " [Rx]" if it.get("prescription_required") else ""
            ctk.CTkLabel(
                info,
                text=f"{it['medicine_name']}{rx_tag}",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w",
            ).pack(anchor="w")
            ctk.CTkLabel(
                info,
                text=f"Lot {it['batch_number']}  •  ₹{it['unit_price']:.2f} × {it['quantity']}  (Max {it['max_qty']})",
                font=accessibility_manager.get_font(10),
                text_color=Theme.TEXT_MUTED,
                anchor="w",
            ).pack(anchor="w")

            qty_box = ctk.CTkFrame(row, fg_color="transparent")
            qty_box.grid(row=0, column=1, padx=4, pady=5)
            ctk.CTkButton(
                qty_box,
                text="−",
                width=26,
                height=24,
                corner_radius=4,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.TEXT_MAIN,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=lambda i=idx: self._step_qty(i, -1),
            ).pack(side="left")
            ctk.CTkLabel(
                qty_box,
                text=str(it["quantity"]),
                width=30,
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="center",
            ).pack(side="left", padx=2)
            ctk.CTkButton(
                qty_box,
                text="+",
                width=26,
                height=24,
                corner_radius=4,
                fg_color=Theme.SECONDARY,
                hover_color=Theme.SECONDARY_HOVER,
                text_color=Theme.TEXT_MAIN,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=lambda i=idx: self._step_qty(i, 1),
            ).pack(side="left")

            ctk.CTkLabel(
                row,
                text=f"₹{it['subtotal']:.2f}",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="e",
            ).grid(row=0, column=2, sticky="e", padx=4, pady=5)

            ctk.CTkButton(
                row,
                text="×",
                width=24,
                height=24,
                corner_radius=4,
                fg_color=Theme.DANGER_BG,
                hover_color=Theme.DANGER_TEXT,
                text_color=Theme.DANGER_TEXT,
                font=accessibility_manager.get_font(12, weight="bold"),
                command=lambda i=idx, q=it["quantity"]: self._step_qty(i, -q),
            ).grid(row=0, column=3, sticky="e", padx=(2, 6), pady=5)

        self._recalc_totals()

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
        # Single-pass calculation for instant UI response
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
            paid = grand
        else:
            try:
                paid = max(0.0, float(self.entry_paid.get().strip() or 0))
            except ValueError:
                paid = 0.0

        balance = round(max(0.0, grand - paid), 2)
        change = round(max(0.0, paid - grand), 2)
        self.lbl_subtotal_info.configure(text=f"Subtotal: ₹{sub:.2f}  |  Disc: -₹{disc_a:.2f}  |  GST: +₹{tax_a:.2f}")
        self.lbl_net_total.configure(text=f"Grand Total: ₹{grand:.2f}")
        self.lbl_balance_info.configure(text=f"Remaining Balance: ₹{balance:.2f}   •   Change Returned: ₹{change:.2f}")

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
                    self._add_batch_to_cart(match)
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

    def _deduct_local_batch_stock(self, created_sale: Any):
        """Immediately reflect deducted batch stock and bump invoice preview without waiting for a full reload."""
        sold_map: Dict[str, int] = {}
        items = created_sale if isinstance(created_sale, list) else ((created_sale or {}).get("items") or [])
        for it in items:
            bid = str(it.get("batch_id") or "")
            if bid:
                sold_map[bid] = sold_map.get(bid, 0) + int(it.get("quantity") or 0)
        if sold_map:
            for b in self.available_batches:
                bid = str(b.get("id") or b.get("batch_id") or "")
                if bid in sold_map:
                    cur = int(b.get("quantity") if b.get("quantity") is not None else (b.get("available_quantity") or 0))
                    nxt = max(0, cur - sold_map[bid])
                    if "quantity" in b:
                        b["quantity"] = nxt
                    if "available_quantity" in b:
                        b["available_quantity"] = nxt
            self._last_catalog_sig = None
            self._render_catalog_list(force=True)

        # Advance displayed next invoice sequence immediately (INV-YYYYMMDD-0001 -> INV-YYYYMMDD-0002)
        inv_str = str(created_sale.get("invoice_number") or "") if isinstance(created_sale, dict) else ""
        if "-" in inv_str and hasattr(self, "lbl_invoice_no"):
            parts = inv_str.rsplit("-", 1)
            if parts[1].isdigit():
                pad = max(len(parts[1]), 3)
                self.lbl_invoice_no.configure(text=f"{parts[0]}-{int(parts[1]) + 1:0{pad}d}")

    def _on_save_success(self, created_sale: Dict[str, Any]):
        self._is_submitting = False
        self.btn_save_bill.configure(state="normal", text="💾 Save Bill")
        self.btn_complete_payment.configure(state="normal")
        self.last_saved_sale = created_sale
        self.clear_bill()
        self._deduct_local_batch_stock(created_sale)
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
