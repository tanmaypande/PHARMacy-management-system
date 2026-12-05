"""Pytest session setup using an isolated PostgreSQL test database so live data is never modified."""
import os
from urllib.parse import urlparse, urlunparse
from dotenv import load_dotenv
import psycopg
import pytest


def _configure_isolated_test_database() -> str:
    load_dotenv(".env")
    base_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@localhost:5432/pharmacy_management",
    )
    parsed = urlparse(base_url)
    db_name = (parsed.path or "/pharmacy_management").lstrip("/") or "pharmacy_management"
    if not db_name.endswith("_test"):
        test_db_name = f"{db_name}_test"
    else:
        test_db_name = db_name

    test_url = urlunparse(parsed._replace(path=f"/{test_db_name}"))
    os.environ["DATABASE_URL"] = test_url
    os.environ["SEED_DEMO_DATA"] = "1"

    # Ensure test database exists on PostgreSQL server
    admin_url = base_url.replace("postgresql+psycopg://", "postgresql://")
    admin_parsed = urlparse(admin_url)
    maintenance_url = urlunparse(admin_parsed._replace(path="/postgres"))
    with psycopg.connect(maintenance_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (test_db_name,),
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{test_db_name}"')
    return test_url


_configure_isolated_test_database()

from app.core.db_migration import init_db_and_seed  # noqa: E402
import app.models  # noqa: F401 - register all ORM models before create_all

# Run before module-level test collection (some test modules call make_authed_client at import time)
init_db_and_seed(seed_demo=True)

# Ensure legacy 'admin' test fixture user exists in isolated test DB
from app.core.database import SessionLocal  # noqa: E402
from app.services.auth_service import AuthService  # noqa: E402
with SessionLocal() as _db:
    AuthService(_db).seed_default_admin_if_empty()
    from app.models.user import User  # noqa: E402
    from app.models.pharmacy import Pharmacy  # noqa: E402
    from app.core.security import hash_password  # noqa: E402
    if not _db.query(User).filter(User.username == "admin").first():
        _p = _db.query(Pharmacy).filter(Pharmacy.license_number == "DL-2026-MEDICARE-01").first()
        _db.add(User(
            username="admin",
            hashed_password=hash_password("admin123"),
            full_name="Dr. Pharmacist (Admin)",
            role="admin",
            pharmacy_id=_p.id if _p else None,
            is_active=True,
        ))
        _db.commit()


@pytest.fixture(scope="session", autouse=True)
def _ensure_migrations():
    yield
