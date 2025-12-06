import asyncio
import logging
import sys
import os

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient
from src.core.config import config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def main():
    db = AsyncClickHouseClient()
    
    print("Checking running processes...")
    try:
        query = """
        SELECT query_id, user, elapsed, memory_usage, query 
        FROM system.processes
        ORDER BY memory_usage DESC
        LIMIT 10
        """
        rows = await db.query(query)
        for r in rows:
            print(f"User: {r[1]}, Elapsed: {r[2]}s, Mem: {r[3]} bytes, Query: {r[4][:50]}...")
    except Exception as e:
        print(f"Error checking processes: {e}")

    print("\nChecking memory usage settings...")
    try:
        query = "SELECT name, value, changed, description FROM system.settings WHERE name LIKE '%memory%'"
        rows = await db.query(query)
        for r in rows:
            if 'max_memory_usage' in r[0]:
                print(f"{r[0]}: {r[1]}")
    except Exception as e:
        print(f"Error checking settings: {e}")

if __name__ == '__main__':
    asyncio.run(main())
