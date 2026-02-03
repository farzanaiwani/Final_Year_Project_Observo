import subprocess
import sys
import time
import requests
import threading
import os
import asyncio
import logging
from pathlib import Path

# Configure logging
LOG_DIR = Path("C:/ProgramData/Observo/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "dlp_system.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# -------------------------------------------------------------------
# 0. Windows Startup Registry (Auto-launch on boot)
# -------------------------------------------------------------------
def setup_windows_startup():
    r"""
    Add DLP System to Windows startup registry.
    Creates registry entry in HKCU\Software\Microsoft\Windows\CurrentVersion\Run
    """
    try:
        import winreg
        
        # Get path to current EXE (or script if running in dev)
        if getattr(sys, 'frozen', False):
            # Running as EXE
            exe_path = sys.executable
        else:
            # Running as script
            exe_path = os.path.abspath(__file__)
        
        # Registry key path
        reg_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        
        # Open registry key
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            reg_path,
            0,
            winreg.KEY_SET_VALUE
        )
        
        # Set value: "Observo" = "path\to\DLP-System.exe --headless"
        winreg.SetValueEx(
            key,
            "Observo",
            0,
            winreg.REG_SZ,
            f'"{exe_path}" --headless'
        )
        
        winreg.CloseKey(key)
        logger.info(f"Windows startup entry added: {exe_path} --headless")
        return True
        
    except Exception as e:
        logger.error(f"Failed to setup Windows startup: {e}")
        return False


def remove_windows_startup():
    """Remove DLP System from Windows startup registry"""
    try:
        import winreg
        
        reg_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            reg_path,
            0,
            winreg.KEY_SET_VALUE
        )
        
        winreg.DeleteValue(key, "Observo")
        winreg.CloseKey(key)
        logger.info("Windows startup entry removed")
        return True
        
    except FileNotFoundError:
        # Entry doesn't exist
        return True
    except Exception as e:
        logger.error(f"Failed to remove Windows startup: {e}")
        return False


# -------------------------------------------------------------------
# 1. Start FastAPI backend using Uvicorn
# -------------------------------------------------------------------
def start_backend():
    """Start FastAPI backend using uvicorn"""
    import uvicorn
    
    def run_server():
        uvicorn.run(
            "backend.main_api:app",
            host="127.0.0.1",
            port=8001,
            log_level="info"
        )
    
    backend_thread = threading.Thread(target=run_server, daemon=True)
    backend_thread.start()
    logger.info("Backend server started on port 8001")
    return backend_thread


def wait_for_backend(timeout=10):
    """Wait for backend to become ready"""
    url = "http://127.0.0.1:8001/health"
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        try:
            r = requests.get(url, timeout=1)
            if r.status_code == 200:
                logger.info("Backend health check passed")
                print("OK: Backend is ready")
                return True
        except:
            pass
        time.sleep(0.2)
    
    return False


# -------------------------------------------------------------------
# 2. Device Heartbeat Service
# -------------------------------------------------------------------
async def start_device_heartbeat_service():
    """Start the background device heartbeat"""
    from GUI.device_heartbeat import start_device_heartbeat
    
    logger.info("Starting device heartbeat service...")
    try:
        await start_device_heartbeat()
    except Exception as e:
        logger.error(f"Device heartbeat service error: {e}")


def run_heartbeat_in_thread():
    """Run heartbeat in separate thread with its own event loop"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(start_device_heartbeat_service())
    except Exception as e:
        logger.error(f"Heartbeat thread error: {e}")
    finally:
        loop.close()


# -------------------------------------------------------------------
# 3. Launch GUI (only in non-headless mode)
# -------------------------------------------------------------------
def start_gui():
    """Launch the PyQt5 GUI"""
    import asyncio
    from PyQt5.QtWidgets import QApplication
    from qasync import QEventLoop
    from GUI.admin import AdminAuthPage
    
    # Create QApplication
    app = QApplication(sys.argv)
    
    # Create and set the qasync event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    # Create and show login window
    login_window = AdminAuthPage()
    login_window.show()
    
    logger.info("GUI launched successfully")
    
    # Run the event loop
    with loop:
        loop.run_forever()


# -------------------------------------------------------------------
# 4. Headless Mode (Background Service)
# -------------------------------------------------------------------
def run_headless_mode():
    """
    Run DLP System in headless mode (no GUI).
    Only backend + device heartbeat run.
    """
    print("=" * 60)
    print("DLP System - Headless Mode")
    print("Running as background service...")
    print("=" * 60)
    
    logger.info("Starting headless mode")
    
    # Start backend
    print("\n[1/2] Starting backend server...")
    backend_thread = start_backend()
    
    # Wait for backend
    print("[2/2] Waiting for backend to initialize...")
    ok = wait_for_backend(timeout=15)
    if not ok:
        logger.error("Backend failed to start in headless mode")
        print("ERROR: Backend failed to start")
        return 1
    
    print("\nBackend is running.")
    print("Device heartbeat active.")
    print("Press Ctrl+C to stop...\n")
    logger.info("Headless mode fully operational")
    
    # Start device heartbeat in background thread
    heartbeat_thread = threading.Thread(target=run_heartbeat_in_thread, daemon=True)
    heartbeat_thread.start()
    
    # Keep the main thread alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down gracefully...")
        logger.info("Headless mode shutting down")
        return 0


# -------------------------------------------------------------------
# 5. GUI Mode (Normal Mode with UI)
# -------------------------------------------------------------------
def run_gui_mode():
    """
    Run DLP System in GUI mode (normal operation).
    Backend + device heartbeat + GUI.
    """
    print("=" * 60)
    print("DLP System Launcher")
    print("=" * 60)
    
    logger.info("Starting GUI mode")
    
    print("\n[1/3] Starting backend server...")
    backend_thread = start_backend()

    print("[2/3] Waiting for backend to initialize...")
    ok = wait_for_backend()
    if not ok:
        logger.error("Backend failed to start in GUI mode")
        print("ERROR: Backend failed to start within 10 seconds")
        print("   Check your .env configuration and database connection")
        input("\nPress Enter to exit...")
        return 1

    print("[3/3] Backend is running. Starting device heartbeat...")
    
    # Start device heartbeat in background thread
    heartbeat_thread = threading.Thread(target=run_heartbeat_in_thread, daemon=True)
    heartbeat_thread.start()
    logger.info("Device heartbeat started in background")
    
    print("Launching GUI...\n")
    try:
        start_gui()
    except Exception as e:
        logger.error(f"GUI error: {e}", exc_info=True)
        print(f"ERROR: GUI Error: {e}")
        import traceback
        traceback.print_exc()
        input("\nPress Enter to exit...")
        return 1
    
    print("\n" + "=" * 60)
    print("Application closed successfully")
    print("=" * 60)
    logger.info("GUI mode closed successfully")
    return 0


# -------------------------------------------------------------------
# 6. Main Entry Point
# -------------------------------------------------------------------
def main():
    """
    Main entry point.
    Supports two modes:
    - GUI mode (default): DLP-System.exe
    - Headless mode: DLP-System.exe --headless
    """
    
    # Check if running in headless mode
    is_headless = "--headless" in sys.argv
    
    # Setup Windows startup on first run (in headless mode)
    if is_headless and "--no-startup" not in sys.argv:
        setup_windows_startup()
    
    # Run appropriate mode
    if is_headless:
        return run_headless_mode()
    else:
        return run_gui_mode()


if __name__ == "__main__":
    sys.exit(main())
