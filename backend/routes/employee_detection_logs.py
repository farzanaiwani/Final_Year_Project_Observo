# ======================================================
# backend/routes/employee_detection_logs.py
# Employee Detection Logs Routes
# ======================================================

from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import Optional
from backend.schema import DetectionReviewUpdate, DetectionLogCreate
from backend.enums import ReviewStatus, TriggerType
from backend.dependencies.auth_dependency import get_current_employee
from backend.db_handler.employee_detection_logs import EmployeeDetectionLogsHandler
import logging
import boto3
from botocore.client import Config
import uuid
import os
from dotenv import load_dotenv
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/detection-logs", tags=["Employee Detection Logs"])


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_employee_detection_log(
    request: Request,
    data: DetectionLogCreate,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Employee creates a detection log (for YOLO/OCR detections).
    Returns presigned URLs for uploading webcam and screen images.
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    # Get user_id from employee profile
    user_id = current_employee.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: user_id not found."
        )
    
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
    
    # Ensure user_id matches current employee
    log_data["user_id"] = user_id
    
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
    
    # Generate unique filenames and S3 keys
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
    
    # Persist ONLY the long-lived GET URLs in the database
    log_data['webcam_url'] = get_webcam_url
    log_data['screen_url'] = get_screen_url
    
    # Create the detection log entry
    result = await db.create_detection_log(log_data, detection_source="system")
    
    if not result.get("log_id"):
        raise HTTPException(status_code=400, detail="Failed to create detection log.")
    
    # Return PUT URLs to the client for uploading evidence
    return {
        "status": "created",
        "log_id": result["log_id"],
        "upload_urls": {
            "webcam": put_webcam_url,
            "screen": put_screen_url
        }
    }


@router.put("/{log_id}/false-positive", status_code=status.HTTP_200_OK)
async def mark_detection_as_false_positive(
    request: Request,
    log_id: int,
    data: Optional[DetectionReviewUpdate] = None,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Employee marks their own detection log as False Positive.
    Employee can only set status to False Positive (not True Positive).
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    # Ensure status is False Positive
    if data and data.review_status != ReviewStatus.FALSE_POSITIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Employees can only mark detections as False Positive. Use review_status='False Positive'."
        )
    
    # Default to False Positive if not provided
    review_status = ReviewStatus.FALSE_POSITIVE
    notes = data.notes if data else None
    
    db_instance = request.app.state.db_handler.db
    handler = EmployeeDetectionLogsHandler(db_instance)
    
    try:
        result = await handler.update_detection_log_status(
            log_id=log_id,
            profile_id=profile_id,
            new_status=review_status,
            notes=notes
        )
        
        if result.get("status") == "error":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get("message", "Failed to update detection log status.")
            )
        
        return {
            "status": "success",
            "log_id": log_id,
            "review_status": review_status.value,
            "message": "Detection log marked as False Positive"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Employee Detection Logs] Error updating log_id {log_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update detection log: {str(e)}"
        )
