
from fastapi import APIRouter, HTTPException, Depends, status, Request
from backend.schema import AdminRegister, AdminLogin
from backend.security.jwt_utils import create_access_token
from backend.security.password_utils import pwd_context
from backend.dependencies.audit_logger import log_admin_action, log_system_audit
from backend.config import ENABLE_AUDIT_LOGGING


router = APIRouter(prefix="/auth", tags=["Admin Authentication"])



@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_admin(data: AdminRegister, request: Request):
    """
    Registers a new admin (for initial system setup or by super admin).
    """
    db = request.app.state.db_handler  # ✅ use global handler

    clean_email = data.email.strip()
    
    # CRITICAL: Truncate password FIRST to prevent passlib initialization errors
    # Then validate (validation will catch if it was too long)
    from backend.security.password_utils import safe_truncate_password, validate_password_length
    raw_password = data.password.strip()
    clean_password = safe_truncate_password(raw_password)  # Truncate first
    clean_password = validate_password_length(clean_password, "Password")  # Then validate
   
    # Check if email already exists
    existing_admin = await db.get_admin_by_email(clean_email)
    if existing_admin:
        raise HTTPException(status_code=400, detail="Admin with this email already exists.")

    # Hash password before saving
    hashed_password = pwd_context.hash(clean_password)
    result = await db.create_admin(data.full_name.strip(), clean_email, hashed_password)
    if result.get("status") != "success":
        raise HTTPException(status_code=500, detail=result.get("message", "Failed to create admin."))

    # Log admin registration
    if ENABLE_AUDIT_LOGGING:
        await log_system_audit(
            db_handler=db,
            action_type="CREATE",
            table_name="admin_accounts",
            record_id_affected=f"Admin registered: {clean_email}",
            admin_user_id=result.get("admin_id")
        )

    return {"status": "success", "message": "Admin registered successfully.", "admin_id": result.get("admin_id")}



# backend/routes/admin_auth.py
from backend.dependencies.audit_logger import log_system_audit

@router.post("/login", status_code=status.HTTP_200_OK)
async def login_admin(data: AdminLogin, request: Request):
    db = request.app.state.db_handler
    clean_email = data.email.strip()
    
    # CRITICAL: Truncate password FIRST to prevent passlib initialization errors
    # Then validate (validation will catch if it was too long)
    from backend.security.password_utils import safe_truncate_password, validate_password_length
    raw_password = data.password.strip()
    clean_password = safe_truncate_password(raw_password)  # Truncate first
    clean_password = validate_password_length(clean_password, "Password")  # Then validate

    admin = await db.authenticate_admin(clean_email, clean_password)
    if not admin:
        if ENABLE_AUDIT_LOGGING:
        # Log failed login attempt
         await log_system_audit(
            db_handler=db,
            action_type="FAILED_LOGIN",
            table_name="admin_accounts",
            record_id_affected=f"Failed login: {clean_email}",
            admin_user_id=None
        )
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    
    if ENABLE_AUDIT_LOGGING:
    # ✅ Log successful login
     await log_system_audit(
        db_handler=db,
        action_type="LOGIN",
        table_name="admin_accounts",
        record_id_affected=f"Login success for {admin['email']}",
        admin_user_id=admin["admin_id"]
    )

    token_data = {
        "admin_id": admin["admin_id"],
        "email": admin["email"],
        "role": "admin"
    }
    access_token = create_access_token(token_data)
    return {
        "status": "success",
        "access_token": access_token,
        "token_type": "bearer"
    }
