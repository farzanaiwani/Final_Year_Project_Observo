# ======================================================
# backend/api_client/token_manager.py
# Token Management and Refresh for Employee Agent
# ======================================================

import time
from typing import Optional, Dict
from jose import jwt, JWTError
from backend.api_client.base_client import BaseClient
from backend.api_client.backend_employee_auth import BackendEmployeeAuth
from backend.config import JWT_SECRET, JWT_ALGORITHM
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)


class TokenManager:
    """
    Manages JWT access token expiration detection and refresh using refresh tokens.
    
    Responsibilities:
    - Check if access token is expired or about to expire
    - Refresh access token using refresh token
    - Trigger re-authentication if refresh fails
    """
    
    # Token refresh threshold: refresh if expires within 2 minutes
    REFRESH_THRESHOLD_SECONDS = 120
    
    @staticmethod
    def is_access_token_expired(access_token: Optional[str]) -> bool:
        """
        Check if access token is expired or about to expire.
        
        Args:
            access_token: JWT access token string
        
        Returns:
            bool: True if token is expired or will expire soon, False otherwise
        """
        if not access_token:
            return True
        
        try:
            # Decode token without verification (we just want to read expiration)
            decoded = jwt.decode(access_token, JWT_SECRET, algorithms=[JWT_ALGORITHM], options={"verify_signature": False, "verify_exp": False})
            
            # Verify token type is "access"
            if decoded.get("type") != "access":
                logger.warning("Token is not an access token")
                return True
            
            # Check expiration claim
            exp = decoded.get('exp')
            if exp is None:
                # No expiration claim - assume valid
                return False
            
            # Check if expired or will expire within threshold
            current_time = time.time()
            time_until_expiry = exp - current_time
            
            if time_until_expiry <= 0:
                logger.info("Access token is expired")
                return True
            
            if time_until_expiry <= TokenManager.REFRESH_THRESHOLD_SECONDS:
                # Silent - refresh happens automatically
                return True
            
            return False
            
        except JWTError as e:
            logger.error(f"Failed to decode access token: {e}")
            return True
        except Exception as e:
            logger.error(f"Error checking access token expiration: {e}", exc_info=True)
            # On error, assume expired to be safe
            return True
    
    @staticmethod
    async def refresh_token_if_needed() -> bool:
        """
        Check access token expiration and attempt refresh using refresh token if needed.
        
        Returns:
            bool: True if token is valid or refreshed, False if re-auth needed
        """
        access_token = BaseClient.TOKEN
        refresh_token = BaseClient.REFRESH_TOKEN
        
        # Check if access token needs refresh
        if not TokenManager.is_access_token_expired(access_token):
            return True
        
        # Need refresh token to proceed
        if not refresh_token:
            logger.warning("Access token expired but no refresh token available")
            return False
        
        logger.info("Access token expired or about to expire - attempting refresh...")
        
        try:
            # Attempt to refresh using refresh token
            refresh_result = BackendEmployeeAuth.refresh_access_token(refresh_token)
            if refresh_result.get("status") == "success":
                new_access_token = refresh_result.get("token")
                new_refresh_token = refresh_result.get("refresh_token")
                
                if new_access_token:
                    BaseClient.set_token(new_access_token)
                    if new_refresh_token:
                        BaseClient.set_refresh_token(new_refresh_token)
                    
                    # Save tokens to secure storage
                    try:
                        from frontend.employee.utils.token_storage import save_tokens
                        save_tokens(new_access_token, new_refresh_token or refresh_token)
                    except Exception as e:
                        logger.warning(f"Failed to save refreshed tokens: {e}")
                    
                    logger.info("Access token refreshed successfully")
                    return True
                else:
                    logger.warning("Token refresh returned no access token")
                    return False
            else:
                error_msg = refresh_result.get("message", "Unknown error")
                logger.warning(f"Token refresh failed: {error_msg}")
                # Clear tokens on refresh failure
                BaseClient.set_token(None)
                BaseClient.set_refresh_token(None)
                return False
        except Exception as e:
            logger.error(f"Token refresh exception: {e}", exc_info=True)
            # Clear tokens on exception
            BaseClient.set_token(None)
            BaseClient.set_refresh_token(None)
            return False
    
    @staticmethod
    def get_token_expiry_time(token: Optional[str]) -> Optional[float]:
        """
        Get token expiration time as Unix timestamp.
        
        Args:
            token: JWT token string
        
        Returns:
            Optional[float]: Expiration timestamp, or None if cannot determine
        """
        if not token:
            return None
        
        try:
            decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM], options={"verify_signature": False, "verify_exp": False})
            exp = decoded.get('exp')
            return float(exp) if exp else None
        except Exception:
            return None


