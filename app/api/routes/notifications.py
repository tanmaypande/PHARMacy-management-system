from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.authentication import get_current_user
from app.core.database import get_db
from app.core.permissions import resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/v1/notifications", tags=["In-App Notification Centre"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(False),
    category: Optional[str] = Query(None),
    limit: int = Query(80, ge=1, le=200),
    sync: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = NotificationService(db)
    if sync:
        p_id = resolve_tenant_pharmacy_id(current_user)
        svc.sync_proactive_alerts(p_id)
    return svc.list_notifications(current_user, unread_only=unread_only, category=category, limit=limit)


@router.get("/unread-count")
def unread_notification_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"unread_count": NotificationService(db).unread_count(current_user)}


@router.post("/sync")
def sync_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = NotificationService(db)
    created = svc.sync_proactive_alerts(p_id)
    return {"synced_created": created, "unread_count": svc.unread_count(current_user)}


@router.post("/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    marked = NotificationService(db).mark_all_read(current_user)
    return {"marked_read": marked, "unread_count": 0}


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return NotificationService(db).mark_read(notification_id, current_user)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
