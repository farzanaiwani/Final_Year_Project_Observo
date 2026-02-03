# tests/test_settings_routes.py
import pytest

@pytest.mark.asyncio
async def test_settings_endpoints(client, db_transaction, admin_token):
    """
    ✅ Full test for Settings module.
    Covers:
      1️⃣ Fetch all settings
      2️⃣ Update a single setting
      3️⃣ Bulk update settings
      4️⃣ Reset settings to defaults
    """
    headers = {"Authorization": f"Bearer {admin_token}"}

    # ---------- 1) Get all settings ----------
    res = await client.get("/settings/", headers=headers)
    assert res.status_code == 200, f"Fetch settings failed: {res.text}"
    settings = res.json()
    assert isinstance(settings, list), "Expected list of settings"
    assert any(s["setting_key"] == "YOLO_SENSITIVITY_THRESHOLD" for s in settings), \
        "YOLO_SENSITIVITY_THRESHOLD missing in fetched settings"

    # Pick one setting to update
    setting_to_update = next(
        (s for s in settings if s["setting_key"] == "YOLO_SENSITIVITY_THRESHOLD"),
        settings[0]
    )
    original_value = setting_to_update["setting_value"]

    # ---------- 2) Update a single setting ----------
    new_value = "85" if original_value != "85" else "70"
    payload = {
        "setting_key": setting_to_update["setting_key"],
        "setting_value": new_value
    }

    res = await client.patch("/settings/", json=payload, headers=headers)
    assert res.status_code == 200, f"Update setting failed: {res.text}"
    data = res.json()
    assert data["status"] == "success"

    # Verify DB change
    row = await db_transaction.fetchrow(
        "SELECT config_value FROM system_config WHERE config_key=$1",
        setting_to_update["setting_key"],
    )
    assert row is not None, "Setting not found in DB"
    assert row["config_value"] == new_value, "Setting value not updated in DB"

    # ---------- 3) Bulk update settings ----------
    bulk_payload = {
        "updates": [
            {"setting_key": "YOLO_SENSITIVITY_THRESHOLD", "setting_value": "75"},
            {"setting_key": "OCR_SENSITIVITY_THRESHOLD", "setting_value": "65"},
        ]
    }

    res = await client.patch("/settings/bulk", json=bulk_payload, headers=headers)
    assert res.status_code == 200, f"Bulk update failed: {res.text}"
    bulk_data = res.json()
    assert bulk_data["status"] == "success"

    # Verify DB after bulk
    yolo_val = await db_transaction.fetchval(
        "SELECT config_value FROM system_config WHERE config_key='YOLO_SENSITIVITY_THRESHOLD'"
    )
    ocr_val = await db_transaction.fetchval(
        "SELECT config_value FROM system_config WHERE config_key='OCR_SENSITIVITY_THRESHOLD'"
    )
    assert yolo_val == "75"
    assert ocr_val == "65"

    # ---------- 4) Reset all settings ----------
    res = await client.post("/settings/reset", headers=headers)
    assert res.status_code == 200, f"Reset failed: {res.text}"
    reset_data = res.json()
    assert reset_data["status"] == "success"
    assert "default" in reset_data["message"].lower()

    # Verify DB default restoration for one known key
    restored = await db_transaction.fetchval(
        "SELECT config_value FROM system_config WHERE config_key='HIGH_RISK_THRESHOLD'"
    )
    assert restored == "5", "Reset did not restore default HIGH_RISK_THRESHOLD value"
