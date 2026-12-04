from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id, normalize_role
from app.models.user import User
from app.services.customer_service import CustomerService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/customers", tags=["Customers & Patients"])


class CustomerCreateRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    patient_code: Optional[str] = None
    date_of_birth: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    emergency_contact: Optional[str] = None
    medical_history: Optional[str] = None
    allergies: Optional[str] = None
    is_active: Optional[bool] = True


@router.get("")
def list_customers(
    search: Optional[str] = None,
    include_inactive: bool = False,
    current_user: User = Depends(require_permission("customers:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    include_clinical = normalize_role(current_user.role) != "cashier"
    return svc.list_customers(
        search=search,
        pharmacy_id=p_id,
        include_inactive=include_inactive,
        include_clinical=include_clinical,
    )


@router.get("/{customer_id}/profile")
def get_patient_profile(
    customer_id: str,
    current_user: User = Depends(require_permission("customers:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    include_clinical = normalize_role(current_user.role) != "cashier"
    try:
        return svc.get_patient_profile(customer_id, pharmacy_id=p_id, include_clinical=include_clinical)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.patch("/{customer_id}/archive")
def archive_customer(
    customer_id: str,
    current_user: User = Depends(require_permission("customers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    try:
        return svc.archive_customer(customer_id, actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("")
def create_customer(
    req: CustomerCreateRequest,
    current_user: User = Depends(require_permission("customers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    include_clinical = normalize_role(current_user.role) != "cashier"
    try:
        return svc.create_customer(
            req.model_dump(),
            actor=current_user.username,
            pharmacy_id=p_id,
            include_clinical=include_clinical,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/{customer_id}")
def update_customer(
    customer_id: str,
    req: CustomerCreateRequest,
    current_user: User = Depends(require_permission("customers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    try:
        return svc.update_customer(customer_id, req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/{customer_id}")
def delete_customer(
    customer_id: str,
    current_user: User = Depends(require_permission("customers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    try:
        svc.delete_customer(customer_id, actor=current_user.username, pharmacy_id=p_id)
        return {"status": "success", "message": "Customer deleted"}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        msg = str(e)
        code = status.HTTP_400_BAD_REQUEST if "Cannot delete" in msg else status.HTTP_404_NOT_FOUND
        raise HTTPException(status_code=code, detail=msg)
