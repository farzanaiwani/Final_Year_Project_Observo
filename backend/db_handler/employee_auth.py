# backend/db_handler/employee_auth.py
# Employee authentication database operations

import logging
from typing import Optional
from backend.security.password_utils import pwd_context

logger = logging.getLogger(__name__)


class EmployeeAuthHandler:
    """Database handler for employee authentication operations."""

    def __init__(self, db):
        self.db = db

    async def get_employee_by_email(self, email: str):
        """
        Get employee by email. Returns dict with all user_profile fields.
        Uses LOWER(email) for case-insensitive matching.
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT profile_id, user_id, full_name, email, phone_number, 
                       department, job_position, device_name, account_status,
                       password_hash, requires_password_change, login_enabled
                FROM user_profile
                WHERE LOWER(email) = LOWER($1)
            """
            row = await conn.fetchrow(query, email.strip())
            if not row:
                return None
            return dict(row)

    async def authenticate_employee(self, email: str, password: str):
        """
        Authenticate employee by verifying password against stored hash.
        Returns dict with employee info if valid, None otherwise.
        Checks login_enabled = TRUE.
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT profile_id, user_id, full_name, email, phone_number,
                       department, job_position, device_name, account_status,
                       password_hash, requires_password_change, login_enabled
                FROM user_profile
                WHERE LOWER(email) = LOWER($1) AND login_enabled = TRUE
            """
            row = await conn.fetchrow(query, email.strip())
            if not row:
                logger.debug(f"[DEBUG] No employee found or login disabled for: {email}")
                return None

            # Check if password_hash exists
            if not row["password_hash"]:
                logger.debug(f"[DEBUG] No password hash set for employee: {email}")
                return None

            # Strip whitespace from hash - asyncpg TEXT columns may include trailing whitespace
            stored_hash = row["password_hash"].strip()
            
            # CRITICAL: Truncate password to 72 bytes before verification (bcrypt limit)
            # This is a safety check - password should already be validated in route
            # But we truncate here as a last resort to prevent bcrypt errors
            from backend.security.password_utils import safe_truncate_password
            password = safe_truncate_password(password)

            is_valid = pwd_context.verify(password, stored_hash)
            logger.debug(f"[DEBUG] Password match result for {email}: {is_valid}")

            if not is_valid:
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

    async def get_employee_profile_by_id(self, profile_id: int):
        """
        Get employee profile by profile_id.
        Returns dict with safe fields only (excludes password_hash).
        Used for profile display after authentication.
        """
        async with self.db.pool.acquire() as conn:
            query = """
                SELECT profile_id, user_id, full_name, email, phone_number,
                       department, job_position, device_name, account_status,
                       requires_password_change, login_enabled
                FROM user_profile
                WHERE profile_id = $1
            """
            row = await conn.fetchrow(query, profile_id)
            if not row:
                return None
            
            # Return dict without password_hash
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

