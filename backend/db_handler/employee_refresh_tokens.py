# ================================================================
# backend/db_handler/employee_refresh_tokens.py
# Database handler for employee refresh token management
# ================================================================

import hashlib
import logging
from typing import Optional, Dict
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class EmployeeRefreshTokenHandler:
    """Database handler for employee refresh token operations."""

    def __init__(self, db):
        self.db = db

    def _hash_token(self, token: str) -> str:
        """
        Hash refresh token using SHA-256.
        
        Args:
            token: Plain refresh token string
        
        Returns:
            str: SHA-256 hash (hex digest)
        """
        return hashlib.sha256(token.encode('utf-8')).hexdigest()

    async def store_refresh_token(
        self,
        employee_id: int,
        refresh_token: str,
        expires_at: datetime
    ) -> Dict:
        """
        Store refresh token hash in database.
        
        Args:
            employee_id: Employee profile_id
            refresh_token: Plain refresh token (will be hashed)
            expires_at: Token expiration timestamp
        
        Returns:
            dict: {"status": "success"} or {"status": "error", "message": "..."}
        """
        try:
            token_hash = self._hash_token(refresh_token)
            
            async with self.db.pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO employee_refresh_tokens 
                    (employee_id, token_hash, expires_at)
                    VALUES ($1, $2, $3)
                """, employee_id, token_hash, expires_at)
            
            logger.info(f"Refresh token stored for employee_id: {employee_id}")
            return {"status": "success"}
            
        except Exception as e:
            logger.error(f"Error storing refresh token: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}

    async def get_refresh_token_row(self, refresh_token: str) -> Optional[Dict]:
        """
        Get refresh token row by token hash.
        
        Args:
            refresh_token: Plain refresh token (will be hashed)
        
        Returns:
            dict: Token row data, or None if not found
        """
        try:
            token_hash = self._hash_token(refresh_token)
            
            async with self.db.pool.acquire() as conn:
                row = await conn.fetchrow("""
                    SELECT id, employee_id, token_hash, issued_at, expires_at, 
                           revoked, replaced_by_hash, last_used_at
                    FROM employee_refresh_tokens
                    WHERE token_hash = $1
                """, token_hash)
            
            if row:
                return dict(row)
            return None
            
        except Exception as e:
            logger.error(f"Error getting refresh token row: {e}", exc_info=True)
            return None

    async def revoke_refresh_token(
        self,
        refresh_token: str,
        replaced_by_hash: Optional[str] = None
    ) -> bool:
        """
        Revoke a refresh token (mark as revoked).
        
        Args:
            refresh_token: Plain refresh token (will be hashed)
            replaced_by_hash: Optional hash of replacement token (for rotation)
        
        Returns:
            bool: True if revoked successfully, False otherwise
        """
        try:
            token_hash = self._hash_token(refresh_token)
            
            async with self.db.pool.acquire() as conn:
                await conn.execute("""
                    UPDATE employee_refresh_tokens
                    SET revoked = TRUE, replaced_by_hash = $2
                    WHERE token_hash = $1
                """, token_hash, replaced_by_hash)
            
            logger.info(f"Refresh token revoked: {token_hash[:16]}...")
            return True
            
        except Exception as e:
            logger.error(f"Error revoking refresh token: {e}", exc_info=True)
            return False

    async def revoke_all_refresh_tokens(self, employee_id: int) -> bool:
        """
        Revoke all refresh tokens for an employee.
        Used when account is disabled or security breach detected.
        
        Args:
            employee_id: Employee profile_id
        
        Returns:
            bool: True if revoked successfully, False otherwise
        """
        try:
            async with self.db.pool.acquire() as conn:
                result = await conn.execute("""
                    UPDATE employee_refresh_tokens
                    SET revoked = TRUE
                    WHERE employee_id = $1 AND revoked = FALSE
                """, employee_id)
            
            logger.info(f"All refresh tokens revoked for employee_id: {employee_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error revoking all refresh tokens: {e}", exc_info=True)
            return False

    async def update_last_used(self, refresh_token: str) -> bool:
        """
        Update last_used_at timestamp for a refresh token.
        
        Args:
            refresh_token: Plain refresh token (will be hashed)
        
        Returns:
            bool: True if updated successfully, False otherwise
        """
        try:
            token_hash = self._hash_token(refresh_token)
            
            async with self.db.pool.acquire() as conn:
                await conn.execute("""
                    UPDATE employee_refresh_tokens
                    SET last_used_at = NOW()
                    WHERE token_hash = $1
                """, token_hash)
            
            return True
            
        except Exception as e:
            logger.error(f"Error updating last_used_at: {e}", exc_info=True)
            return False

    async def cleanup_expired_tokens(self) -> int:
        """
        Delete expired refresh tokens from database.
        Should be run periodically (e.g., daily cron job).
        
        Returns:
            int: Number of tokens deleted
        """
        try:
            async with self.db.pool.acquire() as conn:
                result = await conn.execute("""
                    DELETE FROM employee_refresh_tokens
                    WHERE expires_at < NOW()
                """)
            
            deleted_count = result.split()[-1] if result else 0
            if deleted_count:
                logger.info(f"Cleaned up {deleted_count} expired refresh tokens")
            return int(deleted_count) if deleted_count else 0
            
        except Exception as e:
            logger.error(f"Error cleaning up expired tokens: {e}", exc_info=True)
            return 0



