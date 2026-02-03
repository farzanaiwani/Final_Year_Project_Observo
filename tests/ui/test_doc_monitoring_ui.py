"""
UI Integration Test: Document Monitoring Page
Tests document monitoring functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_doc_monitoring import DocumentMonitoringPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_doc_monitoring_page_loads(qapp):
    """Test that Document Monitoring page loads correctly"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to Document Monitoring (index 3)
        navigate_to_page(main_window, 3)
        await wait_for_page_load(0.8)
        
        # Verify Document Monitoring page is loaded
        UITestBase.verify_page_instance(main_window, DocumentMonitoringPage)
        
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "Doc monitoring should have logic handler"
        assert hasattr(current_page, 'ui'), "Doc monitoring should have UI components"
        
        print("[PASS] Document Monitoring page loaded successfully")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_doc_monitoring_tables_exist(qapp):
    """Test that document monitoring table exists"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 3)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for table view
        assert hasattr(current_page.ui, 'table_view'), "Should have table view"
        
        # Verify table has model
        model = current_page.ui.table_view.model()
        
        assert model is not None, "Table should have model"
        
        print("[OK] Document monitoring table exists and has model")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_doc_monitoring_action_buttons(qapp):
    """Test that action buttons are present"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 3)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for action buttons
        assert hasattr(current_page.ui, 'add_button'), "Should have add button"
        assert hasattr(current_page.ui, 'manage_exclusion_button'), "Should have manage exclusion button"
        assert hasattr(current_page.ui, 'filter_combo'), "Should have filter combo"
        assert hasattr(current_page.ui, 'search_bar'), "Should have search bar"
        
        print("[PASS] Document Monitoring has all action buttons")
        
    finally:
        main_window.close()
        auth_page.close()

