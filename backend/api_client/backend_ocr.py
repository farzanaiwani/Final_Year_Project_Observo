# backend/api_client/backend_ocr.py
import os
import httpx
from typing import List, Dict, Optional
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class BackendOCRMonitoring(BaseClient):
    """Handles communication with FastAPI /ocr-keywords endpoints."""


    @classmethod
    def fetch_ocr_keywords(
        cls,
        keyword_type: Optional[str] = None,
        search: Optional[str] = None,
        sort_latest: bool = False,
    ) -> List[Dict]:
        params = {}
        if keyword_type:
            params["keyword_type"] = keyword_type
        if search:
            params["search"] = search
        if sort_latest:
            params["sort_latest"] = True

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
                    r = client.get(f"{base}/employee/ocr-keywords/", params=params, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error fetching keywords: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[OCR] HTTP error fetching keywords: {e}")
                    return []

    # ---------------------------
    # 2️⃣ POST /ocr-keywords
    # ---------------------------
    @classmethod
    def create_ocr_keyword(cls, payload: Dict) -> Dict:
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
                    r = client.post(f"{base}/ocr-keywords/", json=payload, headers=headers, timeout=10)
                    if r.status_code == 400:
                        return {"status": "duplicate", "detail": r.json().get("detail")}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error creating keyword: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 3️⃣ DELETE /ocr-keywords/{keyword_id}
    # ---------------------------
    @classmethod
    def delete_ocr_keyword(cls, keyword_id: int) -> Dict:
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
                    r = client.delete(f"{base}/ocr-keywords/{keyword_id}", headers=headers, timeout=10)
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error deleting keyword {keyword_id}: {e}")
                    return {"status": "error", "message": str(e)}

        print("[OCR] Connection error deleting keyword: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    # ---------------------------
    # 4️⃣ POST /ocr-keywords/false-positive/{keyword_id}
    # ---------------------------
    @classmethod
    def transfer_false_positive(
        cls,
        keyword_id: int,
        hash_id: str,
        asset_name: str,
        asset_type: str,
        source: str,
    ) -> Dict:
        headers = cls.auth_header()
        payload = {
            "hash_id": hash_id,
            "asset_name": asset_name,
            "asset_type": asset_type,
            "source": source,
        }

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(
                        f"{base}/employee/ocr-keywords/false-positive/{keyword_id}",
                        json=payload,
                        headers=headers,
                        timeout=10,
                    )
                    if r.status_code == 404:
                        return {"status": "keyword_not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error transferring FP: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 5️⃣ DELETE /ocr-keywords/false-positive/{fp_id}
    # ---------------------------
    @classmethod
    def delete_after_review(cls, fp_id: int) -> Dict:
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
                    r = client.delete(
                        f"{base}/ocr-keywords/false-positive/{fp_id}",
                        headers=headers,
                        timeout=10,
                    )
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error deleting FP {fp_id}: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 6️⃣ DELETE /ocr-keywords/direct/{keyword_id}
    # ---------------------------
    @classmethod
    def delete_keyword_direct(cls, keyword_id: int) -> Dict:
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
                    r = client.delete(
                        f"{base}/ocr-keywords/direct/{keyword_id}",
                        headers=headers,
                        timeout=10,
                    )
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error direct-delete {keyword_id}: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 7️⃣ GET /ocr-keywords/false-positive
    # ---------------------------
    @classmethod
    def fetch_false_positive_keywords(cls) -> List[Dict]:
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
                    r = client.get(f"{base}/ocr-keywords/false-positive", headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error fetching FP keywords: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[OCR] HTTP error fetching FP keywords: {e}")
                    return []

    # ---------------------------
    # 8️⃣ PUT /ocr-keywords/false-positive/{fp_id}/review
    # ---------------------------
    @classmethod
    def mark_fp_as_reviewed(cls, fp_id: int) -> Dict:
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
                    r = client.put(
                        f"{base}/ocr-keywords/false-positive/{fp_id}/review",
                        headers=headers,
                        timeout=10,
                    )
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error marking FP reviewed: {e}")
                    return {"status": "error", "message": str(e)}

    # ---------------------------
    # 9️⃣ PUT /ocr-keywords/reactivate/{keyword_id}
    # ---------------------------
    @classmethod
    def reactivate_keyword(cls, keyword_id: int) -> Dict:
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
                    r = client.put(
                        f"{base}/ocr-keywords/reactivate/{keyword_id}",
                        headers=headers,
                        timeout=10,
                    )
                    if r.status_code == 404:
                        return {"status": "not_found"}
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[OCR] Connection error reactivating keyword {keyword_id}: {e}")
                    return {"status": "error", "message": str(e)}
