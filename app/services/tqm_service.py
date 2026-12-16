"""
Complete Total Quality Management (TQM) Service:
- Incident, Quality Audit & CAPA tracking with Root Cause Analysis (RCA), 5-Whys & recurring defect groups
- Process FMEA tracking with S * O * D RPN calculations and verified residual RPN
- Daily / Weekly / Monthly quality summary reports
- Statistical Process Control (SPC X-bar, UCL, LCL) charts computed from live PostgreSQL transactions
"""
import json
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.clinical import ClinicalSafetyLog
from app.models.feedback import CustomerFeedback
from app.models.procurement import CycleCountItem, PurchaseReturn
from app.models.sale import Sale, SalesReturn
from app.models.tqm import TQMRecord
from app.models.user import AuditLog
from app.repositories.audit_repository import AuditRepository
from app.repositories.tqm_repository import TQMRepository


def _parse_sod(val: Optional[int], label: str) -> Optional[int]:
    if val is None or str(val).strip() == "":
        return None
    n = int(val)
    if not (1 <= n <= 10):
        raise ValueError(f"{label} must be between 1 and 10.")
    return n


class TQMService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = TQMRepository(db)
        self.audit = AuditRepository(db)

    @staticmethod
    def _serialize(r: TQMRecord) -> Dict[str, Any]:
        five_whys: List[Any] = []
        if getattr(r, "five_whys_json", None):
            try:
                five_whys = json.loads(r.five_whys_json)
            except Exception:
                five_whys = []
        rpn = getattr(r, "fmea_rpn", None)
        sev = getattr(r, "fmea_severity", None)
        risk_tier = (
            "Critical" if (rpn and rpn >= 200) or (sev and sev >= 9)
            else ("High" if rpn and rpn >= 100
            else ("Medium" if rpn and rpn >= 40
            else ("Low" if rpn else "N/A")))
        )
        return {
            "id": str(r.id),
            "title": r.title,
            "category": r.category,
            "severity": r.severity,
            "status": r.status,
            "description": r.description,
            "action_plan": r.action_plan,
            "process_stage": getattr(r, "process_stage", None) or "",
            "root_cause": getattr(r, "root_cause", None) or "",
            "five_whys": five_whys,
            "defect_group": getattr(r, "defect_group", None) or "",
            "failure_mode": getattr(r, "failure_mode", None) or "",
            "fmea_severity": getattr(r, "fmea_severity", None),
            "fmea_occurrence": getattr(r, "fmea_occurrence", None),
            "fmea_detection": getattr(r, "fmea_detection", None),
            "fmea_rpn": rpn,
            "fmea_risk_tier": risk_tier,
            "residual_severity": getattr(r, "residual_severity", None),
            "residual_occurrence": getattr(r, "residual_occurrence", None),
            "residual_detection": getattr(r, "residual_detection", None),
            "residual_rpn": getattr(r, "residual_rpn", None),
            "capa_verification_notes": getattr(r, "capa_verification_notes", None) or "",
            "reported_by": r.reported_by,
            "resolved_by": r.resolved_by,
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M"),
            "updated_at": r.updated_at.strftime("%Y-%m-%d %H:%M"),
        }

    def list_records(
        self,
        category: Optional[str] = None,
        status: Optional[str] = None,
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> List[Dict[str, Any]]:
        records = self.repo.list_records(category=category, status=status, pharmacy_id=pharmacy_id)
        return [self._serialize(r) for r in records]

    def _apply_fmea_and_rca(self, rec: TQMRecord, data: Dict[str, Any]) -> None:
        if "process_stage" in data:
            rec.process_stage = (data.get("process_stage") or "").strip() or None
        if "root_cause" in data:
            rec.root_cause = (data.get("root_cause") or "").strip() or None
        if "defect_group" in data:
            rec.defect_group = (data.get("defect_group") or "").strip() or None
        if "failure_mode" in data:
            rec.failure_mode = (data.get("failure_mode") or "").strip() or None
        if "capa_verification_notes" in data:
            rec.capa_verification_notes = (data.get("capa_verification_notes") or "").strip() or None

        if "five_whys" in data and data.get("five_whys") is not None:
            whys = [str(w).strip() for w in (data.get("five_whys") or []) if str(w).strip()]
            rec.five_whys_json = json.dumps(whys[:5])

        s = _parse_sod(data.get("fmea_severity"), "FMEA Severity") if "fmea_severity" in data else getattr(rec, "fmea_severity", None)
        o = _parse_sod(data.get("fmea_occurrence"), "FMEA Occurrence") if "fmea_occurrence" in data else getattr(rec, "fmea_occurrence", None)
        d = _parse_sod(data.get("fmea_detection"), "FMEA Detection") if "fmea_detection" in data else getattr(rec, "fmea_detection", None)
        if any(v is not None for v in (s, o, d)):
            if not all(v is not None for v in (s, o, d)):
                raise ValueError("Provide all three FMEA scores (Severity, Occurrence, Detection: 1–10) to calculate RPN.")
            rec.fmea_severity, rec.fmea_occurrence, rec.fmea_detection = s, o, d
            rec.fmea_rpn = int(s) * int(o) * int(d)

        rs = _parse_sod(data.get("residual_severity"), "Residual Severity") if "residual_severity" in data else getattr(rec, "residual_severity", None)
        ro = _parse_sod(data.get("residual_occurrence"), "Residual Occurrence") if "residual_occurrence" in data else getattr(rec, "residual_occurrence", None)
        rd = _parse_sod(data.get("residual_detection"), "Residual Detection") if "residual_detection" in data else getattr(rec, "residual_detection", None)
        if any(v is not None for v in (rs, ro, rd)):
            if not all(v is not None for v in (rs, ro, rd)):
                raise ValueError("Provide all three Residual S, O, D scores (1–10) when logging verified residual risk.")
            rec.residual_severity, rec.residual_occurrence, rec.residual_detection = rs, ro, rd
            rec.residual_rpn = int(rs) * int(ro) * int(rd)

    def create_record(
        self,
        data: Dict[str, Any],
        actor: str = "Quality Auditor",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        title = (data.get("title") or "").strip()
        desc = (data.get("description") or "").strip()
        if not title:
            raise ValueError("Record title is required.")
        if not desc:
            raise ValueError("Description / Incident details are required.")

        record = TQMRecord(
            pharmacy_id=pharmacy_id,
            title=title,
            category=data.get("category", "Audit"),
            severity=data.get("severity", "Medium"),
            status=data.get("status", "Open"),
            description=desc,
            action_plan=data.get("action_plan"),
            reported_by=data.get("reported_by") or actor,
        )
        self._apply_fmea_and_rca(record, data)
        created = self.repo.create(record)
        self.audit.log_action(
            actor,
            "CREATE_TQM_RECORD",
            "TQMRecord",
            str(created.id),
            f"Logged {created.category}: {created.title}" + (f" (RPN={created.fmea_rpn})" if created.fmea_rpn else ""),
            pharmacy_id=pharmacy_id,
        )
        return self._serialize(created)

    def update_record(
        self,
        record_id: str,
        data: Dict[str, Any],
        actor: str = "Quality Auditor",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        rec = self.repo.get_by_id(uuid.UUID(record_id))
        if not rec:
            raise ValueError("TQM record not found.")
        if pharmacy_id is not None and rec.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: TQM record belongs to a different pharmacy.")

        if "title" in data and (data["title"] or "").strip():
            rec.title = data["title"].strip()
        if "category" in data:
            rec.category = data["category"]
        if "severity" in data:
            rec.severity = data["severity"]
        if "status" in data:
            rec.status = data["status"]
            if rec.status in ("Resolved", "Closed"):
                rec.resolved_by = actor
        if "description" in data and (data["description"] or "").strip():
            rec.description = data["description"].strip()
        if "action_plan" in data:
            rec.action_plan = data["action_plan"]
        self._apply_fmea_and_rca(rec, data)

        updated = self.repo.update(rec)
        self.audit.log_action(
            actor,
            "UPDATE_TQM_RECORD",
            "TQMRecord",
            str(updated.id),
            f"Updated {updated.category} status to {updated.status}",
            pharmacy_id=updated.pharmacy_id,
        )
        return self._serialize(updated)

    def delete_record(
        self,
        record_id: str,
        actor: str = "Quality Auditor",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> None:
        rec = self.repo.get_by_id(uuid.UUID(record_id))
        if not rec:
            raise ValueError("TQM record not found.")
        if pharmacy_id is not None and rec.pharmacy_id != pharmacy_id:
            raise PermissionError("Access denied: TQM record belongs to a different pharmacy.")
        p_id = rec.pharmacy_id
        title = rec.title
        self.repo.delete(rec)
        self.audit.log_action(actor, "DELETE_TQM_RECORD", "TQMRecord", record_id, f"Deleted record {title}", pharmacy_id=p_id)

    def get_quality_dashboard_kpis(self, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        return self.repo.calculate_actual_kpis(pharmacy_id=pharmacy_id)

    def get_quality_report(
        self,
        *,
        period: str = "weekly",
        pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        p_norm = (period or "weekly").strip().lower()
        days = 1 if p_norm == "daily" else (30 if p_norm == "monthly" else 7)
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        sales_q = self.db.query(Sale).filter(Sale.created_at >= cutoff)
        ret_q = self.db.query(SalesReturn).filter(SalesReturn.created_at >= cutoff)
        clin_q = self.db.query(ClinicalSafetyLog).filter(ClinicalSafetyLog.created_at >= cutoff)
        tqm_q = self.db.query(TQMRecord)
        fb_q = self.db.query(CustomerFeedback).filter(CustomerFeedback.created_at >= cutoff)
        pr_q = self.db.query(PurchaseReturn).filter(PurchaseReturn.created_at >= cutoff)

        if pharmacy_id is not None:
            sales_q = sales_q.filter(Sale.pharmacy_id == pharmacy_id)
            ret_q = ret_q.filter(SalesReturn.pharmacy_id == pharmacy_id)
            clin_q = clin_q.filter(ClinicalSafetyLog.pharmacy_id == pharmacy_id)
            tqm_q = tqm_q.filter(TQMRecord.pharmacy_id == pharmacy_id)
            fb_q = fb_q.filter(CustomerFeedback.pharmacy_id == pharmacy_id)
            pr_q = pr_q.filter(PurchaseReturn.pharmacy_id == pharmacy_id)

        sales = sales_q.all()
        returns = ret_q.all()
        clin_logs = clin_q.all()
        all_tqm = tqm_q.all()
        period_tqm = [r for r in all_tqm if r.created_at >= cutoff]
        feedbacks = fb_q.all()
        pur_returns = pr_q.all()

        n_sales = len(sales)
        n_ret = len(returns)
        defect_rate_pct = round((n_ret / max(1, n_sales)) * 100.0, 2)
        overrides_cnt = sum(1 for c in clin_logs if c.action_taken == "OVERRIDDEN")
        blocked_cnt = sum(1 for c in clin_logs if c.action_taken == "BLOCKED")

        # Recurring defect groups across all TQM records
        defect_counts: Dict[str, int] = {}
        for r in all_tqm:
            dg = (getattr(r, "defect_group", None) or r.category or "General").strip()
            defect_counts[dg] = defect_counts.get(dg, 0) + 1
        recurring = [
            {"defect_group": k, "occurrences": v}
            for k, v in sorted(defect_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        # FMEA risk summary
        fmea_items = [self._serialize(r) for r in all_tqm if getattr(r, "fmea_rpn", None)]
        fmea_items.sort(key=lambda x: int(x["fmea_rpn"] or 0), reverse=True)
        avg_rpn = round(sum(int(x["fmea_rpn"]) for x in fmea_items) / len(fmea_items), 1) if fmea_items else 0.0

        avg_csat = round(sum(f.overall_rating for f in feedbacks) / len(feedbacks), 2) if feedbacks else 0.0

        return {
            "period": p_norm,
            "period_days": days,
            "kpis": self.get_quality_dashboard_kpis(pharmacy_id=pharmacy_id),
            "transactions_audited": n_sales,
            "sales_returns_count": n_ret,
            "sales_return_rate_pct": defect_rate_pct,
            "purchase_returns_count": len(pur_returns),
            "clinical_safety_blocks": blocked_cnt,
            "clinical_overrides": overrides_cnt,
            "tqm_records_logged_in_period": len(period_tqm),
            "open_capas_total": sum(1 for r in all_tqm if r.status in ("Open", "Under Review")),
            "resolved_capas_total": sum(1 for r in all_tqm if r.status in ("Resolved", "Closed")),
            "fmea_items_count": len(fmea_items),
            "fmea_average_rpn": avg_rpn,
            "top_fmea_risks": fmea_items[:15],
            "recurring_defects": recurring[:50],
            "csat_responses": len(feedbacks),
            "csat_average_rating": avg_csat,
        }

    def get_spc_control_chart(
        self,
        *,
        pharmacy_id: Optional[uuid.UUID] = None,
        metric: str = "refund_rate",
        days: int = 14,
    ) -> Dict[str, Any]:
        """Computes real daily SPC control limits (X-bar, UCL, LCL) from live PostgreSQL records."""
        days = max(5, min(int(days or 14), 60))
        today = date.today()
        day_list = [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
        cutoff = datetime.combine(day_list[0], datetime.min.time(), tzinfo=timezone.utc)

        sales_q = self.db.query(Sale).filter(Sale.created_at >= cutoff)
        ret_q = self.db.query(SalesReturn).filter(SalesReturn.created_at >= cutoff)
        clin_q = self.db.query(ClinicalSafetyLog).filter(ClinicalSafetyLog.created_at >= cutoff)
        if pharmacy_id is not None:
            sales_q = sales_q.filter(Sale.pharmacy_id == pharmacy_id)
            ret_q = ret_q.filter(SalesReturn.pharmacy_id == pharmacy_id)
            clin_q = clin_q.filter(ClinicalSafetyLog.pharmacy_id == pharmacy_id)

        sales_by_day: Dict[date, int] = {}
        for s in sales_q.all():
            d = s.created_at.date()
            sales_by_day[d] = sales_by_day.get(d, 0) + 1

        ret_by_day: Dict[date, int] = {}
        for r in ret_q.all():
            d = r.created_at.date()
            ret_by_day[d] = ret_by_day.get(d, 0) + 1

        clin_by_day: Dict[date, int] = {}
        for c in clin_q.all():
            if c.action_taken in ("BLOCKED", "OVERRIDDEN"):
                d = c.created_at.date()
                clin_by_day[d] = clin_by_day.get(d, 0) + 1

        points = []
        values = []
        m_key = (metric or "refund_rate").strip().lower()
        for d in day_list:
            n_s = sales_by_day.get(d, 0)
            if m_key == "clinical_events":
                val = float(clin_by_day.get(d, 0))
            else:
                val = round((ret_by_day.get(d, 0) / n_s) * 100.0, 2) if n_s > 0 else 0.0
            values.append(val)
            points.append({"date": d.isoformat(), "label": d.strftime("%m-%d"), "value": val, "sample_size": n_s})

        mean_val = sum(values) / len(values) if values else 0.0
        var = sum((v - mean_val) ** 2 for v in values) / max(1, len(values) - 1) if len(values) > 1 else 0.0
        sigma = math.sqrt(var)
        ucl = round(mean_val + 3.0 * sigma, 2)
        lcl = round(max(0.0, mean_val - 3.0 * sigma), 2)
        x_bar = round(mean_val, 2)

        for pt in points:
            pt["out_of_control"] = (pt["value"] > ucl and ucl > 0) or (pt["value"] < lcl)

        return {
            "metric": m_key,
            "window_days": days,
            "x_bar": x_bar,
            "sigma": round(sigma, 2),
            "ucl": ucl,
            "lcl": lcl,
            "out_of_control_count": sum(1 for pt in points if pt["out_of_control"]),
            "points": points,
        }
