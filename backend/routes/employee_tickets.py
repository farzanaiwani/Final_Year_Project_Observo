# ======================================================
# backend/routes/employee_tickets.py
# Employee ticket management routes
# ======================================================

from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import List, Optional
from backend.schema import (
    EmployeeTicketCreate,
    EmployeeTicketResponse,
    EmployeeTicketDetailResponse,
    TicketConversationCreate,
    DetectionLogReference,
)
from backend.dependencies.auth_dependency import get_current_employee
from backend.db_handler.employee_tickets import EmployeeTicketsHandler
from backend.utils.response_normalizer import normalize_ticket_type, normalize_trigger_type
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/tickets", tags=["Employee Tickets"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=EmployeeTicketResponse)
async def create_employee_ticket(
    request: Request,
    ticket_data: EmployeeTicketCreate,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Create a new ticket for the current employee.
    Employee can optionally reference a detection log.
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    db_instance = request.app.state.db_handler.db
    handler = EmployeeTicketsHandler(db_instance)
    
    try:
        result = await handler.create_employee_ticket(
            profile_id=profile_id,
            ticket_category=ticket_data.ticket_type.value,
            description=ticket_data.description,
            log_id=ticket_data.related_log_id
        )
        
        if result.get("status") == "error":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get("message", "Failed to create ticket")
            )
        
        return EmployeeTicketResponse(
            ticket_id=result["ticket_id"],
            status="success",
            message="Ticket created successfully",
            timestamp_open=result.get("timestamp_open")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Employee Tickets] Error creating ticket for profile_id {profile_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create ticket: {str(e)}"
        )


@router.get("", status_code=status.HTTP_200_OK, response_model=List[EmployeeTicketResponse])
async def get_employee_tickets(
    request: Request,
    include_closed: bool = False,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Get all tickets for the current employee.
    By default, only returns open/in-progress tickets.
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    db_instance = request.app.state.db_handler.db
    handler = EmployeeTicketsHandler(db_instance)
    
    try:
        tickets = await handler.get_employee_tickets(
            profile_id=profile_id,
            include_closed=include_closed
        )
        
        # Convert to response model with normalization
        result = []
        for ticket in tickets:
            # Normalize legacy enum values for API compatibility
            ticket_type = normalize_ticket_type(ticket.get("ticket_type", "GENERAL"))
            trigger_type = normalize_trigger_type(ticket.get("trigger_type")) if ticket.get("trigger_type") else None
            
            result.append(EmployeeTicketResponse(
                ticket_id=ticket["ticket_id"],
                ticket_type=ticket_type,
                status=ticket.get("status", "OPEN"),
                description=ticket.get("description", ""),
                created_at=ticket.get("created_at").isoformat() if ticket.get("created_at") else None,
                related_log_id=ticket.get("log_id"),
                asset_name=ticket.get("asset_name"),
                trigger_type=trigger_type,
                severity=ticket.get("severity")
            ))
        
        return result
        
    except Exception as e:
        logger.error(f"[Employee Tickets] Error fetching tickets for profile_id {profile_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch tickets: {str(e)}"
        )


@router.get("/{ticket_id}", status_code=status.HTTP_200_OK, response_model=EmployeeTicketDetailResponse)
async def get_employee_ticket_details(
    request: Request,
    ticket_id: int,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Get full details of a specific ticket (only if owned by current employee).
    Includes conversation thread and related detection log details.
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    db_instance = request.app.state.db_handler.db
    handler = EmployeeTicketsHandler(db_instance)
    
    try:
        ticket_details = await handler.get_employee_ticket_details(
            ticket_id=ticket_id,
            profile_id=profile_id
        )
        
        if not ticket_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found or access denied"
            )
        
        # Get conversation thread
        conversation = await handler.get_ticket_conversation(
            ticket_id=ticket_id,
            profile_id=profile_id
        )
        
        # Build detection log reference if log_id exists
        detection_log = None
        if ticket_details.get("log_id"):
            # Normalize legacy trigger_type values for API compatibility
            trigger_type = normalize_trigger_type(ticket_details.get("trigger_type")) if ticket_details.get("trigger_type") else None
            
            detection_log = DetectionLogReference(
                log_id=ticket_details["log_id"],
                asset_name=ticket_details.get("asset_name"),
                device_name=ticket_details.get("device_name"),
                trigger_type=trigger_type,
                severity=ticket_details.get("severity"),
                review_status=ticket_details.get("review_status"),
                timestamp=ticket_details.get("detection_timestamp").isoformat() if ticket_details.get("detection_timestamp") else None,
                webcam_url=ticket_details.get("webcam_url"),
                screen_url=ticket_details.get("screen_url")
            )
        
        # Normalize legacy ticket_type values for API compatibility
        ticket_type = normalize_ticket_type(ticket_details.get("ticket_category", "GENERAL"))
        
        return EmployeeTicketDetailResponse(
            ticket_id=ticket_details["ticket_id"],
            ticket_type=ticket_type,
            status=ticket_details.get("status", "OPEN"),
            description=ticket_details.get("user_description", ""),
            created_at=ticket_details.get("timestamp_open").isoformat() if ticket_details.get("timestamp_open") else None,
            closed_at=ticket_details.get("timestamp_closed").isoformat() if ticket_details.get("timestamp_closed") else None,
            resolution_detail=ticket_details.get("resolution_detail"),
            related_detection_log=detection_log,
            conversation_thread=conversation
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Employee Tickets] Error fetching ticket {ticket_id} for profile_id {profile_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch ticket details: {str(e)}"
        )


@router.post("/{ticket_id}/reply", status_code=status.HTTP_201_CREATED)
async def send_employee_reply(
    request: Request,
    ticket_id: int,
    message: TicketConversationCreate,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Add an employee reply to a ticket's conversation thread.
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    db_instance = request.app.state.db_handler.db
    handler = EmployeeTicketsHandler(db_instance)
    
    try:
        result = await handler.add_employee_reply(
            ticket_id=ticket_id,
            profile_id=profile_id,
            message_text=message.message_text
        )
        
        if result.get("status") == "error":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get("message", "Failed to send reply")
            )
        
        return {
            "status": "success",
            "message": "Reply sent successfully",
            "message_id": result.get("message_id"),
            "timestamp": result.get("timestamp")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Employee Tickets] Error sending reply to ticket {ticket_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send reply: {str(e)}"
        )


@router.get("/detection-logs/reference", status_code=status.HTTP_200_OK, response_model=List[DetectionLogReference])
async def get_detection_logs_for_reference(
    request: Request,
    limit: int = 50,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Get detection logs for the current employee (for ticket creation reference).
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    db_instance = request.app.state.db_handler.db
    handler = EmployeeTicketsHandler(db_instance)
    
    try:
        logs = await handler.get_employee_detection_logs(
            profile_id=profile_id,
            limit=limit
        )
        
        result = []
        for log in logs:
            # Normalize legacy trigger_type values for API compatibility
            trigger_type = normalize_trigger_type(log.get("trigger_type")) if log.get("trigger_type") else None
            
            result.append(DetectionLogReference(
                log_id=log["log_id"],
                asset_name=log.get("asset_name"),
                trigger_type=trigger_type,
                severity=log.get("severity"),
                review_status=log.get("review_status"),
                timestamp=log.get("timestamp"),
                is_application=log.get("is_application"),
                category=log.get("category")
            ))
        
        return result
        
    except Exception as e:
        logger.error(f"[Employee Tickets] Error fetching detection logs for profile_id {profile_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch detection logs: {str(e)}"
        )


