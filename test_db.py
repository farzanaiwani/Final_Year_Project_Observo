import asyncio
import sys
import os
from PyQt5.QtGui import QImage, QPainter, QColor
from PyQt5.QtWidgets import QApplication

# Import your actual logic
from frontend.employee.control.evidence_manager import get_evidence_manager
from backend.api_client.base_client import BaseClient

async def run_forced_test():
    print("--- STARTING FORCED SQL PUSH TEST ---")
    
    # 1. SETUP MOCK DATA
    # Replace these with real values from your DB if needed, 
    # but the API should handle these for testing.
    test_metadata = {
        "hash_id": "TEST_HASH_123",
        "asset_name": "SQL_DEBUG_TEST",
        "trigger_type": "MONITORED_APP",
        "confidence_score": 0.99,
        "user_id": "test_user_001", 
        "device_name": "DEBUG_STATION"
    }

    # 2. CREATE FAKE IMAGES
    # We create a simple 640x480 red image for webcam and blue for screen
    fake_webcam = QImage(640, 480, QImage.Format_RGB32)
    fake_webcam.fill(QColor("red"))
    
    fake_screen = QImage(1920, 1080, QImage.Format_RGB32)
    fake_screen.fill(QColor("blue"))

    # 3. INITIALIZE MANAGER
    manager = get_evidence_manager()
    
    print(f"Token present: {bool(BaseClient.TOKEN)}")
    print("Sending forced detection to EvidenceManager...")

    # 4. EXECUTE PUSH
    try:
        log_id = await manager.save_detection_event(
            webcam_frame=fake_webcam,
            screenshot=fake_screen,
            asset_metadata=test_metadata
        )

        if log_id:
            print(f"✅ SUCCESS! Log created in SQL with ID: {log_id}")
            print("Check your Google Cloud SQL Dashboard now.")
        else:
            print("❌ FAILED: save_detection_event returned None.")
            print("Check your terminal for [SQL-DEBUG] logs.")

    except Exception as e:
        print(f"💥 CRASHED during test: {e}")

if __name__ == "__main__":
    # We need a QApplication for QImage to work
    app = QApplication(sys.argv)
    
    # Ensure we can import from project root
    sys.path.append(os.getcwd())
    
    # Run the async test
    loop = asyncio.get_event_loop()
    loop.run_until_complete(run_forced_test())