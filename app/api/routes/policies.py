from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from app.core.database import get_db
from app.core.permissions import require_permission, resolve_tenant_pharmacy_id
from app.models.user import User
from app.services.policy_service import PolicyService
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/policies", tags=["Policies & Standard Operating Procedures"])


class PolicyCreate(BaseModel):
    title: str
    category: str = "Store Governance"
    version: str = "1.0"
    content: str
    responsible_role: str = "All Staff"
    is_active: bool = True
    change_summary: Optional[str] = None


@router.get("")
def list_policies(
    search: Optional[str] = None,
    category: Optional[str] = None,
    current_user: User = Depends(require_permission("policies:read")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PolicyService(db)
    return svc.list_policies(search=search, category=category, pharmacy_id=p_id)


@router.post("")
def create_policy(
    req: PolicyCreate,
    current_user: User = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PolicyService(db)
    try:
        return svc.create_policy(req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{policy_id}/history")
def list_policy_history(
    policy_id: str,
    current_user: User = Depends(require_permission("policies:read")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    try:
        return PolicyService(db).list_policy_history(policy_id, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put("/{policy_id}")
def update_policy(
    policy_id: str,
    req: PolicyCreate,
    current_user: User = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PolicyService(db)
    try:
        return svc.update_policy(policy_id, req.model_dump(), actor=current_user.username, pharmacy_id=p_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/{policy_id}")
def delete_policy(
    policy_id: str,
    current_user: User = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db)
):
    p_id = resolve_tenant_pharmacy_id(current_user)
    svc = PolicyService(db)
    try:
        svc.delete_policy(policy_id, actor=current_user.username, pharmacy_id=p_id)
        return {"status": "success", "message": "Policy deleted"}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
