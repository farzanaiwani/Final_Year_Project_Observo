"""
UI Integration Test: Application Monitoring Page
Tests application monitoring functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_application_monitoring import ApplicationMonitoringPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_app_monitoring_page_loads(qapp):
    """Test that Application Monitoring page loads correctly"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to Application Monitoring (index 2)
        navigate_to_page(main_window, 2)
        await wait_for_page_load(0.8)
        
        # Verify Application Monitoring page is loaded
        UITestBase.verify_page_instance(main_window, ApplicationMonitoringPage)
        
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "App monitoring should have logic handler"
        assert hasattr(current_page, 'ui'), "App monitoring should have UI components"
        
        print("[PASS] Application Monitoring page loaded successfully")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_app_monitoring_tables_exist(qapp):
    """Test that application monitoring table exists"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 2)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for table view
        assert hasattr(current_page.ui, 'table_view'), "Should have table view"
        
        # Verify table has model
        model = current_page.ui.table_view.model()
        
        assert model is not None, "Table should have model"
        
        print("[OK] Application monitoring table exists and has model")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_app_monitoring_action_buttons(qapp):
    """Test that action buttons are present"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 2)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for action buttons
        assert hasattr(current_page.ui, 'add_button'), "Should have add button"
        assert hasattr(current_page.ui, 'exclude_button'), "Should have exclude button"
        assert hasattr(current_page.ui, 'filter_combo'), "Should have filter combo"
        assert hasattr(current_page.ui, 'search_bar'), "Should have search bar"
        
        print("[PASS] Application Monitoring has all action buttons")
        
    finally:
        main_window.close()
        auth_page.close()

