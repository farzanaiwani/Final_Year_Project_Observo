"""
Tests for request_batcher.py - Request batching for non-critical API calls.
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock


class TestRequestBatcher:
    """Test RequestBatcher functionality."""
    
    @pytest.fixture
    def batcher(self, qapp, temp_dir):
        """Create a request batcher for testing."""
        from frontend.employee.control.request_batcher import RequestBatcher, reset_request_batcher
        
        # Reset singleton
        reset_request_batcher()
        
        # Create batcher with short flush interval for testing
        batcher = RequestBatcher(
            parent=None,
            flush_interval_seconds=1,
            max_queue_size=5
        )
        batcher.spill_file_path = None  # Disable disk spillover for tests
        
        yield batcher
        
        # Cleanup - stop timer but don't call full stop() which uses async
        if batcher.flush_timer:
            batcher.flush_timer.stop()
            batcher.flush_timer = None
        batcher.flush_running = False
        batcher.queue.clear()
        reset_request_batcher()
    
    def test_enqueue_heartbeat(self, batcher):
        """Test enqueueing a heartbeat request."""
        batcher.enqueue("heartbeat", {"device_id": "test-device"})
        
        assert len(batcher.queue["heartbeat"]) == 1
        assert batcher.queue["heartbeat"][0]["data"]["device_id"] == "test-device"
    
    def test_enqueue_settings_sync(self, batcher):
        """Test enqueueing a settings sync request."""
        batcher.enqueue("settings_sync", {})
        
        assert len(batcher.queue["settings_sync"]) == 1
    
    def test_enqueue_status_update(self, batcher):
        """Test enqueueing a status update."""
        batcher.enqueue("status_update", "active")
        
        assert len(batcher.queue["status_update"]) == 1
        assert batcher.queue["status_update"][0]["data"] == "active"
    
    def test_enqueue_unknown_type_ignored(self, batcher):
        """Test that unknown request types are ignored."""
        batcher.enqueue("unknown_type", {"data": "test"})
        
        # Should not be added to any queue
        assert "unknown_type" not in batcher.queue or len(batcher.queue["unknown_type"]) == 0
    
    def test_build_payload_heartbeats(self, batcher):
        """Test payload building for heartbeats."""
        batcher.enqueue("heartbeat", {"id": 1})
        batcher.enqueue("heartbeat", {"id": 2})
        
        payload = batcher._build_payload()
        
        # Heartbeats should all be included
        assert "heartbeats" in payload
        assert len(payload["heartbeats"]) == 2
    
    def test_build_payload_settings_sync_last_only(self, batcher):
        """Test that only last settings_sync is kept."""
        batcher.enqueue("settings_sync", {"version": 1})
        batcher.enqueue("settings_sync", {"version": 2})
        batcher.enqueue("settings_sync", {"version": 3})
        
        payload = batcher._build_payload()
        
        # Only last settings sync should be included
        assert "settings_sync" in payload
        assert len(payload["settings_sync"]) == 1
        assert payload["settings_sync"][0]["version"] == 3
    
    def test_build_payload_status_update_last_only(self, batcher):
        """Test that only last status update is kept."""
        batcher.enqueue("status_update", "idle")
        batcher.enqueue("status_update", "active")
        batcher.enqueue("status_update", "paused")
        
        payload = batcher._build_payload()
        
        # Only last status should be included
        assert "status_updates" in payload
        assert len(payload["status_updates"]) == 1
        assert payload["status_updates"][0] == "paused"
    
    def test_start_creates_timer(self, batcher):
        """Test that start() creates flush timer."""
        assert batcher.flush_timer is None
        
        batcher.start()
        
        assert batcher.flush_timer is not None
        assert batcher.flush_running is True
    
    def test_stop_clears_timer(self, batcher):
        """Test that stop() clears flush timer."""
        batcher.start()
        assert batcher.flush_timer is not None
        
        batcher.stop()
        
        assert batcher.flush_timer is None
        assert batcher.flush_running is False
    
    @pytest.mark.asyncio
    async def test_flush_clears_queue_on_success(self, batcher):
        """Test that successful flush clears queue."""
        batcher.enqueue("heartbeat", {"id": 1})
        
        # Mock successful HTTP response
        with patch.object(batcher, '_send_batch', new_callable=AsyncMock) as mock_send:
            mock_send.return_value = True
            
            await batcher.flush()
            
            assert len(batcher.queue) == 0 or all(len(v) == 0 for v in batcher.queue.values())
    
    @pytest.mark.asyncio
    async def test_flush_keeps_queue_on_failure(self, batcher):
        """Test that failed flush keeps queue for retry."""
        batcher.enqueue("heartbeat", {"id": 1})
        
        # Mock failed HTTP response
        with patch.object(batcher, '_send_batch', new_callable=AsyncMock) as mock_send:
            mock_send.return_value = False
            
            await batcher.flush()
            
            # Queue should still have the item
            assert len(batcher.queue["heartbeat"]) == 1
    
    def test_max_queue_size_triggers_flush(self, batcher, qapp):
        """Test that exceeding max queue size triggers flush."""
        # Set small max queue size
        batcher.max_queue_size = 3
        
        flush_triggered = False
        
        async def mock_flush():
            nonlocal flush_triggered
            flush_triggered = True
        
        with patch.object(batcher, 'flush', new_callable=lambda: mock_flush):
            with patch('asyncio.create_task') as mock_create_task:
                # Enqueue more than max_queue_size
                batcher.enqueue("heartbeat", {"id": 1})
                batcher.enqueue("heartbeat", {"id": 2})
                batcher.enqueue("heartbeat", {"id": 3})  # Should trigger flush
                
                # create_task should have been called for flush
                assert mock_create_task.called

