"""Pytest session setup ensuring schema migrations exist before FastAPI TestClient calls."""
import pytest
from app.core.db_migration import run_migrations


@pytest.fixture(scope="session", autouse=True)
def _ensure_migrations():
    run_migrations()
