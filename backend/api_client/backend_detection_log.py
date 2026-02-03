import os
import httpx
from typing import Optional
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class DetectionLogsBackend(BaseClient):
    """Handles communication with FastAPI /detection-logs endpoints."""

    # ---------------------------
    # GET /detection-logs
    # ---------------------------
    @classmethod
    def fetch_logs(
        cls,
        review_status: str = "New",
        trigger_type: str = None,
        severity: str = None,
        search: str = None,
    ):
        """Fetch detection logs with optional filters."""
        params = {
            "review_status": review_status,
            "trigger_type": trigger_type,
            "severity": severity,
            "search": search,
        }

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
                    r = client.get(f"{base}/detection-logs/", params=params, headers=headers, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Logs] Connection error fetching logs: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[Logs] HTTP error fetching logs: {e}")
                    return []

        print("[Logs] Connection error fetching logs: All connection attempts failed")
        return []

    # ---------------------------
    # PUT /detection-logs/{log_id}/review
    # ---------------------------
    @classmethod
    def mark_reviewed(cls, log_id: int, status: str, notes: str):
        """Mark a detection log as reviewed with notes."""
        headers = cls.auth_header()
        payload = {"review_status": status, "notes": notes}

        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.put(f"{base}/detection-logs/{log_id}/review",
                                         headers=headers, json=payload, timeout=10)
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Logs] Connection error marking reviewed: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[Logs] HTTP error marking reviewed: {e}")
                    return {"status": "error", "message": str(e)}

        print("[Logs] Connection error marking reviewed: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    # ---------------------------
    # PUT /employee/detection-logs/{log_id}/false-positive
    # ---------------------------
    @classmethod
    def mark_as_false_positive_employee(cls, log_id: int, notes: Optional[str] = None):
        """
        Employee marks their own detection log as False Positive.
        
        Args:
            log_id: Detection log ID
            notes: Optional notes
        
        Returns:
            Dict with status and message
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {"status": "error", "message": "No authentication token. Please login first."}
        
        payload = {
            "review_status": "False Positive",
        }
        if notes:
            payload["notes"] = notes
        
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
                        f"{base}/employee/detection-logs/{log_id}/false-positive",
                        headers=headers,
                        json=payload,
                        timeout=10
                    )
                    if r.status_code == 200:
                        return r.json()
                    return {
                        "status": "error",
                        "message": r.json().get("detail", f"HTTP {r.status_code}")
                    }
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Logs] Connection error marking FP: {e}")
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    print(f"[Logs] HTTP error marking FP: {e}")
                    return {
                        "status": "error",
                        "message": e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    }
        
        print("[Logs] Connection error marking FP: All connection attempts failed")
        return {"status": "error", "message": "All connection attempts failed"}

    # ---------------------------
    # GET /detection-logs/export
    # ---------------------------
    @classmethod
    def export_logs(cls):
        """Export logs as CSV content."""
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
                    r = client.get(f"{base}/detection-logs/export", headers=headers, timeout=15)
                    r.raise_for_status()
                    data = r.json()
                    return data.get("csv_content", "")
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[Logs] Connection error exporting logs: {e}")
                    return ""
                except httpx.HTTPStatusError as e:
                    print(f"[Logs] HTTP error exporting logs: {e}")
                    return ""

        print("[Logs] Connection error exporting logs: All connection attempts failed")
        return ""
    
    # ---------------------------
    # POST /employee/detection-logs
    # ---------------------------
    @classmethod
    def create_employee_detection_log(cls, payload: dict):
        """
        Create a detection log for employee (YOLO/OCR detections).
        Returns presigned URLs for uploading images.
        
        Args:
            payload: Dict with:
                - user_id: str
                - device_name: str
                - hash_id: Optional[str]
                - trigger_type: str (enum value)
                - confidence_score: float
        
        Returns:
            Dict with status, log_id, and upload_urls
        """
        import logging
        logger = logging.getLogger(__name__)
        
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            logger.error("[DetectionLogsBackend] No authentication token available")
            return {
                "status": "error",
                "message": "No authentication token. Please login first."
            }
        
        logger.debug(f"[DetectionLogsBackend] Creating detection log with payload: {payload}")
        logger.debug(f"[DetectionLogsBackend] Authorization header present: {bool(headers.get('Authorization'))}")
        
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)
        
        logger.debug(f"[DetectionLogsBackend] Trying URLs: {candidates}")
        
        last_error = None
        for base in candidates:
            logger.debug(f"[DetectionLogsBackend] Attempting connection to: {base}/employee/detection-logs/")
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(
                        f"{base}/employee/detection-logs/",
                        headers=headers,
                        json=payload,
                        timeout=30
                    )
                    logger.debug(f"[DetectionLogsBackend] Response status: {r.status_code}")
                    
                    if r.status_code == 201:
                        response_data = r.json()
                        logger.info(f"[DetectionLogsBackend] Successfully created detection log - log_id: {response_data.get('log_id')}")
                        return response_data
                    else:
                        try:
                            error_detail = r.json().get("detail", f"HTTP {r.status_code}")
                        except:
                            error_detail = f"HTTP {r.status_code} - {r.text[:200]}"
                        
                        logger.warning(f"[DetectionLogsBackend] HTTP error from {base}: {error_detail}")
                        return {
                            "status": "error",
                            "message": error_detail,
                            "status_code": r.status_code
                        }
                except httpx.ConnectError as e:
                    logger.warning(f"[DetectionLogsBackend] Connection error to {base}: {e}")
                    last_error = str(e)
                    continue
                except httpx.TimeoutException as e:
                    logger.warning(f"[DetectionLogsBackend] Timeout connecting to {base}: {e}")
                    last_error = f"Timeout: {str(e)}"
                    continue
                except httpx.RequestError as e:
                    logger.warning(f"[DetectionLogsBackend] Request error to {base}: {e}")
                    last_error = str(e)
                    return {"status": "error", "message": str(e)}
                except httpx.HTTPStatusError as e:
                    try:
                        error_detail = e.response.json().get("detail", f"HTTP {e.response.status_code}")
                    except:
                        error_detail = f"HTTP {e.response.status_code} - {e.response.text[:200]}"
                    
                    logger.error(f"[DetectionLogsBackend] HTTP status error from {base}: {error_detail}")
                    return {
                        "status": "error",
                        "message": error_detail,
                        "status_code": e.response.status_code
                    }
                except Exception as e:
                    logger.error(f"[DetectionLogsBackend] Unexpected error connecting to {base}: {e}", exc_info=True)
                    last_error = str(e)
                    continue
        
        error_message = f"All connection attempts failed. Last error: {last_error}" if last_error else "All connection attempts failed"
        logger.error(f"[DetectionLogsBackend] {error_message}")
        return {"status": "error", "message": error_message}
