import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id, normalize_role
from app.models.user import User
from app.services.inventory_service import InventoryService
from app.api.schemas.batch import BatchCreate, BatchResponse, AddStockRequest, ReduceStockRequest

router = APIRouter(prefix="/api/v1/batches", tags=["Inventory Batches"])


@router.post("", response_model=BatchResponse, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: BatchCreate,
    current_user: User = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.create_batch(
        payload,
        pharmacy_id=p_id,
        performed_by=current_user.username,
        actor_role=normalize_role(current_user.role),
    )


@router.post("/add-stock", response_model=BatchResponse, status_code=status.HTTP_200_OK)
def add_stock(
    payload: AddStockRequest,
    current_user: User = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.add_stock(
        payload,
        performed_by=current_user.username,
        pharmacy_id=p_id,
        actor_role=normalize_role(current_user.role),
    )


@router.post("/reduce-stock", status_code=status.HTTP_200_OK)
def reduce_stock(
    payload: ReduceStockRequest,
    current_user: User = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.reduce_stock(payload, performed_by=current_user.username, pharmacy_id=p_id)


@router.get("/register")
def list_inventory_register(
    sort_by: Optional[str] = Query(None),
    alert_type: Optional[str] = Query(None),
    category_name: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.list_inventory_register(
        pharmacy_id=p_id,
        sort_by=sort_by,
        alert_type=alert_type,
        category_name=category_name,
        include_cost=(normalize_role(current_user.role) != "cashier"),
    )


@router.get("", response_model=List[BatchResponse])
def list_batches(
    medicine_id: Optional[uuid.UUID] = Query(None, description="Filter by Medicine"),
    active_only: bool = Query(True, description="Only active batches"),
    sort_by: Optional[str] = Query(None, description="Smart arrangement key: alpha_asc, alpha_desc, category, brand, batch, expiry_fefo, qty_asc, qty_desc, supplier"),
    alert_type: Optional[str] = Query(None, description="Filter by smart alert: low_stock, out_of_stock, near_expiry, expired, overstock"),
    category_name: Optional[str] = Query(None, description="Filter by Category name"),
    current_user: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.list_batches(
        medicine_id=medicine_id,
        active_only=active_only,
        pharmacy_id=p_id,
        sort_by=sort_by,
        alert_type=alert_type,
        category_name=category_name,
        include_cost=(normalize_role(current_user.role) != "cashier"),
    )


@router.get("/alerts")
def get_inventory_alerts(
    current_user: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.get_smart_alerts(pharmacy_id=p_id)


@router.get("/expiring-soon", response_model=List[BatchResponse])
def list_expiring_soon(
    days: int = Query(30, ge=1, le=365, description="Alert window in days"),
    current_user: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.list_expiring_soon(days=days, pharmacy_id=p_id)


@router.get("/expired", response_model=List[BatchResponse])
def list_expired(
    current_user: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    service = InventoryService(db)
    return service.list_expired(pharmacy_id=p_id)
