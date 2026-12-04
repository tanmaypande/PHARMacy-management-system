"""
Security primitives for MediCare Pharmacy Management System.
Handles password hashing/verification and JWT token issuance/validation.
"""
import hashlib
import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, Tuple
from jose import JWTError, jwt
from app.core.config import settings

_LEGACY_SALT = "medicare_pms_salt_tqm_2026"
_PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    """Hash password with per-user random salt using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def needs_rehash(hashed_password: Optional[str]) -> bool:
    return not (hashed_password or "").startswith("pbkdf2_sha256$")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify plain password against PBKDF2-HMAC-SHA256 or legacy salted SHA-256 hash."""
    if not plain_password or not hashed_password:
        return False
    if hashed_password.startswith("pbkdf2_sha256$"):
        try:
            _, iter_str, salt_hex, digest_hex = hashed_password.split("$", 3)
            dk = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                bytes.fromhex(salt_hex),
                int(iter_str),
            )
            return hmac.compare_digest(dk.hex(), digest_hex)
        except Exception:
            return False
    legacy_digest = hashlib.sha256(f"{_LEGACY_SALT}{plain_password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy_digest, hashed_password)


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
