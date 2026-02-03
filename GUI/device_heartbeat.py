# ================================================================
# GUI/device_heartbeat.py
# Device Heartbeat Background Service
# Separate from user heartbeat - tracks DLP endpoints/devices
# ================================================================

import asyncio
import uuid
import platform
import socket
import os
import logging
from pathlib import Path
from typing import Optional
import httpx

logger = logging.getLogger(__name__)

# App version - update this when releasing new versions
APP_VERSION = "1.0.0"

# Backend API base URL
BACKEND_URL = "http://127.0.0.1:8001"

# Heartbeat interval in seconds
HEARTBEAT_INTERVAL = 30

# Device ID storage path
DEVICE_ID_PATH = Path("C:/ProgramData/Observo")
DEVICE_ID_FILE = DEVICE_ID_PATH / "device_id.txt"


# ================================================================
# DEVICE ID MANAGEMENT
# ================================================================
def get_device_id() -> str:
    r"""
    Get or create a persistent unique device identifier.
    Stores in C:\ProgramData\Observo\device_id.txt
    """
    try:
        # Create directory if it doesn't exist
        DEVICE_ID_PATH.mkdir(parents=True, exist_ok=True)
        
        # Check if device ID file exists
        if DEVICE_ID_FILE.exists():
            with open(DEVICE_ID_FILE, "r") as f:
                device_id = f.read().strip()
                if device_id:
                    logger.info(f"Loaded existing device ID: {device_id[:8]}...")
                    return device_id
        
        # Generate new device ID
        device_id = str(uuid.uuid4())
        
        # Save to file
        with open(DEVICE_ID_FILE, "w") as f:
            f.write(device_id)
        
        logger.info(f"Generated new device ID: {device_id[:8]}...")
        return device_id
        
    except Exception as e:
        logger.error(f"Failed to get/create device ID: {e}")
        # Fallback to temporary UUID (won't persist across restarts)
        return str(uuid.uuid4())


# ================================================================
# SYSTEM INFORMATION COLLECTION
# ================================================================
def collect_system_info() -> dict:
    """
    Collect system information for device registration.
    """
    try:
        hostname = socket.gethostname()
        os_version = f"{platform.system()} {platform.release()} {platform.version()}"
        
        # Try to get IP address
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip_address = s.getsockname()[0]
            s.close()
        except:
            ip_address = "127.0.0.1"
        
        return {
            "hostname": hostname,
            "os_version": os_version,
            "ip_address": ip_address,
            "app_version": APP_VERSION
        }
        
    except Exception as e:
        logger.error(f"Failed to collect system info: {e}")
        return {
            "hostname": "Unknown",
            "os_version": "Unknown",
            "ip_address": "127.0.0.1",
            "app_version": APP_VERSION
        }


# ================================================================
# DEVICE REGISTRATION
# ================================================================
async def send_register(device_id: str) -> bool:
    """
    Register this device with the backend.
    Returns True if successful.
    """
    try:
        system_info = collect_system_info()
        payload = {
            "device_id": device_id,
            **system_info
        }
        
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/devices/register",
                json=payload
            )
            
            if response.status_code in [200, 201]:
                logger.info(f"Device registered successfully: {system_info['hostname']}")
                return True
            else:
                logger.warning(f"Device registration failed: {response.status_code}")
                return False
                
    except Exception as e:
        logger.error(f"Failed to register device: {e}")
        return False


# ================================================================
# DEVICE HEARTBEAT
# ================================================================
async def send_heartbeat(device_id: str) -> bool:
    """
    Send heartbeat ping to backend.
    Returns True if successful.
    """
    try:
        payload = {
            "device_id": device_id,
            "app_version": APP_VERSION
        }
        
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/devices/heartbeat",
                json=payload
            )
            
            if response.status_code == 200:
                logger.debug(f"Heartbeat sent successfully")
                return True
            elif response.status_code == 404:
                # Device not registered - try to register
                logger.warning("Device not registered. Attempting registration...")
                return await send_register(device_id)
            else:
                logger.warning(f"Heartbeat failed: {response.status_code}")
                return False
                
    except Exception as e:
        logger.error(f"Failed to send heartbeat: {e}")
        return False


# ================================================================
# BACKGROUND HEARTBEAT SERVICE
# ================================================================
async def start_device_heartbeat(stop_event: Optional[asyncio.Event] = None):
    """
    Start the background device heartbeat service.
    
    Args:
        stop_event: Optional asyncio.Event to stop the heartbeat loop
    """
    logger.info("Starting device heartbeat service...")
    
    # Get or create device ID
    device_id = get_device_id()
    
    # Register device on startup
    registration_success = await send_register(device_id)
    if not registration_success:
        logger.warning("Initial device registration failed, will retry on heartbeat")
    
    # Start heartbeat loop
    heartbeat_count = 0
    failed_count = 0
    
    while True:
        try:
            # Check if we should stop
            if stop_event and stop_event.is_set():
                logger.info("Device heartbeat service stopping...")
                break
            
            # Wait for interval
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            
            # Send heartbeat
            success = await send_heartbeat(device_id)
            
            if success:
                heartbeat_count += 1
                failed_count = 0  # Reset failed counter
                if heartbeat_count % 10 == 0:  # Log every 10th heartbeat (5 minutes)
                    logger.info(f"Device heartbeat: {heartbeat_count} pings sent")
            else:
                failed_count += 1
                if failed_count >= 3:
                    logger.error(f"Heartbeat failed {failed_count} times consecutively")
                    # Try to re-register
                    await send_register(device_id)
                    failed_count = 0
                    
        except asyncio.CancelledError:
            logger.info("Device heartbeat service cancelled")
            break
        except Exception as e:
            logger.error(f"Error in device heartbeat loop: {e}")
            await asyncio.sleep(5)  # Brief pause before retry


# ================================================================
# STANDALONE MODE (for testing)
# ================================================================
async def main():
    """Run heartbeat service in standalone mode"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("=" * 60)
    print("Device Heartbeat Service - Standalone Mode")
    print("=" * 60)
    
    await start_device_heartbeat()


if __name__ == "__main__":
    asyncio.run(main())

