"""
Authentication, Session Management & RBAC User Provisioning Service.
"""
import re
import secrets
import uuid
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.user import User, UserSession
from app.models.pharmacy import Pharmacy
from app.repositories.user_repository import UserRepository
from app.repositories.audit_repository import AuditRepository
from app.core.security import hash_password, verify_password, create_access_token, needs_rehash
from app.core.validators import validate_indian_mobile, validate_email_address
from app.core.permissions import normalize_role
from app.services.customer_portal_service import ensure_user_customer_profile


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.audit_repo = AuditRepository(db)

    def seed_default_admin_if_empty(self) -> None:
        """TQM Error Prevention: Guarantees at least one admin account exists on initial boot."""
        users = self.user_repo.list_users(limit=1)
        if not users:
            default_pharmacy = self.db.query(Pharmacy).first()
            admin_user = User(
                username="admin",
                hashed_password=hash_password("admin123"),
                full_name="Dr. Pharmacist (Admin)",
                role="admin",
                pharmacy_id=default_pharmacy.id if default_pharmacy else None,
                is_active=True
            )
            self.user_repo.create(admin_user)
            self.audit_repo.log_action(
                "system",
                "INITIAL_SEED",
                "User",
                str(admin_user.id),
                "Created initial default admin account"
            )

    def _serialize_user(self, user: User, pharmacy_names: Optional[Dict[uuid.UUID, str]] = None) -> Dict[str, Any]:
        pharmacy_name = "Global System"
        if user.pharmacy_id:
            if pharmacy_names is not None and user.pharmacy_id in pharmacy_names:
                pharmacy_name = pharmacy_names[user.pharmacy_id]
            else:
                pharm = self.db.query(Pharmacy).filter(Pharmacy.id == user.pharmacy_id).first()
                if pharm:
                    pharmacy_name = pharm.name
        return {
            "id": str(user.id),
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "pharmacy_id": str(user.pharmacy_id) if user.pharmacy_id else None,
            "pharmacy_name": pharmacy_name,
            "supplier_id": str(user.supplier_id) if user.supplier_id else None,
            "customer_id": str(user.customer_id) if user.customer_id else None,
            "email": user.email,
            "phone": user.phone,
            "address": getattr(user, "address", None),
            "is_active": user.is_active,
            "must_change_password": bool(getattr(user, "must_change_password", False)),
            "password_reset_at": user.password_reset_at.isoformat() if getattr(user, "password_reset_at", None) else None,
            "last_login": user.last_login.isoformat() if user.last_login else None,
        }

    def _resolve_user_by_identifier(self, identifier: str) -> Optional[User]:
        ident = (identifier or "").strip()
        if not ident:
            return None
        user = self.user_repo.get_by_username(ident)
        if not user and "@" in ident:
            user = self.user_repo.get_by_email(ident)
        return user

    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """Authenticates credentials and returns user profile dict (legacy signature preserved)."""
        user = self._resolve_user_by_identifier(username)
        if not user or not user.is_active:
            return None
        if not verify_password(password, user.hashed_password):
            return None

        # Check pharmacy status for tenant-bound users
        if user.role != "super_admin" and user.pharmacy_id:
            pharm = self.db.query(Pharmacy).filter(Pharmacy.id == user.pharmacy_id).first()
            if pharm and pharm.status.lower() != "active":
                return None

        if normalize_role(user.role) == "customer" and not user.customer_id and user.pharmacy_id:
            ensure_user_customer_profile(self.db, user, commit=False)

        if needs_rehash(user.hashed_password):
            user.hashed_password = hash_password(password)
        user.last_login = datetime.now(timezone.utc)
        self.user_repo.update(user)
        self.audit_repo.log_action(
            user.username,
            "LOGIN",
            "User",
            str(user.id),
            f"Successful login (role={user.role})",
            pharmacy_id=user.pharmacy_id
        )
        return self._serialize_user(user)

    def login_with_token(self, username: str, password: str) -> Optional[Tuple[Dict[str, Any], str]]:
        """
        Authenticates user, creates a revocable server-side UserSession,
        and returns (user_dict, access_token).
        """
        user = self._resolve_user_by_identifier(username)
        if not user:
            return None
        if not user.is_active:
            raise ValueError("Account is inactive or deactivated.")
        if not verify_password(password, user.hashed_password):
            return None

        if user.role != "super_admin" and user.pharmacy_id:
            pharm = self.db.query(Pharmacy).filter(Pharmacy.id == user.pharmacy_id).first()
            if pharm and pharm.status.lower() != "active":
                raise ValueError(f"Pharmacy '{pharm.name}' is currently {pharm.status}.")

        if normalize_role(user.role) == "customer" and not user.customer_id and user.pharmacy_id:
            ensure_user_customer_profile(self.db, user, commit=False)

        if needs_rehash(user.hashed_password):
            user.hashed_password = hash_password(password)

        token, jti, expires_at = create_access_token(
            user_id=str(user.id),
            username=user.username,
            role=user.role,
            pharmacy_id=str(user.pharmacy_id) if user.pharmacy_id else None,
        )

        session_rec = UserSession(
            jti=jti,
            user_id=user.id,
            is_revoked=False,
            expires_at=expires_at
        )
        self.db.add(session_rec)

        user.last_login = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(user)

        self.audit_repo.log_action(
            user.username,
            "LOGIN",
            "User",
            str(user.id),
            f"Issued authenticated session for role={user.role}",
            pharmacy_id=user.pharmacy_id
        )

        return self._serialize_user(user), token

    def logout_session(self, jti: str, user: User) -> Dict[str, Any]:
        """Revokes the active JWT session in PostgreSQL so the token cannot be reused."""
        session_rec = self.db.query(UserSession).filter(UserSession.jti == jti).first()
        if session_rec:
            session_rec.is_revoked = True
            self.db.commit()

        self.audit_repo.log_action(
            user.username,
            "LOGOUT",
            "UserSession",
            str(user.id),
            "User logged out; session revoked.",
            pharmacy_id=user.pharmacy_id
        )
        return {"status": "success", "message": "Session logged out and invalidated."}

    def reset_password(
        self,
        username: str,
        new_password: str,
        actor_username: str = "system",
        pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        user = self.user_repo.get_by_username(username.strip())
        if not user:
            raise ValueError(f"User '{username}' was not found.")
        if pharmacy_id and user.pharmacy_id != pharmacy_id:
            raise ValueError("Cannot reset password for user outside your pharmacy.")
        user.hashed_password = hash_password(new_password)
        self.user_repo.update(user)
        self.audit_repo.log_action(
            actor_username,
            "RESET_PASSWORD",
            "User",
            str(user.id),
            f"Password reset for {user.username}",
            pharmacy_id=user.pharmacy_id
        )
        return {"id": str(user.id), "username": user.username, "message": "Password updated successfully."}

    @staticmethod
    def _validate_contact(email: Optional[str], phone: Optional[str]) -> None:
        validate_email_address(email, required=False, field_label="Email address")
        validate_indian_mobile(phone, required=False, field_label="Mobile number")

    def create_user(
        self,
        username: str,
        password: str,
        full_name: str,
        role: str,
        pharmacy_id: Optional[str] = None,
        supplier_id: Optional[str] = None,
        customer_id: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        address: Optional[str] = None,
        is_active: bool = True,
        actor_username: str = "system"
    ) -> Dict[str, Any]:
        uname = (username or "").strip()
        fname = (full_name or "").strip()
        pw = (password or "").strip()
        if not uname or len(uname) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if not fname:
            raise ValueError("Full name is required.")
        if len(pw) < 6:
            raise ValueError("Password must be at least 6 characters long.")

        self._validate_contact(email, phone)

        existing = self.user_repo.get_by_username(uname)
        if existing:
            raise ValueError(f"Username '{uname}' already exists.")

        clean_email = email.strip() if email and email.strip() else None
        if clean_email and self.user_repo.get_by_email(clean_email):
            raise ValueError(f"Email '{clean_email}' already exists.")

        p_id = uuid.UUID(str(pharmacy_id)) if pharmacy_id else None
        s_id = uuid.UUID(str(supplier_id)) if supplier_id else None
        c_id = uuid.UUID(str(customer_id)) if customer_id else None
        clean_role = role.strip().lower()

        if normalize_role(clean_role) == "customer" and not p_id:
            raise ValueError("Customer accounts must be linked to a pharmacy.")

        user = User(
            username=uname,
            hashed_password=hash_password(pw),
            full_name=fname,
            role=clean_role,
            pharmacy_id=p_id,
            supplier_id=s_id,
            customer_id=c_id,
            email=clean_email,
            phone=phone if phone else None,
            address=address.strip() if address and address.strip() else None,
            is_active=bool(is_active),
        )
        self.db.add(user)
        self.db.flush()
        if normalize_role(clean_role) == "customer" and not user.customer_id and user.pharmacy_id:
            ensure_user_customer_profile(self.db, user, commit=False)
        self.db.commit()
        self.db.refresh(user)
        created = user
        self.audit_repo.log_action(
            actor_username,
            "CREATE_USER",
            "User",
            str(created.id),
            f"Created user {created.username} with role {created.role}",
            pharmacy_id=p_id
        )
        return self._serialize_user(created)

    def list_users(self, pharmacy_id: Optional[uuid.UUID] = None) -> List[Dict[str, Any]]:
        """Lists users, strictly filtered by pharmacy_id when provided, avoiding N+1 queries."""
        query = self.db.query(User)
        if pharmacy_id is not None:
            query = query.filter(User.pharmacy_id == pharmacy_id)
        users = query.order_by(User.created_at.asc()).all()
        pharm_map = {p.id: p.name for p in self.db.query(Pharmacy).all()}
        return [self._serialize_user(u, pharmacy_names=pharm_map) for u in users]

    def admin_reset_password(
        self,
        user_id: str,
        new_password: Optional[str] = None,
        actor_username: str = "system",
        scoped_pharmacy_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        user = self.user_repo.get_by_id(uuid.UUID(user_id))
        if not user:
            raise ValueError("User not found.")
        if scoped_pharmacy_id is not None and user.pharmacy_id != scoped_pharmacy_id:
            raise PermissionError("Access denied: cannot reset password for user outside your pharmacy.")
        if scoped_pharmacy_id is not None and user.role.lower() == "super_admin":
            raise PermissionError("Access denied: pharmacy owner cannot modify super_admin account.")

        temp_pw = (new_password or "").strip() or f"Tqm@{secrets.token_urlsafe(6)}"
        if len(temp_pw) < 6:
            raise ValueError("Temporary password must be at least 6 characters.")

        user.hashed_password = hash_password(temp_pw)
        user.must_change_password = True
        user.password_reset_at = datetime.now(timezone.utc)
        self.db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
        self.db.commit()
        self.db.refresh(user)

        self.audit_repo.log_action(
            actor_username,
            "ADMIN_RESET_PASSWORD",
            "User",
            str(user.id),
            f"Issued temporary password reset for {user.username} (forced rotation on next login)",
            pharmacy_id=user.pharmacy_id,
        )
        return {
            "id": str(user.id),
            "username": user.username,
            "temporary_password": temp_pw,
            "must_change_password": True,
            "message": "Temporary password issued. Active sessions revoked; password change required on next login.",
        }

    def change_own_password(self, user: User, current_password: str, new_password: str) -> Dict[str, Any]:
        if not verify_password(current_password, user.hashed_password):
            raise ValueError("Current password is incorrect.")
        new_pw = (new_password or "").strip()
        if len(new_pw) < 6:
            raise ValueError("New password must be at least 6 characters long.")
        if new_pw == current_password:
            raise ValueError("New password must differ from current password.")

        user.hashed_password = hash_password(new_pw)
        user.must_change_password = False
        self.user_repo.update(user)
        self.audit_repo.log_action(
            user.username,
            "CHANGE_PASSWORD",
            "User",
            str(user.id),
            "User completed password change / rotation",
            pharmacy_id=user.pharmacy_id,
        )
        return self._serialize_user(user)

    def update_user(
        self,
        user_id: str,
        data: Dict[str, Any],
        actor_username: str = "system",
        scoped_pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        user = self.user_repo.get_by_id(uuid.UUID(user_id))
        if not user:
            raise ValueError("User not found.")
        if scoped_pharmacy_id and user.pharmacy_id != scoped_pharmacy_id:
            raise ValueError("Access denied: user belongs to a different pharmacy.")
        if scoped_pharmacy_id and user.role.lower() in ("super_admin", "owner", "admin") and user.username != actor_username:
            raise ValueError("Access denied: pharmacy owner cannot modify admin/owner roles.")

        self._validate_contact(data.get("email"), data.get("phone"))
        if "full_name" in data and data["full_name"]:
            user.full_name = data["full_name"].strip()
        if "email" in data:
            new_em = data["email"].strip() if data["email"] and str(data["email"]).strip() else None
            if new_em:
                dup = self.user_repo.get_by_email(new_em)
                if dup and dup.id != user.id:
                    raise ValueError(f"Email '{new_em}' already exists.")
            user.email = new_em
        if "phone" in data:
            user.phone = data["phone"].strip() if data["phone"] and str(data["phone"]).strip() else None
        if "address" in data:
            user.address = data["address"].strip() if data["address"] and str(data["address"]).strip() else None
        if "is_active" in data and data["is_active"] is not None:
            if user.username == actor_username and not bool(data["is_active"]):
                raise ValueError("Security block: cannot deactivate your own active account.")
            user.is_active = bool(data["is_active"])
            if not user.is_active:
                self.db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
        if "role" in data and data["role"]:
            new_role = data["role"].strip().lower()
            if user.username == actor_username and new_role != user.role.lower():
                raise ValueError("Security block: you cannot change your own role.")
            if scoped_pharmacy_id and new_role not in {"pharmacist", "cashier", "inventory_manager", "delivery_personnel", "customer"}:
                raise ValueError("Pharmacy owners can only assign Pharmacist, Cashier, Inventory Manager, Delivery Personnel, or Customer roles.")
            user.role = new_role
        if "password" in data and data["password"]:
            user.hashed_password = hash_password(data["password"])

        if normalize_role(user.role) == "customer" and not user.customer_id and user.pharmacy_id:
            ensure_user_customer_profile(self.db, user, commit=False)

        updated = self.user_repo.update(user)
        self.audit_repo.log_action(
            actor_username,
            "UPDATE_USER",
            "User",
            str(updated.id),
            f"Updated user {updated.username} (role={updated.role})",
            pharmacy_id=updated.pharmacy_id
        )
        return self._serialize_user(updated)

    def delete_user(
        self,
        user_id: str,
        actor_username: str = "system",
        scoped_pharmacy_id: Optional[uuid.UUID] = None
    ) -> None:
        user = self.user_repo.get_by_id(uuid.UUID(user_id))
        if not user:
            raise ValueError("User not found.")
        if scoped_pharmacy_id and user.pharmacy_id != scoped_pharmacy_id:
            raise ValueError("Access denied: user belongs to a different pharmacy.")
        if user.username == actor_username:
            raise ValueError("Cannot delete your own active account.")

        if normalize_role(user.role) == "delivery_personnel":
            from app.models.delivery import Delivery
            if self.db.query(Delivery.id).filter(Delivery.courier_id == user.id).first():
                raise ValueError("Cannot delete courier with existing delivery history; disable account instead to preserve audit trail.")

        p_id = user.pharmacy_id
        uname = user.username
        self.user_repo.delete(user)
        self.audit_repo.log_action(
            actor_username,
            "DELETE_USER",
            "User",
            user_id,
            f"Deleted user {uname}",
            pharmacy_id=p_id
        )

    def toggle_user_active(
        self,
        user_id: str,
        actor_username: str = "system",
        scoped_pharmacy_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        user = self.user_repo.get_by_id(uuid.UUID(user_id))
        if not user:
            raise ValueError("User not found.")
        if scoped_pharmacy_id and user.pharmacy_id != scoped_pharmacy_id:
            raise ValueError("Access denied: user belongs to a different pharmacy.")
        if user.username == actor_username:
            raise ValueError("Security block: cannot deactivate your own active account.")
        user.is_active = not user.is_active
        updated = self.user_repo.update(user)
        if not updated.is_active:
            # Revoke active sessions immediately when disabled
            self.db.query(UserSession).filter(UserSession.user_id == updated.id).update({"is_revoked": True})
            self.db.commit()
        self.audit_repo.log_action(
            actor_username,
            "TOGGLE_USER_ACTIVE",
            "User",
            str(updated.id),
            f"Active state set to {updated.is_active}",
            pharmacy_id=updated.pharmacy_id
        )
        return {"id": str(updated.id), "username": updated.username, "is_active": updated.is_active}
