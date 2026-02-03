# ======================================================
# frontend/employee/utils/token_storage.py
# Secure token storage using DPAPI (Windows) or file encryption
# ======================================================

import os
import sys
import json
from typing import Optional, Tuple
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)

# Windows DPAPI support
try:
    import win32crypt
    DPAPI_AVAILABLE = True
except ImportError:
    DPAPI_AVAILABLE = False
    logger.warning("win32crypt not available. Using plain file storage (less secure).")


def get_token_directory() -> str:
    """
    Get path to token storage directory.
    Uses AppData\Local\Observo on Windows, ~/.observo on Linux/Mac.
    """
    if sys.platform == "win32":
        token_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo")
    else:
        token_dir = os.path.join(os.path.expanduser("~"), ".observo")
    
    os.makedirs(token_dir, exist_ok=True)
    return token_dir


def get_token_file_path() -> str:
    """
    Get path to token storage file.
    Uses AppData\Local\Observo\tokens.json on Windows.
    """
    token_dir = get_token_directory()
    return os.path.join(token_dir, "tokens.json")


def cleanup_old_token_files() -> int:
    """
    Remove legacy EMPLOYEE token files from previous authentication versions.
    
    IMPORTANT: This function ONLY removes employee-specific legacy files.
    It does NOT touch admin token files or admin directories.
    
    Deletes known EMPLOYEE legacy token filenames:
    - employee_token.txt
    - jwt_token.txt (only if in employee context)
    - session_token.txt (only if in employee context)
    
    Checks:
    - Observo app directory (employee context only)
    - Current working directory (employee context only)
    
    PROTECTED:
    - tokens.json (current secure storage)
    - admin_token.txt (admin token file)
    - Any files in Admin/ subdirectory
    - Any admin-related token files
    
    Returns:
        int: Number of files deleted
    """
    deleted_count = 0
    
    # List of EMPLOYEE-specific legacy token filenames
    # Only employee-related files - admin_token.txt is explicitly excluded
    employee_legacy_files = [
        "employee_token.txt",
        # Note: jwt_token.txt and session_token.txt are only removed if clearly employee-related
        # We exclude generic names that might be used by admin
    ]
    
    # Only check employee token directory (NOT admin directory)
    employee_token_dir = get_token_directory()
    
    # Directories to check (employee context only)
    directories_to_check = [
        employee_token_dir,  # Observo app directory (employee)
        os.getcwd(),  # Current working directory (where old employee files might be)
    ]
    
    # Get admin directory path to exclude it
    if sys.platform == "win32":
        admin_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo", "Admin")
    else:
        admin_dir = os.path.join(os.path.expanduser("~"), ".observo", "Admin")
    
    for directory in directories_to_check:
        if not os.path.exists(directory):
            continue
        
        # SKIP admin directory entirely - never touch admin files
        if os.path.abspath(directory) == os.path.abspath(admin_dir):
            logger.debug(f"Skipping admin directory: {directory}")
            continue
        
        # Skip if this directory contains an Admin subdirectory (safety check)
        admin_subdir = os.path.join(directory, "Admin")
        if os.path.exists(admin_subdir):
            logger.debug(f"Skipping directory with Admin subdirectory: {directory}")
            continue
        
        for filename in employee_legacy_files:
            file_path = os.path.join(directory, filename)
            
            # Skip if file doesn't exist
            if not os.path.exists(file_path):
                continue
            
            # Safety check: ensure we're not deleting tokens.json
            if filename == "tokens.json":
                logger.warning(f"Skipping tokens.json - this should not be in legacy files list")
                continue
            
            # Safety check: NEVER delete admin_token.txt
            if filename == "admin_token.txt" or "admin" in filename.lower():
                logger.debug(f"Skipping admin token file: {file_path}")
                continue
            
            try:
                os.remove(file_path)
                deleted_count += 1
                logger.info(f"Deleted legacy employee token file: {file_path}")
            except PermissionError:
                logger.warning(f"Permission denied when deleting legacy token file: {file_path}")
            except Exception as e:
                logger.error(f"Error deleting legacy token file {file_path}: {e}", exc_info=True)
    
    if deleted_count > 0:
        logger.info(f"Cleaned up {deleted_count} legacy employee token file(s)")
    else:
        logger.debug("No legacy employee token files found to clean up")
    
    return deleted_count


def encrypt_refresh_token(token: str) -> str:
    """
    Encrypt refresh token using DPAPI (Windows) or return as-is (other platforms).
    
    Args:
        token: Plain refresh token string
    
    Returns:
        str: Encrypted token (or plain token if DPAPI unavailable)
    """
    if not DPAPI_AVAILABLE:
        # On non-Windows or if win32crypt unavailable, return as-is
        # In production, consider using a different encryption method
        return token
    
    try:
        # DPAPI encrypt (Windows-specific, user-scoped)
        encrypted = win32crypt.CryptProtectData(
            token.encode('utf-8'),
            "Observo Refresh Token",
            None,
            None,
            None,
            0
        )
        # Return base64-encoded encrypted data
        import base64
        return base64.b64encode(encrypted).decode('utf-8')
    except Exception as e:
        logger.error(f"Error encrypting refresh token: {e}", exc_info=True)
        # Fallback: return as-is (less secure)
        return token


def decrypt_refresh_token(encrypted_token: str) -> Optional[str]:
    """
    Decrypt refresh token using DPAPI (Windows) or return as-is.
    
    Args:
        encrypted_token: Encrypted token string
    
    Returns:
        str: Decrypted token, or None if decryption fails
    """
    if not DPAPI_AVAILABLE:
        # Assume plain token if DPAPI unavailable
        return encrypted_token
    
    try:
        # Decode base64
        import base64
        encrypted_data = base64.b64decode(encrypted_token.encode('utf-8'))
        
        # DPAPI decrypt
        decrypted_data, _ = win32crypt.CryptUnprotectData(
            encrypted_data,
            None,
            None,
            None,
            0
        )
        return decrypted_data if isinstance(decrypted_data, str) else decrypted_data.decode('utf-8')

    except Exception as e:
        logger.error(f"Error decrypting refresh token: {e}", exc_info=True)
        return None


def save_tokens(access_token: str, refresh_token: str) -> bool:
    """
    Save access token and refresh token to secure storage.
    Access token stored in plain text (short-lived).
    Refresh token encrypted using DPAPI (Windows).
    
    Args:
        access_token: Access token (plain text)
        refresh_token: Refresh token (will be encrypted)
    
    Returns:
        bool: True if saved successfully, False otherwise
    """
    try:
        token_file = get_token_file_path()
        
        # Encrypt refresh token
        encrypted_refresh = encrypt_refresh_token(refresh_token)
        
        # Store both tokens
        tokens_data = {
            "access_token": access_token,
            "refresh_token": encrypted_refresh,
            "encrypted": DPAPI_AVAILABLE  # Flag to indicate encryption
        }
        
        with open(token_file, 'w') as f:
            json.dump(tokens_data, f)
        
        logger.info("Tokens saved to secure storage")
        return True
        
    except Exception as e:
        logger.error(f"Error saving tokens: {e}", exc_info=True)
        return False


def load_tokens() -> Tuple[Optional[str], Optional[str]]:
    """
    Load access token and refresh token from secure storage.
    
    Returns:
        tuple: (access_token, refresh_token) or (None, None) if not found/invalid
    """
    try:
        token_file = get_token_file_path()
        
        if not os.path.exists(token_file):
            return (None, None)
        
        with open(token_file, 'r') as f:
            tokens_data = json.load(f)
        
        access_token = tokens_data.get("access_token")
        encrypted_refresh = tokens_data.get("refresh_token")
        is_encrypted = tokens_data.get("encrypted", False)
        
        # Decrypt refresh token if encrypted
        if is_encrypted and encrypted_refresh:
            refresh_token = decrypt_refresh_token(encrypted_refresh)
        else:
            refresh_token = encrypted_refresh  # Plain text (legacy or non-Windows)
        
        return (access_token, refresh_token)
        
    except Exception as e:
        logger.error(f"Error loading tokens: {e}", exc_info=True)
        return (None, None)


def clear_tokens() -> bool:
    """
    Clear stored tokens from secure storage.
    
    Returns:
        bool: True if cleared successfully, False otherwise
    """
    try:
        token_file = get_token_file_path()
        if os.path.exists(token_file):
            os.remove(token_file)
        logger.info("Tokens cleared from storage")
        return True
    except Exception as e:
        logger.error(f"Error clearing tokens: {e}", exc_info=True)
        return False

