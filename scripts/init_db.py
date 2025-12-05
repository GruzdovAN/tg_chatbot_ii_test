import asyncio
import logging
import os
import sys

from dotenv import load_dotenv

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient

load_dotenv("/home/agruzdov/.envs/.env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def init_db():
    """Initializes the database by running DDL statements."""
    db = AsyncClickHouseClient()
    try:
        logger.info("Starting database initialization...")
        await db.init_db()
        logger.info("Database initialization completed successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
    finally:
        if db._client:
            db._client.close()

if __name__ == "__main__":
    asyncio.run(init_db())
