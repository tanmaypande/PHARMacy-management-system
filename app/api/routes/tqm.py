from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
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
        return svc.update_record(record_id, req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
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
