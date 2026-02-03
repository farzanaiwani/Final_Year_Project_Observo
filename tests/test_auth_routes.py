# tests/test_auth_routes.py
import pytest

@pytest.mark.asyncio
async def test_register_and_login(client, db_transaction):
    # 1️⃣ Register a new admin
    payload = {
        "full_name": "Test Admin",
        "email": "temp_admin@example.com",
        "password": "stringst"
    }
    res = await client.post("/auth/register", json=payload)
    assert res.status_code in (201, 400)
    data = res.json()

    if res.status_code == 201:
        assert data["status"] == "success"

        # 2️⃣ Verify record in DB
        row = await db_transaction.fetchrow(
            "SELECT email FROM admin_accounts WHERE email=$1",
            payload["email"]
        )
        assert row and row["email"] == payload["email"]

    # 3️⃣ Login with a known admin account (pre-seeded)
    login_payload = {"email": "user@example.com", "password": "stringst"}
    res = await client.post("/auth/login", json=login_payload)
    assert res.status_code == 200
    login_data = res.json()
    assert login_data["status"] == "success"
    assert "access_token" in login_data
