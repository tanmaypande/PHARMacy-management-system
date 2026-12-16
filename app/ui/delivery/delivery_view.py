"""
Outbound Retail Patient Home Delivery Dashboard & Courier Operations Panel.
Supports both:
- Delivery Personnel ('delivery_personnel'): view assigned deliveries, confirm cold-chain dispatch/handover,
  update Out-for-Delivery/Failed/Returned statuses, collect COD, and verify 4-digit customer OTP.
- Pharmacy Staff (owner, pharmacist, cashier): dispatch retail invoices for delivery, assign couriers,
  regenerate OTPs, track cold-chain checks, and reconcile COD cash drops.
"""
from typing import Any, Dict, List, Optional
import customtkinter as ctk

from app.client.api_client import APIClient
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components import DataTable, PageHeader, ResponsiveGrid, StatCard, StatusBadge
from app.ui.theme import Theme


class DeliveryView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color=Theme.BG_APP)
        self.api_client = api_client
        self.selected_delivery: Optional[Dict[str, Any]] = None
        self.couriers_list: List[Dict[str, Any]] = []
        self._kpi_grid: Optional[ResponsiveGrid] = None

        self._build_ui()
        self.load_data()

    def _is_courier(self) -> bool:
        role = str((self.api_client.current_user or {}).get("role") or "").lower()
        return role == "delivery_personnel"

    def _can_manage_couriers(self) -> bool:
        role = str((self.api_client.current_user or {}).get("role") or "").lower()
        return role in ("super_admin", "owner", "admin")

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        title = "My Delivery Route & OTP Handover" if self._is_courier() else "Outbound Home Delivery & Courier Dispatch"
        sub = "Track patient shipments, verify 4-digit customer OTPs, cold-chain checks & COD reconciliation"

        self.page_header = PageHeader(
            self,
            title=title,
            subtitle=sub,
            primary_text="✓ Verify OTP & Deliver",
            primary_command=self._open_otp_modal,
            on_refresh=self.load_data,
        )
        self.btn_add_courier = None
        if not self._is_courier():
            self.page_header.add_secondary_button("+ New Delivery Order", self._open_create_delivery_modal, width=148)
            self.page_header.add_secondary_button("Assign Courier", self._open_assign_modal, width=116)
        if self._can_manage_couriers():
            self.btn_add_courier = self.page_header.add_secondary_button("+ Add Delivery Person", self._open_add_courier_modal, width=156)
        self.page_header.add_secondary_button("Update Status", self._open_status_modal, width=112)
        self.page_header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 8))

        self.card_active = StatCard(self.kpi_frame, title="Active Deliveries", value="0", subtitle="Packed / Out for delivery", icon_name="truck", variant="primary")
        self.card_delivered = StatCard(self.kpi_frame, title="OTP Delivered", value="0", subtitle="Verified customer handovers", icon_name="shield", variant="success")
        self.card_cold = StatCard(self.kpi_frame, title="Cold-Chain Orders", value="0", subtitle="Requires 2–8°C insulated check", icon_name="alert", variant="warning")
        self.card_cod = StatCard(self.kpi_frame, title="Pending COD Recon", value="₹0.00", subtitle="Awaiting cash drop settlement", icon_name="dollar", variant="info")

        self._kpi_grid = ResponsiveGrid(
            self.kpi_frame, [self.card_active, self.card_delivered, self.card_cold, self.card_cod], max_cols=4
        )

        body = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        body.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 16))
        body.grid_rowconfigure(1, weight=1)
        body.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        ctk.CTkLabel(bar, text="Filter Status:", font=accessibility_manager.get_font(12, weight="bold")).pack(side="left", padx=(0, 8))
        self.cmb_status = ctk.CTkComboBox(
            bar,
            values=["All", "Packed", "Assigned", "Dispatched", "Out for Delivery", "Delivered", "Failed", "Returned"],
            width=165,
            **Theme.combobox_style(),
            command=lambda _v: self.load_data(),
        )
        self.cmb_status.pack(side="left")

        if not self._is_courier():
            ctk.CTkButton(
                bar, text="Reconcile COD Cash", height=30, fg_color=Theme.SECONDARY,
                text_color=Theme.SECONDARY_TEXT, command=self._reconcile_cod_selected
            ).pack(side="right", padx=4)

        cols = [
            {"key": "tracking_number", "title": "Tracking #", "weight": 2, "align": "w"},
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "align": "w"},
            {"key": "recipient_name", "title": "Patient", "weight": 2, "align": "w"},
            {"key": "contact_phone", "title": "Phone", "weight": 1, "align": "center"},
            {"key": "courier_name", "title": "Courier", "weight": 2, "align": "w"},
            {"key": "cold_label", "title": "Cold Chain", "weight": 1, "align": "center"},
            {"key": "cod_label", "title": "Payment/COD", "weight": 2, "align": "e"},
            {"key": "status", "title": "Status", "weight": 2, "align": "center", "badge": True},
        ]
        self.tbl = DataTable(
            body,
            columns=cols,
            on_row_select=self._on_select,
            show_search=True,
            search_placeholder="Search tracking #, invoice #, or recipient...",
        )
        self.tbl.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

    def on_viewport_resize(self, width: int):
        if self._kpi_grid:
            self._kpi_grid.update_for_width(width)

    def _on_select(self, row: Dict[str, Any]):
        self.selected_delivery = row

    def load_data(self):
        status_f = self.cmb_status.get() if hasattr(self, "cmb_status") else "All"

        def _fetch():
            return {
                "rows": self.api_client.list_deliveries(status=status_f),
                "couriers": self.api_client.list_delivery_couriers() if not self._is_courier() else [],
            }

        run_in_background(_fetch, on_success=self._on_loaded, on_error=self._on_error, widget=self)

    def _on_error(self, exc: Exception):
        self.page_header.lbl_sub.configure(
            text=f"⚠ Delivery sync error: {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT
        )

    def _on_loaded(self, payload: Dict[str, Any]):
        rows = payload.get("rows") or []
        self.couriers_list = payload.get("couriers") or []

        active_cnt = sum(1 for r in rows if r.get("status") in ("Packed", "Assigned", "Dispatched", "Out for Delivery"))
        delivered_cnt = sum(1 for r in rows if r.get("status") == "Delivered")
        cold_cnt = sum(1 for r in rows if r.get("requires_cold_chain"))
        cod_pending = sum(
            float(r.get("cod_amount", 0) or 0)
            for r in rows
            if r.get("payment_mode") == "COD" and not r.get("cod_reconciled")
        )

        self.card_active.update_value(str(active_cnt))
        self.card_delivered.update_value(str(delivered_cnt))
        self.card_cold.update_value(str(cold_cnt))
        self.card_cod.update_value(f"₹{cod_pending:,.2f}")

        table_rows = []
        for r in rows:
            table_rows.append({
                **r,
                "cold_label": "2–8°C Req" if r.get("requires_cold_chain") else "Ambient",
                "cod_label": f"COD ₹{float(r.get('cod_amount', 0)):.2f}" if r.get("payment_mode") == "COD" else "Prepaid",
            })
        self.tbl.set_data(table_rows)

    def _open_create_delivery_modal(self):
        CreateDeliveryModal(self.winfo_toplevel(), self.api_client, self.couriers_list, on_done=self.load_data)

    def _open_add_courier_modal(self):
        from app.ui.users.users_view import UserModal
        UserModal(
            self.winfo_toplevel(),
            self.api_client,
            on_success=self._on_courier_created,
            default_role="delivery_personnel",
        )

    def _on_courier_created(self, saved_user: Dict[str, Any]):
        self.page_header.lbl_sub.configure(
            text=f"✓ Delivery person '{saved_user.get('full_name') or saved_user.get('username')}' added and ready for dispatch.",
            text_color=Theme.SUCCESS_TEXT,
        )
        self.load_data()

    def _open_assign_modal(self):
        if not self.selected_delivery:
            self.page_header.lbl_sub.configure(text="Select a delivery row first to assign a courier.", text_color=Theme.DANGER_TEXT)
            return
        AssignCourierModal(
            self.winfo_toplevel(),
            self.api_client,
            self.selected_delivery,
            self.couriers_list,
            on_done=self.load_data,
            on_add_courier=self._open_add_courier_modal if self._can_manage_couriers() else None,
        )

    def _open_status_modal(self):
        if not self.selected_delivery:
            self.page_header.lbl_sub.configure(text="Select a delivery row first to update status.", text_color=Theme.DANGER_TEXT)
            return
        DeliveryStatusModal(self.winfo_toplevel(), self.api_client, self.selected_delivery, on_done=self.load_data)

    def _open_otp_modal(self):
        if not self.selected_delivery:
            self.page_header.lbl_sub.configure(text="Select an order first to verify 4-digit customer OTP.", text_color=Theme.DANGER_TEXT)
            return
        VerifyOtpModal(self.winfo_toplevel(), self.api_client, self.selected_delivery, on_done=self.load_data)

    def _reconcile_cod_selected(self):
        if not self.selected_delivery:
            return
        try:
            self.api_client.reconcile_delivery_cod(self.selected_delivery["id"])
            self.page_header.lbl_sub.configure(text="✓ COD settlement reconciled cleanly.", text_color=Theme.SUCCESS_TEXT)
            self.load_data()
        except Exception as exc:
            self.page_header.lbl_sub.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}", text_color=Theme.DANGER_TEXT)


class CreateDeliveryModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, couriers: List[Dict[str, Any]], on_done=None, preset_sale_id: str = ""):
        super().__init__(parent)
        self.api_client = api_client
        self.couriers = couriers
        self.on_done = on_done
        self.title("Schedule Outbound Patient Home Delivery")
        self.geometry("500x480")
        Theme.style_modal(self)
        self.grab_set()

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12)
        f.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkLabel(f, text="Schedule Patient Delivery", font=accessibility_manager.get_font(15, weight="bold")).pack(anchor="w", padx=16, pady=(14, 8))
        ctk.CTkLabel(f, text="Sale Invoice UUID *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=16)
        self.ent_sale = ctk.CTkEntry(f, placeholder_text="Paste Sale UUID", height=32)
        self.ent_sale.pack(fill="x", padx=16, pady=(2, 8))
        if preset_sale_id:
            self.ent_sale.insert(0, preset_sale_id)

        ctk.CTkLabel(f, text="Delivery Address *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=16)
        self.ent_addr = ctk.CTkEntry(f, placeholder_text="House/Flat #, Street, Landmark, Pincode", height=32)
        self.ent_addr.pack(fill="x", padx=16, pady=(2, 8))

        ctk.CTkLabel(f, text="Recipient 10-Digit Mobile *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=16)
        self.ent_phone = ctk.CTkEntry(f, placeholder_text="10-digit Indian mobile", height=32)
        self.ent_phone.pack(fill="x", padx=16, pady=(2, 8))

        ctk.CTkLabel(f, text="Assign Courier (Optional)", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=16)
        c_names = ["Unassigned (Pack Only)"] + [f"{c['full_name']} ({c['username']})" for c in couriers]
        self.courier_var = ctk.StringVar(value=c_names[0])
        self.opt_courier = ctk.CTkOptionMenu(f, variable=self.courier_var, values=c_names, height=32)
        self.opt_courier.pack(fill="x", padx=16, pady=(2, 8))

        ctk.CTkLabel(f, text="Payment Mode", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=16)
        self.mode_var = ctk.StringVar(value="Prepaid")
        ctk.CTkOptionMenu(f, variable=self.mode_var, values=["Prepaid", "COD"], height=32).pack(fill="x", padx=16, pady=(2, 8))

        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=16, pady=4)

        ctk.CTkButton(f, text="Create Delivery & Generate 4-Digit OTP", height=36, fg_color=Theme.PRIMARY, command=self._submit).pack(fill="x", padx=16, pady=(6, 14))

    def _submit(self):
        c_lbl = self.courier_var.get()
        cid = None
        for c in self.couriers:
            if f"{c['full_name']} ({c['username']})" == c_lbl:
                cid = c["id"]
                break
        try:
            self.api_client.create_delivery_order({
                "sale_id": self.ent_sale.get().strip(),
                "delivery_address": self.ent_addr.get().strip(),
                "contact_phone": self.ent_phone.get().strip() or None,
                "courier_id": cid,
                "payment_mode": self.mode_var.get(),
            })
            self.destroy()
            if self.on_done:
                self.on_done()
        except Exception as exc:
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}")


class AssignCourierModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], couriers: List[Dict[str, Any]], on_done=None, on_add_courier=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.couriers = couriers
        self.on_done = on_done
        self.on_add_courier = on_add_courier
        self.title(f"Assign Courier — {delivery.get('tracking_number')}")
        self.geometry("420x270" if on_add_courier else "420x230")
        Theme.style_modal(self)
        self.grab_set()

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12)
        f.pack(fill="both", expand=True, padx=16, pady=16)
        names = [f"{c['full_name']} ({c['username']})" for c in couriers] or ["No active couriers"]
        self.var = ctk.StringVar(value=names[0])
        ctk.CTkLabel(f, text="Select Delivery Personnel:", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w", padx=14, pady=(14, 6))
        ctk.CTkOptionMenu(f, variable=self.var, values=names, height=34).pack(fill="x", padx=14, pady=(0, 8))
        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=14)
        ctk.CTkButton(f, text="Assign Courier", height=36, fg_color=Theme.PRIMARY, command=self._submit).pack(fill="x", padx=14, pady=(8, 6))
        if on_add_courier:
            ctk.CTkButton(
                f,
                text="+ Register New Delivery Person",
                height=32,
                fg_color=Theme.SECONDARY,
                text_color=Theme.SECONDARY_TEXT,
                hover_color=Theme.SECONDARY_HOVER,
                command=self._trigger_add_courier,
            ).pack(fill="x", padx=14, pady=(0, 10))

    def _trigger_add_courier(self):
        cb = self.on_add_courier
        self.destroy()
        if cb:
            cb()

    def _submit(self):
        sel = self.var.get()
        cid = next((c["id"] for c in self.couriers if f"{c['full_name']} ({c['username']})" == sel), None)
        if not cid:
            self.lbl_err.configure(text="No valid courier selected.")
            return
        try:
            self.api_client.assign_delivery_courier(self.delivery["id"], cid)
            self.destroy()
            if self.on_done:
                self.on_done()
        except Exception as exc:
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}")


class DeliveryStatusModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], on_done=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.on_done = on_done
        self.title(f"Update Status — {delivery.get('tracking_number')}")
        self.geometry("450x340")
        Theme.style_modal(self)
        self.grab_set()

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12)
        f.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(f, text=f"Current Status: {delivery.get('status')}", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w", padx=14, pady=(12, 6))
        self.stat_var = ctk.StringVar(value="Out for Delivery")
        ctk.CTkOptionMenu(f, variable=self.stat_var, values=["Dispatched", "Out for Delivery", "Failed", "Returned"], height=34).pack(fill="x", padx=14, pady=(0, 8))

        self.var_cold = ctk.BooleanVar(value=bool(delivery.get("cold_chain_dispatch_checked")))
        ctk.CTkCheckBox(f, text="Cold-Chain Dispatch Check Confirmed (Gel-pack 2–8°C)", variable=self.var_cold).pack(anchor="w", padx=14, pady=(0, 8))

        self.ent_notes = ctk.CTkEntry(f, placeholder_text="Status / failure / return reason notes", height=34)
        self.ent_notes.pack(fill="x", padx=14, pady=(0, 8))

        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=14)
        ctk.CTkButton(f, text="Save Status Update", height=36, fg_color=Theme.PRIMARY, command=self._submit).pack(fill="x", padx=14, pady=(8, 12))

    def _submit(self):
        try:
            st = self.stat_var.get()
            txt = self.ent_notes.get().strip()
            self.api_client.update_delivery_status(
                self.delivery["id"],
                status=st,
                cold_chain_checked=bool(self.var_cold.get()),
                failure_reason=txt if st in ("Failed", "Returned") else None,
                notes=txt or None,
            )
            self.destroy()
            if self.on_done:
                self.on_done()
        except Exception as exc:
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}")


class VerifyOtpModal(ctk.CTkToplevel):
    def __init__(self, parent, api_client: APIClient, delivery: Dict[str, Any], on_done=None):
        super().__init__(parent)
        self.api_client = api_client
        self.delivery = delivery
        self.on_done = on_done
        self.title(f"Verify Handover OTP — {delivery.get('tracking_number')}")
        self.geometry("460x400")
        Theme.style_modal(self)
        self.grab_set()

        f = ctk.CTkFrame(self, fg_color=Theme.BG_CARD, corner_radius=12)
        f.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(f, text=f"Recipient: {delivery.get('recipient_name')} ({delivery.get('contact_phone')})", font=accessibility_manager.get_font(12, weight="bold")).pack(anchor="w", padx=14, pady=(12, 4))
        ctk.CTkLabel(f, text="4-Digit Customer OTP *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w", padx=14)
        self.ent_otp = ctk.CTkEntry(f, placeholder_text="Enter 4-digit OTP", height=34)
        self.ent_otp.pack(fill="x", padx=14, pady=(2, 8))

        ctk.CTkLabel(f, text="Received By Name", font=accessibility_manager.get_font(11)).pack(anchor="w", padx=14)
        self.ent_recv = ctk.CTkEntry(f, height=32)
        self.ent_recv.pack(fill="x", padx=14, pady=(2, 8))
        self.ent_recv.insert(0, delivery.get("recipient_name") or "")

        ctk.CTkLabel(f, text=f"COD Collected (Due ₹{float(delivery.get('cod_amount', 0)):.2f})", font=accessibility_manager.get_font(11)).pack(anchor="w", padx=14)
        self.ent_cod = ctk.CTkEntry(f, height=32)
        self.ent_cod.pack(fill="x", padx=14, pady=(2, 8))
        self.ent_cod.insert(0, f"{float(delivery.get('cod_amount', 0)):.2f}")

        self.var_cold = ctk.BooleanVar(value=not bool(delivery.get("requires_cold_chain")))
        if delivery.get("requires_cold_chain"):
            self.var_cold.set(False)
        ctk.CTkCheckBox(f, text="Cold-Chain Doorstep Handover Verified (2–8°C intact)", variable=self.var_cold).pack(anchor="w", padx=14, pady=(0, 6))

        self.lbl_err = ctk.CTkLabel(f, text="", font=accessibility_manager.get_font(11), text_color=Theme.DANGER_TEXT)
        self.lbl_err.pack(anchor="w", padx=14)
        ctk.CTkButton(f, text="✓ Confirm OTP & Mark Delivered", height=36, fg_color=Theme.SUCCESS_TEXT, command=self._submit).pack(fill="x", padx=14, pady=(8, 12))

    def _submit(self):
        try:
            cod_val = float(self.ent_cod.get().strip() or 0)
            self.api_client.verify_delivery_otp(
                self.delivery["id"],
                otp_code=self.ent_otp.get().strip(),
                delivered_to_name=self.ent_recv.get().strip(),
                cold_chain_handover_checked=bool(self.var_cold.get()),
                cod_collected_amount=cod_val,
            )
            self.destroy()
            if self.on_done:
                self.on_done()
        except Exception as exc:
            self.lbl_err.configure(text=f"⚠ {str(exc).replace('RuntimeError: ', '')}")
