from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.supplier_service import SupplierService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/suppliers", tags=["Suppliers"])


class SupplierCreateRequest(BaseModel):
    name: str
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    drug_license_number: Optional[str] = None
    is_active: bool = True


@router.get("")
def list_suppliers(
    search: Optional[str] = None,
    current_user: User = Depends(require_permission("suppliers:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = SupplierService(db)
    return svc.list_suppliers(search=search, pharmacy_id=p_id)


@router.post("")
def create_supplier(
    req: SupplierCreateRequest,
    current_user: User = Depends(require_permission("suppliers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = SupplierService(db)
    try:
        return svc.create_supplier(req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/{supplier_id}")
def update_supplier(
    supplier_id: str,
    req: SupplierCreateRequest,
    current_user: User = Depends(require_permission("suppliers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = SupplierService(db)
    try:
        return svc.update_supplier(supplier_id, req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/{supplier_id}")
def delete_supplier(
    supplier_id: str,
    current_user: User = Depends(require_permission("suppliers:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = SupplierService(db)
    try:
        svc.delete_supplier(supplier_id, actor=current_user.username, pharmacy_id=p_id)
        return {"status": "success", "message": "Supplier deleted"}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/{supplier_id}/ledger")
def get_supplier_ledger(
    supplier_id: str,
    current_user: User = Depends(require_permission("suppliers:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = SupplierService(db)
    try:
        return svc.get_supplier_ledger(supplier_id, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/{supplier_id}/scorecard")
def get_supplier_scorecard(
    supplier_id: str,
    current_user: User = Depends(require_permission("suppliers:read")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = SupplierService(db)
    try:
        return svc.get_supplier_scorecard(supplier_id, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
