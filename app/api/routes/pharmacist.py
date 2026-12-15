from typing import List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
import uuid
from app.core.database import get_db
from app.core.permissions import require_roles, resolve_tenant_pharmacy_id
from app.models.medicine import Medicine
from app.models.user import User
from app.services.clinical_service import ClinicalSafetyService
from app.services.pharmacist_service import PharmacistService

router = APIRouter(prefix="/api/v1/pharmacist", tags=["Pharmacist Panel"])


class VerifyRxRequest(BaseModel):
    dispensing_notes: str = "Verified for clinical accuracy and safe dosage."
    override_clinical: bool = False
    override_reason: Optional[str] = None


class RejectRxRequest(BaseModel):
    reason: str


class ClinicalCheckRequest(BaseModel):
    customer_id: Optional[str] = None
    medicine_ids: List[str] = []
    medicine_names: List[str] = []
    prescription_id: Optional[str] = None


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
            pharmacy_id=p_id,
            override_clinical=req.override_clinical,
            override_reason=req.override_reason,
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


@router.get("/prescriptions/{prescription_id}/clinical-check")
def check_prescription_clinical_safety(
    prescription_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PharmacistService(db)
    try:
        return svc.run_clinical_check_for_rx(prescription_id, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/clinical-check")
def run_pos_clinical_check(
    req: ClinicalCheckRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    cust_uuid = None
    if req.customer_id:
        try:
            cust_uuid = uuid.UUID(req.customer_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid customer_id")
    meds = []
    for mid in req.medicine_ids:
        try:
            m = db.get(Medicine, uuid.UUID(mid))
            if m and (p_id is None or m.pharmacy_id == p_id):
                meds.append(m)
        except ValueError:
            pass
    rx_obj = None
    if req.prescription_id:
        from app.models.prescription import Prescription
        try:
            rx_obj = db.get(Prescription, uuid.UUID(req.prescription_id))
        except ValueError:
            rx_obj = None
    svc = ClinicalSafetyService(db)
    try:
        return svc.evaluate_clinical_safety(
            pharmacy_id=p_id,
            customer_id=cust_uuid,
            medicines=meds,
            extra_medicine_names=req.medicine_names,
            prescription=rx_obj,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.get("/interactions")
def list_drug_interactions(
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    return ClinicalSafetyService(db).list_interactions()


@router.get("/clinical-logs")
def list_clinical_safety_logs(
    customer_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=300),
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    cust_uuid = uuid.UUID(customer_id) if customer_id else None
    return ClinicalSafetyService(db).list_clinical_logs(pharmacy_id=p_id, customer_id=cust_uuid, limit=limit)
