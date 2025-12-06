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

async def list_roles():
    db = AsyncClickHouseClient()
    
    try:
        print(f"Checking database: {config.CLICKHOUSE_DB}")
        query = f"SELECT chat_id, username, persona, target_role, status FROM {config.CLICKHOUSE_DB}.scam_targets"
        rows = await db.query(query)
        
        print("\n=== CURRENT USER ROLES ===")
        print(f"{'Chat ID':<15} | {'Username':<15} | {'Bot Persona':<20} | {'Target Role':<15} | {'Status':<10}")
        print("-" * 90)
        
        for r in rows:
            chat_id, username, persona, target_role, status = r
            username = username if username else "N/A"
            print(f"{chat_id:<15} | {username:<15} | {persona:<20} | {target_role:<15} | {status:<10}")
            
    except Exception as e:
        logger.error(f"Error querying roles: {e}")

if __name__ == "__main__":
    asyncio.run(list_roles())
