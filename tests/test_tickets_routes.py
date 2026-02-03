# tests/test_tickets_routes.py
import pytest

@pytest.mark.asyncio
async def test_tickets_crud_and_reply(client, db_transaction, admin_token):
    """
    ✅ Full test for Tickets module.
    Covers:
      1️⃣ Fetch active tickets (OPEN + IN_PROGRESS)
      2️⃣ Fetch ticket details + conversation
      3️⃣ Send admin reply
      4️⃣ Update ticket status (closed)
    """
    headers = {"Authorization": f"Bearer {admin_token}"}

    # ---------- 1) Get all active tickets ----------
    res = await client.get("/tickets/", headers=headers)
    assert res.status_code == 200, f"List tickets failed: {res.text}"
    tickets = res.json()
    assert isinstance(tickets, list)

    if not tickets:
        pytest.skip("No active tickets found in test DB, skipping detail/reply tests.")

    ticket_id = tickets[0]["ticket_id"]
    assert ticket_id is not None, "ticket_id missing from response"

    # ---------- 2) Get ticket full details ----------
    res = await client.get(f"/tickets/{ticket_id}", headers=headers)
    assert res.status_code == 200, f"Ticket details failed: {res.text}"
    details = res.json()
    assert "ticket_id" in details
    assert "conversation_thread" in details
    assert isinstance(details["conversation_thread"], list)

    # Verify DB conversation presence (optional)
    db_rows = await db_transaction.fetch(
        "SELECT ticket_id FROM ticket_conversation WHERE ticket_id=$1", ticket_id
    )
    assert isinstance(db_rows, list)

    # ---------- 3) Send admin reply ----------
    reply_payload = {"message_text": "Please provide additional screenshots for verification."}
    res = await client.post(f"/tickets/{ticket_id}/reply", json=reply_payload, headers=headers)
    assert res.status_code in (200, 201), f"Reply failed: {res.text}"
    data = res.json()
    assert data["status"] == "success"

    # Verify DB conversation insertion
    conversation = await db_transaction.fetchrow(
        """
        SELECT message, sender_admin_id 
        FROM ticket_conversation 
        WHERE ticket_id=$1 
        ORDER BY timestamp DESC LIMIT 1
        """,
        ticket_id,
    )
    assert conversation is not None, "No conversation entry found after reply"
    assert "verification" in conversation["message"].lower()

    # ---------- 4) Update ticket status (Closed) ----------
    update_payload = {"status": "RESOLVED_FALSE_POSITIVE"}
    res = await client.patch(f"/tickets/{ticket_id}/status", json=update_payload, headers=headers)
    assert res.status_code == 200, f"Update status failed: {res.text}"
    upd = res.json()
    assert upd["status"] == "success"

    # Verify DB update for closed ticket
    updated_ticket = await db_transaction.fetchrow(
        "SELECT status, resolution_detail, timestamp_closed FROM ticket_management WHERE ticket_id=$1",
        ticket_id
    )
    assert updated_ticket is not None
    assert updated_ticket["status"] == "RESOLVED_FALSE_POSITIVE"
    assert updated_ticket["resolution_detail"] == "False Positive"
    assert updated_ticket["timestamp_closed"] is not None, "timestamp_closed not set for closed ticket"

    # ✅ Optional: revert status back to OPEN (sanity check rollback fixture)
    # This isn’t required, since db_transaction fixture will rollback automatically.
