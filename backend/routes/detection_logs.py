from fastapi import APIRouter, HTTPException, status, Depends, Query, Request
from fastapi.responses import JSONResponse
from typing import List, Optional
from backend.schema import (
    DetectionLogCreate,
    DetectionLogRead,
    DetectionReviewUpdate,
)
from backend.enums import ReviewStatus
from backend.dependencies.auth_dependency import get_current_admin
from backend.dependencies.audit_logger import log_admin_action
import boto3
from botocore.client import Config
import uuid
import os
import logging
from dotenv import load_dotenv
from datetime import datetime

logger = logging.getLogger(__name__)

# MODULE-LEVEL DEBUG: This executes when the file is imported
print("🔥🔥🔥 DETECTION_LOGS MODULE LOADED - FILE: backend/routes/detection_logs.py 🔥🔥🔥", flush=True)
logger.critical("🔥🔥🔥 DETECTION_LOGS MODULE LOADED - FILE: backend/routes/detection_logs.py 🔥🔥🔥")

router = APIRouter(prefix="/detection-logs", tags=["Detection Logs"])


# 1.Create Detection Log
@router.post("/", status_code=status.HTTP_201_CREATED)
@log_admin_action("detection_log", "CREATE")
async def create_detection_log(
    request: Request,
    data: DetectionLogCreate,
    current_admin: dict = Depends(get_current_admin),
):
    # Ensure env is loaded and validate required AWS settings
    load_dotenv()

    bucket = os.getenv("AWS_BUCKET")
    region = os.getenv("AWS_REGION")
    access_key = os.getenv("AWS_ACCESS_KEY_ID")
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")

    if not bucket:
        raise HTTPException(status_code=500, detail="AWS_BUCKET not set in environment variables")
    if not region or not access_key or not secret_key:
        raise HTTPException(status_code=500, detail="AWS credentials/region missing in environment variables")

    db = request.app.state.db_handler
    log_data = data.dict()

    # Initialize S3 client using environment variables
    s3_client = boto3.client(
        's3',
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
        config=Config(signature_version='s3v4')
    )

    # Date-based folder structure
    current_date = datetime.utcnow()
    date_folder = current_date.strftime("%Y/%m/%d")

    # Generate unique filenames and S3 keys (under detections/ namespace)
    webcam_key = f"detections/webcam/{date_folder}/webcam_{uuid.uuid4()}.jpg"
    screen_key = f"detections/screen/{date_folder}/screen_{uuid.uuid4()}.jpg"

    try:
        # Short-lived PUT URLs for client upload (1 hour)
        put_webcam_url = s3_client.generate_presigned_url(
            'put_object',
            Params={'Bucket': bucket, 'Key': webcam_key},
            ExpiresIn=3600
        )
        put_screen_url = s3_client.generate_presigned_url(
            'put_object',
            Params={'Bucket': bucket, 'Key': screen_key},
            ExpiresIn=3600
        )

        # Long-lived GET URLs for admin viewing (30 days)
        get_webcam_url = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': webcam_key},
            ExpiresIn=2592000
        )
        get_screen_url = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': screen_key},
            ExpiresIn=2592000
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate presigned URLs: {e}")

    # Optional debug logging (safe to keep briefly during testing)
    logger.debug(f"[DEBUG] GET webcam URL: {get_webcam_url}")
    logger.debug(f"[DEBUG] GET screen URL: {get_screen_url}")

    # Persist ONLY the long-lived GET URLs in the database
    log_data['webcam_url'] = get_webcam_url
    log_data['screen_url'] = get_screen_url

    # Create the detection log entry (ensure kwargs unpacking)
    result = await db.create_detection_log(log_data, detection_source="system")

    if not result.get("log_id"):
        raise HTTPException(status_code=400, detail="Failed to create detection log.")

    # Return PUT URLs to the client for uploading evidence
    return {
        "status": "created",
        "created_by": current_admin["admin_id"],
        "log_id": result["log_id"],
        "upload_urls": {
            "webcam": put_webcam_url,
            "screen": put_screen_url
        }
    }



# 2.Get Detection Logs
@router.get("/")
async def get_detection_logs(
    request: Request,
    review_status: Optional[str] = Query("New", description="Filter: New / True Positive / False Positive"),
    trigger_type: Optional[str] = Query(None, description="Filter by trigger type (OCR / Monitoring List)"),
    severity: Optional[str] = Query(None, description="Filter by severity (High / Low)"),
    search: Optional[str] = Query(None, description="Search by user or asset name"),
    sort_order: Optional[str] = Query("desc", description="Sort order: asc / desc"),
):
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.get_detection_logs(
        review_status=review_status,
        trigger_type=trigger_type,
        severity=severity,
        search=search,
        sort_order=sort_order,
    )
    
    # Normalize legacy trigger_type values and convert to JSON-serializable format
    # Bypass Pydantic validation entirely using JSONResponse
    rows = []
    for log in result:
        # Convert to dict (handles both dict and ORM objects)
        if isinstance(log, dict):
            data = log.copy()
        elif hasattr(log, "__dict__"):
            data = log.__dict__.copy()
            # Remove SQLAlchemy internals
            data.pop("_sa_instance_state", None)
        else:
            # Fallback: access attributes directly
            data = {
                "log_id": getattr(log, "log_id", None),
                "user_id": getattr(log, "user_id", None),
                "user_name": getattr(log, "user_name", None),
                "timestamp": getattr(log, "timestamp", None),
                "device_name": getattr(log, "device_name", None),
                "asset_name": getattr(log, "asset_name", None),
                "hash_id": getattr(log, "hash_id", None),
                "trigger_type": getattr(log, "trigger_type", None),
                "confidence_score": getattr(log, "confidence_score", None),
                "severity": getattr(log, "severity", None),
                "review_status": getattr(log, "review_status", None),
                "detection_source": getattr(log, "detection_source", None),
                "review_notes": getattr(log, "review_notes", None),
                "webcam_url": getattr(log, "webcam_url", None),
                "screen_url": getattr(log, "screen_url", None),
            }
        
        # Normalize trigger_type
        if data.get("trigger_type") == "MONITORED_APP":
            data["trigger_type"] = "MONITORING LIST"
        elif data.get("trigger_type") == "MONITORED_DOC":
            data["trigger_type"] = "MONITORING LIST"
        
        # Convert datetime to ISO string for JSON serialization
        if "timestamp" in data and data["timestamp"]:
            if hasattr(data["timestamp"], "isoformat"):
                data["timestamp"] = data["timestamp"].isoformat()
        
        rows.append(data)
    
    return JSONResponse(content=rows)



# 3. Mark Detection Reviewed
@router.put("/{log_id}/review", status_code=status.HTTP_200_OK)
@log_admin_action("detection_log", "UPDATE")
async def mark_detection_reviewed(
    request: Request,
    log_id: int,
    data: DetectionReviewUpdate,
    current_admin=Depends(get_current_admin),
):
    db = request.app.state.db_handler  # ✅ unified handler

    result = await db.mark_detection_reviewed(
        log_id=log_id,
        new_status=data.review_status,
        admin_id=current_admin["admin_id"],
        notes=data.notes,
    )

    if result.get("status") != "success":
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to update review status."),
        )

    return {
        "status": "success",
        "updated_by": current_admin["admin_id"],
        "log_id": log_id,
        "new_status": data.review_status,
        "notes": data.notes,
    }



# 4.Export Detection Logs (CSV)

@router.get("/export", status_code=status.HTTP_200_OK)
async def export_detection_logs_csv(
    request: Request,
    current_admin=Depends(get_current_admin),
):
    db = request.app.state.db_handler  # ✅ unified handler

    csv_data = await db.export_detection_logs_csv()

    if not csv_data:
        raise HTTPException(status_code=404, detail="No logs found to export.")

    return {
        "status": "success",
        "exported_by": current_admin["admin_id"],
        "message": "Detection logs exported successfully.",
        "csv_content": csv_data,
    }

load_dotenv()
