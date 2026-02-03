"""
Shared Queue Module - The One True Queue

This module contains THE_ONE_TRUE_QUEUE - a module-level queue that is guaranteed
to be the same object across all imports, preventing double-import issues.

Also includes QUEUE_SIGNAL - a threading.Event that acts as a memory barrier,
ensuring reliable cross-thread communication when events are enqueued.
"""
import queue
import threading

# The actual storage - thread-safe queue for events
THE_ONE_TRUE_QUEUE = queue.Queue()

# The "Doorbell" - This forces the Orchestrator to wake up
# Acts as a memory barrier: when set(), the consumer thread MUST see the updated queue state
QUEUE_SIGNAL = threading.Event()

