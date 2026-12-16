from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_roles, normalize_role
from app.models.user import User
from app.services.supplier_portal_service import SupplierPortalService
from app.services.purchase_order_service import PurchaseOrderService

router = APIRouter(prefix="/api/v1/supplier-portal", tags=["Supplier Portal"])


class RespondPORequest(BaseModel):
    status: str
    quotation_notes: str = ""


def _resolve_supplier_id(current_user: User, requested_supplier_id: Optional[str]) -> Optional[str]:
    if normalize_role(current_user.role) == "super_admin":
        return requested_supplier_id
    if not current_user.supplier_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not linked to a supplier profile.")
    if requested_supplier_id and str(requested_supplier_id) != str(current_user.supplier_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-supplier access denied.")
    return str(current_user.supplier_id)


@router.get("/dashboard")
def get_dashboard(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "supplier")),
    db: Session = Depends(get_db)
):
    s_id = _resolve_supplier_id(current_user, supplier_id)
    svc = SupplierPortalService(db)
    return svc.get_dashboard_metrics(s_id)


@router.get("/orders")
def list_orders(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "supplier")),
    db: Session = Depends(get_db)
):
    s_id = _resolve_supplier_id(current_user, supplier_id)
    svc = SupplierPortalService(db)
    return svc.list_orders(s_id)


@router.post("/orders/{po_id}/respond")
def respond_to_order(
    po_id: str,
    req: RespondPORequest,
    current_user: User = Depends(require_roles("super_admin", "supplier")),
    db: Session = Depends(get_db)
):
    s_uuid = None if normalize_role(current_user.role) == "super_admin" else current_user.supplier_id
    svc = PurchaseOrderService(db)
    try:
        return svc.supplier_respond_order(
            po_id,
            req.status,
            req.quotation_notes,
            actor_username=current_user.username,
            supplier_id=s_uuid
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/catalog")
def get_supplied_catalog(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "supplier")),
    db: Session = Depends(get_db)
):
    s_id = _resolve_supplier_id(current_user, supplier_id)
    svc = SupplierPortalService(db)
    return svc.get_supplied_catalog(s_id)


@router.get("/payments")
def get_payment_ledger(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "supplier")),
    db: Session = Depends(get_db)
):
    s_id = _resolve_supplier_id(current_user, supplier_id)
    svc = SupplierPortalService(db)
    return svc.get_payment_ledger(s_id)


@router.get("/scorecard")
def get_my_supplier_scorecard(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "supplier")),
    db: Session = Depends(get_db),
):
    from app.services.supplier_service import SupplierService
    s_id = _resolve_supplier_id(current_user, supplier_id)
    if not s_id:
        raise HTTPException(status_code=400, detail="Supplier ID required.")
    return SupplierService(db).get_supplier_scorecard(s_id)
