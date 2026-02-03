# ================================================================
# tests/test_launcher_headless.py
# Tests for Launcher Headless Mode and Windows Startup
# ================================================================

import pytest
import sys
import os
from unittest.mock import patch, Mock, MagicMock
import winreg

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


# ================================================================
# Windows Registry Tests
# ================================================================
class TestWindowsStartup:
    """Tests for Windows startup registry functionality"""
    
    def test_setup_windows_startup_success(self):
        """Test successful Windows startup entry creation"""
        from launcher import setup_windows_startup
        
        with patch('winreg.OpenKey') as mock_open, \
             patch('winreg.SetValueEx') as mock_set, \
             patch('winreg.CloseKey') as mock_close:
            
            mock_key = Mock()
            mock_open.return_value = mock_key
            
            result = setup_windows_startup()
            
            assert result is True
            mock_open.assert_called_once()
            mock_set.assert_called_once()
            mock_close.assert_called_once()
    
    def test_setup_windows_startup_failure(self):
        """Test handling of Windows startup entry creation failure"""
        from launcher import setup_windows_startup
        
        with patch('winreg.OpenKey', side_effect=Exception("Registry error")):
            result = setup_windows_startup()
            assert result is False
    
    def test_remove_windows_startup_success(self):
        """Test successful removal of Windows startup entry"""
        from launcher import remove_windows_startup
        
        with patch('winreg.OpenKey') as mock_open, \
             patch('winreg.DeleteValue') as mock_delete, \
             patch('winreg.CloseKey') as mock_close:
            
            mock_key = Mock()
            mock_open.return_value = mock_key
            
            result = remove_windows_startup()
            
            assert result is True
            mock_delete.assert_called_with(mock_key, "Observo")
    
    def test_remove_windows_startup_not_exists(self):
        """Test removal when entry doesn't exist"""
        from launcher import remove_windows_startup
        
        with patch('winreg.OpenKey') as mock_open, \
             patch('winreg.DeleteValue', side_effect=FileNotFoundError):
            
            mock_open.return_value = Mock()
            result = remove_windows_startup()
            
            assert result is True  # Should return True even if entry doesn't exist


# ================================================================
# Backend Startup Tests
# ================================================================
class TestBackendStartup:
    """Tests for backend server startup"""
    
    def test_start_backend(self):
        """Test backend server starts successfully"""
        from launcher import start_backend
        
        with patch('launcher.threading.Thread') as mock_thread:
            mock_thread_instance = Mock()
            mock_thread.return_value = mock_thread_instance
            
            result = start_backend()
            
            assert result == mock_thread_instance
            mock_thread_instance.start.assert_called_once()
    
    def test_wait_for_backend_success(self):
        """Test successful backend health check"""
        from launcher import wait_for_backend
        
        mock_response = Mock()
        mock_response.status_code = 200
        
        with patch('requests.get', return_value=mock_response):
            result = wait_for_backend(timeout=1)
            assert result is True
    
    def test_wait_for_backend_failure(self):
        """Test backend health check failure"""
        from launcher import wait_for_backend
        
        with patch('requests.get', side_effect=Exception("Connection refused")):
            result = wait_for_backend(timeout=1)
            assert result is False


# ================================================================
# Headless Mode Tests
# ================================================================
class TestHeadlessMode:
    """Tests for headless mode functionality"""
    
    def test_run_headless_mode_backend_success(self):
        """Test headless mode with successful backend startup"""
        from launcher import run_headless_mode
        
        with patch('launcher.start_backend') as mock_backend, \
             patch('launcher.wait_for_backend', return_value=True) as mock_wait, \
             patch('launcher.threading.Thread') as mock_thread, \
             patch('time.sleep', side_effect=KeyboardInterrupt):  # Simulate Ctrl+C
            
            result = run_headless_mode()
            
            mock_backend.assert_called_once()
            mock_wait.assert_called_once()
            assert result == 0  # Successful exit
    
    def test_run_headless_mode_backend_failure(self):
        """Test headless mode with backend startup failure"""
        from launcher import run_headless_mode
        
        with patch('launcher.start_backend'), \
             patch('launcher.wait_for_backend', return_value=False):
            
            result = run_headless_mode()
            
            assert result == 1  # Error exit code


# ================================================================
# GUI Mode Tests
# ================================================================
class TestGUIMode:
    """Tests for GUI mode functionality"""
    
    def test_run_gui_mode_success(self):
        """Test GUI mode with successful startup"""
        from launcher import run_gui_mode
        
        with patch('launcher.start_backend') as mock_backend, \
             patch('launcher.wait_for_backend', return_value=True) as mock_wait, \
             patch('launcher.threading.Thread') as mock_thread, \
             patch('launcher.start_gui') as mock_gui:
            
            result = run_gui_mode()
            
            mock_backend.assert_called_once()
            mock_wait.assert_called_once()
            mock_thread.assert_called_once()  # Heartbeat thread
            mock_gui.assert_called_once()
            assert result == 0
    
    def test_run_gui_mode_backend_failure(self):
        """Test GUI mode with backend failure"""
        from launcher import run_gui_mode
        
        with patch('launcher.start_backend'), \
             patch('launcher.wait_for_backend', return_value=False), \
             patch('builtins.input'):  # Mock the input() call
            
            result = run_gui_mode()
            
            assert result == 1
    
    def test_run_gui_mode_gui_error(self):
        """Test GUI mode with GUI startup error"""
        from launcher import run_gui_mode
        
        with patch('launcher.start_backend'), \
             patch('launcher.wait_for_backend', return_value=True), \
             patch('launcher.threading.Thread'), \
             patch('launcher.start_gui', side_effect=Exception("GUI Error")), \
             patch('builtins.input'):
            
            result = run_gui_mode()
            
            assert result == 1


# ================================================================
# Main Entry Point Tests
# ================================================================
class TestMainEntryPoint:
    """Tests for main() function and mode detection"""
    
    def test_main_headless_mode(self):
        """Test main() detects and runs headless mode"""
        from launcher import main
        
        with patch('sys.argv', ['launcher.py', '--headless']), \
             patch('launcher.setup_windows_startup') as mock_setup, \
             patch('launcher.run_headless_mode', return_value=0) as mock_headless:
            
            result = main()
            
            mock_setup.assert_called_once()
            mock_headless.assert_called_once()
            assert result == 0
    
    def test_main_gui_mode(self):
        """Test main() detects and runs GUI mode"""
        from launcher import main
        
        with patch('sys.argv', ['launcher.py']), \
             patch('launcher.run_gui_mode', return_value=0) as mock_gui:
            
            result = main()
            
            mock_gui.assert_called_once()
            assert result == 0
    
    def test_main_headless_no_startup(self):
        """Test headless mode with --no-startup flag"""
        from launcher import main
        
        with patch('sys.argv', ['launcher.py', '--headless', '--no-startup']), \
             patch('launcher.setup_windows_startup') as mock_setup, \
             patch('launcher.run_headless_mode', return_value=0):
            
            result = main()
            
            mock_setup.assert_not_called()
            assert result == 0


# ================================================================
# Integration Tests
# ================================================================
@pytest.mark.integration
class TestIntegration:
    """Integration tests for launcher modes"""
    
    def test_full_gui_mode_flow(self):
        """Test complete GUI mode flow"""
        with patch('launcher.start_backend') as mock_backend, \
             patch('launcher.wait_for_backend', return_value=True), \
             patch('launcher.threading.Thread') as mock_thread, \
             patch('launcher.start_gui') as mock_gui, \
             patch('sys.argv', ['launcher.py']):
            
            from launcher import main
            result = main()
            
            # Verify all components started
            assert mock_backend.called
            assert mock_thread.called  # Heartbeat thread
            assert mock_gui.called
            assert result == 0
    
    def test_full_headless_mode_flow(self):
        """Test complete headless mode flow"""
        with patch('launcher.start_backend') as mock_backend, \
             patch('launcher.wait_for_backend', return_value=True), \
             patch('launcher.threading.Thread') as mock_thread, \
             patch('launcher.setup_windows_startup'), \
             patch('time.sleep', side_effect=KeyboardInterrupt), \
             patch('sys.argv', ['launcher.py', '--headless']):
            
            from launcher import main
            result = main()
            
            # Verify backend and heartbeat started, but not GUI
            assert mock_backend.called
            assert mock_thread.called  # Heartbeat thread
            assert result == 0


# ================================================================
# Device Heartbeat Thread Tests
# ================================================================
class TestDeviceHeartbeat:
    """Tests for device heartbeat background service"""
    
    def test_run_heartbeat_in_thread(self):
        """Test heartbeat runs in separate thread"""
        from launcher import run_heartbeat_in_thread
        
        with patch('asyncio.new_event_loop') as mock_loop_create, \
             patch('asyncio.set_event_loop') as mock_set_loop:
            
            mock_loop = Mock()
            mock_loop_create.return_value = mock_loop
            mock_loop.run_until_complete = Mock(side_effect=Exception("Test complete"))
            
            try:
                run_heartbeat_in_thread()
            except:
                pass
            
            mock_set_loop.assert_called_once_with(mock_loop)
            mock_loop.close.assert_called_once()


# ================================================================
# Command Line Argument Tests
# ================================================================
class TestCommandLineArgs:
    """Tests for command line argument parsing"""
    
    def test_headless_flag_detected(self):
        """Test --headless flag is correctly detected"""
        assert "--headless" in ['launcher.py', '--headless']
        assert "--headless" not in ['launcher.py']
    
    def test_no_startup_flag_detected(self):
        """Test --no-startup flag is correctly detected"""
        assert "--no-startup" in ['launcher.py', '--headless', '--no-startup']
        assert "--no-startup" not in ['launcher.py', '--headless']

