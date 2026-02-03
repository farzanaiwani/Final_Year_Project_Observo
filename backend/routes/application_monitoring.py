from fastapi import APIRouter, HTTPException, status, Depends, Request
from typing import List, Optional

from backend.schema import (
    MonitoredAssetCreate,
    MonitoredAssetUpdate,
    MonitoredAssetRead,
    ExcludedAssetCreate,
    ExcludedAssetRead,
)
from backend.enums import AppCategory, BlurringStatus
from backend.dependencies.auth_dependency import get_current_admin
from backend.dependencies.audit_logger import log_admin_action


router = APIRouter(prefix="/applications", tags=["Application Monitoring"])

excluded_router = APIRouter(prefix="/applications/excluded", tags=["Excluded Applications"])


# 1.Get all monitored applications
@router.get("/", response_model=List[MonitoredAssetRead])
async def get_all_applications(
    request: Request,
    category: Optional[AppCategory] = None,
    blur_enabled: Optional[BlurringStatus] = None,
    search: Optional[str] = None,
    current_admin=Depends(get_current_admin),
):
    """Retrieve all monitored applications."""
    db = request.app.state.db_handler

    assets = await db.get_monitored_assets(
        is_application=True,
        category=category,
        blur_enabled=blur_enabled.value if blur_enabled else None,
        search=search,
    )
    return assets



# 2.Create monitored application

@router.post("/create", status_code=status.HTTP_201_CREATED)
@log_admin_action("monitored_asset", "CREATE")
async def create_application(
    request: Request,
    data: MonitoredAssetCreate,
    current_admin=Depends(get_current_admin),
):
    """Register a new monitored application."""
    db = request.app.state.db_handler
    asset_data = data.dict()
    asset_data["is_application"] = True  # ✅ enforce app context

    result = await db.create_monitored_asset(asset_data, created_by=current_admin["admin_id"])

    if result.get("status") == "duplicate":
        raise HTTPException(status_code=400, detail="Application already exists.")

    return {
        "status": "created",
        "created_by": current_admin["admin_id"],
        "details": result,
    }



# 3.Update monitored application

@router.put("/update", status_code=status.HTTP_200_OK)
@log_admin_action("monitored_asset", "UPDATE")
async def update_application(
    request: Request,
    data: MonitoredAssetUpdate,
    current_admin=Depends(get_current_admin),
):
    """Update an existing monitored application."""
    db = request.app.state.db_handler
    asset_data = data.dict()

    result = await db.update_monitored_asset(asset_data, updated_by=current_admin["admin_id"])

    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Application not found.")

    return {
        "status": "updated",
        "updated_by": current_admin["admin_id"],
        "details": result,
    }

# 4. Delete a monitored application

@router.delete("/delete/{hash_id}", status_code=status.HTTP_200_OK)
@log_admin_action("monitored_asset", "DELETE")
async def delete_application(
    request: Request,
    hash_id: str,
    current_admin=Depends(get_current_admin),
):
    """Delete a monitored application (is_application = True)."""
    db = request.app.state.db_handler
    result = await db.delete_monitored_asset(hash_id, is_application=True)

    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Application not found.")

    return {
        "status": "deleted",
        "deleted_by": current_admin["admin_id"],
        "target_hash": hash_id,
    }




# 5.Get excluded applications

@excluded_router.get("/get", response_model=List[ExcludedAssetRead])
async def get_excluded_applications(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    """Retrieve excluded (unmonitored) applications."""
    db = request.app.state.db_handler
    assets = await db.get_excluded_assets(is_application=True)
    return assets



# 6.Create excluded application

@excluded_router.post("/create", status_code=status.HTTP_201_CREATED)
@log_admin_action("excluded_asset", "CREATE")
async def create_excluded_application(
    request: Request,
    data: ExcludedAssetCreate,
    current_admin=Depends(get_current_admin),
):
    """Add a new application to the exclusion list."""
    db = request.app.state.db_handler
    asset_data = data.dict()

    result = await db.create_excluded_asset(
        asset_data, is_application=True, created_by=current_admin["admin_id"]
    )

    if result.get("status") == "duplicate":
        raise HTTPException(status_code=400, detail="Application already excluded.")

    return {
        "status": "created",
        "created_by": current_admin["admin_id"],
        "details": result,
    }


# 7. Delete excluded application

@excluded_router.delete("/delete/{hash_id}", status_code=status.HTTP_200_OK)
@log_admin_action("excluded_asset", "DELETE")
async def delete_excluded_application(
    request: Request,
    hash_id: str,
    current_admin=Depends(get_current_admin),
):
    """Remove an application from the exclusion list."""
    db = request.app.state.db_handler

    result = await db.delete_excluded_asset(hash_id, deleted_by=current_admin["admin_id"])

    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Excluded application not found.")

    return {
        "status": "deleted",
        "deleted_by": current_admin["admin_id"],
        "target_hash": hash_id,
    }
