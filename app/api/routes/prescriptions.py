from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.prescription_service import PrescriptionService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/prescriptions", tags=["Prescriptions"])


class PrescriptionCreateRequest(BaseModel):
    customer_id: str
    doctor_name: str
    doctor_license: Optional[str] = None
    prescription_date: Optional[str] = None
    diagnosis: Optional[str] = None
    medicine_name: Optional[str] = None
    strength: Optional[str] = None
    dosage_instructions: Optional[str] = None
    frequency: Optional[str] = None
    duration: Optional[str] = None
    quantity_prescribed: Optional[int] = None
    refills_allowed: int = 0
    expiry_date: Optional[str] = None
    notes: Optional[str] = None


@router.get("")
def list_prescriptions(
    customer_id: Optional[str] = None,
    current_user: User = Depends(require_permission("prescriptions:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PrescriptionService(db)
    return svc.list_prescriptions(customer_id=customer_id, pharmacy_id=p_id)


@router.post("")
def create_prescription(
    req: PrescriptionCreateRequest,
    current_user: User = Depends(require_permission("prescriptions:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PrescriptionService(db)
    try:
        return svc.create_prescription(req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/{prescription_id}")
def delete_prescription(
    prescription_id: str,
    current_user: User = Depends(require_permission("prescriptions:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PrescriptionService(db)
    try:
        svc.delete_prescription(prescription_id, actor=current_user.username, pharmacy_id=p_id)
        return {"status": "success", "message": "Prescription deleted"}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
