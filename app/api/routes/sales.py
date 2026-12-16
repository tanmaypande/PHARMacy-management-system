import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status, Body
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.authentication import get_current_user
from app.core.permissions import (
    has_permission,
    normalize_role,
    require_permission,
    require_roles,
    resolve_tenant_pharmacy_id,
)
from app.models.user import User
from app.services.billing_service import BillingService
from app.api.schemas.sale import (
    SaleCreate,
    SaleResponse,
    SalesSummaryResponse,
)

router = APIRouter(prefix="/api/v1/sales", tags=["Point of Sale & Dispensing"])


def _resolve_sales_scope(current_user: User, requested_pharmacy_id: Optional[str] = None):
    if not (has_permission(current_user, "sales:read_pharmacy") or has_permission(current_user, "sales:read_own")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: role '{current_user.role}' cannot access pharmacy sales records."
        )
    p_id = resolve_tenant_pharmacy_id(current_user, requested_pharmacy_id)
    # Cashiers are strictly restricted to their own transactions
    norm_role = normalize_role(current_user.role)
    c_id = current_user.id if (norm_role == "cashier" and not has_permission(current_user, "sales:read_pharmacy")) else None
    return p_id, c_id


@router.get("/cashier/dashboard")
def get_cashier_dashboard(
    current_user: User = Depends(require_roles("super_admin", "owner", "cashier")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    c_id = current_user.id if normalize_role(current_user.role) == "cashier" else None
    return BillingService.get_cashier_dashboard(db, pharmacy_id=p_id, cashier_id=c_id)


@router.post(
    "",
    response_model=SaleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Process checkout and create bill",
    description="Validates batches, ensures zero-expiry compliance, deducts stock, and commits sale atomically."
)
def create_sale(
    sale_in: SaleCreate,
    current_user: User = Depends(require_permission("sales:create")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    payload = sale_in.model_dump()
    payload["_actor_role"] = normalize_role(current_user.role)
    payload["_actor_user"] = current_user
    if not payload.get("cashier_name") or payload["cashier_name"] == "Pharmacist":
        payload["cashier_name"] = current_user.full_name or current_user.username
    try:
        return BillingService.create_sale(db, payload, pharmacy_id=p_id, cashier_id=current_user.id)
    except ValueError as e:
        msg = str(e)
        code = status.HTTP_403_FORBIDDEN if "Access denied" in msg else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred while finalizing bill: {str(e)}"
        )


@router.get(
    "",
    response_model=List[SaleResponse],
    summary="List past bills and transactions",
    description="Returns past sales ordered by recent timestamp (strictly scoped by pharmacy & cashier role)."
)
def list_sales(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    search: Optional[str] = Query(None, description="Search by invoice number, customer name or phone"),
    pharmacy_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    p_id, c_id = _resolve_sales_scope(current_user, pharmacy_id)
    return BillingService.get_sales(db, limit=limit, offset=offset, search=search, pharmacy_id=p_id, cashier_id=c_id)


@router.get(
    "/next-invoice-number",
    summary="Preview next sequential invoice number for active pharmacy"
)
def get_next_invoice_number(
    current_user: User = Depends(require_permission("sales:create")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return {"invoice_number": BillingService.generate_invoice_number(db, pharmacy_id=p_id)}


@router.get(
    "/summary/today",
    response_model=SalesSummaryResponse,
    summary="Get today's sales summary KPIs",
    description="Returns today's total revenue, bills count, and units dispensed."
)
def get_today_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    p_id, c_id = _resolve_sales_scope(current_user)
    return BillingService.get_today_summary(db, pharmacy_id=p_id, cashier_id=c_id)


@router.get(
    "/batches/available",
    summary="Get batches currently available for dispensing",
    description="Filters out quarantined, expired, or depleted batch lots within the active pharmacy."
)
def get_available_batches(
    medicine_id: Optional[uuid.UUID] = Query(None, description="Optional filter by medicine ID"),
    current_user: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return BillingService.get_available_batches_for_sale(db, medicine_id=medicine_id, pharmacy_id=p_id)


@router.get(
    "/{sale_id}",
    response_model=SaleResponse,
    summary="Get specific bill by ID",
    description="Returns complete invoice details including itemized lines."
)
def get_sale(
    sale_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    p_id, c_id = _resolve_sales_scope(current_user)
    sale = BillingService.get_sale_by_id(db, sale_id, pharmacy_id=p_id, cashier_id=c_id)
    if not sale:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sale with ID {sale_id} not found."
        )
    return sale


@router.get(
    "/invoice/{invoice_number}",
    response_model=SaleResponse,
    summary="Get bill by invoice number"
)
def get_sale_by_invoice(
    invoice_number: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    p_id, c_id = _resolve_sales_scope(current_user)
    sale = BillingService.get_sale_by_invoice(db, invoice_number, pharmacy_id=p_id)
    if not sale or (c_id is not None and sale.cashier_id != c_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_number}' not found."
        )
    return sale


class VerifyPaymentBody(BaseModel):
    payment_reference: str


@router.post(
    "/{sale_id}/verify-payment",
    response_model=SaleResponse,
    summary="Verify UPI / Card UTR transaction reference",
)
def verify_sale_payment(
    sale_id: uuid.UUID,
    req: VerifyPaymentBody,
    current_user: User = Depends(require_permission("sales:create")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return BillingService.verify_sale_payment(
            db,
            sale_id=sale_id,
            payment_reference=req.payment_reference,
            pharmacy_id=p_id,
            actor_username=current_user.username,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


class ReturnRequestBody(BaseModel):
    reason: Optional[str] = "Customer Return"
    refund_method: Optional[str] = "Cash"
    items: Optional[List[Dict[str, Any]]] = None


class InspectReturnBody(BaseModel):
    decision: str
    notes: str = "Inspected package seal and expiry"


@router.get("/returns/quarantine")
def list_quarantined_returns(
    status_filter: Optional[str] = Query(None),
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "inventory_manager")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return BillingService.list_quarantined_returns(db, pharmacy_id=p_id, status_filter=status_filter)


@router.post("/returns/{return_item_id}/inspect")
def inspect_returned_item(
    return_item_id: uuid.UUID,
    req: InspectReturnBody,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "inventory_manager")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return BillingService.inspect_returned_item(
            db,
            return_item_id=return_item_id,
            decision=req.decision,
            notes=req.notes,
            actor=current_user.username,
            pharmacy_id=p_id,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/{sale_id}/return",
    summary="Process customer return / refund into quarantine",
    description="Records return & refund without automatically restocking saleable stock until inspected."
)
def return_sale(
    sale_id: uuid.UUID,
    reason: Optional[str] = "Customer Return",
    req: Optional[ReturnRequestBody] = Body(None),
    current_user: User = Depends(require_permission("sales:return")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    eff_reason = (req.reason if req and req.reason else reason) or "Customer Return"
    eff_method = (req.refund_method if req and req.refund_method else "Cash")
    eff_items = req.items if req else None
    try:
        return BillingService.process_return(
            db,
            sale_id=sale_id,
            reason=eff_reason,
            actor=current_user.username,
            pharmacy_id=p_id,
            refund_method=eff_method,
            return_items=eff_items,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
