# ======================================================
# backend/routes/employee_monitoring_config.py
# Employee Monitoring Configuration Routes
# Allows employees to fetch monitoring configuration (read-only)
# ======================================================

from fastapi import APIRouter, HTTPException, Depends, status, Request
from typing import List
from backend.schema import ExcludedAssetRead
from backend.dependencies.auth_dependency import get_current_employee
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/monitoring-config", tags=["Employee Monitoring Config"])


@router.get("/excluded/apps", response_model=List[ExcludedAssetRead])
async def get_excluded_applications(
    request: Request,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Get list of excluded applications (read-only for employees).
    Employees need this to know which apps should not be monitored.
    """
    db = request.app.state.db_handler
    
    try:
        assets = await db.get_excluded_assets(is_application=True)
        return assets
    except Exception as e:
        logger.error(f"[Employee Monitoring Config] Error fetching excluded apps: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch excluded applications: {str(e)}"
        )


@router.get("/excluded/documents", response_model=List[ExcludedAssetRead])
async def get_excluded_documents(
    request: Request,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Get list of excluded documents (read-only for employees).
    Employees need this to know which documents should not be monitored.
    """
    db = request.app.state.db_handler
    
    try:
        assets = await db.get_excluded_assets(is_application=False)
        return assets
    except Exception as e:
        logger.error(f"[Employee Monitoring Config] Error fetching excluded docs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch excluded documents: {str(e)}"
        )




