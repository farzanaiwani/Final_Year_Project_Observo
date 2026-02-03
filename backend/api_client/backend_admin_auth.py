# backend/api_client/backend_admin_auth.py
import os
import sys
import httpx
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8001")


class BackendAuthAdmin(BaseClient):
    """Handles all authentication-related API calls for admin users."""


    @classmethod
    def register_admin(cls, full_name: str, email: str, password: str):
        """Register a new admin account."""
        payload = {
            "full_name": full_name,
            "email": email,
            "password": password,
        }
        # Try explicit base URL first, then fall back to common local ports
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(f"{base}/auth/register", json=payload, timeout=10)
                    if r.status_code == 201:
                        return {"status": "success", "message": "Admin registered successfully."}
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Registration failed."),
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {"status": "error", "message": "All connection attempts failed"}

    @classmethod
    def login_admin(cls, email: str, password: str):
        """Authenticate an admin and retrieve JWT token."""
        payload = {"email": email, "password": password}
        # Try explicit base URL first, then fall back to common local ports
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            with httpx.Client(trust_env=False) as client:
                try:
                    r = client.post(f"{base}/auth/login", json=payload, timeout=10)
                    if r.status_code == 200:
                        data = r.json()
                        token = data.get("access_token")
                        # Store token globally so all API clients can reuse it
                        if token:
                            BaseClient.set_token(token)
                        return {
                            "status": "success",
                            "token": token,
                            "message": "Login successful.",
                        }
                    return {
                        "status": "error",
                        "message": r.json().get("detail", "Invalid credentials."),
                    }
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    # Non-connect errors: surface and stop
                    return {"status": "error", "message": str(e)}

        return {"status": "error", "message": "All connection attempts failed"}


    @staticmethod
    def _get_admin_token_directory():
        """
        Get path to admin token storage directory.
        Uses AppData\Local\Observo\Admin on Windows, ~/.observo/Admin on Linux/Mac.
        """
        if sys.platform == "win32":
            admin_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo", "Admin")
        else:
            admin_dir = os.path.join(os.path.expanduser("~"), ".observo", "Admin")
        
        os.makedirs(admin_dir, exist_ok=True)
        return admin_dir

    @staticmethod
    def save_token_to_file(token: str, path=None):
        """
        Save JWT token locally in admin-specific directory.
        
        Args:
            token: JWT access token
            path: Optional custom path (defaults to Admin/admin_token.txt)
        """
        try:
            if path is None:
                # Use admin-specific directory
                admin_dir = BackendAuthAdmin._get_admin_token_directory()
                path = os.path.join(admin_dir, "admin_token.txt")
            
            with open(path, "w") as f:
                f.write(token)
        except Exception as e:
            print(f"[AuthClient] Failed to save token: {e}")

    @staticmethod
    def load_token_from_file(path=None):
        """
        Load JWT token from file and restore into BaseClient.
        
        Args:
            path: Optional custom path (defaults to Admin/admin_token.txt)
        
        Returns:
            str: Token if found, None otherwise
        """
        try:
            if path is None:
                # Use admin-specific directory
                admin_dir = BackendAuthAdmin._get_admin_token_directory()
                path = os.path.join(admin_dir, "admin_token.txt")
            
            with open(path, "r") as f:
                token = f.read().strip()
                if token:
                    BaseClient.set_token(token)
                    return token
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"[AuthClient] Failed to load token: {e}")
        return None
