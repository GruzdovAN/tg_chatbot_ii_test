import asyncio
import logging
import os
import sys

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient
from src.core.config import config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def migrate_cost_column():
    """Migrates the cost column from Float32 to Float64."""
    db = AsyncClickHouseClient()
    try:
        logger.info("Starting migration: ALTER TABLE scam_messages MODIFY COLUMN cost Float64")
        await db.execute("ALTER TABLE scam_messages MODIFY COLUMN cost Float64")
        logger.info("Migration completed successfully.")
    except Exception as e:
        logger.error(f"Failed to migrate database: {e}")
    finally:
        if db._client:
            await db._client.close()

if __name__ == "__main__":
    asyncio.run(migrate_cost_column())

