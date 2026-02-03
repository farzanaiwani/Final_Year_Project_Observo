# tests/test_users_routes.py
import pytest

@pytest.mark.asyncio
async def test_create_list_delete_user(client, db_transaction, admin_token):
    """
    ✅ End-to-end test for the Users module.
    Covers POST /users/, GET /users/, and DELETE /users/{id}.
    """

    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1️⃣ Create new user
    new_user = {
        "full_name": "Test User",
        "email": "test_user@example.com",
        "phone_number": "0123456789",
        "department": "IT",
        "job_position": "QA Engineer"
    }

    res = await client.post("/users/", json=new_user, headers=headers)
    assert res.status_code in (201, 200), f"Unexpected response: {res.text}"
    data = res.json()
    assert data["status"] == "success"
    user_id = data["details"]["user_id"]
    assert user_id.startswith("U")

    # 2️⃣ Check that user exists in DB
    row = await db_transaction.fetchrow(
        "SELECT full_name, email FROM user_profile WHERE user_id=$1", user_id
    )
    assert row is not None
    assert row["email"] == new_user["email"]

    # 3️⃣ Fetch all users and confirm our user appears in list
    res = await client.get("/users/", headers=headers)
    assert res.status_code == 200
    payload = res.json()
    assert isinstance(payload, dict)
    assert "results" in payload
    found = any(u["email"] == new_user["email"] for u in payload["results"])
    assert found, "Created user not found in GET /users/ response"

    # 4️⃣ Delete the user
    res = await client.delete(f"/users/{user_id}", headers=headers)
    assert res.status_code in (200, 204)
    result = res.json()
    assert result["status"] == "deleted"

    # 5️⃣ Verify deletion in DB
    deleted_row = await db_transaction.fetchrow(
        "SELECT * FROM user_profile WHERE user_id=$1", user_id
    )
    assert deleted_row is None, "User record still exists after delete"
