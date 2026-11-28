from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.customer_service import CustomerService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/customers", tags=["Customers & Patients"])


class CustomerCreateRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None


@router.get("")
def list_customers(
    search: Optional[str] = None,
    current_user: User = Depends(require_permission("customers:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    return svc.list_customers(search=search, pharmacy_id=p_id)


@router.post("")
def create_customer(
    req: CustomerCreateRequest,
    current_user: User = Depends(require_permission("customers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = CustomerService(db)
    try:
        return svc.create_customer(req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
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
