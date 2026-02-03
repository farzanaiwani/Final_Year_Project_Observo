# tests/test_admin_app_monitoring_ui.py
"""
End-to-end UI test (real backend):

Flow:
1. Ensure a test admin exists (via BackendAuthAdmin.register_admin).
2. Instantiate AdminAuthPage (login dialog).
3. Call the async login logic with real email/password.
4. Confirm AdminMainWindow is created.
5. Navigate to "Application Monitoring" page.
6. Force initial async load and verify data/model is usable.

⚠ Requirements:
- Backend FastAPI server must be running and reachable at the BASE_URL
  used by backend.api_client.backend_admin_auth / backend_app_monitoring.
- Database must be reachable and migrations already applied.
"""

import asyncio
import pytest
from PyQt5.QtWidgets import QApplication

from GUI.admin import AdminAuthPage, AdminAuthLogic
from GUI.main_window import AdminMainWindow
from GUI.admin_application_monitoring import ApplicationMonitoringPage, ApplicationMonitoringLogic
from backend.api_client.backend_admin_auth import BackendAuthAdmin


TEST_ADMIN_EMAIL = "admin@example.com"
TEST_ADMIN_PASSWORD = "stringst"
TEST_ADMIN_NAME = "UI Test Admin"


@pytest.fixture(scope="session")
def qapp():
    """
    Ensure there is exactly one QApplication for all UI tests.
    We do NOT call app.exec_(); we just need the Qt environment.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.mark.asyncio
async def test_admin_login_and_application_monitoring_ui(qapp):
    """
    Full UI + backend integration for:
      - Admin login (real API).
      - Opening AdminMainWindow.
      - Navigating to Application Monitoring page.
      - Loading data via BackendAppMonitoring and rendering into the table model.
    """

    # -------------------------------------------------------
    # 1) Ensure the test admin exists (idempotent)
    #    If the email already exists, we just ignore the error.
    # -------------------------------------------------------
    auth_client = BackendAuthAdmin()
    try:
        resp = await auth_client.register_admin(
            TEST_ADMIN_NAME,
            TEST_ADMIN_EMAIL,
            TEST_ADMIN_PASSWORD,
        )
        # We don't strictly care about exact status here; login will prove it.
        # Typical responses: {"status": "success", ...} or "email already exists".
    except Exception as e:
        # If registration fails because user exists or minor issues, we still
        # proceed to login below. If login fails, the test will fail clearly.
        print(f"[TEST-DEBUG] register_admin raised (ignored for now): {e}")

    # -------------------------------------------------------
    # 2) Open login dialog and perform REAL login (logic)
    # -------------------------------------------------------
    login_dialog = AdminAuthPage()
    login_logic: AdminAuthLogic = login_dialog.logic

    # Fill in login fields
    login_dialog.ui.login_email.setText(TEST_ADMIN_EMAIL)
    login_dialog.ui.login_password.setText(TEST_ADMIN_PASSWORD)

    # Call the async login handler directly (same as clicking Login button)
    await login_logic._handle_login_async()

    # Login success is indicated by:
    # - AdminMainWindow instance being created on logic
    # - Dialog being accepted (instead of showing error)
    assert hasattr(login_logic, "main_window"), "Login failed: main_window was not created."
    main_window = login_logic.main_window
    assert isinstance(main_window, AdminMainWindow), "main_window is not AdminMainWindow."

    # -------------------------------------------------------
    # 3) Navigate to "Application Monitoring" page
    # -------------------------------------------------------
    # From PAGE_CONFIG in AdminMainWindow:
    # 0: Dashboard
    # 1: Users
    # 2: Application Monitoring   <-- index we want
    # 3: Document Monitoring
    # 4: Manage OCR Keywords
    # 5: High-Risk Users
    # 6: Detection Logs
    # 7: Tickets
    # 8: Settings

    target_index = 2  # "Application Monitoring"
    main_window._on_page_changed(target_index)

    assert target_index in main_window.page_instances, (
        "Application Monitoring page was not created by _on_page_changed."
    )
    app_page = main_window.page_instances[target_index]
    assert isinstance(app_page, ApplicationMonitoringPage), (
        "page_instances[target_index] is not ApplicationMonitoringPage."
    )

    logic: ApplicationMonitoringLogic = app_page.logic

    # -------------------------------------------------------
    # 4) Force initial async load (bypassing QTimer.singleShot)
    # -------------------------------------------------------
    await logic._initial_load_async()

    # At this point, BackendAppMonitoring.fetch_apps() should have been called
    # and normalized into logic.full_data and the model.
    assert isinstance(logic.full_data, list), "full_data is not a list after _initial_load_async()."

    # The table model should be in a consistent state (even if the list is empty).
    row_count = logic.model.rowCount()
    col_count = logic.model.columnCount()
    assert col_count >= 5, "Expected at least 5 columns in ApplicationMonitoringTableModel."

    # If there is at least one row, verify the normalized keys exist.
    if logic.full_data:
        sample = logic.full_data[0]
        for key in ("hash_id", "name", "category", "path", "blurring", "last_updated"):
            assert key in sample, f"Missing expected key '{key}' in normalized app row."

    # If we got here, UI + backend are wired correctly for this page.
    print(
        f"[TEST] Application Monitoring UI OK — rows: {row_count}, columns: {col_count}, "
        f"full_data_len: {len(logic.full_data)}"
    )
