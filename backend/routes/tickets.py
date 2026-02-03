from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import List
from backend.schema import (
    UserTicketRead,
    UserTicketUpdate,
    TicketConversationCreate,
)
from backend.dependencies.auth_dependency import get_current_admin
from backend.dependencies.audit_logger import log_admin_action

router = APIRouter(prefix="/tickets", tags=["Tickets"])



# 1.Fetch all active tickets
@router.get("/", status_code=status.HTTP_200_OK)
async def get_active_tickets(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    """Fetch all active tickets (OPEN + IN_PROGRESS) for the admin console table."""
    print(">>> HIT TICKETS ROUTE <<<")
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        tickets = await db.get_all_tickets(active_only=True)
        
        # Normalize legacy ticket_type values and convert to JSON-serializable format
        # Bypass Pydantic validation entirely using JSONResponse
        rows = []
        for ticket in tickets:
            # Convert to dict if needed
            if isinstance(ticket, dict):
                data = ticket.copy()
            elif hasattr(ticket, "__dict__"):
                data = ticket.__dict__.copy()
                # Remove SQLAlchemy internals
                data.pop("_sa_instance_state", None)
            else:
                # Fallback: try to access attributes directly
                data = {
                    "ticket_id": getattr(ticket, "ticket_id", None),
                    "ticket_type": getattr(ticket, "ticket_type", None),
                    "user_id": getattr(ticket, "user_id", None),
                    "user_name": getattr(ticket, "user_name", None),
                    "department": getattr(ticket, "department", None),
                    "status": getattr(ticket, "status", None),
                    "ticket_age": getattr(ticket, "ticket_age", None),
                    "subject": getattr(ticket, "subject", None),
                    "description": getattr(ticket, "description", None),
                    "created_at": getattr(ticket, "created_at", None),
                }
            
            # Normalize ticket_type
            if data.get("ticket_type") == "FALSE_POSITIVE":
                data["ticket_type"] = "FALSPOSITIVE_REPORT"
            
            # Convert datetime to ISO string for JSON serialization
            if "created_at" in data and data["created_at"]:
                if hasattr(data["created_at"], "isoformat"):
                    data["created_at"] = data["created_at"].isoformat()
            
            rows.append(data)
        
        return JSONResponse(content=rows)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch tickets: {e}")



# 2.Fetch full ticket details (clicked row)
@router.get("/{ticket_id}", status_code=status.HTTP_200_OK)
async def get_ticket_full_info(
    request: Request,
    ticket_id: int,
    current_admin=Depends(get_current_admin),
):
    """Retrieve a ticket's details + conversation thread + related detection log (if any)."""
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        ticket_info = await db.get_ticket_details(ticket_id)
        if not ticket_info:
            raise HTTPException(status_code=404, detail="Ticket not found")

        conversation = await db.get_conversation_thread(ticket_id)
        ticket_info["conversation_thread"] = conversation
        return ticket_info

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch ticket details: {e}")



# 3.Send a reply (admin)
@router.post("/{ticket_id}/reply", status_code=status.HTTP_201_CREATED)
@log_admin_action("ticket_conversation", "CREATE")
async def send_reply(
    request: Request,
    ticket_id: int,
    message: TicketConversationCreate,
    current_admin=Depends(get_current_admin),
):
    """Add an admin reply to a ticket's conversation thread."""
    db = request.app.state.db_handler
    try:
        # Directly add message (no need for ticket_id check or sender_user_id)
        await db.add_conversation(
            {
                "ticket_id": ticket_id,
                "message_text": message.message_text,
            },
            is_admin=True,
            admin_id=current_admin["admin_id"],
        )
        return {"status": "success", "message": "Reply added successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send reply: {e}")




# 4.Update ticket status (right-click)
@router.patch("/{ticket_id}/status", status_code=status.HTTP_200_OK)
@log_admin_action("ticket_management", "UPDATE")
async def update_ticket_status(
    request: Request,
    ticket_id: int,
    data: UserTicketUpdate,
    current_admin=Depends(get_current_admin),
):
    """Update the status of a specific ticket (e.g. from OPEN → RESOLVED)."""
    db = request.app.state.db_handler  # ✅ unified handler
    ticket_data = data.dict()
    try:
        await db.update_ticket_status(ticket_id, ticket_data)
        return {
            "status": "success",
            "message": f"Ticket {ticket_id} updated by admin {current_admin['admin_id']}",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update ticket: {e}")
