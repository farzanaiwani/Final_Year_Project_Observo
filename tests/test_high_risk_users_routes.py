# tests/test_high_risk_users_routes.py
import pytest

@pytest.mark.asyncio
async def test_fetch_high_risk_users(client, db_transaction, admin_token):
    """
    ✅ Test the High-Risk Users endpoint.
    Confirms route returns valid list and optional DB consistency check.
    """
    headers = {"Authorization": f"Bearer {admin_token}"}
    threshold = 3

    # ---------- 1) GET /high-risk-users ----------
    res = await client.get(f"/high-risk-users/?threshold={threshold}", headers=headers)
    assert res.status_code == 200, f"High-risk fetch failed: {res.text}"

    users = res.json()
    assert isinstance(users, list), "Expected list of high-risk users"

    # If test data is empty, endpoint should safely return []
    if users:
        sample = users[0]
        expected_keys = {
            "user_id",
            "name",
            "department",
            "contact_number",
            "num_detections_30d",
            "last_detection_ts",
        }
        assert expected_keys.issubset(sample.keys()), "Response missing expected fields"

        # ---------- 2) DB validation (optional) ----------
        # Verify consistency if detection_log has data
        row = await db_transaction.fetchrow(
            """
            SELECT COUNT(d.log_id) AS detections
            FROM detection_log d
            JOIN user_profile u ON u.profile_id = d.belongs_to
            WHERE u.user_id = $1 AND d.timestamp >= (NOW() - INTERVAL '30 days')
            """,
            sample["user_id"],
        )
        assert row is None or row["detections"] >= threshold, (
            f"User {sample['user_id']} has fewer detections than threshold"
        )
