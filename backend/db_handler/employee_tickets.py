# ======================================================
# backend/db_handler/employee_tickets.py
# Database handler for employee ticket operations
# ======================================================

from typing import List, Dict, Optional
from backend.enums import TicketType, TicketStatus


class EmployeeTicketsHandler:
    """Database handler for employee ticket operations."""
    
    def __init__(self, db):
        self.db = db
    
    async def create_employee_ticket(
        self,
        profile_id: int,
        ticket_category: str,
        description: str,
        log_id: Optional[int] = None
    ) -> Dict:
        """
        Create a new ticket for an employee.
        
        Args:
            profile_id: Employee's profile_id
            ticket_category: Ticket category (from TicketType enum)
            description: Ticket description/issue
            log_id: Optional detection log ID if ticket references a detection
        
        Returns:
            Dict with ticket_id and status
        """
        async with self.db.pool.acquire() as conn:
            query = """
                INSERT INTO ticket_management (
                    submitted_by_user_id,
                    ticket_category,
                    description,
                    log_id,
                    status
                )
                VALUES ($1, $2, $3, $4, $5)
                RETURNING ticket_id, timestamp_open
            """
            status_value = TicketStatus.OPEN.value
            row = await conn.fetchrow(
                query,
                profile_id,
                ticket_category,
                description,
                log_id,
                status_value
            )
            
            if row:
                return {
                    "ticket_id": row["ticket_id"],
                    "status": "success",
                    "timestamp_open": row["timestamp_open"].isoformat() if row["timestamp_open"] else None
                }
            return {"status": "error", "message": "Failed to create ticket"}
    
    async def get_employee_tickets(
        self,
        profile_id: int,
        include_closed: bool = False
    ) -> List[Dict]:
        """
        Get all tickets for a specific employee.
        
        Args:
            profile_id: Employee's profile_id
            include_closed: If True, include closed tickets; otherwise only open/in_progress
        
        Returns:
            List of ticket dictionaries
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT
                    t.ticket_id,
                    t.ticket_category,
                    t.status,
                    t.description,
                    t.log_id,
                    t.timestamp_open,
                    t.timestamp_closed,
                    t.resolution_detail,
                    d.asset_name,
                    d.trigger_type,
                    d.severity
                FROM ticket_management t
                LEFT JOIN detection_log d ON d.log_id = t.log_id
                WHERE t.submitted_by_user_id = $1
            """
            
            if not include_closed:
                query += " AND t.status IN ('OPEN', 'IN_PROGRESS')"
            
            query += " ORDER BY t.timestamp_open DESC"
            
            rows = await conn.fetch(query, profile_id)
            
            def normalize_category(val: Optional[str]) -> str:
                if not val:
                    return "GENERAL"
                key = val.strip().upper().replace("-", "_").replace(" ", "_")
                if key == "REQUEST":
                    return "EXCEPTION_REQUEST"
                return key
            
            def normalize_status(status: Optional[str], resolution_detail: Optional[str]) -> str:
                if not status:
                    return TicketStatus.OPEN.value
                if status in {
                    TicketStatus.OPEN.value,
                    TicketStatus.IN_PROGRESS.value,
                    TicketStatus.RESOLVED_CONFIRMED_VIOLATION.value,
                    TicketStatus.RESOLVED_FALSE_POSITIVE.value,
                    TicketStatus.USER_WITHDREW.value,
                    TicketStatus.NON_ACTIONABLE.value,
                    TicketStatus.DUPLICATE.value,
                }:
                    return status
                if status == "RESOLVED":
                    key = (resolution_detail or "").strip().upper().replace("-", " ")
                    mapping = {
                        "CONFIRMED VIOLATION": TicketStatus.RESOLVED_CONFIRMED_VIOLATION.value,
                        "FALSE POSITIVE": TicketStatus.RESOLVED_FALSE_POSITIVE.value,
                        "USER WITHDREW": TicketStatus.USER_WITHDREW.value,
                        "DUPLICATE": TicketStatus.DUPLICATE.value,
                        "NON ACTIONABLE": TicketStatus.NON_ACTIONABLE.value,
                    }
                    return mapping.get(key, TicketStatus.RESOLVED_CONFIRMED_VIOLATION.value)
                return status
            
            results = []
            for r in rows:
                row = dict(r)
                row["ticket_type"] = normalize_category(row.pop("ticket_category", None))
                row["status"] = normalize_status(row.get("status"), row.get("resolution_detail"))
                row["created_at"] = row.get("timestamp_open")
                results.append(row)
            
            return results
    
    async def get_employee_ticket_details(
        self,
        ticket_id: int,
        profile_id: int
    ) -> Optional[Dict]:
        """
        Get full ticket details for a specific ticket (only if owned by employee).
        
        Args:
            ticket_id: Ticket ID
            profile_id: Employee's profile_id (for security check)
        
        Returns:
            Ticket details dict or None if not found or not owned by employee
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT 
                    t.ticket_id,
                    t.ticket_category,
                    t.status,
                    t.description AS user_description,
                    t.log_id,
                    t.timestamp_open,
                    t.timestamp_closed,
                    t.resolution_detail,
                    u.user_id,
                    u.full_name AS user_name,
                    u.department,
                    u.phone_number,
                    d.asset_name,
                    d.device_name,
                    d.webcam_url,
                    d.screen_url,
                    d.source_hash_id,
                    d.timestamp AS detection_timestamp,
                    d.trigger_type,
                    d.severity,
                    d.review_status
                FROM ticket_management t
                JOIN user_profile u ON u.profile_id = t.submitted_by_user_id
                LEFT JOIN detection_log d ON d.log_id = t.log_id
                WHERE t.ticket_id = $1 AND t.submitted_by_user_id = $2
            """
            record = await conn.fetchrow(query, ticket_id, profile_id)
            
            if not record:
                return None
            
            result = dict(record)
            # Normalize category
            category = result.get("ticket_category")
            if category:
                key = category.strip().upper().replace("-", "_").replace(" ", "_")
                if key == "REQUEST":
                    result["ticket_category"] = "EXCEPTION_REQUEST"
                else:
                    result["ticket_category"] = key
            
            return result
    
    async def get_ticket_conversation(
        self,
        ticket_id: int,
        profile_id: int
    ) -> List[Dict]:
        """
        Get conversation thread for a ticket (only if owned by employee).
        
        Args:
            ticket_id: Ticket ID
            profile_id: Employee's profile_id (for security check)
        
        Returns:
            List of conversation messages
        """
        async with self.db.pool.acquire() as conn:
            # First verify ticket ownership
            ownership_check = await conn.fetchrow(
                "SELECT ticket_id FROM ticket_management WHERE ticket_id = $1 AND submitted_by_user_id = $2",
                ticket_id,
                profile_id
            )
            
            if not ownership_check:
                return []
            
            query = """
                SELECT 
                    tc.message_id,
                    tc.timestamp AS sent_at,
                    tc.message,
                    COALESCE(a.full_name, u.full_name) AS sender_name,
                    CASE 
                        WHEN tc.sender_admin_id IS NOT NULL THEN 'ADMIN'
                        ELSE 'USER'
                    END AS sender_type
                FROM ticket_conversation tc
                LEFT JOIN admin_accounts a ON a.admin_id = tc.sender_admin_id
                LEFT JOIN user_profile u ON u.profile_id = tc.sender_id
                WHERE tc.ticket_id = $1
                ORDER BY tc.timestamp ASC
            """
            rows = await conn.fetch(query, ticket_id)
            return [dict(r) for r in rows]
    
    async def add_employee_reply(
        self,
        ticket_id: int,
        profile_id: int,
        message_text: str
    ) -> Dict:
        """
        Add an employee reply to a ticket conversation.
        
        Args:
            ticket_id: Ticket ID
            profile_id: Employee's profile_id
            message_text: Reply message
        
        Returns:
            Dict with status
        """
        async with self.db.pool.acquire() as conn:
            # Verify ticket ownership
            ownership_check = await conn.fetchrow(
                "SELECT ticket_id FROM ticket_management WHERE ticket_id = $1 AND submitted_by_user_id = $2",
                ticket_id,
                profile_id
            )
            
            if not ownership_check:
                return {"status": "error", "message": "Ticket not found or access denied"}
            
            query = """
                INSERT INTO ticket_conversation (ticket_id, sender_id, message)
                VALUES ($1, $2, $3)
                RETURNING message_id, timestamp
            """
            row = await conn.fetchrow(query, ticket_id, profile_id, message_text)
            
            if row:
                return {
                    "status": "success",
                    "message_id": row["message_id"],
                    "timestamp": row["timestamp"].isoformat() if row["timestamp"] else None
                }
            return {"status": "error", "message": "Failed to add reply"}
    
    async def get_employee_detection_logs(
        self,
        profile_id: int,
        limit: int = 50
    ) -> List[Dict]:
        """
        Get detection logs for an employee (for ticket creation reference).
        
        Args:
            profile_id: Employee's profile_id
            limit: Maximum number of logs to return
        
        Returns:
            List of detection log dictionaries
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT 
                    dl.log_id,
                    dl.timestamp,
                    dl.asset_name,
                    dl.trigger_type,
                    dl.severity,
                    dl.review_status,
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
                    "asset_name": r["asset_name"],
                    "trigger_type": r["trigger_type"],
                    "severity": r["severity"],
                    "review_status": r["review_status"],
                    "is_application": r["is_application"] if r["is_application"] is not None else None,
                    "category": r["category"],
                }
                for r in rows
            ]


