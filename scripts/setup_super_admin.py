"""
Idempotent Super Admin provisioning / configuration CLI using AuthService & RBAC.
Never hardcodes or stores plaintext passwords; uses AuthService.admin_reset_password
when password rotation is explicitly requested.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User
from app.services.auth_service import AuthService


def configure_super_admin(email: str, full_name: str, reset_password: bool = False) -> dict:
    clean_email = email.strip().lower()
    clean_name = full_name.strip()
    if not clean_email or "@" not in clean_email:
        raise ValueError("Valid Super Admin email is required.")
    if not clean_name:
        raise ValueError("Super Admin full name is required.")

    with SessionLocal() as db:
        auth_svc = AuthService(db)
        # Demote/remove conflicting super_admin assignments if another account exists
        existing_sa = (
            db.query(User)
            .filter((User.email == clean_email) | (User.role == "super_admin"))
            .order_by(User.created_at.asc())
            .all()
        )
        primary = next((u for u in existing_sa if (u.email or "").lower() == clean_email), None)
        if primary is None and existing_sa:
            primary = existing_sa[0]

        for other in existing_sa:
            if primary and other.id != primary.id and other.role == "super_admin":
                other.role = "owner" if other.pharmacy_id else "cashier"
                other.is_active = False

        if primary is None:
            import secrets
            temp_pw = f"Tqm@{secrets.token_urlsafe(8)}"
            primary = User(
                username=clean_email,
                hashed_password=hash_password(temp_pw),
                full_name=clean_name,
                role="super_admin",
                pharmacy_id=None,
                customer_id=None,
                supplier_id=None,
                email=clean_email,
                is_active=True,
                must_change_password=True,
            )
            db.add(primary)
            db.commit()
            db.refresh(primary)
            return {
                "id": str(primary.id),
                "username": primary.username,
                "full_name": primary.full_name,
                "email": primary.email,
                "role": primary.role,
                "must_change_password": True,
                "temporary_password": temp_pw,
            }

        primary.username = clean_email
        primary.email = clean_email
        primary.full_name = clean_name
        primary.role = "super_admin"
        primary.pharmacy_id = None
        primary.customer_id = None
        primary.supplier_id = None
        primary.is_active = True
        db.commit()
        db.refresh(primary)

        result = {
            "id": str(primary.id),
            "username": primary.username,
            "full_name": primary.full_name,
            "email": primary.email,
            "role": primary.role,
            "must_change_password": bool(primary.must_change_password),
        }
        if reset_password:
            reset_info = auth_svc.admin_reset_password(
                user_id=str(primary.id),
                new_password=None,
                actor_username="system_cli",
                scoped_pharmacy_id=None,
            )
            result["must_change_password"] = True
            result["temporary_password"] = reset_info["temporary_password"]
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Configure official Super Admin account")
    parser.add_argument("--email", default="tanmaypandey4243@gmail.com")
    parser.add_argument("--name", default="Tanmay Pandey")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    info = configure_super_admin(args.email, args.name, reset_password=args.reset_password)
    print(info)
