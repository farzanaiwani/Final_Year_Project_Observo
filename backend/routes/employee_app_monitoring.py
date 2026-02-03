# ======================================================
# backend/routes/employee_app_monitoring.py
# Employee Application Monitoring Routes (Read-Only)
# ======================================================

from fastapi import APIRouter, HTTPException, status, Depends, Query, Request
from typing import List, Optional
from backend.schema import MonitoredAssetRead, ExcludedAssetRead
from backend.enums import AppCategory, BlurringStatus
from backend.dependencies.auth_dependency import get_current_user
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/applications", tags=["Employee Application Monitoring"])


@router.get("/", response_model=List[MonitoredAssetRead], status_code=status.HTTP_200_OK)
async def get_applications(
    request: Request,
    category: Optional[AppCategory] = Query(None, description="Filter by category"),
    blur_enabled: Optional[BlurringStatus] = Query(None, description="Filter by blur status (ENABLED/DISABLED)"),
    search: Optional[str] = Query(None, description="Search by name or hash ID"),
    current_user=Depends(get_current_user),
):
    """
    Retrieve all monitored applications (read-only for employees).
    Returns all applications where is_application = True.
    """
    db = request.app.state.db_handler

    try:
        # Get all monitored apps
        assets = await db.get_monitored_assets(
            is_application=True,
            category=category,
            blur_enabled=blur_enabled.value if blur_enabled else None,
            search=search,
        )
        
        # Map all assets to MonitoredAssetRead schema
        active_assets = []
        for asset in assets:
            mapped_asset = {
                "hash_id": asset.get("hash_id", ""),
                "asset_name": asset.get("asset_name", ""),
                "file_path": asset.get("file_path", ""),
                "category": asset.get("category", "General"),
                "screen_blurring_status": bool(asset.get("screen_blurring_status", False)),
                "is_application": bool(asset.get("is_application", True)),
                "created_by": asset.get("created_by", 0),
                "created_at": asset.get("created_at"),
                "updated_by": asset.get("updated_by", 0),
                "last_updated": asset.get("last_updated"),
            }
            active_assets.append(mapped_asset)
        
        return active_assets
    except Exception as e:
        logger.error(f"[Employee Apps] Error fetching applications: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch applications: {str(e)}"
        )


@router.get("/excluded/", response_model=List[ExcludedAssetRead], status_code=status.HTTP_200_OK)
async def get_excluded_applications(
    request: Request,
    current_user=Depends(get_current_user),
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
        logger.error(f"[Employee Apps] Error fetching excluded apps: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch excluded applications: {str(e)}"
        )

