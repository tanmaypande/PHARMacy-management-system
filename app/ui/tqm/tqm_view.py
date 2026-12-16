"""
Total Quality Management (TQM) Quality Governance, CAPA, 5-Whys RCA, FMEA RPN,
SPC Control Charts, Quality Reports (Daily/Weekly/Monthly), and CSAT Dashboard.
"""
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from app.client.api_client import APIClient
from app.ui.theme import Theme
from app.ui.accessibility.accessibility_manager import accessibility_manager
from app.ui.common.async_task import run_in_background
from app.ui.components.badge import StatusBadge
from app.ui.components.chart_card import ChartCard
from app.ui.components.dialogs import ConfirmDialog
from app.ui.components.data_table import DataTable
from app.ui.components.stat_card import StatCard
from app.ui.components.ui_primitives import SectionCard


class TQMRecordModal(ctk.CTkToplevel):
    def __init__(self, master, api_client: APIClient, record=None, on_success=None):
        super().__init__(master)
        self.api_client = api_client
        self.record = record
        self.on_success = on_success

        self.title("Edit Quality Record" if record else "Log Quality Audit / CAPA / FMEA Risk")
        self.geometry("600x660")
        Theme.style_modal(self)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())
        self._build_form()

    def _build_form(self):
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=20, pady=14)

        title = "Edit TQM Audit / Incident / FMEA" if self.record else "Log Quality Record / CAPA / FMEA"
        ctk.CTkLabel(scroll, text=title, font=accessibility_manager.get_font(16, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(scroll, text="Captures CAPA, Root Cause, 5-Whys, Defect Group & Process FMEA (S × O × D)", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED).pack(anchor="w", pady=(0, 10))

        ctk.CTkLabel(scroll, text="Audit / Incident / Risk Title *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_title = ctk.CTkEntry(scroll, placeholder_text="e.g. Near-Expiry Stock Dispensing Risk", height=34)
        self.entry_title.pack(fill="x", pady=(2, 8))
        if self.record:
            self.entry_title.insert(0, self.record.get("title", ""))

        row1 = ctk.CTkFrame(scroll, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 8))
        for idx, (lbl, attr, vals, default) in enumerate([
            ("Category *", "cat_var", ["Audit", "CAPA", "Incident", "FMEA Risk", "Inspection", "Customer Complaint"], "Audit"),
            ("Severity *", "sev_var", ["Low", "Medium", "High", "Critical"], "Medium"),
            ("Status *", "stat_var", ["Open", "Under Review", "Resolved", "Closed"], "Open"),
        ]):
            col = ctk.CTkFrame(row1, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 4, 4 if idx < 2 else 0))
            ctk.CTkLabel(col, text=lbl, font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
            var = ctk.StringVar(value=self.record.get(attr.replace("_var", "").replace("cat", "category").replace("sev", "severity").replace("stat", "status"), default) if self.record else default)
            setattr(self, attr, var)
            ctk.CTkOptionMenu(col, variable=var, values=vals, height=32).pack(fill="x")

        row_proc = ctk.CTkFrame(scroll, fg_color="transparent")
        row_proc.pack(fill="x", pady=(0, 8))
        p_c = ctk.CTkFrame(row_proc, fg_color="transparent")
        p_c.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(p_c, text="Process Stage", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_stage = ctk.CTkEntry(p_c, placeholder_text="e.g. Dispensing, GRN, Billing, Delivery", height=32)
        self.entry_stage.pack(fill="x")
        if self.record and self.record.get("process_stage"):
            self.entry_stage.insert(0, self.record["process_stage"])

        d_c = ctk.CTkFrame(row_proc, fg_color="transparent")
        d_c.pack(side="right", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(d_c, text="Recurring Defect Group", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_defect = ctk.CTkEntry(d_c, placeholder_text="e.g. Shelf-Life Gap, Queue Delay", height=32)
        self.entry_defect.pack(fill="x")
        if self.record and self.record.get("defect_group"):
            self.entry_defect.insert(0, self.record["defect_group"])

        ctk.CTkLabel(scroll, text="Description / Observation *", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_desc = ctk.CTkEntry(scroll, placeholder_text="Detailed observation or failure description", height=34)
        self.entry_desc.pack(fill="x", pady=(2, 8))
        if self.record:
            self.entry_desc.insert(0, self.record.get("description", ""))

        ctk.CTkLabel(scroll, text="Root Cause Analysis (RCA)", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_rca = ctk.CTkEntry(scroll, placeholder_text="Systemic root cause identified", height=32)
        self.entry_rca.pack(fill="x", pady=(2, 8))
        if self.record and self.record.get("root_cause"):
            self.entry_rca.insert(0, self.record["root_cause"])

        ctk.CTkLabel(scroll, text="5-Whys Analysis (one Why step per line)", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.txt_whys = ctk.CTkTextbox(scroll, height=70, font=accessibility_manager.get_font(11))
        self.txt_whys.pack(fill="x", pady=(2, 8))
        if self.record and self.record.get("five_whys"):
            self.txt_whys.insert("1.0", "\n".join(str(x) for x in self.record["five_whys"]))

        ctk.CTkLabel(scroll, text="CAPA Corrective & Preventive Action Plan", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_plan = ctk.CTkEntry(scroll, placeholder_text="Controls added to prevent recurrence", height=32)
        self.entry_plan.pack(fill="x", pady=(2, 8))
        if self.record and self.record.get("action_plan"):
            self.entry_plan.insert(0, self.record["action_plan"])

        ctk.CTkLabel(scroll, text="FMEA Failure Mode (Optional)", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_fm = ctk.CTkEntry(scroll, placeholder_text="e.g. Expired batch selected under counter rush", height=32)
        self.entry_fm.pack(fill="x", pady=(2, 6))
        if self.record and self.record.get("failure_mode"):
            self.entry_fm.insert(0, self.record["failure_mode"])

        sod_row = ctk.CTkFrame(scroll, fg_color=Theme.BG_MUTED, corner_radius=8)
        sod_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(sod_row, text="FMEA Risk (1–10): S / O / D -> Initial RPN:", font=accessibility_manager.get_font(11, weight="bold")).pack(side="left", padx=8, pady=6)
        self.ent_s = ctk.CTkEntry(sod_row, width=44, height=28, placeholder_text="S")
        self.ent_o = ctk.CTkEntry(sod_row, width=44, height=28, placeholder_text="O")
        self.ent_d = ctk.CTkEntry(sod_row, width=44, height=28, placeholder_text="D")
        for e_w, k_n in ((self.ent_s, "fmea_severity"), (self.ent_o, "fmea_occurrence"), (self.ent_d, "fmea_detection")):
            e_w.pack(side="left", padx=3)
            if self.record and self.record.get(k_n) is not None:
                e_w.insert(0, str(self.record[k_n]))

        ctk.CTkLabel(scroll, text="CAPA Verification Notes", font=accessibility_manager.get_font(11, weight="bold")).pack(anchor="w")
        self.entry_ver = ctk.CTkEntry(scroll, placeholder_text="Evidence confirming control effectiveness", height=32)
        self.entry_ver.pack(fill="x", pady=(2, 8))
        if self.record and self.record.get("capa_verification_notes"):
            self.entry_ver.insert(0, self.record["capa_verification_notes"])

        self.lbl_err = ctk.CTkLabel(scroll, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(11))
        self.lbl_err.pack(anchor="w", pady=(0, 6))

        btn_box = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_box.pack(fill="x", pady=(4, 6))
        self.btn_save = ctk.CTkButton(btn_box, text="Save Quality Record", height=38, fg_color=Theme.PRIMARY, command=self._save)
        self.btn_save.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(btn_box, text="Cancel", height=38, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self.destroy).pack(side="right", padx=(6, 0))

    def _save(self):
        t = self.entry_title.get().strip()
        d = self.entry_desc.get().strip()
        if not t or not d:
            self.lbl_err.configure(text="Summary Title and Description are required.")
            return
        whys = [line.strip() for line in self.txt_whys.get("1.0", "end").splitlines() if line.strip()]
        payload: Dict[str, Any] = {
            "title": t,
            "category": self.cat_var.get(),
            "severity": self.sev_var.get(),
            "status": self.stat_var.get(),
            "description": d,
            "action_plan": self.entry_plan.get().strip() or None,
            "process_stage": self.entry_stage.get().strip() or None,
            "defect_group": self.entry_defect.get().strip() or None,
            "root_cause": self.entry_rca.get().strip() or None,
            "five_whys": whys,
            "failure_mode": self.entry_fm.get().strip() or None,
            "capa_verification_notes": self.entry_ver.get().strip() or None,
            "reported_by": "Quality Lead",
        }
        try:
            s_v = self.ent_s.get().strip()
            o_v = self.ent_o.get().strip()
            d_v = self.ent_d.get().strip()
            if s_v or o_v or d_v:
                payload["fmea_severity"] = int(s_v)
                payload["fmea_occurrence"] = int(o_v)
                payload["fmea_detection"] = int(d_v)
        except ValueError:
            self.lbl_err.configure(text="FMEA S, O, D must be integers from 1 to 10.")
            return

        self.btn_save.configure(state="disabled", text="Saving...")

        def _do():
            if self.record:
                return self.api_client.update_tqm_record(self.record["id"], payload)
            return self.api_client.create_tqm_record(payload)

        run_in_background(_do, on_success=lambda _: self._on_done(), on_error=self._on_err)

    def _on_done(self):
        if self.on_success:
            self.on_success()
        self.destroy()

    def _on_err(self, err):
        self.btn_save.configure(state="normal", text="Save Quality Record")
        self.lbl_err.configure(text=str(err).replace("RuntimeError: ", ""))


class TQMView(ctk.CTkFrame):
    def __init__(self, master, api_client: APIClient):
        super().__init__(master, fg_color="transparent")
        self.api_client = api_client
        self.records_list: List[Dict[str, Any]] = []
        self._build_ui()
        self.load_data()

    def _build_ui(self):
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", padx=20, pady=(14, 8))

        title_box = ctk.CTkFrame(toolbar, fg_color="transparent")
        title_box.pack(side="left")
        ctk.CTkLabel(title_box, text="🛡️ Total Quality Management (TQM), FMEA & SPC Governance", font=accessibility_manager.get_font(18, weight="bold"), text_color=Theme.TEXT_MAIN).pack(anchor="w")
        self.lbl_count = ctk.CTkLabel(title_box, text="Loading quality indicators...", font=accessibility_manager.get_font(12), text_color=Theme.TEXT_MUTED)
        self.lbl_count.pack(anchor="w")

        btn_row = ctk.CTkFrame(toolbar, fg_color="transparent")
        btn_row.pack(side="right")
        ctk.CTkButton(btn_row, text="🔄 Refresh", width=90, height=34, fg_color=Theme.SECONDARY, text_color=Theme.SECONDARY_TEXT, command=self.load_data).pack(side="left", padx=5)
        ctk.CTkButton(btn_row, text="➕ Log Audit / CAPA / FMEA", width=190, height=34, fg_color=Theme.PRIMARY, command=self._open_add_modal).pack(side="left", padx=5)

        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="x", padx=20, pady=(0, 10))
        cards_frame.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="c")

        self.card_accuracy = StatCard(cards_frame, title="Billing Accuracy", value="100%", icon="🎯", variant="success")
        self.card_accuracy.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.card_expired = StatCard(cards_frame, title="Expired Stock Ratio", value="0.0%", icon="⚠️", variant="warning")
        self.card_expired.grid(row=0, column=1, sticky="ew", padx=3)
        self.card_near = StatCard(cards_frame, title="Batches Near Expiry", value="0", icon="⏳", variant="info")
        self.card_near.grid(row=0, column=2, sticky="ew", padx=3)
        self.card_capa = StatCard(cards_frame, title="CAPA Resolution Rate", value="100%", icon="✅", variant="primary")
        self.card_capa.grid(row=0, column=3, sticky="ew", padx=(6, 0))

        self.tabview = ctk.CTkTabview(self, fg_color=Theme.BG_CARD, corner_radius=10, border_width=1, border_color=Theme.BORDER)
        self.tabview.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self.tab_register = self.tabview.add("Quality Register & CAPA")
        self.tab_fmea = self.tabview.add("FMEA Risk Register")
        self.tab_spc = self.tabview.add("SPC & Quality Reports")
        self.tab_csat = self.tabview.add("Customer CSAT & Complaints")

        self._build_register_tab()
        self._build_fmea_tab()
        self._build_spc_tab()
        self._build_csat_tab()

    def _build_register_tab(self):
        tab = self.tab_register
        filter_bar = ctk.CTkFrame(tab, fg_color="transparent")
        filter_bar.pack(fill="x", padx=10, pady=(6, 8))

        self.cat_filter_var = ctk.StringVar(value="All Categories")
        ctk.CTkOptionMenu(
            filter_bar,
            variable=self.cat_filter_var,
            values=["All Categories", "Audit", "CAPA", "Incident", "FMEA Risk", "Inspection", "Customer Complaint"],
            height=34,
            **Theme.option_menu_style(),
            command=lambda _v: self._apply_filters(),
        ).pack(side="left", padx=(0, 10))

        self.stat_filter_var = ctk.StringVar(value="All Statuses")
        ctk.CTkOptionMenu(
            filter_bar,
            variable=self.stat_filter_var,
            values=["All Statuses", "Open", "Under Review", "Resolved", "Closed"],
            height=34,
            **Theme.option_menu_style(),
            command=lambda _v: self._apply_filters(),
        ).pack(side="left")

        self.columns = [
            {"key": "title", "title": "Summary / Title", "weight": 3, "anchor": "w"},
            {"key": "category", "title": "Category", "weight": 1, "anchor": "center"},
            {"key": "defect_group", "title": "Defect Group", "weight": 1, "anchor": "w"},
            {"key": "rpn_fmt", "title": "FMEA RPN", "weight": 1, "anchor": "center"},
            {"key": "severity", "title": "Severity", "weight": 1, "anchor": "center", "badge": True},
            {"key": "status", "title": "Status", "weight": 1, "anchor": "center", "badge": True},
            {"key": "created_at", "title": "Logged", "weight": 1, "anchor": "center"},
        ]
        actions = [
            {"icon": "Edit", "width": 52, "command": lambda r: self._open_edit_modal(r["_raw"])},
            {"icon": "Delete", "width": 58, "fg_color": Theme.DANGER_BG, "hover_color": "#FCA5A5", "text_color": Theme.DANGER_TEXT, "command": lambda r: self._delete_record(r["_raw"])},
        ]
        self.table = DataTable(tab, columns=self.columns, actions=actions, page_size=10, show_search=True, search_placeholder="Search audit title, RCA, defect group...")
        self.table.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_fmea_tab(self):
        cols = [
            {"key": "process_stage", "title": "Process Stage", "weight": 2, "anchor": "w"},
            {"key": "failure_mode", "title": "Failure Mode", "weight": 3, "anchor": "w"},
            {"key": "sod_fmt", "title": "S × O × D", "weight": 1, "anchor": "center"},
            {"key": "fmea_rpn", "title": "Initial RPN", "weight": 1, "anchor": "e"},
            {"key": "fmea_risk_tier", "title": "Risk Tier", "weight": 1, "anchor": "center", "badge": True},
            {"key": "residual_rpn_fmt", "title": "Residual RPN", "weight": 1, "anchor": "e"},
            {"key": "status", "title": "CAPA Status", "weight": 1, "anchor": "center", "badge": True},
        ]
        self.tbl_fmea = DataTable(self.tab_fmea, columns=cols, actions=[{"icon": "Edit", "width": 52, "command": lambda r: self._open_edit_modal(r["_raw"])}], page_size=10)
        self.tbl_fmea.pack(fill="both", expand=True, padx=10, pady=10)

    def _build_spc_tab(self):
        bar = ctk.CTkFrame(self.tab_spc, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=(6, 6))
        self.period_var = ctk.StringVar(value="weekly")
        ctk.CTkLabel(bar, text="Quality Report Period:", font=accessibility_manager.get_font(11, weight="bold")).pack(side="left", padx=(0, 6))
        ctk.CTkOptionMenu(bar, variable=self.period_var, values=["daily", "weekly", "monthly"], width=110, height=30, command=lambda _v: self.load_data()).pack(side="left", padx=(0, 14))
        self.metric_var = ctk.StringVar(value="refund_rate")
        ctk.CTkLabel(bar, text="SPC Metric:", font=accessibility_manager.get_font(11, weight="bold")).pack(side="left", padx=(0, 6))
        ctk.CTkOptionMenu(bar, variable=self.metric_var, values=["refund_rate", "clinical_events"], width=140, height=30, command=lambda _v: self.load_data()).pack(side="left")
        self.lbl_rep_summary = ctk.CTkLabel(bar, text="", font=accessibility_manager.get_font(11, weight="bold"), text_color=Theme.PRIMARY)
        self.lbl_rep_summary.pack(side="right")

        self.chart_spc = ChartCard(self.tab_spc, title="Statistical Process Control (SPC) Chart", subtitle="Live daily metric vs X-bar mean, UCL (+3σ) and LCL", height=250)
        self.chart_spc.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.lbl_recurring = ctk.CTkLabel(self.tab_spc, text="Recurring Defect Summary: —", font=accessibility_manager.get_font(11), text_color=Theme.TEXT_MUTED, anchor="w")
        self.lbl_recurring.pack(fill="x", padx=12, pady=(0, 8))

    def _build_csat_tab(self):
        bar = ctk.CTkFrame(self.tab_csat, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=(6, 4))
        self.lbl_csat_sum = ctk.CTkLabel(bar, text="Patient CSAT Summary: —", font=accessibility_manager.get_font(12, weight="bold"), text_color=Theme.PRIMARY)
        self.lbl_csat_sum.pack(side="left")

        cols = [
            {"key": "created_at", "title": "Date", "weight": 1, "anchor": "center"},
            {"key": "customer_name", "title": "Patient", "weight": 2, "anchor": "w"},
            {"key": "invoice_number", "title": "Invoice #", "weight": 2, "anchor": "w"},
            {"key": "overall_rating", "title": "Overall ★", "weight": 1, "anchor": "center"},
            {"key": "category", "title": "Category", "weight": 1, "anchor": "center"},
            {"key": "status", "title": "Status", "weight": 2, "anchor": "center", "badge": True},
            {"key": "comment", "title": "Comment", "weight": 3, "anchor": "w"},
        ]
        self.tbl_csat = DataTable(
            self.tab_csat,
            columns=cols,
            actions=[{"icon": "Respond", "width": 74, "fg_color": Theme.PRIMARY, "text_color": "#FFFFFF", "command": self._respond_csat}],
            page_size=10,
        )
        self.tbl_csat.pack(fill="both", expand=True, padx=10, pady=(4, 10))

    def load_data(self):
        period = self.period_var.get() if hasattr(self, "period_var") else "weekly"
        metric = self.metric_var.get() if hasattr(self, "metric_var") else "refund_rate"

        def _fetch():
            recs = self.api_client.list_tqm_records()
            kpis = self.api_client.get_tqm_kpis()
            rep = self.api_client.get_tqm_report(period=period)
            spc = self.api_client.get_tqm_spc(metric=metric, days=14)
            csat = self.api_client.list_tqm_feedback()
            return recs, kpis, rep, spc, csat

        run_in_background(_fetch, on_success=self._on_done, widget=self)

    def _on_done(self, result):
        self.records_list, kpis, rep, spc, csat = result
        self.card_accuracy.update_value(f"{kpis.get('billing_accuracy_percentage', 100.0)}%")
        self.card_expired.update_value(f"{kpis.get('expired_stock_percentage', 0.0)}%")
        self.card_near.update_value(f"{kpis.get('near_expiry_batches', 0)} lots")
        self.card_capa.update_value(f"{kpis.get('resolution_rate_percentage', 100.0)}%")
        self.lbl_count.configure(text=f"Audited {kpis.get('total_batches_audited', 0)} lots across {kpis.get('total_medicines_active', 0)} formulary products")

        self._apply_filters()

        fmea_rows = [
            {
                **r,
                "process_stage": r.get("process_stage") or r.get("category") or "General",
                "failure_mode": r.get("failure_mode") or r.get("title") or "",
                "sod_fmt": f"{r.get('fmea_severity')}×{r.get('fmea_occurrence')}×{r.get('fmea_detection')}",
                "residual_rpn_fmt": str(r.get("residual_rpn")) if r.get("residual_rpn") else "Unverified",
                "_raw": r,
            }
            for r in sorted((x for x in self.records_list if x.get("fmea_rpn")), key=lambda z: int(z.get("fmea_rpn") or 0), reverse=True)
        ]
        self.tbl_fmea.set_data(fmea_rows)

        if rep:
            self.lbl_rep_summary.configure(
                text=f"{rep['period'].title()}: {rep['transactions_audited']} sales | Return Rate {rep['sales_return_rate_pct']}% | Open CAPAs {rep['open_capas_total']} | Avg FMEA RPN {rep['fmea_average_rpn']}"
            )
            rec_str = ", ".join(f"{d['defect_group']} ({d['occurrences']})" for d in (rep.get("recurring_defects") or [])[:5]) or "None"
            self.lbl_recurring.configure(text=f"Recurring Defect Groups: {rec_str}")

        if spc and hasattr(self, "chart_spc"):
            pts = spc.get("points") or []
            def _draw_spc(fig, p):
                if not pts:
                    return False
                ax = fig.add_subplot(111)
                ax.set_facecolor(p["bg"])
                xs = list(range(len(pts)))
                ys = [pt["value"] for pt in pts]
                ax.plot(xs, ys, color=p["teal"], marker="o", linewidth=2, label=spc["metric"])
                ax.axhline(spc["x_bar"], color=p["blue"], linestyle="--", linewidth=1.2, label=f"X-bar={spc['x_bar']}")
                ax.axhline(spc["ucl"], color=p["red"], linestyle=":", linewidth=1.2, label=f"UCL={spc['ucl']}")
                ax.axhline(spc["lcl"], color=p["amber"], linestyle=":", linewidth=1.2, label=f"LCL={spc['lcl']}")
                ax.set_xticks(xs[::2])
                ax.set_xticklabels([pts[i]["label"] for i in xs[::2]], fontsize=8)
                ax.legend(fontsize=8, loc="upper left")
                ax.tick_params(colors=p["muted"], labelsize=8)
                return True
            self.chart_spc.render(_draw_spc, "No SPC process telemetry available yet.")

        if csat and hasattr(self, "tbl_csat"):
            cs = csat.get("summary") or {}
            self.lbl_csat_sum.configure(
                text=f"Responses: {cs.get('total_responses', 0)} | Avg CSAT: {cs.get('avg_overall_rating', 0)}★ | Satisfied (≥4★): {cs.get('csat_satisfied_pct', 0)}% | Auto-CAPAs: {cs.get('escalated_capa_count', 0)}"
            )
            self.tbl_csat.set_data([
                {**it, "invoice_number": it.get("invoice_number") or "General"}
                for it in (csat.get("items") or [])
            ])

    def _apply_filters(self):
        cat = self.cat_filter_var.get()
        stat = self.stat_filter_var.get()
        rows = []
        for r in self.records_list:
            if cat != "All Categories" and r.get("category") != cat:
                continue
            if stat != "All Statuses" and r.get("status") != stat:
                continue
            rows.append({
                **r,
                "defect_group": r.get("defect_group") or "—",
                "rpn_fmt": str(r.get("fmea_rpn")) if r.get("fmea_rpn") else "—",
                "_raw": r,
            })
        self.table.set_data(rows)

    def _respond_csat(self, row: Dict[str, Any]):
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title("Respond to Patient CSAT / Complaint")
        win.geometry("430x250")
        Theme.style_modal(win)
        win.grab_set()
        box = ctk.CTkFrame(win, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=18, pady=14)
        ctk.CTkLabel(box, text=f"Patient: {row.get('customer_name')} ({row.get('overall_rating')}★)", font=accessibility_manager.get_font(13, weight="bold")).pack(anchor="w", pady=(0, 6))
        txt = ctk.CTkTextbox(box, height=90)
        txt.pack(fill="x", pady=(0, 8))
        lbl_e = ctk.CTkLabel(box, text="", text_color=Theme.DANGER_TEXT, font=accessibility_manager.get_font(10))
        lbl_e.pack(anchor="w")

        def _send():
            try:
                self.api_client.respond_tqm_feedback(row["id"], txt.get("1.0", "end").strip())
                win.destroy()
                self.load_data()
            except Exception as exc:
                lbl_e.configure(text=str(exc).replace("RuntimeError: ", "")[:75])

        ctk.CTkButton(box, text="Send Resolution & Close", height=34, fg_color=Theme.PRIMARY, command=_send).pack(fill="x")

    def _open_add_modal(self):
        TQMRecordModal(self.winfo_toplevel(), self.api_client, on_success=self.load_data)

    def _open_edit_modal(self, record):
        TQMRecordModal(self.winfo_toplevel(), self.api_client, record=record, on_success=self.load_data)

    def _delete_record(self, record):
        ConfirmDialog(
            self.winfo_toplevel(),
            title="Delete Quality Record",
            message=f"Are you sure you want to remove audit record '{record['title']}'?",
            confirm_text="Delete",
            is_destructive=True,
            on_confirm=lambda: run_in_background(
                lambda: self.api_client.delete_tqm_record(record["id"]),
                on_success=lambda _: self.load_data()
            )
        )
