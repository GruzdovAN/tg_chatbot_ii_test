import pytest
import sys
import os
import logging

# Add project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient
from src.core.ai_engine import AIEngine
from src.core.config import config

# Set logging
logging.basicConfig(level=logging.INFO)

@pytest.fixture(scope="session")
def event_loop():
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
async def real_db():
    """
    Fixture for real database connection.
    Uses a test database name to avoid clashing with production.
    """
    # Override config DB name for tests
    original_db = config.CLICKHOUSE_DB
    test_db = "scam_defender_test_db"
    
    # We need to patch the config object or just init client with specific DB if possible.
    # The client reads from config global. Let's patch it.
    config.CLICKHOUSE_DB = test_db
    
    db = AsyncClickHouseClient()
    
    # Ensure test DB exists and is clean
    # We need to connect to default to create the test DB
    try:
        await db.execute(f"CREATE DATABASE IF NOT EXISTS {test_db}", database="default")
        # Init schema in test DB
        await db.init_db() 
    except Exception as e:
        logging.error(f"Failed to setup test DB: {e}")
        pytest.skip("Database not available")

    yield db
    
    # Cleanup (Optional: Drop DB after tests?)
    # await db.execute(f"DROP DATABASE IF EXISTS {test_db}", database="default")
    config.CLICKHOUSE_DB = original_db

@pytest.fixture(scope="session")
async def real_ai():
    """Fixture for real AI engine with credentials from env."""
    if not config.VERTEX_PROJECT_ID:
        pytest.skip("VERTEX_PROJECT_ID not set, skipping AI integration tests")
        
    ai = AIEngine()
    return ai

@pytest.fixture(scope="session")
def vcr_config():
    return {
        "filter_headers": ["authorization", "x-goog-api-key"],
        "ignore_localhost": True,
    }



