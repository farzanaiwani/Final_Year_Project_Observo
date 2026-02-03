# backend/api_client/backend_highrisk.py
import os
import httpx
from backend.api_client.base_client import BaseClient

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8001")

class BackendHighRiskUserMonitoring(BaseClient):
    """Handles communication with FastAPI /high-risk-users routes."""

    @classmethod
    async def fetch_high_risk_users(cls, threshold: int = 3):
        """GET /high-risk-users — Fetch all users above the threshold."""
        headers = cls.auth_header()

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
                        f"{base}/high-risk-users/",
                        params={"threshold": threshold},
                        headers=headers,
                        timeout=10,
                    )
                    r.raise_for_status()
                    return r.json()
                except httpx.ConnectError:
                    continue
                except httpx.RequestError as e:
                    print(f"[HighRisk] Connection error fetching high-risk users: {e}")
                    return []
                except httpx.HTTPStatusError as e:
                    print(f"[HighRisk] HTTP error fetching high-risk users: {e}")
                    return []

        print("[HighRisk] Connection error fetching high-risk users: All connection attempts failed")
        return []
