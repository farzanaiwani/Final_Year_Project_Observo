import sys, os, asyncio
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from backend.api_client.backend_admin_auth import BackendAuthAdmin

async def test_login():
    print("=== DEBUG LOGIN TEST ===")

    client = BackendAuthAdmin()

    try:
        print("Trying to login: admin@example.com / stringst")
        result = await client.login_admin("admin@example.com", "stringst")
        print("RESULT:", result)
    except Exception as e:
        print("EXCEPTION:", e)

asyncio.run(test_login())
