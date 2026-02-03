# ======================================================
# async_worker.py
# Dedicated asyncio background worker thread
# ======================================================

import asyncio
import threading
import queue
import traceback


class AsyncWorker:
    """
    A background thread running its own asyncio loop.
    Use this worker to run async functions safely from Qt.
    """
    def __init__(self):
        self.tasks = queue.Queue()
        self.thread = threading.Thread(target=self._run_loop_thread, daemon=True)
        self.loop_ready = threading.Event()
        self.loop = None
        self.thread.start()

        # Wait until thread initializes loop
        self.loop_ready.wait()

    # Run async event loop inside the worker thread
    def _run_loop_thread(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop_ready.set()

        self.loop.create_task(self._task_dispatcher())
        self.loop.run_forever()

    # Dispatcher that pulls tasks from queue
    async def _task_dispatcher(self):
        while True:
            func, args, kwargs, callback = await self.loop.run_in_executor(None, self.tasks.get)
            try:
                result = await func(*args, **kwargs)
                if callback:
                    callback(result)
            except Exception:
                traceback.print_exc()
            finally:
                self.tasks.task_done()

    # Public API to run async call SAFELY
    def run_async(self, func, *args, callback=None, **kwargs):
        """
        func: async function to execute
        callback: optional sync function to call with result
        """
        self.tasks.put((func, args, kwargs, callback))


# GLOBAL INSTANCE
_worker_instance = None

def get_async_worker():
    global _worker_instance
    if _worker_instance is None:
        _worker_instance = AsyncWorker()
    return _worker_instance
