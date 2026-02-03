"""
Debug test to verify backend connectivity before running UI tests
"""
import pytest
import asyncio
from backend.api_client.backend_admin_auth import BackendAuthAdmin


@pytest.mark.asyncio
async def test_backend_is_reachable():
    """Verify backend API is running and reachable"""
    backend = BackendAuthAdmin()
    
    # Try to register test admin (may fail if already exists, that's OK)
    try:
        result = await backend.register_admin(
            full_name="Test Admin",
            email="admin@example.com",
            password="stringst"
        )
        print(f"[OK] Registration result: {result}")
    except Exception as e:
        print(f"[WARN] Registration note: {e}")
    
    # Try to login (this should work)
    try:
        result = await backend.login_admin("admin@example.com", "stringst")
        print(f"[OK] Login result: {result}")
        assert result.get("status") == "success", f"Login failed: {result.get('message')}"
        assert result.get("token") is not None, "No token returned"
        print(f"[OK] Backend is reachable and admin can login")
    except Exception as e:
        pytest.fail(f"[ERROR] Backend connection failed: {e}\n"
                   f"Make sure backend is running: uvicorn main_api:app --reload --port 8001")


if __name__ == "__main__":
    # Allow running this test directly for debugging
    asyncio.run(test_backend_is_reachable())

