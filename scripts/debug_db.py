import asyncio
import logging
import os
import sys

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.core.config import config
from src.core.database import AsyncClickHouseClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def debug_db():
    db = AsyncClickHouseClient()
    
    logger.info(f"Connecting to host: {config.CLICKHOUSE_HOST}")
    logger.info(f"Target Database: {config.CLICKHOUSE_DB}")
    
    # Check databases
    dbs = await db.query("SHOW DATABASES")
    logger.info(f"Databases found: {[r[0] for r in dbs]}")
    
    # Check tables in target DB
    try:
        tables = await db.query(f"SHOW TABLES FROM {config.CLICKHOUSE_DB}")
        logger.info(f"Tables in {config.CLICKHOUSE_DB}: {[r[0] for r in tables]}")
        
        # Check counts
        if 'scam_targets' in [r[0] for r in tables]:
            count = await db.query(f"SELECT count() FROM {config.CLICKHOUSE_DB}.scam_targets")
            logger.info(f"Rows in {config.CLICKHOUSE_DB}.scam_targets: {count[0][0]}")
            
            # Describe
            desc = await db.query(f"DESCRIBE {config.CLICKHOUSE_DB}.scam_targets")
            columns = [r[0] for r in desc]
            logger.info(f"Columns in scam_targets: {columns}")
            
            if 'generated_system_prompt' not in columns:
                logger.error("CRITICAL: 'generated_system_prompt' column MISSING!")
            else:
                logger.info("Column 'generated_system_prompt' exists.")
                
    except Exception as e:
        logger.error(f"Error inspecting target DB: {e}")

    # Check tables in default DB
    try:
        tables_def = await db.query("SHOW TABLES FROM default")
        logger.info(f"Tables in default: {[r[0] for r in tables_def]}")
        
        if 'scam_targets' in [r[0] for r in tables_def]:
            count = await db.query("SELECT count() FROM default.scam_targets")
            logger.info(f"Rows in default.scam_targets: {count[0][0]}")
    except Exception as e:
        logger.error(f"Error inspecting default DB: {e}")

if __name__ == "__main__":
    asyncio.run(debug_db())
