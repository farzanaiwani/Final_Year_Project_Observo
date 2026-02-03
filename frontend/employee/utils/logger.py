# ======================================================
# frontend/employee/utils/logger.py
# Centralized Logging System for Employee Agent
# ======================================================

import logging
import os
import sys
from pathlib import Path

# Log directory (user-accessible location)
if sys.platform == "win32":
    # Windows: Use AppData\Local\Observo\logs
    log_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo", "logs")
else:
    # Linux/Mac: Use ~/.observo/logs
    log_dir = os.path.join(os.path.expanduser("~"), ".observo", "logs")

# Ensure log directory exists
os.makedirs(log_dir, exist_ok=True)

# Log file path
LOG_FILE = os.path.join(log_dir, "employee_agent.log")

# Log rotation removed - using simple FileHandler to prevent WinError 32


def setup_logger(name: str = "EmployeeAgent", level: int = logging.DEBUG) -> logging.Logger:
    """
    Set up a logger with file and console handlers.
    
    Args:
        name: Logger name (typically module name)
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Avoid duplicate handlers if logger already configured
    if logger.handlers:
        return logger
    
    # Create formatters
    detailed_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    simple_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # File handler (simple, no rotation to prevent WinError 32 on Windows)
    file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)  # Log everything to file
    file_handler.setFormatter(detailed_formatter)
    
    # Console handler (DEBUG and above)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(simple_formatter)
    
    # Add handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger


def get_logger(name: str = None) -> logging.Logger:
    """
    Get or create a logger instance.
    
    Args:
        name: Logger name (if None, uses calling module name)
    
    Returns:
        Logger instance
    """
    if name is None:
        # Get calling module name
        import inspect
        frame = inspect.currentframe().f_back
        name = frame.f_globals.get('__name__', 'EmployeeAgent')
    
    return setup_logger(name)


# Default logger for backward compatibility
default_logger = setup_logger("EmployeeAgent")

# Ensure root logger is also DEBUG
logging.getLogger().setLevel(logging.DEBUG)




