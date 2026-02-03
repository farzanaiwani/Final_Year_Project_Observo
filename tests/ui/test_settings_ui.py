"""
UI Integration Test: Settings Page
Tests settings management functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_settings import SettingsPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_settings_page_loads(qapp):
    """Test that Settings page loads correctly"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to Settings (index 8)
        navigate_to_page(main_window, 8)
        await wait_for_page_load(0.8)
        
        # Verify Settings page is loaded
        UITestBase.verify_page_instance(main_window, SettingsPage)
        
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "Settings page should have logic handler"
        assert hasattr(current_page, 'ui'), "Settings page should have UI components"
        
        print("[PASS] Settings page loaded successfully")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_settings_controls_exist(qapp):
    """Test that settings form controls exist"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 8)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for high-risk threshold slider
        assert hasattr(current_page.ui, 'horizontalSlider_6'), "Should have high-risk threshold slider"
        
        # Check for data retention slider
        assert hasattr(current_page.ui, 'horizontalSlider_5'), "Should have data retention slider"
        
        print("[PASS] Settings controls exist")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_settings_save_button_exists(qapp):
    """Test that save button exists"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 8)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for save button
        assert hasattr(current_page.ui, 'btnSaveChanges'), "Should have save settings button"
        assert hasattr(current_page.ui, 'btnResetDefaults'), "Should have reset defaults button"
        
        print("[PASS] Settings save button exists")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_settings_loads_current_values(qapp):
    """Test that settings page loads current values from backend"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 8)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Verify threshold slider is loaded (should be 1-5)
        threshold_value = current_page.ui.horizontalSlider_6.value()
        assert 1 <= threshold_value <= 5, "Threshold slider should have a valid value (1-5)"
        
        # Verify data retention slider is loaded (should be 1-5)
        retention_value = current_page.ui.horizontalSlider_5.value()
        assert 1 <= retention_value <= 5, "Data retention slider should have a valid value (1-5)"
        
        print(f"[OK] Settings loaded: threshold={threshold_value}, retention={retention_value}")
        
    finally:
        main_window.close()
        auth_page.close()

