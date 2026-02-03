# backend/api_client/base_client.py
class BaseClient:
    TOKEN = None  # Access token
    REFRESH_TOKEN = None  # Refresh token

    @classmethod
    def set_token(cls, token):
        cls.TOKEN = token

    @classmethod
    def set_refresh_token(cls, refresh_token):
        cls.REFRESH_TOKEN = refresh_token

    @classmethod
    def auth_header(cls):
        return {"Authorization": f"Bearer {cls.TOKEN}"} if cls.TOKEN else {}
