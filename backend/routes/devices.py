# ================================================================
# backend/routes/devices.py
# Device Inventory & Heartbeat Management Routes
# ================================================================

from fastapi import APIRouter, HTTPException, Request
from typing import List, Dict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import logging

from backend.schema import (
    DeviceRegister,
    DeviceHeartbeat,
    DeviceRead,
    DeviceHeartbeatResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/devices", tags=["Device Management"])


# ================================================================
# DEVICE REGISTRATION
# ================================================================
@router.post("/register", status_code=201, response_model=Dict)
async def register_device(payload: DeviceRegister, request: Request):
    """
    Register or update device in inventory.
    """
    try:
        db_handler = request.app.state.db_handler
        ip_address = payload.ip_address or request.client.host

        # Check if device exists
        query_check = "SELECT device_id FROM device_inventory WHERE device_id = $1"
        existing = await db_handler.db.pool.fetchrow(query_check, payload.device_id)

        if existing:
            # UPDATE existing device
            query_update = """
                UPDATE device_inventory
                SET hostname = $2,
                    os_version = $3,
                    app_version = $4,
                    ip_address = $5,
                    last_seen = NOW(),
                    status = 'online',
                    updated_at = NOW()
                WHERE device_id = $1
                RETURNING device_id
            """
            await db_handler.db.pool.fetchrow(
                query_update,
                payload.device_id,
                payload.hostname,
                payload.os_version,
                payload.app_version,
                ip_address,
            )

            logger.info(f"[Device] Re-registered: {payload.device_id} ({payload.hostname})")
            return {"message": "Device re-registered successfully", "device_id": payload.device_id}

        # INSERT new device
        query_insert = """
            INSERT INTO device_inventory (
                device_id, hostname, os_version, app_version, ip_address,
                last_seen, status, created_at, updated_at
            )
            VALUES ($1, $2, $3, $4, $5, NOW(), 'online', NOW(), NOW())
            RETURNING device_id
        """
        row = await db_handler.db.pool.fetchrow(
            query_insert,
            payload.device_id,
            payload.hostname,
            payload.os_version,
            payload.app_version,
            ip_address,
        )

        logger.info(f"[Device] New device registered: {payload.device_id}")
        return {"message": "Device registered successfully", "device_id": row["device_id"]}

    except Exception as e:
        logger.error(f"[Device] Registration failed: {e}")
        raise HTTPException(status_code=500, detail=f"Registration failed: {str(e)}")


# ================================================================
# DEVICE HEARTBEAT
# ================================================================
@router.post("/heartbeat", response_model=DeviceHeartbeatResponse)
async def device_heartbeat(payload: DeviceHeartbeat, request: Request):
    """
    Update heartbeat timestamp.
    """
    try:
        db_handler = request.app.state.db_handler

        query_update = """
            UPDATE device_inventory
            SET last_seen = NOW(),
                app_version = $2,
                status = 'online',
                updated_at = NOW()
            WHERE device_id = $1
            RETURNING status
        """

        row = await db_handler.db.pool.fetchrow(
            query_update,
            payload.device_id,
            payload.app_version,
        )

        if not row:
            logger.warning(f"[Device] Heartbeat from unregistered device: {payload.device_id}")
            raise HTTPException(status_code=404, detail="Device not registered. Register first.")

        return DeviceHeartbeatResponse(status="ok", device_status=row["status"])

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Device] Heartbeat failed: {e}")
        raise HTTPException(status_code=500, detail=f"Heartbeat failed: {str(e)}")


# ================================================================
# GET ALL DEVICES
# ================================================================
@router.get("/", response_model=List[DeviceRead])
async def get_all_devices(request: Request):
    """
    Retrieve all devices and update offline status.
    """
    try:
        db_handler = request.app.state.db_handler

        # Mark offline
        query_mark_offline = """
            UPDATE device_inventory
            SET status = 'offline'
            WHERE last_seen < NOW() - INTERVAL '2 minutes'
            AND status = 'online'
        """
        await db_handler.db.pool.execute(query_mark_offline)

        # Fetch data
        query_fetch = """
            SELECT device_id, hostname, os_version, app_version, ip_address,
                   last_seen, status, created_at, updated_at
            FROM device_inventory
            ORDER BY last_seen DESC
        """
        rows = await db_handler.db.pool.fetch(query_fetch)

        # Convert timestamps from UTC to Malaysia Time
        devices = []
        for r in rows:
            # Convert UTC → Malaysia Time for display
            local_last_seen = None
            if r["last_seen"]:
                local_last_seen = (
                    r["last_seen"]
                    .replace(tzinfo=ZoneInfo("UTC"))
                    .astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
                )
            
            local_created_at = None
            if r["created_at"]:
                local_created_at = (
                    r["created_at"]
                    .replace(tzinfo=ZoneInfo("UTC"))
                    .astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
                )
            
            local_updated_at = None
            if r["updated_at"]:
                local_updated_at = (
                    r["updated_at"]
                    .replace(tzinfo=ZoneInfo("UTC"))
                    .astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
                )
            
            devices.append(
                DeviceRead(
                    device_id=r["device_id"],
                    hostname=r["hostname"],
                    os_version=r["os_version"],
                    app_version=r["app_version"],
                    ip_address=r["ip_address"],
                    last_seen=local_last_seen,
                    status=r["status"],
                    created_at=local_created_at,
                    updated_at=local_updated_at,
                )
            )
        
        return devices

    except Exception as e:
        logger.error(f"[Device] Fetch failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch devices: {str(e)}")


# ================================================================
# GET DEVICE COUNT
# ================================================================
@router.get("/count", response_model=Dict)
async def get_device_count(request: Request):
    """
    Get total, online, offline count.
    """
    try:
        db_handler = request.app.state.db_handler

        # Mark offline
        await db_handler.db.pool.execute(
            """
            UPDATE device_inventory
            SET status = 'offline'
            WHERE last_seen < NOW() - INTERVAL '2 minutes'
            AND status = 'online'
            """
        )

        query = """
            SELECT 
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE status = 'online') AS online,
                COUNT(*) FILTER (WHERE status = 'offline') AS offline
            FROM device_inventory
        """
        row = await db_handler.db.pool.fetchrow(query)

        return {
            "total": row["total"] or 0,
            "online": row["online"] or 0,
            "offline": row["offline"] or 0,
        }

    except Exception as e:
        logger.error(f"[Device] Count fetch failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to count devices: {str(e)}")


# ================================================================
# DELETE DEVICE
# ================================================================
@router.delete("/{device_id}", response_model=Dict)
async def delete_device(device_id: str, request: Request):
    """
    Delete a device from inventory.
    """
    try:
        db_handler = request.app.state.db_handler

        query = "DELETE FROM device_inventory WHERE device_id = $1 RETURNING device_id"
        row = await db_handler.db.pool.fetchrow(query, device_id)

        if not row:
            raise HTTPException(status_code=404, detail="Device not found")

        logger.info(f"[Device] Deleted: {device_id}")
        return {"message": "Device deleted successfully", "device_id": device_id}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Device] Delete failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete device: {str(e)}")
