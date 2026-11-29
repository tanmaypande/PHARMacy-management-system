import customtkinter as ctk
from typing import Dict, Any, List, Optional
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.billing.billing_view import CustomerReceiptModal
from app.ui.components import (
    StatCard,
    DataTable,
    PageHeader,
    SectionCard,
    StatusBadge,
    ResponsiveGrid,
)
from app.client.api_client import APIClient


class CashierView(ctk.CTkFrame):
    """
    Panel 5: Commercial Cashier & Fast POS Register.
    High-speed counter checkout with barcode/SKU search, live cart steppers,
    permission-checked discounts, tax calculation, receipt preview/PDF print,
    own transaction history, pending payments, and customer quick-select.
    """
    def __init__(self, parent, api_client: APIClient, initial_tab: Optional[str] = None):
        super().__init__(parent, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.initial_tab = initial_tab
        self.available_batches: List[Dict[str, Any]] = []
        self.cart_items: List[Dict[str, Any]] = []
        self._kpi_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()
        if self.initial_tab:
            try:
                self.tabview.set(self.initial_tab)
            except Exception:
                pass

    def _can_apply_discount(self) -> bool:
        user = self.api_client.current_user or {}
        role = str(user.get("role", "cashier")).lower()
        perms = set(user.get("permissions", []) or [])
        if not perms:
            return role in ("owner", "admin", "super_admin", "cashier", "pharmacist")
        return "sales:apply_discount" in perms or role in ("owner", "admin", "super_admin")

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.api_client.current_user or {}
        pharm_name = user.get("pharmacy_name", "Pharmacy Counter")
        cashier_name = user.get("full_name", "Cashier")

        # 1. Header
        self.page_header = PageHeader(
            self,
            title=f"Cashier POS — {pharm_name}",
            subtitle=f"Operator: {cashier_name} • Fast counter checkout, barcode entry & receipts",
            primary_text="New Bill / Clear Cart",
            primary_command=self._reset_pos,
            on_refresh=self.load_data,
        )
        self.page_header.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 8))

        # 2. 4 Cashier KPI Cards
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 8))

        self.card_today_tx = StatCard(self.kpi_frame, title="Today's Transactions", value="0", subtitle="Your bills today", icon_name="receipt", variant="info")
        self.card_today_rev = StatCard(self.kpi_frame, title="Today's Sales", value="₹0.00", subtitle="Cash, Card & UPI", icon_name="dollar", variant="primary")
        self.card_pending = StatCard(self.kpi_frame, title="Pending Payments", value="0", subtitle="Awaiting settlement", icon_name="alert", variant="warning")
        self.card_total_bills = StatCard(self.kpi_frame, title="Bills Generated", value="0", subtitle="Total counter receipts", icon_name="chart", variant="navy")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame,
            [self.card_today_tx, self.card_today_rev, self.card_pending, self.card_total_bills],
            max_cols=4,
        )

        # 3. Tabs
        self.tabview = ctk.CTkTabview(
            self,
            fg_color=Theme.BG_CARD,
            segmented_button_fg_color=Theme.BG_MUTED,
            segmented_button_selected_color=Theme.PRIMARY,
            segmented_button_selected_hover_color=Theme.PRIMARY_HOVER,
            segmented_button_unselected_color=Theme.BG_MUTED,
            segmented_button_unselected_hover_color=Theme.SECONDARY_HOVER,
            corner_radius=10,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.tabview.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 14))

        self.tab_pos = self.tabview.add("Point of Sale Register")
        self.tab_history = self.tabview.add("My Transaction History")
        self.tab_customers = self.tabview.add("Customers & Pending Bills")

        self._build_pos_tab()
        self._build_history_tab()
        self._build_customers_tab()

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)

    def _build_pos_tab(self):
        tab = self.tab_pos
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=6)
        tab.grid_columnconfigure(1, weight=5)

        # Left Pane: Barcode / Product Search & Quick-Add Catalog
        left_card = SectionCard(tab, title="Product & Barcode Search", subtitle="Type medicine name, generic, SKU or batch lot (Enter adds top match)")
        left_card.grid(row=0, column=0, sticky="nsew", padx=(8, 5), pady=8)

        search_row = ctk.CTkFrame(left_card.body, fg_color="transparent")
        search_row.pack(fill="x", pady=(0, 8))

        self.entry_pos_search = ctk.CTkEntry(
            search_row,
            placeholder_text="Scan barcode / search medicine name, SKU, or batch...",
            height=36,
            corner_radius=Theme.RADIUS_INPUT,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            font=accessibility_manager.get_font(12)
        )
        self.entry_pos_search.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry_pos_search.bind("<KeyRelease>", lambda _e: self._render_catalog_list())
        self.entry_pos_search.bind("<Return>", lambda _e: self._add_top_search_match())

        ctk.CTkButton(
            search_row,
            text="Clear",
            width=60,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._clear_pos_search
        ).pack(side="right")

        self.catalog_scroll = ctk.CTkScrollableFrame(left_card.body, fg_color="transparent")
        self.catalog_scroll.pack(fill="both", expand=True)

        # Right Pane: Customer + Cart + Discount/Tax + Checkout
        right_card = SectionCard(tab, title="Active Bill & Checkout", subtitle="Adjust quantities, payment method & print receipt")
        right_card.grid(row=0, column=1, sticky="nsew", padx=(5, 8), pady=8)

        # Customer + Payment Row
        cust_row = ctk.CTkFrame(right_card.body, fg_color="transparent")
        cust_row.pack(fill="x", pady=(0, 8))
        cust_row.grid_columnconfigure((0, 1, 2), weight=1)

        self.entry_cust_name = ctk.CTkEntry(cust_row, placeholder_text="Customer Name", height=32, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER, font=accessibility_manager.get_font(11))
        self.entry_cust_name.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.entry_cust_name.insert(0, "Walk-in Patient")

        self.entry_cust_phone = ctk.CTkEntry(cust_row, placeholder_text="Phone (optional)", height=32, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER, font=accessibility_manager.get_font(11))
        self.entry_cust_phone.grid(row=0, column=1, sticky="ew", padx=4)

        self.payment_var = ctk.StringVar(value="Cash")
        self.opt_payment = ctk.CTkOptionMenu(
            cust_row,
            variable=self.payment_var,
            values=["Cash", "UPI / Digital", "Credit Card", "Debit Card", "Insurance"],
            height=32,
            fg_color=Theme.BG_INPUT,
            button_color=Theme.SECONDARY,
            button_hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.TEXT_MAIN,
            font=accessibility_manager.get_font(11)
        )
        self.opt_payment.grid(row=0, column=2, sticky="ew", padx=(4, 0))

        # Cart Scroll
        self.cart_scroll = ctk.CTkScrollableFrame(right_card.body, fg_color=Theme.BG_MUTED, corner_radius=8)
        self.cart_scroll.pack(fill="both", expand=True, pady=(0, 8))

        # Totals & Discount/Tax Box
        adj_row = ctk.CTkFrame(right_card.body, fg_color="transparent")
        adj_row.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(adj_row, text="Disc %:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
        self.entry_disc = ctk.CTkEntry(adj_row, width=54, height=30, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER, font=accessibility_manager.get_font(11))
        self.entry_disc.pack(side="left", padx=(4, 12))
        self.entry_disc.insert(0, "0")
        self.entry_disc.bind("<KeyRelease>", lambda _e: self._recalc_totals())
        if not self._can_apply_discount():
            self.entry_disc.configure(state="disabled")

        ctk.CTkLabel(adj_row, text="GST / Tax %:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
        self.entry_tax = ctk.CTkEntry(adj_row, width=54, height=30, fg_color=Theme.BG_INPUT, border_color=Theme.BORDER, font=accessibility_manager.get_font(11))
        self.entry_tax.pack(side="left", padx=(4, 8))
        self.entry_tax.insert(0, "0")
        self.entry_tax.bind("<KeyRelease>", lambda _e: self._recalc_totals())

        self.lbl_net_total = ctk.CTkLabel(adj_row, text="Payable: ₹0.00", font=accessibility_manager.get_font(15, weight="bold"), text_color=Theme.PRIMARY)
        self.lbl_net_total.pack(side="right")

        self.lbl_subtotal_info = ctk.CTkLabel(right_card.body, text="Subtotal: ₹0.00  |  Discount: -₹0.00  |  Tax: +₹0.00", font=accessibility_manager.get_font(10), text_color=Theme.TEXT_MUTED, anchor="e")
        self.lbl_subtotal_info.pack(fill="x", pady=(0, 6))

        self.lbl_pos_status = ctk.CTkLabel(right_card.body, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.DANGER_TEXT, anchor="w")
        self.lbl_pos_status.pack(fill="x", pady=(0, 4))

        self.btn_checkout = ctk.CTkButton(
            right_card.body,
            text="Complete Sale & Generate Invoice",
            height=40,
            corner_radius=Theme.RADIUS_BUTTON,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            text_color="#FFFFFF",
            font=accessibility_manager.get_font(13, weight="bold"),
            cursor="hand2",
            command=self._complete_sale
        )
        self.btn_checkout.pack(fill="x")
        self._render_cart()

    def _build_history_tab(self):
        tab = self.tab_history
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        cols = [
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "align": "w"},
            {"key": "customer_name", "title": "Customer", "weight": 2, "align": "w"},
            {"key": "total_amount", "title": "Total Paid (₹)", "weight": 1, "align": "e"},
            {"key": "payment_method", "title": "Tender", "weight": 1, "align": "center"},
            {"key": "payment_status", "title": "Status", "weight": 1, "align": "center", "badge": True},
            {"key": "created_at", "title": "Timestamp", "weight": 2, "align": "center"},
        ]
        actions = [
            {"icon": "Invoice", "width": 70, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._view_sale_receipt},
        ]
        self.tbl_tx = DataTable(tab, columns=cols, actions=actions, show_search=True, search_placeholder="Search invoice # or customer...")
        self.tbl_tx.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def _build_customers_tab(self):
        tab = self.tab_customers
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        self.sec_pending_bills = SectionCard(tab, title="Pending Payments", subtitle="Unsettled counter invoices requiring collection")
        self.sec_pending_bills.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))

        cols = [
            {"key": "name", "title": "Customer Name", "weight": 3, "align": "w"},
            {"key": "phone", "title": "Phone", "weight": 2, "align": "w"},
            {"key": "email", "title": "Email", "weight": 2, "align": "w"},
            {"key": "loyalty_points", "title": "Loyalty Pts", "weight": 1, "align": "e"},
        ]
        actions = [
            {"icon": "Select for Bill", "width": 105, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._select_customer_for_pos},
        ]
        self.tbl_customers = DataTable(tab, columns=cols, actions=actions, show_search=True, search_placeholder="Find customer by name or phone...")
        self.tbl_customers.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

    def _clear_pos_search(self):
        self.entry_pos_search.delete(0, "end")
        self._render_catalog_list()

    def _reset_pos(self):
        self.cart_items.clear()
        self.entry_cust_name.delete(0, "end")
        self.entry_cust_name.insert(0, "Walk-in Patient")
        self.entry_cust_phone.delete(0, "end")
        self.entry_disc.configure(state="normal")
        self.entry_disc.delete(0, "end")
        self.entry_disc.insert(0, "0")
        if not self._can_apply_discount():
            self.entry_disc.configure(state="disabled")
        self.entry_tax.delete(0, "end")
        self.entry_tax.insert(0, "0")
        self.lbl_pos_status.configure(text="")
        self._render_cart()
        self._recalc_totals()

    def _filtered_batches(self) -> List[Dict[str, Any]]:
        q = self.entry_pos_search.get().strip().lower() if hasattr(self, "entry_pos_search") else ""
        res = []
        for b in self.available_batches:
            if b.get("is_expired") or int(b.get("quantity", 0)) <= 0:
                continue
            if not q:
                res.append(b)
            else:
                hay = " ".join([
                    str(b.get("medicine_name", "")),
                    str(b.get("medicine_code", "")),
                    str(b.get("batch_number", "")),
                ]).lower()
                if q in hay:
                    res.append(b)
        return res[:35]

    def _render_catalog_list(self):
        for w in self.catalog_scroll.winfo_children():
            w.destroy()
        items = self._filtered_batches()
        if not items:
            ctk.CTkLabel(self.catalog_scroll, text="No active non-expired stock matching your search.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=24)
            return
        for b in items:
            row = ctk.CTkFrame(self.catalog_scroll, fg_color=Theme.BG_MUTED, corner_radius=8)
            row.pack(fill="x", pady=3, padx=2)

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=10, pady=6)
            ctk.CTkLabel(
                info,
                text=f"{b.get('medicine_name', 'Medicine')} ({b.get('medicine_code') or 'SKU'})",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w"
            ).pack(fill="x")
            ctk.CTkLabel(
                info,
                text=f"Lot: {b.get('batch_number')}  •  Exp: {b.get('expiry_date')}  •  Avail: {b.get('quantity')}u",
                font=accessibility_manager.get_font(10),
                text_color=Theme.TEXT_MUTED,
                anchor="w"
            ).pack(fill="x")

            right = ctk.CTkFrame(row, fg_color="transparent")
            right.pack(side="right", padx=8, pady=6)
            ctk.CTkLabel(
                right,
                text=f"₹{float(b.get('selling_price', 0)):.2f}",
                font=accessibility_manager.get_font(12, weight="bold"),
                text_color=Theme.PRIMARY
            ).pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                right,
                text="+ Add",
                width=58,
                height=28,
                corner_radius=6,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                font=accessibility_manager.get_font(11, weight="bold"),
                command=lambda batch=b: self._add_batch_to_cart(batch)
            ).pack(side="right")

    def _add_top_search_match(self):
        matches = self._filtered_batches()
        if matches:
            self._add_batch_to_cart(matches[0])

    def _add_batch_to_cart(self, b: Dict[str, Any]):
        self.lbl_pos_status.configure(text="")
        bid = str(b["id"])
        avail = int(b.get("quantity", 0))
        price = float(b.get("selling_price", 0))
        existing = next((it for it in self.cart_items if it["batch_id"] == bid), None)
        if existing:
            if existing["quantity"] + 1 > avail:
                self.lbl_pos_status.configure(text=f"Only {avail} units available in batch {b.get('batch_number')}.", text_color=Theme.DANGER_TEXT)
                return
            existing["quantity"] += 1
            existing["subtotal"] = round(existing["quantity"] * existing["unit_price"], 2)
        else:
            self.cart_items.append({
                "batch_id": bid,
                "medicine_name": b.get("medicine_name", "Medicine"),
                "batch_number": b.get("batch_number", ""),
                "expiry_date": str(b.get("expiry_date", "")),
                "quantity": 1,
                "max_qty": avail,
                "unit_price": price,
                "subtotal": round(price, 2),
            })
        self._render_cart()
        self._recalc_totals()

    def _step_cart_qty(self, idx: int, delta: int):
        if not (0 <= idx < len(self.cart_items)):
            return
        it = self.cart_items[idx]
        new_q = it["quantity"] + delta
        if new_q <= 0:
            self.cart_items.pop(idx)
        elif new_q > it["max_qty"]:
            self.lbl_pos_status.configure(text=f"Max stock for {it['batch_number']} is {it['max_qty']}.", text_color=Theme.DANGER_TEXT)
            return
        else:
            it["quantity"] = new_q
            it["subtotal"] = round(new_q * it["unit_price"], 2)
        self._render_cart()
        self._recalc_totals()

    def _render_cart(self):
        for w in self.cart_scroll.winfo_children():
            w.destroy()
        if not self.cart_items:
            ctk.CTkLabel(self.cart_scroll, text="Cart is empty. Click '+ Add' on any medicine lot.", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(pady=28)
            return
        for idx, it in enumerate(self.cart_items):
            r = ctk.CTkFrame(self.cart_scroll, fg_color=Theme.BG_CARD, corner_radius=6, border_width=1, border_color=Theme.BORDER)
            r.pack(fill="x", padx=6, pady=3)
            ctk.CTkLabel(r, text=f"{it['medicine_name']}\n{it['batch_number']} • ₹{it['unit_price']:.2f}", font=accessibility_manager.get_font(10, weight="bold"), text_color=Theme.TEXT_MAIN, justify="left", anchor="w").pack(side="left", padx=8, pady=5)

            ctrl = ctk.CTkFrame(r, fg_color="transparent")
            ctrl.pack(side="right", padx=6, pady=4)
            ctk.CTkButton(ctrl, text="−", width=24, height=24, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=lambda i=idx: self._step_cart_qty(i, -1)).pack(side="left", padx=2)
            ctk.CTkLabel(ctrl, text=str(it["quantity"]), width=26, font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left")
            ctk.CTkButton(ctrl, text="+", width=24, height=24, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=lambda i=idx: self._step_cart_qty(i, 1)).pack(side="left", padx=2)
            ctk.CTkLabel(ctrl, text=f"₹{it['subtotal']:.2f}", width=66, anchor="e", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.PRIMARY).pack(side="left", padx=(6, 4))

    def _recalc_totals(self):
        sub = sum(it["subtotal"] for it in self.cart_items)
        try:
            d_pct = max(0.0, min(100.0, float(self.entry_disc.get().strip() or 0)))
        except ValueError:
            d_pct = 0.0
        try:
            t_pct = max(0.0, min(50.0, float(self.entry_tax.get().strip() or 0)))
        except ValueError:
            t_pct = 0.0
        d_amt = round(sub * (d_pct / 100.0), 2)
        taxable = max(0.0, sub - d_amt)
        t_amt = round(taxable * (t_pct / 100.0), 2)
        net = round(taxable + t_amt, 2)
        self.lbl_subtotal_info.configure(text=f"Subtotal: ₹{sub:,.2f}  |  Discount: -₹{d_amt:,.2f}  |  Tax: +₹{t_amt:,.2f}")
        self.lbl_net_total.configure(text=f"Payable: ₹{net:,.2f}")

    def _complete_sale(self):
        if not self.cart_items:
            self.lbl_pos_status.configure(text="Add at least one medicine lot before completing the sale.", text_color=Theme.DANGER_TEXT)
            return
        try:
            disc_pct = float(self.entry_disc.get().strip() or 0) if self._can_apply_discount() else 0.0
            tax_pct = float(self.entry_tax.get().strip() or 0)
        except ValueError:
            self.lbl_pos_status.configure(text="Invalid discount or tax value.", text_color=Theme.DANGER_TEXT)
            return

        user = self.api_client.current_user or {}
        payload = {
            "customer_name": self.entry_cust_name.get().strip() or "Walk-in Patient",
            "customer_phone": self.entry_cust_phone.get().strip() or None,
            "payment_method": self.payment_var.get(),
            "discount_percent": disc_pct,
            "tax_percent": tax_pct,
            "cashier_name": user.get("full_name") or user.get("username") or "Cashier",
            "items": [
                {"batch_id": it["batch_id"], "quantity": it["quantity"], "unit_price": it["unit_price"]}
                for it in self.cart_items
            ],
        }
        try:
            sale = self.api_client.create_sale(payload)
            self._reset_pos()
            self.lbl_pos_status.configure(text=f"✓ Invoice {sale.get('invoice_number')} completed.", text_color=Theme.SUCCESS_TEXT)
            self.load_data()
            CustomerReceiptModal(self.winfo_toplevel(), sale)
        except Exception as e:
            self.lbl_pos_status.configure(text=str(e)[:60], text_color=Theme.DANGER_TEXT)

    def _view_sale_receipt(self, row: Dict[str, Any]):
        s_id = row.get("id")
        if not s_id:
            return
        try:
            sale = self.api_client.get_sale(s_id)
            CustomerReceiptModal(self.winfo_toplevel(), sale)
        except Exception:
            pass

    def _select_customer_for_pos(self, row: Dict[str, Any]):
        self.entry_cust_name.delete(0, "end")
        self.entry_cust_name.insert(0, row.get("name", "Walk-in Patient"))
        self.entry_cust_phone.delete(0, "end")
        if row.get("phone"):
            self.entry_cust_phone.insert(0, row["phone"])
        self.tabview.set("Point of Sale Register")

    def load_data(self):
        if getattr(self, "_is_loading", False):
            return
        self._is_loading = True
        self._default_sub = getattr(self, "_default_sub", self.page_header.lbl_sub.cget("text"))
        self.page_header.lbl_sub.configure(text="Syncing POS stock register & transactions...", text_color=Theme.TEXT_MUTED)

        def _fetch():
            return {
                "dash": self.api_client.get_cashier_dashboard(),
                "batches": self.api_client.list_batches(active_only=True) or [],
                "customers": self.api_client.list_customers() or [],
            }

        run_in_background(_fetch, on_success=self._on_data_loaded, on_error=self._on_data_error, widget=self)

    def _on_data_error(self, exc: Exception):
        self._is_loading = False
        self.page_header.lbl_sub.configure(
            text=f"POS sync error: {str(exc).replace('RuntimeError: ', '')}",
            text_color=Theme.DANGER_TEXT,
        )

    def _on_data_loaded(self, payload: Dict[str, Any]):
        self._is_loading = False
        self.page_header.lbl_sub.configure(text=getattr(self, "_default_sub", ""), text_color=Theme.TEXT_MUTED)
        dash = payload.get("dash") or {}
        self.card_today_tx.update_value(str(dash.get("today_transactions", 0)))
        self.card_today_rev.update_value(f"₹{dash.get('today_revenue', 0):,.2f}")
        self.card_total_bills.update_value(str(dash.get("total_bills_generated", 0)))
        self.card_pending.update_value(str(dash.get("pending_payments", 0)))

        rows = [
            {**r, "total_amount": f"₹{r.get('total_amount', 0):,.2f}"}
            for r in dash.get("recent_sales", [])
        ]
        self.tbl_tx.set_data(rows)

        for w in self.sec_pending_bills.body.winfo_children():
            w.destroy()
        pending_rows = [r for r in dash.get("recent_sales", []) if str(r.get("payment_status", "")).lower() not in ("paid", "refunded")]
        if not pending_rows:
            ctk.CTkLabel(self.sec_pending_bills.body, text="All recent counter invoices are paid and settled.", font=accessibility_manager.get_font(11), text_color=Theme.SUCCESS_TEXT).pack(pady=8)
        else:
            for p in pending_rows[:5]:
                rf = ctk.CTkFrame(self.sec_pending_bills.body, fg_color=Theme.BG_MUTED, corner_radius=6)
                rf.pack(fill="x", pady=2)
                ctk.CTkLabel(rf, text=f"{p.get('invoice_number')} • {p.get('customer_name')} (₹{p.get('total_amount', 0):,.2f})", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MAIN).pack(side="left", padx=10, pady=5)
                StatusBadge(rf, text="Pending", variant="pending").pack(side="right", padx=8, pady=4)

        self.available_batches = payload.get("batches") or []
        self._render_catalog_list()

        custs = payload.get("customers") or []
        self.tbl_customers.set_data([
            {
                "id": c.get("id"),
                "name": c.get("name", ""),
                "phone": c.get("phone") or "—",
                "email": c.get("email") or "—",
                "loyalty_points": c.get("loyalty_points", 0),
            }
            for c in custs
        ])
