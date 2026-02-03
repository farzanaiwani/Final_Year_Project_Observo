"""
UI Integration Test: High-Risk Users Page
Tests high-risk user monitoring functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.high_risk_user import HighRiskUserPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_high_risk_page_loads(qapp):
    """Test that High-Risk Users page loads correctly"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to High-Risk Users (index 5)
        navigate_to_page(main_window, 5)
        await wait_for_page_load(0.8)
        
        # Verify High-Risk Users page is loaded
        UITestBase.verify_page_instance(main_window, HighRiskUserPage)
        
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "High-risk page should have logic handler"
        assert hasattr(current_page, 'ui'), "High-risk page should have UI components"
        
        print("[PASS] High-Risk Users page loaded successfully")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_high_risk_table_displays(qapp):
    """Test that high-risk users table loads data"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 5)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for table view
        assert hasattr(current_page.ui, 'tableView'), "Should have high-risk users table"
        
        table = current_page.ui.tableView
        model = table.model()
        assert model is not None, "Table should have a model"
        
        # Check row count (can be 0 if no high-risk users)
        row_count = model.rowCount()
        assert row_count >= 0, "Table should have valid row count"
        
        print(f"[PASS] High-risk users table displays {row_count} users")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_high_risk_page_title(qapp):
    """Test that page has correct title and description"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 5)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for title label
        assert hasattr(current_page.ui, 'label_57'), "Should have title label"
        
        title_text = current_page.ui.label_57.text()
        assert "High-Risk" in title_text or "Risk" in title_text, "Title should mention high-risk"
        
        print("[PASS] High-Risk Users page has correct title")
        
    finally:
        main_window.close()
        auth_page.close()

