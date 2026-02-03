# backend/api_client/backend_docs.py
import os
import httpx
from typing import List, Dict
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class BackendDocMonitoring(BaseClient):
    """Handles communication with FastAPI /documents and /documents/excluded endpoints."""

    # ---------------------------
    # 📂 Monitored Documents
    # ---------------------------
    @classmethod
    def fetch_documents(cls, category=None, blur_enabled=None, search=None):
        """GET /documents — Fetch all monitored documents."""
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
                    r = client.get(f"{base}/employee/documents/", params=params, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error fetching documents: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Docs] HTTP error fetching documents: {e}")
                    return []

    @classmethod
    def create_document(cls, payload: dict):
        """POST /documents — Add a new monitored document."""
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
                    r = client.post(f"{base}/documents/", json=payload, headers=headers, timeout=10)
                    if r.status_code == 400:
                        return {"status": "duplicate", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error creating document: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    def update_document(cls, payload: dict):
        """PUT /documents — Update an existing monitored document."""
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
                    r = client.put(f"{base}/documents/", json=payload, headers=headers, timeout=10)
                    if r.status_code in (404, 400):
                        return {"status": "error", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error updating document: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    def delete_document(cls, hash_id: str):
        """DELETE /documents/{hash_id} — Permanently remove a monitored document."""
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
                    r = client.delete(f"{base}/documents/{hash_id}", headers=headers, timeout=10)
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error deleting document {hash_id}: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 🚫 Excluded Documents
    # ---------------------------
    @classmethod
    def fetch_excluded_documents(cls):
        """GET /documents/excluded — Retrieve all excluded documents."""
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
                    r = client.get(f"{base}/documents/excluded/", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error fetching excluded docs: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Docs] HTTP error fetching excluded docs: {e}")
                    return []

    @classmethod
    def fetch_excluded_documents_employee(cls) -> List[Dict]:
        """GET /employee/monitoring-config/excluded/documents — Fetch excluded documents (employee endpoint)."""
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
                        f"{base}/employee/documents/excluded/",
                        headers=headers,
                        timeout=10
                    )
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error fetching excluded docs (employee): {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Docs] HTTP error fetching excluded docs (employee): {e}")
                    return []
        
        print("[Docs] Connection error fetching excluded docs (employee): All connection attempts failed")
        return []

    @classmethod
    def create_excluded_document(cls, payload: dict):
        """POST /documents/excluded — Add a document to the exclusion list."""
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
                    r = client.post(f"{base}/documents/excluded/", json=payload, headers=headers, timeout=10)
                    if r.status_code == 400:
                        return {"status": "duplicate", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error creating excluded doc: {e}")
                    return {"status": "error", "message": str(e)}

    @classmethod
    def delete_excluded_document(cls, hash_id: str):
        """DELETE /documents/excluded/{hash_id} — Remove a document from exclusion list."""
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
                    r = client.delete(f"{base}/documents/excluded/{hash_id}", headers=headers, timeout=10)
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Docs] Connection error deleting excluded doc {hash_id}: {e}")
                    return {"status": "error", "message": str(e)}

        print("[Docs] Connection error deleting excluded doc: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

