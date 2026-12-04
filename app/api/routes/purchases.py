from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.purchase_service import PurchaseService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/purchases", tags=["Purchases & Inbound Invoices"])


class PurchaseItemPayload(BaseModel):
    medicine_id: str
    batch_number: str
    quantity: int
    unit_cost: float
    selling_price: Optional[float] = None
    expiry_date: Optional[str] = None


class PurchaseCreatePayload(BaseModel):
    supplier_id: str
    invoice_number: Optional[str] = None
    notes: Optional[str] = None
    payment_status: Optional[str] = None
    amount_paid: Optional[float] = None
    items: List[PurchaseItemPayload]


class PurchasePaymentPayload(BaseModel):
    amount: float


@router.get("")
def list_purchases(
    current_user: User = Depends(require_permission("purchases:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PurchaseService(db)
    return svc.list_purchases(pharmacy_id=p_id)


@router.post("")
def create_purchase(
    req: PurchaseCreatePayload,
    current_user: User = Depends(require_permission("purchases:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PurchaseService(db)
    try:
        return svc.create_purchase(req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{purchase_id}/payment")
def record_purchase_payment(
    purchase_id: str,
    req: PurchasePaymentPayload,
    current_user: User = Depends(require_permission("purchases:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PurchaseService(db)
    try:
        return svc.record_payment(purchase_id, req.amount, actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
