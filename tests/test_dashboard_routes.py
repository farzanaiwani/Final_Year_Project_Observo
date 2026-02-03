# tests/test_dashboard_routes.py
import pytest

@pytest.mark.asyncio
async def test_dashboard_endpoint(client, db_transaction, admin_token):
    """
    ✅ Tests the /dashboard endpoint.
    Covers:
      1️⃣ Period filter (today/week/month)
      2️⃣ Valid response structure
      3️⃣ Numeric + list field validation
    """
    headers = {"Authorization": f"Bearer {admin_token}"}

    # ---------- 1) Fetch dashboard data (default: today) ----------
    res = await client.get("/dashboard/", headers=headers)
    assert res.status_code == 200, f"Dashboard fetch failed: {res.text}"
    data = res.json()

    # ---------- 2) Validate basic structure ----------
    expected_keys = {
        "total_alerts",
        "alert_breakdown",
        "users_in_monitoring",
        "total_users",
        "apps_in_monitoring",
        "total_apps",
        "docs_in_monitoring",
        "total_docs",
        "tickets_open",
        "tickets_open_4h_plus",
        "top_users_by_alert",
        "top_assets_by_alert",
        "top_ocr_keywords_triggered",
        "top_ocr_false_positives",
        "heatmap_data",
        "monthly_trend_data",
    }

    assert expected_keys.issubset(data.keys()), f"Missing keys in dashboard response: {set(expected_keys) - set(data.keys())}"

    # ---------- 3) Field type checks ----------
    assert isinstance(data["total_alerts"], int)
    assert isinstance(data["alert_breakdown"], dict)
    assert "ocr_alerts" in data["alert_breakdown"]
    assert "monitoring_alerts" in data["alert_breakdown"]

    # Monitoring counts
    for k in ["users_in_monitoring", "total_users", "apps_in_monitoring", "total_apps", "docs_in_monitoring", "total_docs"]:
        assert isinstance(data[k], int), f"{k} should be integer"

    # Ticket summary
    assert isinstance(data["tickets_open"], int)
    assert isinstance(data["tickets_open_4h_plus"], int)

    # Top lists
    for list_key in [
        "top_users_by_alert",
        "top_assets_by_alert",
        "top_ocr_keywords_triggered",
        "top_ocr_false_positives",
    ]:
        assert isinstance(data[list_key], list)
        for item in data[list_key]:
            assert "name" in item and "count" in item

    # Visualization data
    assert isinstance(data["heatmap_data"], list)
    assert isinstance(data["monthly_trend_data"], list)

    # ---------- 4) Test period variants (week, month) ----------
    for period in ["week", "month"]:
        res = await client.get(f"/dashboard/?period={period}", headers=headers)
        assert res.status_code == 200, f"Dashboard period={period} failed: {res.text}"
        data_variant = res.json()
        assert isinstance(data_variant["total_alerts"], int)

    # ---------- 5) Sanity check: query database to ensure data source consistency ----------
    total_alerts_db = await db_transaction.fetchval("SELECT COUNT(*) FROM detection_log;")
    assert data["total_alerts"] >= 0
    # We don't require equality because /dashboard filters by time period,
    # but value should not exceed DB total count.
    assert data["total_alerts"] <= total_alerts_db

    # ✅ End of test
