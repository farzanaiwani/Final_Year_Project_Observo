# tests/test_detection_logs_routes.py
import pytest
from unittest.mock import patch

@pytest.mark.asyncio
@patch("backend.routes.detection_logs.boto3.client")  # prevent real AWS call
async def test_detection_logs_full_flow(mock_boto_client, client, db_transaction, admin_token):
    """
    ✅ Full test for Detection Logs module.
    Covers create → list → review → export.
    """
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Mock S3 presigned URLs
    mock_s3_instance = mock_boto_client.return_value
    mock_s3_instance.generate_presigned_url.side_effect = lambda *a, **kw: f"https://fake-s3/{kw['Params']['Key']}"

    # ---------- 1) Create detection log ----------
    create_payload = {
        "user_id": "U0001",                # must exist in user_profile
        "device_name": "LAPTOP-123",
        "hash_id": "abc123hash",
        "trigger_type": "OCR",             # or "MONITORING_LIST"
        "confidence_score": 0.97,
        "webcam_url": None,
        "screen_url": None,
        "asset_name": "Salary_Sheet.pdf"
    }

    res = await client.post("/detection-logs/", json=create_payload, headers=headers)
    assert res.status_code in (201, 200), f"Create failed: {res.text}"
    data = res.json()
    assert data["status"] == "created"
    assert "upload_urls" in data
    log_id = data["log_id"]

    # DB verify insertion
    row = await db_transaction.fetchrow(
        "SELECT log_id, severity, review_status FROM detection_log WHERE log_id=$1", log_id
    )
    assert row is not None, "Detection log not inserted"
    assert row["severity"] == "High"
    assert row["review_status"] == "New"

    # ---------- 2) Get detection logs ----------
    res = await client.get("/detection-logs/", headers=headers)
    assert res.status_code == 200, f"List failed: {res.text}"
    logs = res.json()
    assert isinstance(logs, list)
    assert any(l["log_id"] == log_id for l in logs), "Log missing in GET /detection-logs"

    # ---------- 3) Mark detection reviewed ----------
    update_payload = {
        "review_status": "False Positive",
        "notes": "Camera glare caused false detection"
    }
    res = await client.put(f"/detection-logs/{log_id}/review", json=update_payload, headers=headers)
    assert res.status_code == 200, f"Mark review failed: {res.text}"
    review_data = res.json()
    assert review_data["status"] == "success"

    # DB verify review update + false_positive_detection record
    reviewed = await db_transaction.fetchrow(
        "SELECT review_status, review_notes FROM detection_log WHERE log_id=$1", log_id
    )
    assert reviewed["review_status"] == "False Positive"
    assert "glare" in reviewed["review_notes"].lower()

    fp = await db_transaction.fetchrow(
        "SELECT * FROM false_positive_detection WHERE original_log_id=$1", log_id
    )
    assert fp is not None, "False positive detection not created"

    # ---------- 4) Export detection logs ----------
    res = await client.get("/detection-logs/export", headers=headers)
    assert res.status_code == 200, f"Export failed: {res.text}"
    export_data = res.json()
    assert export_data["status"] == "success"
    csv_content = export_data["csv_content"]
    assert "Log ID" in csv_content and "User ID" in csv_content
