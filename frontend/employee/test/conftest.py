"""
Shared test fixtures and utilities for employee agent tests.
This file is automatically discovered by pytest.
"""
import pytest
import asyncio
import sys
import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, AsyncMock
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QImage
from qasync import QEventLoop

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))


# ======================================================
# QAPPLICATION FIXTURE
# ======================================================

@pytest.fixture(scope="session")
def qapp():
    """Provides a QApplication with qasync event loop for all tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    
    # Create and set qasync event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    yield app
    
    # Cleanup
    app.processEvents()
    try:
        loop.close()
    except:
        pass


# ======================================================
# TEMP DIRECTORY FIXTURE
# ======================================================

@pytest.fixture
def temp_dir():
    """Provides a temporary directory for test files."""
    temp_path = tempfile.mkdtemp()
    yield temp_path
    shutil.rmtree(temp_path, ignore_errors=True)


# ======================================================
# MOCK IMAGE FIXTURES
# ======================================================

@pytest.fixture
def dummy_webcam_frame():
    """Create a dummy QImage for webcam frame (640x480 RGB)."""
    image = QImage(640, 480, QImage.Format_RGB888)
    image.fill(0x808080)  # Gray color
    return image


@pytest.fixture
def dummy_screenshot():
    """Create a dummy QImage for full-screen screenshot (1920x1080 RGB)."""
    image = QImage(1920, 1080, QImage.Format_RGB888)
    image.fill(0xFFFFFF)  # White color
    return image


@pytest.fixture
def dummy_phone_frame():
    """Create a dummy QImage with phone-like object (for YOLO testing)."""
    image = QImage(640, 480, QImage.Format_RGB888)
    # Fill with pattern that might trigger phone detection
    # In real tests, this would be a frame with actual phone
    image.fill(0x000000)  # Black background
    return image


# ======================================================
# MOCK SESSION MANAGER FIXTURE
# ======================================================

@pytest.fixture
def mock_session_manager():
    """Create a mock session manager with logged-in state."""
    mock = MagicMock()
    mock.logged_in = True
    mock.consent_granted = True
    mock.session_token = "mock_access_token_123"
    mock.employee_profile = {
        "user_id": "test_user_123",
        "device_name": "TEST-PC",
        "profile_id": 1,
        "email": "test_employee@example.com"
    }
    mock.require_session_ready.return_value = True
    mock.get_employee_profile.return_value = mock.employee_profile
    return mock


# ======================================================
# MOCK WINDOW TRACKER FIXTURE
# ======================================================

@pytest.fixture
def mock_window_tracker():
    """Create a mock window tracker."""
    mock = MagicMock()
    mock.get_active_window_info.return_value = {
        "hash_id": "test_hash_123",
        "window_title": "Test Application",
        "file_path": "C:\\Test\\app.exe",
        "process_name": "test_app.exe",
        "asset_type": "APPLICATION"
    }
    return mock


# ======================================================
# MOCK BACKEND CLIENT FIXTURE
# ======================================================

@pytest.fixture
def mock_backend_client():
    """Create a mock backend API client."""
    mock = MagicMock()
    mock.login_employee = AsyncMock(return_value={
        "status": "success",
        "token": "mock_access_token",
        "refresh_token": "mock_refresh_token",
        "requires_password_change": False
    })
    mock.silent_login = AsyncMock(return_value={
        "status": "success",
        "token": "mock_access_token",
        "refresh_token": "mock_refresh_token",
        "requires_password_change": False
    })
    return mock


# ======================================================
# MOCK YOLO MODEL FIXTURE
# ======================================================

@pytest.fixture
def mock_yolo_model():
    """Create a mock YOLO model."""
    mock = MagicMock()
    
    # Mock predict method to return detection results
    def mock_predict(frame, verbose=False):
        # Return mock detection results
        # Format: [x1, y1, x2, y2, confidence, class]
        # Class 0 = phone (in COCO dataset, but we use custom model)
        results = MagicMock()
        results.boxes = MagicMock()
        results.boxes.xyxy = [[100, 100, 200, 200]]  # Bounding box
        results.boxes.conf = [0.85]  # Confidence
        results.boxes.cls = [0]  # Class (phone)
        return [results]
    
    mock.predict = mock_predict
    return mock


# ======================================================
# MOCK OCR ENGINE FIXTURE
# ======================================================

@pytest.fixture
def mock_ocr_engine():
    """Create a mock OCR engine (pytesseract)."""
    mock = MagicMock()
    mock.image_to_string.return_value = "confidential salary information"
    return mock


# ======================================================
# MOCK WEBCAM FIXTURE
# ======================================================

@pytest.fixture
def mock_webcam():
    """Create a mock webcam (cv2.VideoCapture)."""
    mock = MagicMock()
    mock.isOpened.return_value = True
    mock.read.return_value = (True, None)  # (ret, frame)
    return mock


# ======================================================
# MOCK HTTP CLIENT FIXTURE
# ======================================================

@pytest.fixture
def mock_http_client():
    """Create a mock HTTP client for API calls."""
    mock = AsyncMock()
    mock.put = AsyncMock(return_value=MagicMock(status_code=200))
    mock.post = AsyncMock(return_value=MagicMock(status_code=200))
    mock.get = AsyncMock(return_value=MagicMock(status_code=200))
    return mock


# ======================================================
# TEST TOKEN STORAGE FIXTURE
# ======================================================

@pytest.fixture
def test_token_storage(temp_dir):
    """Provides a test token storage directory."""
    # Patch token storage to use temp directory
    original_get_token_directory = None
    try:
        from frontend.employee.utils import token_storage
        original_get_token_directory = token_storage.get_token_directory
        
        def mock_get_token_directory():
            return temp_dir
        
        token_storage.get_token_directory = mock_get_token_directory
        yield temp_dir
    finally:
        if original_get_token_directory:
            token_storage.get_token_directory = original_get_token_directory


# ======================================================
# TEST DATABASE FIXTURE
# ======================================================

@pytest.fixture
def test_queue_db(temp_dir):
    """Provides a test SQLite queue database."""
    db_path = os.path.join(temp_dir, "test_queue.db")
    yield db_path
    # Cleanup handled by temp_dir fixture


# ======================================================
# ENVIRONMENT VARIABLES FIXTURE
# ======================================================

@pytest.fixture
def mock_env_vars(monkeypatch):
    """Set up mock environment variables for testing."""
    monkeypatch.setenv("BACKEND_BASE_URL", "http://127.0.0.1:8001")
    monkeypatch.setenv("LOCALAPPDATA", tempfile.gettempdir())


# ======================================================
# ASYNC TEST HELPER
# ======================================================

@pytest.fixture
def event_loop():
    """Create an event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ======================================================
# TEST DATA FIXTURES
# ======================================================

@pytest.fixture
def test_employee_credentials():
    """Standard test employee credentials."""
    return {
        "email": "test_employee@example.com",
        "password": "testpassword123",
        "device_name": "TEST-PC"
    }


@pytest.fixture
def test_detection_context():
    """Sample detection context for testing."""
    return {
        "trigger_type": "OCR_KEYWORD",
        "trigger_value": "confidential",
        "asset_name": "Test Document",
        "asset_type": "DOCUMENT",
        "hash_id": "test_hash_123",
        "window_title": "Test Application"
    }


@pytest.fixture
def test_ocr_keywords():
    """Sample OCR keywords for testing."""
    return [
        {
            "keyword_id": 1,
            "keyword_text": "confidential",
            "is_active": True
        },
        {
            "keyword_id": 2,
            "keyword_text": "salary",
            "is_active": True
        }
    ]


@pytest.fixture
def test_monitored_apps():
    """Sample monitored applications for testing."""
    return [
        {
            "app_id": 1,
            "app_name": "Test App",
            "file_path": "C:\\Test\\app.exe",
            "hash_id": "test_hash_123"
        }
    ]


@pytest.fixture
def test_excluded_hashes():
    """Sample excluded asset hashes for testing."""
    return {"excluded_hash_1", "excluded_hash_2"}



