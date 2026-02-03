# ================================================================
# tests/test_device_heartbeat.py
# Tests for Device Heartbeat System
# ================================================================

import pytest
import asyncio
from datetime import datetime, timedelta
from httpx import AsyncClient
import uuid

# Assuming FastAPI app is available
from backend.main_api import app

BASE_URL = "http://test"


# ================================================================
# Test Fixtures
# ================================================================
@pytest.fixture
def test_device_data():
    """Sample device data for testing"""
    return {
        "device_id": str(uuid.uuid4()),
        "hostname": "TEST-DEVICE-001",
        "os_version": "Windows 11 Pro",
        "app_version": "1.0.0",
        "ip_address": "192.168.1.100"
    }


# ================================================================
# Device Registration Tests
# ================================================================
@pytest.mark.asyncio
async def test_register_new_device(test_device_data):
    """Test registering a new device"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        response = await client.post("/devices/register", json=test_device_data)
        
        assert response.status_code == 201
        data = response.json()
        assert "message" in data
        assert "Device registered successfully" in data["message"]
        assert data["device_id"] == test_device_data["device_id"]


@pytest.mark.asyncio
async def test_register_duplicate_device(test_device_data):
    """Test re-registering an existing device (should update)"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        # First registration
        await client.post("/devices/register", json=test_device_data)
        
        # Second registration (update)
        test_device_data["app_version"] = "1.0.1"  # Different version
        response = await client.post("/devices/register", json=test_device_data)
        
        assert response.status_code == 201
        data = response.json()
        assert "re-registered" in data["message"].lower()


@pytest.mark.asyncio
async def test_register_device_missing_fields():
    """Test registration with missing required fields"""
    incomplete_data = {
        "device_id": str(uuid.uuid4()),
        "hostname": "TEST-DEVICE"
        # Missing os_version and app_version
    }
    
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        response = await client.post("/devices/register", json=incomplete_data)
        
        assert response.status_code == 422  # Validation error


# ================================================================
# Device Heartbeat Tests
# ================================================================
@pytest.mark.asyncio
async def test_heartbeat_registered_device(test_device_data):
    """Test sending heartbeat for a registered device"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        # Register device first
        await client.post("/devices/register", json=test_device_data)
        
        # Send heartbeat
        heartbeat_data = {
            "device_id": test_device_data["device_id"],
            "app_version": test_device_data["app_version"]
        }
        response = await client.post("/devices/heartbeat", json=heartbeat_data)
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["device_status"] == "online"


@pytest.mark.asyncio
async def test_heartbeat_unregistered_device():
    """Test sending heartbeat for an unregistered device"""
    heartbeat_data = {
        "device_id": str(uuid.uuid4()),  # Random, unregistered device
        "app_version": "1.0.0"
    }
    
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        response = await client.post("/devices/heartbeat", json=heartbeat_data)
        
        assert response.status_code == 404
        data = response.json()
        assert "not registered" in data["detail"].lower()


# ================================================================
# Device Retrieval Tests
# ================================================================
@pytest.mark.asyncio
async def test_get_all_devices(test_device_data):
    """Test retrieving all devices"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        # Register a device first
        await client.post("/devices/register", json=test_device_data)
        
        # Get all devices
        response = await client.get("/devices/")
        
        assert response.status_code == 200
        devices = response.json()
        assert isinstance(devices, list)
        assert len(devices) >= 1
        
        # Verify our device is in the list
        device_ids = [d["device_id"] for d in devices]
        assert test_device_data["device_id"] in device_ids


@pytest.mark.asyncio
async def test_get_device_count():
    """Test getting device counts"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        response = await client.get("/devices/count")
        
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "online" in data
        assert "offline" in data
        assert isinstance(data["total"], int)
        assert isinstance(data["online"], int)
        assert isinstance(data["offline"], int)


# ================================================================
# Device Status Tests
# ================================================================
@pytest.mark.asyncio
async def test_device_online_status(test_device_data):
    """Test that recent heartbeat keeps device online"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        # Register device
        await client.post("/devices/register", json=test_device_data)
        
        # Send heartbeat
        await client.post("/devices/heartbeat", json={
            "device_id": test_device_data["device_id"],
            "app_version": "1.0.0"
        })
        
        # Check device status
        response = await client.get("/devices/")
        devices = response.json()
        
        test_device = next(
            (d for d in devices if d["device_id"] == test_device_data["device_id"]),
            None
        )
        
        assert test_device is not None
        assert test_device["status"] == "online"


# ================================================================
# Device Deletion Tests
# ================================================================
@pytest.mark.asyncio
async def test_delete_device(test_device_data):
    """Test deleting a device"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        # Register device
        await client.post("/devices/register", json=test_device_data)
        
        # Delete device
        response = await client.delete(f"/devices/{test_device_data['device_id']}")
        
        assert response.status_code == 200
        data = response.json()
        assert "deleted successfully" in data["message"].lower()


@pytest.mark.asyncio
async def test_delete_nonexistent_device():
    """Test deleting a device that doesn't exist"""
    fake_device_id = str(uuid.uuid4())
    
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        response = await client.delete(f"/devices/{fake_device_id}")
        
        assert response.status_code == 404
        data = response.json()
        assert "not found" in data["detail"].lower()


# ================================================================
# Module-Level Tests (device_heartbeat.py)
# ================================================================
def test_get_device_id():
    """Test device ID generation and persistence"""
    from GUI.device_heartbeat import get_device_id
    
    # Get device ID twice - should be the same
    device_id_1 = get_device_id()
    device_id_2 = get_device_id()
    
    assert device_id_1 == device_id_2
    assert len(device_id_1) == 36  # UUID4 format


def test_collect_system_info():
    """Test system information collection"""
    from GUI.device_heartbeat import collect_system_info
    
    info = collect_system_info()
    
    assert "hostname" in info
    assert "os_version" in info
    assert "ip_address" in info
    assert "app_version" in info
    assert isinstance(info["hostname"], str)
    assert len(info["hostname"]) > 0


@pytest.mark.asyncio
async def test_send_register():
    """Test device registration function"""
    from GUI.device_heartbeat import send_register
    
    device_id = str(uuid.uuid4())
    
    # Note: This requires backend to be running
    # In real tests, you might want to mock the HTTP client
    result = await send_register(device_id)
    
    # Result depends on backend availability
    assert isinstance(result, bool)


# ================================================================
# Integration Tests
# ================================================================
@pytest.mark.asyncio
@pytest.mark.integration
async def test_full_device_lifecycle(test_device_data):
    """Test complete device lifecycle: register -> heartbeat -> retrieve -> delete"""
    async with AsyncClient(app=app, base_url=BASE_URL) as client:
        device_id = test_device_data["device_id"]
        
        # 1. Register
        reg_response = await client.post("/devices/register", json=test_device_data)
        assert reg_response.status_code == 201
        
        # 2. Send heartbeat
        hb_response = await client.post("/devices/heartbeat", json={
            "device_id": device_id,
            "app_version": "1.0.0"
        })
        assert hb_response.status_code == 200
        
        # 3. Retrieve
        get_response = await client.get("/devices/")
        assert get_response.status_code == 200
        devices = get_response.json()
        assert any(d["device_id"] == device_id for d in devices)
        
        # 4. Delete
        del_response = await client.delete(f"/devices/{device_id}")
        assert del_response.status_code == 200
        
        # 5. Verify deleted
        final_response = await client.get("/devices/")
        final_devices = final_response.json()
        assert not any(d["device_id"] == device_id for d in final_devices)

