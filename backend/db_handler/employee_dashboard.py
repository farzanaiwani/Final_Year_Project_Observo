# backend/db_handler/employee_dashboard.py
# Employee dashboard database operations

import logging
from typing import Optional, List, Dict
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


def calculate_monitoring_status(last_heartbeat_at: Optional[datetime]) -> str:
    """
    Determines user monitoring status based on last heartbeat timestamp.
    Returns: ACTIVE, IDLE, or OFFLINE
    Reuses the same logic from db_handler.py
    """
    if not last_heartbeat_at:
        return "OFFLINE"

    now = datetime.now(timezone.utc)
    diff_minutes = (now - last_heartbeat_at).total_seconds() / 60

    if diff_minutes < 5:
        return "ACTIVE"
    elif diff_minutes < 10:
        return "IDLE"
    return "OFFLINE"


class EmployeeDashboardHandler:
    """Database handler for employee dashboard operations."""

    def __init__(self, db):
        self.db = db

    async def get_employee_monitoring_status(self, profile_id: int) -> Optional[str]:
        """
        Get employee monitoring status based on last_heartbeat_at.
        Returns: ACTIVE, IDLE, or OFFLINE
        """
        async with self.db.pool.acquire() as conn:
            # Get most recent heartbeat for this employee
            query = """
                SELECT MAX(last_heartbeat_at) as last_heartbeat_at
                FROM last_seen
                WHERE profile_id = $1
            """
            row = await conn.fetchrow(query, profile_id)
            
            if not row or not row["last_heartbeat_at"]:
                return "OFFLINE"
            
            return calculate_monitoring_status(row["last_heartbeat_at"])

    async def get_recent_monitored_asset(self, profile_id: int) -> Optional[Dict]:
        """
        Get most recent monitored app or document for this employee.
        Returns dict with asset info or None if none found.
        """
        async with self.db.pool.acquire() as conn:
            # Get most recent monitored asset from last_seen for this employee
            query = """
                SELECT 
                    ma.hash_id,
                    ma.asset_name,
                    ma.file_path,
                    ma.is_application,
                    ma.category,
                    ls.last_heartbeat_at
                FROM last_seen ls
                JOIN monitored_asset ma ON ma.hash_id = ls.hash_id
                WHERE ls.profile_id = $1
                ORDER BY ls.last_heartbeat_at DESC
                LIMIT 1
            """
            row = await conn.fetchrow(query, profile_id)
            
            if not row:
                return None
            
            return {
                "hash_id": row["hash_id"],
                "asset_name": row["asset_name"],
                "file_path": row["file_path"],
                "is_application": row["is_application"],
                "category": row["category"],
                "last_heartbeat_at": row["last_heartbeat_at"].isoformat() if row["last_heartbeat_at"] else None,
            }

    async def get_employee_detection_history(self, profile_id: int, limit: int = 15) -> List[Dict]:
        """
        Get recent detection records for this employee.
        Returns list of detection logs, ordered by timestamp DESC.
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT 
                    dl.log_id,
                    dl.timestamp,
                    dl.device_name,
                    dl.asset_name,
                    dl.trigger_type,
                    dl.confidence_score,
                    dl.severity,
                    dl.review_status,
                    dl.detection_source,
                    ma.is_application,
                    ma.category
                FROM detection_log dl
                LEFT JOIN monitored_asset ma ON ma.hash_id = dl.source_hash_id
                WHERE dl.belongs_to = $1
                ORDER BY dl.timestamp DESC
                LIMIT $2
            """
            rows = await conn.fetch(query, profile_id, limit)
            
            return [
                {
                    "log_id": r["log_id"],
                    "timestamp": r["timestamp"].isoformat() if r["timestamp"] else None,
                    "device_name": r["device_name"],
                    "asset_name": r["asset_name"],
                    "trigger_type": r["trigger_type"],
                    "confidence_score": float(r["confidence_score"]) if r["confidence_score"] else None,
                    "severity": r["severity"],
                    "review_status": r["review_status"],
                    "detection_source": r["detection_source"],
                    "is_application": r["is_application"] if r["is_application"] is not None else None,
                    "category": r["category"],
                }
                for r in rows
            ]

    async def get_employee_tickets(self, profile_id: int, limit: int = 10) -> List[Dict]:
        """
        Get tickets for this employee.
        Returns open tickets first, then past tickets if no open tickets.
        """
        async with self.db.pool.acquire() as conn:
            # First, try to get open tickets
            open_query = """
                SELECT
                    t.ticket_id,
                    t.ticket_category,
                    t.status,
                    t.description,
                    t.timestamp_open,
                    t.timestamp_closed,
                    t.resolution_detail
                FROM ticket_management t
                WHERE t.submitted_by_user_id = $1
                  AND t.status IN ('OPEN', 'IN_PROGRESS')
                ORDER BY t.timestamp_open DESC
                LIMIT $2
            """
            open_rows = await conn.fetch(open_query, profile_id, limit)
            
            if open_rows:
                # Return open tickets
                return [
                    {
                        "ticket_id": r["ticket_id"],
                        "title": r["description"][:100] if r["description"] else "No title",
                        "category": r["ticket_category"],
                        "current_status": r["status"],
                        "created_at": r["timestamp_open"].isoformat() if r["timestamp_open"] else None,
                        "closed_at": r["timestamp_closed"].isoformat() if r["timestamp_closed"] else None,
                        "resolution_detail": r["resolution_detail"],
                    }
                    for r in open_rows
                ]
            
            # If no open tickets, get past tickets
            past_query = """
                SELECT
                    t.ticket_id,
                    t.ticket_category,
                    t.status,
                    t.description,
                    t.timestamp_open,
                    t.timestamp_closed,
                    t.resolution_detail
                FROM ticket_management t
                WHERE t.submitted_by_user_id = $1
                ORDER BY t.timestamp_open DESC
                LIMIT $2
            """
            past_rows = await conn.fetch(past_query, profile_id, limit)
            
            return [
                {
                    "ticket_id": r["ticket_id"],
                    "title": r["description"][:100] if r["description"] else "No title",
                    "category": r["ticket_category"],
                    "current_status": r["status"],
                    "created_at": r["timestamp_open"].isoformat() if r["timestamp_open"] else None,
                    "closed_at": r["timestamp_closed"].isoformat() if r["timestamp_closed"] else None,
                    "resolution_detail": r["resolution_detail"],
                }
                for r in past_rows
            ]



