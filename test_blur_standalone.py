#!/usr/bin/env python3
"""
Standalone Blur Test Script
============================
Tests the blur functionality without requiring database or full monitoring setup.

Usage:
    python test_blur_standalone.py

Controls:
    - Ctrl+C: Stop blur and exit

This script replicates the exact blur implementation used in the monitoring system.
"""

import sys
import signal
import asyncio
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer

# Import the actual blur manager and window tracker
from frontend.employee.control.blur_manager import BlurManager
from frontend.employee.control.window_tracker import WindowTracker
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)

# Use qasync to integrate Qt and asyncio event loops
try:
    from qasync import QEventLoop
    HAS_QASYNC = True
except ImportError:
    HAS_QASYNC = False
    logger.warning("[TEST] qasync not available - Qt event loop may not work properly")

# Global references for cleanup
app = None
blur_manager = None
shutdown_requested = False


def signal_handler(signum, frame):
    """Handle Ctrl+C gracefully."""
    global shutdown_requested
    logger.info("\n[TEST] Ctrl+C received - shutting down...")
    shutdown_requested = True
    
    # Stop blur if active
    if blur_manager and blur_manager.is_blurring():
        logger.info("[TEST] Stopping blur...")
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Schedule stop_blur in the event loop
            asyncio.create_task(blur_manager.stop_blur())
        else:
            # Run directly if loop not running
            loop.run_until_complete(blur_manager.stop_blur())
    
    # Exit application
    if app:
        app.quit()


async def start_blur_test():
    """Start blur on the currently active window."""
    global blur_manager
    
    logger.info("[TEST] Initializing blur manager...")
    blur_manager = BlurManager()
    
    # Get window tracker
    window_tracker = WindowTracker()
    
    # Get active window info
    logger.info("[TEST] Getting active window information...")
    window_info = window_tracker.get_active_window_info()
    
    if not window_info or not window_info.get("hash_id"):
        logger.error("[TEST] ❌ No active window found or hash_id missing!")
        logger.error(f"[TEST] Window info: {window_info}")
        logger.error("[TEST] Please make sure a window is active (click on any window)")
        return False
    
    hash_id = window_info.get("hash_id")
    file_path = window_info.get("file_path", "")
    window_title = window_info.get("window_title", "")
    
    logger.info(f"[TEST] ✅ Active window found:")
    logger.info(f"[TEST]    Title: {window_title}")
    logger.info(f"[TEST]    Path: {file_path}")
    logger.info(f"[TEST]    Hash ID: {hash_id}")
    logger.info(f"[TEST] Starting blur...")
    
    # Start blur
    try:
        await blur_manager.start_blur(window_info)
        logger.info(f"[TEST] ✅ Blur started successfully!")
        logger.info(f"[TEST] The window '{window_title}' should now be blurred.")
        logger.info(f"[TEST] Press Ctrl+C to stop blur and exit.")
        return True
    except Exception as e:
        logger.error(f"[TEST] ❌ Failed to start blur: {e}", exc_info=True)
        return False


async def monitor_blur():
    """Monitor blur status and handle window changes."""
    global blur_manager, shutdown_requested, app
    
    window_tracker = WindowTracker()
    last_hash_id = None
    
    while not shutdown_requested:
        try:
            # Check if blur is still active
            if blur_manager and blur_manager.is_blurring():
                # Get current window
                current_window_info = window_tracker.get_active_window_info()
                current_hash_id = current_window_info.get("hash_id", "")
                
                # Check if window changed
                if current_hash_id and current_hash_id != last_hash_id:
                    if last_hash_id is not None:
                        logger.info(f"[TEST] Window changed - blur will stop automatically")
                    last_hash_id = current_hash_id
                
                # Check if blur stopped (window closed/minimized)
                if not blur_manager.is_blurring():
                    logger.info("[TEST] Blur stopped (window closed or minimized)")
                    # Stop the event loop
                    if app:
                        app.quit()
                    break
            else:
                # Blur not active - exit
                logger.info("[TEST] Blur is not active - exiting")
                # Stop the event loop
                if app:
                    app.quit()
                break
            
            # Sleep for a bit
            await asyncio.sleep(0.5)
            
        except asyncio.CancelledError:
            logger.info("[TEST] Monitor task cancelled")
            break
        except Exception as e:
            logger.error(f"[TEST] Error in monitor loop: {e}", exc_info=True)
            break


async def run_blur_test_async():
    """Async main function that runs the blur test."""
    global blur_manager, shutdown_requested
    
    logger.info("[TEST] Starting blur test...")
    
    # Start blur
    success = await start_blur_test()
    
    if not success:
        logger.error("[TEST] Failed to start blur - exiting")
        return False
    
    logger.info("[TEST] ✅ Blur started! Monitoring status...")
    logger.info("[TEST] The window should now be blurred.")
    logger.info("[TEST] Press Ctrl+C to stop blur and exit.")
    
    # Monitor blur status (this will run until Ctrl+C or blur stops)
    try:
        await monitor_blur()
    except asyncio.CancelledError:
        logger.info("[TEST] Task cancelled")
        shutdown_requested = True
    
    return True


def main():
    """Main entry point."""
    global app, blur_manager, shutdown_requested
    
    # Install signal handler for Ctrl+C
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    logger.info("=" * 80)
    logger.info("BLUR TEST - Standalone")
    logger.info("=" * 80)
    logger.info("[TEST] This script tests the blur functionality independently.")
    logger.info("[TEST] It will blur the currently active window.")
    logger.info("[TEST] Press Ctrl+C to stop blur and exit.")
    logger.info("=" * 80)
    
    # Create QApplication
    logger.info("[TEST] Creating QApplication...")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    
    # Create integrated event loop (Qt + asyncio)
    if HAS_QASYNC:
        logger.info("[TEST] Using qasync for integrated Qt/asyncio event loop...")
        loop = QEventLoop(app)
        asyncio.set_event_loop(loop)
        
        # Run with qasync context manager (keeps Qt event loop running)
        task = None
        try:
            with loop:
                # Start the blur test as a background task
                # Use loop.create_task() since loop is already set as the event loop
                task = loop.create_task(run_blur_test_async())
                
                # Run the event loop (this will process both Qt and asyncio events)
                # It will exit when app.quit() is called (from signal handler or monitor)
                logger.info("[TEST] Starting Qt event loop...")
                logger.info("[TEST] Event loop will run until Ctrl+C or blur stops...")
                loop.run_forever()
                
        except KeyboardInterrupt:
            logger.info("[TEST] Keyboard interrupt received")
            shutdown_requested = True
            if app:
                app.quit()
        except Exception as e:
            logger.error(f"[TEST] Fatal error: {e}", exc_info=True)
            return 1
        finally:
            # Cleanup
            logger.info("[TEST] Cleaning up...")
            
            # Cancel the task if still running
            if task and not task.done():
                task.cancel()
                try:
                    loop.run_until_complete(task)
                except (asyncio.CancelledError, RuntimeError):
                    pass
            
            # Stop blur if still active
            if blur_manager and blur_manager.is_blurring():
                try:
                    logger.info("[TEST] Stopping blur...")
                    loop.run_until_complete(blur_manager.stop_blur())
                except Exception as e:
                    logger.error(f"[TEST] Error stopping blur: {e}", exc_info=True)
            
            logger.info("[TEST] ✅ Test completed")
    else:
        logger.error("[TEST] ❌ qasync is REQUIRED for this test!")
        logger.error("[TEST] Please install it with: pip install qasync")
        logger.error("[TEST] Qt widgets need the Qt event loop to be running.")
        return 1
    
    return 0


if __name__ == "__main__":
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        logger.info("\n[TEST] Interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"[TEST] Fatal error: {e}", exc_info=True)
        sys.exit(1)

