from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import List
from backend.schema import SettingsRead, SettingsUpdate, SettingsBulkUpdate
from backend.dependencies.auth_dependency import get_current_admin
from backend.dependencies.audit_logger import log_admin_action

router = APIRouter(prefix="/settings", tags=["Settings"])



# 1.Get all system settings
@router.get("/", response_model=List[SettingsRead], status_code=status.HTTP_200_OK)
async def get_all_settings(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    """Fetch all current system settings. Accessible only to authenticated admins."""
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        settings = await db.get_all_settings()
        return settings
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch settings: {e}")



# 2.Update a specific setting
@router.patch("/", status_code=status.HTTP_200_OK)
@log_admin_action("system_config", "UPDATE")
async def update_setting(
    request: Request,
    data: SettingsUpdate,
    current_admin=Depends(get_current_admin),
):
    """Update a specific setting's value (e.g. YOLO_SENSITIVITY)."""
    db = request.app.state.db_handler  # ✅ unified handler
    setting_data = data.dict()
    try:
        return await db.update_setting(setting_data["setting_key"], setting_data["setting_value"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update setting: {e}")



# 3.Reset settings to defaults
@router.post("/reset", status_code=status.HTTP_200_OK)
@log_admin_action("system_settings", "UPDATE")
async def reset_settings(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    """Reset all configurable settings back to their default values."""
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        return await db.reset_to_defaults()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reset settings: {e}")



# 4.Bulk save all settings
@router.patch("/bulk", status_code=status.HTTP_200_OK)
@log_admin_action("system_settings", "UPDATE")
async def save_all_settings(
    request: Request,
    data: SettingsBulkUpdate,
    current_admin=Depends(get_current_admin),
):
    """Save multiple settings at once (triggered by 'Save All' on Admin UI)."""
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        updates = [u.dict() for u in data.updates]
        return await db.update_multiple_settings(updates)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save all settings: {e}")
