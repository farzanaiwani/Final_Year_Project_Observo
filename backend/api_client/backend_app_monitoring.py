# backend/api_client/backend_app_monitoring.py
import os
import httpx
from typing import List, Dict, Optional
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class BackendAppMonitoring(BaseClient):
    """Handles communication with FastAPI /apps and /apps/excluded endpoints."""


    @classmethod
    def fetch_apps(cls,
                         category: Optional[str] = None,
                         blur_enabled: Optional[str] = None,
                         search: Optional[str] = None) -> List[Dict]:
        """GET /apps — Fetch monitored applications."""
        params = {}
        if category:
            params["category"] = category
        if blur_enabled:
            params["blur_enabled"] = blur_enabled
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
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(f"{base}/employee/applications/", params=params, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error fetching apps: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Apps] HTTP error fetching apps: {e}")
                    return []

    @classmethod
    def create_app(cls, payload: Dict) -> Dict:
        """POST /apps — Add a new monitored application."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(f"{base}/applications/create", json=payload, headers=headers, timeout=10)
                    if r.status_code == 400:
                        return {"status": "duplicate", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error creating app: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    def update_app(cls, payload: Dict) -> Dict:
        """PUT /apps — Update an existing monitored application."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.put(f"{base}/applications/update", json=payload, headers=headers, timeout=10)
                    if r.status_code in (404, 400):
                        return {"status": "error", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error updating app: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    def delete_app(cls, hash_id: str) -> Dict:
        """DELETE /apps/{hash_id} — Remove a monitored app."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.delete(f"{base}/applications/delete/{hash_id}", headers=headers, timeout=10)
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error deleting app {hash_id}: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 🚫 Excluded Applications
    # ---------------------------
    @classmethod
    def fetch_excluded(cls) -> List[Dict]:
        """GET /apps/excluded — Fetch excluded applications."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(f"{base}/applications/excluded/get", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error fetching excluded apps: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Apps] HTTP error fetching excluded apps: {e}")
                    return []

    @classmethod
    def create_excluded(cls, payload: Dict) -> Dict:
        """POST /apps/excluded — Add a new excluded app."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(f"{base}/applications/excluded/create", json=payload, headers=headers, timeout=10)
                    if r.status_code == 400:
                        return {"status": "duplicate", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error creating excluded app: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    def delete_excluded(cls, hash_id: str) -> Dict:
        """DELETE /apps/excluded/{hash_id} — Remove excluded app."""
        headers = cls.auth_header()
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.delete(f"{base}/applications/excluded/delete/{hash_id}", headers=headers, timeout=10)
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error deleting excluded app {hash_id}: {e}")
                    return {"status": "error", "message": str(e)}

        print("[Apps] Connection error deleting excluded app: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    # ---------------------------
    # 👤 Employee-side: Fetch excluded apps
    # ---------------------------
    @classmethod
    def fetch_excluded_employee(cls) -> List[Dict]:
        """GET /employee/monitoring-config/excluded/apps — Fetch excluded apps (employee endpoint)."""
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return []
        
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)
        
        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(
                        f"{base}/employee/applications/excluded/",
                        headers=headers,
                        timeout=10
                    )
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Apps] Connection error fetching excluded apps (employee): {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Apps] HTTP error fetching excluded apps (employee): {e}")
                    return []
        
        print("[Apps] Connection error fetching excluded apps (employee): All connection attempts failed")
        return []