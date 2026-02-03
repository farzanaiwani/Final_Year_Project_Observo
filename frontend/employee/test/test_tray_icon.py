"""
Tests for employee_tray.py - Read-only tray icon for status display.
"""
import pytest
from unittest.mock import MagicMock, patch


class TestEmployeeTrayIcon:
    """Test EmployeeTrayIcon functionality."""
    
    @pytest.fixture
    def tray_icon(self, qapp):
        """Create a tray icon for testing."""
        from frontend.employee.tray.employee_tray import EmployeeTrayIcon
        
        icon = EmployeeTrayIcon(parent=None)
        yield icon
        
        # Cleanup
        icon.hide()
    
    def test_initial_status_disabled(self, tray_icon):
        """Test that initial status is 'disabled'."""
        assert tray_icon.current_status == "disabled"
    
    def test_update_status_active(self, tray_icon):
        """Test updating status to 'active'."""
        tray_icon.update_status("active")
        
        assert tray_icon.current_status == "active"
    
    def test_update_status_paused(self, tray_icon):
        """Test updating status to 'paused'."""
        tray_icon.update_status("paused")
        
        assert tray_icon.current_status == "paused"
    
    def test_update_status_error(self, tray_icon):
        """Test updating status to 'error'."""
        tray_icon.update_status("error")
        
        assert tray_icon.current_status == "error"
    
    def test_update_status_invalid_defaults_to_disabled(self, tray_icon):
        """Test that invalid status defaults to 'disabled'."""
        tray_icon.update_status("invalid_status")
        
        assert tray_icon.current_status == "disabled"
    
    def test_set_orchestrator(self, tray_icon):
        """Test setting orchestrator reference."""
        mock_orchestrator = MagicMock()
        
        tray_icon.set_orchestrator(mock_orchestrator)
        
        assert tray_icon._orchestrator == mock_orchestrator
    
    def test_set_session_manager(self, tray_icon):
        """Test setting session manager reference."""
        mock_session = MagicMock()
        
        tray_icon.set_session_manager(mock_session)
        
        assert tray_icon._session_manager == mock_session
    
    def test_tooltip_updates_with_status(self, tray_icon):
        """Test that tooltip updates when status changes."""
        tray_icon.update_status("active")
        tooltip = tray_icon.toolTip()
        
        assert "active" in tooltip.lower()
    
    def test_menu_created(self, tray_icon):
        """Test that context menu is created."""
        menu = tray_icon.contextMenu()
        
        assert menu is not None
    
    def test_status_action_readonly(self, tray_icon):
        """Test that status action is read-only (disabled)."""
        assert tray_icon.status_action is not None
        assert tray_icon.status_action.isEnabled() is False
    
    def test_icons_created_for_all_statuses(self, tray_icon):
        """Test that icons exist for all status values."""
        expected_statuses = ["active", "paused", "disabled", "error"]
        
        for status in expected_statuses:
            assert status in tray_icon._icons
            assert tray_icon._icons[status] is not None
    
    def test_reauth_without_session_manager(self, tray_icon, qapp):
        """Test re-authentication shows warning when no session manager."""
        tray_icon._session_manager = None
        
        with patch('PyQt5.QtWidgets.QMessageBox.warning') as mock_warning:
            tray_icon._on_reauth()
            
            # Should show warning
            mock_warning.assert_called_once()
    
    def test_reauth_calls_logout(self, tray_icon, qapp):
        """Test re-authentication calls logout on session manager."""
        mock_session = MagicMock()
        tray_icon.set_session_manager(mock_session)
        
        with patch('PyQt5.QtWidgets.QMessageBox.information'):
            tray_icon._on_reauth()
            
            mock_session.logout.assert_called_once()
    
    def test_quit_with_confirmation(self, tray_icon, qapp):
        """Test quit shows confirmation dialog."""
        with patch('PyQt5.QtWidgets.QMessageBox.question') as mock_question:
            from PyQt5.QtWidgets import QMessageBox
            mock_question.return_value = QMessageBox.No  # User cancels
            
            tray_icon._on_quit()
            
            mock_question.assert_called_once()
    
    def test_quit_confirmed_stops_orchestrator(self, tray_icon, qapp):
        """Test that confirmed quit stops orchestrator."""
        mock_orchestrator = MagicMock()
        tray_icon.set_orchestrator(mock_orchestrator)
        
        with patch('PyQt5.QtWidgets.QMessageBox.question') as mock_question:
            from PyQt5.QtWidgets import QMessageBox
            mock_question.return_value = QMessageBox.Yes
            
            with patch('PyQt5.QtWidgets.QApplication.quit'):
                tray_icon._on_quit()
                
                mock_orchestrator.stop.assert_called_once()

