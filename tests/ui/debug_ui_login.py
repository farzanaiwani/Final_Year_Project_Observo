"""
Debug script to test UI login flow manually
Run this to debug login issues before running full test suite
"""
import sys, os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import sys
import asyncio
from PyQt5.QtWidgets import QApplication
from qasync import QEventLoop
from GUI.admin import AdminAuthPage
from backend.api_client.backend_admin_auth import BackendAuthAdmin


async def test_login_flow():
    """Test the complete login flow"""
    print("=" * 70)
    print("🔍 DEBUG: Testing UI Login Flow")
    print("=" * 70)
    
    # Step 1: Test backend connectivity
    print("\n1️⃣ Testing backend connectivity...")
    backend = BackendAuthAdmin()
    
    try:
        # Try to register (may fail if exists)
        print("   Attempting to register admin@example.com...")
        result = await backend.register_admin(
            full_name="Test Admin",
            email="admin@example.com",
            password="stringst"
        )
        print(f"   ✅ Registration: {result}")
    except Exception as e:
        print(f"   ⚠️  Registration note: {e}")
    
    # Try to login
    print("\n   Attempting to login...")
    try:
        result = await backend.login_admin("admin@example.com", "stringst")
        print(f"   ✅ Login result: {result}")
        if result.get("status") == "success":
            print(f"   ✅ Token received: {result.get('token')[:20]}...")
        else:
            print(f"   ❌ Login failed: {result.get('message')}")
            return False
    except Exception as e:
        print(f"   ❌ Backend connection error: {e}")
        print(f"   💡 Make sure backend is running:")
        print(f"      uvicorn main_api:app --reload --port 8001")
        return False
    
    # Step 2: Test UI login
    print("\n2️⃣ Testing UI login flow...")
    auth_page = AdminAuthPage()
    auth_page.show()
    
    # Fill credentials
    print("   Filling credentials...")
    auth_page.ui.login_email.setText("admin@example.com")
    auth_page.ui.login_password.setText("stringst")
    QApplication.processEvents()
    
    # Trigger login
    print("   Triggering login...")
    try:
        await auth_page.logic._handle_login_async()
        
        # Wait and check
        print("   Waiting for login to complete...")
        for i in range(10):
            await asyncio.sleep(0.2)
            QApplication.processEvents()
            
            if hasattr(auth_page.logic, 'main_window') and auth_page.logic.main_window:
                print(f"   ✅ Main window created after {(i+1)*0.2:.1f}s")
                print(f"   ✅ UI Login successful!")
                auth_page.close()
                if auth_page.logic.main_window:
                    auth_page.logic.main_window.close()
                return True
        
        # Check feedback label
        error_msg = auth_page.ui.feedback_label.text()
        if error_msg:
            print(f"   ❌ Login failed: {error_msg}")
        else:
            print(f"   ❌ Login failed: No error message, but main window not created")
        
        auth_page.close()
        return False
        
    except Exception as e:
        print(f"   ❌ UI login error: {e}")
        import traceback
        traceback.print_exc()
        auth_page.close()
        return False


def main():
    """Run debug test"""
    app = QApplication(sys.argv)
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    with loop:
        success = loop.run_until_complete(test_login_flow())
        
        print("\n" + "=" * 70)
        if success:
            print("✅ ALL CHECKS PASSED - UI tests should work")
        else:
            print("❌ CHECKS FAILED - Fix issues above before running UI tests")
        print("=" * 70)
        
        return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())

