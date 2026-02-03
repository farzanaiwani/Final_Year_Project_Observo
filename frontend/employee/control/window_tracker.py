# ======================================================
# frontend/employee/control/window_tracker.py
# Window Tracking Module for Employee Agent
# Computes hash_id from active window file paths
# ======================================================

import platform
from typing import Optional, Dict

# Import path utilities from backend (single source of truth)
from backend.utils.path_utils import normalize_path, compute_hash_id
from frontend.employee.utils.logger import get_logger

logger = get_logger(__name__)


class WindowTracker:
    """
    Tracks active window information and computes hash_id.
    """
    
    def __init__(self):
        """Initialize window tracker."""
        self._last_window_info: Optional[Dict] = None
    
    def get_active_window_info(self) -> Dict:
        """
        Get information about the currently active window.
        
        Returns:
            Dict with:
                - file_path: str - Full path to executable or document
                - hash_id: str - Computed hash_id (64-char hex)
                - window_title: str - Window title
                - asset_type: Optional[str] - "app" or "doc" if determinable
                - process_name: Optional[str] - Process name
        """
        if platform.system() != "Windows":
            # Non-Windows platforms not supported yet
            return {
                "file_path": "",
                "hash_id": "",
                "window_title": "",
                "asset_type": None,
                "process_name": ""
            }
        
        try:
            # Windows-specific window tracking
            window_info = self._get_windows_active_window()
            
            # Compute hash_id if file_path is available
            if window_info.get("file_path"):
                window_info["hash_id"] = compute_hash_id(window_info["file_path"])
            else:
                window_info["hash_id"] = ""
            
            # Determine asset_type if possible
            if not window_info.get("asset_type"):
                window_info["asset_type"] = self._determine_asset_type(window_info)
            
            self._last_window_info = window_info
            return window_info
            
        except Exception as e:
            logger.error(f"[WindowTracker] Error getting active window: {e}", exc_info=True)
            return {
                "file_path": "",
                "hash_id": "",
                "window_title": "",
                "asset_type": None,
                "process_name": ""
            }
    
    def _get_windows_active_window(self) -> Dict:
        """
        Get active window information on Windows.
        Uses Windows API via ctypes or pywin32.
        
        Returns:
            Dict with window information
        """
        try:
            # Try using pywin32 if available
            try:
                import win32gui
                import win32process
                import psutil
                
                # Get foreground window
                hwnd = win32gui.GetForegroundWindow()
                if not hwnd:
                    return {"file_path": "", "window_title": "", "process_name": ""}
                
                # Get window title
                window_title = win32gui.GetWindowText(hwnd)
                
                # Get process ID
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                
                # Get process info
                try:
                    process = psutil.Process(pid)
                    process_name = process.name()
                    exe_path = process.exe()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    process_name = ""
                    exe_path = ""
                
                # Fallback: if process_name is empty, derive from file path
                if (not process_name or process_name.strip() == "") and exe_path:
                    import os
                    process_name = os.path.basename(exe_path)
                
                return {
                    "file_path": exe_path,
                    "window_title": window_title,
                    "process_name": process_name
                }
                
            except ImportError:
                # Fallback: use ctypes (Windows API)
                import ctypes
                from ctypes import wintypes
                
                # Get foreground window handle
                user32 = ctypes.windll.user32
                hwnd = user32.GetForegroundWindow()
                
                if not hwnd:
                    return {"file_path": "", "window_title": "", "process_name": ""}
                
                # Get window title
                length = user32.GetWindowTextLengthW(hwnd)
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                window_title = buffer.value
                
                # Get process ID
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                
                # Try to get executable path using QueryFullProcessImageName
                try:
                    kernel32 = ctypes.windll.kernel32
                    PROCESS_QUERY_INFORMATION = 0x0400
                    h_process = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid.value)
                    if h_process:
                        buffer = ctypes.create_unicode_buffer(260)
                        size = ctypes.c_uint(260)
                        if kernel32.QueryFullProcessImageNameW(h_process, 0, buffer, ctypes.byref(size)):
                            exe_path = buffer.value
                        else:
                            exe_path = ""
                        kernel32.CloseHandle(h_process)
                    else:
                        exe_path = ""
                except:
                    exe_path = ""
                
                # Fallback: if process_name is empty, derive from file path
                process_name = ""
                if exe_path:
                    import os
                    process_name = os.path.basename(exe_path)
                
                return {
                    "file_path": exe_path,
                    "window_title": window_title,
                    "process_name": process_name
                }
                
        except Exception as e:
            logger.error(f"[WindowTracker] Error in Windows window tracking: {e}", exc_info=True)
            return {"file_path": "", "window_title": "", "process_name": ""}
    
    def _determine_asset_type(self, window_info: Dict) -> Optional[str]:
        """
        Determine if the active window is an application or document.
        
        Args:
            window_info: Window information dict
        
        Returns:
            Optional[str]: "app" or "doc" if determinable, None otherwise
        """
        file_path = window_info.get("file_path", "").lower()
        
        # Common document extensions
        doc_extensions = [".doc", ".docx", ".pdf", ".txt", ".xls", ".xlsx", ".ppt", ".pptx"]
        
        # If file_path ends with a document extension, it's likely a document
        if any(file_path.endswith(ext) for ext in doc_extensions):
            return "doc"
        
        # If file_path ends with .exe or is in Program Files, it's an application
        if file_path.endswith(".exe") or "program files" in file_path:
            return "app"
        
        # If we have a process_name but no document extension, assume app
        if window_info.get("process_name") and not any(file_path.endswith(ext) for ext in doc_extensions):
            return "app"
        
        return None
    
    def get_last_window_info(self) -> Optional[Dict]:
        """Get the last retrieved window information."""
        return self._last_window_info

