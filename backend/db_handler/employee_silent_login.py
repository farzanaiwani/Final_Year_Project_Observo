# backend/db_handler/employee_silent_login.py
# Employee silent login database operations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class EmployeeSilentLoginHandler:
    """Database handler for employee silent login operations."""

    def __init__(self, db):
        self.db = db

    async def find_employee_by_device(self, device_name: str, email: Optional[str] = None):
        """
        Find employee by device_name and/or email for silent login.
        Returns dict with employee info if found and login_enabled = TRUE, None otherwise.
        """
        async with self.db.pool.acquire() as conn:
            conditions = ["login_enabled = TRUE"]
            params = []
            param_idx = 1

            if device_name:
                conditions.append(f"LOWER(device_name) = LOWER(${param_idx})")
                params.append(device_name.strip())
                param_idx += 1

            if email:
                conditions.append(f"LOWER(email) = LOWER(${param_idx})")
                params.append(email.strip())
                param_idx += 1

            if not conditions or len(conditions) == 1:  # Only login_enabled check
                logger.debug("[DEBUG] Silent login: device_name or email required")
                return None

            where_clause = " AND ".join(conditions)
            query = f"""
                SELECT profile_id, user_id, full_name, email, phone_number,
                       department, job_position, device_name, account_status,
                       password_hash, requires_password_change, login_enabled
                FROM user_profile
                WHERE {where_clause}
            """
            row = await conn.fetchrow(query, *params)
            if not row:
                logger.debug(f"[DEBUG] No employee found for device: {device_name}, email: {email}")
                return None

            return {
                "profile_id": row["profile_id"],
                "user_id": row["user_id"],
                "full_name": row["full_name"],
                "email": row["email"],
                "phone_number": row["phone_number"],
                "department": row["department"],
                "job_position": row["job_position"],
                "device_name": row["device_name"],
                "account_status": row["account_status"],
                "requires_password_change": row["requires_password_change"],
                "login_enabled": row["login_enabled"],
            }

