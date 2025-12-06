import asyncio
import logging
import os
import sys

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.config import config
from src.core.database import AsyncClickHouseClient

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def main():
    db = AsyncClickHouseClient()
    
    print("Checking total rows...")
    rows = await db.query("SELECT count() FROM scam_messages")
    print(f"Total rows: {rows[0][0]}")

    target_id = config.TARGET_USER_ID
    if target_id:
        target_id = int(target_id)
        print(f"Checking rows for target {target_id}...")
        try:
            rows = await db.query(f"SELECT count() FROM scam_messages WHERE chat_id = {target_id}")
            print(f"Rows for target: {rows[0][0]}")
        except Exception as e:
            print(f"Error counting target rows: {e}")

        print("Running the failing query...")
        query = """
        SELECT timestamp, sender, content, media_type, thinking_process, tool_calls 
        FROM scam_messages 
        WHERE chat_id = %(chat_id)d 
        ORDER BY timestamp DESC
        LIMIT %(limit)d
        """
        try:
            # Reproduce exactly what scheduler does
            rows = await db.query(query, parameters={'chat_id': target_id, 'limit': 1})
            print(f"Success! Got {len(rows)} rows.")
            if rows:
                print(f"First row timestamp: {rows[0][0]}")
        except Exception as e:
            print(f"Reproduced error: {e}")

if __name__ == '__main__':
    asyncio.run(main())
