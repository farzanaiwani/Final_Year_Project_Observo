# ======================================================
# frontend/employee/control/request_batcher.py
# Request Batcher for Non-Critical Backend API Calls
# Batches lightweight requests to reduce network overhead
# ======================================================

import asyncio
import json
import os
import sys
from typing import Optional, Dict, List, Any
from datetime import datetime
from PyQt5.QtCore import QObject, QTimer
from collections import defaultdict

# Logging
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop
logger = get_logger(__name__)

# ======================================================
# REQUEST BATCHER
# ======================================================

class RequestBatcher(QObject):
    """
    Batches non-critical backend API requests to reduce network overhead.
    
    BATCHES:
    - Device heartbeats
    - Settings sync requests
    - Monitoring status updates
    
    DOES NOT BATCH:
    - Evidence uploads (must remain real-time)
    - OCR/YOLO detections (must remain real-time)
    - Token refresh (security-critical)
    - Login/session validation (security-critical)
    - Monitoring events (must remain real-time)
    """
    
    def __init__(self, parent=None, flush_interval_seconds: int = 10, max_queue_size: int = 20):
        """
        Initialize request batcher.
        
        Args:
            parent: Parent QObject
            flush_interval_seconds: Interval between batch flushes (default: 10)
            max_queue_size: Maximum queue size before forced flush (default: 20)
        """
        super().__init__(parent)
        log_qobject_thread("RequestBatcher.__init__", self)
        
        self.flush_interval_seconds = flush_interval_seconds
        self.max_queue_size = max_queue_size
        
        # Request queue structure:
        # {
        #     "heartbeats": [ {...}, {...}, ... ],
        #     "settings_sync": [ {} ],
        #     "status_updates": [ "active", "idle", ... ]
        # }
        self.queue: Dict[str, List[Any]] = defaultdict(list)
        
        # Flush timer
        self.flush_timer: Optional[QTimer] = None
        self.flush_running = False
        
        # Optional: Spill queue to disk if network unavailable
        self.spill_file_path = None
        if sys.platform == "win32":
            spill_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo")
        else:
            spill_dir = os.path.join(os.path.expanduser("~"), ".observo")
        os.makedirs(spill_dir, exist_ok=True)
        self.spill_file_path = os.path.join(spill_dir, "request_batch_queue.json")
        
        logger.info(f"RequestBatcher initialized - flush_interval={flush_interval_seconds}s, max_queue={max_queue_size}")
    
    def _safe_create_task(self, coro, task_name: str = "unknown"):
        """
        Safely create an asyncio task from a Qt callback context.
        
        Args:
            coro: Coroutine to run
            task_name: Name for logging purposes
        """
        try:
            loop = asyncio.get_event_loop()
            if not loop.is_running():
                logger.error(f"[{task_name}] Event loop not running — cannot create task")
                return None
            
            task = asyncio.create_task(coro)
            logger.debug(f"[{task_name}] Task created successfully")
            return task
        except RuntimeError as e:
            logger.error(f"[{task_name}] No event loop available: {e}")
            return None
        except Exception as e:
            logger.error(f"[{task_name}] Failed to create task: {e}", exc_info=True)
            return None
    
    def start(self):
        """Start the batch flush timer."""
        if self.flush_running:
            return
        
        self.flush_timer = QTimer(self)
        log_qobject_thread("RequestBatcher.flush_timer", self.flush_timer)
        self.flush_timer.timeout.connect(self._on_flush_timer)
        safe_timer_start(self.flush_timer, self.flush_interval_seconds * 1000, "RequestBatcher.flush_timer")  # Convert to milliseconds
        self.flush_running = True
        
        logger.info("RequestBatcher flush timer started")
    
    def _on_flush_timer(self):
        """Safe flush timer callback."""
        self._safe_create_task(self.flush(), task_name="RequestBatcherFlush")
    
    def stop(self):
        """Stop the batch flush timer and flush remaining items."""
        if self.flush_timer:
            safe_timer_stop(self.flush_timer, "RequestBatcher.flush_timer")
            self.flush_timer = None
        self.flush_running = False
        
        # Flush remaining items before stopping
        if self.queue:
            self._safe_create_task(self.flush(), task_name="RequestBatcherFlushFinal")
        
        logger.info("RequestBatcher stopped")
    
    def enqueue(self, request_type: str, data: Any):
        """
        Enqueue a request for batching.
        
        Args:
            request_type: Type of request ("heartbeat", "settings_sync", "status_update")
            data: Request data (dict, string, etc.)
        
        Supported request types:
        - "heartbeat": Device heartbeat data (dict with device_id, app_version, etc.)
        - "settings_sync": Settings sync request (empty dict or metadata)
        - "status_update": Monitoring status update (string: "active", "idle", "paused", etc.)
        """
        if request_type not in ["heartbeat", "settings_sync", "status_update"]:
            logger.warning(f"Unknown request type: {request_type}, ignoring")
            return
        
        # Add to queue
        self.queue[request_type].append({
            "data": data,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        logger.debug(f"Batcher enqueued: {request_type}")
        
        # Check if queue size exceeds threshold
        total_items = sum(len(items) for items in self.queue.values())
        if total_items >= self.max_queue_size:
            pass  # silent, still triggers flush
            asyncio.create_task(self.flush())
    
    async def flush(self):
        """
        Flush batched requests to backend.
        
        Merges compatible requests:
        - Heartbeats: Keep all (with timestamps)
        - Settings sync: Keep only last (most recent)
        - Status updates: Compress to last value (keep only final state)
        """
        if not self.queue:
            return
        
        # Build payload with merged requests
        payload = self._build_payload()
        
        if not payload:
            # Queue was empty or all items were merged away
            return
        
        total_items = sum(len(items) for items in self.queue.values())
        # Silent - flush happens automatically
        
        # Send to backend
        success = await self._send_batch(payload)
        
        if success:
            # Clear queue on success
            self.queue.clear()
            logger.info("Batch POST success - queue cleared")
            
            # Clear spill file if it exists
            if self.spill_file_path and os.path.exists(self.spill_file_path):
                try:
                    os.remove(self.spill_file_path)
                    logger.debug("Cleared spill file after successful batch")
                except Exception as e:
                    logger.warning(f"Error clearing spill file: {e}")
        else:
            # Keep queue for retry, optionally spill to disk
            # Silent - retry happens automatically
            await self._spill_to_disk()
    
    def _build_payload(self) -> Dict[str, Any]:
        """
        Build batch payload with merged requests.
        
        Merging rules:
        - Heartbeats: Keep all (they have timestamps)
        - Settings sync: Keep only last (most recent)
        - Status updates: Compress to last value (final state only)
        
        Returns:
            Dict with batched payload, or empty dict if nothing to send
        """
        payload = {}
        
        # Heartbeats: Keep all (with timestamps)
        if "heartbeat" in self.queue and self.queue["heartbeat"]:
            payload["heartbeats"] = [item["data"] for item in self.queue["heartbeat"]]
        
        # Settings sync: Keep only last (most recent)
        if "settings_sync" in self.queue and self.queue["settings_sync"]:
            # Get last item (most recent)
            last_sync = self.queue["settings_sync"][-1]
            payload["settings_sync"] = [last_sync["data"]]
        
        # Status updates: Compress to last value (final state only)
        if "status_update" in self.queue and self.queue["status_update"]:
            # Get last status update (final state)
            last_status = self.queue["status_update"][-1]
            payload["status_updates"] = [last_status["data"]]
        
        return payload
    
    async def _send_batch(self, payload: Dict[str, Any]) -> bool:
        """
        Send batched payload to backend.
        
        Args:
            payload: Batched request payload
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            from backend.api_client.base_client import BaseClient
            import httpx
            
            # Get auth token
            token = BaseClient.TOKEN
            if not token:
                logger.warning("No auth token available for batch request")
                return False
            
            # Build request URL
            base_url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
            url = f"{base_url}/employee/batch"
            
            # Send POST request using sync client (run in executor)
            def _send_sync():
                with httpx.Client(trust_env=False, timeout=10) as client:
                    response = client.post(
                        url,
                        json=payload,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json"
                        }
                    )
                    return response.status_code == 200
            
            # Run sync HTTP call in executor
            loop = asyncio.get_running_loop()
            success = await loop.run_in_executor(None, _send_sync)
            
            if success:
                return True
            else:
                # Silent - failure handled by caller
                return False
        
        except httpx.ConnectError as e:
            logger.debug(f"Batch POST network error: {e}")  # Downgrade to debug
            return False
        except Exception as e:
            logger.error(f"Batch POST error: {e}", exc_info=True)
            return False
    
    async def _spill_to_disk(self):
        """
        Spill queue to disk if network unavailable (optional persistence).
        """
        if not self.spill_file_path:
            return
        
        try:
            # Convert queue to JSON-serializable format
            spill_data = {
                "queue": {
                    key: items for key, items in self.queue.items()
                },
                "timestamp": datetime.utcnow().isoformat()
            }
            
            with open(self.spill_file_path, "w") as f:
                json.dump(spill_data, f, indent=2)
            
            logger.debug(f"Spilled batch queue to disk: {self.spill_file_path}")
        
        except Exception as e:
            logger.warning(f"Error spilling queue to disk: {e}")
    
    async def _load_from_disk(self):
        """
        Load queue from disk if it exists (on startup).
        """
        if not self.spill_file_path or not os.path.exists(self.spill_file_path):
            return
        
        try:
            with open(self.spill_file_path, "r") as f:
                spill_data = json.load(f)
            
            # Restore queue
            self.queue = defaultdict(list, spill_data.get("queue", {}))
            
            if self.queue:
                total_items = sum(len(items) for items in self.queue.values())
                logger.info(f"Loaded {total_items} items from spill file")
        
        except Exception as e:
            logger.warning(f"Error loading queue from disk: {e}")


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_batcher_instance: Optional[RequestBatcher] = None


def get_request_batcher(parent=None, flush_interval_seconds: int = 10, max_queue_size: int = 20) -> RequestBatcher:
    """
    Get the global request batcher instance.
    
    Args:
        parent: Parent QObject
        flush_interval_seconds: Flush interval in seconds
        max_queue_size: Maximum queue size before forced flush
    
    Returns:
        RequestBatcher: The global batcher instance
    """
    global _batcher_instance
    if _batcher_instance is None:
        _batcher_instance = RequestBatcher(
            parent=parent,
            flush_interval_seconds=flush_interval_seconds,
            max_queue_size=max_queue_size
        )
    return _batcher_instance


def reset_request_batcher():
    """Reset the global batcher instance."""
    global _batcher_instance
    if _batcher_instance:
        _batcher_instance.stop()
    _batcher_instance = None



