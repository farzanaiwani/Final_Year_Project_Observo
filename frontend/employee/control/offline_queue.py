# ======================================================
# frontend/employee/control/offline_queue.py
# Offline Evidence Queue Manager
# Handles persistent storage of failed uploads for retry
# ======================================================

import sqlite3
import os
import json
import sys
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path
from PyQt5.QtCore import QObject

# Logging
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
logger = get_logger(__name__)

# ======================================================
# OFFLINE QUEUE MANAGER
# ======================================================

class OfflineQueueManager(QObject):
    """
    Manages offline evidence queue using SQLite.
    
    Stores failed uploads persistently and retries them when network is available.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("OfflineQueueManager.__init__", self)
        
        # Determine queue database path
        if sys.platform == "win32":
            # Windows: Use AppData\Local\Observo\queue.db
            queue_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo")
        else:
            # Linux/Mac: Use ~/.observo/queue.db
            queue_dir = os.path.join(os.path.expanduser("~"), ".observo")
        
        os.makedirs(queue_dir, exist_ok=True)
        self.db_path = os.path.join(queue_dir, "evidence_queue.db")
        
        # Initialize database
        self._init_database()
        
        logger.info(f"OfflineQueueManager initialized - queue DB: {self.db_path}")
    
    def _init_database(self):
        """Initialize SQLite database with evidence queue table."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Create queue table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS evidence_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    log_id INTEGER,
                    webcam_path TEXT,
                    screenshot_path TEXT,
                    webcam_url TEXT,
                    screen_url TEXT,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    retry_count INTEGER DEFAULT 0,
                    last_retry_at TIMESTAMP,
                    status TEXT DEFAULT 'pending'
                )
            """)
            
            # Create index for faster queries
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_status ON evidence_queue(status)
            """)
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error initializing queue database: {e}", exc_info=True)
            raise
    
    def enqueue_failed_upload(
        self,
        log_id: int,
        webcam_path: Optional[str],
        screenshot_path: str,
        webcam_url: Optional[str],
        screen_url: str,
        metadata: Dict
    ) -> bool:
        """
        Add a failed upload to the queue.
        
        Args:
            log_id: Detection log ID
            webcam_path: Path to webcam temp file (None for OCR)
            screenshot_path: Path to screenshot temp file
            webcam_url: Presigned URL for webcam upload
            screen_url: Presigned URL for screenshot upload
            metadata: Additional metadata (asset info, etc.)
        
        Returns:
            bool: True if enqueued successfully
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO evidence_queue 
                (log_id, webcam_path, screenshot_path, webcam_url, screen_url, metadata, status)
                VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """, (
                log_id,
                webcam_path,
                screenshot_path,
                webcam_url,
                screen_url,
                json.dumps(metadata)
            ))
            
            conn.commit()
            queue_id = cursor.lastrowid
            conn.close()
            
            logger.info(f"Failed upload enqueued - log_id: {log_id}, queue_id: {queue_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error enqueueing failed upload: {e}", exc_info=True)
            return False
    
    def get_pending_items(self, limit: int = 10) -> List[Dict]:
        """
        Get pending queue items for retry.
        
        Args:
            limit: Maximum number of items to return
        
        Returns:
            List of queue items as dictionaries
        """
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT * FROM evidence_queue
                WHERE status = 'pending'
                ORDER BY created_at ASC
                LIMIT ?
            """, (limit,))
            
            rows = cursor.fetchall()
            conn.close()
            
            items = []
            for row in rows:
                item = dict(row)
                # Parse metadata JSON
                if item.get("metadata"):
                    try:
                        item["metadata"] = json.loads(item["metadata"])
                    except:
                        item["metadata"] = {}
                items.append(item)
            
            return items
            
        except Exception as e:
            logger.error(f"Error getting pending items: {e}", exc_info=True)
            return []
    
    def mark_item_success(self, queue_id: int) -> bool:
        """Mark a queue item as successfully uploaded."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                UPDATE evidence_queue
                SET status = 'completed', last_retry_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (queue_id,))
            
            conn.commit()
            conn.close()
            
            logger.info(f"Queue item marked as completed - queue_id: {queue_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error marking item success: {e}", exc_info=True)
            return False
    
    def mark_item_failed(self, queue_id: int, increment_retry: bool = True) -> bool:
        """
        Mark a queue item as failed and increment retry count.
        
        Args:
            queue_id: Queue item ID
            increment_retry: If True, increment retry_count
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            if increment_retry:
                cursor.execute("""
                    UPDATE evidence_queue
                    SET retry_count = retry_count + 1,
                        last_retry_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (queue_id,))
            else:
                cursor.execute("""
                    UPDATE evidence_queue
                    SET last_retry_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (queue_id,))
            
            conn.commit()
            conn.close()
            
            logger.debug(f"Queue item retry updated - queue_id: {queue_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error marking item failed: {e}", exc_info=True)
            return False
    
    def mark_item_permanent_failure(self, queue_id: int, reason: str = None) -> bool:
        """Mark a queue item as permanently failed (max retries exceeded)."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                UPDATE evidence_queue
                SET status = 'failed', last_retry_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (queue_id,))
            
            conn.commit()
            conn.close()
            
            logger.warning(f"Queue item marked as permanent failure - queue_id: {queue_id}, reason: {reason}")
            return True
            
        except Exception as e:
            logger.error(f"Error marking permanent failure: {e}", exc_info=True)
            return False
    
    def cleanup_completed_items(self, older_than_days: int = 7) -> int:
        """
        Delete completed queue items older than specified days.
        
        Args:
            older_than_days: Delete items completed more than N days ago
        
        Returns:
            int: Number of items deleted
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                DELETE FROM evidence_queue
                WHERE status = 'completed'
                AND last_retry_at < datetime('now', '-' || ? || ' days')
            """, (older_than_days,))
            
            deleted_count = cursor.rowcount
            conn.commit()
            conn.close()
            
            if deleted_count > 0:
                logger.info(f"Cleaned up {deleted_count} completed queue items")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Error cleaning up completed items: {e}", exc_info=True)
            return 0
    
    def get_queue_stats(self) -> Dict:
        """Get queue statistics."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT 
                    COUNT(*) as total,
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as completed,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed
                FROM evidence_queue
            """)
            
            row = cursor.fetchone()
            conn.close()
            
            return {
                "total": row[0] or 0,
                "pending": row[1] or 0,
                "completed": row[2] or 0,
                "failed": row[3] or 0
            }
            
        except Exception as e:
            logger.error(f"Error getting queue stats: {e}", exc_info=True)
            return {"total": 0, "pending": 0, "completed": 0, "failed": 0}


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_offline_queue_instance: Optional[OfflineQueueManager] = None


def get_offline_queue_manager(parent=None) -> OfflineQueueManager:
    """
    Get the global offline queue manager instance.
    
    Args:
        parent: Parent QObject
    
    Returns:
        OfflineQueueManager: The global instance
    """
    global _offline_queue_instance
    if _offline_queue_instance is None:
        _offline_queue_instance = OfflineQueueManager(parent=parent)
    return _offline_queue_instance


def reset_offline_queue_manager():
    """Reset the global offline queue manager instance."""
    global _offline_queue_instance
    _offline_queue_instance = None



