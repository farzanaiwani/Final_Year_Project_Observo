import sys, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import pytest
from backend.api_client.backend_admin_auth import BackendAuthAdmin

@pytest.mark.asyncio
async def test_login_debug():
    client = BackendAuthAdmin()
    result = await client.login_admin("admin@example.com", "stringst")
    print("LOGIN RESULT:", result)
    assert result.get("status") == "success"
