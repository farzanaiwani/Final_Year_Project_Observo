import os
import asyncio
import sys

# Ensure project root on path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.append(ROOT)

from backend.api_client.base_client import BaseClient
from backend.api_client.backend_app_monitoring import BackendAppMonitoring
from backend.api_client.backend_doc_monitoring import BackendDocMonitoring
from backend.api_client.backend_ocr import BackendOCRMonitoring
from backend.api_client.backend_high_risk_user import BackendHighRiskUserMonitoring
from backend.api_client.backend_detection_log import DetectionLogsBackend
from backend.api_client.backend_users import BackendUserMonitoring


async def main():
    token_path = os.path.join(ROOT, "admin_token.txt")
    if not os.path.exists(token_path):
        print("ADMIN_TOKEN: missing admin_token.txt")
        return
    with open(token_path, "r", encoding="utf-8") as f:
        token = f.read().strip()
    BaseClient.set_token(token)

    print("Verifying API fallback: primary 8001, fallback 8000")

    async def safe_call(label, coro):
        try:
            res = await coro
            # Normalize to length or status where applicable
            if isinstance(res, dict):
                if "results" in res and isinstance(res["results"], list):
                    print(f"{label}: ok results={len(res['results'])}")
                else:
                    print(f"{label}: ok keys={list(res.keys())}")
            elif isinstance(res, list):
                print(f"{label}: ok count={len(res)}")
            elif isinstance(res, str):
                print(f"{label}: ok text={res[:60]}...")
            else:
                print(f"{label}: ok type={type(res)}")
        except Exception as e:
            print(f"{label}: error {e}")

    await safe_call("apps.fetch", BackendAppMonitoring.fetch_apps())
    await safe_call("docs.fetch", BackendDocMonitoring.fetch_documents())
    await safe_call("ocr.keywords.fetch", BackendOCRMonitoring.fetch_ocr_keywords())
    await safe_call("highrisk.fetch", BackendHighRiskUserMonitoring.fetch_high_risk_users())
    await safe_call("logs.fetch", DetectionLogsBackend.fetch_logs())
    await safe_call("users.fetch", BackendUserMonitoring.fetch_all_users())


if __name__ == "__main__":
    asyncio.run(main())