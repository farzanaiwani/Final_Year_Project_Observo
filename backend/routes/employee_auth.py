# ================================================================
# backend/routes/employee_auth.py
# Employee Authentication Routes
# ================================================================

from fastapi import APIRouter, HTTPException, Depends, status, Request, Security
from backend.schema import (
    EmployeeLoginRequest,
    EmployeeLoginResponse,
    SilentLoginRequest,
    PasswordChangeRequest,
    EmployeeProfileResponse,
    RefreshTokenRequest,
)
from backend.security.jwt_utils import (
    create_access_token,
    create_refresh_token,
    decode_and_validate_refresh_token
)
from backend.security.password_utils import pwd_context
from backend.dependencies.auth_dependency import get_current_employee
from backend.db_handler.employee_auth import EmployeeAuthHandler
from backend.db_handler.employee_silent_login import EmployeeSilentLoginHandler
from backend.db_handler.employee_password import EmployeePasswordHandler
from backend.db_handler.employee_refresh_tokens import EmployeeRefreshTokenHandler
from backend.security.rate_limiter import (
    check_rate_limit,
    record_failed_attempt,
    clear_successful_login
)
from datetime import datetime, timedelta, timezone
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/auth", tags=["Employee Authentication"])


# ================================================================
# 1️⃣ EMPLOYEE LOGIN (Manual Login)
# ================================================================
@router.post("/login", status_code=status.HTTP_200_OK, response_model=EmployeeLoginResponse)
async def login_employee(data: EmployeeLoginRequest, request: Request):
    """
    Authenticate employee with email and password.
    Returns JWT token and password change requirement flag.
    """
    db = request.app.state.db_handler
    clean_email = data.email.strip().lower()
    
    # CRITICAL: Truncate password FIRST to prevent passlib initialization errors
    # Then validate (validation will catch if it was too long)
    from backend.security.password_utils import safe_truncate_password, validate_password_length
    raw_password = data.password.strip()
    clean_password = safe_truncate_password(raw_password)  # Truncate first
    clean_password = validate_password_length(clean_password, "Password")  # Then validate

    # Check rate limiting before authentication
    allowed, rate_limit_message, retry_after = check_rate_limit(clean_email)
    if not allowed:
        # Record failed attempt for rate limiting
        record_failed_attempt(clean_email)
        logger.warning(f"[Employee Auth] Rate limit exceeded for: {clean_email}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=rate_limit_message,
            headers={"Retry-After": str(retry_after)} if retry_after else {}
        )

    # Initialize employee auth handler
    auth_handler = EmployeeAuthHandler(db.db)
    
    # Authenticate employee
    employee = await auth_handler.authenticate_employee(clean_email, clean_password)
    if not employee:
        # Record failed attempt for rate limiting
        record_failed_attempt(clean_email)
        logger.warning(f"[Employee Auth] Failed login attempt for: {clean_email}")
        
        # Check remaining attempts and provide feedback
        from backend.security.rate_limiter import get_remaining_attempts
        remaining = get_remaining_attempts(clean_email)
        
        error_detail = "Invalid email or password, or account is disabled."
        if remaining < 5:
            error_detail += f" {remaining} attempt(s) remaining before account lockout."
        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_detail
        )
    
    # Clear rate limit data on successful login
    clear_successful_login(clean_email)

    # Create JWT tokens
    token_data = {
        "profile_id": employee["profile_id"],
        "user_id": employee["user_id"],
        "email": employee["email"],
        "role": "employee"
    }
    access_token = create_access_token(token_data, expires_minutes=15)
    refresh_token = create_refresh_token(token_data, expires_days=7)
    
    # Store refresh token hash in database
    refresh_handler = EmployeeRefreshTokenHandler(db.db)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    store_result = await refresh_handler.store_refresh_token(
        employee["profile_id"],
        refresh_token,
        expires_at
    )
    
    if store_result.get("status") != "success":
        logger.error(f"Failed to store refresh token for employee_id: {employee['profile_id']}")
        # Continue anyway - token is still valid, just not stored

    logger.info(f"[Employee Auth] Successful login for: {clean_email} (user_id: {employee['user_id']})")

    return EmployeeLoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        requires_password_change=employee["requires_password_change"]
    )


# ================================================================
# 2️⃣ SILENT LOGIN (Automatic Login)
# ================================================================
@router.post("/silent-login", status_code=status.HTTP_200_OK, response_model=EmployeeLoginResponse)
async def silent_login_employee(data: SilentLoginRequest, request: Request):
    """
    Authenticate employee automatically using device_name and/or email.
    Does NOT require password.
    """
    db = request.app.state.db_handler
    device_name = data.device_name.strip() if data.device_name else None
    email = data.email.strip() if data.email else None

    if not device_name and not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either device_name or email must be provided."
        )

    # Initialize silent login handler
    silent_handler = EmployeeSilentLoginHandler(db.db)
    
    # Find employee by device and/or email
    employee = await silent_handler.find_employee_by_device(device_name, email)
    if not employee:
        logger.warning(f"[Employee Auth] Silent login failed - no match: device={device_name}, email={email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No matching employee found or account is disabled."
        )

    # Create JWT tokens
    token_data = {
        "profile_id": employee["profile_id"],
        "user_id": employee["user_id"],
        "email": employee["email"],
        "role": "employee"
    }
    access_token = create_access_token(token_data, expires_minutes=15)
    refresh_token = create_refresh_token(token_data, expires_days=7)
    
    # Store refresh token hash in database
    refresh_handler = EmployeeRefreshTokenHandler(db.db)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    store_result = await refresh_handler.store_refresh_token(
        employee["profile_id"],
        refresh_token,
        expires_at
    )
    
    if store_result.get("status") != "success":
        logger.error(f"Failed to store refresh token for employee_id: {employee['profile_id']}")
        # Continue anyway - token is still valid, just not stored

    logger.info(f"[Employee Auth] Successful silent login for: {employee['email']} (user_id: {employee['user_id']})")

    return EmployeeLoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        requires_password_change=employee["requires_password_change"]
    )

# ===========================================
# GET /employee/auth/profile
# ===========================================
@router.get("/profile", response_model=EmployeeProfileResponse)
async def get_employee_profile(
    request: Request,
    current_employee: dict = Depends(get_current_employee),
):
    """
    Returns authenticated employee's profile information.
    Safe fields only (no password hash).
    """
    db = request.app.state.db_handler
    profile_id = current_employee.get("profile_id")

    if not profile_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token payload: profile_id missing"
        )

    try:
        profile = await db.get_employee_profile_by_id(profile_id)
    except Exception as e:
        logger.error(f"[Employee Auth] Error fetching employee profile: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch employee profile"
        )

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee profile not found"
        )

    return profile

# ================================================================
# 3️⃣ CHANGE PASSWORD
# ================================================================
@router.post("/change-password", status_code=status.HTTP_200_OK)
async def change_password(
    data: PasswordChangeRequest,
    request: Request,
    current_employee: dict = Depends(get_current_employee)
):
    """
    Change employee password.
    Requires valid JWT token from login/silent-login.
    """
    db = request.app.state.db_handler
    profile_id = current_employee["profile_id"]
    
    # CRITICAL: Truncate passwords FIRST to prevent passlib initialization errors
    # Then validate (validation will catch if they were too long)
    from backend.security.password_utils import safe_truncate_password, validate_password_length
    old_password = safe_truncate_password(data.old_password.strip())  # Truncate first
    old_password = validate_password_length(old_password, "Old password")  # Then validate
    new_password = safe_truncate_password(data.new_password.strip())  # Truncate first
    new_password = validate_password_length(new_password, "New password")  # Then validate

    # Initialize handlers
    auth_handler = EmployeeAuthHandler(db.db)
    password_handler = EmployeePasswordHandler(db.db)

    # Fetch current employee record
    employee = await auth_handler.get_employee_by_email(current_employee["email"])
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found."
        )

    # Verify old password
    if not employee.get("password_hash"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No password set. Please contact administrator."
        )

    stored_hash = employee["password_hash"].strip()
    
    # CRITICAL: Truncate password to 72 bytes before verification (bcrypt limit)
    # Safety check to prevent bcrypt errors
    from backend.security.password_utils import safe_truncate_password
    old_password = safe_truncate_password(old_password)
    
    is_valid = pwd_context.verify(old_password, stored_hash)
    if not is_valid:
        logger.warning(f"[Employee Auth] Password change failed - invalid old password for profile_id: {profile_id}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid old password."
        )

    # Hash new password
    new_password_hash = pwd_context.hash(new_password)

    # Update password and mark as changed
    update_result = await password_handler.update_employee_password(profile_id, new_password_hash)
    if update_result.get("status") != "success":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update password."
        )

    mark_result = await password_handler.mark_password_changed(profile_id)
    if mark_result.get("status") != "success":
        logger.warning(f"[Employee Auth] Failed to mark password changed for profile_id: {profile_id}")

    logger.info(f"[Employee Auth] Password changed successfully for profile_id: {profile_id}")

    return {
        "status": "success",
        "message": "Password changed successfully."
    }


# ================================================================
# 4️⃣ REFRESH TOKEN
# ================================================================
@router.post("/refresh-token", status_code=status.HTTP_200_OK, response_model=EmployeeLoginResponse)
async def refresh_token(
    data: RefreshTokenRequest,
    request: Request
):
    """
    Refresh access token using refresh token.
    Implements token rotation: revokes old refresh token and issues new pair.
    """
    db = request.app.state.db_handler
    refresh_token_str = data.refresh_token.strip()
    
    if not refresh_token_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refresh token is required."
        )
    
    # Validate refresh token (signature, expiration, type)
    try:
        decoded = decode_and_validate_refresh_token(refresh_token_str)
    except HTTPException:
        raise  # Re-raise HTTP exceptions from validation
    
    # Extract employee info from token
    profile_id = decoded.get("profile_id")
    email = decoded.get("email")
    role = decoded.get("role")
    
    if role != "employee":
        logger.warning(f"[Employee Auth] Invalid role in refresh token: {role}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token role."
        )
    
    if not profile_id or not email:
        logger.warning("[Employee Auth] Missing profile_id or email in refresh token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload."
        )
    
    # Verify employee exists and is enabled
    auth_handler = EmployeeAuthHandler(db.db)
    employee = await auth_handler.get_employee_by_email(email)
    
    if not employee:
        logger.warning(f"[Employee Auth] Employee not found during refresh: {email}")
        # Revoke all tokens for security
        refresh_handler = EmployeeRefreshTokenHandler(db.db)
        await refresh_handler.revoke_all_refresh_tokens(profile_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Employee not found or account disabled."
        )
    
    if not employee.get("login_enabled", False):
        logger.warning(f"[Employee Auth] Account disabled during refresh: {email}")
        # Revoke all tokens
        refresh_handler = EmployeeRefreshTokenHandler(db.db)
        await refresh_handler.revoke_all_refresh_tokens(profile_id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled."
        )
    
    if employee["profile_id"] != profile_id:
        logger.warning(f"[Employee Auth] Profile ID mismatch during refresh: {email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token profile mismatch."
        )
    
    # Check refresh token in database
    refresh_handler = EmployeeRefreshTokenHandler(db.db)
    token_row = await refresh_handler.get_refresh_token_row(refresh_token_str)
    
    if not token_row:
        logger.warning(f"[Employee Auth] Refresh token not found in database: {email}")
        await refresh_handler.revoke_all_refresh_tokens(profile_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token."
        )
    
    # Check if token is revoked
    if token_row.get("revoked", False):
        logger.warning(f"[Employee Auth] Refresh token revoked: {email}")
        await refresh_handler.revoke_all_refresh_tokens(profile_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked."
        )
    
    # Check if token is expired (double-check)
    expires_at = token_row.get("expires_at")
    if expires_at and expires_at < datetime.now(timezone.utc):
        logger.warning(f"[Employee Auth] Refresh token expired in DB: {email}")
        await refresh_handler.revoke_refresh_token(refresh_token_str)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired."
        )
    
    # Token rotation: revoke old token and create new pair
    # Create new tokens
    token_data = {
        "profile_id": employee["profile_id"],
        "user_id": employee["user_id"],
        "email": employee["email"],
        "role": "employee"
    }
    new_access_token = create_access_token(token_data, expires_minutes=15)
    new_refresh_token = create_refresh_token(token_data, expires_days=7)
    
    # Hash new refresh token for storage
    import hashlib
    new_token_hash = hashlib.sha256(new_refresh_token.encode('utf-8')).hexdigest()
    
    # Revoke old refresh token (mark as replaced)
    await refresh_handler.revoke_refresh_token(refresh_token_str, replaced_by_hash=new_token_hash)
    
    # Store new refresh token
    new_expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    store_result = await refresh_handler.store_refresh_token(
        employee["profile_id"],
        new_refresh_token,
        new_expires_at
    )
    
    if store_result.get("status") != "success":
        logger.error(f"Failed to store new refresh token for employee_id: {employee['profile_id']}")
        # Continue anyway - tokens are valid
    
    # Update last_used_at for old token (before revoking)
    await refresh_handler.update_last_used(refresh_token_str)
    
    logger.info(f"[Employee Auth] Token refreshed successfully for: {email} (user_id: {employee['user_id']})")
    
    return EmployeeLoginResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        requires_password_change=employee["requires_password_change"]
    )

