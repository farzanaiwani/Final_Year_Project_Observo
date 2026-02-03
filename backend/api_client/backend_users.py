import os
import httpx
from backend.api_client.base_client import BaseClient

# Use environment variable for flexibility (localhost by default)
BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8001")

class BackendUserMonitoring(BaseClient):
    """Handles communication with FastAPI /users routes using async httpx."""

    @classmethod
    async def fetch_all_users(cls, department=None, monitoring_status=None, search=None):
        """GET /users — Fetch all users, optionally filtered."""
        params = {}
        if department and department.lower() != "all":
            params["department"] = department
        if monitoring_status and monitoring_status.lower() != "all":
            params["monitoring_status"] = monitoring_status
        if search:
            params["search"] = search

        headers = cls.auth_header()

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(f"{base}/users/", params=params, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Users] Connection error fetching users: {e}")
                    return {"results": []}
                except httpx.HTTPStatusError as e:
                    print(f"[Users] HTTP error fetching users: {e}")
                    return {"results": []}

        print("[Users] Connection error fetching users: All connection attempts failed")
        return {"results": []}

    @classmethod
    async def create_user(cls, payload: dict):
        """POST /users — Create a new user."""
        headers = cls.auth_header()

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.post(f"{base}/users/", json=payload, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Users] Connection error creating user: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[Users] HTTP error creating user: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    async def delete_user(cls, user_id: str):
        """DELETE /users/{user_id} — Delete a user by ID."""
        headers = cls.auth_header()

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.delete(f"{base}/users/{user_id}", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Users] Connection error deleting user {user_id}: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[Users] HTTP error deleting user {user_id}: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    async def bulk_import_users(cls, file_path: str):
        """POST /users/bulk-import — Bulk import users from Excel."""
        headers = cls.auth_header()

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        # Read file content once for reuse across retries
        try:
            with open(file_path, "rb") as f:
                file_bytes = f.read()
        except Exception as e:
            print(f"[Users] Error reading bulk import file: {e}")
            return {"status": "error", "message": str(e)}

        filename = os.path.basename(file_path)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    files = {"file": (filename, file_bytes, content_type)}
                    r = await client.post(f"{base}/users/bulk-import", files=files, headers=headers, timeout=30)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Users] Connection error during bulk import: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[Users] HTTP error during bulk import: {e}")
                    return {"status": "error", "message": str(e)}

        print("[Users] Connection error during bulk import: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}
