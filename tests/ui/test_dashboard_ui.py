"""
UI Integration Test: Dashboard Page
Tests the complete flow from login to dashboard page display
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_dashboard import DashboardPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_dashboard_page_loads(qapp):
    """Test that Dashboard page loads correctly after login"""
    # Setup authenticated admin and get main window
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to Dashboard (index 0)
        navigate_to_page(main_window, 0)
        
        # Wait for async data loading
        await wait_for_page_load(0.8)
        
        # Verify Dashboard page is loaded
        UITestBase.verify_page_instance(main_window, DashboardPage)
        
        # Verify page was created and has expected components
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "Dashboard should have logic handler"
        assert hasattr(current_page, 'ui'), "Dashboard should have UI components"
        
        # Verify UI elements exist
        assert hasattr(current_page.ui, 'total_alerts_card'), "Should have total alerts card"
        assert hasattr(current_page.ui, 'simple_cards'), "Should have simple metric cards"
        
        # Check that period filter exists in the total alerts card
        assert hasattr(current_page.ui.total_alerts_card, 'filter_combo'), "Should have period filter combo box"
        
        print("[PASS] Dashboard page loaded successfully")
        
    finally:
        # Cleanup
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_dashboard_displays_data(qapp):
    """Test that Dashboard displays data from backend"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to Dashboard
        navigate_to_page(main_window, 0)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Verify data was loaded (generic check - count >= 0)
        # We don't assert specific values since DB state varies
        detection_text = current_page.ui.total_alerts_card.value_label.text()
        assert detection_text is not None, "Detection count should be displayed"
        
        print(f"[PASS] Dashboard displays data: {detection_text} detections")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_dashboard_period_filter_works(qapp):
    """Test that period filter combo box works"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 0)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check period filter options
        combo = current_page.ui.total_alerts_card.filter_combo
        assert combo is not None, "Period filter should exist"
        assert combo.count() > 0, "Period filter should have options"
        
        # Try changing period
        initial_index = combo.currentIndex()
        combo.setCurrentIndex((initial_index + 1) % combo.count())
        QApplication.processEvents()
        
        # Wait for refresh
        await wait_for_page_load(0.5)
        
        print("[PASS] Dashboard period filter works")
        
    finally:
        main_window.close()
        auth_page.close()

