# ======================================================
# backend/routes/employee_batch.py
# Employee Batch Request Handler
# Processes batched non-critical requests from employee agent
# ======================================================

from fastapi import APIRouter, HTTPException, Depends, status, Request
from typing import Dict, List, Optional
from backend.dependencies.auth_dependency import get_current_employee
from backend.db_handler.db_handler import DBHandler
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/batch", tags=["Employee Batch Requests"])


# ======================================================
# BATCH REQUEST SCHEMA
# ======================================================

class BatchRequestPayload:
    """Batched request payload structure."""
    heartbeats: Optional[List[Dict]] = []
    settings_sync: Optional[List[Dict]] = []
    status_updates: Optional[List[str]] = []


# ======================================================
# BATCH REQUEST HANDLER
# ======================================================

@router.post("", status_code=status.HTTP_200_OK)
async def process_batch_requests(
    request: Request,
    payload: Dict,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Process batched non-critical requests from employee agent.
    
    Accepts batched payloads:
    {
        "heartbeats": [ {...}, {...}, ... ],
        "settings_sync": [ {} ],
        "status_updates": [ "active", "idle", ... ]
    }
    
    Processes them in order and returns structured success/failure object.
    
    Args:
        request: FastAPI Request object
        payload: Batched request payload
        current_employee: Current employee from auth dependency
    
    Returns:
        Dict with processing results
    """
    profile_id = current_employee.get("profile_id")
    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: profile_id not found."
        )
    
    db = request.app.state.db_handler
    results = {
        "heartbeats": {"processed": 0, "failed": 0},
        "settings_sync": {"processed": 0, "failed": 0},
        "status_updates": {"processed": 0, "failed": 0}
    }
    
    try:
        # Process heartbeats
        if "heartbeats" in payload and payload["heartbeats"]:
            heartbeat_results = await _process_heartbeats(db, payload["heartbeats"], profile_id)
            results["heartbeats"] = heartbeat_results
        
        # Process settings sync (only last one matters)
        if "settings_sync" in payload and payload["settings_sync"]:
            # Get last settings sync request
            last_sync = payload["settings_sync"][-1] if payload["settings_sync"] else {}
            sync_result = await _process_settings_sync(db, last_sync, profile_id)
            results["settings_sync"] = sync_result
        
        # Process status updates (only last one matters)
        if "status_updates" in payload and payload["status_updates"]:
            # Get last status update
            last_status = payload["status_updates"][-1] if payload["status_updates"] else None
            if last_status:
                status_result = await _process_status_update(db, last_status, profile_id)
                results["status_updates"] = status_result
        
        logger.info(f"[Employee Batch] Processed batch request for profile_id: {profile_id}")
        
        return {
            "status": "success",
            "results": results
        }
    
    except Exception as e:
        logger.error(f"[Employee Batch] Error processing batch request: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch processing failed: {str(e)}"
        )


# ======================================================
# PROCESSING FUNCTIONS
# ======================================================

async def _process_heartbeats(db: DBHandler, heartbeats: List[Dict], profile_id: int) -> Dict:
    """
    Process batched heartbeat requests.
    
    Args:
        db: Database handler
        heartbeats: List of heartbeat data
        profile_id: Employee profile ID
    
    Returns:
        Dict with processed/failed counts
    """
    processed = 0
    failed = 0
    
    for heartbeat_data in heartbeats:
        try:
            # Extract device_id and app_version from heartbeat data
            device_id = heartbeat_data.get("device_id")
            app_version = heartbeat_data.get("app_version", "1.0.0")
            
            if not device_id:
                failed += 1
                continue
            
            # Update device heartbeat in database
            query = """
                UPDATE device_inventory
                SET last_seen = NOW(),
                    app_version = $2,
                    status = 'online',
                    updated_at = NOW()
                WHERE device_id = $1
            """
            
            await db.db.pool.execute(query, device_id, app_version)
            processed += 1
        
        except Exception as e:
            logger.warning(f"[Employee Batch] Heartbeat processing failed: {e}")
            failed += 1
    
    return {"processed": processed, "failed": failed}


async def _process_settings_sync(db: DBHandler, sync_data: Dict, profile_id: int) -> Dict:
    """
    Process settings sync request.
    
    Note: Settings sync is informational - actual settings are fetched via GET endpoint.
    This endpoint just logs that settings were synced.
    
    Args:
        db: Database handler
        sync_data: Settings sync data (usually empty dict)
        profile_id: Employee profile ID
    
    Returns:
        Dict with processed/failed counts
    """
    try:
        # Settings sync is informational - no database update needed
        # The actual settings are fetched via GET /employee/settings/
        # This just confirms the sync request was received
        logger.debug(f"[Employee Batch] Settings sync received for profile_id: {profile_id}")
        return {"processed": 1, "failed": 0}
    
    except Exception as e:
        logger.warning(f"[Employee Batch] Settings sync processing failed: {e}")
        return {"processed": 0, "failed": 1}


async def _process_status_update(db: DBHandler, status: str, profile_id: int) -> Dict:
    """
    Process monitoring status update.
    
    Args:
        db: Database handler
        status: Monitoring status ("active", "idle", "paused", etc.)
        profile_id: Employee profile ID
    
    Returns:
        Dict with processed/failed counts
    """
    try:
        # Update monitoring status in user_profile or device_inventory
        # This is informational - actual monitoring status is tracked via heartbeat
        # We can store this in a separate table or as metadata
        
        # For now, just log the status update
        # Future: Store in monitoring_status_history table or similar
        logger.debug(f"[Employee Batch] Status update received: {status} for profile_id: {profile_id}")
        return {"processed": 1, "failed": 0}
    
    except Exception as e:
        logger.warning(f"[Employee Batch] Status update processing failed: {e}")
        return {"processed": 0, "failed": 1}



