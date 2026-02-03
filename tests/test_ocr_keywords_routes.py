# tests/test_ocr_keywords_routes.py
import pytest

@pytest.mark.asyncio
async def test_ocr_keywords_full_flow(client, db_transaction, admin_token):
    """
    Simplified OCR Keywords test.
    We are removing False Positive routes until user-token routes exist.
    Tests:
    1. Create keyword
    2. List keywords
    3. Delete keyword
    """
    headers = {"Authorization": f"Bearer {admin_token}"}

    # ---------- 1) Create OCR keyword ----------
    create_payload = {
        "keyword_text": "salary",
        "keyword_type": "CONTEXTUAL_KEYWORD"
    }

    res = await client.post("/ocr-keywords/", json=create_payload, headers=headers)
    assert res.status_code in (201, 200), f"Create failed: {res.text}"

    data = res.json()
    assert data["status"] in ("success", "created")

    keyword_value = create_payload["keyword_text"].lower()

    # Verify DB
    row = await db_transaction.fetchrow(
        """
        SELECT keyword_id, keyword_value, keyword_type, is_active
        FROM ocr_keywords
        WHERE keyword_value=$1
        """,
        keyword_value,
    )
    assert row is not None, "Keyword not created in DB"
    keyword_id = row["keyword_id"]
    assert row["is_active"] is True

    # ---------- 2) Get OCR keywords ----------
    res = await client.get("/ocr-keywords/", headers=headers)
    assert res.status_code == 200, f"List failed: {res.text}"

    keywords = res.json()
    assert isinstance(keywords, list)
    assert any(k["keyword_text"].lower() == keyword_value for k in keywords), \
        "Keyword missing in GET list"

    # ---------- 3) Delete OCR keyword ----------
    res = await client.delete(f"/ocr-keywords/{keyword_id}", headers=headers)
    assert res.status_code in (200, 204), f"Delete failed: {res.text}"

    gone = await db_transaction.fetchrow(
        "SELECT 1 FROM ocr_keywords WHERE keyword_id=$1",
        keyword_id,
    )
    assert gone is None, "Keyword still exists after delete"
