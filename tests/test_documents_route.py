# tests/test_documents_routes.py
import pytest

# 👇 Choose a valid category from your DocCategory enum (e.g., "FINANCE", "LEGAL", etc.)
DOC_CATEGORY = "FINANCE"  # <-- change this to any valid DocCategory value

@pytest.mark.asyncio
async def test_documents_crud_and_excluded(client, db_transaction, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}

    # ---------- 1) Create monitored document ----------
    create_payload = {
        "asset_name": "Test Document",
        "file_path": r"C:\Documents\TestDocument.pdf",
        "is_application": False,
        "category": DOC_CATEGORY,
        "blur_enabled": "ENABLED"
    }
    res = await client.post("/documents/", json=create_payload, headers=headers)
    assert res.status_code in (201, 200), f"Create failed: {res.text}"
    data = res.json()
    assert data.get("status") in ("created", "success")
    hash_id = data["details"]["hash_id"]

    # Verify in DB (monitored_asset)
    row = await db_transaction.fetchrow(
        "SELECT asset_name, is_application, category, screen_blurring_status "
        "FROM monitored_asset WHERE hash_id=$1",
        hash_id
    )
    assert row is not None, "Created document not found in DB"
    assert row["is_application"] is False
    assert row["screen_blurring_status"] is True  # ENABLED -> True

    # ---------- 2) Get monitored documents ----------
    res = await client.get("/documents/", headers=headers)
    assert res.status_code == 200, f"List failed: {res.text}"
    documents = res.json()
    assert isinstance(documents, list)
    assert any(d["hash_id"] == hash_id for d in documents), "Document missing in GET /documents/"

    # ---------- 3) Update monitored document ----------
    update_payload = {
        "hash_id": hash_id,
        "asset_name": "Updated Document",
        "blur_enabled": "DISABLED"
    }
    res = await client.put("/documents/", json=update_payload, headers=headers)
    assert res.status_code == 200, f"Update failed: {res.text}"
    upd = res.json()
    assert upd.get("status") in ("updated", "success")

    # DB verify update
    updated_row = await db_transaction.fetchrow(
        "SELECT asset_name, screen_blurring_status FROM monitored_asset WHERE hash_id=$1",
        hash_id
    )
    assert updated_row is not None
    assert updated_row["asset_name"] == "Updated Document"
    assert updated_row["screen_blurring_status"] is False

    # ---------- 4) Delete monitored document ----------
    res = await client.delete(f"/documents/{hash_id}", headers=headers)
    assert res.status_code in (200, 204), f"Delete failed: {res.text}"
    deleted = await db_transaction.fetchrow(
        "SELECT 1 FROM monitored_asset WHERE hash_id=$1",
        hash_id
    )
    assert deleted is None, "Document still exists after delete"

    # ---------- 5) Excluded documents: create ----------
    excluded_payload = {
        "asset_name": "ExcludedDoc",
        "file_path": r"C:\Documents\ExcludedDoc.pdf"
    }
    res = await client.post("/documents/excluded/", json=excluded_payload, headers=headers)
    assert res.status_code in (201, 200), f"Excluded create failed: {res.text}"
    ex_data = res.json()
    ex_hash = ex_data["details"]["hash_id"]

    # DB verify excluded entry
    ex_row = await db_transaction.fetchrow(
        "SELECT asset_name, is_application FROM excluded_asset WHERE hash_id=$1",
        ex_hash
    )
    assert ex_row is not None
    assert ex_row["is_application"] is False

    # ---------- 6) Get excluded documents ----------
    res = await client.get("/documents/excluded/", headers=headers)
    assert res.status_code == 200, f"Excluded GET failed: {res.text}"
    excluded_list = res.json()
    assert any(e["hash_id"] == ex_hash for e in excluded_list), "Excluded doc missing from GET list"

    # ---------- 7) Delete excluded document ----------
    res = await client.delete(f"/documents/excluded/{ex_hash}", headers=headers)
    assert res.status_code in (200, 204), f"Excluded delete failed: {res.text}"
    ex_deleted = await db_transaction.fetchrow(
        "SELECT 1 FROM excluded_asset WHERE hash_id=$1",
        ex_hash
    )
    assert ex_deleted is None, "Excluded document still exists after delete"
