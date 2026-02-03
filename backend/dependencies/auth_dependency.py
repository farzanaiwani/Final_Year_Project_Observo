# ==========================================================
# backend/dependencies/auth_dependency.py
# ==========================================================
from fastapi import Depends, HTTPException, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError
from backend.security.jwt_utils import verify_token

# Extract tokens from Authorization: Bearer <token>
security = HTTPBearer()


# ==========================================================
# 1️⃣ ADMIN AUTH DEPENDENCY
# ==========================================================
def get_current_admin(credentials: HTTPAuthorizationCredentials = Security(security)):
    """
    Validates the JWT token for admin users.
    Used for all admin-protected routes.
    """
    try:
        token = credentials.credentials
        payload = verify_token(token)
        role = payload.get("role")
        if role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: admin token required."
            )
        return payload

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ==========================================================
# 2️⃣ USER AUTH DEPENDENCY (for Endpoint Clients - Employee)
# ==========================================================
def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)):
    """
    Validates the JWT token for endpoint (employee) users.
    Used for user-side routes such as false-positive reporting.
    NOTE: Changed to check role="employee" instead of role="user"
    """
    try:
        token = credentials.credentials
        payload = verify_token(token)
        role = payload.get("role")
        if role != "employee":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: employee token required."
            )
        return payload

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ==========================================================
# 3️⃣ EMPLOYEE AUTH DEPENDENCY (for Employee Login)
# ==========================================================
def get_current_employee(credentials: HTTPAuthorizationCredentials = Security(security)):
    """
    Validates the JWT token for employee users.
    Used for employee-side routes such as password change.
    """
    try:
        token = credentials.credentials
        payload = verify_token(token)
        role = payload.get("role")
        if role != "employee":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: employee token required."
            )
        return payload

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


