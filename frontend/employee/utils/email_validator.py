# ======================================================
# frontend/employee/utils/email_validator.py
# Email Validation Utility
# ======================================================

import re
from typing import Tuple, Optional

# RFC 5322 compliant email regex (simplified but effective)
# This regex pattern matches most valid email addresses
EMAIL_PATTERN = re.compile(
    r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
)


def validate_email(email: str) -> Tuple[bool, Optional[str]]:
    """
    Validate email address format.
    
    Args:
        email: Email address to validate (will be stripped)
    
    Returns:
        Tuple[bool, Optional[str]]: (is_valid, error_message)
        - is_valid: True if email is valid, False otherwise
        - error_message: Error message if invalid, None if valid
    """
    if not email:
        return False, "Email address is required."
    
    # Strip whitespace
    email = email.strip()
    
    if not email:
        return False, "Email address cannot be empty."
    
    # Check length (reasonable limits)
    if len(email) > 254:  # RFC 5321 limit
        return False, "Email address is too long (maximum 254 characters)."
    
    if len(email) < 3:  # Minimum: a@b.c
        return False, "Email address is too short."
    
    # Check for basic format
    if '@' not in email:
        return False, "Email address must contain '@' symbol."
    
    if email.count('@') > 1:
        return False, "Email address cannot contain multiple '@' symbols."
    
    # Split into local and domain parts
    parts = email.split('@')
    if len(parts) != 2:
        return False, "Invalid email format."
    
    local_part, domain_part = parts
    
    # Validate local part
    if not local_part:
        return False, "Email address must have a local part (before @)."
    
    if len(local_part) > 64:  # RFC 5321 limit
        return False, "Email local part is too long (maximum 64 characters)."
    
    # Validate domain part
    if not domain_part:
        return False, "Email address must have a domain part (after @)."
    
    if '.' not in domain_part:
        return False, "Email domain must contain at least one dot (e.g., example.com)."
    
    # Check for consecutive dots
    if '..' in email:
        return False, "Email address cannot contain consecutive dots."
    
    # Check for leading/trailing dots
    if local_part.startswith('.') or local_part.endswith('.'):
        return False, "Email local part cannot start or end with a dot."
    
    if domain_part.startswith('.') or domain_part.endswith('.'):
        return False, "Email domain cannot start or end with a dot."
    
    # Use regex pattern for final validation
    if not EMAIL_PATTERN.match(email):
        return False, "Invalid email format. Please enter a valid email address."
    
    # Additional security checks
    # Prevent common injection patterns
    dangerous_chars = ['<', '>', '"', "'", '\\', '/', ';', ':', ',', ' ']
    for char in dangerous_chars:
        if char in email:
            return False, f"Email address cannot contain '{char}' character."
    
    return True, None


def sanitize_email(email: str) -> str:
    """
    Sanitize email address by stripping whitespace and converting to lowercase.
    
    Args:
        email: Email address to sanitize
    
    Returns:
        str: Sanitized email address
    """
    if not email:
        return ""
    
    # Strip whitespace and convert to lowercase
    return email.strip().lower()



