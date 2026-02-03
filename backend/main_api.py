# backend/main_api.py
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# CRITICAL: Import password_utils FIRST to apply bcrypt monkey-patch
# This must happen before any passlib initialization
from backend.security import password_utils  # noqa: F401

from backend.routes import (
    admin_auth,
    users,
    dashboard,
    settings,
    tickets,
    detection_logs,
    application_monitoring,
    high_risk_user,
    document_monitoring,
    ocr_keyword,
    devices,
    employee_auth,
    employee_dashboard,
    employee_tickets,
    employee_detection_logs,
    employee_monitoring_config,
    employee_settings,
    employee_batch,
    employee_ocr_monitoring,
    employee_app_monitoring,
    employee_doc_monitoring,
)
from backend.db_handler.db_handler import Database, DBHandler
from backend.config import DATABASE_URL

logger = logging.getLogger(__name__)

# ------------------------------------------------------------
# Initialize FastAPI app
# ------------------------------------------------------------
app = FastAPI(title="Endpoint DLP Backend API", version="1.0")

# ------------------------------------------------------------
# Enable CORS (update allowed origins when frontend domain is known)
# ------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ⚠️ Restrict this in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------
# Startup: Initialize DB pool and global DBHandler
# ------------------------------------------------------------
@app.on_event("startup")
async def startup():
    print("🔥 BACKEND STARTED FROM:", __file__)
    logger.info(f"🔥 BACKEND STARTED FROM: {__file__}")
    
    # CRITICAL: Pre-initialize password context to avoid passlib initialization errors
    # This forces passlib to initialize bcrypt backend early with a safe test password
    try:
        from backend.security.password_utils import pwd_context
        # Force initialization by hashing a short test password
        _ = pwd_context.hash("init")
        logger.info("[STARTUP] Password context initialized successfully.")
    except Exception as e:
        logger.warning(f"[STARTUP] Password context initialization warning: {e}")
        # Non-fatal - will initialize on first use
    
    # Dump all registered routes to identify which files are actually active
    from fastapi.routing import APIRoute
    print("\n" + "=" * 60)
    print("=== REGISTERED ROUTES ===")
    print("=" * 60)
    for route in app.routes:
        if isinstance(route, APIRoute):
            endpoint_info = f"{route.endpoint.__module__}.{route.endpoint.__name__}"
            print(f"{list(route.methods)} {route.path} -> {endpoint_info}")
            # Highlight detection-logs route
            if "/detection-logs" in route.path:
                print(f"  ⚠️  THIS IS THE ACTIVE DETECTION LOGS ROUTE!")
                print(f"  ⚠️  File: {route.endpoint.__module__}")
                print(f"  ⚠️  Function: {route.endpoint.__name__}")
    print("=" * 60 + "\n")
    
    app.state.database = Database(DATABASE_URL)
    await app.state.database.connect()
    app.state.db_handler = DBHandler(app.state.database)
    logger.info("[STARTUP] Database pool and handler initialized successfully.")

# ------------------------------------------------------------
# Shutdown: Close DB pool cleanly
# ------------------------------------------------------------
@app.on_event("shutdown")
async def shutdown():
    await app.state.database.close()
    logger.info("[SHUTDOWN] Database pool closed.")

# ------------------------------------------------------------
# Register all route modules
# ------------------------------------------------------------
app.include_router(admin_auth.router)
app.include_router(users.router)
app.include_router(dashboard.router)
app.include_router(settings.router)
app.include_router(tickets.router)
app.include_router(detection_logs.router)
app.include_router(high_risk_user.router)
app.include_router(application_monitoring.router)
app.include_router(application_monitoring.excluded_router)
app.include_router(document_monitoring.router)
app.include_router(document_monitoring.excluded_router)
app.include_router(ocr_keyword.router)
app.include_router(devices.router)
app.include_router(employee_auth.router)
app.include_router(employee_dashboard.router)
app.include_router(employee_tickets.router)
app.include_router(employee_detection_logs.router)
app.include_router(employee_monitoring_config.router)
app.include_router(employee_settings.router)
app.include_router(employee_batch.router)
app.include_router(employee_ocr_monitoring.router)
app.include_router(employee_app_monitoring.router)
app.include_router(employee_doc_monitoring.router)

# ------------------------------------------------------------
# Health check endpoint
# ------------------------------------------------------------
@app.get("/health")
async def health_check():
    return {"status": "ok", "message": "Admin backend running."}

# ------------------------------------------------------------
# Run the FastAPI app (local development mode)
# ------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main_api:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )
    