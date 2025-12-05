import asyncio
import logging
import os
import pathlib
from datetime import datetime
from typing import Any

import clickhouse_connect
from clickhouse_connect.driver import Client
from dotenv import load_dotenv

load_dotenv("/home/agruzdov/.envs/.env")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AsyncClickHouseClient:
    def __init__(self):
        self.host = os.getenv("CLICKHOUSE_HOST", "localhost")
        self.port = int(os.getenv("CLICKHOUSE_PORT", "8123"))
        self.user = os.getenv("CLICKHOUSE_USER", "default")
        self.password = os.getenv("CLICKHOUSE_PASSWORD", "")
        self.database = os.getenv("CLICKHOUSE_DB", "default")
        self.secure = os.getenv("CLICKHOUSE_SECURE", "False").lower() == "true"
        self._client: Client | None = None

    def _get_client(self) -> Client:
        if self._client is None:
            self._client = clickhouse_connect.get_client(
                host=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                database=self.database,
                secure=self.secure
            )
        return self._client

    async def execute(self, query: str, parameters: dict[str, Any] | None = None):
        """Executes a query asynchronously using a thread."""
        def _exec():
            client = self._get_client()
            return client.command(query, parameters=parameters)
        
        return await asyncio.to_thread(_exec)

    async def query(self, query: str, parameters: dict[str, Any] | None = None):
        """Executes a query and returns results asynchronously."""
        def _query():
            client = self._get_client()
            return client.query(query, parameters=parameters).result_rows
        
        return await asyncio.to_thread(_query)

    async def init_db(self):
        """Initializes the database schema."""
        logger.info(f"Initializing ClickHouse database schema at {self.host}:{self.port}...")
        
        # Read schema from SQL file
        # Updated path relative to src/core/database.py -> src/sql/schema.sql
        sql_path = pathlib.Path(__file__).parent.parent / "sql" / "schema.sql"
        if not sql_path.exists():
            raise FileNotFoundError(f"Schema file not found at {sql_path}")
            
        create_table_sql = sql_path.read_text()
        await self.execute(create_table_sql)
        
        # Check if columns exist (migration logic)
        # This ensures we add columns if the table was created with an older schema
        alter_columns = [
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS input_tokens Int32 DEFAULT 0",
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS output_tokens Int32 DEFAULT 0",
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS cost Float32 DEFAULT 0.0",
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS model String DEFAULT ''"
        ]
        for alter in alter_columns:
             await self.execute(alter)

        logger.info("Database schema initialized.")

    async def insert_message(self, 
                             chat_id: int, 
                             sender: str, 
                             content: str, 
                             media_type: str = "text",
                             thinking_process: str = "",
                             tool_calls: str = "",
                             input_tokens: int = 0,
                             output_tokens: int = 0,
                             cost: float = 0.0,
                             model: str = ""):
        """Inserts a message into the database."""
        def _insert():
            client = self._get_client()
            data = [[
                datetime.now(),
                chat_id,
                sender,
                content,
                media_type,
                thinking_process,
                tool_calls,
                input_tokens,
                output_tokens,
                cost,
                model
            ]]
            client.insert('scam_messages', data, column_names=[
                'timestamp', 'chat_id', 'sender', 'content', 'media_type', 
                'thinking_process', 'tool_calls', 'input_tokens', 'output_tokens', 'cost', 'model'
            ])
            
        await asyncio.to_thread(_insert)
        logger.info(f"Message saved to DB: {sender} -> {chat_id} (Cost: ${cost:.6f})")

    async def get_history(self, chat_id: int, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieves chat history."""
        query = """
        SELECT timestamp, sender, content, media_type, thinking_process, tool_calls 
        FROM scam_messages 
        WHERE chat_id = %(chat_id)d 
        ORDER BY timestamp ASC
        LIMIT %(limit)d
        """
        
        rows = await self.query(query, parameters={'chat_id': chat_id, 'limit': limit})
        
        history = []
        for row in rows:
            history.append({
                'timestamp': row[0],
                'sender': row[1],
                'content': row[2],
                'media_type': row[3],
                'thinking_process': row[4],
                'tool_calls': row[5]
            })
        return history
