import uuid
from typing import Optional, List
from pydantic import BaseModel
from datetime import date as date_type
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import normalize_role, require_roles, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.purchase_order_service import PurchaseOrderService
from app.services.inventory_service import InventoryService
from app.services.procurement_service import CycleCountService

router = APIRouter(prefix="/api/v1/purchase-orders", tags=["Purchase Orders & Wholesale"])


class POItemInput(BaseModel):
    medicine_id: str
    quantity: int
    unit_cost_price: float


class CreatePORequest(BaseModel):
    supplier_id: str
    items: List[POItemInput]
    notes: Optional[str] = None
    pharmacy_id: Optional[str] = None


class ReceivePOItemInput(BaseModel):
    medicine_id: str
    quantity: int
    cost_price: float
    selling_price: float
    batch_number: Optional[str] = None
    expiry_date: Optional[str] = "2027-12-31"


class ReceivePORequest(BaseModel):
    batches: List[ReceivePOItemInput]
    owner_exception_approval: bool = False
    exception_reason: Optional[str] = None


class CycleCountCreateRequest(BaseModel):
    scheduled_date: Optional[date_type] = None
    batch_ids: Optional[List[str]] = None
    notes: Optional[str] = None


class CycleCountEntryInput(BaseModel):
    item_id: Optional[str] = None
    batch_id: Optional[str] = None
    counted_quantity: int
    variance_reason: Optional[str] = None


class CycleCountReconcileRequest(BaseModel):
    entries: List[CycleCountEntryInput]
    auto_reconcile: bool = True


class StockAdjustmentRequest(BaseModel):
    batch_id: str
    new_quantity: int
    reason: str
    pharmacy_id: Optional[str] = None


@router.get("/inventory/dashboard")
def get_inventory_manager_dashboard(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = InventoryService(db)
    return svc.get_inventory_manager_dashboard(pharmacy_id=p_id)


@router.get("")
def list_purchase_orders(
    pharmacy_id: Optional[str] = None,
    supplier_id: Optional[str] = None,
    status: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = PurchaseOrderService(db)
    return svc.list_orders(
        pharmacy_id=str(p_id) if p_id else None,
        supplier_id=supplier_id,
        status=status
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    req: CreatePORequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, req.pharmacy_id)
    svc = PurchaseOrderService(db)
    try:
        return svc.create_purchase_order(
            supplier_id=req.supplier_id,
            items=[i.model_dump() for i in req.items],
            notes=req.notes,
            pharmacy_id=str(p_id) if p_id else None,
            created_by=current_user.username
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/auto-draft")
def generate_auto_po_drafts(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    if not p_id:
        raise HTTPException(status_code=400, detail="Pharmacy scope is required.")
    svc = PurchaseOrderService(db)
    try:
        drafts = svc.generate_auto_po_drafts(pharmacy_id=p_id, actor_username=current_user.username)
        return {"drafts_created": len(drafts), "drafts": drafts}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/cycle-counts")
def list_cycle_counts(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    return CycleCountService(db).list_cycle_counts(pharmacy_id=p_id)


@router.post("/cycle-counts", status_code=status.HTTP_201_CREATED)
def create_cycle_count(
    req: CycleCountCreateRequest,
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    if not p_id:
        raise HTTPException(status_code=400, detail="Pharmacy scope is required.")
    try:
        return CycleCountService(db).create_cycle_count(
            pharmacy_id=p_id,
            actor_username=current_user.username,
            scheduled_date=req.scheduled_date,
            batch_ids=req.batch_ids,
            notes=req.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/cycle-counts/{cc_id}/reconcile")
def reconcile_cycle_count(
    cc_id: str,
    req: CycleCountReconcileRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return CycleCountService(db).reconcile_cycle_count(
            cc_id,
            [e.model_dump() for e in req.entries],
            pharmacy_id=p_id,
            actor_username=current_user.username,
            auto_reconcile=req.auto_reconcile,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{po_id}")
def get_order_details(
    po_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager", "pharmacist", "supplier")),
    db: Session = Depends(get_db)
):
    p_id = None if current_user.role == "super_admin" else current_user.pharmacy_id
    s_id = current_user.supplier_id if current_user.role == "supplier" else None
    svc = PurchaseOrderService(db)
    try:
        return svc.get_order_details(po_id, pharmacy_id=p_id, supplier_id=s_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/{po_id}/submit")
def submit_draft_order(
    po_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return PurchaseOrderService(db).submit_draft_order(
            po_id, pharmacy_id=p_id, actor_username=current_user.username
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{po_id}/receive")
def receive_order_goods(
    po_id: str,
    req: ReceivePORequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PurchaseOrderService(db)
    try:
        return svc.receive_order_goods(
            po_id,
            [b.model_dump() for b in req.batches],
            actor_username=current_user.username,
            pharmacy_id=p_id,
            actor_role=normalize_role(current_user.role),
            owner_exception_approval=req.owner_exception_approval,
            exception_reason=req.exception_reason,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/inventory/adjust")
def adjust_inventory_stock(
    req: StockAdjustmentRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, req.pharmacy_id)
    svc = InventoryService(db)
    return svc.adjust_stock(
        batch_id=uuid.UUID(req.batch_id),
        new_quantity=req.new_quantity,
        reason=req.reason,
        performed_by=current_user.username,
        pharmacy_id=p_id
    )


@router.get("/inventory/movements")
def list_stock_movements(
    pharmacy_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "inventory_manager", "pharmacist")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    svc = InventoryService(db)
    b_id = uuid.UUID(batch_id) if batch_id else None
    return svc.list_movements(pharmacy_id=p_id, batch_id=b_id)
