# ==========================================================
# backend/security/jwt_utils.py
# ==========================================================
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from fastapi import HTTPException, status
from backend.config import JWT_SECRET, JWT_ALGORITHM

# Access token: short-lived (15 minutes default)
ACCESS_TOKEN_EXPIRE_MINUTES = 15
# Refresh token: long-lived (7 days default)
REFRESH_TOKEN_EXPIRE_DAYS = 7

def create_access_token(data: dict, expires_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES):
    """
    Create a signed JWT access token with short expiration.
    
    Args:
        data: Token payload (profile_id, user_id, email, role)
        expires_minutes: Expiration time in minutes (default: 15)
    
    Returns:
        str: JWT access token
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access"  # Token type claim
    })

    token = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return token

def create_refresh_token(data: dict, expires_days: int = REFRESH_TOKEN_EXPIRE_DAYS):
    """
    Create a signed JWT refresh token with long expiration.
    
    Args:
        data: Token payload (profile_id, user_id, email, role)
        expires_days: Expiration time in days (default: 7)
    
    Returns:
        str: JWT refresh token
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=expires_days)
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "refresh"  # Token type claim
    })

    token = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return token

def decode_and_validate_refresh_token(token: str):
    """
    Decode and validate refresh token.
    Verifies signature, expiration, and type claim.
    
    Args:
        token: JWT refresh token string
    
    Returns:
        dict: Decoded token payload
    
    Raises:
        HTTPException: If token is invalid, expired, or wrong type
    """
    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        
        # Verify token type is "refresh"
        if decoded.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type. Expected refresh token.",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        return decoded

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
            headers={"WWW-Authenticate": "Bearer"}
        )


def verify_token(token: str):
    """
    Verify and decode JWT token. Raises HTTPException if invalid or expired.
    """
    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return decoded

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token.",
            headers={"WWW-Authenticate": "Bearer"}
        )


def decode_token_without_verification(token: str):
    """
    Decode JWT token without verifying signature or expiration.
    Used for token refresh where we accept expired tokens.
    
    Returns:
        dict: Decoded token payload, or None if invalid
    """
    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM], options={"verify_signature": False, "verify_exp": False})
        return decoded
    except JWTError:
        return None