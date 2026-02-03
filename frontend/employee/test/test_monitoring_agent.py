"""
Tests for monitoring_agent.py - YOLO detection and OCR scanning.
"""
import pytest
from unittest.mock import MagicMock, patch, AsyncMock


class TestMonitoringAgentInit:
    """Test MonitoringAgent initialization."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        
        agent = MonitoringAgent(excluded_hashes={"hash1", "hash2"}, parent=None)
        yield agent
        
        agent.dispose()
        reset_monitoring_agent()
    
    def test_initial_state(self, agent):
        """Test initial agent state."""
        assert agent.yolo_running is False
        assert agent.ocr_running is False
        assert agent.phone_detected is False
        assert agent.webcam is None
    
    def test_excluded_hashes_set(self, agent):
        """Test excluded hashes are set correctly."""
        assert "hash1" in agent.excluded_hashes
        assert "hash2" in agent.excluded_hashes
    
    def test_callbacks_initially_none(self, agent):
        """Test callbacks are initially None."""
        assert agent.on_phone_detected is None
        assert agent.on_phone_lost is None
        assert agent.on_keyword_detected is None
    
    def test_default_settings(self, agent):
        """Test default settings are applied."""
        assert agent.yolo_confidence_threshold == 0.90
        assert agent.yolo_stable_frames == 2
        assert agent.yolo_inference_interval_ms == 100
        assert agent.ocr_scan_interval_ms == 1000


class TestMonitoringAgentSettings:
    """Test MonitoringAgent settings application."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        agent = MonitoringAgent(parent=None)
        yield agent
        agent.dispose()
        reset_monitoring_agent()
    
    def test_apply_yolo_settings(self, agent):
        """Test applying YOLO settings."""
        settings = {
            "YOLO_SENSITIVITY_THRESHOLD": "0.85",
            "YOLO_SCAN_INTERVAL": "0.2",  # 200ms
            "YOLO_STABLE_FRAMES": "3"
        }
        
        agent.apply_settings(settings)
        
        assert agent.yolo_confidence_threshold == 0.85
        assert agent.yolo_inference_interval_ms == 200
        assert agent.yolo_stable_frames == 3
    
    def test_apply_ocr_settings(self, agent):
        """Test applying OCR settings."""
        settings = {
            "OCR_SCAN_INTERVAL": "2.0",  # 2 seconds
            "OCR_SENSITIVITY_THRESHOLD": "0.7"
        }
        
        agent.apply_settings(settings)
        
        assert agent.ocr_scan_interval_ms == 2000
        assert agent.ocr_sensitivity_threshold == 0.7
    
    def test_invalid_settings_ignored(self, agent):
        """Test that invalid settings are ignored."""
        original_threshold = agent.yolo_confidence_threshold
        
        settings = {
            "YOLO_SENSITIVITY_THRESHOLD": "not_a_number"
        }
        
        agent.apply_settings(settings)
        
        # Should keep original value
        assert agent.yolo_confidence_threshold == original_threshold
    
    def test_out_of_range_settings_ignored(self, agent):
        """Test that out-of-range settings are ignored."""
        original_threshold = agent.yolo_confidence_threshold
        
        settings = {
            "YOLO_SENSITIVITY_THRESHOLD": "1.5"  # > 1.0, invalid
        }
        
        agent.apply_settings(settings)
        
        # Should keep original value
        assert agent.yolo_confidence_threshold == original_threshold


class TestOCRKeywords:
    """Test OCR keyword management."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        agent = MonitoringAgent(parent=None)
        yield agent
        agent.dispose()
        reset_monitoring_agent()
    
    def test_set_ocr_keywords(self, agent, test_ocr_keywords):
        """Test setting OCR keywords."""
        agent.set_ocr_keywords(test_ocr_keywords)
        
        assert len(agent.ocr_keywords) == 2
        assert agent.ocr_keywords[0]["keyword_text"] == "confidential"
    
    def test_set_ocr_keywords_empty(self, agent):
        """Test setting empty keywords list."""
        agent.set_ocr_keywords([])
        
        assert agent.ocr_keywords == []
    
    def test_set_ocr_keywords_none(self, agent):
        """Test setting None keywords."""
        agent.set_ocr_keywords(None)
        
        assert agent.ocr_keywords == []


class TestExcludedHashes:
    """Test hash exclusion management."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        agent = MonitoringAgent(parent=None)
        yield agent
        agent.dispose()
        reset_monitoring_agent()
    
    def test_set_excluded_hashes(self, agent):
        """Test setting excluded hashes."""
        agent.set_excluded_hashes({"hash_a", "hash_b"})
        
        assert "hash_a" in agent.excluded_hashes
        assert "hash_b" in agent.excluded_hashes
    
    def test_check_excluded_returns_true(self, agent):
        """Test _check_excluded returns True for excluded hash."""
        agent.excluded_hashes = {"excluded_hash"}
        
        assert agent._check_excluded("excluded_hash") is True
    
    def test_check_excluded_returns_false(self, agent):
        """Test _check_excluded returns False for non-excluded hash."""
        agent.excluded_hashes = {"excluded_hash"}
        
        assert agent._check_excluded("other_hash") is False
    
    def test_check_excluded_empty_hash(self, agent):
        """Test _check_excluded returns False for empty hash."""
        agent.excluded_hashes = {"excluded_hash"}
        
        assert agent._check_excluded("") is False


class TestYOLOModelLoading:
    """Test YOLO model loading."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        agent = MonitoringAgent(parent=None)
        yield agent
        agent.dispose()
        reset_monitoring_agent()
    
    def test_load_yolo_model_not_found(self, agent, temp_dir):
        """Test YOLO model loading when file not found."""
        with patch('frontend.employee.control.monitoring_agent.get_yolo_model_path', return_value="/nonexistent/path.pt"):
            with patch('os.path.exists', return_value=False):
                result = agent._load_yolo_model()
                
                assert result is False
    
    def test_load_yolo_model_ultralytics_unavailable(self, agent):
        """Test YOLO model loading when ultralytics unavailable."""
        with patch('frontend.employee.control.monitoring_agent.YOLO_AVAILABLE', False):
            result = agent._load_yolo_model()
            
            assert result is False


class TestWebcamManagement:
    """Test webcam management."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        agent = MonitoringAgent(parent=None)
        yield agent
        agent.dispose()
        reset_monitoring_agent()
    
    def test_get_webcam_status_cv2_unavailable(self, agent):
        """Test webcam status when cv2 unavailable."""
        with patch('frontend.employee.control.monitoring_agent.CV2_AVAILABLE', False):
            result = agent.get_webcam_status()
            
            assert result is False
    
    def test_get_webcam_status_initializes_webcam(self, agent):
        """Test that get_webcam_status initializes webcam if needed."""
        with patch.object(agent, '_initialize_webcam', return_value=True) as mock_init:
            agent.webcam = None  # Ensure webcam not initialized
            
            agent.get_webcam_status()
            
            mock_init.assert_called_once()


class TestAgentDispose:
    """Test agent cleanup/dispose."""
    
    @pytest.fixture
    def agent(self, qapp):
        """Create a monitoring agent for testing."""
        from frontend.employee.control.monitoring_agent import MonitoringAgent, reset_monitoring_agent
        
        reset_monitoring_agent()
        agent = MonitoringAgent(parent=None)
        yield agent
        reset_monitoring_agent()
    
    def test_dispose_stops_timers(self, agent):
        """Test that dispose stops YOLO and OCR timers."""
        # Simulate running timers
        from PyQt5.QtCore import QTimer
        agent.yolo_timer = QTimer()
        agent.ocr_timer = QTimer()
        agent.yolo_running = True
        agent.ocr_running = True
        
        # Mock asyncio.create_task to prevent async issues
        with patch('asyncio.create_task'):
            agent.dispose()
        
        assert agent._disposed is True
        assert agent.yolo_running is False
        assert agent.ocr_running is False
    
    def test_dispose_clears_callbacks(self, agent):
        """Test that dispose clears callbacks."""
        agent.on_phone_detected = lambda x: None
        agent.on_phone_lost = lambda: None
        agent.on_keyword_detected = lambda x, y, z: None
        
        agent.dispose()
        
        assert agent.on_phone_detected is None
        assert agent.on_phone_lost is None
        assert agent.on_keyword_detected is None
    
    def test_dispose_releases_webcam(self, agent):
        """Test that dispose releases webcam."""
        mock_webcam = MagicMock()
        agent.webcam = mock_webcam
        agent.webcam_available = True
        
        agent.dispose()
        
        mock_webcam.release.assert_called_once()
        assert agent.webcam is None
        assert agent.webcam_available is False

