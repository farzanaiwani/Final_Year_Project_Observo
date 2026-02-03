# ======================================================
# frontend/employee/utils/qt_safe.py
# Centralized helpers for thread-safe Qt calls
# ======================================================

from PyQt5.QtCore import QThread, QMetaObject, Qt, Q_ARG
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)


def _same_thread(obj) -> bool:
    """
    Returns True if current thread is the object's owning thread.
    If obj has no thread() or something weird happens, default to True
    so we don't accidentally bounce everything.
    """
    try:
        owner = obj.thread()
        current = QThread.currentThread()
        return owner == current
    except Exception as e:
        logger.warning(f"[QtSafe] Failed to compare threads for {obj}: {e}")
        return True


# ------------------------
#  Generic no-arg invoker
# ------------------------
def safe_call_noargs(obj, method_name: str, context: str = "") -> None:
    """
    Safely call a no-argument QObject method from any thread.
    If we're in the right thread, call it directly.
    Otherwise, route via QMetaObject.invokeMethod with QueuedConnection.
    """
    if obj is None:
        return

    if _same_thread(obj):
        logger.debug(f"[QtSafe] Direct call {method_name}() on {obj} ({context})")
        getattr(obj, method_name)()
    else:
        logger.debug(f"[QtSafe] Queued call {method_name}() on {obj} ({context})")
        QMetaObject.invokeMethod(obj, method_name, Qt.QueuedConnection)


# ------------------------
#  Timers (QTimer)
# ------------------------
def safe_timer_start(timer, interval_ms: int, context: str = "") -> None:
    """
    Start a QTimer from any thread in a safe way.
    """
    if timer is None:
        return

    if _same_thread(timer):
        logger.debug(f"[QtSafe] timer.start({interval_ms}) direct ({context})")
        timer.start(interval_ms)
    else:
        logger.debug(f"[QtSafe] timer.start({interval_ms}) queued ({context})")
        QMetaObject.invokeMethod(
            timer,
            "start",
            Qt.QueuedConnection,
            Q_ARG(int, interval_ms),
        )


def safe_timer_stop(timer, context: str = "") -> None:
    """
    Stop a QTimer from any thread in a safe way.
    This is exactly where the killTimer crash comes from if done wrong.
    """
    if timer is None:
        return

    if _same_thread(timer):
        logger.debug(f"[QtSafe] timer.stop() direct ({context})")
        timer.stop()
    else:
        logger.debug(f"[QtSafe] timer.stop() queued ({context})")
        QMetaObject.invokeMethod(
            timer,
            "stop",
            Qt.QueuedConnection,
        )


def safe_timer_delete(timer, context: str = "") -> None:
    """
    Safely delete a QTimer from any thread.
    """
    if timer is None:
        return

    safe_delete_later(timer, context=context)


# ------------------------
#  QObject lifecycle
# ------------------------
def safe_delete_later(obj, context: str = "") -> None:
    """
    Safely call deleteLater() on any QObject from any thread.
    """
    if obj is None:
        return

    if _same_thread(obj):
        logger.debug(f"[QtSafe] deleteLater() direct on {obj} ({context})")
        obj.deleteLater()
    else:
        logger.debug(f"[QtSafe] deleteLater() queued on {obj} ({context})")
        QMetaObject.invokeMethod(
            obj,
            "deleteLater",
            Qt.QueuedConnection,
        )
