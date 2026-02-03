# ======================================================
# backend/security/rate_limiter.py
# Rate Limiting for Authentication Endpoints
# ======================================================

import time
from typing import Dict, Optional
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)

# Rate limiting configuration
MAX_LOGIN_ATTEMPTS = 5  # Maximum failed login attempts
RATE_LIMIT_WINDOW_SECONDS = 900  # 15 minutes
LOCKOUT_DURATION_SECONDS = 1800  # 30 minutes lockout after max attempts

# In-memory storage for rate limiting
# In production, consider using Redis or database for distributed systems
_login_attempts: Dict[str, list] = defaultdict(list)  # email -> [timestamp1, timestamp2, ...]
_account_locks: Dict[str, float] = {}  # email -> lock_until_timestamp


def check_rate_limit(email: str) -> tuple[bool, Optional[str], Optional[int]]:
    """
    Check if login attempt is allowed based on rate limiting rules.
    
    Args:
        email: Email address attempting to login
    
    Returns:
        Tuple[bool, Optional[str], Optional[int]]:
        - allowed: True if login is allowed, False if rate limited
        - error_message: Error message if rate limited, None if allowed
        - retry_after_seconds: Seconds until retry is allowed, None if allowed
    """
    current_time = time.time()
    email_lower = email.lower().strip()
    
    # Check if account is locked
    if email_lower in _account_locks:
        lock_until = _account_locks[email_lower]
        if current_time < lock_until:
            remaining_seconds = int(lock_until - current_time)
            return False, f"Too many failed login attempts. Account locked for {remaining_seconds // 60} minutes. Please try again later.", remaining_seconds
        else:
            # Lock expired, remove it
            del _account_locks[email_lower]
            _login_attempts[email_lower] = []  # Reset attempts
    
    # Clean old attempts outside the rate limit window
    window_start = current_time - RATE_LIMIT_WINDOW_SECONDS
    _login_attempts[email_lower] = [
        ts for ts in _login_attempts[email_lower] 
        if ts > window_start
    ]
    
    # Check if max attempts exceeded
    attempt_count = len(_login_attempts[email_lower])
    if attempt_count >= MAX_LOGIN_ATTEMPTS:
        # Lock account
        lock_until = current_time + LOCKOUT_DURATION_SECONDS
        _account_locks[email_lower] = lock_until
        remaining_seconds = LOCKOUT_DURATION_SECONDS
        
        logger.warning(f"Rate limit exceeded for email: {email_lower}. Account locked for {LOCKOUT_DURATION_SECONDS // 60} minutes.")
        
        return False, f"Too many failed login attempts. Account locked for {LOCKOUT_DURATION_SECONDS // 60} minutes. Please try again later.", remaining_seconds
    
    # Check if approaching limit (warn user)
    if attempt_count >= MAX_LOGIN_ATTEMPTS - 1:
        remaining_attempts = MAX_LOGIN_ATTEMPTS - attempt_count
        return True, f"Warning: {remaining_attempts} login attempt(s) remaining before account lockout.", None
    
    return True, None, None


def record_failed_attempt(email: str):
    """
    Record a failed login attempt.
    
    Args:
        email: Email address that failed to login
    """
    current_time = time.time()
    email_lower = email.lower().strip()
    
    _login_attempts[email_lower].append(current_time)
    
    # Clean old attempts
    window_start = current_time - RATE_LIMIT_WINDOW_SECONDS
    _login_attempts[email_lower] = [
        ts for ts in _login_attempts[email_lower] 
        if ts > window_start
    ]
    
    attempt_count = len(_login_attempts[email_lower])
    logger.info(f"Failed login attempt recorded for {email_lower}. Total attempts in window: {attempt_count}/{MAX_LOGIN_ATTEMPTS}")


def clear_successful_login(email: str):
    """
    Clear failed login attempts after successful login.
    
    Args:
        email: Email address that successfully logged in
    """
    email_lower = email.lower().strip()
    
    if email_lower in _login_attempts:
        del _login_attempts[email_lower]
    
    if email_lower in _account_locks:
        del _account_locks[email_lower]
    
    logger.debug(f"Cleared rate limit data for successful login: {email_lower}")


def get_remaining_attempts(email: str) -> int:
    """
    Get remaining login attempts for an email.
    
    Args:
        email: Email address
    
    Returns:
        int: Remaining attempts before lockout
    """
    email_lower = email.lower().strip()
    current_time = time.time()
    
    # Clean old attempts
    window_start = current_time - RATE_LIMIT_WINDOW_SECONDS
    if email_lower in _login_attempts:
        _login_attempts[email_lower] = [
            ts for ts in _login_attempts[email_lower] 
            if ts > window_start
        ]
        attempt_count = len(_login_attempts[email_lower])
        return max(0, MAX_LOGIN_ATTEMPTS - attempt_count)
    
    return MAX_LOGIN_ATTEMPTS


def reset_rate_limiter():
    """
    Reset the entire rate limiter state.
    
    This function is primarily for testing purposes to clear all rate limit data.
    In production, rate limit data should persist across requests.
    """
    global _login_attempts, _account_locks
    _login_attempts.clear()
    _account_locks.clear()
    logger.debug("Rate limiter state reset")

