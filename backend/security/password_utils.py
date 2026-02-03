# backend/security/password_utils.py
# CRITICAL: Import bcrypt FIRST and monkey-patch BEFORE importing passlib
# This ensures the patch is applied before passlib initializes bcrypt
import bcrypt

# CRITICAL FIX: Monkey-patch bcrypt.hashpw to automatically truncate passwords > 72 bytes
# This prevents passlib's internal initialization from failing when it uses test passwords > 72 bytes
_original_hashpw = bcrypt.hashpw

def _safe_hashpw(password: bytes, salt: bytes) -> bytes:
    """Wrapper that truncates password to 72 bytes before hashing."""
    if len(password) > 72:
        password = password[:72]
    return _original_hashpw(password, salt)

# Apply monkey-patch IMMEDIATELY
bcrypt.hashpw = _safe_hashpw

# NOW import passlib - it will use our patched bcrypt.hashpw
from passlib.context import CryptContext
from fastapi import HTTPException, status

# ✅ Single shared password hashing configuration
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
)

# Bcrypt password length limit (bytes)
BCRYPT_MAX_PASSWORD_BYTES = 72


def validate_password_length(password: str, field_name: str = "Password", truncate: bool = False) -> str:
    """
    Validate and normalize password length for bcrypt compatibility.
    
    Bcrypt only uses the first 72 bytes of a password. Passwords longer than
    72 bytes will cause a ValueError. This function validates and trims the
    password to prevent errors.
    
    Args:
        password: Password string to validate
        field_name: Name of the field for error messages (e.g., "Password", "New password")
        truncate: If True, truncate password to 72 bytes instead of raising error (safety fallback)
    
    Returns:
        str: Trimmed/truncated password
    
    Raises:
        HTTPException: If password exceeds 72 bytes after trimming (unless truncate=True)
    """
    # Trim whitespace (common issue with Swagger/API inputs)
    password = password.strip()
    
    if len(password) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} cannot be empty."
        )
    
    # Check byte length (not character length - UTF-8 encoding matters)
    password_bytes = password.encode("utf-8")
    
    if len(password_bytes) > BCRYPT_MAX_PASSWORD_BYTES:
        if truncate:
            # Safety fallback: truncate to 72 bytes
            # Decode back to string, handling UTF-8 boundaries
            truncated_bytes = password_bytes[:BCRYPT_MAX_PASSWORD_BYTES]
            # Try to decode, but if it fails at boundary, remove last byte until valid
            while True:
                try:
                    password = truncated_bytes.decode("utf-8")
                    break
                except UnicodeDecodeError:
                    truncated_bytes = truncated_bytes[:-1]
            return password
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{field_name} exceeds maximum length of {BCRYPT_MAX_PASSWORD_BYTES} bytes. Please use a shorter password."
            )
    
    return password


def safe_truncate_password(password: str) -> str:
    """
    Safely truncate password to 72 bytes for bcrypt.
    Used as a last-resort safety measure in authentication handlers.
    
    Args:
        password: Password string
    
    Returns:
        str: Password truncated to 72 bytes (UTF-8 safe)
    """
    password_bytes = password.encode("utf-8")
    if len(password_bytes) <= BCRYPT_MAX_PASSWORD_BYTES:
        return password
    
    # Truncate to 72 bytes, handling UTF-8 boundaries
    truncated_bytes = password_bytes[:BCRYPT_MAX_PASSWORD_BYTES]
    while True:
        try:
            return truncated_bytes.decode("utf-8")
        except UnicodeDecodeError:
            truncated_bytes = truncated_bytes[:-1]
