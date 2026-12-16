from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import Any, List, Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.tqm_service import TQMService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/tqm", tags=["Total Quality Management (TQM)"])


class TQMRecordCreate(BaseModel):
    title: str
    category: str = "Audit"
    severity: str = "Medium"
    status: str = "Open"
    description: str
    action_plan: Optional[str] = None
    reported_by: Optional[str] = None
    process_stage: Optional[str] = None
    root_cause: Optional[str] = None
    five_whys: Optional[List[str]] = None
    defect_group: Optional[str] = None
    failure_mode: Optional[str] = None
    fmea_severity: Optional[int] = None
    fmea_occurrence: Optional[int] = None
    fmea_detection: Optional[int] = None
    residual_severity: Optional[int] = None
    residual_occurrence: Optional[int] = None
    residual_detection: Optional[int] = None
    capa_verification_notes: Optional[str] = None


@router.get("/records")
def list_records(
    category: Optional[str] = None,
    status: Optional[str] = None,
    current_user: User = Depends(require_permission("tqm:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = TQMService(db)
    return svc.list_records(category=category, status=status, pharmacy_id=p_id)


@router.post("/records")
def create_record(
    req: TQMRecordCreate,
    current_user: User = Depends(require_permission("tqm:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = TQMService(db)
    try:
        return svc.create_record(req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/records/{record_id}")
def update_record(
    record_id: str,
    req: TQMRecordCreate,
    current_user: User = Depends(require_permission("tqm:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = TQMService(db)
    try:
        return svc.update_record(record_id, req.model_dump(exclude_unset=True), actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/records/{record_id}")
def delete_record(
    record_id: str,
    current_user: User = Depends(require_permission("tqm:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = TQMService(db)
    try:
        svc.delete_record(record_id, actor=current_user.username, pharmacy_id=p_id)
        return {"status": "success", "message": "Record deleted"}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/kpis")
def get_kpis(
    current_user: User = Depends(require_permission("tqm:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = TQMService(db)
    return svc.get_quality_dashboard_kpis(pharmacy_id=p_id)


@router.get("/reports")
def get_quality_report(
    period: str = Query("weekly", description="daily | weekly | monthly"),
    current_user: User = Depends(require_permission("tqm:read")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return TQMService(db).get_quality_report(period=period, pharmacy_id=p_id)


@router.get("/spc")
def get_spc_chart(
    metric: str = Query("refund_rate", description="refund_rate | clinical_events"),
    days: int = Query(14, ge=5, le=60),
    current_user: User = Depends(require_permission("tqm:read")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return TQMService(db).get_spc_control_chart(pharmacy_id=p_id, metric=metric, days=days)


class FeedbackResponsePayload(BaseModel):
    staff_response: str


@router.get("/feedback")
def list_tqm_feedback(
    escalated_only: bool = False,
    current_user: User = Depends(require_permission("tqm:read")),
    db: Session = Depends(get_db),
):
    from app.services.feedback_service import FeedbackService
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = FeedbackService(db)
    return {
        "summary": svc.get_csat_summary(pharmacy_id=p_id),
        "items": svc.list_feedback(pharmacy_id=p_id, escalated_only=escalated_only),
    }


@router.post("/feedback/{feedback_id}/respond")
def respond_tqm_feedback(
    feedback_id: str,
    req: FeedbackResponsePayload,
    current_user: User = Depends(require_permission("tqm:write")),
    db: Session = Depends(get_db),
):
    from app.services.feedback_service import FeedbackService
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return FeedbackService(db).respond_feedback(
            feedback_id,
            req.staff_response,
            pharmacy_id=p_id,
            actor_username=current_user.username,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
