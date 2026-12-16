from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.core.permissions import normalize_role, require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.purchase_service import PurchaseService
from app.services.procurement_service import PurchaseReturnService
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
    owner_exception_approval: bool = False
    exception_reason: Optional[str] = None
    items: List[PurchaseItemPayload]


class PurchaseReturnItemPayload(BaseModel):
    batch_id: str
    quantity: int
    unit_cost: Optional[float] = None
    condition: Optional[str] = None


class PurchaseReturnCreatePayload(BaseModel):
    supplier_id: str
    purchase_id: Optional[str] = None
    reason_category: str = "Damaged"
    notes: Optional[str] = None
    items: List[PurchaseReturnItemPayload]


class PurchasePaymentPayload(BaseModel):
    amount: float
    payment_reference: Optional[str] = None


@router.get("/returns")
def list_purchase_returns(
    current_user: User = Depends(require_permission("purchases:read")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return PurchaseReturnService(db).list_purchase_returns(pharmacy_id=p_id)


@router.post("/returns", status_code=status.HTTP_201_CREATED)
def create_purchase_return(
    req: PurchaseReturnCreatePayload,
    current_user: User = Depends(require_permission("purchases:write")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PurchaseReturnService(db)
    try:
        return svc.create_purchase_return(
            supplier_id=req.supplier_id,
            purchase_id=req.purchase_id,
            reason_category=req.reason_category,
            notes=req.notes,
            items=[it.model_dump() for it in req.items],
            pharmacy_id=p_id,
            actor_username=current_user.username,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/debit-notes")
def list_debit_notes(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(require_permission("purchases:read")),
    db: Session = Depends(get_db),
):
    import uuid
    p_id = resolve_tenant_pharmacy_id(current_user)
    s_id = uuid.UUID(supplier_id) if supplier_id else None
    return PurchaseReturnService(db).list_debit_notes(pharmacy_id=p_id, supplier_id=s_id)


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
        return svc.create_purchase(
            req.model_dump(),
            actor=current_user.username,
            pharmacy_id=p_id,
            actor_role=normalize_role(current_user.role),
        )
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
        return svc.record_payment(
            purchase_id,
            req.amount,
            actor=current_user.username,
            pharmacy_id=p_id,
            payment_reference=req.payment_reference,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
