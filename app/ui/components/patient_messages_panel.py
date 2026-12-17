import customtkinter as ctk
from typing import Any, Callable, Dict, List, Optional
from app.ui.theme import Theme
from app.ui.accessibility import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.badge import StatusBadge
from app.ui.components.ui_primitives import SectionCard


class PharmacyPatientMessagesPanel(ctk.CTkFrame):
    """
    Reusable Pharmacy-side Inbox & Conversation Thread Panel for Owner & Pharmacist views.
    Lists incoming patient inquiries, unread counts, full back-and-forth history,
    mark-as-read action, and reply submission with patient notification emission.
    """

    def __init__(
        self,
        master,
        api_client,
        *,
        on_unread_changed: Optional[Callable[[int], None]] = None,
    ):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.on_unread_changed = on_unread_changed
        self.threads: List[Dict[str, Any]] = []
        self.selected_thread: Optional[Dict[str, Any]] = None
        self._is_sending: bool = False
        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=5)
        self.grid_columnconfigure(1, weight=6)

        # Filter & Unread Summary Bar
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 8))

        self.lbl_unread = ctk.CTkLabel(
            bar,
            text="0 Unread Patient Inquiries",
            font=accessibility_manager.get_font(12, weight="bold"),
            text_color=Theme.PRIMARY,
        )
        self.lbl_unread.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(bar, text="Filter:", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.TEXT_MUTED).pack(side="left")
        self.cmb_status = ctk.CTkOptionMenu(
            bar,
            values=["All", "Unread", "Open", "Answered", "Resolved"],
            width=124,
            height=30,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
            command=lambda _v: self.load_messages(),
        )
        self.cmb_status.set("All")
        self.cmb_status.pack(side="left", padx=6)

        ctk.CTkButton(
            bar,
            text="Refresh Inbox",
            width=104,
            height=30,
            corner_radius=6,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self.load_messages,
        ).pack(side="right", padx=4)

        # Left pane: Patient inquiry list
        left_card = SectionCard(
            self,
            title="Incoming Patient Inquiries",
            subtitle="Select a patient conversation to view history and reply",
        )
        left_card.grid(row=1, column=0, sticky="nsew", padx=(8, 4), pady=(0, 8))
        self.list_scroll = ctk.CTkScrollableFrame(left_card.body, fg_color="transparent")
        self.list_scroll.pack(fill="both", expand=True)

        # Right pane: Active conversation & reply box
        right_card = SectionCard(
            self,
            title="Conversation & Dispensary Reply",
            subtitle="Messages update patient's portal and notification bell",
        )
        right_card.grid(row=1, column=1, sticky="nsew", padx=(4, 8), pady=(0, 8))
        right_card.body.grid_rowconfigure(1, weight=1)
        right_card.body.grid_columnconfigure(0, weight=1)

        meta_row = ctk.CTkFrame(right_card.body, fg_color=Theme.BG_MUTED, corner_radius=6)
        meta_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.lbl_thread_header = ctk.CTkLabel(
            meta_row,
            text="Select a patient message from the inbox",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
            anchor="w",
        )
        self.lbl_thread_header.pack(side="left", padx=10, pady=6, fill="x", expand=True)
        self.btn_mark_read = ctk.CTkButton(
            meta_row,
            text="Mark as Read",
            width=102,
            height=26,
            corner_radius=5,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(10, weight="bold"),
            command=self._mark_selected_read,
        )
        self.btn_mark_read.pack(side="right", padx=8, pady=5)

        self.thread_scroll = ctk.CTkScrollableFrame(right_card.body, fg_color=Theme.BG_MUTED, corner_radius=6)
        self.thread_scroll.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        reply_box = ctk.CTkFrame(right_card.body, fg_color="transparent")
        reply_box.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            reply_box,
            text="Pharmacy Reply *",
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN,
        ).pack(anchor="w")
        self.txt_reply = ctk.CTkTextbox(reply_box, height=74, font=accessibility_manager.get_font(11))
        self.txt_reply.pack(fill="x", pady=(2, 6))

        foot = ctk.CTkFrame(reply_box, fg_color="transparent")
        foot.pack(fill="x")
        self.cmb_reply_status = ctk.CTkOptionMenu(
            foot,
            values=["Answered", "Resolved"],
            width=116,
            height=30,
            **Theme.option_menu_style(),
            font=accessibility_manager.get_font(11),
        )
        self.cmb_reply_status.set("Answered")
        self.cmb_reply_status.pack(side="left")

        self.lbl_reply_status = ctk.CTkLabel(
            foot,
            text="",
            font=accessibility_manager.get_font(10, weight="bold"),
            text_color=Theme.SUCCESS_TEXT,
            anchor="w",
        )
        self.lbl_reply_status.pack(side="left", padx=8, fill="x", expand=True)

        self.btn_send_reply = ctk.CTkButton(
            foot,
            text="Send Reply",
            width=118,
            height=32,
            corner_radius=6,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._send_reply,
        )
        self.btn_send_reply.pack(side="right")

    def set_threads(self, threads: List[Dict[str, Any]]):
        self.threads = threads or []
        unread_cnt = sum(1 for t in self.threads if not t.get("is_read_by_pharmacy", True))
        self.lbl_unread.configure(
            text=f"{unread_cnt} Unread Patient Inquiry(ies)  •  {len(self.threads)} Total",
            text_color=Theme.WARNING_TEXT if unread_cnt > 0 else Theme.PRIMARY,
        )
        if self.on_unread_changed:
            self.on_unread_changed(unread_cnt)

        for w in self.list_scroll.winfo_children():
            w.destroy()

        if not self.threads:
            ctk.CTkLabel(
                self.list_scroll,
                text="No patient messages match the selected filter.",
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MUTED,
            ).pack(pady=24)
            self.selected_thread = None
            self._render_thread_detail()
            return

        sel_id = str(self.selected_thread.get("id")) if self.selected_thread else None
        matched = next((t for t in self.threads if str(t.get("id")) == sel_id), None)
        self.selected_thread = matched or self.threads[0]

        for t in self.threads:
            is_sel = bool(self.selected_thread and str(t.get("id")) == str(self.selected_thread.get("id")))
            unread = not bool(t.get("is_read_by_pharmacy", True))
            bg = Theme.PRIMARY_LIGHT if is_sel else (Theme.WARNING_BG if unread else Theme.BG_MUTED)
            card = ctk.CTkFrame(self.list_scroll, fg_color=bg, corner_radius=6)
            card.pack(fill="x", pady=3, padx=2)

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=8, pady=(6, 2))
            ctk.CTkLabel(
                top,
                text=f"{'● ' if unread else ''}{t.get('customer_name') or t.get('sender_name', 'Patient')}",
                font=accessibility_manager.get_font(11, weight="bold"),
                text_color=Theme.TEXT_MAIN,
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            StatusBadge(top, text="Unread" if unread else t.get("status", "Open"), variant="warning" if unread else t.get("status", "info")).pack(side="right")

            ctk.CTkLabel(
                card,
                text=f"{t.get('subject', '')}  ({t.get('ticket_number', '')})",
                font=accessibility_manager.get_font(10, weight="bold"),
                text_color=Theme.PRIMARY,
                anchor="w",
            ).pack(fill="x", padx=8)
            ctk.CTkLabel(
                card,
                text=f"{t.get('last_message_preview', '')}  •  {t.get('updated_at', t.get('created_at', ''))}",
                font=accessibility_manager.get_font(10),
                text_color=Theme.TEXT_MUTED,
                anchor="w",
            ).pack(fill="x", padx=8, pady=(0, 6))

            for w in card.winfo_children() + [card]:
                w.bind("<Button-1>", lambda _e, th=t: self._select_thread(th), add="+")

        self._render_thread_detail()

    def load_messages(self):
        st = self.cmb_status.get()

        def _fetch():
            return self.api_client.list_pharmacy_messages(status=None if st == "All" else st)

        run_in_background(
            _fetch,
            on_success=self.set_threads,
            on_error=lambda exc: self.lbl_reply_status.configure(
                text=str(exc).replace("RuntimeError: ", "")[:75],
                text_color=Theme.DANGER_TEXT,
            ),
            widget=self,
        )

    def _select_thread(self, thread: Dict[str, Any]):
        self.selected_thread = thread
        self._render_thread_detail()
        if not thread.get("is_read_by_pharmacy", True):
            self._mark_selected_read()

    def _render_thread_detail(self):
        for w in self.thread_scroll.winfo_children():
            w.destroy()
        t = self.selected_thread
        if not t:
            self.lbl_thread_header.configure(text="Select a patient message from the inbox")
            return

        phone_str = f" • {t.get('customer_phone')}" if t.get("customer_phone") else ""
        self.lbl_thread_header.configure(
            text=f"{t.get('customer_name', 'Patient')}{phone_str}  |  {t.get('subject', '')}  ({t.get('status', 'Open')})"
        )
        msgs = t.get("messages") or []
        for m in msgs:
            is_cust = m.get("sender_role") == "customer"
            bubble = ctk.CTkFrame(
                self.thread_scroll,
                fg_color=Theme.BG_CARD if is_cust else Theme.INFO_BG,
                corner_radius=6,
            )
            bubble.pack(fill="x", padx=6, pady=4)
            role_lbl = "Patient" if is_cust else "Pharmacy Staff"
            ctk.CTkLabel(
                bubble,
                text=f"{role_lbl}: {m.get('sender_name', '')}  •  {m.get('created_at', '')}",
                font=accessibility_manager.get_font(10, weight="bold"),
                text_color=Theme.TEXT_MAIN if is_cust else Theme.PRIMARY,
                anchor="w",
            ).pack(fill="x", padx=10, pady=(6, 2))
            ctk.CTkLabel(
                bubble,
                text=m.get("body", ""),
                font=accessibility_manager.get_font(11),
                text_color=Theme.TEXT_MAIN,
                wraplength=480,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=10, pady=(0, 6))

    def _mark_selected_read(self):
        if not self.selected_thread:
            return
        tid = str(self.selected_thread.get("id"))
        try:
            updated = self.api_client.mark_pharmacy_message_read(tid)
            for idx, item in enumerate(self.threads):
                if str(item.get("id")) == tid:
                    self.threads[idx] = updated
                    break
            self.selected_thread = updated
            self.set_threads(self.threads)
            self._sync_header_bell()
        except Exception as exc:
            self.lbl_reply_status.configure(text=str(exc).replace("RuntimeError: ", "")[:70], text_color=Theme.DANGER_TEXT)

    def _send_reply(self):
        if self._is_sending or not self.selected_thread:
            if not self.selected_thread:
                self.lbl_reply_status.configure(text="Select a patient inquiry first.", text_color=Theme.DANGER_TEXT)
            return
        body = self.txt_reply.get("1.0", "end").strip()
        if len(body) < 2:
            self.lbl_reply_status.configure(text="Reply message cannot be empty.", text_color=Theme.DANGER_TEXT)
            return

        tid = str(self.selected_thread.get("id"))
        target_st = self.cmb_reply_status.get()
        self._is_sending = True
        self.btn_send_reply.configure(state="disabled", text="Sending...")
        self.lbl_reply_status.configure(text="Sending reply & notifying patient...", text_color=Theme.TEXT_MUTED)

        def _done(updated):
            self._is_sending = False
            self.btn_send_reply.configure(state="normal", text="Send Reply")
            self.txt_reply.delete("1.0", "end")
            for idx, item in enumerate(self.threads):
                if str(item.get("id")) == tid:
                    self.threads[idx] = updated
                    break
            self.selected_thread = updated
            self.set_threads(self.threads)
            self.lbl_reply_status.configure(text="✓ Reply sent and patient notified.", text_color=Theme.SUCCESS_TEXT)
            self._sync_header_bell()

        def _err(exc):
            self._is_sending = False
            self.btn_send_reply.configure(state="normal", text="Send Reply")
            self.lbl_reply_status.configure(text=str(exc).replace("RuntimeError: ", "")[:75], text_color=Theme.DANGER_TEXT)

        run_in_background(
            lambda: self.api_client.reply_pharmacy_message(tid, body, status=target_st),
            on_success=_done,
            on_error=_err,
            widget=self,
        )

    def _sync_header_bell(self):
        try:
            top = self.winfo_toplevel()
            hdr = getattr(top, "top_header", None)
            if hdr and hasattr(hdr, "refresh_notifications"):
                hdr.refresh_notifications()
        except Exception:
            pass
