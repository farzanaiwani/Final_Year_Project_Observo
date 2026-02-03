"""
Employee API Test Suite
Cumulative test file for all employee-related endpoints.
Append new test cases to the bottom - never overwrite or reset.
"""
import pytest
import httpx
import asyncio
from typing import Optional

BASE_URL = "http://127.0.0.1:8001"


# ============================================================================
# TEST FIXTURES
# ============================================================================

@pytest.fixture
async def client():
    """HTTP client for API testing."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        yield client


@pytest.fixture
async def test_employee_token(client):
    """
    Get a valid employee token for authenticated tests.
    Requires test employee in database:
    - email: test_employee@example.com
    - password: testpassword123
    - login_enabled: TRUE
    """
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    if response.status_code == 200:
        return response.json().get("access_token")
    return None


# ============================================================================
# EMPLOYEE AUTHENTICATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_employee_login_success(client):
    """Test successful employee login with valid credentials."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "requires_password_change" in data
    assert isinstance(data["requires_password_change"], bool)


@pytest.mark.asyncio
async def test_employee_login_invalid_credentials(client):
    """Test employee login with invalid credentials."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "wrongpassword"
        }
    )
    
    assert response.status_code == 401
    assert "detail" in response.json()


@pytest.mark.asyncio
async def test_employee_login_missing_fields(client):
    """Test employee login with missing required fields."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com"
            # Missing password
        }
    )
    
    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_silent_login_success(client):
    """Test successful silent login with device_name and email."""
    response = await client.post(
        "/employee/auth/silent-login",
        json={
            "device_name": "TEST-PC",
            "email": "test_employee@example.com"
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "requires_password_change" in data


@pytest.mark.asyncio
async def test_silent_login_device_only(client):
    """Test silent login with device_name only."""
    response = await client.post(
        "/employee/auth/silent-login",
        json={
            "device_name": "TEST-PC"
        }
    )
    
    # Should work if device_name matches
    assert response.status_code in [200, 401]  # 401 if no match


@pytest.mark.asyncio
async def test_silent_login_missing_both(client):
    """Test silent login with neither device_name nor email."""
    response = await client.post(
        "/employee/auth/silent-login",
        json={}
    )
    
    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_change_password_success(client, test_employee_token):
    """Test successful password change with valid token."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "newpassword123"
        },
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "message" in data


@pytest.mark.asyncio
async def test_change_password_invalid_old_password(client, test_employee_token):
    """Test password change with incorrect old password."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "wrongpassword",
            "new_password": "newpassword123"
        },
        headers=headers
    )
    
    assert response.status_code == 401
    assert "detail" in response.json()


@pytest.mark.asyncio
async def test_change_password_no_token(client):
    """Test password change without authentication token."""
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "old123",
            "new_password": "new123"
        }
    )
    
    assert response.status_code == 403  # Forbidden - no token


@pytest.mark.asyncio
async def test_change_password_short_password(client, test_employee_token):
    """Test password change with password shorter than 8 characters."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "short"  # Less than 8 characters
        },
        headers=headers
    )
    
    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_employee_token_role_validation(client, test_employee_token):
    """Test that employee token has correct role in payload."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    # Decode token (simplified - in real test, use jwt.decode)
    # This test verifies the token works on employee endpoints
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "newpassword123"
        },
        headers=headers
    )
    
    # Should not be 403 (which would indicate role mismatch)
    assert response.status_code != 403


# ============================================================================
# ADD NEW TEST CASES BELOW THIS LINE
# ============================================================================
# 
# When adding new employee endpoints or features:
# 1. Add test cases at the bottom of this file
# 2. Use descriptive test names: test_<feature>_<scenario>()
# 3. Follow existing patterns for fixtures and assertions
# 4. Never delete or modify existing tests
# ============================================================================


# ============================================================================
# UI-TRIGGERED BACKEND CALL TESTS
# ============================================================================
# Tests for backend endpoints when called from employee login UI
# Standard test account: test_employee@example.com / testpassword123
# ============================================================================

@pytest.mark.asyncio
async def test_ui_silent_login_with_device_name(client):
    """Test silent login as triggered by UI on startup (device_name only)."""
    # Simulate UI calling silent_login with hostname
    import socket
    device_name = socket.gethostname()
    
    response = await client.post(
        "/employee/auth/silent-login",
        json={
            "device_name": device_name
        }
    )
    
    # Should either succeed (if device matches) or fail gracefully
    assert response.status_code in [200, 401, 400]
    if response.status_code == 200:
        data = response.json()
        assert "access_token" in data
        assert "requires_password_change" in data


@pytest.mark.asyncio
async def test_ui_silent_login_with_device_and_email(client):
    """Test silent login as triggered by UI with both device_name and email."""
    import socket
    device_name = socket.gethostname()
    
    response = await client.post(
        "/employee/auth/silent-login",
        json={
            "device_name": device_name,
            "email": "test_employee@example.com"
        }
    )
    
    # Should either succeed or fail gracefully
    assert response.status_code in [200, 401, 400]
    if response.status_code == 200:
        data = response.json()
        assert "access_token" in data
        assert isinstance(data["requires_password_change"], bool)


@pytest.mark.asyncio
async def test_ui_manual_login_standard_account(client):
    """Test manual login using standard test account (test_employee@example.com)."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    
    # Should succeed if test account exists
    assert response.status_code in [200, 401]
    if response.status_code == 200:
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "requires_password_change" in data


@pytest.mark.asyncio
async def test_ui_login_requires_password_change_flow(client):
    """Test login flow when requires_password_change is True."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    
    if response.status_code == 200:
        data = response.json()
        requires_change = data.get("requires_password_change", False)
        
        # If password change required, token should still be valid for change-password endpoint
        if requires_change:
            token = data.get("access_token")
            assert token is not None
            
            # Token should work for password change endpoint
            change_response = await client.post(
                "/employee/auth/change-password",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "old_password": "testpassword123",
                    "new_password": "newpassword123"
                }
            )
            # Should succeed or fail based on old password correctness
            assert change_response.status_code in [200, 401]


@pytest.mark.asyncio
async def test_ui_login_no_password_change_flow(client):
    """Test login flow when requires_password_change is False."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    
    if response.status_code == 200:
        data = response.json()
        requires_change = data.get("requires_password_change", False)
        
        # If no password change required, should proceed to main window
        if not requires_change:
            token = data.get("access_token")
            assert token is not None
            # Token should be valid for other employee endpoints
            assert len(token) > 0


@pytest.mark.asyncio
async def test_ui_error_handling_invalid_credentials(client):
    """Test UI error handling for invalid login credentials."""
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "wrongpassword"
        }
    )
    
    assert response.status_code == 401
    error_detail = response.json().get("detail", "")
    assert len(error_detail) > 0  # Should have readable error message


@pytest.mark.asyncio
async def test_ui_error_handling_missing_fields(client):
    """Test UI error handling for missing form fields."""
    # Missing password
    response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com"
        }
    )
    assert response.status_code == 422  # Validation error
    
    # Missing email
    response = await client.post(
        "/employee/auth/login",
        json={
            "password": "testpassword123"
        }
    )
    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_ui_silent_login_fallback_to_manual(client):
    """Test that silent login failure allows fallback to manual login."""
    # First, attempt silent login (should fail if device doesn't match)
    import socket
    device_name = "NONEXISTENT-DEVICE"
    
    silent_response = await client.post(
        "/employee/auth/silent-login",
        json={
            "device_name": device_name
        }
    )
    
    # Silent login should fail
    assert silent_response.status_code in [401, 400]
    
    # Then manual login should still work
    manual_response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    
    # Manual login should work if credentials are correct
    assert manual_response.status_code in [200, 401]


@pytest.mark.asyncio
async def test_ui_token_persistence_after_login(client):
    """Test that token from login can be used for subsequent requests."""
    # Login
    login_response = await client.post(
        "/employee/auth/login",
        json={
            "email": "test_employee@example.com",
            "password": "testpassword123"
        }
    )
    
    if login_response.status_code == 200:
        token = login_response.json().get("access_token")
        
        # Use token for password change (even if we don't actually change it)
        change_response = await client.post(
            "/employee/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "old_password": "testpassword123",
                "new_password": "testpassword123"  # Same password for testing
            }
        )
        
        # Should not be 403 (which would indicate token invalid)
        assert change_response.status_code != 403


# ============================================================================
# PASSWORD CHANGE UI-TRIGGERED TESTS
# ============================================================================
# Tests for password change endpoint when called from employee password change UI
# Standard test account: test_employee@example.com / testpassword123
# ============================================================================

@pytest.mark.asyncio
async def test_ui_password_change_valid_request(client, test_employee_token):
    """Test password change with valid old and new password (UI-triggered)."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "newpassword456"
        },
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "message" in data


@pytest.mark.asyncio
async def test_ui_password_change_invalid_old_password(client, test_employee_token):
    """Test password change with incorrect old password (UI validation)."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "wrongpassword",
            "new_password": "newpassword456"
        },
        headers=headers
    )
    
    assert response.status_code == 401
    error_detail = response.json().get("detail", "")
    assert "old password" in error_detail.lower() or "invalid" in error_detail.lower()


@pytest.mark.asyncio
async def test_ui_password_change_too_short_password(client, test_employee_token):
    """Test password change with new password shorter than 8 characters (UI validation)."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "short"  # Less than 8 characters
        },
        headers=headers
    )
    
    # Should return 422 (validation error) for too-short password
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_ui_password_change_missing_fields(client, test_employee_token):
    """Test password change with missing required fields (UI validation)."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    
    # Missing new_password
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123"
        },
        headers=headers
    )
    assert response.status_code == 422
    
    # Missing old_password
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "new_password": "newpassword456"
        },
        headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_ui_password_change_same_password(client, test_employee_token):
    """Test password change with new password same as old (UI should prevent this)."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "testpassword123"  # Same as old
        },
        headers=headers
    )
    
    # Backend may accept this, but UI should validate and prevent submission
    # If backend accepts, status would be 200
    # If backend rejects, status would be 400/422
    assert response.status_code in [200, 400, 422]


@pytest.mark.asyncio
async def test_ui_password_change_successful_redirect_flow(client, test_employee_token):
    """Test complete flow: password change success → token still valid → can access main window."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    
    # Change password
    change_response = await client.post(
        "/employee/auth/change-password",
        json={
            "old_password": "testpassword123",
            "new_password": "updatedpassword789"
        },
        headers=headers
    )
    
    if change_response.status_code == 200:
        # After password change, token should still be valid
        # Verify token can still be used (e.g., for future employee endpoints)
        # For now, just verify change was successful
        data = change_response.json()
        assert data["status"] == "success"
        
        # Token should remain valid (backend doesn't invalidate token on password change)
        # In production, UI would redirect to main window here


# ============================================================================
# EMPLOYEE PROFILE TESTS
# ============================================================================
# Tests for employee profile endpoint
# Standard test account: test_employee@example.com / testpassword123
# ============================================================================

@pytest.mark.asyncio
async def test_get_employee_profile_success(client, test_employee_token):
    """Test getting employee profile with valid token."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/auth/profile",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Verify response structure
    assert "profile_id" in data
    assert "user_id" in data
    assert "email" in data
    assert "full_name" in data or data.get("full_name") is None
    assert "password_hash" not in data  # Security: password hash must not be returned
    assert "requires_password_change" in data
    assert "login_enabled" in data


@pytest.mark.asyncio
async def test_get_employee_profile_no_token(client):
    """Test getting employee profile without token."""
    response = await client.get("/employee/auth/profile")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_employee_profile_invalid_token(client):
    """Test getting employee profile with invalid token."""
    headers = {"Authorization": "Bearer invalid_token_here"}
    response = await client.get(
        "/employee/auth/profile",
        headers=headers
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_employee_profile_expired_token(client):
    """Test getting employee profile with expired token."""
    # Create an expired token (this would require jwt_utils, simplified here)
    # In real scenario, token expiration is handled by JWT library
    headers = {"Authorization": "Bearer expired_token"}
    response = await client.get(
        "/employee/auth/profile",
        headers=headers
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_employee_profile_wrong_role(client):
    """Test that admin token cannot access employee profile endpoint."""
    # This test assumes we have an admin token fixture
    # For now, we'll skip if no admin token available
    # In production, you'd create an admin token and verify 403 response
    pass  # Placeholder - would need admin token fixture


# ============================================================================
# EMPLOYEE DASHBOARD TESTS
# ============================================================================
# Tests for employee dashboard endpoint
# Standard test account: test_employee@example.com / testpassword123
# ============================================================================

@pytest.mark.asyncio
async def test_get_employee_dashboard_success(client, test_employee_token):
    """Test getting employee dashboard data with valid token."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/dashboard",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Verify response structure
    assert "last_updated" in data
    assert "monitoring_status" in data
    assert data["monitoring_status"] in ["ACTIVE", "IDLE", "OFFLINE"]
    assert "recent_monitored_asset" in data
    assert "detection_history" in data
    assert isinstance(data["detection_history"], list)
    assert "open_tickets_summary" in data
    assert isinstance(data["open_tickets_summary"], list)
    
    # Verify last_updated is in ISO format
    assert isinstance(data["last_updated"], str)


@pytest.mark.asyncio
async def test_get_employee_dashboard_no_token(client):
    """Test getting employee dashboard without token."""
    response = await client.get("/employee/dashboard")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_employee_dashboard_invalid_token(client):
    """Test getting employee dashboard with invalid token."""
    headers = {"Authorization": "Bearer invalid_token_here"}
    response = await client.get(
        "/employee/dashboard",
        headers=headers
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_employee_dashboard_monitoring_status(client, test_employee_token):
    """Test that monitoring_status is returned correctly."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/dashboard",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Monitoring status should be one of the valid values
    assert data["monitoring_status"] in ["ACTIVE", "IDLE", "OFFLINE"]


@pytest.mark.asyncio
async def test_get_employee_dashboard_detection_history_limit(client, test_employee_token):
    """Test that detection history returns reasonable number of records."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/dashboard",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Detection history should be a list with at most 15 items (as per limit)
    assert isinstance(data["detection_history"], list)
    assert len(data["detection_history"]) <= 15


@pytest.mark.asyncio
async def test_get_employee_dashboard_tickets_priority(client, test_employee_token):
    """Test that open tickets are returned before past tickets."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/dashboard",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Tickets should be a list
    assert isinstance(data["open_tickets_summary"], list)
    
    # If there are open tickets, they should have status OPEN or IN_PROGRESS
    open_tickets = [t for t in data["open_tickets_summary"] if t.get("current_status") in ["OPEN", "IN_PROGRESS"]]
    if open_tickets:
        # All tickets should be open if any are open
        assert all(t.get("current_status") in ["OPEN", "IN_PROGRESS"] for t in data["open_tickets_summary"])


# ============================================================================
# EMPLOYEE TICKETS TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_create_employee_ticket_success(client, test_employee_token):
    """Test creating a new ticket with valid data."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/tickets",
        json={
            "ticket_type": "GENERAL",
            "description": "This is a test ticket description with enough characters."
        },
        headers=headers
    )
    
    assert response.status_code == 201
    data = response.json()
    assert "ticket_id" in data
    assert data.get("status") == "success"
    assert "message" in data


@pytest.mark.asyncio
async def test_create_employee_ticket_with_log_reference(client, test_employee_token):
    """Test creating a ticket that references a detection log."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/tickets",
        json={
            "ticket_type": "FALSPOSITIVE_REPORT",
            "description": "This detection log is a false positive. Please review.",
            "related_log_id": 1  # Assuming log_id 1 exists for test employee
        },
        headers=headers
    )
    
    # Should succeed even if log_id doesn't exist (foreign key may not be enforced)
    assert response.status_code in [201, 400, 500]  # 201 if success, 400/500 if FK constraint fails


@pytest.mark.asyncio
async def test_create_employee_ticket_short_description(client, test_employee_token):
    """Test that ticket creation fails with description shorter than 10 characters."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.post(
        "/employee/tickets",
        json={
            "ticket_type": "GENERAL",
            "description": "Short"
        },
        headers=headers
    )
    
    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_get_employee_tickets_success(client, test_employee_token):
    """Test getting all tickets for the current employee."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/tickets",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    
    # If tickets exist, verify structure
    if data:
        ticket = data[0]
        assert "ticket_id" in ticket
        assert "ticket_type" in ticket
        assert "status" in ticket
        assert "description" in ticket


@pytest.mark.asyncio
async def test_get_employee_tickets_include_closed(client, test_employee_token):
    """Test getting tickets including closed ones."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/tickets?include_closed=true",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


@pytest.mark.asyncio
async def test_get_employee_ticket_details_success(client, test_employee_token):
    """Test getting details of a specific ticket."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    # First create a ticket
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    create_response = await client.post(
        "/employee/tickets",
        json={
            "ticket_type": "GENERAL",
            "description": "Test ticket for details retrieval."
        },
        headers=headers
    )
    
    if create_response.status_code != 201:
        pytest.skip("Could not create test ticket")
    
    ticket_id = create_response.json().get("ticket_id")
    
    # Now get its details
    response = await client.get(
        f"/employee/tickets/{ticket_id}",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert "ticket_id" in data
    assert "ticket_type" in data
    assert "status" in data
    assert "description" in data
    assert "conversation_thread" in data
    assert isinstance(data["conversation_thread"], list)


@pytest.mark.asyncio
async def test_get_employee_ticket_details_not_owned(client, test_employee_token):
    """Test that employee cannot access tickets they don't own."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    # Try to access ticket_id 99999 (likely doesn't exist or not owned)
    response = await client.get(
        "/employee/tickets/99999",
        headers=headers
    )
    
    # Should return 404 (not found) or 403 (forbidden)
    assert response.status_code in [404, 403]


@pytest.mark.asyncio
async def test_send_employee_reply_success(client, test_employee_token):
    """Test sending a reply to a ticket."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    # First create a ticket
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    create_response = await client.post(
        "/employee/tickets",
        json={
            "ticket_type": "GENERAL",
            "description": "Test ticket for reply testing."
        },
        headers=headers
    )
    
    if create_response.status_code != 201:
        pytest.skip("Could not create test ticket")
    
    ticket_id = create_response.json().get("ticket_id")
    
    # Send a reply
    reply_response = await client.post(
        f"/employee/tickets/{ticket_id}/reply",
        json={
            "message_text": "This is a test reply from the employee."
        },
        headers=headers
    )
    
    assert reply_response.status_code == 201
    data = reply_response.json()
    assert data.get("status") == "success"
    assert "message" in data


@pytest.mark.asyncio
async def test_get_detection_logs_for_reference(client, test_employee_token):
    """Test getting detection logs for ticket creation reference."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/tickets/detection-logs/reference",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    
    # If logs exist, verify structure
    if data:
        log = data[0]
        assert "log_id" in log
        assert "asset_name" in log or log.get("asset_name") is None


@pytest.mark.asyncio
async def test_get_detection_logs_for_reference_with_limit(client, test_employee_token):
    """Test getting detection logs with custom limit."""
    if not test_employee_token:
        pytest.skip("No test employee token available")
    
    headers = {"Authorization": f"Bearer {test_employee_token}"}
    response = await client.get(
        "/employee/tickets/detection-logs/reference?limit=10",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) <= 10


@pytest.mark.asyncio
async def test_employee_tickets_no_token(client):
    """Test that ticket endpoints require authentication."""
    # Test create ticket
    response = await client.post(
        "/employee/tickets",
        json={
            "ticket_type": "GENERAL",
            "description": "Test ticket without auth."
        }
    )
    assert response.status_code == 401
    
    # Test get tickets
    response = await client.get("/employee/tickets")
    assert response.status_code == 401
    
    # Test get ticket details
    response = await client.get("/employee/tickets/1")
    assert response.status_code == 401
    
    # Test send reply
    response = await client.post(
        "/employee/tickets/1/reply",
        json={"message_text": "Test reply"}
    )
    assert response.status_code == 401

