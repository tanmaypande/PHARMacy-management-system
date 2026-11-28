"""Shared JWT authentication helpers for pytest integration suites."""
from typing import Dict
from fastapi.testclient import TestClient


def login_and_get_token(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, f"Login failed for {username}: {res.status_code} {res.text}"
    data = res.json()
    token = data.get("access_token")
    assert token, f"No access_token returned for {username}: {data}"
    return token


def auth_headers(client: TestClient, username: str, password: str) -> Dict[str, str]:
    token = login_and_get_token(client, username, password)
    return {"Authorization": f"Bearer {token}"}


def make_authed_client(app, username: str = "owner", password: str = "owner123") -> TestClient:
    """Create a TestClient pre-authenticated as the requested seeded stakeholder."""
    client = TestClient(app)
    headers = auth_headers(client, username, password)
    client.headers.update(headers)
    return client
