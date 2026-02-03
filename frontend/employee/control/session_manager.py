# ======================================================
# frontend/employee/control/session_manager.py
# Session Manager for Employee Agent
# Coordinates login and consent before monitoring can start
# ======================================================

import asyncio
import socket
import concurrent.futures
from typing import Optional, Dict
from PyQt5.QtWidgets import QApplication, QMessageBox
from backend.api_client.backend_employee_auth import BackendEmployeeAuth
from backend.api_client.token_manager import TokenManager
from backend.api_client.base_client import BaseClient
from frontend.employee.control.consent_dialog import ConsentDialog
from frontend.employee.employee_login import EmployeeLogin
from frontend.employee.utils.token_storage import load_tokens, save_tokens, clear_tokens, cleanup_old_token_files
from frontend.employee.utils.email_validator import validate_email, sanitize_email

# Logging
from frontend.employee.utils.logger import get_logger
logger = get_logger(__name__)


class SessionManager:
    """
    Manages employee agent session state: login and consent.
    
    Session State:
    - logged_in: bool - Whether employee is authenticated
    - consent_granted: bool - Whether monitoring consent has been granted
    - session_token: str - JWT token from authentication
    - employee_profile: dict - Employee profile information
    
    The session manager coordinates:
    1. Silent login attempt
    2. Manual login if silent login fails
    3. Consent request after successful login
    4. Session validation before monitoring starts
    """
    
    def __init__(self):
        """Initialize session manager with empty state."""
        self.logged_in = False
        self.consent_granted = False
        self.session_token: Optional[str] = None
        self.employee_profile: Optional[Dict] = None
        self.backend = BackendEmployeeAuth()
        
        # Track if consent dialog has been shown in this runtime
        self._consent_dialog_shown = False
    
    async def initialize_session(self) -> bool:
        """
        Initialize the session: try silent login, then request consent.
        
        Flow:
        1. Clean up legacy token files (one-time)
        2. Check if already logged in (token exists)
        3. If not logged in:
           a. Attempt silent login
           b. If silent login fails → open manual login dialog
        4. After successful login → request consent
        5. If consent declined → return False (agent should shut down)
        
        Returns:
            bool: True if session is ready (login + consent), False otherwise
        """
        # Clean up legacy token files at startup (one-time cleanup)
        cleanup_old_token_files()
        
        # ✅ TEMPORARILY DISABLED FOR BRUTE FORCE TESTING
        # Token loading is disabled to force login page to appear.
        # Uncomment the block below to re-enable token caching:
        # Check if already logged in (tokens exist from previous session)
        # try:
        #     access_token, refresh_token = load_tokens()
        #     if access_token:
        #         # Set tokens in BaseClient
        #         BaseClient.set_token(access_token)
        #         if refresh_token:
        #             BaseClient.set_refresh_token(refresh_token)
        #         
        #         # Try to refresh if access token expired
        #         if await TokenManager.refresh_token_if_needed():
        #             # Token refreshed or still valid - verify by fetching profile
        #             self.session_token = BaseClient.TOKEN
        #             await self._fetch_employee_profile()
        #             if self.employee_profile:
        #                 # Token is valid, we're logged in
        #                 self.logged_in = True
        #             else:
        #                 # Token invalid, clear it
        #                 self.session_token = None
        #                 BaseClient.set_token(None)
        #                 BaseClient.set_refresh_token(None)
        #                 clear_tokens()
        #                 self.logged_in = False
        #         else:
        #             # Refresh failed - clear tokens
        #             self.session_token = None
        #             BaseClient.set_token(None)
        #             BaseClient.set_refresh_token(None)
        #             clear_tokens()
        #             self.logged_in = False
        #     else:
        #         self.logged_in = False
        # except Exception as e:
        #     logger.error(f"Error loading tokens: {e}", exc_info=True)
        #     self.logged_in = False
        
        # Force logged_in to False for testing (bypass token cache)
        self.logged_in = False
        
        # Step 1: Attempt login if not already logged in
        if not self.logged_in:
            # ✅ TEMPORARILY DISABLED FOR BRUTE FORCE TESTING
            # Silent login is disabled to force manual login page to appear.
            # Uncomment the line below to re-enable silent login:
            # silent_success = await self.silent_login()
            silent_success = False  # Force silent login to fail
            
            if not silent_success:
                # Step 2: Silent login failed - show manual login dialog
                manual_success = await self._show_manual_login()
                if not manual_success:
                    # Manual login failed or cancelled
                    return False
        
        # Step 3: Login successful - request consent
        consent_success = await self.show_consent_dialog()
        if not consent_success:
            # Consent declined - agent should shut down
            return False
        
        # Session is ready
        return True
    
    async def silent_login(self) -> bool:
        """
        Attempt automatic silent login using device name.
        
        Returns:
            bool: True if silent login succeeded, False otherwise
        """
        try:
            # Get device name (hostname)
            device_name = socket.gethostname()
            
            # Optional: Try to get email from Windows username
            # For now, we'll use None and let backend match by device_name only
            email = None
            
            # Use sync version to avoid anyio/qasync conflicts
            response = BackendEmployeeAuth.silent_login_sync(device_name=device_name, email=email)
            
            if response.get("status") == "success":
                token = response.get("token")
                requires_password_change = response.get("requires_password_change", False)
                
                if token:
                    # Store tokens
                    self.session_token = token
                    BaseClient.set_token(token)
                    refresh_token = response.get("refresh_token")
                    if refresh_token:
                        BaseClient.set_refresh_token(refresh_token)
                        save_tokens(token, refresh_token)
                    else:
                        save_tokens(token, "")
                    
                    # Fetch employee profile
                    await self._fetch_employee_profile()
                    
                    # Check if password change is required
                    if requires_password_change:
                        # Password change required - cannot proceed with monitoring
                        # User should change password first
                        QMessageBox.warning(
                            None,
                            "Password Change Required",
                            "You must change your password before monitoring can start.\n"
                            "Please change your password and restart the application."
                        )
                        return False
                    
                    self.logged_in = True
                    return True
            else:
                # Silent login failed
                return False
                
        except Exception as e:
            # Silent login failed due to error
            logger.error(f"[SessionManager] Silent login error: {e}", exc_info=True)
            return False
    
    async def manual_login(self, email: str, password: str) -> bool:
        """
        Perform manual login with email and password.
        
        Args:
            email: Employee email address
            password: Employee password
        
        Returns:
            bool: True if login succeeded, False otherwise
        """
        # Validate email format
        is_valid, error_message = validate_email(email)
        if not is_valid:
            logger.warning(f"[SessionManager] Invalid email format: {email}")
            return False
        
        # Sanitize email (lowercase, trimmed)
        email = sanitize_email(email)
        
        try:
            # Use sync version to avoid anyio/qasync conflicts
            response = BackendEmployeeAuth.login_employee_sync(email, password)
            
            if response.get("status") == "success":
                token = response.get("token")
                requires_password_change = response.get("requires_password_change", False)
                
                if token:
                    # Store tokens
                    self.session_token = token
                    BaseClient.set_token(token)
                    refresh_token = response.get("refresh_token")
                    if refresh_token:
                        BaseClient.set_refresh_token(refresh_token)
                        save_tokens(token, refresh_token)
                    else:
                        save_tokens(token, "")
                    
                    # Fetch employee profile
                    await self._fetch_employee_profile()
                    
                    # Check if password change is required
                    if requires_password_change:
                        # Password change required - cannot proceed with monitoring
                        QMessageBox.warning(
                            None,
                            "Password Change Required",
                            "You must change your password before monitoring can start.\n"
                            "Please change your password and restart the application."
                        )
                        return False
                    
                    self.logged_in = True
                    return True
            else:
                # Login failed
                error_msg = response.get("message", "Login failed. Please check your credentials.")
                QMessageBox.critical(None, "Login Failed", error_msg)
                return False
                
        except Exception as e:
            # Login error - sanitize error message
            logger.error(f"[SessionManager] Manual login connection error: {e}", exc_info=True)
            QMessageBox.critical(None, "Login Error", "Connection error. Please check your network and try again.")
            return False
    
    async def _show_manual_login(self) -> bool:
        """
        Show manual login dialog and wait for result.
        
        Uses the existing EmployeeLogin dialog. Since it opens the main window
        automatically on success, we check for token after the dialog closes.
        
        Returns:
            bool: True if login succeeded, False if cancelled or failed
        """
        # Create and show login dialog
        login_dialog = EmployeeLogin()
        login_dialog.show()
        
        # Wait for dialog to close (user logged in, cancelled, or closed)
        # The dialog will attempt silent login first, then show manual login form
        while login_dialog.isVisible():
            await asyncio.sleep(0.1)  # Small delay to avoid busy waiting
            QApplication.processEvents()  # Process Qt events
        
        # Check if we have a token now (login was successful)
        # EmployeeLogin saves token to file on success
        try:
            access_token, refresh_token = load_tokens()
            token = access_token
            if token:
                self.session_token = token
                await self._fetch_employee_profile()
                self.logged_in = True
                return True
        except Exception:
            pass
        
        # No token found - login was cancelled or failed
        return False
    
    async def show_consent_dialog(self) -> bool:
        """
        Show consent dialog and wait for user response.
        
        Consent must be requested once per application runtime.
        If the employee agent restarts, consent must be asked again.
        
        Returns:
            bool: True if consent granted, False if declined
        """
        # Check if consent was already granted in this runtime
        if self.consent_granted:
            return True
        
        # Check if consent dialog was already shown (to avoid showing multiple times)
        if self._consent_dialog_shown:
            # Already shown - return current consent status
            return self.consent_granted
        
        # Mark as shown
        self._consent_dialog_shown = True
        
        # Create and show consent dialog
        consent_dialog = ConsentDialog()
        result = consent_dialog.exec_()
        
        if result:
            # Consent granted
            self.consent_granted = True
            return True
        else:
            # Consent declined
            self.consent_granted = False
            
            # Show message that agent will shut down
            QMessageBox.information(
                None,
                "Consent Declined",
                "Monitoring consent was declined.\n"
                "The monitoring agent will now shut down."
            )
            return False
    
    def require_session_ready(self) -> bool:
        """
        Check if session is ready (logged in + consent granted + valid token).
        
        Also checks token expiration and invalidates session if token expired.
        This method should be called before starting any monitoring logic.
        
        Returns:
            bool: True if session is ready, False otherwise
        """
        if not (self.logged_in and self.consent_granted):
            return False
        
        # Check token expiration and refresh if needed
        token = BaseClient.TOKEN or self.session_token
        if token and TokenManager.is_access_token_expired(token):
            # Token expired - mark session as not ready
            # Note: Token refresh should be handled asynchronously by the caller
            # This synchronous method just checks if session is ready
            # Silent - token refresh happens automatically
            # Don't invalidate here - let async refresh handle it
            # Just return False to indicate session not ready
            return False
        
        return True
    
    async def check_and_refresh_token(self) -> bool:
        """
        Check token expiration and attempt refresh if needed.
        
        Returns:
            bool: True if token is valid or refreshed, False if re-auth needed
        """
        if not self.logged_in:
            return False
        
        token_valid = await TokenManager.refresh_token_if_needed()
        
        if not token_valid:
            logger.warning("Token refresh failed - session invalidated")
            self.logged_in = False
            self.consent_granted = False
            self.session_token = None
            return False
        
        return True
    
    def logout(self):
        """
        Logout and clear session state.
        This resets all session data including consent.
        """
        self.logged_in = False
        self.consent_granted = False
        self.session_token = None
        self.employee_profile = None
        self._consent_dialog_shown = False
        
        # Clear saved tokens
        clear_tokens()
        
        # Clear tokens from BaseClient
        BaseClient.set_token(None)
        BaseClient.set_refresh_token(None)
    
    async def _fetch_employee_profile(self):
        """
        Fetch employee profile information after successful login.
        Validates that profile contains required fields (especially user_id).
        """
        try:
            # Run sync API call in executor
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                self.backend.get_employee_profile
            )
            
            if response.get("status") == "success":
                profile = response.get("profile")
                
                # Validate profile structure
                if not profile or not isinstance(profile, dict):
                    logger.error(f"[SessionManager] Invalid profile response: {profile}")
                    self.employee_profile = None
                    return
                
                # CRITICAL: Validate that user_id exists in profile
                if "user_id" not in profile or not profile.get("user_id"):
                    logger.error(
                        f"[SessionManager] CRITICAL: Profile missing user_id! "
                        f"Profile keys: {list(profile.keys())}, Profile: {profile}"
                    )
                    self.employee_profile = None
                    return
                
                # Profile is valid - store it
                self.employee_profile = profile
                logger.info(
                    f"[SessionManager] Profile fetched successfully: "
                    f"user_id={profile.get('user_id')}, "
                    f"email={profile.get('email')}, "
                    f"device_name={profile.get('device_name')}"
                )
            else:
                error_msg = response.get("message", "Unknown error")
                logger.error(
                    f"[SessionManager] Profile fetch failed: {error_msg}. "
                    f"Response: {response}"
                )
                self.employee_profile = None
                
        except Exception as e:
            logger.error(
                f"[SessionManager] Exception while fetching profile: {e}", 
                exc_info=True
            )
            self.employee_profile = None
    
    def get_session_token(self) -> Optional[str]:
        """Get the current session token."""
        return self.session_token
    
    def get_employee_profile(self) -> Optional[Dict]:
        """
        Get the current employee profile.
        Returns None if profile is invalid or missing required fields (user_id).
        """
        if not self.employee_profile:
            return None
        
        # Validate that profile has required fields
        if "user_id" not in self.employee_profile or not self.employee_profile.get("user_id"):
            logger.warning(
                f"[SessionManager] Profile exists but missing user_id! "
                f"Profile keys: {list(self.employee_profile.keys())}"
            )
            return None
        
        return self.employee_profile
    
    def is_logged_in(self) -> bool:
        """Check if user is logged in."""
        return self.logged_in
    
    def has_consent(self) -> bool:
        """Check if consent has been granted."""
        return self.consent_granted


# ======================================================
# GLOBAL SESSION MANAGER INSTANCE
# ======================================================
# Singleton instance for use throughout the application
_session_manager_instance: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """
    Get the global session manager instance.
    Creates a new instance if one doesn't exist.
    
    Returns:
        SessionManager: The global session manager instance
    """
    global _session_manager_instance
    if _session_manager_instance is None:
        _session_manager_instance = SessionManager()
    return _session_manager_instance


def reset_session_manager():
    """
    Reset the global session manager instance.
    Useful for testing or when restarting the agent.
    """
    global _session_manager_instance
    _session_manager_instance = None

