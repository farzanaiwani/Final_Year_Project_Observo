# ================================================================
# backend/routes/employee_settings.py
# Employee Settings Routes (Read-Only)
# Employees can fetch monitoring settings but cannot modify them
# ================================================================

from fastapi import APIRouter, HTTPException, Depends, status, Request
from typing import List
from backend.schema import SettingsRead
from backend.dependencies.auth_dependency import get_current_employee
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/settings", tags=["Employee Settings"])


# ================================================================
# GET MONITORING SETTINGS (Read-Only for Employees)
# ================================================================
@router.get("/", response_model=List[SettingsRead], status_code=status.HTTP_200_OK)
async def get_employee_settings(
    request: Request,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Fetch all current system monitoring settings for employee agent.
    Employees can read settings but cannot modify them.
    Returns the same settings structure as admin endpoint.
    """
    db = request.app.state.db_handler
    try:
        settings = await db.get_all_settings()
        return settings
    except Exception as e:
        logger.error(f"[Employee Settings] Error fetching settings: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch settings: {str(e)}"
        )




