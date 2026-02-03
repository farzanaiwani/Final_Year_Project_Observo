# ======================================================
# frontend/employee/watchdog.py
# Process Protection Watchdog
# Monitors employee agent and restarts it if it crashes
# ======================================================

import os
import sys
import time
import subprocess
import logging
from pathlib import Path
from typing import Optional

# Optional dependency: psutil for process monitoring
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

# Setup logging
if sys.platform == "win32":
    log_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo", "logs")
else:
    log_dir = os.path.join(os.path.expanduser("~"), ".observo", "logs")

os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, "watchdog.log")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger("Watchdog")


class EmployeeAgentWatchdog:
    """
    Watchdog process that monitors the employee agent and restarts it if it crashes.
    
    Features:
    - Monitors agent process by PID or process name
    - Detects crashes and restarts agent
    - Prevents infinite restart loops (max restarts per hour)
    - Logs all restart events
    """
    
    def __init__(
        self,
        agent_executable: str,
        check_interval: int = 10,
        max_restarts_per_hour: int = 5
    ):
        """
        Initialize watchdog.
        
        Args:
            agent_executable: Path to employee agent executable
            check_interval: Seconds between health checks
            max_restarts_per_hour: Maximum restarts allowed per hour
        """
        self.agent_executable = agent_executable
        self.check_interval = check_interval
        self.max_restarts_per_hour = max_restarts_per_hour
        
        self.agent_process: Optional[subprocess.Popen] = None
        self.agent_pid: Optional[int] = None
        self.restart_times = []  # Track restart timestamps
        self.running = False
        
        # Validate executable exists
        if not os.path.exists(self.agent_executable):
            raise FileNotFoundError(f"Agent executable not found: {self.agent_executable}")
        
        # Log psutil availability warning if needed
        if not PSUTIL_AVAILABLE:
            logger.warning("psutil not available. Process monitoring will use fallback methods.")
        
        logger.info(f"Watchdog initialized - monitoring: {self.agent_executable}")
    
    def _cleanup_restart_history(self):
        """Remove restart timestamps older than 1 hour."""
        current_time = time.time()
        one_hour_ago = current_time - 3600
        self.restart_times = [t for t in self.restart_times if t > one_hour_ago]
    
    def _can_restart(self) -> bool:
        """Check if restart is allowed (not exceeding max restarts per hour)."""
        self._cleanup_restart_history()
        return len(self.restart_times) < self.max_restarts_per_hour
    
    def _is_agent_running(self) -> bool:
        """
        Check if agent process is still running.
        
        Returns:
            bool: True if agent is running, False otherwise
        """
        if self.agent_pid is None:
            return False
        
        if not PSUTIL_AVAILABLE:
            # Fallback: Check if process is still running using subprocess
            try:
                if sys.platform == "win32":
                    # Windows: Use tasklist to check process
                    result = subprocess.run(
                        ["tasklist", "/FI", f"PID eq {self.agent_pid}"],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    return str(self.agent_pid) in result.stdout
                else:
                    # Linux/Mac: Use kill -0 to check process
                    result = subprocess.run(
                        ["kill", "-0", str(self.agent_pid)],
                        capture_output=True,
                        timeout=5
                    )
                    return result.returncode == 0
            except Exception as e:
                logger.error(f"Error checking agent process (fallback): {e}", exc_info=True)
                return False
        
        try:
            # Check if process exists
            process = psutil.Process(self.agent_pid)
            # Check if process is still alive
            if not process.is_running():
                return False
            # Check process status
            status = process.status()
            if status == psutil.STATUS_ZOMBIE:
                return False
            return True
        except psutil.NoSuchProcess:
            return False
        except psutil.AccessDenied:
            # Process exists but we can't access it - assume it's running
            return True
        except Exception as e:
            logger.error(f"Error checking agent process: {e}", exc_info=True)
            return False
    
    def _start_agent(self) -> bool:
        """
        Start the employee agent process.
        
        Returns:
            bool: True if started successfully, False otherwise
        """
        try:
            # Determine working directory (same as executable)
            agent_dir = os.path.dirname(os.path.abspath(self.agent_executable))
            
            # Start agent process
            if sys.platform == "win32":
                # Windows: Use CREATE_NO_WINDOW to hide console window
                creation_flags = subprocess.CREATE_NO_WINDOW
                self.agent_process = subprocess.Popen(
                    [self.agent_executable],
                    cwd=agent_dir,
                    creationflags=creation_flags
                )
            else:
                # Linux/Mac: Start normally
                self.agent_process = subprocess.Popen(
                    [self.agent_executable],
                    cwd=agent_dir
                )
            
            self.agent_pid = self.agent_process.pid
            logger.info(f"Agent started successfully - PID: {self.agent_pid}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start agent: {e}", exc_info=True)
            self.agent_process = None
            self.agent_pid = None
            return False
    
    def _restart_agent(self) -> bool:
        """
        Restart the employee agent.
        
        Returns:
            bool: True if restarted successfully, False otherwise
        """
        if not self._can_restart():
            logger.error(
                f"Max restarts per hour exceeded ({self.max_restarts_per_hour}). "
                "Stopping watchdog to prevent infinite restart loop."
            )
            return False
        
        logger.warning("Agent process not running - attempting restart...")
        
        # Clean up old process if exists
        if self.agent_process:
            try:
                self.agent_process.terminate()
                self.agent_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    self.agent_process.kill()
                except:
                    pass
            except:
                pass
        
        self.agent_process = None
        self.agent_pid = None
        
        # Wait a moment before restart
        time.sleep(2)
        
        # Start agent
        success = self._start_agent()
        
        if success:
            # Record restart time
            self.restart_times.append(time.time())
            logger.info(f"Agent restarted successfully - PID: {self.agent_pid}")
        else:
            logger.error("Failed to restart agent")
        
        return success
    
    def start(self):
        """Start the watchdog and begin monitoring."""
        logger.info("Starting watchdog...")
        self.running = True
        
        # Start agent initially
        if not self._start_agent():
            logger.error("Failed to start agent initially - exiting watchdog")
            return
        
        # Monitor loop
        try:
            while self.running:
                time.sleep(self.check_interval)
                
                if not self._is_agent_running():
                    logger.warning("Agent process not detected - restarting...")
                    if not self._restart_agent():
                        logger.error("Failed to restart agent - stopping watchdog")
                        break
                
        except KeyboardInterrupt:
            logger.info("Watchdog interrupted by user")
        except Exception as e:
            logger.error(f"Watchdog error: {e}", exc_info=True)
        finally:
            self.stop()
    
    def stop(self):
        """Stop the watchdog and terminate agent if running."""
        logger.info("Stopping watchdog...")
        self.running = False
        
        if self.agent_process:
            try:
                logger.info("Terminating agent process...")
                self.agent_process.terminate()
                self.agent_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    logger.warning("Agent did not terminate gracefully - killing...")
                    self.agent_process.kill()
                except:
                    pass
            except Exception as e:
                logger.error(f"Error terminating agent: {e}")
        
        self.agent_process = None
        self.agent_pid = None
        logger.info("Watchdog stopped")


def main():
    """
    Main entry point for watchdog.
    
    Usage:
        python watchdog.py <agent_executable>
    """
    if len(sys.argv) < 2:
        print("Usage: python watchdog.py <agent_executable>")
        print("Example: python watchdog.py employee_agent.exe")
        sys.exit(1)
    
    agent_executable = sys.argv[1]
    
    if not os.path.exists(agent_executable):
        logger.error(f"Agent executable not found: {agent_executable}")
        sys.exit(1)
    
    # Create and start watchdog
    watchdog = EmployeeAgentWatchdog(
        agent_executable=agent_executable,
        check_interval=10,  # Check every 10 seconds
        max_restarts_per_hour=5  # Max 5 restarts per hour
    )
    
    try:
        watchdog.start()
    except KeyboardInterrupt:
        logger.info("Watchdog interrupted")
        watchdog.stop()
    except Exception as e:
        logger.error(f"Watchdog fatal error: {e}", exc_info=True)
        watchdog.stop()
        sys.exit(1)


if __name__ == "__main__":
    main()

