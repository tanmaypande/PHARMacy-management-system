"""
Security primitives for MediCare Pharmacy Management System.
Handles password hashing/verification and JWT token issuance/validation.
"""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, Tuple
from jose import JWTError, jwt
from app.core.config import settings

_LEGACY_SALT = "medicare_pms_salt_tqm_2026"


def hash_password(password: str) -> str:
    """Secure salted SHA-256 hash compatible with seeded stakeholder accounts."""
    return hashlib.sha256(f"{_LEGACY_SALT}{password}".encode("utf-8")).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify plain password against stored hash."""
    if not plain_password or not hashed_password:
        return False
    return hash_password(plain_password) == hashed_password


def create_access_token(
    user_id: str,
    username: str,
    role: str,
    pharmacy_id: Optional[str] = None,
    expires_delta: Optional[timedelta] = None
) -> Tuple[str, str, datetime]:
    """
    Create a signed JWT token with unique session JTI.
    Returns (encoded_jwt, jti, expires_at).
    """
    jti = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))

    payload: Dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "pharmacy_id": str(pharmacy_id) if pharmacy_id else None,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    encoded_jwt = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt, jti, expire


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate JWT signature & expiration."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if not payload.get("sub") or not payload.get("jti"):
            raise ValueError("Malformed token payload.")
        return payload
    except JWTError as exc:
        raise ValueError(f"Invalid or expired authentication token: {exc}") from exc
