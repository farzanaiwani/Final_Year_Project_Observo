# ======================================================
# backend/routes/employee_ocr_monitoring.py
# Employee OCR Keywords Routes (Read-Only)
# ======================================================

from fastapi import APIRouter, HTTPException, status, Depends, Query, Request
from typing import List, Optional
from backend.schema import KeywordRead
from backend.enums import KeywordType
from backend.dependencies.auth_dependency import get_current_user
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/ocr-keywords", tags=["Employee OCR Keywords"])


@router.get("/", response_model=List[KeywordRead], status_code=status.HTTP_200_OK)
async def get_ocr_keywords(
    request: Request,
    keyword_type: Optional[KeywordType] = Query(None, description="WATERMARK / CONTEXTUAL_KEYWORD / ALL"),
    search: Optional[str] = Query(None, description="Search keyword text"),
    sort_latest: bool = Query(False, description="If true, sort by latest created_at"),
    current_user=Depends(get_current_user),
):
    """
    Retrieve all active OCR keywords (read-only for employees).
    Returns only keywords where is_active = True.
    """
    db = request.app.state.db_handler

    # Normalize the keyword type
    keyword_type_val = None if (keyword_type is None or keyword_type.value.lower() == "all") else keyword_type.value

    try:
        # get_ocr_keywords already filters by is_active = TRUE
        keywords = await db.get_ocr_keywords(
            keyword_type=keyword_type_val,
            search=search,
            sort_latest=sort_latest
        )
        return keywords
    except Exception as e:
        logger.error(f"[Employee OCR] Error fetching keywords: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch OCR keywords: {str(e)}"
        )

