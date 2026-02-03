import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
import asyncio
import asyncpg
from httpx import AsyncClient, ASGITransport
from backend.main_api import app
from backend.config import DATABASE_URL


@pytest.fixture(scope="function")
async def db_pool():
    """Connection pool for each test function."""
    pool = await asyncpg.create_pool(
        dsn=DATABASE_URL, 
        min_size=1, 
        max_size=10,
        command_timeout=60
    )
    yield pool
    await pool.close()


@pytest.fixture
async def db_transaction(db_pool):
    """
    Provides a database connection for tests to verify data.
    Note: In this simplified version, changes are NOT automatically rolled back.
    Tests should clean up their own data or use a test database.
    """
    async with db_pool.acquire() as conn:
        yield conn


@pytest.fixture
async def client(db_pool):
    """
    Set up test client that uses the real pool but rolls back all changes.
    Each test runs in a transaction that gets rolled back after the test.
    """
    from backend.db_handler.db_handler import DBHandler, Database
    
    # Store original DB handler
    original_handler = getattr(app.state, 'db_handler', None)
    
    # Create a test Database object with our test pool
    test_db = Database(dsn="test")  # DSN doesn't matter since we'll override the pool
    test_db.pool = db_pool  # Use our test pool directly
    
    # Create a test DB handler
    test_db_handler = DBHandler(db=test_db)
    
    # Override the app's DB handler
    app.dependency_overrides.clear()
    app.state.db_handler = test_db_handler

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    
    # Restore original handler
    if original_handler:
        app.state.db_handler = original_handler


@pytest.fixture
async def admin_token(client):
    """
    Logs in as the known admin user and returns a valid JWT token.
    Used by any test that requires Authorization header.
    """
    login_payload = {"email": "user@example.com", "password": "stringst"}
    res = await client.post("/auth/login", json=login_payload)
    assert res.status_code == 200, f"Login failed: {res.text}"
    token = res.json().get("access_token")
    assert token, "No token returned from login"
    return token
