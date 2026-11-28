"""
FastAPI Authentication Dependencies.
Validates Bearer JWT tokens, checks server-side session revocation,
verifies user active state and pharmacy account status.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User, UserSession
from app.models.pharmacy import Pharmacy

bearer_scheme = HTTPBearer(auto_error=False)


def _load_authenticated_user(token: str, db: Session) -> User:
    try:
        payload = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id_str = payload.get("sub")
    jti = payload.get("jti")

    try:
        user_uuid = uuid.UUID(str(user_id_str))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in token.",
        )

    # Check server-side session revocation
    session_rec = db.query(UserSession).filter(UserSession.jti == jti).first()
    if session_rec:
        if session_rec.is_revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been logged out or revoked. Please sign in again.",
            )
        if session_rec.expires_at < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has expired. Please sign in again.",
            )
    else:
        # Tokens without an active UserSession record are rejected
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unknown or invalidated session. Please sign in again.",
        )

    # Always resolve user role & pharmacy_id directly from DB (never trust client claims)
    user = db.query(User).filter(User.id == user_uuid).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive or deactivated.",
        )

    # Verify pharmacy status for tenant-bound users
    pharmacy_name = "Global System"
    if user.pharmacy_id:
        pharmacy = db.query(Pharmacy).filter(Pharmacy.id == user.pharmacy_id).first()
        if not pharmacy:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Assigned pharmacy record was not found.",
            )
        if user.role != "super_admin" and pharmacy.status.lower() != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Pharmacy '{pharmacy.name}' is currently {pharmacy.status}. Contact Super Admin.",
            )
        pharmacy_name = pharmacy.name

    # Attach non-persistent convenience attributes for downstream routes
    setattr(user, "_current_jti", jti)
    setattr(user, "_pharmacy_name", pharmacy_name)
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Strictly requires a valid, unrevoked Bearer token."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _load_authenticated_user(credentials.credentials, db)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Resolves user if token is provided, otherwise None."""
    if not credentials or not credentials.credentials:
        return None
    return _load_authenticated_user(credentials.credentials, db)
