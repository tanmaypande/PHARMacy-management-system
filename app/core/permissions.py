"""
Role-Based Access Control (RBAC) & Tenant Isolation Authorization Engine.
"""
import uuid
from typing import Callable, Optional, Set, Dict, List
from fastapi import Depends, HTTPException, status
from app.core.authentication import get_current_user
from app.models.user import User


def normalize_role(role: Optional[str]) -> str:
    """Normalize legacy 'admin' alias to 'owner' for RBAC checks while keeping DB value intact."""
    r = (role or "").strip().lower()
    if r == "admin":
        return "owner"
    return r


ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    "super_admin": {
        "*",
    },
    "owner": {
        "dashboard:view",
        "owner:dashboard",
        "owner:financials",
        "owner:expenses",
        "owner:profile",
        "owner:settings",
        "users:read_pharmacy",
        "users:manage_pharmacy",
        "audit:read_pharmacy",
        "medicines:read",
        "medicines:write",
        "categories:read",
        "categories:write",
        "inventory:read",
        "inventory:write",
        "inventory:adjust",
        "suppliers:read",
        "suppliers:write",
        "customers:read",
        "customers:write",
        "purchases:read",
        "purchases:write",
        "purchase_orders:read",
        "purchase_orders:write",
        "sales:read_pharmacy",
        "sales:create",
        "sales:return",
        "prescriptions:read",
        "prescriptions:write",
        "prescriptions:verify",
        "prescriptions:dispense",
        "reports:pharmacy_sales",
        "reports:inventory_valuation",
        "tqm:read",
        "tqm:write",
        "policies:read",
        "policies:write",
        "deliveries:read",
        "deliveries:manage",
    },
    "pharmacist": {
        "dashboard:view",
        "pharmacist:dashboard",
        "medicines:read",
        "medicines:write",
        "categories:read",
        "categories:write",
        "inventory:read",
        "inventory:write",
        "customers:read",
        "customers:write",
        "prescriptions:read",
        "prescriptions:write",
        "prescriptions:verify",
        "prescriptions:dispense",
        "sales:read_pharmacy",
        "sales:create",
        "sales:return",
        "tqm:read",
        "tqm:write",
        "policies:read",
        "deliveries:read",
        "deliveries:manage",
    },
    "inventory_manager": {
        "dashboard:view",
        "inventory_manager:dashboard",
        "medicines:read",
        "medicines:write",
        "categories:read",
        "categories:write",
        "inventory:read",
        "inventory:write",
        "inventory:adjust",
        "suppliers:read",
        "suppliers:write",
        "purchases:read",
        "purchases:write",
        "purchase_orders:read",
        "purchase_orders:write",
        "reports:inventory_valuation",
    },
    "cashier": {
        "dashboard:view",
        "cashier:dashboard",
        "medicines:read",
        "categories:read",
        "inventory:read",
        "customers:read",
        "customers:write",
        "sales:read_own",
        "sales:create",
        "sales:return",
        "deliveries:read",
        "deliveries:manage",
    },
    "delivery_personnel": {
        "dashboard:view",
        "deliveries:read",
        "deliveries:deliver",
    },
    "customer": {
        "customer:portal",
    },
    "supplier": {
        "supplier:portal",
    },
}


def has_permission(user: User, permission: str) -> bool:
    norm_role = normalize_role(user.role)
    perms = ROLE_PERMISSIONS.get(norm_role, set())
    if "*" in perms:
        return True
    return permission in perms


def require_permission(permission: str) -> Callable:
    """FastAPI dependency enforcing a specific granular permission."""
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if not has_permission(current_user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: role '{current_user.role}' lacks required permission '{permission}'."
            )
        return current_user
    return _checker


def require_roles(*allowed_roles: str) -> Callable:
    """FastAPI dependency restricting access to specified stakeholder roles."""
    normalized_allowed = {normalize_role(r) for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if normalize_role(current_user.role) not in normalized_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: role '{current_user.role}' is not authorized for this resource."
            )
        return current_user
    return _checker


def resolve_tenant_pharmacy_id(
    current_user: User,
    requested_pharmacy_id: Optional[str] = None,
    require_for_non_super_admin: bool = True
) -> Optional[uuid.UUID]:
    """
    Authoritatively resolves the authorized pharmacy_id for the current request.
    - Super Admin can inspect a specific requested_pharmacy_id or None (system-wide).
    - Non-Super Admin users are strictly bound to their DB-assigned current_user.pharmacy_id.
    - Passing a different pharmacy_id immediately raises 403 Forbidden (prevents spoofing).
    """
    norm_role = normalize_role(current_user.role)
    if norm_role == "super_admin":
        if requested_pharmacy_id:
            try:
                return uuid.UUID(str(requested_pharmacy_id))
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid pharmacy_id format.")
        return None

    if not current_user.pharmacy_id:
        if require_for_non_super_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is not linked to an active pharmacy."
            )
        return None

    if requested_pharmacy_id and str(requested_pharmacy_id).strip() != str(current_user.pharmacy_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-tenant access denied: you cannot access another pharmacy's data."
        )

    return current_user.pharmacy_id


def get_role_permissions_matrix() -> List[Dict[str, object]]:
    """Returns structured RBAC role-permission matrix for Super Admin view."""
    return [
        {
            "role": role,
            "permissions": sorted(list(perms))
        }
        for role, perms in ROLE_PERMISSIONS.items()
    ]
