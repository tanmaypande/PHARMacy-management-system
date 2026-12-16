from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.database import get_db
from app.core.authentication import get_current_user
from app.core.permissions import (
    normalize_role,
    require_roles,
    resolve_tenant_pharmacy_id,
    ROLE_PERMISSIONS,
    get_role_permissions_matrix,
)
from app.models.user import User, AuditLog
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & RBAC"])


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "cashier"
    pharmacy_id: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    is_active: bool = True


class UpdateUserRequest(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    password: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    is_active: Optional[bool] = None


class AdminResetPasswordRequest(BaseModel):
    new_password: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


@router.post("/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    auth_svc = AuthService(db)
    try:
        res = auth_svc.login_with_token(req.username, req.password)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )

    if not res:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password."
        )
    user_info, token = res
    norm_role = normalize_role(user_info["role"])
    user_info["permissions"] = sorted(list(ROLE_PERMISSIONS.get(norm_role, set())))
    return {
        "status": "success",
        "access_token": token,
        "token_type": "bearer",
        "user": user_info
    }


@router.post("/logout")
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    jti = getattr(current_user, "_current_jti", "")
    return auth_svc.logout_session(jti, current_user)


@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    user_info = auth_svc._serialize_user(current_user)
    norm_role = normalize_role(user_info["role"])
    user_info["permissions"] = sorted(list(ROLE_PERMISSIONS.get(norm_role, set())))
    return user_info


@router.get("/roles")
def list_roles_and_permissions(
    current_user: User = Depends(require_roles("super_admin", "owner"))
):
    return get_role_permissions_matrix()


@router.post("/users")
def create_user(
    req: CreateUserRequest,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    norm_actor_role = normalize_role(current_user.role)
    req_role = req.role.strip().lower()

    if norm_actor_role != "super_admin":
        target_pharmacy_id = resolve_tenant_pharmacy_id(current_user, req.pharmacy_id)
        allowed_staff_roles = {"pharmacist", "cashier", "inventory_manager", "delivery_personnel", "customer"}
        if req_role not in allowed_staff_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Pharmacy owners can only create Pharmacist, Cashier, Inventory Manager, Delivery Personnel, or Customer accounts."
            )
    else:
        target_pharmacy_id = resolve_tenant_pharmacy_id(current_user, req.pharmacy_id)

    try:
        user = auth_svc.create_user(
            username=req.username,
            password=req.password,
            full_name=req.full_name,
            role=req_role,
            pharmacy_id=str(target_pharmacy_id) if target_pharmacy_id else None,
            email=req.email,
            phone=req.phone,
            address=req.address,
            is_active=req.is_active,
            actor_username=current_user.username
        )
        return user
    except ValueError as e:
        msg = str(e)
        code = status.HTTP_409_CONFLICT if "already exists" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg)


@router.get("/users")
def list_users(
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    resolved_pharmacy_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    return auth_svc.list_users(pharmacy_id=resolved_pharmacy_id)


@router.put("/users/{user_id}")
def update_user(
    user_id: str,
    req: UpdateUserRequest,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    scoped_p_id = None if normalize_role(current_user.role) == "super_admin" else current_user.pharmacy_id
    try:
        return auth_svc.update_user(
            user_id=user_id,
            data=req.model_dump(exclude_none=True),
            actor_username=current_user.username,
            scoped_pharmacy_id=scoped_p_id
        )
    except ValueError as e:
        msg = str(e)
        code = status.HTTP_403_FORBIDDEN if "Access denied" in msg or "cannot" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg)


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    scoped_p_id = None if normalize_role(current_user.role) == "super_admin" else current_user.pharmacy_id
    try:
        auth_svc.delete_user(
            user_id=user_id,
            actor_username=current_user.username,
            scoped_pharmacy_id=scoped_p_id
        )
        return {"status": "success", "message": "User deleted."}
    except ValueError as e:
        msg = str(e)
        code = status.HTTP_403_FORBIDDEN if "Access denied" in msg else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg)


@router.put("/users/{user_id}/toggle-active")
def toggle_user_active(
    user_id: str,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db)
):
    auth_svc = AuthService(db)
    scoped_p_id = None if normalize_role(current_user.role) == "super_admin" else current_user.pharmacy_id
    try:
        return auth_svc.toggle_user_active(
            user_id=user_id,
            actor_username=current_user.username,
            scoped_pharmacy_id=scoped_p_id
        )
    except ValueError as e:
        msg = str(e)
        if "own active account" in msg.lower():
            code = status.HTTP_400_BAD_REQUEST
        elif "access denied" in msg.lower():
            code = status.HTTP_403_FORBIDDEN
        else:
            code = status.HTTP_404_NOT_FOUND
        raise HTTPException(status_code=code, detail=msg)


@router.post("/users/{user_id}/reset-password")
def admin_reset_password(
    user_id: str,
    req: Optional[AdminResetPasswordRequest] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db),
):
    auth_svc = AuthService(db)
    scoped_p_id = None if normalize_role(current_user.role) == "super_admin" else current_user.pharmacy_id
    try:
        return auth_svc.admin_reset_password(
            user_id=user_id,
            new_password=req.new_password if req else None,
            actor_username=current_user.username,
            scoped_pharmacy_id=scoped_p_id,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_svc = AuthService(db)
    try:
        user_info = auth_svc.change_own_password(current_user, req.current_password, req.new_password)
        norm_role = normalize_role(user_info["role"])
        user_info["permissions"] = sorted(list(ROLE_PERMISSIONS.get(norm_role, set())))
        return user_info
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/audit-logs")
def get_scoped_audit_logs(
    limit: int = 100,
    pharmacy_id: Optional[str] = None,
    current_user: User = Depends(require_roles("super_admin", "owner")),
    db: Session = Depends(get_db),
):
    p_id = resolve_tenant_pharmacy_id(current_user, pharmacy_id)
    q = db.query(AuditLog)
    if p_id is not None:
        q = q.filter(AuditLog.pharmacy_id == p_id)
    logs = q.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": str(l.id),
            "timestamp": l.timestamp.strftime("%Y-%m-%d %H:%M:%S") if l.timestamp else "",
            "username": l.username,
            "action": l.action,
            "entity_type": l.entity_type,
            "details": l.details or "",
            "pharmacy_id": str(l.pharmacy_id) if l.pharmacy_id else None,
        }
        for l in logs
    ]
