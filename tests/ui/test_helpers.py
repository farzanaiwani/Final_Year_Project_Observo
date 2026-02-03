"""
Shared UI Test Helpers for PyQt5 + FastAPI Integration Tests
Provides utilities for login, navigation, and async waiting
"""
import asyncio
from typing import Optional
from unittest.mock import patch, MagicMock
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication
from GUI.admin import AdminAuthPage, AdminAuthLogic
from GUI.main_window import AdminMainWindow
from backend.api_client.backend_admin_auth import BackendAuthAdmin


# Test admin credentials
TEST_ADMIN_EMAIL = "admin@example.com"
TEST_ADMIN_PASSWORD = "stringst"


async def ensure_test_admin_exists():
    """
    Ensure test admin exists. Try to register, ignore if already exists.
    Returns True if admin is ready (either created or already exists).
    """
    backend = BackendAuthAdmin()
    try:
        # Try to register
        response = await backend.register_admin(
            full_name="Test Admin",
            email=TEST_ADMIN_EMAIL,
            password=TEST_ADMIN_PASSWORD
        )
        # Success if registered or already exists
        return True
    except Exception as e:
        # Likely already exists, which is fine
        print(f"[Test Helper] Admin registration note: {e}")
        return True


async def login_admin(auth_page: AdminAuthPage) -> bool:
    """
    Perform login on AdminAuthPage using real backend authentication.
    
    Args:
        auth_page: AdminAuthPage instance
        
    Returns:
        bool: True if login successful
    """
    # Ensure test admin exists first
    await ensure_test_admin_exists()
    
    # Fill in credentials
    auth_page.ui.login_email.setText(TEST_ADMIN_EMAIL)
    auth_page.ui.login_password.setText(TEST_ADMIN_PASSWORD)
    
    # Process events to ensure UI is updated
    QApplication.processEvents()
    
    # Trigger login
    try:
        await auth_page.logic._handle_login_async()
    except Exception as e:
        print(f"[ERROR] Login error: {e}")
        return False
    
    # Wait for async operation with event processing
    for _ in range(10):  # Wait up to 2 seconds
        await asyncio.sleep(0.2)
        QApplication.processEvents()
        
        # Check if main window was created
        if hasattr(auth_page.logic, 'main_window') and auth_page.logic.main_window is not None:
            return True
    
    # If we get here, login failed - check feedback label
    if hasattr(auth_page.ui, 'feedback_label'):
        error_msg = auth_page.ui.feedback_label.text()
        if error_msg:
            print(f"[ERROR] Login failed: {error_msg}")
    
    return False


def open_main_window(auth_page: AdminAuthPage) -> Optional[AdminMainWindow]:
    """
    Get the main window instance after successful login.
    
    Args:
        auth_page: AdminAuthPage instance after login
        
    Returns:
        AdminMainWindow instance or None
    """
    if hasattr(auth_page.logic, 'main_window'):
        return auth_page.logic.main_window
    return None


def navigate_to_page(main_window: AdminMainWindow, page_index: int):
    """
    Navigate to a specific page by index in the sidebar.
    
    Args:
        main_window: AdminMainWindow instance
        page_index: Index of the page (0-8)
            0: Dashboard
            1: Users
            2: Application Monitoring
            3: Document Monitoring
            4: Manage OCR Keywords
            5: High-Risk Users
            6: Detection Logs
            7: Tickets
            8: Settings
    """
    # Select the sidebar row
    main_window.sidebar.setCurrentRow(page_index)
    
    # Process events to ensure page is loaded
    QApplication.processEvents()


async def wait_for_page_load(delay: float = 0.5):
    """
    Wait for async page loaders to complete.
    
    Args:
        delay: Time to wait in seconds (default 0.5)
    """
    await asyncio.sleep(delay)
    QApplication.processEvents()


def mock_boto3_s3():
    """
    Mock boto3 S3 client to avoid AWS calls in tests.
    Returns a context manager for patching.
    """
    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://mock-s3-url.com/test.jpg"
    mock_s3.put_object.return_value = {"ResponseMetadata": {"HTTPStatusCode": 200}}
    
    return patch('boto3.client', return_value=mock_s3)


class UITestBase:
    """Base class with common setup for UI tests"""
    
    @staticmethod
    async def setup_authenticated_admin(qapp):
        """
        Create and authenticate admin, return auth page and main window.
        
        Returns:
            tuple: (auth_page, main_window)
        """
        # Create auth page
        auth_page = AdminAuthPage()
        
        # Perform login
        success = await login_admin(auth_page)
        assert success, "Login should succeed"
        
        # Get main window
        main_window = open_main_window(auth_page)
        assert main_window is not None, "Main window should be created"
        
        # Wait for initialization
        await wait_for_page_load(0.5)
        
        return auth_page, main_window
    
    @staticmethod
    def verify_page_instance(main_window: AdminMainWindow, expected_class):
        """
        Verify that the current page is an instance of expected_class.
        
        Args:
            main_window: AdminMainWindow instance
            expected_class: Expected page class
        """
        current_widget = main_window.content_stack.currentWidget()
        assert isinstance(current_widget, expected_class), \
            f"Expected {expected_class.__name__}, got {type(current_widget).__name__}"

