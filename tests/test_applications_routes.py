# tests/test_applications_routes.py
import pytest

# 👇 Pick a valid value from backend.enums.AppCategory
CATEGORY = "PRODUCTIVITY"  # <-- change to one of your actual AppCategory values

@pytest.mark.asyncio
async def test_applications_crud_and_excluded(client, db_transaction, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}

    # ---------- 1) Create a monitored application ----------
    create_payload = {
        "asset_name": "TestApp One",
        "file_path": r"C:\Program Files\TestAppOne\app.exe",
        "is_application": True,
        "category": CATEGORY,
        "blur_enabled": "ENABLED"
    }
    res = await client.post("/applications/create", json=create_payload, headers=headers)
    assert res.status_code in (201, 200), f"Create failed: {res.text}"
    create_data = res.json()
    assert create_data.get("status") in ("created", "success")
    hash_id = create_data["details"]["hash_id"]
    assert isinstance(hash_id, str) and len(hash_id) >= 32

    # DB verify (monitored_asset)
    row = await db_transaction.fetchrow(
        "SELECT asset_name, file_path, is_application, category, screen_blurring_status "
        "FROM monitored_asset WHERE hash_id=$1",
        hash_id
    )
    assert row is not None, "Created app not found in DB"
    assert row["asset_name"] == create_payload["asset_name"]
    assert row["is_application"] is True
    # blur_enabled 'ENABLED' => True
    assert row["screen_blurring_status"] is True

    # ---------- 2) List monitored applications ----------
    res = await client.get("/applications/", headers=headers)
    assert res.status_code == 200, f"List failed: {res.text}"
    apps = res.json()
    assert isinstance(apps, list)
    assert any(a["hash_id"] == hash_id for a in apps), "Created app missing in GET /applications/"

    # ---------- 3) Update monitored application ----------
    update_payload = {
        "hash_id": hash_id,
        "asset_name": "TestApp One - Renamed",
        "blur_enabled": "DISABLED"
        # category/file_path can be omitted; MonitoredAssetUpdate should allow partials
    }
    res = await client.put("/applications/update", json=update_payload, headers=headers)
    assert res.status_code == 200, f"Update failed: {res.text}"
    upd = res.json()
    assert upd.get("status") in ("updated", "success")
    new_hash = upd["details"]["hash_id"]  # may be same unless path changed
    assert isinstance(new_hash, str)

    # DB verify update
    row2 = await db_transaction.fetchrow(
        "SELECT asset_name, screen_blurring_status FROM monitored_asset WHERE hash_id=$1",
        new_hash
    )
    assert row2 is not None
    assert row2["asset_name"] == "TestApp One - Renamed"
    # DISABLED => False
    assert row2["screen_blurring_status"] is False

    # ---------- 4) Delete monitored application ----------
    res = await client.delete(f"/applications/delete/{new_hash}", headers=headers)
    assert res.status_code in (200, 204), f"Delete failed: {res.text}"
    # DB verify deletion
    gone = await db_transaction.fetchrow(
        "SELECT 1 FROM monitored_asset WHERE hash_id=$1",
        new_hash
    )
    assert gone is None, "Row still exists after delete"

    # ---------- 5) Excluded applications: create ----------
    ex_create_payload = {
        "asset_name": "ExcludedApp",
        "file_path": r"C:\Program Files\ExcludedApp\excluded.exe"
    }
    res = await client.post("/applications/excluded/create", json=ex_create_payload, headers=headers)
    assert res.status_code in (201, 200), f"Excluded create failed: {res.text}"
    ex_create = res.json()
    assert ex_create.get("status") in ("created", "success")
    ex_hash = ex_create["details"]["hash_id"]

    # DB verify excluded row
    ex_row = await db_transaction.fetchrow(
        "SELECT asset_name, file_path, is_application FROM excluded_asset WHERE hash_id=$1",
        ex_hash
    )
    assert ex_row is not None
    assert ex_row["asset_name"] == ex_create_payload["asset_name"]
    assert ex_row["is_application"] is True  # route enforces app context

    # ---------- 6) Excluded applications: get list ----------
    res = await client.get("/applications/excluded/get", headers=headers)
    assert res.status_code == 200, f"Excluded get failed: {res.text}"
    excluded_list = res.json()
    assert isinstance(excluded_list, list)
    assert any(x["hash_id"] == ex_hash for x in excluded_list), "Excluded app not in GET list"

    # ---------- 7) Excluded applications: delete ----------
    res = await client.delete(f"/applications/excluded/delete/{ex_hash}", headers=headers)
    assert res.status_code in (200, 204), f"Excluded delete failed: {res.text}"

    # DB verify deletion
    ex_gone = await db_transaction.fetchrow(
        "SELECT 1 FROM excluded_asset WHERE hash_id=$1",
        ex_hash
    )
    assert ex_gone is None, "Excluded row still exists after delete"
