# backend/utils/async_scheduler.py
import asyncio

def schedule_qt_async(coro):
    """
    Safely run an async coroutine from a PyQt slot, timer, or signal.
    Works with qasync event loop integration.
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Schedule the coroutine as a task in the running loop
            asyncio.ensure_future(coro)
        else:
            # If loop exists but not running, run until complete
            loop.run_until_complete(coro)
    except RuntimeError:
        # No event loop exists - this shouldn't happen with qasync
        print("Warning: No event loop found. Creating new loop.")
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        asyncio.ensure_future(coro)