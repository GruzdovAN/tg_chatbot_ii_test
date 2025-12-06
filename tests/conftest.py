import logging
import os
import sys

import pytest
import pytest_asyncio

# Add project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.ai_engine import AIEngine
from src.core.config import config
from src.core.database import AsyncClickHouseClient

# Set logging
logging.basicConfig(level=logging.INFO)

# No manual event_loop fixture needed for pytest-asyncio >= 0.23 if configured properly,
# but to be safe and define scope:
@pytest.fixture(scope="session")
def event_loop():
    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def real_db():
    """
    Fixture for real database connection.
    """
    # Override config DB name for tests
    original_db = config.CLICKHOUSE_DB
    test_db = "scam_defender_test_db"
    
    config.CLICKHOUSE_DB = test_db
    
    db = AsyncClickHouseClient()
    
    try:
        await db.execute(f"CREATE DATABASE IF NOT EXISTS {test_db}", database="default")
        await db.init_db() 
    except Exception as e:
        logging.error(f"Failed to setup test DB: {e}")
        pytest.skip("Database not available")

    yield db
    
    config.CLICKHOUSE_DB = original_db

@pytest_asyncio.fixture(scope="session", loop_scope="session")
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



