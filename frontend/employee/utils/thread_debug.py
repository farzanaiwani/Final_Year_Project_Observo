# frontend/employee/utils/thread_debug.py

from PyQt5.QtCore import QThread, QObject
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)


def log_qobject_thread(label: str, obj: QObject) -> None:
    """
    Log which thread this QObject lives in and whether it is the main GUI thread.
    Safe to call from anywhere.
    """
    if obj is None:
        logger.warning(f"[THREAD-MAP] {label}: obj is None")
        return

    try:
        from PyQt5.QtWidgets import QApplication
        app = QApplication.instance()
        main_gui_thread = app.thread() if app is not None else None
        current_thread = QThread.currentThread()
        obj_thread = obj.thread()
        
        # is_main_thread should check if the object lives in the MAIN GUI thread,
        # not if it lives in the thread where this function is called from
        is_main = (obj_thread is main_gui_thread) if main_gui_thread is not None else False

        logger.info(
            f"[THREAD-MAP] {label}: class={obj.__class__.__name__}, "
            f"obj_thread={hex(id(obj_thread)) if obj_thread else 'None'}, "
            f"current_thread={hex(id(current_thread))}, "
            f"main_gui_thread={hex(id(main_gui_thread)) if main_gui_thread else 'None'}, "
            f"is_main_thread={is_main}"
        )

        # Also log any direct QTimer children
        try:
            from PyQt5.QtCore import QTimer
            timers = [c for c in obj.children() if isinstance(c, QTimer)]
            if timers:
                logger.info(
                    f"[THREAD-MAP] {label}: has {len(timers)} QTimer children -> "
                    + ", ".join(f"{t.__class__.__name__}@{hex(id(t))}" for t in timers)
                )
        except Exception:
            # Don't crash mapping on child inspection
            logger.debug(f"[THREAD-MAP] {label}: could not inspect children for timers", exc_info=True)

    except Exception:
        logger.error(f"[THREAD-MAP] Failed to log thread for {label}", exc_info=True)

