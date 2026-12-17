from typing import Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_roles, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.support_messaging_service import SupportMessagingService

router = APIRouter(prefix="/api/v1/messages", tags=["Patient-Pharmacy Messaging"])


class PharmacyReplyRequest(BaseModel):
    reply: str = Field(..., min_length=2)
    status: str = "Answered"


@router.get("")
def list_pharmacy_patient_messages(
    status_filter: Optional[str] = Query(None, alias="status"),
    unread_only: bool = Query(False),
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return SupportMessagingService(db).list_pharmacy_messages(
        pharmacy_id=p_id,
        status=status_filter,
        unread_only=unread_only,
    )


@router.get("/unread-count")
def pharmacy_unread_message_count(
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    return {"unread_count": SupportMessagingService(db).pharmacy_unread_count(p_id)}


@router.post("/{ticket_id}/read")
def mark_patient_message_read(
    ticket_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return SupportMessagingService(db).mark_pharmacy_read(
            ticket_id, pharmacy_id=p_id, actor_user=current_user
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/{ticket_id}/reply")
def reply_to_patient_message(
    ticket_id: str,
    req: PharmacyReplyRequest,
    current_user: User = Depends(require_roles("super_admin", "owner", "pharmacist")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return SupportMessagingService(db).reply_to_patient_message(
            ticket_id,
            pharmacy_id=p_id,
            reply_body=req.reply,
            status=req.status,
            actor_user=current_user,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
