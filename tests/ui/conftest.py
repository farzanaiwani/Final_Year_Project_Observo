"""
Pytest configuration for UI tests
Provides qapp fixture with qasync event loop integration
"""
import pytest
import sys
import asyncio
from PyQt5.QtWidgets import QApplication
from qasync import QEventLoop


@pytest.fixture(scope="function")
def qapp():
    """
    Provides a QApplication with qasync event loop for each test.
    Ensures proper cleanup after each test.
    """
    # Create QApplication if it doesn't exist
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    
    # Create and set qasync event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    yield app
    
    # Cleanup: process remaining events
    app.processEvents()
    
    # Close the loop
    try:
        loop.close()
    except:
        pass

