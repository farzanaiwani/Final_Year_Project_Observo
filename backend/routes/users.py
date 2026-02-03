from fastapi import (
    APIRouter, HTTPException, status, Depends, UploadFile, File, Query, Request
)
from typing import List, Optional
from backend.schema import UserProfileCreate
from backend.dependencies.auth_dependency import get_current_admin
from backend.dependencies.audit_logger import log_admin_action
import tempfile
import shutil

router = APIRouter(prefix="/users", tags=["Users"])



# 1.Get all users (with filters + monitoring status)
@router.get("/", status_code=status.HTTP_200_OK)
async def get_all_users(
    request: Request,
    department: Optional[str] = Query(None, description="Filter by department (e.g., Finance, IT, HR)"),
    monitoring_status: Optional[str] = Query(None, description="Filter by ACTIVE, IDLE, INACTIVE"),
    search: Optional[str] = Query(None, description="Search by user_id, name, or email"),
    current_admin=Depends(get_current_admin),
):
    """
    Fetch all users with optional filters and calculated monitoring status.
    Polled periodically by the admin dashboard.
    """
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        users = await db.get_all_users(department, monitoring_status, search)
        return {"count": len(users), "results": users}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch users: {e}")



# 2.Create a new user (manual add)
@router.post("/", status_code=status.HTTP_201_CREATED)
@log_admin_action("user_profile", "CREATE")
async def create_user(
    request: Request,
    user: UserProfileCreate,
    current_admin=Depends(get_current_admin),
):
    """
    Add a single new user manually from the Admin panel.
    Automatically generates `user_id` and sets account to Active by default.
    """
    db = request.app.state.db_handler  # ✅ unified handler
    user_data = user.dict()
    try:
        result = await db.create_user(user_data)
        return {
            "status": "success",
            "message": "User added successfully",
            "created_by": current_admin["admin_id"],
            "details": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to create user: {e}")


# 3.Delete a user by user_id
@router.delete("/{user_id}", status_code=status.HTTP_200_OK)
@log_admin_action("user_profile", "DELETE")
async def delete_user(
    request: Request,
    user_id: str,
    current_admin=Depends(get_current_admin),
):
    """
    Delete a user and related session info.
    """
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        deleted = await db.delete_user(user_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="User not found")

        return {
            "status": "deleted",
            "deleted_by": current_admin["admin_id"],
            "target_user": user_id,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete user: {e}")



# 4.Bulk import users from Excel
@router.post("/bulk-import", status_code=status.HTTP_201_CREATED)
@log_admin_action("user_profile", "CREATE")
async def bulk_import_users(
    request: Request,
    file: UploadFile = File(...),
    current_admin=Depends(get_current_admin),
):
    """
    Bulk import multiple users from an Excel file (.xlsx or .xls).
    Expected columns:
      - full_name
      - email
      - phone_number
      - department
      - job_position
    """
    db = request.app.state.db_handler  # ✅ unified handler
    try:
        suffix = file.filename.split(".")[-1].lower()
        if suffix not in ["xlsx", "xls"]:
            raise HTTPException(status_code=400, detail="Invalid file type. Must be Excel (.xlsx or .xls)")

        # Temporarily store the uploaded Excel file
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{suffix}") as temp:
            shutil.copyfileobj(file.file, temp)
            temp_path = temp.name

        result = await db.bulk_import_users(temp_path)
        return {
            "status": "success",
            "imported_by": current_admin["admin_id"],
            "summary": result,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bulk import failed: {e}")
    finally:
        file.file.close()
