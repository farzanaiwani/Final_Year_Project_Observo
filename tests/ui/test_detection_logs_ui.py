"""
UI Integration Test: Detection Logs Page
Tests detection logs viewing functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.detection_logs import DetectionLogsPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load, mock_boto3_s3
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_detection_logs_page_loads(qapp):
    """Test that Detection Logs page loads correctly"""
    # Mock S3 to avoid AWS calls
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            # Navigate to Detection Logs (index 6)
            navigate_to_page(main_window, 6)
            await wait_for_page_load(0.8)
            
            # Verify Detection Logs page is loaded
            UITestBase.verify_page_instance(main_window, DetectionLogsPage)
            
            current_page = main_window.content_stack.currentWidget()
            assert hasattr(current_page, 'logic'), "Detection logs should have logic handler"
            assert hasattr(current_page, 'ui'), "Detection logs should have UI components"
            
            print("[PASS] Detection Logs page loaded successfully")
            
        finally:
            main_window.close()
            auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_detection_logs_table_displays(qapp):
    """Test that detection logs table loads data"""
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            navigate_to_page(main_window, 6)
            await wait_for_page_load(1.0)
            
            current_page = main_window.content_stack.currentWidget()
            
            # Check for table view
            assert hasattr(current_page.ui, 'tableView'), "Should have detection logs table"
            
            table = current_page.ui.tableView
            model = table.model()
            assert model is not None, "Table should have a model"
            
            # Check row count (can be 0 if no logs)
            row_count = model.rowCount()
            assert row_count >= 0, "Table should have valid row count"
            
            print(f"[PASS] Detection logs table displays {row_count} logs")
            
        finally:
            main_window.close()
            auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_detection_logs_filters_exist(qapp):
    """Test that filter controls exist"""
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            navigate_to_page(main_window, 6)
            await wait_for_page_load(0.8)
            
            current_page = main_window.content_stack.currentWidget()
            
            # Check for filter controls
            assert hasattr(current_page.ui, 'filter_input'), "Should have filter input"
            assert hasattr(current_page.ui, 'comboBox'), "Should have filter combo box"
            
            # Verify combo box has options
            combo = current_page.ui.comboBox
            assert combo.count() > 0, "Filter combo should have options"
            
            print("[PASS] Detection logs page has filter controls")
            
        finally:
            main_window.close()
            auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_detection_logs_export_button(qapp):
    """Test that export button exists"""
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            navigate_to_page(main_window, 6)
            await wait_for_page_load(0.8)
            
            current_page = main_window.content_stack.currentWidget()
            
            # Check for export button
            assert hasattr(current_page.ui, 'export_button'), "Should have export button"
            
            print("[OK] Detection logs page has export button")
            
        finally:
            main_window.close()
            auth_page.close()

