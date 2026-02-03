# ======================================================
# backend/db_handler/employee_detection_logs.py
# Employee Detection Logs DB Handler
# ======================================================

from typing import Optional, List, Dict
from backend.db_handler.db_handler import Database
from backend.enums import ReviewStatus


class EmployeeDetectionLogsHandler:
    """
    Handles database operations for employee detection logs.
    """
    
    def __init__(self, db: Database):
        self.db = db
    
    async def update_detection_log_status(
        self,
        log_id: int,
        profile_id: int,
        new_status: ReviewStatus,
        notes: Optional[str] = None
    ) -> Dict:
        """
        Employee updates detection log review status.
        Employee can only set status to "False Positive" (not True Positive).
        
        Args:
            log_id: Detection log ID
            profile_id: Employee profile ID
            new_status: New review status (should be ReviewStatus.FALSE_POSITIVE)
            notes: Optional notes
        
        Returns:
            Dict with status and message
        """
        # Validate that employee can only set to False Positive
        if new_status != ReviewStatus.FALSE_POSITIVE:
            return {
                "status": "error",
                "message": "Employees can only mark detections as False Positive. Please contact admin for other status changes."
            }
        
        async with self.db.pool.acquire() as conn:
            async with conn.transaction():
                # Check if detection log exists and belongs to this employee
                detection = await conn.fetchrow(
                    """
                    SELECT log_id, belongs_to, review_status
                    FROM detection_log
                    WHERE log_id = $1
                    """,
                    log_id
                )
                
                if not detection:
                    return {"status": "error", "message": "Detection log not found"}
                
                # Verify the detection belongs to this employee
                if detection["belongs_to"] != profile_id:
                    return {
                        "status": "error",
                        "message": "You can only update your own detection logs"
                    }
                
                # Check if already reviewed
                current_status = detection.get("review_status")
                if current_status in ["True Positive", "False Positive"]:
                    return {
                        "status": "error",
                        "message": f"Detection log already reviewed as '{current_status}'. Cannot change status."
                    }
                
                # Update detection log status
                await conn.execute(
                    """
                    UPDATE detection_log
                    SET review_status = $1, review_notes = $2, review_origin = 'User'
                    WHERE log_id = $3
                    """,
                    new_status.value,
                    notes or "Marked as false positive by employee",
                    log_id
                )
        
        return {
            "status": "success",
            "log_id": log_id,
            "review_status": new_status.value,
            "message": "Detection log marked as False Positive"
        }
    
    async def get_employee_detection_logs(
        self,
        profile_id: int,
        limit: int = 50
    ) -> List[Dict]:
        """
        Get detection logs for a specific employee.
        
        Args:
            profile_id: Employee profile ID
            limit: Maximum number of logs to return
        
        Returns:
            List of detection log dictionaries
        """
        async with self.db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT 
                    dl.log_id,
                    dl.timestamp,
                    dl.device_name,
                    dl.trigger_type,
                    dl.confidence_score,
                    dl.severity,
                    dl.review_status,
                    dl.asset_name,
                    dl.webcam_url,
                    dl.screen_url,
                    ma.is_application,
                    ma.category
                FROM detection_log dl
                LEFT JOIN monitored_asset ma ON dl.source_hash_id = ma.hash_id
                WHERE dl.belongs_to = $1
                ORDER BY dl.timestamp DESC
                LIMIT $2
                """,
                profile_id,
                limit
            )
            
            return [dict(r) for r in rows]




