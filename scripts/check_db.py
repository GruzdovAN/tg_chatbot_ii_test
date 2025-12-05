import asyncio
import logging
import os
import sys

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Force reload env to ensure we see what's actually loaded
from dotenv import load_dotenv

from src.core.database import AsyncClickHouseClient

load_dotenv("/home/agruzdov/.envs/.env", override=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def check_connection():
    client = AsyncClickHouseClient()
    print("Checking connection to ClickHouse...")
    print(f"Host: {client.host}")
    print(f"Port: {client.port}")
    print(f"User: {client.user}")
    print(f"Database: {client.database}")
    print(f"Secure: {client.secure}")
    
    try:
        # Simple query to check connection
        version = await client.execute("SELECT version()")
        print(f"✅ Connection successful! ClickHouse Version: {version}")
        
        # Check table existence
        exists = await client.execute("EXISTS TABLE scam_messages")
        if exists:
            print("✅ Table 'scam_messages' exists.")
            # Check columns
            desc = await client.query("DESCRIBE scam_messages")
            print("Table Schema:")
            for row in desc:
                print(f" - {row[0]} ({row[1]})")
        else:
            print("⚠️ Table 'scam_messages' does not exist yet (run init_db.py).")
            
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        sys.exit(1)
    finally:
        if client._client:
            client._client.close()

if __name__ == "__main__":
    asyncio.run(check_connection())
