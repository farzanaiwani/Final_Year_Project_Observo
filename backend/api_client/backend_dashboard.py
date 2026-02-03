# backend/api_client/backend_dashboard.py
import os
import httpx
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

class DashboardBackend(BaseClient):
    """Handles API communication for Dashboard metrics."""

    @classmethod
    async def fetch_dashboard_data(cls, period="today"):
        """Fetch the entire dashboard dataset."""
        headers = cls.auth_header()

        # Try explicit base URL first, then common local ports
        candidates = []
        seen = set()
        for url in [BASE_URL, "http://127.0.0.1:8001", "http://127.0.0.1:8000"]:
            if url and url not in seen:
                candidates.append(url)
                seen.add(url)

        for base in candidates:
            async with httpx.AsyncClient(trust_env=False) as client:
                try:
                    r = await client.get(
                        f"{base}/dashboard/",
                        params={"period": period},
                        headers=headers,
                        timeout=10,
                    )
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    # Try next candidate base URL
                    continue
                except httpx.RequestError as e:
                    print(f"[DashboardBackend] Connection error: {e}")
                    return None
                except httpx.HTTPStatusError as e:
                    print(f"[DashboardBackend] HTTP error: {e}")
                    return None

        print("[DashboardBackend] Connection error: All connection attempts failed")
        return None
