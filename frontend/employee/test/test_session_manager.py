"""
Tests for session_manager.py - Employee session and authentication.
"""
import pytest
from unittest.mock import MagicMock, patch, AsyncMock


class TestSessionManagerInit:
    """Test SessionManager initialization."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        
        manager = SessionManager()
        yield manager
        
        reset_session_manager()
    
    def test_initial_state(self, session_manager):
        """Test initial session state."""
        assert session_manager.logged_in is False
        assert session_manager.consent_granted is False
        assert session_manager.session_token is None
        assert session_manager.employee_profile is None
    
    def test_initial_consent_not_shown(self, session_manager):
        """Test that consent dialog hasn't been shown initially."""
        assert session_manager._consent_dialog_shown is False


class TestSessionState:
    """Test session state management."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        manager = SessionManager()
        yield manager
        reset_session_manager()
    
    def test_is_logged_in(self, session_manager):
        """Test is_logged_in getter."""
        session_manager.logged_in = True
        assert session_manager.is_logged_in() is True
        
        session_manager.logged_in = False
        assert session_manager.is_logged_in() is False
    
    def test_has_consent(self, session_manager):
        """Test has_consent getter."""
        session_manager.consent_granted = True
        assert session_manager.has_consent() is True
        
        session_manager.consent_granted = False
        assert session_manager.has_consent() is False
    
    def test_get_session_token(self, session_manager):
        """Test get_session_token getter."""
        session_manager.session_token = "test_token"
        assert session_manager.get_session_token() == "test_token"
    
    def test_get_employee_profile(self, session_manager):
        """Test get_employee_profile getter."""
        profile = {"user_id": "123", "email": "test@example.com"}
        session_manager.employee_profile = profile
        
        assert session_manager.get_employee_profile() == profile


class TestRequireSessionReady:
    """Test session readiness checking."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        manager = SessionManager()
        yield manager
        reset_session_manager()
    
    def test_not_ready_when_not_logged_in(self, session_manager):
        """Test session not ready when not logged in."""
        session_manager.logged_in = False
        session_manager.consent_granted = True
        
        assert session_manager.require_session_ready() is False
    
    def test_not_ready_when_no_consent(self, session_manager):
        """Test session not ready when consent not granted."""
        session_manager.logged_in = True
        session_manager.consent_granted = False
        
        assert session_manager.require_session_ready() is False
    
    def test_ready_when_logged_in_and_consent(self, session_manager):
        """Test session ready when logged in with consent."""
        session_manager.logged_in = True
        session_manager.consent_granted = True
        
        # Mock token manager to return non-expired
        with patch('frontend.employee.control.session_manager.TokenManager.is_access_token_expired', return_value=False):
            with patch('frontend.employee.control.session_manager.BaseClient') as mock_base:
                mock_base.TOKEN = "valid_token"
                
                result = session_manager.require_session_ready()
                
                assert result is True


class TestLogout:
    """Test logout functionality."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        manager = SessionManager()
        yield manager
        reset_session_manager()
    
    def test_logout_clears_state(self, session_manager):
        """Test that logout clears all session state."""
        # Set up logged in state
        session_manager.logged_in = True
        session_manager.consent_granted = True
        session_manager.session_token = "test_token"
        session_manager.employee_profile = {"user_id": "123"}
        session_manager._consent_dialog_shown = True
        
        # Mock external dependencies
        with patch('frontend.employee.control.session_manager.clear_tokens'):
            with patch('frontend.employee.control.session_manager.BaseClient') as mock_base:
                session_manager.logout()
        
        assert session_manager.logged_in is False
        assert session_manager.consent_granted is False
        assert session_manager.session_token is None
        assert session_manager.employee_profile is None
        assert session_manager._consent_dialog_shown is False
    
    def test_logout_clears_tokens(self, session_manager):
        """Test that logout clears stored tokens."""
        session_manager.logged_in = True
        
        with patch('frontend.employee.control.session_manager.clear_tokens') as mock_clear:
            with patch('frontend.employee.control.session_manager.BaseClient') as mock_base:
                session_manager.logout()
                
                mock_clear.assert_called_once()


class TestManualLogin:
    """Test manual login with email/password."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        manager = SessionManager()
        yield manager
        reset_session_manager()
    
    @pytest.mark.asyncio
    async def test_manual_login_invalid_email(self, session_manager):
        """Test manual login rejects invalid email."""
        result = await session_manager.manual_login("invalid_email", "password123")
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_manual_login_empty_email(self, session_manager):
        """Test manual login rejects empty email."""
        result = await session_manager.manual_login("", "password123")
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_manual_login_success(self, session_manager):
        """Test successful manual login."""
        # Mock backend response
        mock_response = {
            "status": "success",
            "token": "access_token_123",
            "refresh_token": "refresh_token_456",
            "requires_password_change": False
        }
        
        with patch.object(session_manager.backend, 'login_employee', new_callable=AsyncMock) as mock_login:
            mock_login.return_value = mock_response
            
            with patch('frontend.employee.control.session_manager.save_tokens'):
                with patch('frontend.employee.control.session_manager.BaseClient') as mock_base:
                    with patch.object(session_manager, '_fetch_employee_profile', new_callable=AsyncMock):
                        result = await session_manager.manual_login("test@example.com", "password123")
        
        assert result is True
        assert session_manager.logged_in is True
    
    @pytest.mark.asyncio
    async def test_manual_login_failed_credentials(self, session_manager, qapp):
        """Test manual login with wrong credentials."""
        mock_response = {
            "status": "error",
            "message": "Invalid credentials"
        }
        
        with patch.object(session_manager.backend, 'login_employee', new_callable=AsyncMock) as mock_login:
            mock_login.return_value = mock_response
            
            with patch('PyQt5.QtWidgets.QMessageBox.critical'):
                result = await session_manager.manual_login("test@example.com", "wrong_password")
        
        assert result is False
        assert session_manager.logged_in is False


class TestSilentLogin:
    """Test silent login with device name."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        manager = SessionManager()
        yield manager
        reset_session_manager()
    
    @pytest.mark.asyncio
    async def test_silent_login_success(self, session_manager):
        """Test successful silent login."""
        mock_response = {
            "status": "success",
            "token": "access_token_123",
            "refresh_token": "refresh_token_456",
            "requires_password_change": False
        }
        
        with patch.object(session_manager.backend, 'silent_login', new_callable=AsyncMock) as mock_login:
            mock_login.return_value = mock_response
            
            with patch('frontend.employee.control.session_manager.save_tokens'):
                with patch('frontend.employee.control.session_manager.BaseClient'):
                    with patch.object(session_manager, '_fetch_employee_profile', new_callable=AsyncMock):
                        result = await session_manager.silent_login()
        
        assert result is True
        assert session_manager.logged_in is True
    
    @pytest.mark.asyncio
    async def test_silent_login_failed(self, session_manager):
        """Test failed silent login."""
        mock_response = {
            "status": "error",
            "message": "Device not recognized"
        }
        
        with patch.object(session_manager.backend, 'silent_login', new_callable=AsyncMock) as mock_login:
            mock_login.return_value = mock_response
            
            result = await session_manager.silent_login()
        
        assert result is False
        assert session_manager.logged_in is False


class TestConsentDialog:
    """Test consent dialog flow."""
    
    @pytest.fixture
    def session_manager(self, qapp):
        """Create a session manager for testing."""
        from frontend.employee.control.session_manager import SessionManager, reset_session_manager
        
        reset_session_manager()
        manager = SessionManager()
        yield manager
        reset_session_manager()
    
    @pytest.mark.asyncio
    async def test_consent_already_granted(self, session_manager):
        """Test that already granted consent returns immediately."""
        session_manager.consent_granted = True
        
        result = await session_manager.show_consent_dialog()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_consent_already_shown(self, session_manager):
        """Test that already shown dialog returns current status."""
        session_manager._consent_dialog_shown = True
        session_manager.consent_granted = False
        
        result = await session_manager.show_consent_dialog()
        
        assert result is False


class TestGlobalInstance:
    """Test global session manager instance."""
    
    def test_get_session_manager_returns_singleton(self, qapp):
        """Test that get_session_manager returns same instance."""
        from frontend.employee.control.session_manager import get_session_manager, reset_session_manager
        
        reset_session_manager()
        
        manager1 = get_session_manager()
        manager2 = get_session_manager()
        
        assert manager1 is manager2
        
        reset_session_manager()
    
    def test_reset_session_manager(self, qapp):
        """Test that reset_session_manager clears instance."""
        from frontend.employee.control.session_manager import get_session_manager, reset_session_manager
        
        manager1 = get_session_manager()
        reset_session_manager()
        manager2 = get_session_manager()
        
        assert manager1 is not manager2
        
        reset_session_manager()

