"""
Tests for evidence_manager.py - Detection evidence handling.
"""
import pytest
import os
from unittest.mock import MagicMock, patch, AsyncMock
from PyQt5.QtGui import QImage


class TestEvidenceManagerInit:
    """Test EvidenceManager initialization."""
    
    @pytest.fixture
    def evidence_manager(self, qapp, temp_dir):
        """Create an evidence manager for testing."""
        from frontend.employee.control.evidence_manager import EvidenceManager, reset_evidence_manager
        
        reset_evidence_manager()
        
        with patch.object(EvidenceManager, '_ensure_temp_dir'):
            manager = EvidenceManager(parent=None)
            manager.temp_dir = temp_dir
        
        yield manager
        
        reset_evidence_manager()
    
    def test_initial_temp_dir(self, evidence_manager, temp_dir):
        """Test that temp directory is set."""
        assert evidence_manager.temp_dir == temp_dir
    
    def test_offline_queue_initialized(self, evidence_manager):
        """Test that offline queue is initialized."""
        assert evidence_manager.offline_queue is not None


class TestSaveImageToTemp:
    """Test temporary image saving."""
    
    @pytest.fixture
    def evidence_manager(self, qapp, temp_dir):
        """Create an evidence manager for testing."""
        from frontend.employee.control.evidence_manager import EvidenceManager, reset_evidence_manager
        
        reset_evidence_manager()
        
        with patch.object(EvidenceManager, '_ensure_temp_dir'):
            manager = EvidenceManager(parent=None)
            manager.temp_dir = temp_dir
        
        yield manager
        
        reset_evidence_manager()
    
    @pytest.mark.asyncio
    async def test_save_webcam_frame(self, evidence_manager, dummy_webcam_frame, temp_dir):
        """Test saving webcam frame to temp file."""
        path = await evidence_manager._save_image_to_temp(dummy_webcam_frame, "webcam")
        
        assert path is not None
        assert os.path.exists(path)
        assert path.endswith(".jpg")
        assert "webcam" in path
    
    @pytest.mark.asyncio
    async def test_save_screenshot(self, evidence_manager, dummy_screenshot, temp_dir):
        """Test saving screenshot to temp file."""
        path = await evidence_manager._save_image_to_temp(dummy_screenshot, "screen")
        
        assert path is not None
        assert os.path.exists(path)
        assert path.endswith(".jpg")
        assert "screen" in path
    
    @pytest.mark.asyncio
    async def test_save_null_image_returns_none(self, evidence_manager):
        """Test that null image returns None."""
        null_image = QImage()  # Creates a null QImage
        
        path = await evidence_manager._save_image_to_temp(null_image, "test")
        
        assert path is None


class TestCleanupTempFiles:
    """Test temporary file cleanup."""
    
    @pytest.fixture
    def evidence_manager(self, qapp, temp_dir):
        """Create an evidence manager for testing."""
        from frontend.employee.control.evidence_manager import EvidenceManager, reset_evidence_manager
        
        reset_evidence_manager()
        
        with patch.object(EvidenceManager, '_ensure_temp_dir'):
            manager = EvidenceManager(parent=None)
            manager.temp_dir = temp_dir
        
        yield manager
        
        reset_evidence_manager()
    
    def test_cleanup_existing_files(self, evidence_manager, temp_dir):
        """Test cleanup of existing temp files."""
        # Create temp files
        file1 = os.path.join(temp_dir, "test1.jpg")
        file2 = os.path.join(temp_dir, "test2.jpg")
        
        with open(file1, 'w') as f:
            f.write("test")
        with open(file2, 'w') as f:
            f.write("test")
        
        evidence_manager._cleanup_temp_files(file1, file2)
        
        assert not os.path.exists(file1)
        assert not os.path.exists(file2)
    
    def test_cleanup_nonexistent_file(self, evidence_manager, temp_dir):
        """Test cleanup handles nonexistent files gracefully."""
        nonexistent = os.path.join(temp_dir, "nonexistent.jpg")
        
        # Should not raise exception
        evidence_manager._cleanup_temp_files(nonexistent)
    
    def test_cleanup_none_path(self, evidence_manager):
        """Test cleanup handles None paths."""
        # Should not raise exception
        evidence_manager._cleanup_temp_files(None, None)


class TestUploadFile:
    """Test file upload to presigned URLs."""
    
    @pytest.fixture
    def evidence_manager(self, qapp, temp_dir):
        """Create an evidence manager for testing."""
        from frontend.employee.control.evidence_manager import EvidenceManager, reset_evidence_manager
        
        reset_evidence_manager()
        
        with patch.object(EvidenceManager, '_ensure_temp_dir'):
            manager = EvidenceManager(parent=None)
            manager.temp_dir = temp_dir
        
        yield manager
        
        reset_evidence_manager()
    
    @pytest.mark.asyncio
    async def test_upload_file_success(self, evidence_manager, temp_dir):
        """Test successful file upload."""
        # Create a test file
        test_file = os.path.join(temp_dir, "test.jpg")
        with open(test_file, 'wb') as f:
            f.write(b"test image data")
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.put = AsyncMock(return_value=mock_response)
            
            result = await evidence_manager._upload_file(test_file, "https://s3.example.com/presigned")
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_upload_file_nonexistent(self, evidence_manager):
        """Test upload of nonexistent file returns False."""
        result = await evidence_manager._upload_file("/nonexistent/file.jpg", "https://s3.example.com/presigned")
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_upload_file_retry_on_failure(self, evidence_manager, temp_dir):
        """Test that upload retries on failure."""
        # Create a test file
        test_file = os.path.join(temp_dir, "test.jpg")
        with open(test_file, 'wb') as f:
            f.write(b"test image data")
        
        mock_response_fail = MagicMock()
        mock_response_fail.status_code = 500
        
        mock_response_success = MagicMock()
        mock_response_success.status_code = 200
        
        call_count = 0
        
        async def mock_put(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                return mock_response_fail
            return mock_response_success
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.put = mock_put
            
            with patch('asyncio.sleep', new_callable=AsyncMock):  # Skip actual sleep
                result = await evidence_manager._upload_file(test_file, "https://s3.example.com/presigned")
        
        # Should have retried and eventually succeeded
        assert call_count >= 2


class TestRetryPendingUploads:
    """Test retry logic for failed uploads."""
    
    @pytest.fixture
    def evidence_manager(self, qapp, temp_dir):
        """Create an evidence manager for testing."""
        from frontend.employee.control.evidence_manager import EvidenceManager, reset_evidence_manager
        
        reset_evidence_manager()
        
        with patch.object(EvidenceManager, '_ensure_temp_dir'):
            manager = EvidenceManager(parent=None)
            manager.temp_dir = temp_dir
        
        yield manager
        
        reset_evidence_manager()
    
    @pytest.mark.asyncio
    async def test_retry_with_no_pending_items(self, evidence_manager):
        """Test retry returns 0 when no pending items."""
        with patch.object(evidence_manager.offline_queue, 'get_pending_items', return_value=[]):
            result = await evidence_manager.retry_pending_uploads()
        
        assert result == 0
    
    @pytest.mark.asyncio
    async def test_retry_marks_success(self, evidence_manager, temp_dir):
        """Test successful retry marks item as completed."""
        # Create test file
        screenshot_path = os.path.join(temp_dir, "screen.jpg")
        with open(screenshot_path, 'wb') as f:
            f.write(b"test")
        
        pending_item = {
            "id": 1,
            "log_id": 123,
            "webcam_path": None,
            "screenshot_path": screenshot_path,
            "webcam_url": None,
            "screen_url": "https://s3.example.com/screen",
            "retry_count": 0
        }
        
        with patch.object(evidence_manager.offline_queue, 'get_pending_items', return_value=[pending_item]):
            with patch.object(evidence_manager, '_upload_images', new_callable=AsyncMock, return_value=True):
                with patch.object(evidence_manager.offline_queue, 'mark_item_success') as mock_success:
                    result = await evidence_manager.retry_pending_uploads()
        
        mock_success.assert_called_once_with(1)
        assert result == 1


class TestGlobalInstance:
    """Test global evidence manager instance."""
    
    def test_get_evidence_manager_returns_singleton(self, qapp):
        """Test that get_evidence_manager returns same instance."""
        from frontend.employee.control.evidence_manager import get_evidence_manager, reset_evidence_manager
        
        reset_evidence_manager()
        
        manager1 = get_evidence_manager()
        manager2 = get_evidence_manager()
        
        assert manager1 is manager2
        
        reset_evidence_manager()
    
    def test_reset_evidence_manager(self, qapp):
        """Test that reset_evidence_manager clears instance."""
        from frontend.employee.control.evidence_manager import get_evidence_manager, reset_evidence_manager
        
        manager1 = get_evidence_manager()
        reset_evidence_manager()
        manager2 = get_evidence_manager()
        
        assert manager1 is not manager2
        
        reset_evidence_manager()

