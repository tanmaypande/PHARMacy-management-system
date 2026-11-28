from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_roles, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.pharmacist_service import PharmacistService

router = APIRouter(prefix="/api/v1/pharmacist", tags=["Pharmacist Panel"])


class VerifyRxRequest(BaseModel):
    dispensing_notes: str = "Verified for clinical accuracy and safe dosage."


class RejectRxRequest(BaseModel):
    reason: str


@router.get("/dashboard")
def get_dashboard(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = PharmacistService(db)
    return svc.get_dashboard_metrics(str(p_id) if p_id else None)


@router.get("/prescriptions")
def list_prescriptions(
    pharmacy_id: Optional[str] = None,
    status: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = PharmacistService(db)
    return svc.list_prescriptions(pharmacy_id=str(p_id) if p_id else None, status=status)


@router.post("/prescriptions/{prescription_id}/verify")
def verify_prescription(
    prescription_id: str,
    req: VerifyRxRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PharmacistService(db)
    try:
        return svc.verify_prescription(
            prescription_id,
            req.dispensing_notes,
            pharmacist_username=current_user.username,
            pharmacy_id=p_id
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/prescriptions/{prescription_id}/reject")
def reject_prescription(
    prescription_id: str,
    req: RejectRxRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PharmacistService(db)
    try:
        return svc.reject_prescription(
            prescription_id,
            req.reason,
            pharmacist_username=current_user.username,
            pharmacy_id=p_id
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/prescriptions/{prescription_id}/dispense")
def dispense_prescription(
    prescription_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PharmacistService(db)
    try:
        return svc.dispense_prescription(
            prescription_id,
            pharmacist_username=current_user.username,
            pharmacy_id=p_id
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/patient-history/{customer_id}")
def get_patient_history(
    customer_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PharmacistService(db)
    try:
        return svc.get_patient_medication_history(customer_id, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
