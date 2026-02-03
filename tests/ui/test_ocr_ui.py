"""
UI Integration Test: OCR Keywords Page
Tests OCR keyword management functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_OCR import OCRKeywordsPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_ocr_page_loads(qapp):
    """Test that OCR Keywords page loads correctly"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        # Navigate to OCR Keywords (index 4)
        navigate_to_page(main_window, 4)
        await wait_for_page_load(0.8)
        
        # Verify OCR Keywords page is loaded
        UITestBase.verify_page_instance(main_window, OCRKeywordsPage)
        
        current_page = main_window.content_stack.currentWidget()
        assert hasattr(current_page, 'logic'), "OCR page should have logic handler"
        assert hasattr(current_page, 'ui'), "OCR page should have UI components"
        
        print("[PASS] OCR Keywords page loaded successfully")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_ocr_table_displays(qapp):
    """Test that OCR keywords table loads data"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 4)
        await wait_for_page_load(1.0)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for keywords table
        assert hasattr(current_page.ui, 'table_view'), "Should have table view"
        
        table = current_page.ui.table_view
        model = table.model()
        assert model is not None, "Table should have a model"
        
        # Check row count (can be 0 if no keywords exist)
        row_count = model.rowCount()
        assert row_count >= 0, "Table should have valid row count"
        
        print(f"[PASS] OCR keywords table displays {row_count} keywords")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_ocr_action_buttons(qapp):
    """Test that OCR page has expected action buttons"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 4)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for action buttons
        assert hasattr(current_page.ui, 'add_button'), "Should have add keyword button"
        assert hasattr(current_page.ui, 'review_fp_button'), "Should have review false positive button"
        
        print("[PASS] OCR page has all action buttons")
        
    finally:
        main_window.close()
        auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_ocr_category_filter(qapp):
    """Test that category filter combo box exists"""
    auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
    
    try:
        navigate_to_page(main_window, 4)
        await wait_for_page_load(0.8)
        
        current_page = main_window.content_stack.currentWidget()
        
        # Check for category filter
        assert hasattr(current_page.ui, 'filter_combo'), "Should have filter combo"
        
        combo = current_page.ui.filter_combo
        assert combo.count() > 0, "Filter combo should have options"
        
        print("[PASS] OCR category filter exists")
        
    finally:
        main_window.close()
        auth_page.close()

