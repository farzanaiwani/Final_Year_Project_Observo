# backend/api_client/backend_settings.py
import os
import httpx
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

class SettingsBackend(BaseClient):
    """Handles communication with FastAPI /settings endpoints."""

    @classmethod
    def fetch_all_settings(cls):
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(f"{base}/settings/", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[SettingsBackend] Connection error fetching settings: {e}")
                    return {}
                except httpx.HTTPStatusError as e:
                    print(f"[SettingsBackend] HTTP error fetching settings: {e}")
                    return {}

        print("[SettingsBackend] Connection error fetching settings: All connection attempts failed")
        return {}

    @classmethod
    def update_bulk_settings(cls, payload: dict):
        """Bulk update when admin clicks 'Save Changes'."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.put(f"{base}/settings/bulk", json=payload, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[SettingsBackend] Connection error updating settings: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[SettingsBackend] HTTP error updating settings: {e}")
                    return {"status": "error", "message": str(e)}

        print("[SettingsBackend] Connection error updating settings: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    def reset_to_defaults(cls):
        """Reset settings to factory defaults."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(f"{base}/settings/reset", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[SettingsBackend] Connection error resetting defaults: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[SettingsBackend] HTTP error resetting defaults: {e}")
                    return {"status": "error", "message": str(e)}

        print("[SettingsBackend] Connection error resetting defaults: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    def fetch_employee_settings(cls):
        """
        Employee-side: Fetch all monitoring settings (read-only).
        Uses /employee/settings/ endpoint which allows employee authentication.
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            print("[SettingsBackend] No authentication token for employee settings")
            return []
        
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(f"{base}/employee/settings/", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[SettingsBackend] Connection error fetching employee settings: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[SettingsBackend] HTTP error fetching employee settings: {e}")
                    return []

        print("[SettingsBackend] Connection error fetching employee settings: All connection attempts failed")
        return []

    @classmethod
    def fetch_settings_employee_sync(cls) -> dict:
        """
        Employee-side: Fetch all monitoring settings (read-only) — SYNC version.
        Uses /employee/settings/ endpoint which allows employee authentication.
        """
        base = BASE_URL
        headers = cls.auth_header()
        with httpx.Client(trust_env=False) as client:
            try:
                r = client.get(
                    f"{base}/employee/settings/",
                    headers=headers,
                    timeout=10,
                )
                r.raise_for_status()
                return r.json()
            except Exception as e:
                print(f"[Settings] Sync fetch employee settings failed: {e}")
                return {}
