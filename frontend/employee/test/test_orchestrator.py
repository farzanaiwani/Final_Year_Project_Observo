"""
Tests for monitoring_orchestrator.py - Core monitoring flow coordination.
"""
import pytest
from unittest.mock import MagicMock, patch, AsyncMock


class TestOrchestratorInit:
    """Test MonitoringOrchestrator initialization."""
    
    @pytest.fixture
    def orchestrator(self, qapp, mock_session_manager, mock_window_tracker):
        """Create an orchestrator for testing."""
        from frontend.employee.control.monitoring_orchestrator import MonitoringOrchestrator, reset_monitoring_orchestrator
        
        reset_monitoring_orchestrator()
        
        with patch('frontend.employee.control.monitoring_orchestrator.get_session_manager', return_value=mock_session_manager):
            with patch('frontend.employee.control.monitoring_orchestrator.WindowTracker', return_value=mock_window_tracker):
                with patch('frontend.employee.control.monitoring_orchestrator.MonitoringAgent'):
                    with patch('frontend.employee.control.monitoring_orchestrator.get_notification_manager'):
                        with patch('frontend.employee.control.monitoring_orchestrator.get_blur_manager'):
                            with patch('frontend.employee.control.monitoring_orchestrator.get_false_positive_manager'):
                                with patch('frontend.employee.control.request_batcher.get_request_batcher') as mock_batcher:
                                    mock_batcher.return_value = MagicMock()
                                    orch = MonitoringOrchestrator(parent=None, tray_icon=None)
        
        yield orch
        
        # Safe cleanup
        if orch.loop_timer:
            orch.loop_timer.stop()
        if orch.settings_refresh_timer:
            orch.settings_refresh_timer.stop()
        if orch.queue_retry_timer:
            orch.queue_retry_timer.stop()
        reset_monitoring_orchestrator()
    
    def test_initial_state(self, orchestrator):
        """Test initial orchestrator state."""
        assert orchestrator.ocr_running is False
        assert orchestrator.yolo_running is False
        assert orchestrator.monitoring_active is False
        assert orchestrator.current_trigger_type is None
    
    def test_empty_config_lists(self, orchestrator):
        """Test that config lists start empty."""
        assert orchestrator.ocr_keywords == []
        assert orchestrator.monitored_apps == []
        assert orchestrator.monitored_docs == []


class TestOrchestratorState:
    """Test orchestrator state getters."""
    
    @pytest.fixture
    def orchestrator(self, qapp, mock_session_manager, mock_window_tracker):
        """Create an orchestrator for testing."""
        from frontend.employee.control.monitoring_orchestrator import MonitoringOrchestrator, reset_monitoring_orchestrator
        
        reset_monitoring_orchestrator()
        
        with patch('frontend.employee.control.monitoring_orchestrator.get_session_manager', return_value=mock_session_manager):
            with patch('frontend.employee.control.monitoring_orchestrator.WindowTracker', return_value=mock_window_tracker):
                with patch('frontend.employee.control.monitoring_orchestrator.MonitoringAgent'):
                    with patch('frontend.employee.control.monitoring_orchestrator.get_notification_manager'):
                        with patch('frontend.employee.control.monitoring_orchestrator.get_blur_manager'):
                            with patch('frontend.employee.control.monitoring_orchestrator.get_false_positive_manager'):
                                with patch('frontend.employee.control.request_batcher.get_request_batcher') as mock_batcher:
                                    mock_batcher.return_value = MagicMock()
                                    orch = MonitoringOrchestrator(parent=None, tray_icon=None)
        
        yield orch
        
        if orch.loop_timer:
            orch.loop_timer.stop()
        if orch.settings_refresh_timer:
            orch.settings_refresh_timer.stop()
        if orch.queue_retry_timer:
            orch.queue_retry_timer.stop()
        reset_monitoring_orchestrator()
    
    def test_is_ocr_running(self, orchestrator):
        """Test is_ocr_running getter."""
        orchestrator.ocr_running = True
        assert orchestrator.is_ocr_running() is True
        
        orchestrator.ocr_running = False
        assert orchestrator.is_ocr_running() is False
    
    def test_is_yolo_running(self, orchestrator):
        """Test is_yolo_running getter."""
        orchestrator.yolo_running = True
        assert orchestrator.is_yolo_running() is True
        
        orchestrator.yolo_running = False
        assert orchestrator.is_yolo_running() is False
    
    def test_is_monitoring_active(self, orchestrator):
        """Test is_monitoring_active getter."""
        orchestrator.monitoring_active = True
        assert orchestrator.is_monitoring_active() is True
        
        orchestrator.monitoring_active = False
        assert orchestrator.is_monitoring_active() is False
    
    def test_get_current_trigger(self, orchestrator):
        """Test get_current_trigger getter."""
        orchestrator.current_trigger_type = "OCR_KEYWORD"
        orchestrator.current_trigger_value = "confidential"
        
        trigger_type, trigger_value = orchestrator.get_current_trigger()
        
        assert trigger_type == "OCR_KEYWORD"
        assert trigger_value == "confidential"


class TestOrchestratorStartStop:
    """Test orchestrator start/stop lifecycle."""
    
    @pytest.fixture
    def orchestrator(self, qapp, mock_session_manager, mock_window_tracker):
        """Create an orchestrator for testing."""
        from frontend.employee.control.monitoring_orchestrator import MonitoringOrchestrator, reset_monitoring_orchestrator
        
        reset_monitoring_orchestrator()
        
        mock_session_manager.require_session_ready.return_value = False  # Prevent auto-start of OCR
        
        with patch('frontend.employee.control.monitoring_orchestrator.get_session_manager', return_value=mock_session_manager):
            with patch('frontend.employee.control.monitoring_orchestrator.WindowTracker', return_value=mock_window_tracker):
                with patch('frontend.employee.control.monitoring_orchestrator.MonitoringAgent'):
                    with patch('frontend.employee.control.monitoring_orchestrator.get_notification_manager'):
                        with patch('frontend.employee.control.monitoring_orchestrator.get_blur_manager'):
                            with patch('frontend.employee.control.monitoring_orchestrator.get_false_positive_manager'):
                                with patch('frontend.employee.control.request_batcher.get_request_batcher') as mock_batcher:
                                    mock_batcher.return_value = MagicMock()
                                    orch = MonitoringOrchestrator(parent=None, tray_icon=None)
        
        yield orch
        
        if orch.loop_timer:
            orch.loop_timer.stop()
        if orch.settings_refresh_timer:
            orch.settings_refresh_timer.stop()
        if orch.queue_retry_timer:
            orch.queue_retry_timer.stop()
        reset_monitoring_orchestrator()
    
    def test_start_creates_loop_timer(self, orchestrator):
        """Test that start() creates loop timer."""
        with patch.object(orchestrator, '_load_config_from_backend', new_callable=AsyncMock):
            with patch('asyncio.create_task'):  # Prevent async issues
                with patch('frontend.employee.control.evidence_manager.get_evidence_manager'):
                    orchestrator.start()
        
        assert orchestrator.loop_timer is not None
        assert orchestrator.loop_running is True
    
    def test_start_creates_settings_timer(self, orchestrator):
        """Test that start() creates settings refresh timer."""
        with patch.object(orchestrator, '_load_config_from_backend', new_callable=AsyncMock):
            with patch('asyncio.create_task'):  # Prevent async issues
                with patch('frontend.employee.control.evidence_manager.get_evidence_manager'):
                    orchestrator.start()
        
        assert orchestrator.settings_refresh_timer is not None
    
    def test_start_creates_queue_retry_timer(self, orchestrator):
        """Test that start() creates queue retry timer."""
        with patch.object(orchestrator, '_load_config_from_backend', new_callable=AsyncMock):
            with patch('asyncio.create_task'):  # Prevent async issues
                with patch('frontend.employee.control.evidence_manager.get_evidence_manager'):
                    orchestrator.start()
        
        assert orchestrator.queue_retry_timer is not None
    
    def test_stop_clears_timers(self, orchestrator):
        """Test that stop() clears all timers."""
        with patch.object(orchestrator, '_load_config_from_backend', new_callable=AsyncMock):
            with patch('asyncio.create_task'):  # Prevent async issues
                with patch('frontend.employee.control.evidence_manager.get_evidence_manager'):
                    orchestrator.start()
        
        with patch('asyncio.create_task'):  # Prevent async issues during stop
            orchestrator.stop()
        
        assert orchestrator.loop_timer is None
        assert orchestrator.settings_refresh_timer is None
        assert orchestrator.queue_retry_timer is None
        assert orchestrator.loop_running is False
    
    def test_stop_clears_monitoring_state(self, orchestrator):
        """Test that stop() clears monitoring state."""
        # Set monitoring state directly (don't call start)
        orchestrator.monitoring_active = True
        orchestrator.current_trigger_type = "OCR_KEYWORD"
        orchestrator.current_trigger_value = "test"
        orchestrator.current_asset = {"hash_id": "test"}
        orchestrator.loop_running = True  # Pretend it was running
        
        with patch('asyncio.create_task'):  # Prevent async issues during stop
            orchestrator.stop()
        
        assert orchestrator.monitoring_active is False
        assert orchestrator.current_trigger_type is None
        assert orchestrator.current_trigger_value is None
        assert orchestrator.current_asset is None


class TestTrayStatusUpdate:
    """Test tray icon status updates."""
    
    @pytest.fixture
    def orchestrator(self, qapp, mock_session_manager, mock_window_tracker):
        """Create an orchestrator with mock tray icon."""
        from frontend.employee.control.monitoring_orchestrator import MonitoringOrchestrator, reset_monitoring_orchestrator
        
        reset_monitoring_orchestrator()
        
        mock_tray = MagicMock()
        
        with patch('frontend.employee.control.monitoring_orchestrator.get_session_manager', return_value=mock_session_manager):
            with patch('frontend.employee.control.monitoring_orchestrator.WindowTracker', return_value=mock_window_tracker):
                with patch('frontend.employee.control.monitoring_orchestrator.MonitoringAgent'):
                    with patch('frontend.employee.control.monitoring_orchestrator.get_notification_manager'):
                        with patch('frontend.employee.control.monitoring_orchestrator.get_blur_manager'):
                            with patch('frontend.employee.control.monitoring_orchestrator.get_false_positive_manager'):
                                with patch('frontend.employee.control.request_batcher.get_request_batcher') as mock_batcher:
                                    mock_batcher.return_value = MagicMock()
                                    orch = MonitoringOrchestrator(parent=None, tray_icon=mock_tray)
        
        yield orch, mock_tray
        
        if orch.loop_timer:
            orch.loop_timer.stop()
        if orch.settings_refresh_timer:
            orch.settings_refresh_timer.stop()
        if orch.queue_retry_timer:
            orch.queue_retry_timer.stop()
        reset_monitoring_orchestrator()
    
    def test_tray_status_active_when_monitoring(self, orchestrator):
        """Test tray shows 'active' when monitoring is active."""
        orch, mock_tray = orchestrator
        
        orch.monitoring_active = True
        orch.yolo_running = True
        orch.session_manager.require_session_ready.return_value = True
        
        orch._update_tray_status()
        
        mock_tray.update_status.assert_called_with("active")
    
    def test_tray_status_paused_when_ocr_only(self, orchestrator):
        """Test tray shows 'paused' when only OCR running."""
        orch, mock_tray = orchestrator
        
        orch.monitoring_active = False
        orch.yolo_running = False
        orch.ocr_running = True
        orch.session_manager.require_session_ready.return_value = True
        
        orch._update_tray_status()
        
        mock_tray.update_status.assert_called_with("paused")
    
    def test_tray_status_disabled_when_session_not_ready(self, orchestrator):
        """Test tray shows 'disabled' when session not ready."""
        orch, mock_tray = orchestrator
        
        orch.session_manager.require_session_ready.return_value = False
        
        orch._update_tray_status()
        
        mock_tray.update_status.assert_called_with("disabled")


class TestGlobalInstance:
    """Test global orchestrator instance."""
    
    def test_get_monitoring_orchestrator_returns_singleton(self, qapp):
        """Test that get_monitoring_orchestrator returns same instance."""
        from frontend.employee.control.monitoring_orchestrator import get_monitoring_orchestrator, reset_monitoring_orchestrator
        
        reset_monitoring_orchestrator()
        
        with patch('frontend.employee.control.monitoring_orchestrator.get_session_manager'):
            with patch('frontend.employee.control.monitoring_orchestrator.WindowTracker'):
                with patch('frontend.employee.control.monitoring_orchestrator.MonitoringAgent'):
                    with patch('frontend.employee.control.monitoring_orchestrator.get_notification_manager'):
                        with patch('frontend.employee.control.monitoring_orchestrator.get_blur_manager'):
                            with patch('frontend.employee.control.monitoring_orchestrator.get_false_positive_manager'):
                                with patch('frontend.employee.control.request_batcher.get_request_batcher') as mock_batcher:
                                    mock_batcher.return_value = MagicMock()
                                    orch1 = get_monitoring_orchestrator()
                                    orch2 = get_monitoring_orchestrator()
        
        assert orch1 is orch2
        
        # Safe cleanup
        if orch1.loop_timer:
            orch1.loop_timer.stop()
        if orch1.settings_refresh_timer:
            orch1.settings_refresh_timer.stop()
        if orch1.queue_retry_timer:
            orch1.queue_retry_timer.stop()
        reset_monitoring_orchestrator()

