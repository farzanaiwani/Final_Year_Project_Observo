# tests/utils/token_fixture.py
import pytest

@pytest.fixture
async def admin_token(client):
    """
    Logs in as the known admin user and returns a valid JWT token.
    Used by any test that requires Authorization header.
    """
    login_payload = {"email": "user@example.com", "password": "stringst"}
    res = await client.post("/auth/login", json=login_payload)
    assert res.status_code == 200, f"Login failed: {res.text}"
    token = res.json().get("access_token")
    assert token, "No token returned from login"
    return token
