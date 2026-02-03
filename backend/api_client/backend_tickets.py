# backend/api_client/backend_tickets.py
import os
import httpx
from datetime import datetime, timedelta, timezone
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8001")

class TicketsBackend(BaseClient):
    """Handles REST communication with FastAPI /tickets routes."""

    @classmethod
    async def fetch_all_tickets(cls):
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(f"{base}/tickets/", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[TicketsBackend] Connection error fetching tickets: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[TicketsBackend] HTTP error fetching tickets: {e}")
                    return []

        print("[TicketsBackend] Connection error fetching tickets: All connection attempts failed")
        return []


    @classmethod
    async def fetch_ticket_details(cls, ticket_id: int):
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(f"{base}/tickets/{ticket_id}", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[TicketsBackend] Connection error fetching ticket {ticket_id}: {e}")
                    return None
                except httpx.HTTPStatusError as e:
                    print(f"[TicketsBackend] HTTP error fetching ticket {ticket_id}: {e}")
                    return None

        print(f"[TicketsBackend] Connection error fetching ticket {ticket_id}: All connection attempts failed")
        return None

    @classmethod
    async def fetch_ticket_conversation(cls, ticket_id: int):
        """Fetch details + conversation and map to UI shape."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(f"{base}/tickets/{ticket_id}", headers=headers, timeout=10)
                    r.raise_for_status()
                    raw = r.json() or {}

                    log_details = {
                        "log_id": raw.get("log_id"),
                        "file_name": raw.get("asset_name"),
                        "destination": raw.get("device_name"),
                        "sensitive_data": raw.get("source_hash_id"),
                        "user_description": raw.get("user_description"),
                        "webcam_frame_url": raw.get("webcam_url"),
                        "screen_frame_url": raw.get("screen_url"),
                    }

                    # Prepare Malaysia timezone (UTC+8)
                    tz_malaysia = ZoneInfo("Asia/Kuala_Lumpur") if ZoneInfo else timezone(timedelta(hours=8))

                    conversation = []
                    for m in raw.get("conversation_thread", []) or []:
                        # Format timestamp to local Malaysia time, show up to minutes
                        ts_str = m.get("sent_at")
                        ts_fmt = ts_str
                        if ts_str:
                            try:
                                ts = datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
                                ts_local = ts.astimezone(tz_malaysia)
                                ts_fmt = ts_local.strftime("%Y-%m-%d %H:%M")
                            except Exception:
                                # Fallback to raw string if parsing fails
                                ts_fmt = str(ts_str)
                        conversation.append({
                            "timestamp": ts_fmt,
                            "author": m.get("sender_name"),
                            "message": m.get("message"),
                        })

                    return {"log_details": log_details, "conversation": conversation}
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[TicketsBackend] Connection error fetching conversation for ticket {ticket_id}: {e}")
                    return {"log_details": {}, "conversation": []}
                except httpx.HTTPStatusError as e:
                    print(f"[TicketsBackend] HTTP error fetching conversation for ticket {ticket_id}: {e}")
                    return {"log_details": {}, "conversation": []}

        print(f"[TicketsBackend] Connection error fetching conversation for ticket {ticket_id}: All connection attempts failed")
        return {"log_details": {}, "conversation": []}


    @classmethod
    async def send_admin_reply(cls, ticket_id: int, author: str, message: str):
        headers = cls.auth_header()
        # FastAPI expects TicketConversationCreate with field: message_text
        payload = {"message_text": message}

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.post(
                        f"{base}/tickets/{ticket_id}/reply",
                        json=payload,
                        headers=headers,
                        timeout=10,
                    )
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[TicketsBackend] Connection error posting reply: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[TicketsBackend] HTTP error posting reply: {e}")
                    return {"status": "error", "message": str(e)}

        print("[TicketsBackend] Connection error posting reply: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    async def update_ticket_status(cls, ticket_id: int, new_status: str):
        headers = cls.auth_header()
        payload = {"status": new_status}

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.patch(f"{base}/tickets/{ticket_id}/status",
                                           json=payload, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[TicketsBackend] Connection error updating ticket {ticket_id}: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[TicketsBackend] HTTP error updating ticket {ticket_id}: {e}")
                    return {"status": "error", "message": str(e)}

        print(f"[TicketsBackend] Connection error updating ticket {ticket_id}: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}
