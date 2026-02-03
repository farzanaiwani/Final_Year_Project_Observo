# ======================================================
# frontend/employee/employee_agent_launcher.py
# Employee Agent Launcher
# Main entry point for the employee agent executable
# ======================================================
import sys
import os

# Apply nest_asyncio once to allow nested event loops (fixes anyio/qasync conflict)
import nest_asyncio
nest_asyncio.apply()

import asyncio
import httpx
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon, QMessageBox
from qasync import QEventLoop
from frontend.employee.utils.thread_debug import log_qobject_thread

# Add project root to path if needed
if __name__ == "__main__":
    # Ensure we can import from project root
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

# Import after path setup
from PyQt5.QtWidgets import QApplication
from frontend.employee.tray.employee_tray import EmployeeTrayIcon
from frontend.employee.control.session_manager import get_session_manager
from frontend.employee.control.monitoring_orchestrator import get_monitoring_orchestrator
from frontend.employee.control.notification_manager import get_notification_manager
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)


def check_backend_health(timeout=3):
    """
    Check if backend server is running and reachable.
    Uses a more thorough check to ensure the backend is actually responding.
    
    Returns:
        tuple: (is_running: bool, url: str or None) - URL of the running backend, or None if not found
    """
    candidates = [
        "http://127.0.0.1:8001",
        "http://127.0.0.1:8000",
    ]
    
    for url in candidates:
        try:
            with httpx.Client(trust_env=False, timeout=timeout) as client:
                # Try health endpoint first (most reliable)
                try:
                    r = client.get(f"{url}/health", timeout=timeout)
                    if r.status_code == 200:
                        # Verify it's actually our backend by checking the response
                        try:
                            data = r.json()
                            if data.get("status") == "ok":
                                logger.info(f"Backend health check passed: {url}")
                                return True, url
                        except:
                            # If JSON parsing fails, still accept 200 status
                            logger.info(f"Backend health check passed (200 OK): {url}")
                            return True, url
                except httpx.ConnectError:
                    logger.debug(f"Backend not reachable at {url} (connection refused)")
                    continue
                except httpx.TimeoutException:
                    logger.debug(f"Backend check timeout at {url}")
                    continue
                except Exception as e:
                    logger.debug(f"Health check error at {url}: {e}")
                    # Continue to try other endpoints
                    pass
                
                # If health endpoint doesn't work, try employee auth endpoint (just to check connectivity)
                try:
                    r = client.get(f"{url}/employee/auth/profile", timeout=timeout)
                    # We don't care about the status code, just that we got a response (not a connection error)
                    if r.status_code in [200, 401, 403]:  # Any response means server is running
                        logger.info(f"Backend is reachable (via auth endpoint): {url}")
                        return True, url
                except httpx.ConnectError:
                    continue
                except httpx.TimeoutException:
                    continue
                except:
                    # Got a response (even if error), server is running
                    logger.info(f"Backend is reachable (via auth endpoint): {url}")
                    return True, url
        except httpx.ConnectError:
            continue
        except Exception as e:
            logger.debug(f"Backend check error for {url}: {e}")
            continue
    
    logger.warning("Backend server not found on ports 8000 or 8001")
    return False, None


def check_multiple_monitors():
    """
    Check if multiple monitors are detected.
    
    Returns:
        bool: True if multiple monitors detected, False otherwise
    """
    try:
        screens = QApplication.screens()
        screen_count = len(screens) if screens else 0
        return screen_count > 1
    except Exception as e:
        logger.error(f"Error checking monitors: {e}", exc_info=True)
        return False


async def initialize_agent_async(tray_icon, app, session_manager):
    """
    Initialize employee agent: session → tray icon.
    Orchestrator will be created separately after the event loop is running.
    
    Args:
        tray_icon: EmployeeTrayIcon instance
        app: QApplication instance
        session_manager: SessionManager instance (already created)
    """
    try:
        logger.info("Initializing employee agent...")
        
        # Check for multiple monitors and show notification if detected
        if check_multiple_monitors():
            logger.info("Multiple monitors detected - showing informational message")
            notification_manager = get_notification_manager(parent=None)
            notification_manager.show_info(
                "Multiple displays detected. Your primary display is configured as your designated work area. Please use your primary display for all work activities."
            )
        
        # Initialize session (login + consent)
        session_ready = await session_manager.initialize_session()
        
        if not session_ready:
            logger.warning("Session not ready - agent will not start monitoring")
            tray_icon.update_status("disabled")
            return
        
        logger.info("Session ready - orchestrator will start after event loop is active")
        
        logger.info("Employee agent initialized (orchestrator will start separately)")
        
    except Exception as e:
        logger.error(f"Error initializing employee agent: {e}", exc_info=True)
        tray_icon.update_status("error")


# Global reference to keep QApplication alive
_global_qapp_reference = None


def create_qapplication():
    """Create QApplication with lifetime protection"""
    global _global_qapp_reference
    
    # Check if already exists
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    
    # CRITICAL: Store in global to prevent garbage collection
    _global_qapp_reference = app
    
    # CRITICAL: Prevent QApplication from quitting prematurely
    app.setQuitOnLastWindowClosed(False)
    
    logger.critical(f"[QAPP-LIFETIME] QApplication created and protected: {hex(id(app))}")
    
    return app


def install_qapp_lifetime_monitor(app):
    """Install monitoring to detect QApplication destruction"""
    original_quit = app.quit
    
    def monitored_quit():
        import traceback
        logger.critical("[QAPP-LIFETIME] ⚠️ QApplication.quit() called!")
        logger.critical(f"[QAPP-LIFETIME] Stack:\n{''.join(traceback.format_stack())}")
        original_quit()
    
    app.quit = monitored_quit
    logger.critical("[QAPP-LIFETIME] Quit monitor installed")


def main():
    """
    Main entry point for employee agent.
    Launches the PyQt5 application with tray icon and monitoring orchestrator.
    """
    # Create QApplication with lifetime protection
    import signal
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = create_qapplication()
    app.setApplicationName("Observo Employee Agent")
    
    # Install quit monitor to detect premature shutdown
    install_qapp_lifetime_monitor(app)
    
    # Log the main GUI thread identity once
    main_thread = app.thread()
    logger.info(f"[THREAD-MAP] MAIN GUI THREAD: {hex(id(main_thread))}")
    
    # Check if system tray is available
    if not QSystemTrayIcon.isSystemTrayAvailable():
        logger.error("System tray is not available on this system")
        logger.error("System tray is not available. Please ensure your system supports tray icons.")
        return 1
    
    # Check if backend server is running
    logger.info("Checking backend server connectivity...")
    backend_running, backend_url = check_backend_health()
    if not backend_running:
        logger.error("Backend server is not running")
        error_msg = (
            "Backend server is not running!\n\n"
            "The employee agent requires the backend API server to be running.\n\n"
            "Please start the backend server first:\n"
            "  uvicorn backend.main_api:app --host 127.0.0.1 --port 8000\n\n"
            "Or if using port 8001:\n"
            "  uvicorn backend.main_api:app --host 127.0.0.1 --port 8001\n\n"
            "The application will continue, but login will fail until the backend is started."
        )
        QMessageBox.warning(
            None,
            "Backend Server Not Running",
            error_msg
        )
        logger.warning("Continuing despite backend not running - user will see connection errors on login")
    else:
        logger.info(f"Backend server is running at: {backend_url}")
        # Set the detected backend URL as environment variable so API clients use it
        import os
        os.environ["API_BASE_URL"] = backend_url
        logger.info(f"Set API_BASE_URL environment variable to: {backend_url}")
        
        # Also set the detected URL in the backend_employee_auth module directly
        # This ensures it's used even if the module was already imported
        try:
            from backend.api_client.backend_employee_auth import set_detected_backend_url
            set_detected_backend_url(backend_url)
            logger.info(f"Set detected backend URL in backend_employee_auth module to: {backend_url}")
        except Exception as e:
            logger.warning(f"Could not set detected backend URL in module: {e}")
    
    # Create and set the qasync event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    try:
        # Create all objects AFTER QApplication is created
        logger.info("Creating session manager...")
        session_manager = get_session_manager()
        
        # REMOVE orchestrator creation here.
        # It must happen AFTER the async event loop is running.
        logger.info("Delaying orchestrator creation until async loop starts...")
        
        logger.info("Creating tray icon...")
        tray_icon = EmployeeTrayIcon()
        
        # Link objects (orchestrator will be linked later)
        tray_icon.set_session_manager(session_manager)
        
        # Store tray icon in QApplication for global access
        app._observo_tray_icon = tray_icon
        
        tray_icon.show()
        logger.info("Tray icon created and shown")
        
        # NOTE:
        # We intentionally NO LONGER call monitoring_agent.dispose() on app exit.
        # dispose() performs async cleanup and can be triggered while the event loop
        # is not in a safe state, which was causing:
        #   - "Event loop not running — cannot create task"
        #   - and leaving the MonitoringAgent in a disposed state
        # When that happened during startup, later calls to start_yolo()
        # would log "start_yolo called but YOLO already running or agent disposed"
        #
        # The OS/process teardown will clean up resources on exit, which is safer
        # than half-running async cleanup at the wrong time.
        
        # Run the event loop with initialization
        with loop:
            # Run initialization to completion first, then start the loop
            try:
                loop.run_until_complete(initialize_agent_async(tray_icon, app, session_manager))
            except Exception as init_error:
                logger.error(f"Initialization error: {init_error}", exc_info=True)
                tray_icon.update_status("error")
            
            # Create orchestrator *after* async loop is fully active
            async def start_orchestrator_after_loop():
                logger.critical("[L1 FIX] Creating orchestrator AFTER event loop is running")
                orch = get_monitoring_orchestrator()
                
                # Link orchestrator to tray icon
                orch.tray_icon = tray_icon
                tray_icon.set_orchestrator(orch)
                app._keep_alive = orch  # Python ref to prevent GC
                
                # Verify QApplication reference
                logger.critical(f"[MAIN] QApplication: {hex(id(app))}")
                logger.critical(f"[MAIN] Orchestrator: {hex(id(orch))}")
                logger.critical(f"[MAIN] app._observo_orchestrator exists: {hasattr(app, '_observo_orchestrator')}")
                
                orch.start()
                logger.critical("[L1 FIX] Orchestrator successfully started after loop started")
            
            # Schedule orchestrator creation to run once loop is running
            # Use call_soon to ensure it executes after run_forever() starts
            def schedule_orchestrator_start():
                try:
                    loop.create_task(start_orchestrator_after_loop())
                except Exception as e:
                    logger.error(f"[L1 FIX] Failed to schedule orchestrator start: {e}", exc_info=True)
            
            loop.call_soon(schedule_orchestrator_start)
            
            # Now run forever for monitoring
            loop.run_forever()
    
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())

