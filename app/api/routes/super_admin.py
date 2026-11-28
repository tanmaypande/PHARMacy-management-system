from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_roles
from app.models.user import User
from app.repositories.store_setting_repository import StoreSettingRepository
from app.services.super_admin_service import SuperAdminService

router = APIRouter(prefix="/api/v1/super-admin", tags=["Super Admin Panel"])


class RegisterPharmacyRequest(BaseModel):
    name: str
    license_number: str
    owner_name: str
    phone: str
    email: str
    address: str
    subscription_plan: str = "Enterprise"
    owner_username: str
    owner_password: str


class UpdatePharmacyStatusRequest(BaseModel):
    status: str


class UpdateSubscriptionRequest(BaseModel):
    plan_name: Optional[str] = None
    status: Optional[str] = None
    billing_cycle: Optional[str] = None
    price: Optional[float] = None


class ReplyTicketRequest(BaseModel):
    response: str
    status: str = "Resolved"


class GlobalSettingsRequest(BaseModel):
    settings: dict


@router.get("/dashboard")
def get_dashboard(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    return svc.get_dashboard_metrics()


@router.get("/analytics")
def get_system_analytics(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    return svc.get_system_analytics()


@router.get("/pharmacies")
def list_pharmacies(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    return svc.list_pharmacies()


@router.post("/pharmacies", status_code=status.HTTP_201_CREATED)
def register_pharmacy(
    req: RegisterPharmacyRequest,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    try:
        return svc.register_pharmacy(
            name=req.name,
            license_number=req.license_number,
            owner_name=req.owner_name,
            phone=req.phone,
            email=req.email,
            address=req.address,
            subscription_plan=req.subscription_plan,
            owner_username=req.owner_username,
            owner_password=req.owner_password,
            actor_username=current_user.username
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/pharmacies/{pharmacy_id}/toggle-status")
def toggle_pharmacy_status(
    pharmacy_id: str,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    try:
        return svc.toggle_pharmacy_status(pharmacy_id, actor_username=current_user.username)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put("/pharmacies/{pharmacy_id}/status")
def set_pharmacy_status(
    pharmacy_id: str,
    req: UpdatePharmacyStatusRequest,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    try:
        return svc.set_pharmacy_status(pharmacy_id, req.status, actor_username=current_user.username)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/subscriptions")
def list_subscriptions(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    return svc.list_subscriptions()


@router.put("/subscriptions/{subscription_id}")
def update_subscription(
    subscription_id: str,
    req: UpdateSubscriptionRequest,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    try:
        return svc.update_subscription(
            subscription_id=subscription_id,
            plan_name=req.plan_name,
            status=req.status,
            billing_cycle=req.billing_cycle,
            price=req.price,
            actor_username=current_user.username
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/support-tickets")
def list_support_tickets(
    status: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    return svc.list_support_tickets(status=status)


@router.put("/support-tickets/{ticket_id}/reply")
def reply_support_ticket(
    ticket_id: str,
    req: ReplyTicketRequest,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    try:
        return svc.reply_support_ticket(
            ticket_id,
            req.response,
            req.status,
            actor_username=current_user.username
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 100,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    svc = SuperAdminService(db)
    return svc.get_system_audit_logs(limit=limit)


@router.get("/settings")
def get_global_settings(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    repo = StoreSettingRepository(db)
    return repo.get_all(pharmacy_id=None)


@router.post("/settings")
def update_global_settings(
    req: GlobalSettingsRequest,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db)
):
    repo = StoreSettingRepository(db)
    for k, v in req.settings.items():
        repo.set_value(k, str(v), pharmacy_id=None)
    return {"status": "success", "settings": repo.get_all(pharmacy_id=None)}
