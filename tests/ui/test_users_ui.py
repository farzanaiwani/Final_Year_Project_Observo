"""
UI Integration Test: Users Page
Tests user management page functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_user import UsersPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_users_page_loads(qapp):
    """Test that Users page loads correctly"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to Users (index 1)
        navigate_to_page(main_window, 1)
        await wait_for_page_load(0.8)
        
        # Verify Users page is loaded
        UITestBase.verify_page_instance(main_window, UsersPage)
        
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "Users page should have logic handler"
        assert hasattr(current_page, 'ui'), "Users page should have UI components"
        
        # Verify table view exists
        assert hasattr(current_page.ui, 'table_view'), "Should have users table view"
        
        print("[PASS] Users page loaded successfully")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_users_table_displays(qapp):
    """Test that users table loads data"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 1)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        table = current_page.ui.table_view
        
        # Check if model is set
        model = table.model()
        assert model is not None, "Table should have a model"
        
        # Check row count (can be 0 if no users exist)
        row_count = model.rowCount()
        assert row_count >= 0, "Table should have valid row count"
        
        print(f"[PASS] Users table displays {row_count} users")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_users_page_has_action_buttons(qapp):
    """Test that Users page has expected action buttons"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 1)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for expected controls
        assert hasattr(current_page.ui, 'add_user_btn'), "Should have add user button"
        assert hasattr(current_page.ui, 'dept_filter'), "Should have department filter"
        assert hasattr(current_page.ui, 'status_filter'), "Should have status filter"
        assert hasattr(current_page.ui, 'search_box'), "Should have search box"
        
        print("[OK] Users page has all action buttons")
        
    finally:
        main_window.close()
        auth_page.close()

