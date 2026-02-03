# backend/api_client/backend_employee_auth.py
import os
import httpx
from typing import Optional, Dict
from backend.api_client.base_client import BaseClient

# Global variable to store detected backend URL (set by launcher)
_DETECTED_BACKEND_URL = None

# Use a function to get BASE_URL dynamically (reads from env each time)
def get_base_url():
    """Get BASE_URL from environment variable or detected URL, defaulting to common ports."""
    # Check if we have a detected URL (set by launcher)
    if _DETECTED_BACKEND_URL:
        return _DETECTED_BACKEND_URL
    # Fall back to environment variable
    return os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

def set_detected_backend_url(url: str):
    """Set the detected backend URL (called by launcher after health check)."""
    global _DETECTED_BACKEND_URL
    _DETECTED_BACKEND_URL = url

BASE_URL = get_base_url()  # Keep for backward compatibility, but prefer get_base_url()


class BackendEmployeeAuth(BaseClient):
    """Handles all authentication-related API calls for employee users."""

    @classmethod
    def login_employee(cls, email: str, password: str) -> Dict:
        """
        Authenticate an employee and retrieve JWT token.
        Returns dict with status, token, and requires_password_change flag.
        """
        payload = {"email": email, "password": password}
        
        # Try explicit base URL first, then fall back to common local ports
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:

                try:
                    r = client.post(f"{base}/employee/auth/login", json=payload, timeout=10)
                    if r.status_code == 200:
                        data = r.json()
                        access_token = data.get("access_token")
                        refresh_token = data.get("refresh_token")
                        requires_password_change = data.get("requires_password_change", False)
                        
                        # Store tokens globally so all API clients can reuse them
                        if access_token:
                            BaseClient.set_token(access_token)
                        if refresh_token:
                            BaseClient.set_refresh_token(refresh_token)
                        
                        return {
                            "status": "success",
                            "token": access_token,
                            "refresh_token": refresh_token,
                            "requires_password_change": requires_password_change,
                            "message": "Login successful.",
                        }
                    
                    # Handle error responses
                    error_detail = r.json().get("detail", "Login failed.")
                    return {
                        "status": "error",
                        "message": error_detail,
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @classmethod
    def silent_login(cls, device_name: str, email: Optional[str] = None) -> Dict:
        """
        Authenticate employee automatically using device_name and/or email.
        Does NOT require password.
        Returns dict with status, token, and requires_password_change flag.
        """
        payload = {"device_name": device_name}
        if email:
            payload["email"] = email
        
        # Try explicit base URL first, then fall back to common local ports
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(f"{base}/employee/auth/silent-login", json=payload, timeout=10)
                    if r.status_code == 200:
                        data = r.json()
                        access_token = data.get("access_token")
                        refresh_token = data.get("refresh_token")
                        requires_password_change = data.get("requires_password_change", False)
                        
                        # Store tokens globally so all API clients can reuse them
                        if access_token:
                            BaseClient.set_token(access_token)
                        if refresh_token:
                            BaseClient.set_refresh_token(refresh_token)
                        
                        return {
                            "status": "success",
                            "token": access_token,
                            "refresh_token": refresh_token,
                            "requires_password_change": requires_password_change,
                            "message": "Silent login successful.",
                        }
                    
                    # Handle error responses
                    error_detail = r.json().get("detail", "Silent login failed.")
                    return {
                        "status": "error",
                        "message": error_detail,
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @classmethod
    def silent_login_sync(cls, device_name: str, email: Optional[str] = None) -> Dict:
        """
        Synchronous version of silent_login - use this in qasync contexts to avoid anyio conflicts.
        """
        payload = {"device_name": device_name}
        if email:
            payload["email"] = email
        
        candidates = []
        seen = set()
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            try:
                with httpx.Client(trust_env=False) as client:
                    r = client.post(f"{base}/employee/auth/silent-login", json=payload, timeout=10)
                    if r.status_code == 200:
                        data = r.json()
                        access_token = data.get("access_token")
                        refresh_token = data.get("refresh_token")
                        requires_password_change = data.get("requires_password_change", False)
                        
                        if access_token:
                            BaseClient.set_token(access_token)
                        if refresh_token:
                            BaseClient.set_refresh_token(refresh_token)
                        
                        return {
                            "status": "success",
                            "token": access_token,
                            "refresh_token": refresh_token,
                            "requires_password_change": requires_password_change,
                            "message": "Silent login successful.",
                        }
                    
                    error_detail = r.json().get("detail", "Silent login failed.")
                    return {"status": "error", "message": error_detail}
            except httpx.ConnectError:
                continue
            except httpx.RequestError as e:
                return {"status": "error", "message": str(e)}

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @classmethod
    def login_employee_sync(cls, email: str, password: str) -> Dict:
        """
        Synchronous version of login_employee - use this in qasync contexts to avoid anyio conflicts.
        """
        payload = {"email": email, "password": password}
        
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        # Prioritize detected URL, then try both ports
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)
        
        # Debug logging (use print for now since logger might not be configured)
        print(f"[DEBUG] login_employee_sync - Trying URLs: {candidates}")
        print(f"[DEBUG] login_employee_sync - Detected URL: {current_base_url}")

        for base in candidates:
            print(f"[DEBUG] login_employee_sync - Attempting connection to: {base}/employee/auth/login")
            try:
                with httpx.Client(trust_env=False) as client:
                    r = client.post(f"{base}/employee/auth/login", json=payload, timeout=10)
                    if r.status_code == 200:
                        data = r.json()
                        access_token = data.get("access_token")
                        refresh_token = data.get("refresh_token")
                        requires_password_change = data.get("requires_password_change", False)
                        
                        if access_token:
                            BaseClient.set_token(access_token)
                        if refresh_token:
                            BaseClient.set_refresh_token(refresh_token)
                        
                        return {
                            "status": "success",
                            "token": access_token,
                            "refresh_token": refresh_token,
                            "requires_password_change": requires_password_change,
                            "message": "Login successful.",
                        }
                    
                    error_detail = r.json().get("detail", "Login failed.")
                    print(f"[DEBUG] login_employee_sync - Login failed at {base}: {error_detail}")
                    return {"status": "error", "message": error_detail}
            except httpx.ConnectError as e:
                print(f"[DEBUG] login_employee_sync - Connection error to {base}: {e}")
                continue
            except httpx.RequestError as e:
                print(f"[DEBUG] login_employee_sync - Request error to {base}: {e}")
                return {"status": "error", "message": str(e)}
            except Exception as e:
                print(f"[DEBUG] login_employee_sync - Unexpected error to {base}: {e}")
                continue

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @classmethod
    def change_password(cls, old_password: str, new_password: str) -> Dict:
        """
        Change employee password.
        Requires valid JWT token (must be set via login/silent_login first).
        """
        payload = {
            "old_password": old_password,
            "new_password": new_password,
        }
        
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {
                "status": "error",
                "message": "No authentication token. Please login first.",
            }
        
        # Try explicit base URL first, then fall back to common local ports
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(
                        f"{base}/employee/auth/change-password",
                        json=payload,
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 200:
                        data = r.json()
                        return {
                            "status": "success",
                            "message": data.get("message", "Password changed successfully."),
                        }
                    
                    # Handle error responses
                    error_detail = r.json().get("detail", "Password change failed.")
                    return {
                        "status": "error",
                        "message": error_detail,
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @classmethod
    def get_employee_profile(cls) -> Dict:
        """
        Get current employee's profile information.
        Requires valid JWT token (must be set via login/silent_login first).
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {
                "status": "error",
                "message": "No authentication token. Please login first.",
            }
        
        # Try explicit base URL first, then fall back to common local ports
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(
                        f"{base}/employee/auth/profile",
                        headers=headers,
                        timeout=10
                    )
                    if r.status_code == 200:
                        data = r.json()
                        return {
                            "status": "success",
                            "profile": data,
                        }
                    
                    # Handle error responses
                    error_detail = r.json().get("detail", "Failed to fetch profile.")
                    return {
                        "status": "error",
                        "message": error_detail,
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @classmethod
    def get_dashboard_data(cls) -> Dict:
        """
        Get employee dashboard data.
        Requires valid JWT token (must be set via login/silent_login first).
        """
        headers = cls.auth_header()
        if not headers.get("Authorization"):
            return {
                "status": "error",
                "message": "No authentication token. Please login first.",
            }
        
        # Try explicit base URL first, then fall back to common local ports
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            print(f"[DEBUG] get_dashboard_data - Attempting connection to: {base}/employee/dashboard")
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.get(
                        f"{base}/employee/dashboard",
                        headers=headers,
                        timeout=10
                    )
                    print(f"[DEBUG] get_dashboard_data - Response status: {r.status_code}")
                    if r.status_code == 200:
                        data = r.json()
                        print(f"[DEBUG] get_dashboard_data - Success! Data keys: {list(data.keys()) if isinstance(data, dict) else 'not a dict'}")
                        return {
                            "status": "success",
                            "dashboard": data,
                        }
                    
                    # Handle error responses
                    try:
                        error_detail = r.json().get("detail", f"HTTP {r.status_code}: Failed to fetch dashboard data.")
                    except:
                        error_detail = f"HTTP {r.status_code}: Failed to fetch dashboard data."
                    print(f"[DEBUG] get_dashboard_data - Error response: {error_detail}")
                    return {
                        "status": "error",
                        "message": error_detail,
                    }
                except httpx.ConnectError as e:
                    print(f"[DEBUG] get_dashboard_data - Connection error to {base}: {e}")
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    print(f"[DEBUG] get_dashboard_data - Request error to {base}: {e}")
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}
                except Exception as e:
                    print(f"[DEBUG] get_dashboard_data - Unexpected error to {base}: {e}")
                    continue

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }

    @staticmethod
    def save_token_to_file(token: str, path="employee_token.txt"):
        """Save JWT token locally (optional)."""
        try:
            with open(path, "w") as f:
                f.write(token)
        except Exception as e:
            print(f"[EmployeeAuthClient] Failed to save token: {e}")

    @staticmethod
    def load_token_from_file(path="employee_token.txt"):
        """Load JWT token from file and restore into BaseClient."""
        try:
            with open(path, "r") as f:
                token = f.read().strip()
                if token:
                    BaseClient.set_token(token)
                    return token
        except FileNotFoundError:
            pass
        return None

    @classmethod
    def refresh_access_token(cls, refresh_token: str) -> Dict:
        """
        Refresh access token using refresh token.
        Returns dict with status and new tokens (access + refresh).
        """
        payload = {"refresh_token": refresh_token}
        
        # Try explicit base URL first, then fall back to common local ports
        # Get BASE_URL dynamically (in case it was updated via environment variable)
        current_base_url = get_base_url()
        candidates = []
        seen = set()
        for url in [current_base_url, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(
                        f"{base}/employee/auth/refresh-token",
                        json=payload,
                        timeout=10
                    )
                    if r.status_code == 200:
                        data = r.json()
                        access_token = data.get("access_token")
                        new_refresh_token = data.get("refresh_token")
                        requires_password_change = data.get("requires_password_change", False)
                        
                        # Store tokens globally
                        if access_token:
                            BaseClient.set_token(access_token)
                        if new_refresh_token:
                            BaseClient.set_refresh_token(new_refresh_token)
                        
                        return {
                            "status": "success",
                            "token": access_token,
                            "refresh_token": new_refresh_token,
                            "requires_password_change": requires_password_change,
                            "message": "Token refreshed successfully.",
                        }
                    
                    # Handle error responses
                    error_detail = r.json().get("detail", "Token refresh failed.")
                    return {
                        "status": "error",
                        "message": error_detail,
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {
            "status": "error", 
            "message": "All connection attempts failed. Please ensure the backend server is running on http://127.0.0.1:8000 or http://127.0.0.1:8001"
        }


