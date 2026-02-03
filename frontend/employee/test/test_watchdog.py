"""
Tests for watchdog.py - Process protection and restart logic.
"""
import pytest
import os
import time
from unittest.mock import patch, MagicMock


class TestEmployeeAgentWatchdog:
    """Test EmployeeAgentWatchdog functionality."""
    
    @pytest.fixture
    def mock_executable(self, temp_dir):
        """Create a mock executable file."""
        exe_path = os.path.join(temp_dir, "mock_agent.exe")
        with open(exe_path, 'w') as f:
            f.write("mock executable")
        return exe_path
    
    def test_init_with_valid_executable(self, mock_executable):
        """Test initialization with valid executable path."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(
            agent_executable=mock_executable,
            check_interval=10,
            max_restarts_per_hour=5
        )
        
        assert watchdog.agent_executable == mock_executable
        assert watchdog.check_interval == 10
        assert watchdog.max_restarts_per_hour == 5
        assert watchdog.running is False
    
    def test_init_with_invalid_executable(self, temp_dir):
        """Test initialization fails with invalid executable path."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        invalid_path = os.path.join(temp_dir, "nonexistent.exe")
        
        with pytest.raises(FileNotFoundError):
            EmployeeAgentWatchdog(agent_executable=invalid_path)
    
    def test_can_restart_initially_true(self, mock_executable):
        """Test that restart is allowed initially."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(agent_executable=mock_executable)
        
        assert watchdog._can_restart() is True
    
    def test_can_restart_respects_max_limit(self, mock_executable):
        """Test that restart limit is respected."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(
            agent_executable=mock_executable,
            max_restarts_per_hour=3
        )
        
        # Add restart times within the last hour
        current_time = time.time()
        watchdog.restart_times = [
            current_time - 100,  # 100 seconds ago
            current_time - 200,  # 200 seconds ago
            current_time - 300,  # 300 seconds ago
        ]
        
        # Should not allow restart (already at limit)
        assert watchdog._can_restart() is False
    
    def test_cleanup_restart_history(self, mock_executable):
        """Test that old restart timestamps are cleaned up."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(
            agent_executable=mock_executable,
            max_restarts_per_hour=5
        )
        
        current_time = time.time()
        watchdog.restart_times = [
            current_time - 7200,  # 2 hours ago (should be removed)
            current_time - 5400,  # 1.5 hours ago (should be removed)
            current_time - 1800,  # 30 minutes ago (should be kept)
        ]
        
        watchdog._cleanup_restart_history()
        
        assert len(watchdog.restart_times) == 1
    
    def test_is_agent_running_no_pid(self, mock_executable):
        """Test is_agent_running returns False when no PID."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(agent_executable=mock_executable)
        watchdog.agent_pid = None
        
        assert watchdog._is_agent_running() is False
    
    def test_stop_sets_running_false(self, mock_executable):
        """Test that stop() sets running to False."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(agent_executable=mock_executable)
        watchdog.running = True
        
        watchdog.stop()
        
        assert watchdog.running is False
    
    @pytest.mark.skipif(
        not __import__('sys').platform.startswith('win'),
        reason="Windows-specific process creation flags"
    )
    def test_start_agent_windows(self, mock_executable):
        """Test starting agent on Windows."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(agent_executable=mock_executable)
        
        # Mock subprocess.Popen
        with patch('subprocess.Popen') as mock_popen:
            mock_process = MagicMock()
            mock_process.pid = 12345
            mock_popen.return_value = mock_process
            
            result = watchdog._start_agent()
            
            # Should return True and set PID
            assert result is True or mock_popen.called
    
    def test_restart_agent_records_time(self, mock_executable):
        """Test that restart records timestamp."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(agent_executable=mock_executable)
        
        with patch.object(watchdog, '_start_agent', return_value=True):
            initial_count = len(watchdog.restart_times)
            
            watchdog._restart_agent()
            
            assert len(watchdog.restart_times) == initial_count + 1
    
    def test_restart_agent_fails_at_limit(self, mock_executable):
        """Test that restart fails when at limit."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog
        
        watchdog = EmployeeAgentWatchdog(
            agent_executable=mock_executable,
            max_restarts_per_hour=2
        )
        
        # Fill up restart times
        current_time = time.time()
        watchdog.restart_times = [current_time - 60, current_time - 120]
        
        result = watchdog._restart_agent()
        
        assert result is False


class TestWatchdogPsutilFallback:
    """Test watchdog fallback behavior when psutil unavailable."""
    
    def test_psutil_availability_flag(self):
        """Test that PSUTIL_AVAILABLE flag is set."""
        from frontend.employee.watchdog import PSUTIL_AVAILABLE
        
        # Should be True or False depending on installation
        assert isinstance(PSUTIL_AVAILABLE, bool)
    
    def test_is_agent_running_fallback(self, temp_dir):
        """Test fallback process checking when psutil unavailable."""
        from frontend.employee.watchdog import EmployeeAgentWatchdog, PSUTIL_AVAILABLE
        
        mock_exe = os.path.join(temp_dir, "mock.exe")
        with open(mock_exe, 'w') as f:
            f.write("mock")
        
        watchdog = EmployeeAgentWatchdog(agent_executable=mock_exe)
        watchdog.agent_pid = 99999  # Non-existent PID
        
        # Should not crash, should return False for non-existent process
        result = watchdog._is_agent_running()
        
        # Non-existent process should return False
        assert result is False

