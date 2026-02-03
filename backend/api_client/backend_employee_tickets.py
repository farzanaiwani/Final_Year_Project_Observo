# ======================================================
# backend/api_client/backend_employee_tickets.py
# API client for employee ticket operations
# ======================================================

import os
import httpx
from typing import List, Dict, Optional
from backend.api_client.base_client import BaseClient
from backend.enums import TicketType

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class BackendEmployeeTickets(BaseClient):
    """Handles all ticket-related API calls for employee users."""

    @classmethod
    async def create_ticket(
        cls,
        ticket_type: TicketType,
        description: str,
        related_log_id: Optional[int] = None
    ) -> Dict:
        """
        Create a new ticket.
        
        Args:
            ticket_type: Ticket category (from TicketType enum)
            description: Ticket description/issue
            related_log_id: Optional detection log ID
        
        Returns:
            Dict with status and ticket_id
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {"status": "error", "message": "No authentication token. Please login first."}

        # Validate ticket_type
        if not isinstance(ticket_type, TicketType):
            return {"status": "error", "message": f"Invalid ticket type: {ticket_type}. Must be a TicketType enum."}

        payload = {
            "ticket_type": ticket_type.value,
            "description": description,
        }
        if related_log_id:
            payload["related_log_id"] = related_log_id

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
                        f"{base}/employee/tickets",
                        json=payload,
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 201:
                        data = r.json()
                        return {
                            "status": "success",
                            "ticket_id": data.get("ticket_id"),
                            "message": data.get("message", "Ticket created successfully"),
                            "timestamp_open": data.get("timestamp_open")
                        }
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Failed to create ticket.")
                    }
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    return {
                        "status": "error",
                        "message": e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    }

        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    async def get_tickets(cls, include_closed: bool = False) -> Dict:
        """
        Get all tickets for the current employee.
        
        Args:
            include_closed: If True, include closed tickets
        
        Returns:
            Dict with status and list of tickets
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {"status": "error", "message": "No authentication token. Please login first."}

        params = {}
        if include_closed:
            params["include_closed"] = "true"

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(
                        f"{base}/employee/tickets",
                        params=params,
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 200:
                        return {
                            "status": "success",
                            "tickets": r.json()
                        }
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Failed to fetch tickets.")
                    }
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    return {
                        "status": "error",
                        "message": e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    }

        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    async def get_ticket_details(cls, ticket_id: int) -> Dict:
        """
        Get full details of a specific ticket including conversation thread.
        
        Args:
            ticket_id: Ticket ID
        
        Returns:
            Dict with status and ticket details
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {"status": "error", "message": "No authentication token. Please login first."}

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(
                        f"{base}/employee/tickets/{ticket_id}",
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 200:
                        return {
                            "status": "success",
                            "ticket": r.json()
                        }
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Failed to fetch ticket details.")
                    }
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    return {
                        "status": "error",
                        "message": e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    }

        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    async def send_reply(cls, ticket_id: int, message: str) -> Dict:
        """
        Send a reply to a ticket conversation.
        
        Args:
            ticket_id: Ticket ID
            message: Reply message text
        
        Returns:
            Dict with status
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {"status": "error", "message": "No authentication token. Please login first."}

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
                        f"{base}/employee/tickets/{ticket_id}/reply",
                        json=payload,
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 201:
                        return {
                            "status": "success",
                            "message": r.json().get("message", "Reply sent successfully")
                        }
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Failed to send reply.")
                    }
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    return {
                        "status": "error",
                        "message": e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    }

        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    async def get_detection_logs_for_reference(cls, limit: int = 50) -> Dict:
        """
        Get detection logs for ticket creation reference.
        
        Args:
            limit: Maximum number of logs to return
        
        Returns:
            Dict with status and list of detection logs
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {"status": "error", "message": "No authentication token. Please login first."}

        params = {"limit": limit}

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(
                        f"{base}/employee/tickets/detection-logs/reference",
                        params=params,
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 200:
                        return {
                            "status": "success",
                            "logs": r.json()
                        }
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Failed to fetch detection logs.")
                    }
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    return {
                        "status": "error",
                        "message": e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    }

        return {"status": "error", "message": "All connection attempts failed"}


