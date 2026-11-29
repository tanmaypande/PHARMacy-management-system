"""
Reusable, commercial-grade DataTable component for CustomTkinter.
Supports:
- Optional built-in Search bar & Status/Category Filter dropdown
- Interactive header sorting (asc / desc)
- Pagination with configurable page size (10, 25, 50)
- Automatic StatusBadge rendering when column has `badge: True`
- Permission-aware View/Edit/Delete row actions
- Loading skeleton state & EmptyState fallback
"""
from typing import List, Dict, Any, Callable, Optional
import customtkinter as ctk
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.components.empty_state import EmptyState
from app.ui.components.badge import StatusBadge
from app.ui.components.ui_primitives import LoadingSkeleton, SearchBar


class DataTable(ctk.CTkFrame):
    def __init__(
        self,
        master,
        columns: List[Dict[str, Any]],
        data: Optional[List[Dict[str, Any]]] = None,
        page_size: int = 10,
        rows_per_page: Optional[int] = None,
        actions: Optional[List[Dict[str, Any]]] = None,
        action_button_text: Optional[str] = None,
        on_action_click: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_row_select: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_row_click: Optional[Callable[[Dict[str, Any]], None]] = None,
        empty_title: str = "No Records Found",
        empty_desc: str = "There are no records matching the current criteria.",
        show_search: bool = False,
        search_placeholder: str = "Search table...",
        filter_key: Optional[str] = None,
        filter_options: Optional[List[str]] = None,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
            **kwargs
        )
        self.columns = columns
        self.raw_data = data or []
        self.filtered_data = list(self.raw_data)
        self.page_size = rows_per_page or page_size
        self.current_page = 1
        self.sort_key: Optional[str] = None
        self.sort_ascending: bool = True
        self._custom_predicate: Optional[Callable[[Dict[str, Any]], bool]] = None
        self._search_text: str = ""
        self._filter_value: str = "All"
        self.filter_key = filter_key
        self.filter_options = filter_options
        self.show_search = show_search
        self.search_placeholder = search_placeholder

        self.actions = list(actions) if actions else []
        if action_button_text and on_action_click:
            self.actions.append({
                "label": action_button_text,
                "command": on_action_click,
            })
        self.on_row_select = on_row_select or on_row_click
        self.empty_title = empty_title
        self.empty_desc = empty_desc

        self._build_layout()
        self._refresh_table()

    def _build_layout(self):
        row_offset = 0
        self.grid_columnconfigure(0, weight=1)

        if self.show_search or (self.filter_key and self.filter_options):
            toolbar = ctk.CTkFrame(self, fg_color="transparent")
            toolbar.grid(row=row_offset, column=0, sticky="ew", padx=12, pady=(10, 6))
            row_offset += 1

            if self.show_search:
                self.search_bar = SearchBar(
                    toolbar,
                    placeholder=self.search_placeholder,
                    on_change=self._on_internal_search,
                    width=260
                )
                self.search_bar.pack(side="left", fill="x", expand=True, padx=(0, 8))

            if self.filter_key and self.filter_options:
                self._filter_var = ctk.StringVar(value=self.filter_options[0])
                ctk.CTkOptionMenu(
                    toolbar,
                    variable=self._filter_var,
                    values=self.filter_options,
                    height=34,
                    corner_radius=Theme.RADIUS_INPUT,
                    fg_color=Theme.BG_INPUT,
                    button_color=Theme.SECONDARY,
                    button_hover_color=Theme.SECONDARY_HOVER,
                    text_color=Theme.TEXT_MAIN,
                    font=accessibility_manager.get_font(12),
                    command=self._on_internal_filter
                ).pack(side="right")

        self._header_row = row_offset
        self._body_row = row_offset + 1
        self._footer_row = row_offset + 2
        self.grid_rowconfigure(self._body_row, weight=1)

        # 1. Header Frame
        self.header_frame = ctk.CTkFrame(self, fg_color=Theme.BG_MUTED, height=38, corner_radius=0)
        self.header_frame.grid(row=self._header_row, column=0, sticky="ew")
        self._build_header_columns()

        # 2. Scrollable Body
        self.body_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.body_scroll.grid(row=self._body_row, column=0, sticky="nsew", padx=2, pady=2)
        self.body_scroll.grid_columnconfigure(0, weight=1)

        # 3. Pagination Footer
        self.footer_frame = ctk.CTkFrame(self, fg_color="transparent", height=40)
        self.footer_frame.grid(row=self._footer_row, column=0, sticky="ew", padx=14, pady=6)
        self._build_footer()

    def _build_header_columns(self):
        for w in self.header_frame.winfo_children():
            w.destroy()

        col_count = len(self.columns) + (1 if self.actions else 0)
        for i in range(col_count):
            weight = self.columns[i].get("weight", 1) if i < len(self.columns) else 1
            self.header_frame.grid_columnconfigure(i, weight=weight)

        for idx, col in enumerate(self.columns):
            key = col["key"]
            label = col["title"]
            align = col.get("align", "w")
            sortable = col.get("sortable", True)

            sort_indicator = ""
            if self.sort_key == key:
                sort_indicator = " ▲" if self.sort_ascending else " ▼"

            btn_text = f"{label.upper()}{sort_indicator}"
            if sortable:
                btn = ctk.CTkButton(
                    self.header_frame,
                    text=btn_text,
                    height=30,
                    fg_color="transparent",
                    hover_color=Theme.SECONDARY_HOVER,
                    text_color=Theme.TEXT_MUTED,
                    font=accessibility_manager.get_font(10, weight="bold"),
                    anchor=align,
                    command=lambda k=key: self._on_sort(k)
                )
                btn.grid(row=0, column=idx, sticky="ew", padx=8, pady=4)
            else:
                lbl = ctk.CTkLabel(
                    self.header_frame,
                    text=btn_text,
                    font=accessibility_manager.get_font(10, weight="bold"),
                    text_color=Theme.TEXT_MUTED,
                    anchor=align
                )
                lbl.grid(row=0, column=idx, sticky="ew", padx=8, pady=4)

        if self.actions:
            lbl_act = ctk.CTkLabel(
                self.header_frame,
                text="ACTIONS",
                font=accessibility_manager.get_font(10, weight="bold"),
                text_color=Theme.TEXT_MUTED,
                anchor="center"
            )
            lbl_act.grid(row=0, column=len(self.columns), sticky="ew", padx=8, pady=4)

    def _build_footer(self):
        self.lbl_info = ctk.CTkLabel(
            self.footer_frame,
            text="",
            font=accessibility_manager.get_font(11),
            text_color=Theme.TEXT_MUTED
        )
        self.lbl_info.pack(side="left")

        ctrl_box = ctk.CTkFrame(self.footer_frame, fg_color="transparent")
        ctrl_box.pack(side="right")

        self.page_size_var = ctk.StringVar(value=str(self.page_size))
        self.opt_size = ctk.CTkOptionMenu(
            ctrl_box,
            variable=self.page_size_var,
            values=["10", "25", "50"],
            width=64,
            height=28,
            fg_color=Theme.SECONDARY,
            button_color=Theme.SECONDARY,
            button_hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._on_page_size_change
        )
        self.opt_size.pack(side="left", padx=(0, 10))

        self.btn_prev = ctk.CTkButton(
            ctrl_box,
            text="◀ Prev",
            width=64,
            height=28,
            corner_radius=6,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._prev_page
        )
        self.btn_prev.pack(side="left", padx=3)

        self.lbl_page = ctk.CTkLabel(
            ctrl_box,
            text="1 / 1",
            width=54,
            font=accessibility_manager.get_font(11, weight="bold"),
            text_color=Theme.TEXT_MAIN
        )
        self.lbl_page.pack(side="left", padx=3)

        self.btn_next = ctk.CTkButton(
            ctrl_box,
            text="Next ▶",
            width=64,
            height=28,
            corner_radius=6,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            text_color=Theme.SECONDARY_TEXT,
            font=accessibility_manager.get_font(11, weight="bold"),
            command=self._next_page
        )
        self.btn_next.pack(side="left", padx=3)

    def show_loading(self, rows: int = 5):
        for w in self.body_scroll.winfo_children():
            w.destroy()
        LoadingSkeleton(self.body_scroll, rows=rows).pack(fill="x", pady=8)

    def hide_loading(self):
        self._refresh_table()

    def set_data(self, data: List[Dict[str, Any]]):
        self.raw_data = data or []
        self._reapply_filters()

    def filter(self, predicate: Callable[[Dict[str, Any]], bool]):
        self._custom_predicate = predicate
        self._reapply_filters()

    def _on_internal_search(self, text: str):
        self._search_text = text.lower()
        self._reapply_filters()

    def _on_internal_filter(self, val: str):
        self._filter_value = val
        self._reapply_filters()

    def _reapply_filters(self):
        rows = list(self.raw_data)
        if self._custom_predicate:
            rows = [r for r in rows if self._custom_predicate(r)]
        if self.filter_key and self._filter_value and self._filter_value != "All":
            fv = self._filter_value.lower()
            rows = [r for r in rows if str(r.get(self.filter_key, "")).lower() == fv]
        if self._search_text:
            q = self._search_text
            col_keys = [c["key"] for c in self.columns]
            rows = [
                r for r in rows
                if any(q in str(r.get(k, "")).lower() for k in col_keys)
            ]
        self.filtered_data = rows
        self.current_page = 1
        self._refresh_table()

    def _on_page_size_change(self, val: str):
        try:
            self.page_size = int(val)
        except Exception:
            self.page_size = 10
        self.current_page = 1
        self._refresh_table()

    def _on_sort(self, key: str):
        if self.sort_key == key:
            self.sort_ascending = not self.sort_ascending
        else:
            self.sort_key = key
            self.sort_ascending = True

        def sort_val(row):
            val = row.get(key)
            if val is None:
                return ""
            if isinstance(val, (int, float)):
                return val
            s = str(val).replace("₹", "").replace(",", "").strip()
            try:
                return float(s)
            except ValueError:
                return str(val).lower()

        self.filtered_data.sort(key=sort_val, reverse=not self.sort_ascending)
        self._build_header_columns()
        self._refresh_table()

    def _prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self._refresh_table()

    def _next_page(self):
        total_pages = max(1, (len(self.filtered_data) + self.page_size - 1) // self.page_size)
        if self.current_page < total_pages:
            self.current_page += 1
            self._refresh_table()

    def _refresh_table(self):
        for w in self.body_scroll.winfo_children():
            w.destroy()

        total = len(self.filtered_data)
        total_pages = max(1, (total + self.page_size - 1) // self.page_size)
        if self.current_page > total_pages:
            self.current_page = total_pages

        start_idx = (self.current_page - 1) * self.page_size
        end_idx = min(start_idx + self.page_size, total)
        page_rows = self.filtered_data[start_idx:end_idx]

        if total == 0:
            self.lbl_info.configure(text="Showing 0 of 0 records")
            self.lbl_page.configure(text="1 / 1")
            self.btn_prev.configure(state="disabled")
            self.btn_next.configure(state="disabled")

            EmptyState(
                self.body_scroll,
                title=self.empty_title,
                description=self.empty_desc
            ).pack(fill="both", expand=True, pady=24)
            return

        self.lbl_info.configure(text=f"Showing {start_idx + 1}–{end_idx} of {total} records")
        self.lbl_page.configure(text=f"{self.current_page} / {total_pages}")
        self.btn_prev.configure(state="normal" if self.current_page > 1 else "disabled")
        self.btn_next.configure(state="normal" if self.current_page < total_pages else "disabled")

        col_count = len(self.columns) + (1 if self.actions else 0)

        for row_idx, row_data in enumerate(page_rows):
            base_bg = Theme.BG_ROW_ALT if (row_idx % 2 == 1) else "transparent"
            row_frame = ctk.CTkFrame(self.body_scroll, fg_color=base_bg, corner_radius=6, height=38)
            row_frame.pack(fill="x", pady=1)

            row_frame.bind("<Enter>", lambda _e, rf=row_frame: rf.configure(fg_color=Theme.BG_ROW_HOVER), add="+")
            row_frame.bind("<Leave>", lambda _e, rf=row_frame, bg=base_bg: rf.configure(fg_color=bg), add="+")

            if self.on_row_select:
                row_frame.bind("<Button-1>", lambda _e, r=row_data: self.on_row_select(r), add="+")

            for i in range(col_count):
                weight = self.columns[i].get("weight", 1) if i < len(self.columns) else 1
                row_frame.grid_columnconfigure(i, weight=weight)

            for col_idx, col in enumerate(self.columns):
                key = col["key"]
                raw_val = row_data.get(key)
                align = col.get("align", "w")
                formatter = col.get("formatter")

                if col.get("badge") and not formatter:
                    txt = str(raw_val or "Neutral")
                    cell_widget = StatusBadge(row_frame, text=txt, variant=txt.lower())
                    cell_widget.grid(row=0, column=col_idx, sticky="", padx=8, pady=5)
                elif formatter:
                    try:
                        cell_res = formatter(row_frame, raw_val, row_data)
                    except TypeError:
                        cell_res = formatter(raw_val)

                    if hasattr(cell_res, "grid"):
                        cell_widget = cell_res
                    else:
                        text_str = str(cell_res) if cell_res is not None else "—"
                        cell_widget = ctk.CTkLabel(
                            row_frame,
                            text=text_str,
                            font=accessibility_manager.get_font(12),
                            text_color=Theme.TEXT_MAIN,
                            anchor=align
                        )
                    cell_widget.grid(row=0, column=col_idx, sticky="ew", padx=8, pady=5)
                else:
                    text_str = str(raw_val) if raw_val is not None else "—"
                    lbl = ctk.CTkLabel(
                        row_frame,
                        text=text_str,
                        font=accessibility_manager.get_font(12),
                        text_color=Theme.TEXT_MAIN,
                        anchor=align
                    )
                    lbl.grid(row=0, column=col_idx, sticky="ew", padx=8, pady=5)

            if self.actions:
                act_frame = ctk.CTkFrame(row_frame, fg_color="transparent")
                act_frame.grid(row=0, column=len(self.columns), sticky="ew", padx=6, pady=4)

                for act in self.actions:
                    visible_fn = act.get("visible_fn")
                    if visible_fn and not visible_fn(row_data):
                        continue
                    btn_act = ctk.CTkButton(
                        act_frame,
                        text=act.get("icon", act.get("label", "•")),
                        width=act.get("width", 32),
                        height=26,
                        corner_radius=6,
                        fg_color=act.get("fg_color", Theme.SECONDARY),
                        hover_color=act.get("hover_color", Theme.SECONDARY_HOVER),
                        text_color=act.get("text_color", Theme.SECONDARY_TEXT),
                        font=accessibility_manager.get_font(11, weight="bold"),
                        cursor="hand2",
                        command=lambda a=act, r=row_data: a["command"](r)
                    )
                    btn_act.pack(side="left", padx=2)
