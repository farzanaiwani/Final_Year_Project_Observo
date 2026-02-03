# ================================================================
# backend/routes/employee_dashboard.py
# Employee Dashboard Routes
# ================================================================

from fastapi import APIRouter, HTTPException, Depends, status, Request
from backend.schema import EmployeeDashboardResponse
from backend.dependencies.auth_dependency import get_current_employee
from backend.db_handler.employee_dashboard import EmployeeDashboardHandler
from backend.utils.response_normalizer import normalize_trigger_type, normalize_ticket_type
from datetime import datetime, timezone, timedelta
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/dashboard", tags=["Employee Dashboard"])


# ================================================================
# GET EMPLOYEE DASHBOARD DATA
# ================================================================
@router.get("", status_code=status.HTTP_200_OK, response_model=EmployeeDashboardResponse)
async def get_employee_dashboard(
    request: Request,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Get consolidated dashboard data for the current employee.
    Returns:
    - Last updated timestamp (Malaysian time GMT+8)
    - Monitoring status (ACTIVE, IDLE, OFFLINE)
    - Recent monitored app or document
    - Detection history (last 15 records)
    - Open tickets summary (or past tickets if no open tickets)
    """
    db_instance = request.app.state.db_handler.db
    dashboard_handler = EmployeeDashboardHandler(db_instance)
    
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    try:
        # Get Malaysian time (GMT+8)
        # Create timezone offset for Malaysia (UTC+8)
        malaysia_offset = timezone(timedelta(hours=8))
        last_updated = datetime.now(malaysia_offset)
        
        # Get monitoring status
        monitoring_status = await dashboard_handler.get_employee_monitoring_status(profile_id)
        
        # Get recent monitored asset
        recent_asset = await dashboard_handler.get_recent_monitored_asset(profile_id)
        
        # Get detection history (last 15 records)
        detection_history = await dashboard_handler.get_employee_detection_history(profile_id, limit=15)
        
        # Normalize legacy trigger_type values for API compatibility
        for log in detection_history:
            if "trigger_type" in log and log["trigger_type"]:
                log["trigger_type"] = normalize_trigger_type(log["trigger_type"])
        
        # Get tickets (open first, then past if no open)
        tickets = await dashboard_handler.get_employee_tickets(profile_id, limit=10)
        
        # Normalize legacy ticket_type values for API compatibility
        for ticket in tickets:
            if "category" in ticket and ticket["category"]:
                ticket["category"] = normalize_ticket_type(ticket["category"])
        
        return EmployeeDashboardResponse(
            last_updated=last_updated.isoformat(),
            monitoring_status=monitoring_status or "OFFLINE",
            recent_monitored_asset=recent_asset,
            detection_history=detection_history,
            open_tickets_summary=tickets,
        )
        
    except Exception as e:
        logger.error(f"[Employee Dashboard] Error fetching dashboard data for profile_id {profile_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch dashboard data: {str(e)}"
        )

