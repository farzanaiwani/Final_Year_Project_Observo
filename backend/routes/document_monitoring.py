from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, status, Query, Request

from backend.schema import (
    MonitoredAssetCreate,
    MonitoredAssetUpdate,
    MonitoredAssetRead,
    ExcludedAssetCreate,
    ExcludedAssetRead,
)
from backend.enums import BlurringStatus, DocCategory
from backend.dependencies.auth_dependency import get_current_admin
from backend.dependencies.audit_logger import log_admin_action

router = APIRouter(prefix="/documents", tags=["Document Monitoring"])
excluded_router = APIRouter(prefix="/documents/excluded", tags=["Excluded Documents"])



# 1.Get all monitored documents

@router.get("/", response_model=List[MonitoredAssetRead])
async def get_all_documents(
    request: Request,
    category: Optional[DocCategory] = Query(None, description="Filter by category (Finance, Legal, etc.)"),
    blur_enabled: Optional[BlurringStatus] = Query(None, description="Filter by blur status (ENABLED/DISABLED)"),
    search: Optional[str] = Query(None, description="Search by name or hash ID"),
    current_admin=Depends(get_current_admin),
):
    """Retrieve all monitored documents."""
    db = request.app.state.db_handler

    assets = await db.get_monitored_assets(
        is_application=False,
        category=category,
        blur_enabled=blur_enabled.value if blur_enabled else None,
        search=search,
    )
    return assets



# 2.Create monitored document
@router.post("/", status_code=status.HTTP_201_CREATED)
@log_admin_action("monitored_asset", "CREATE")
async def create_document(
    request: Request,
    data: MonitoredAssetCreate,
    current_admin=Depends(get_current_admin),
):
    """Register a new monitored document."""
    db = request.app.state.db_handler
    asset_data = data.dict()
    asset_data["is_application"] = False  # ✅ enforce document context

    result = await db.create_monitored_asset(asset_data, created_by=current_admin["admin_id"])

    if result.get("status") == "duplicate":
        raise HTTPException(status_code=400, detail="Document already exists.")

    return {
        "status": "created",
        "created_by": current_admin["admin_id"],
        "details": result,
    }



# 3.Update monitored document
@router.put("/", status_code=status.HTTP_200_OK)
@log_admin_action("monitored_asset", "UPDATE")
async def update_document(
    request: Request,
    data: MonitoredAssetUpdate,
    current_admin=Depends(get_current_admin),
):
    """Update a monitored document."""
    db = request.app.state.db_handler
    asset_data = data.dict()

    result = await db.update_monitored_asset(asset_data, updated_by=current_admin["admin_id"])

    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Document not found.")

    return {
        "status": "updated",
        "updated_by": current_admin["admin_id"],
        "details": result,
    }


#4. Delete a monitored document
@router.delete("/{hash_id}", status_code=status.HTTP_200_OK)
@log_admin_action("monitored_asset", "DELETE")
async def delete_document(
    request: Request,
    hash_id: str,
    current_admin=Depends(get_current_admin),
):
    """Delete a monitored document (is_application = False)."""
    db = request.app.state.db_handler
    result = await db.delete_monitored_asset(hash_id, is_application=False)

    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Document not found.")

    return {
        "status": "deleted",
        "deleted_by": current_admin["admin_id"],
        "target_hash": hash_id,
    }


# 5.Get excluded documents
@excluded_router.get("/", response_model=List[ExcludedAssetRead])
async def get_excluded_documents(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    """Retrieve excluded (unmonitored) documents."""
    db = request.app.state.db_handler
    assets = await db.get_excluded_assets(is_application=False)
    return assets



# 6.Create excluded document
@excluded_router.post("/", status_code=status.HTTP_201_CREATED)
@log_admin_action("excluded_asset", "CREATE")
async def create_excluded_document(
    request: Request,
    data: ExcludedAssetCreate,
    current_admin=Depends(get_current_admin),
):
    """Add a document to the exclusion list."""
    db = request.app.state.db_handler
    asset_data = data.dict()

    result = await db.create_excluded_asset(
        asset_data, is_application=False, created_by=current_admin["admin_id"]
    )

    if result.get("status") == "duplicate":
        raise HTTPException(status_code=400, detail="Document already excluded.")

    return {
        "status": "created",
        "created_by": current_admin["admin_id"],
        "details": result,
    }



# 7.Delete excluded document
@excluded_router.delete("/{hash_id}", status_code=status.HTTP_200_OK)
@log_admin_action("excluded_asset", "DELETE")
async def delete_excluded_document(
    request: Request,
    hash_id: str,
    current_admin=Depends(get_current_admin),
):
    """Remove a document from the exclusion list."""
    db = request.app.state.db_handler

    result = await db.delete_excluded_asset(hash_id)

    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Excluded document not found.")

    return {
        "status": "deleted",
        "deleted_by": current_admin["admin_id"],
        "target_hash": hash_id,
    }
