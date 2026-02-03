# backend/dependencies/audit_logger.py
import inspect
import logging
from functools import wraps
from fastapi import Request

logger = logging.getLogger(__name__)


def _extract_record_id(result: object) -> str:
    """Best-effort extraction of a record identifier from common result shapes.
    Falls back to a non-null placeholder to satisfy NOT NULL constraint.
    """
    try:
        if isinstance(result, dict):
            # common keys across routes
            for key in ("user_id", "keyword_id", "fp_id", "log_id"):
                if key in result:
                    return str(result[key])
            # nested details key used by some routes
            details = result.get("details")
            if isinstance(details, dict):
                for key in ("user_id", "keyword_id", "fp_id", "log_id"):
                    if key in details:
                        return str(details[key])
    except Exception:
        pass
    return "N/A"


async def log_system_audit(
    db_handler,
    action_type: str,
    table_name: str,
    record_id_affected: str,
    admin_user_id: int | None,
):
    """Compatibility helper used by auth routes to write audit entries.
    Delegates to DBHandler.log_admin_action.
    """
    try:
        await db_handler.log_admin_action(
            admin_id=admin_user_id,
            table_name=table_name,
            action_type=action_type,
            record_id=record_id_affected or f"{table_name}_{action_type}",
        )
    except Exception as e:
        logger.error(f"[AUDIT] Failed to log system audit: {e}")


def log_admin_action(resource_type: str, action: str):
    """Decorator: Logs admin actions after the route completes.

    Critical: preserve the original function signature so FastAPI doesn't
    mistake `args`/`kwargs` for query parameters.
    """

    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request: Request = kwargs.get("request")
            current_admin = kwargs.get("current_admin")

            try:
                result = await func(*args, **kwargs)

                # Attempt to log only when app has db_handler and admin context exists
                if request and hasattr(request.app.state, "db_handler") and current_admin:
                    try:
                        admin_id = (
                            current_admin.get("admin_id")
                            if isinstance(current_admin, dict)
                            else getattr(current_admin, "admin_id", None)
                        )
                        record_id = _extract_record_id(result) or f"{resource_type}_{action}"
                        await request.app.state.db_handler.log_admin_action(
                            admin_id=admin_id,
                            table_name=resource_type,
                            action_type=action,
                            record_id=record_id or f"{resource_type}_{action}",
                        )
                    except Exception as log_error:
                        # Don't break the actual route on logging failure
                        logger.error(f"[AUDIT] Failed to log action: {log_error}")

                return result

            except Exception as e:
                # Optional: log failed attempt with placeholder record id
                if request and hasattr(request.app.state, "db_handler") and current_admin:
                    try:
                        admin_id = (
                            current_admin.get("admin_id")
                            if isinstance(current_admin, dict)
                            else getattr(current_admin, "admin_id", None)
                        )
                        await request.app.state.db_handler.log_admin_action(
                            admin_id=admin_id,
                            table_name=resource_type,
                            action_type=action,
                            record_id=f"ERROR_{resource_type}_{action}",
                        )
                    except Exception as log_error:
                        logger.error(f"[AUDIT] Failed to log failed action: {log_error}")
                # re-raise original error
                raise

        # Preserve the original endpoint signature for FastAPI
        wrapper.__signature__ = inspect.signature(func)
        return wrapper

    return decorator