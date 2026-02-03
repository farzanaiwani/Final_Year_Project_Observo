from typing import List
from fastapi import APIRouter, Depends, Query, status, HTTPException, Request
from backend.schema import HighRiskUserRead
from backend.dependencies.auth_dependency import get_current_admin

router = APIRouter(prefix="/high-risk-users", tags=["High-Risk Users"])


@router.get("/", response_model=List[HighRiskUserRead], status_code=status.HTTP_200_OK)
async def get_high_risk_users(
    request: Request,
    threshold: int = Query(3, description="Minimum detections in last 30 days to classify as high risk"),
    current_admin: dict = Depends(get_current_admin),
):
    """
    Retrieve users who exceeded the detection threshold in the last 30 days.
    Threshold defaults to 3 unless overridden by system settings.
    """
    db = request.app.state.db_handler  # ✅ unified global handler

    try:
        result = await db.get_high_risk_users(threshold=threshold)
        if not result:
            return []  # Empty list for no high-risk users
        return result
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve high-risk users: {e}"
        )
