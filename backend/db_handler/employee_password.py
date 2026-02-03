# backend/db_handler/employee_password.py
# Employee password management database operations

import logging

logger = logging.getLogger(__name__)


class EmployeePasswordHandler:
    """Database handler for employee password management operations."""

    def __init__(self, db):
        self.db = db

    async def update_employee_password(self, profile_id: int, new_password_hash: str):
        """
        Update employee password hash.
        Returns dict with status.
        """
        async with self.db.pool.acquire() as conn:
            async with conn.transaction():
                query = """
                    UPDATE user_profile
                    SET password_hash = $1
                    WHERE profile_id = $2
                    RETURNING profile_id
                """
                row = await conn.fetchrow(query, new_password_hash, profile_id)
                if not row:
                    return {"status": "not_found"}
                return {"status": "success", "profile_id": profile_id}

    async def mark_password_changed(self, profile_id: int):
        """
        Mark that employee has changed password (set requires_password_change = FALSE).
        Returns dict with status.
        """
        async with self.db.pool.acquire() as conn:
            async with conn.transaction():
                query = """
                    UPDATE user_profile
                    SET requires_password_change = FALSE
                    WHERE profile_id = $1
                    RETURNING profile_id
                """
                row = await conn.fetchrow(query, profile_id)
                if not row:
                    return {"status": "not_found"}
                return {"status": "success", "profile_id": profile_id}

