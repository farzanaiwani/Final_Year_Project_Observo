from fastapi import APIRouter, HTTPException, status, Depends, Query, Request
from typing import List, Optional
from backend.schema import KeywordCreate, KeywordRead
from backend.enums import KeywordType
from backend.dependencies.auth_dependency import get_current_admin, get_current_user
from backend.dependencies.audit_logger import log_admin_action


router = APIRouter(prefix="/ocr-keywords", tags=["OCR Keywords"])


# 1. Get OCR Keywords
@router.get("/", response_model=List[KeywordRead], status_code=status.HTTP_200_OK)
async def get_ocr_keywords(
    request: Request,
    keyword_type: Optional[KeywordType] = Query(None, description="WATERMARK / CONTEXTUAL_KEYWORD / ALL"),
    search: Optional[str] = Query(None, description="Search keyword text"),
    sort_latest: bool = Query(False, description="If true, sort by latest created_at"),
    current_admin=Depends(get_current_admin),
):
    """Retrieve all OCR keywords with optional type or search filter."""
    db = request.app.state.db_handler  # ✅ unified handler

    # Normalize the keyword type
    keyword_type_val = None if (keyword_type is None or keyword_type.value.lower() == "all") else keyword_type.value

    try:
        keywords = await db.get_ocr_keywords(
            keyword_type=keyword_type_val,
            search=search,
            sort_latest=sort_latest
        )
        return keywords
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch OCR keywords: {e}")



# 2. Create OCR Keyword
@router.post("/", status_code=status.HTTP_201_CREATED)
@log_admin_action("ocr_keywords", "CREATE")
async def create_ocr_keyword(
    request: Request,
    data: KeywordCreate,
    current_admin=Depends(get_current_admin),
):
    db = request.app.state.db_handler  # ✅ unified handler
    keyword_data = data.dict()

    result = await db.create_ocr_keyword(keyword_data, created_by=current_admin["admin_id"])
    if result.get("status") == "duplicate":
        raise HTTPException(status_code=400, detail="Keyword already exists.")
    return {
        "status": "created",
        "created_by": current_admin["admin_id"],
        "details": result,
    }

# 3. Delete OCR Keyword (permanent)
@router.delete("/{keyword_id}", status_code=status.HTTP_200_OK)
@log_admin_action("ocr_keywords", "DELETE")
async def delete_ocr_keyword(
    request: Request,
    keyword_id: int,
    current_admin=Depends(get_current_admin),
):
    """Permanently delete a keyword from ocr_keywords table."""
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.delete_ocr_keyword(keyword_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Keyword not found.")
    return {
        "status": "deleted",
        "deleted_by": current_admin["admin_id"],
        "keyword_id": keyword_id,
    }


# 4.Report False Positive (User-side)
@router.post("/false-positive/{keyword_id}", status_code=status.HTTP_200_OK)
async def transfer_false_positive(
    request: Request,
    keyword_id: int,
    hash_id: str,
    asset_name: str,
    asset_type: str,
    source: str,
    current_user=Depends(get_current_user),
):
    """User-side endpoint to report a false positive keyword."""
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.transfer_to_false_positive(
        keyword_id=keyword_id,
        user_id=current_user["profile_id"],
        hash_id=hash_id,
        asset_name=asset_name,
        asset_type=asset_type,
        source=source,
    )

    if result.get("status") == "keyword_not_found":
        raise HTTPException(status_code=404, detail="Keyword not found in active list.")
    return {
        "status": "transferred",
        "reported_by": current_user["profile_id"],
        "details": result,
    }



# 5. Delete False Positive After Review
@router.delete("/false-positive/{fp_id}", status_code=status.HTTP_200_OK)
@log_admin_action("false_positive_keywords", "DELETE")
async def delete_after_review(
    request: Request,
    fp_id: int,
    current_admin=Depends(get_current_admin),
):
    """Admin deletes false positive keyword after review."""
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.delete_after_review(fp_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="False positive record not found.")
    return {
        "status": "deleted",
        "deleted_by": current_admin["admin_id"],
        "fp_id": fp_id,
    }



#6. Mark False Positive as Reviewed
@router.put("/false-positive/{fp_id}/review", status_code=status.HTTP_200_OK)
@log_admin_action("false_positive_keywords", "UPDATE")
async def mark_false_positive_as_reviewed(
    request: Request,
    fp_id: int,
    current_admin=Depends(get_current_admin),
):
    """
    Admin marks a false positive keyword as reviewed (kept for analytics).
    The linked keyword remains inactive but FP row is hidden from main review UI.
    """
    db = request.app.state.db_handler  # ✅ unified global handler

    result = await db.mark_fp_as_reviewed(fp_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="False positive not found.")

    return {
        "status": "reviewed",
        "reviewed_by": current_admin["admin_id"],
        "fp_id": fp_id,
    }


# 7. Delete Keyword Directly (no FP impact, direct with ocr_keywords table)
@router.delete("/direct/{keyword_id}", status_code=status.HTTP_200_OK)
@log_admin_action("ocr_keywords", "DELETE")
async def delete_keyword_direct(
    request: Request,
    keyword_id: int,
    current_admin=Depends(get_current_admin),
):
    """Permanently delete a keyword directly without affecting FP table."""
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.delete_keyword_direct(keyword_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Keyword not found.")
    return {
        "status": "deleted_directly",
        "deleted_by": current_admin["admin_id"],
        "keyword_id": keyword_id,
    }



# 8. Reactivate OCR Keyword
@router.put("/reactivate/{keyword_id}", status_code=status.HTTP_200_OK)
@log_admin_action("ocr_keywords", "UPDATE")
async def reactivate_ocr_keyword(
    request: Request,
    keyword_id: int,
    current_admin=Depends(get_current_admin),
):
    """Reactivate a disabled OCR keyword after admin review."""
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.reactivate_ocr_keyword(keyword_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Keyword not found.")
    return {
        "status": "reactivated",
        "reactivated_by": current_admin["admin_id"],
        "keyword_id": keyword_id,
    }



# 9. Retrieve False Positive Keywords 
@router.get("/false-positive", status_code=status.HTTP_200_OK)
async def get_false_positive_keywords(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    """
    Retrieve all false positive keywords pending admin review.
    """
    db = request.app.state.db_handler 

    try:
        result = await db.get_false_positive_keywords()
        return result
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch false positive keywords: {e}",
        )
