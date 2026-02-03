# ======================================================
# frontend/employee/control/evidence_manager.py
# Evidence Manager for Employee Agent
# Handles saving and uploading detection evidence
# ======================================================

# EvidenceManager handles temporary saving, uploading,
# and detection log creation. It receives raw frames from
# MonitoringAgent and returns detection_log_id to the orchestrator.
# It does NOT run YOLO, OCR, or blur logic.

import asyncio
import os
import tempfile
from typing import Optional, Dict
from PyQt5.QtCore import QObject
from PyQt5.QtGui import QImage
from backend.api_client.backend_detection_log import DetectionLogsBackend
from backend.enums import TriggerType
import httpx

# Logging
from frontend.employee.utils.logger import get_logger
from frontend.employee.control.offline_queue import get_offline_queue_manager
from frontend.employee.utils.thread_debug import log_qobject_thread
logger = get_logger(__name__)

# ======================================================
# EVIDENCE MANAGER
# ======================================================

class EvidenceManager(QObject):
    """
    Manages detection evidence: temporary saving, uploading, and detection log creation.
    
    Responsibilities:
    - Create temporary files for webcam frame and screenshot
    - Upload images to backend/S3 using presigned URLs
    - Create detection log entry via backend API
    - Clean up temporary files
    
    EXPLANATION:
    EvidenceManager handles temporary saving, uploading,
    and detection log creation. It receives raw frames from
    MonitoringAgent and returns detection_log_id to the orchestrator.
    It does NOT run YOLO, OCR, or blur logic.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("EvidenceManager.__init__", self)
        
        # Get temp directory (cross-platform)
        self.temp_dir = os.path.join(tempfile.gettempdir(), "Observo")
        self._ensure_temp_dir()
        
        # Initialize offline queue manager
        self.offline_queue = get_offline_queue_manager(parent=self)
        
        # Lock to prevent multiple concurrent detection log creations
        self._detection_log_lock = asyncio.Lock()
        
        logger.info("EvidenceManager initialized")
    
    def _ensure_temp_dir(self):
        """Ensure temp directory exists."""
        try:
            os.makedirs(self.temp_dir, exist_ok=True)
        except Exception as e:
            logger.error(f"Error creating temp dir: {e}", exc_info=True)
            # Fallback to system temp
            self.temp_dir = tempfile.gettempdir()
    
    async def save_detection_event(
        self,
        webcam_frame: Optional[QImage],
        screenshot: QImage,
        asset_metadata: Dict
    ) -> Optional[int]:
        """
        Save detection event: create temp files, upload to backend, create detection log.
        
        Args:
            webcam_frame: QImage - Webcam frame where phone was detected (None for OCR detections)
            screenshot: QImage - Full-screen screenshot
            asset_metadata: Dict containing:
                - hash_id: Optional[str] - Asset hash ID
                - asset_name: Optional[str] - Asset name
                - trigger_type: str - "OCR_KEYWORD" or "MONITORED_APP" or "MONITORED_DOC"
                - confidence_score: float - Detection confidence (0.0-1.0)
                - user_id: str - Employee user_id (from session)
                - device_name: str - Device name (from session)
        
        Returns:
            int: Detection log ID if successful, None otherwise
        """
        logger.critical("[SQL-DEBUG] ========================================")
        logger.critical("[SQL-DEBUG] save_detection_event CALLED")
        logger.critical("[SQL-DEBUG] ========================================")
        logger.critical(f"[SQL-DEBUG] webcam_frame: {'present' if webcam_frame else 'None'}, screenshot: {'present' if screenshot else 'None'}")
        logger.critical(f"[SQL-DEBUG] asset_metadata: {asset_metadata}")
        
        webcam_temp_path = None
        screenshot_temp_path = None
        
        try:
            # 1. Save images directly as JPEG (quality=70)
            # Webcam frame is optional (None for OCR detections)
            if webcam_frame is not None:
                webcam_temp_path = await self._save_image_to_temp(webcam_frame, "webcam")
            screenshot_temp_path = await self._save_image_to_temp(screenshot, "screen")
            
            if not screenshot_temp_path:
                logger.error("Failed to save screenshot to temp file")
                return None
            
            # 2. Create detection log and get presigned upload URLs (with lock to prevent concurrent creations)
            async with self._detection_log_lock:
                log_id, upload_urls = await self._create_detection_log(asset_metadata)
            
            if not log_id or not upload_urls:
                logger.error("Failed to create detection log")
                return None
            
            # 3. Upload JPEG images to presigned URLs (webcam is optional for OCR detections)
            upload_success = await self._upload_images(
                webcam_temp_path,  # May be None for OCR detections
                screenshot_temp_path,
                upload_urls
            )
            
            if not upload_success:
                logger.warning("Failed to upload images - enqueueing for retry")
                # Enqueue failed upload for retry
                self._enqueue_failed_upload(
                    log_id,
                    webcam_temp_path,  # JPEG file
                    screenshot_temp_path,  # JPEG file
                    upload_urls,
                    asset_metadata
                )
                # Don't delete temp files yet - they'll be cleaned up after successful upload
                return log_id
            
            # 4. Clean up temp files after successful upload
            self._cleanup_temp_files(webcam_temp_path, screenshot_temp_path)
            
            # Final success log - this is what the user is looking for
            logger.critical(f"[SQL-CLOUD] Detection successfully logged. LogID: {log_id}")
            logger.info(f"Detection event saved successfully - log_id: {log_id}")
            return log_id
        
        except Exception as e:
            logger.error(f"Error saving detection event: {e}", exc_info=True)
            # Clean up temp files on error
            self._cleanup_temp_files(webcam_temp_path, screenshot_temp_path)
            return None
    
    async def _save_image_to_temp(self, image: QImage, prefix: str) -> Optional[str]:
        """
        Save QImage directly as JPEG (quality=70).
        
        This saves evidence images natively as JPEG (quality=70), eliminating
        unnecessary I/O and conversion steps. All evidence files are saved
        directly as JPEG - no PNG files are ever created.
        
        Args:
            image: QImage to save
            prefix: File prefix (e.g., "webcam", "screen")
        
        Returns:
            str: Path to JPEG temp file, or None if failed
        """
        if image.isNull():
            return None
        
        try:
            # Generate unique temp filename (JPEG format)
            import uuid
            temp_filename = f"{prefix}_{uuid.uuid4()}.jpg"
            temp_path = os.path.join(self.temp_dir, temp_filename)
            
            # Save QImage directly as JPEG (quality=70)
            # QImage.save() supports quality parameter for JPEG format
            # Retry once if save fails
            success = image.save(temp_path, "JPEG", quality=70)
            
            if not success:
                # Retry once
                logger.warning(f"First JPEG save attempt failed for {prefix}, retrying...")
                success = image.save(temp_path, "JPEG", quality=70)
            
            if success and os.path.exists(temp_path):
                # Log only filename (not full path)
                logger.info(f"Saved evidence image: {temp_filename}")
                return temp_path
            else:
                logger.error(f"Failed to save {prefix} image as JPEG after retry")
                return None
        
        except Exception as e:
            logger.error(f"Error saving {prefix} image: {e}", exc_info=True)
            return None
    
    async def _create_detection_log(self, asset_metadata: Dict) -> tuple:
        """
        Create detection log via backend API and get presigned upload URLs.
        
        Args:
            asset_metadata: Dict with detection metadata
        
        Returns:
            tuple: (log_id, upload_urls_dict) or (None, None) if failed
        """
        try:
            # Extract metadata
            hash_id = asset_metadata.get("hash_id")
            trigger_type_str = asset_metadata.get("trigger_type", "MONITORING LIST")
            confidence_score = asset_metadata.get("confidence_score", 0.95)
            user_id = asset_metadata.get("user_id")
            device_name = asset_metadata.get("device_name")
            
            if not user_id or not device_name:
                logger.critical("[SQL-DEBUG] CRITICAL: Missing user_id or device_name in metadata")
                logger.critical(f"[SQL-DEBUG] Metadata received: {asset_metadata}")
                return (None, None)
            
            # Convert trigger type string to enum
            # Map orchestrator trigger types to backend enum
            # Note: "MONITORED_APP" and "MONITORED_DOC" should be normalized to "MONITORING LIST" by orchestrator,
            # but we handle both for backward compatibility
            if trigger_type_str == "OCR_KEYWORD" or trigger_type_str == "OCR":
                trigger_type = TriggerType.ocr
            elif trigger_type_str in ["MONITORED_APP", "MONITORED_DOC", "MONITORING LIST"]:
                trigger_type = TriggerType.monitoring
            else:
                # Default to monitoring
                trigger_type = TriggerType.monitoring
            
            # Prepare detection log payload
            payload = {
                "user_id": user_id,
                "device_name": device_name,
                "hash_id": hash_id,
                "trigger_type": trigger_type.value,
                "confidence_score": confidence_score
            }
            
            logger.critical(f"[SQL-DEBUG] Attempting DB Log: User={user_id}, Device={device_name}, Trigger={trigger_type.value}, Hash={hash_id}")
            logger.critical(f"[SQL-DEBUG] Full payload: {payload}")
            
            # ======================================================
            # TOKEN SYNC & REFRESH: Ensure valid token before API call
            # ======================================================
            # This ensures we always use the latest valid token from the source of truth
            from backend.api_client.base_client import BaseClient
            from backend.api_client.token_manager import TokenManager
            from frontend.employee.control.session_manager import get_session_manager
            
            session = get_session_manager()
            if session.is_logged_in() and session.get_session_token():
                # Update the API client with the latest token from the session
                BaseClient.set_token(session.get_session_token())
                token_preview = session.get_session_token()[:20] + "..." if session.get_session_token() else "None"
                logger.critical(f"[SQL-DEBUG] Token synced from SessionManager: {token_preview}")
            else:
                logger.warning("[SQL-DEBUG] SessionManager reports not logged in or no token available")
            
            # Check if token is set (after sync)
            if not BaseClient.TOKEN:
                logger.critical("[SQL-DEBUG] CRITICAL: No authentication token available after sync - cannot create detection log")
                return (None, None)
            
            # ======================================================
            # CRITICAL: Check token expiration and refresh if needed
            # ======================================================
            # This is the REAL root cause: expired tokens without refresh tokens fail silently
            if TokenManager.is_access_token_expired(BaseClient.TOKEN):
                logger.warning("[SQL-DEBUG] Access token is expired - attempting refresh...")
                
                # Attempt to refresh the token
                refresh_success = await TokenManager.refresh_token_if_needed()
                
                if not refresh_success:
                    logger.critical(
                        "[SQL-DEBUG] CRITICAL: Token expired and refresh failed (no refresh token available). "
                        "Detection log cannot be created. User must re-authenticate."
                    )
                    return (None, None)
                else:
                    logger.critical("[SQL-DEBUG] Token refreshed successfully - proceeding with API call")
                    # Update session manager with new token
                    new_token = BaseClient.TOKEN
                    if new_token:
                        session.session_token = new_token
            
            token_preview = BaseClient.TOKEN[:20] + "..." if BaseClient.TOKEN else "None"
            logger.critical(f"[SQL-DEBUG] Token validated and ready: {token_preview}")
            
            # Call backend API to create detection log
            # This will return presigned URLs for uploading images
            # FIX: Call synchronous method directly instead of run_in_executor
            # Since DetectionLogsBackend.create_employee_detection_log is synchronous
            # and we're in a worker thread (isolated from UI), blocking is safe
            logger.critical("[SQL-DEBUG] Calling backend API directly (synchronous call)...")
            
            try:
                # Direct synchronous call - no executor needed
                # This is safe because:
                # 1. create_employee_detection_log is already synchronous
                # 2. We're in a worker thread, so blocking doesn't freeze UI
                # 3. Avoids "cannot schedule new futures after interpreter shutdown" error
                response = DetectionLogsBackend.create_employee_detection_log(payload)
            except Exception as api_error:
                logger.critical(f"[SQL-DEBUG] CRASH DURING API CALL: {str(api_error)}", exc_info=True)
                return (None, None)
            
            # CRITICAL: If the backend returns a string/error instead of a dict
            if not response:
                logger.critical("[SQL-DEBUG] Backend returned EMPTY response (None)")
                return (None, None)
            
            logger.critical(f"[SQL-DEBUG] Backend Response Type: {type(response)}")
            logger.critical(f"[SQL-DEBUG] Backend Response: {response}")
            
            # Validate response is a dict
            if not isinstance(response, dict):
                logger.critical(f"[SQL-DEBUG] CRITICAL: Invalid response type: {type(response)}, value: {response}")
                return (None, None)
            
            response_status = response.get("status")
            logger.critical(f"[SQL-DEBUG] Response status: {response_status}")
            
            if response_status == "created":
                log_id = response.get("log_id")
                upload_urls = response.get("upload_urls", {})
                
                if log_id and upload_urls:
                    logger.critical(f"[SQL-DEBUG] SUCCESS: Detection log created - log_id: {log_id}")
                    logger.critical(f"[SQL-DEBUG] Upload URLs: webcam={'present' if upload_urls.get('webcam') else 'missing'}, screen={'present' if upload_urls.get('screen') else 'missing'}")
                    return (log_id, upload_urls)
                else:
                    logger.critical(f"[SQL-DEBUG] CRITICAL: Response says 'created' but missing log_id or upload_urls")
                    logger.critical(f"[SQL-DEBUG] log_id: {log_id}, upload_urls: {upload_urls}")
                    return (None, None)
            else:
                # This is where the "months of work" is likely dying
                error_msg = response.get("message", "Unknown error")
                status_code = response.get("status_code", "N/A")
                logger.critical(f"[SQL-DEBUG] DB REJECTED LOG: Status={response_status}, Message={error_msg}, HTTP_Status={status_code}")
                logger.critical(f"[SQL-DEBUG] Full rejected response: {response}")
                return (None, None)
        
        except Exception as e:
            logger.critical(f"[SQL-DEBUG] CRASH DURING API CALL: {str(e)}", exc_info=True)
            return (None, None)
    
    async def _upload_images(
        self,
        webcam_path: Optional[str],
        screenshot_path: str,
        upload_urls: Dict
    ) -> bool:
        """
        Upload images to presigned S3 URLs.
        
        Args:
            webcam_path: Path to webcam temp file (None for OCR detections)
            screenshot_path: Path to screenshot temp file
            upload_urls: Dict with "webcam" and "screen" presigned URLs
        
        Returns:
            bool: True if all available uploads successful, False otherwise
        """
        webcam_url = upload_urls.get("webcam")
        screen_url = upload_urls.get("screen")
        
        if not screen_url:
            logger.error("Missing screenshot upload URL")
            return False
        
        try:
            # Upload webcam image (if available - YOLO detections only)
            webcam_success = True
            if webcam_path and webcam_url:
                webcam_success = await self._upload_file(webcam_path, webcam_url)
            elif webcam_path is None or webcam_url is None:
                # OCR detection - no webcam frame, that's OK
                # Also handle case where backend doesn't provide webcam_url for OCR
                if webcam_path is None:
                    logger.info("[EvidenceManager] OCR detection - skipping webcam upload (no webcam frame)")
                elif webcam_url is None:
                    logger.warning("[EvidenceManager] Backend didn't provide webcam_url - skipping webcam upload")
            
            # Upload screenshot (always required)
            screen_success = await self._upload_file(screenshot_path, screen_url)
            
            return webcam_success and screen_success
        
        except Exception as e:
            logger.error(f"[EvidenceManager] Error uploading images: {e}", exc_info=True)
            return False
    
    async def _upload_file(self, file_path: str, presigned_url: str, max_retries: int = 3) -> bool:
        """
        Upload a file to a presigned S3 URL with retry logic and exponential backoff.
        
        NOTE: This uploads JPEG evidence images (saved directly as JPEG quality=70).
        All evidence images are saved natively as JPEG - no PNG files exist.
        
        Args:
            file_path: Path to JPEG file to upload
            presigned_url: Presigned PUT URL from backend
            max_retries: Maximum number of retry attempts (default: 3)
        
        Returns:
            bool: True if upload successful, False otherwise
        """
        if not os.path.exists(file_path):
            logger.error(f"File not found: {file_path}")
            return False
        
        # All evidence images are JPEG - Content-Type is always image/jpeg
        content_type = "image/jpeg"
        
        def _upload_sync():
            """Synchronous upload function - called directly from worker thread."""
            try:
                # Read file content
                with open(file_path, 'rb') as f:
                    file_content = f.read()
                
                # Upload to presigned URL using sync client
                with httpx.Client(trust_env=False, timeout=30) as client:
                    response = client.put(
                        presigned_url,
                        content=file_content,
                        headers={"Content-Type": content_type}
                    )
                    return response.status_code in [200, 204]
            except httpx.TimeoutException:
                raise
            except httpx.NetworkError:
                raise
            except Exception as e:
                logger.error(f"Unexpected error during sync upload: {e}", exc_info=True)
                return False
        
        for attempt in range(max_retries):
            try:
                # FIX: Call synchronous upload directly instead of run_in_executor
                # Since _upload_sync is already synchronous and we're in a worker thread,
                # blocking is safe and avoids "cannot schedule new futures after interpreter shutdown" error
                success = _upload_sync()
                
                if success:
                    if attempt > 0:
                        logger.info(f"Upload succeeded after {attempt + 1} attempts")
                    return True
                else:
                    logger.warning(f"Upload failed (attempt {attempt + 1}/{max_retries})")
            
            except httpx.TimeoutException as e:
                logger.warning(f"Upload timeout (attempt {attempt + 1}/{max_retries}): {e}")
            except httpx.NetworkError as e:
                logger.warning(f"Network error during upload (attempt {attempt + 1}/{max_retries}): {e}")
            except Exception as e:
                logger.error(f"Unexpected error during upload (attempt {attempt + 1}/{max_retries}): {e}", exc_info=True)
            
            # Exponential backoff: wait 2^attempt seconds before retry
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt
                logger.debug(f"Retrying upload in {wait_time} seconds...")
                await asyncio.sleep(wait_time)
        
        logger.error(f"Upload failed after {max_retries} attempts: {file_path}")
        return False
    
    def _enqueue_failed_upload(
        self,
        log_id: int,
        webcam_path: Optional[str],
        screenshot_path: str,
        upload_urls: Dict,
        metadata: Dict
    ):
        """
        Enqueue a failed upload to the offline queue.
        
        Args:
            log_id: Detection log ID
            webcam_path: Path to webcam temp file (None for OCR)
            screenshot_path: Path to screenshot temp file
            upload_urls: Dict with presigned URLs
            metadata: Detection metadata
        """
        try:
            self.offline_queue.enqueue_failed_upload(
                log_id=log_id,
                webcam_path=webcam_path,
                screenshot_path=screenshot_path,
                webcam_url=upload_urls.get("webcam"),
                screen_url=upload_urls.get("screen"),
                metadata=metadata
            )
            logger.info(f"Failed upload enqueued for retry - log_id: {log_id}")
        except Exception as e:
            logger.error(f"Error enqueueing failed upload: {e}", exc_info=True)
    
    async def retry_pending_uploads(self, max_items: int = 10) -> int:
        """
        Retry pending uploads from the offline queue.
        
        Args:
            max_items: Maximum number of items to retry in this batch
        
        Returns:
            int: Number of items successfully uploaded
        """
        pending_items = self.offline_queue.get_pending_items(limit=max_items)
        if not pending_items:
            return 0
        
        success_count = 0
        
        for item in pending_items:
            queue_id = item["id"]
            log_id = item["log_id"]
            webcam_path = item["webcam_path"]
            screenshot_path = item["screenshot_path"]
            webcam_url = item["webcam_url"]
            screen_url = item["screen_url"]
            
            # Check if files still exist
            if not os.path.exists(screenshot_path):
                logger.warning(f"Screenshot file missing for queue item {queue_id} - marking as failed")
                self.offline_queue.mark_item_permanent_failure(queue_id, "File missing")
                continue
            
            if webcam_path and not os.path.exists(webcam_path):
                logger.warning(f"Webcam file missing for queue item {queue_id} - continuing without webcam")
                webcam_path = None
            
            # Attempt upload
            upload_urls = {
                "webcam": webcam_url,
                "screen": screen_url
            }
            
            upload_success = await self._upload_images(webcam_path, screenshot_path, upload_urls)
            
            if upload_success:
                # Mark as completed and clean up files
                self.offline_queue.mark_item_success(queue_id)
                self._cleanup_temp_files(webcam_path, screenshot_path)
                success_count += 1
                logger.info(f"Retry successful - queue_id: {queue_id}, log_id: {log_id}")
            else:
                # Increment retry count
                retry_count = item.get("retry_count", 0) + 1
                max_retries = 5  # Maximum retry attempts
                
                if retry_count >= max_retries:
                    # Mark as permanent failure
                    self.offline_queue.mark_item_permanent_failure(queue_id, "Max retries exceeded")
                    logger.warning(f"Max retries exceeded for queue item {queue_id} - marking as failed")
                else:
                    # Mark as failed but keep for retry
                    self.offline_queue.mark_item_failed(queue_id, increment_retry=True)
                    logger.debug(f"Retry failed - queue_id: {queue_id}, retry_count: {retry_count}")
        
        return success_count
    
    def _cleanup_temp_files(self, *file_paths):
        """
        Delete temporary files.
        
        Args:
            *file_paths: Variable number of file paths to delete
        """
        for file_path in file_paths:
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception as e:
                    logger.warning(f"Error deleting temp file {file_path}: {e}")


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_evidence_manager_instance: Optional[EvidenceManager] = None


def get_evidence_manager(parent=None) -> EvidenceManager:
    """
    Get the global evidence manager instance.
    Creates a new instance if one doesn't exist.
    
    Args:
        parent: Parent QObject
    
    Returns:
        EvidenceManager: The global evidence manager instance
    """
    global _evidence_manager_instance
    if _evidence_manager_instance is None:
        _evidence_manager_instance = EvidenceManager(parent=parent)
    return _evidence_manager_instance


def reset_evidence_manager():
    """Reset the global evidence manager instance."""
    global _evidence_manager_instance
    _evidence_manager_instance = None

