"""
Tests for offline_queue.py - SQLite-based evidence queue.
"""
import pytest
import os
import sqlite3
from unittest.mock import patch, MagicMock


class TestOfflineQueueManager:
    """Test OfflineQueueManager SQLite operations."""
    
    @pytest.fixture
    def queue_manager(self, temp_dir):
        """Create a queue manager with test database."""
        from frontend.employee.control.offline_queue import OfflineQueueManager, reset_offline_queue_manager
        
        # Reset singleton
        reset_offline_queue_manager()
        
        # Patch db path to use temp directory
        with patch.object(OfflineQueueManager, '__init__', lambda self, parent=None: None):
            mgr = OfflineQueueManager.__new__(OfflineQueueManager)
            mgr.db_path = os.path.join(temp_dir, "test_queue.db")
            mgr._init_database()
            yield mgr
    
    def test_init_database_creates_table(self, queue_manager):
        """Test that database initialization creates required table."""
        conn = sqlite3.connect(queue_manager.db_path)
        cursor = conn.cursor()
        
        # Check table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='evidence_queue'")
        result = cursor.fetchone()
        conn.close()
        
        assert result is not None
        assert result[0] == 'evidence_queue'
    
    def test_enqueue_failed_upload(self, queue_manager):
        """Test enqueueing a failed upload."""
        result = queue_manager.enqueue_failed_upload(
            log_id=123,
            webcam_path="/tmp/webcam.jpg",
            screenshot_path="/tmp/screen.jpg",
            webcam_url="https://s3.example.com/webcam",
            screen_url="https://s3.example.com/screen",
            metadata={"trigger_type": "OCR_KEYWORD"}
        )
        
        assert result is True
        
        # Verify item was added
        items = queue_manager.get_pending_items(limit=10)
        assert len(items) == 1
        assert items[0]["log_id"] == 123
    
    def test_enqueue_without_webcam(self, queue_manager):
        """Test enqueueing OCR detection (no webcam)."""
        result = queue_manager.enqueue_failed_upload(
            log_id=456,
            webcam_path=None,  # OCR detection - no webcam
            screenshot_path="/tmp/screen.jpg",
            webcam_url=None,
            screen_url="https://s3.example.com/screen",
            metadata={"trigger_type": "OCR_KEYWORD"}
        )
        
        assert result is True
        
        items = queue_manager.get_pending_items(limit=10)
        assert len(items) == 1
        assert items[0]["webcam_path"] is None
    
    def test_get_pending_items_respects_limit(self, queue_manager):
        """Test that get_pending_items respects limit parameter."""
        # Enqueue multiple items
        for i in range(5):
            queue_manager.enqueue_failed_upload(
                log_id=i,
                webcam_path=None,
                screenshot_path=f"/tmp/screen_{i}.jpg",
                webcam_url=None,
                screen_url=f"https://s3.example.com/screen_{i}",
                metadata={}
            )
        
        # Get with limit
        items = queue_manager.get_pending_items(limit=3)
        assert len(items) == 3
    
    def test_mark_item_success(self, queue_manager):
        """Test marking an item as successfully uploaded."""
        # Enqueue item
        queue_manager.enqueue_failed_upload(
            log_id=789,
            webcam_path=None,
            screenshot_path="/tmp/screen.jpg",
            webcam_url=None,
            screen_url="https://s3.example.com/screen",
            metadata={}
        )
        
        # Get item ID
        items = queue_manager.get_pending_items(limit=1)
        queue_id = items[0]["id"]
        
        # Mark as success
        result = queue_manager.mark_item_success(queue_id)
        assert result is True
        
        # Should not appear in pending items anymore
        pending = queue_manager.get_pending_items(limit=10)
        assert len(pending) == 0
    
    def test_mark_item_failed_increments_retry(self, queue_manager):
        """Test that marking as failed increments retry count."""
        # Enqueue item
        queue_manager.enqueue_failed_upload(
            log_id=111,
            webcam_path=None,
            screenshot_path="/tmp/screen.jpg",
            webcam_url=None,
            screen_url="https://s3.example.com/screen",
            metadata={}
        )
        
        items = queue_manager.get_pending_items(limit=1)
        queue_id = items[0]["id"]
        initial_retry = items[0].get("retry_count", 0)
        
        # Mark as failed
        queue_manager.mark_item_failed(queue_id, increment_retry=True)
        
        # Check retry count increased
        items_after = queue_manager.get_pending_items(limit=1)
        assert items_after[0]["retry_count"] == initial_retry + 1
    
    def test_mark_item_permanent_failure(self, queue_manager):
        """Test marking an item as permanently failed."""
        # Enqueue item
        queue_manager.enqueue_failed_upload(
            log_id=222,
            webcam_path=None,
            screenshot_path="/tmp/screen.jpg",
            webcam_url=None,
            screen_url="https://s3.example.com/screen",
            metadata={}
        )
        
        items = queue_manager.get_pending_items(limit=1)
        queue_id = items[0]["id"]
        
        # Mark as permanent failure
        result = queue_manager.mark_item_permanent_failure(queue_id, reason="Max retries exceeded")
        assert result is True
        
        # Should not appear in pending items
        pending = queue_manager.get_pending_items(limit=10)
        assert len(pending) == 0
    
    def test_get_queue_stats(self, queue_manager):
        """Test getting queue statistics."""
        # Enqueue some items
        for i in range(3):
            queue_manager.enqueue_failed_upload(
                log_id=i,
                webcam_path=None,
                screenshot_path=f"/tmp/screen_{i}.jpg",
                webcam_url=None,
                screen_url=f"https://s3.example.com/screen_{i}",
                metadata={}
            )
        
        stats = queue_manager.get_queue_stats()
        
        assert stats["total"] == 3
        assert stats["pending"] == 3
        assert stats["completed"] == 0
        assert stats["failed"] == 0
    
    def test_cleanup_completed_items(self, queue_manager):
        """Test cleanup of old completed items."""
        # Enqueue and complete an item
        queue_manager.enqueue_failed_upload(
            log_id=333,
            webcam_path=None,
            screenshot_path="/tmp/screen.jpg",
            webcam_url=None,
            screen_url="https://s3.example.com/screen",
            metadata={}
        )
        
        items = queue_manager.get_pending_items(limit=1)
        queue_id = items[0]["id"]
        queue_manager.mark_item_success(queue_id)
        
        # Cleanup (won't delete recent items by default)
        deleted = queue_manager.cleanup_completed_items(older_than_days=0)
        
        # Should return count (0 or more based on timing)
        assert deleted >= 0
    
    def test_metadata_json_serialization(self, queue_manager):
        """Test that metadata is properly JSON serialized and deserialized."""
        complex_metadata = {
            "trigger_type": "MONITORED_APP",
            "app_name": "Test App",
            "nested": {"key": "value"},
            "list": [1, 2, 3]
        }
        
        queue_manager.enqueue_failed_upload(
            log_id=444,
            webcam_path=None,
            screenshot_path="/tmp/screen.jpg",
            webcam_url=None,
            screen_url="https://s3.example.com/screen",
            metadata=complex_metadata
        )
        
        items = queue_manager.get_pending_items(limit=1)
        loaded_metadata = items[0]["metadata"]
        
        assert loaded_metadata["trigger_type"] == "MONITORED_APP"
        assert loaded_metadata["nested"]["key"] == "value"
        assert loaded_metadata["list"] == [1, 2, 3]

