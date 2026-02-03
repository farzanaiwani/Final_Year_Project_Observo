"""
UI Integration Test: Tickets Page
Tests ticket management functionality
"""
import pytest
import asyncio
from PyQt5.QtWidgets import QApplication
from GUI.admin_tickets import TicketsPage
from tests.ui.test_helpers import (
    UITestBase, navigate_to_page, wait_for_page_load, mock_boto3_s3
)


@pytest.mark.ui
@pytest.mark.asyncio
async def test_tickets_page_loads(qapp):
    """Test that Tickets page loads correctly"""
    # Mock S3 to avoid AWS calls
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            # Navigate to Tickets (index 7)
            navigate_to_page(main_window, 7)
            await wait_for_page_load(0.8)
            
            # Verify Tickets page is loaded
            UITestBase.verify_page_instance(main_window, TicketsPage)
            
            current_page = main_window.content_stack.currentWidget()
            assert hasattr(current_page, 'logic'), "Tickets page should have logic handler"
            assert hasattr(current_page, 'ui'), "Tickets page should have UI components"
            
            print("[PASS] Tickets page loaded successfully")
            
        finally:
            main_window.close()
            auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_tickets_table_displays(qapp):
    """Test that tickets table loads data"""
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            navigate_to_page(main_window, 7)
            await wait_for_page_load(1.0)
            
            current_page = main_window.content_stack.currentWidget()
            
            # Check for ticket view
            assert hasattr(current_page.ui, 'ticket_view'), "Should have tickets table"
            
            table = current_page.ui.ticket_view
            model = table.model()
            assert model is not None, "Table should have a model"
            
            # Check row count (can be 0 if no tickets)
            row_count = model.rowCount()
            assert row_count >= 0, "Table should have valid row count"
            
            print(f"[OK] Tickets table displays {row_count} tickets")
            
        finally:
            main_window.close()
            auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_tickets_detail_panel_exists(qapp):
    """Test that ticket detail panel exists"""
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            navigate_to_page(main_window, 7)
            await wait_for_page_load(0.8)
            
            current_page = main_window.content_stack.currentWidget()
            
            # Check for detail panel components
            assert hasattr(current_page.ui, 'detail_scroll_area'), "Should have detail scroll area"
            assert hasattr(current_page.ui, 'summary_group'), "Should have summary group"
            assert hasattr(current_page.ui, 'user_report'), "Should have user report text"
            assert hasattr(current_page.ui, 'conversation_history'), "Should have conversation history"
            
            print("[PASS] Tickets detail panel exists")
            
        finally:
            main_window.close()
            auth_page.close()


@pytest.mark.ui
@pytest.mark.asyncio
async def test_tickets_action_controls(qapp):
    """Test that ticket action controls exist"""
    with mock_boto3_s3():
        auth_page, main_window = await UITestBase.setup_authenticated_admin(qapp)
        
        try:
            navigate_to_page(main_window, 7)
            await wait_for_page_load(0.8)
            
            current_page = main_window.content_stack.currentWidget()
            
            # Check for action controls
            assert hasattr(current_page.ui, 'reply_input'), "Should have reply input"
            assert hasattr(current_page.ui, 'reply_button'), "Should have send reply button"
            
            print("[PASS] Tickets page has action controls")
            
        finally:
            main_window.close()
            auth_page.close()

