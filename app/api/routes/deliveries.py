from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import normalize_role, require_roles, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.delivery_service import DeliveryService

router = APIRouter(prefix="/api/v1/deliveries", tags=["Outbound Patient Home Delivery"])


class DeliveryCreateRequest(BaseModel):
    sale_id: str
    delivery_address: str = ""
    contact_phone: Optional[str] = None
    recipient_name: Optional[str] = None
    courier_id: Optional[str] = None
    requires_cold_chain: Optional[bool] = None
    payment_mode: Optional[str] = None
    delivery_notes: Optional[str] = None


class DeliveryUpdateRequest(BaseModel):
    recipient_name: Optional[str] = None
    contact_phone: Optional[str] = None
    delivery_address: Optional[str] = None
    notes: Optional[str] = None


class AssignCourierRequest(BaseModel):
    courier_id: str


class DeliveryStatusRequest(BaseModel):
    status: str = Field(..., description="Assigned | Dispatched | Out for Delivery | Failed | Returned")
    cold_chain_checked: bool = False
    failure_reason: Optional[str] = None
    notes: Optional[str] = None


class DeliveryVerifyOtpRequest(BaseModel):
    otp_code: str = Field(..., min_length=4, max_length=6)
    delivered_to_name: Optional[str] = None
    cold_chain_handover_checked: bool = False
    cod_collected_amount: Optional[Decimal] = None
    proof_of_delivery_notes: Optional[str] = None


@router.get("")
def list_deliveries(
    status_filter: Optional[str] = Query(None, alias="status"),
    courier_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier", "delivery_personnel")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    c_id = current_user.id if normalize_role(current_user.role) == "delivery_personnel" else None
    svc = DeliveryService(db)
    return svc.list_deliveries(
        pharmacy_id=p_id,
        courier_id=c_id,
        status=status_filter,
        filter_courier_id=courier_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/couriers")
def list_couriers(
    include_inactive: bool = False,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier", "delivery_personnel")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return DeliveryService(db).list_couriers(pharmacy_id=p_id, include_inactive=include_inactive)


@router.get("/eligible-sales")
def list_eligible_sales_for_delivery(
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return DeliveryService(db).list_eligible_sales(pharmacy_id=p_id)


@router.get("/bill-preview/{sale_id}")
def get_bill_preview_for_delivery(
    sale_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return DeliveryService(db).get_sale_delivery_preview(sale_id, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/reports/summary")
def get_delivery_report_summary(
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier", "delivery_personnel")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    c_id = current_user.id if normalize_role(current_user.role) == "delivery_personnel" else None
    return DeliveryService(db).get_delivery_report(pharmacy_id=p_id, courier_id=c_id)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_delivery(
    req: DeliveryCreateRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.create_delivery_order(
            sale_id=req.sale_id,
            delivery_address=req.delivery_address,
            contact_phone=req.contact_phone,
            recipient_name=req.recipient_name,
            courier_id=req.courier_id,
            requires_cold_chain=req.requires_cold_chain,
            payment_mode=req.payment_mode,
            delivery_notes=req.delivery_notes,
            pharmacy_id=p_id,
            actor_username=current_user.username,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{delivery_id}")
def get_delivery(
    delivery_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier", "delivery_personnel")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.get_delivery(delivery_id, pharmacy_id=p_id, actor_user=current_user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put("/{delivery_id}")
def update_delivery_details(
    delivery_id: str,
    req: DeliveryUpdateRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.update_delivery_details(
            delivery_id,
            recipient_name=req.recipient_name,
            contact_phone=req.contact_phone,
            delivery_address=req.delivery_address,
            notes=req.notes,
            pharmacy_id=p_id,
            actor_username=current_user.username,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{delivery_id}/assign")
def assign_courier(
    delivery_id: str,
    req: AssignCourierRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.assign_courier(
            delivery_id, req.courier_id, pharmacy_id=p_id, actor_username=current_user.username
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{delivery_id}/status")
def update_delivery_status(
    delivery_id: str,
    req: DeliveryStatusRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier", "delivery_personnel")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.update_status(
            delivery_id,
            req.status,
            actor_user=current_user,
            pharmacy_id=p_id,
            cold_chain_checked=req.cold_chain_checked,
            failure_reason=req.failure_reason,
            notes=req.notes,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{delivery_id}/verify-otp")
def verify_delivery_otp(
    delivery_id: str,
    req: DeliveryVerifyOtpRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier", "delivery_personnel")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.verify_otp_and_deliver(
            delivery_id,
            req.otp_code,
            actor_user=current_user,
            pharmacy_id=p_id,
            delivered_to_name=req.delivered_to_name,
            cold_chain_handover_checked=req.cold_chain_handover_checked,
            cod_collected_amount=req.cod_collected_amount,
            proof_notes=req.proof_of_delivery_notes,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{delivery_id}/regenerate-otp")
def regenerate_delivery_otp(
    delivery_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.regenerate_otp(delivery_id, pharmacy_id=p_id, actor_username=current_user.username)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{delivery_id}/reconcile-cod")
def reconcile_delivery_cod(
    delivery_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "cashier")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = DeliveryService(db)
    try:
        return svc.reconcile_cod(delivery_id, pharmacy_id=p_id, actor_username=current_user.username)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
