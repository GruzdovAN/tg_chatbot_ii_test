import asyncio
import logging
import pathlib
from datetime import datetime
from typing import Any

import clickhouse_connect
from clickhouse_connect.driver import Client

from src.core.config import config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AsyncClickHouseClient:
    def __init__(self):
        self.host = config.CLICKHOUSE_HOST
        self.port = config.CLICKHOUSE_PORT
        self.user = config.CLICKHOUSE_USER
        self.password = config.CLICKHOUSE_PASSWORD
        self.database = config.CLICKHOUSE_DB
        self.secure = config.CLICKHOUSE_SECURE
        self._client: Client | None = None

    def _get_client(self) -> Client:
        if self._client is None:
            self._client = clickhouse_connect.get_client(
                host=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                database=self.database,
                secure=self.secure,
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

        # Read legacy schema from SQL file
        sql_path = pathlib.Path(__file__).parent.parent / "sql" / "schema.sql"
        if not sql_path.exists():
            raise FileNotFoundError(f"Schema file not found at {sql_path}")

        # Split SQL by semicolon to execute multiple statements
        create_table_sql = sql_path.read_text()
        statements = [s.strip() for s in create_table_sql.split(";") if s.strip()]

        for stmt in statements:
            await self.execute(stmt)

        # Check if columns exist (migration logic)
        # This ensures we add columns if the table was created with an older schema
        alter_columns = [
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS input_tokens Int32 DEFAULT 0",
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS output_tokens Int32 DEFAULT 0",
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS cost Float64 DEFAULT 0.0",
            "ALTER TABLE scam_messages ADD COLUMN IF NOT EXISTS model String DEFAULT ''",
            "ALTER TABLE scam_targets ADD COLUMN IF NOT EXISTS target_role String DEFAULT 'scammer'",
            "ALTER TABLE scam_targets ADD COLUMN IF NOT EXISTS context_log String DEFAULT ''",
        ]
        for alter in alter_columns:
            try:
                await self.execute(alter)
            except Exception as e:
                logger.warning(f"Could not apply alter: {alter}, error: {e}")

        # Initialize universal tables (new schema)
        await self.init_universal_schema()

        # Initialize accounts schema (new tables for accounts and chat history)
        await self.init_accounts_schema()

        logger.info("Database schema initialized.")

        # Migrate targets from .env to DB
        await self.migrate_env_targets()

    async def init_universal_schema(self):
        """Initializes universal RolePlay Bot tables."""
        logger.info("Initializing universal schema...")

        migration_path = pathlib.Path(__file__).parent.parent / "sql" / "migration_universal.sql"
        if not migration_path.exists():
            logger.warning(f"Universal migration file not found at {migration_path}")
            return

        migration_sql = migration_path.read_text()
        statements = [s.strip() for s in migration_sql.split(";") if s.strip()]

        for stmt in statements:
            if stmt:
                try:
                    await self.execute(stmt)
                except Exception as e:
                    logger.warning(f"Could not execute migration statement: {e}")

        logger.info("Universal schema initialized.")

    async def init_accounts_schema(self):
        """Initializes accounts and chat history tables."""
        logger.info("Initializing accounts schema...")

        accounts_schema_path = pathlib.Path(__file__).parent.parent / "sql" / "schema_accounts.sql"
        if not accounts_schema_path.exists():
            logger.warning(f"Accounts schema file not found at {accounts_schema_path}")
            return

        schema_sql = accounts_schema_path.read_text()
        statements = [s.strip() for s in schema_sql.split(";") if s.strip()]

        for stmt in statements:
            if stmt:
                try:
                    await self.execute(stmt)
                except Exception as e:
                    logger.warning(f"Could not execute accounts schema statement: {e}")

        logger.info("Accounts schema initialized.")

    async def migrate_env_targets(self):
        """Migrates TARGET_USER_IDS from config to scam_targets table."""
        if not config.TARGET_USER_IDS:
            return

        logger.info(f"Migrating {len(config.TARGET_USER_IDS)} targets from .env to DB...")

        # Check if exists first.
        try:
            existing_ids_rows = await self.query("SELECT chat_id FROM scam_targets")
            existing_ids = {row[0] for row in existing_ids_rows}
        except Exception:
            existing_ids = set()

        new_targets = []
        for tid in config.TARGET_USER_IDS:
            if tid not in existing_ids:
                new_targets.append([
                    tid,
                    "",  # username unknown
                    "active",
                    "default",
                    "scammer",
                    "",
                    datetime.now(),
                    "Imported from .env",
                ])

        if new_targets:

            def _insert():
                client = self._get_client()
                client.insert(
                    "scam_targets",
                    new_targets,
                    column_names=[
                        "chat_id",
                        "username",
                        "status",
                        "persona",
                        "target_role",
                        "context_log",
                        "created_at",
                        "notes",
                    ],
                )

            await asyncio.to_thread(_insert)
            logger.info(f"Migrated {len(new_targets)} new targets.")
        else:
            logger.info("No new targets to migrate.")

    async def get_active_targets(self) -> list[dict[str, Any]]:
        """Returns a list of active targets with their settings."""
        try:
            query = "SELECT chat_id, persona FROM scam_targets WHERE status = 'active'"
            rows = await self.query(query)
            return [{"chat_id": r[0], "persona": r[1]} for r in rows]
        except Exception:
            return []

    async def get_target_persona(self, chat_id: int) -> str:
        """Gets persona for a specific target."""
        try:
            query = f"SELECT persona FROM scam_targets WHERE chat_id = {chat_id}"
            rows = await self.query(query)
            if rows:
                return rows[0][0]
        except Exception:
            pass
        return "default"

    async def update_generated_prompt(self, chat_id: int, prompt: str):
        """Updates the generated system prompt for a target."""
        try:
            prompt_esc = prompt.replace("'", "\\'")
            await self.execute(
                f"ALTER TABLE scam_targets UPDATE generated_system_prompt = '{prompt_esc}' WHERE chat_id = {chat_id}"
            )
        except Exception as e:
            logger.error(f"Error updating prompt for {chat_id}: {e}")

    async def get_target_generated_prompt(self, chat_id: int) -> str:
        """Gets the generated prompt for a target."""
        try:
            query = f"SELECT generated_system_prompt FROM scam_targets WHERE chat_id = {chat_id}"
            rows = await self.query(query)
            if rows:
                return rows[0][0]
        except Exception:
            pass
        return ""

    async def get_target_info(self, chat_id: int) -> dict[str, Any] | None:
        """Returns full target info: status, persona, target_role, context_log, generated_system_prompt."""
        try:
            # ClickHouse doesn't support SELECT * easily in async client without mapping
            query = (
                f"SELECT status, persona, target_role, context_log, generated_system_prompt "
                f"FROM scam_targets WHERE chat_id = {chat_id}"
            )
            rows = await self.query(query)
            if rows:
                return {
                    "status": rows[0][0],
                    "persona": rows[0][1],
                    "target_role": rows[0][2],
                    "context_log": rows[0][3],
                    "generated_system_prompt": rows[0][4],
                }
        except Exception as e:
            logger.error(f"Error getting target info for {chat_id}: {e}")
        return None

    async def update_target_context(self, chat_id: int, context_log: str):
        """Updates the context_log for a target."""
        # ClickHouse updates are heavy, but infrequent updates are okay.
        try:
            # Escape single quotes for SQL
            escaped_context = context_log.replace("'", "\\'")
            await self.execute(
                f"ALTER TABLE scam_targets UPDATE context_log = '{escaped_context}' WHERE chat_id = {chat_id}"
            )
        except Exception as e:
            logger.error(f"Error updating context for {chat_id}: {e}")

    async def update_target_role(self, chat_id: int, role: str):
        """Updates the target_role for a target."""
        try:
            escaped_role = role.replace("'", "\\'")
            await self.execute(
                f"ALTER TABLE scam_targets UPDATE target_role = '{escaped_role}' WHERE chat_id = {chat_id}"
            )
        except Exception as e:
            logger.error(f"Error updating role for {chat_id}: {e}")

    async def add_target(self, chat_id: int, username: str = "", persona: str = "default"):
        """Adds a new target or updates existing."""
        try:
            exists = await self.query(f"SELECT count() FROM scam_targets WHERE chat_id = {chat_id}")
            if exists[0][0] == 0:

                def _insert():
                    client = self._get_client()
                    client.insert(
                        "scam_targets",
                        [[chat_id, username, "active", persona, "scammer", "", datetime.now(), "Auto-added"]],
                        column_names=[
                            "chat_id",
                            "username",
                            "status",
                            "persona",
                            "target_role",
                            "context_log",
                            "created_at",
                            "notes",
                        ],
                    )

                await asyncio.to_thread(_insert)
        except Exception as e:
            logger.error(f"Error adding target: {e}")

    async def insert_message(
        self,
        chat_id: int,
        sender: str,
        content: str,
        media_type: str = "text",
        thinking_process: str = "",
        tool_calls: str = "",
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost: float = 0.0,
        model: str = "",
    ):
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
                model,
            ]]
            client.insert(
                "scam_messages",
                data,
                column_names=[
                    "timestamp",
                    "chat_id",
                    "sender",
                    "content",
                    "media_type",
                    "thinking_process",
                    "tool_calls",
                    "input_tokens",
                    "output_tokens",
                    "cost",
                    "model",
                ],
            )

        await asyncio.to_thread(_insert)
        logger.info(f"Message saved to DB: {sender} -> {chat_id} (Cost: ${cost:.6f})")

    async def get_history(self, chat_id: int, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieves chat history."""
        # Get N latest messages
        query = """
        SELECT timestamp, sender, content, media_type, thinking_process, tool_calls 
        FROM scam_messages 
        WHERE chat_id = %(chat_id)d 
        ORDER BY timestamp DESC
        LIMIT %(limit)d
        """

        rows = await self.query(query, parameters={"chat_id": chat_id, "limit": limit})

        history = []
        for row in rows:
            history.append({
                "timestamp": row[0],
                "sender": row[1],
                "content": row[2],
                "media_type": row[3],
                "thinking_process": row[4],
                "tool_calls": row[5],
            })

        # Return in chronological order (oldest to newest)
        return list(reversed(history))

    # ========== Universal Schema Methods ==========

    async def get_persona(self, persona_id: str) -> dict[str, Any] | None:
        """Gets persona configuration by ID."""
        try:
            query = f"SELECT id, name, description, system_prompt_template, style_guide, engagement_policy, proactive_delay_min_minutes, proactive_delay_max_minutes, dynamic_context_fields FROM personas WHERE id = '{persona_id}'"
            rows = await self.query(query)
            if rows:
                return {
                    "id": rows[0][0],
                    "name": rows[0][1],
                    "description": rows[0][2],
                    "system_prompt_template": rows[0][3],
                    "style_guide": rows[0][4],
                    "engagement_policy": rows[0][5],
                    "proactive_delay_min_minutes": rows[0][6],
                    "proactive_delay_max_minutes": rows[0][7],
                    "dynamic_context_fields": rows[0][8],
                }
        except Exception as e:
            logger.error(f"Error getting persona {persona_id}: {e}")
        return None

    async def get_all_personas(self) -> list[dict[str, Any]]:
        """Gets all persona configurations."""
        try:
            query = "SELECT id, name, description, system_prompt_template, style_guide, engagement_policy FROM personas"
            rows = await self.query(query)
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "description": r[2],
                    "system_prompt_template": r[3],
                    "style_guide": r[4],
                    "engagement_policy": r[5],
                }
                for r in rows
            ]
        except Exception:
            return []

    async def upsert_persona(
        self,
        persona_id: str,
        name: str,
        description: str = "",
        system_prompt_template: str = "",
        style_guide: str = "",
        engagement_policy: str = "reactive",
        proactive_delay_min_minutes: int = 10,
        proactive_delay_max_minutes: int = 60,
        dynamic_context_fields: str = "{}",
    ):
        """Creates or updates a persona configuration."""
        try:
            # Check if exists
            existing = await self.get_persona(persona_id)
            if existing:
                # Update
                prompt_esc = system_prompt_template.replace("'", "\\'")
                style_esc = style_guide.replace("'", "\\'")
                desc_esc = description.replace("'", "\\'")
                await self.execute(
                    f"ALTER TABLE personas UPDATE "
                    f"name = '{name}', "
                    f"description = '{desc_esc}', "
                    f"system_prompt_template = '{prompt_esc}', "
                    f"style_guide = '{style_esc}', "
                    f"engagement_policy = '{engagement_policy}', "
                    f"proactive_delay_min_minutes = {proactive_delay_min_minutes}, "
                    f"proactive_delay_max_minutes = {proactive_delay_max_minutes}, "
                    f"dynamic_context_fields = '{dynamic_context_fields}', "
                    f"updated_at = now() "
                    f"WHERE id = '{persona_id}'"
                )
            else:
                # Insert
                prompt_esc = system_prompt_template.replace("'", "\\'")
                style_esc = style_guide.replace("'", "\\'")
                desc_esc = description.replace("'", "\\'")
                def _insert():
                    client = self._get_client()
                    client.insert(
                        "personas",
                        [[persona_id, name, desc_esc, prompt_esc, style_esc, engagement_policy, proactive_delay_min_minutes, proactive_delay_max_minutes, dynamic_context_fields, datetime.now(), datetime.now()]],
                        column_names=[
                            "id",
                            "name",
                            "description",
                            "system_prompt_template",
                            "style_guide",
                            "engagement_policy",
                            "proactive_delay_min_minutes",
                            "proactive_delay_max_minutes",
                            "dynamic_context_fields",
                            "created_at",
                            "updated_at",
                        ],
                    )
                await asyncio.to_thread(_insert)
        except Exception as e:
            logger.error(f"Error upserting persona {persona_id}: {e}")

    async def get_conversation(self, chat_id: int) -> dict[str, Any] | None:
        """Gets conversation info by chat_id."""
        try:
            query = (
                f"SELECT chat_id, username, status, agent_persona, user_role, context_log, "
                f"agent_style_analysis, user_style_analysis, generated_system_prompt, created_at, updated_at, notes "
                f"FROM conversations WHERE chat_id = {chat_id}"
            )
            rows = await self.query(query)
            if rows:
                return {
                    "chat_id": rows[0][0],
                    "username": rows[0][1],
                    "status": rows[0][2],
                    "agent_persona": rows[0][3],
                    "user_role": rows[0][4],
                    "context_log": rows[0][5],
                    "agent_style_analysis": rows[0][6],
                    "user_style_analysis": rows[0][7],
                    "generated_system_prompt": rows[0][8],
                    "created_at": rows[0][9],
                    "updated_at": rows[0][10],
                    "notes": rows[0][11],
                }
        except Exception as e:
            logger.error(f"Error getting conversation {chat_id}: {e}")
        return None

    async def get_active_conversations(self) -> list[dict[str, Any]]:
        """Returns a list of active conversations."""
        try:
            query = "SELECT chat_id, agent_persona FROM conversations WHERE status = 'active'"
            rows = await self.query(query)
            return [{"chat_id": r[0], "agent_persona": r[1]} for r in rows]
        except Exception:
            return []

    async def upsert_conversation(
        self,
        chat_id: int,
        username: str = "",
        status: str = "active",
        agent_persona: str = "default",
        user_role: str = "user",
        context_log: str = "",
        notes: str = "",
    ):
        """Creates or updates a conversation."""
        try:
            existing = await self.get_conversation(chat_id)
            if existing:
                # Update
                context_esc = context_log.replace("'", "\\'")
                notes_esc = notes.replace("'", "\\'")
                await self.execute(
                    f"ALTER TABLE conversations UPDATE "
                    f"username = '{username}', "
                    f"status = '{status}', "
                    f"agent_persona = '{agent_persona}', "
                    f"user_role = '{user_role}', "
                    f"context_log = '{context_esc}', "
                    f"notes = '{notes_esc}', "
                    f"updated_at = now() "
                    f"WHERE chat_id = {chat_id}"
                )
            else:
                # Insert
                context_esc = context_log.replace("'", "\\'")
                notes_esc = notes.replace("'", "\\'")
                def _insert():
                    client = self._get_client()
                    client.insert(
                        "conversations",
                        [[chat_id, username, status, agent_persona, user_role, context_esc, "", "", "", datetime.now(), datetime.now(), notes_esc]],
                        column_names=[
                            "chat_id",
                            "username",
                            "status",
                            "agent_persona",
                            "user_role",
                            "context_log",
                            "agent_style_analysis",
                            "user_style_analysis",
                            "generated_system_prompt",
                            "created_at",
                            "updated_at",
                            "notes",
                        ],
                    )
                await asyncio.to_thread(_insert)
        except Exception as e:
            logger.error(f"Error upserting conversation {chat_id}: {e}")

    async def insert_message_universal(
        self,
        chat_id: int,
        sender: str,  # 'user' or 'agent'
        content: str,
        timestamp: datetime | None = None,
        media_type: str = "text",
        thinking_process: str = "",
        tool_calls: str = "",
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost: float = 0.0,
        model: str = "",
    ):
        """Inserts a message into the universal messages table."""
        if timestamp is None:
            timestamp = datetime.now()

        def _insert():
            client = self._get_client()
            data = [[
                timestamp,
                chat_id,
                sender,  # Will be converted to Enum by ClickHouse
                content,
                media_type,
                thinking_process,
                tool_calls,
                input_tokens,
                output_tokens,
                cost,
                model,
            ]]
            client.insert(
                "messages",
                data,
                column_names=[
                    "timestamp",
                    "chat_id",
                    "sender",
                    "content",
                    "media_type",
                    "thinking_process",
                    "tool_calls",
                    "input_tokens",
                    "output_tokens",
                    "cost",
                    "model",
                ],
            )

        await asyncio.to_thread(_insert)
        logger.info(f"Message saved to DB: {sender} -> {chat_id} (Cost: ${cost:.6f})")

    async def get_history_universal(self, chat_id: int, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieves chat history from universal messages table."""
        query = """
        SELECT timestamp, sender, content, media_type, thinking_process, tool_calls 
        FROM messages 
        WHERE chat_id = %(chat_id)d 
        ORDER BY timestamp DESC
        LIMIT %(limit)d
        """

        rows = await self.query(query, parameters={"chat_id": chat_id, "limit": limit})

        history = []
        for row in rows:
            history.append({
                "timestamp": row[0],
                "sender": row[1],
                "content": row[2],
                "media_type": row[3],
                "thinking_process": row[4],
                "tool_calls": row[5],
            })

        # Return in chronological order (oldest to newest)
        return list(reversed(history))

    # ==================== Accounts Schema Methods ====================

    async def get_role_category(self, category_id: str) -> dict[str, Any] | None:
        """Gets role category by ID."""
        try:
            query = f"SELECT id, name, description, icon, sort_order FROM role_categories WHERE id = '{category_id}'"
            rows = await self.query(query)
            if rows:
                return {
                    "id": rows[0][0],
                    "name": rows[0][1],
                    "description": rows[0][2],
                    "icon": rows[0][3],
                    "sort_order": rows[0][4],
                }
        except Exception as e:
            logger.error(f"Error getting role category {category_id}: {e}")
        return None

    async def get_role(self, role_id: str) -> dict[str, Any] | None:
        """Gets role by ID."""
        try:
            query = (
                f"SELECT id, name, description, category_id, default_persona, response_delay_multiplier "
                f"FROM roles WHERE id = '{role_id}'"
            )
            rows = await self.query(query)
            if rows:
                return {
                    "id": rows[0][0],
                    "name": rows[0][1],
                    "description": rows[0][2],
                    "category_id": rows[0][3],
                    "default_persona": rows[0][4],
                    "response_delay_multiplier": rows[0][5],
                }
        except Exception as e:
            logger.error(f"Error getting role {role_id}: {e}")
        return None

    async def list_roles(self) -> list[dict[str, Any]]:
        """Lists all roles."""
        try:
            query = (
                "SELECT id, name, description, category_id, default_persona, response_delay_multiplier "
                "FROM roles ORDER BY id"
            )
            rows = await self.query(query)
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "description": r[2],
                    "category_id": r[3],
                    "default_persona": r[4],
                    "response_delay_multiplier": r[5],
                }
                for r in rows
            ]
        except Exception as e:
            logger.error(f"Error listing roles: {e}")
            return []

    async def get_account(self, account_id: int) -> dict[str, Any] | None:
        """Gets account by ID (chat_id)."""
        try:
            query = (
                f"SELECT id, name, username, role_id, status, phone, notes, created_at, updated_at "
                f"FROM accounts WHERE id = {account_id}"
            )
            rows = await self.query(query)
            if rows:
                return {
                    "id": rows[0][0],
                    "name": rows[0][1],
                    "username": rows[0][2],
                    "role_id": rows[0][3],
                    "status": rows[0][4],
                    "phone": rows[0][5],
                    "notes": rows[0][6],
                    "created_at": rows[0][7],
                    "updated_at": rows[0][8],
                }
        except Exception as e:
            logger.error(f"Error getting account {account_id}: {e}")
        return None

    async def list_accounts(self, status: str | None = None) -> list[dict[str, Any]]:
        """Lists all accounts, optionally filtered by status."""
        try:
            if status:
                query = (
                    f"SELECT id, name, username, role_id, status, phone, notes "
                    f"FROM accounts WHERE status = '{status}' ORDER BY name, id"
                )
            else:
                query = "SELECT id, name, username, role_id, status, phone, notes FROM accounts ORDER BY name, id"
            rows = await self.query(query)
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "username": r[2],
                    "role_id": r[3],
                    "status": r[4],
                    "phone": r[5],
                    "notes": r[6],
                }
                for r in rows
            ]
        except Exception as e:
            logger.error(f"Error listing accounts: {e}")
            return []

    async def upsert_account(
        self,
        account_id: int,
        name: str = "",
        username: str = "",
        role_id: str = "user",
        status: str = "active",
        phone: str = "",
        notes: str = "",
    ) -> bool:
        """Creates or updates an account."""
        try:
            existing = await self.get_account(account_id)
            if existing:
                # Update
                name_esc = name.replace("'", "\\'")
                username_esc = username.replace("'", "\\'")
                phone_esc = phone.replace("'", "\\'")
                notes_esc = notes.replace("'", "\\'")
                await self.execute(
                    f"ALTER TABLE accounts UPDATE "
                    f"name = '{name_esc}', "
                    f"username = '{username_esc}', "
                    f"role_id = '{role_id}', "
                    f"status = '{status}', "
                    f"phone = '{phone_esc}', "
                    f"notes = '{notes_esc}', "
                    f"updated_at = now() "
                    f"WHERE id = {account_id}"
                )
            else:
                # Insert
                name_esc = name.replace("'", "\\'")
                username_esc = username.replace("'", "\\'")
                phone_esc = phone.replace("'", "\\'")
                notes_esc = notes.replace("'", "\\'")

                def _insert():
                    client = self._get_client()
                    client.insert(
                        "accounts",
                        [[
                            account_id,
                            name_esc,
                            username_esc,
                            role_id,
                            status,
                            phone_esc,
                            notes_esc,
                            datetime.now(),
                            datetime.now(),
                        ]],
                        column_names=[
                            "id",
                            "name",
                            "username",
                            "role_id",
                            "status",
                            "phone",
                            "notes",
                            "created_at",
                            "updated_at",
                        ],
                    )

                await asyncio.to_thread(_insert)
            return True
        except Exception as e:
            logger.error(f"Error upserting account {account_id}: {e}")
            return False

    async def insert_chat_history(
        self,
        account_id: int,
        timestamp: datetime,
        sender: str,  # 'user' or 'agent'
        content: str,
        media_type: str = "text",
        media_file_id: str = "",
        media_path: str = "",
        message_id: int = 0,
        is_forwarded: bool = False,
        forwarded_from: str = "",
        thinking_process: str = "",
        tool_calls: str = "",
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost: float = 0.0,
        model: str = "",
    ) -> bool:
        """Inserts a message into chat_history."""
        try:
            content_esc = content.replace("'", "\\'")
            thinking_esc = thinking_process.replace("'", "\\'")
            tool_calls_esc = tool_calls.replace("'", "\\'")
            media_file_id_esc = media_file_id.replace("'", "\\'")
            media_path_esc = media_path.replace("'", "\\'")
            forwarded_from_esc = forwarded_from.replace("'", "\\'")

            # Determine sender enum value
            sender_enum = "user" if sender in ("user", "scammer") else "agent"

            def _insert():
                client = self._get_client()
                client.insert(
                    "chat_history",
                    [[
                        0,  # id will be auto-generated by ClickHouse
                        account_id,
                        timestamp,
                        sender_enum,
                        content_esc,
                        media_type,
                        media_file_id_esc,
                        media_path_esc,
                        message_id,
                        1 if is_forwarded else 0,
                        forwarded_from_esc,
                        thinking_esc,
                        tool_calls_esc,
                        input_tokens,
                        output_tokens,
                        cost,
                        model,
                        None,  # exported_at
                    ]],
                    column_names=[
                        "id",
                        "account_id",
                        "timestamp",
                        "sender",
                        "content",
                        "media_type",
                        "media_file_id",
                        "media_path",
                        "message_id",
                        "is_forwarded",
                        "forwarded_from",
                        "thinking_process",
                        "tool_calls",
                        "input_tokens",
                        "output_tokens",
                        "cost",
                        "model",
                        "exported_at",
                    ],
                )

            await asyncio.to_thread(_insert)
            return True
        except Exception as e:
            logger.error(f"Error inserting chat history: {e}")
            return False

    async def get_chat_history(self, account_id: int, limit: int = 100) -> list[dict[str, Any]]:
        """Gets chat history for an account."""
        try:
            query = (
                f"SELECT timestamp, sender, content, media_type, thinking_process, tool_calls, "
                f"input_tokens, output_tokens, cost, model "
                f"FROM chat_history "
                f"WHERE account_id = {account_id} "
                f"ORDER BY timestamp DESC "
                f"LIMIT {limit}"
            )
            rows = await self.query(query)

            history = []
            for row in rows:
                history.append({
                    "timestamp": row[0],
                    "sender": row[1],
                    "content": row[2],
                    "media_type": row[3],
                    "thinking_process": row[4],
                    "tool_calls": row[5],
                    "input_tokens": row[6],
                    "output_tokens": row[7],
                    "cost": row[8],
                    "model": row[9],
                })

            # Return in chronological order (oldest to newest)
            return list(reversed(history))
        except Exception as e:
            logger.error(f"Error getting chat history for account {account_id}: {e}")
            return []

    async def check_message_exists(self, account_id: int, message_id: int) -> bool:
        """Checks if a message with given message_id already exists for an account."""
        try:
            query = (
                f"SELECT count() FROM chat_history "
                f"WHERE account_id = {account_id} AND message_id = {message_id}"
            )
            rows = await self.query(query)
            return rows[0][0] > 0 if rows else False
        except Exception as e:
            logger.error(f"Error checking message existence: {e}")
            return False

    async def insert_chat_history_batch(
        self,
        messages: list[dict],
    ) -> int:
        """Inserts multiple messages into chat_history in batch."""
        if not messages:
            return 0

        try:
            def _insert_batch():
                client = self._get_client()
                data = []
                for msg in messages:
                    content_esc = msg["content"].replace("'", "\\'")
                    thinking_esc = msg.get("thinking_process", "").replace("'", "\\'")
                    tool_calls_esc = msg.get("tool_calls", "").replace("'", "\\'")
                    media_file_id_esc = msg.get("media_file_id", "").replace("'", "\\'")
                    media_path_esc = msg.get("media_path", "").replace("'", "\\'")
                    forwarded_from_esc = msg.get("forwarded_from", "").replace("'", "\\'")

                    sender_enum = "user" if msg["sender"] in ("user", "scammer") else "agent"

                    data.append([
                        0,  # id
                        msg["account_id"],
                        msg["timestamp"],
                        sender_enum,
                        content_esc,
                        msg.get("media_type", "text"),
                        media_file_id_esc,
                        media_path_esc,
                        msg.get("message_id", 0),
                        1 if msg.get("is_forwarded", False) else 0,
                        forwarded_from_esc,
                        thinking_esc,
                        tool_calls_esc,
                        msg.get("input_tokens", 0),
                        msg.get("output_tokens", 0),
                        msg.get("cost", 0.0),
                        msg.get("model", ""),
                        None,  # exported_at
                    ])

                client.insert(
                    "chat_history",
                    data,
                    column_names=[
                        "id",
                        "account_id",
                        "timestamp",
                        "sender",
                        "content",
                        "media_type",
                        "media_file_id",
                        "media_path",
                        "message_id",
                        "is_forwarded",
                        "forwarded_from",
                        "thinking_process",
                        "tool_calls",
                        "input_tokens",
                        "output_tokens",
                        "cost",
                        "model",
                        "exported_at",
                    ],
                )

            await asyncio.to_thread(_insert_batch)
            return len(messages)
        except Exception as e:
            logger.error(f"Error inserting chat history batch: {e}")
            return 0

    async def mark_history_exported(self, account_id: int, exported_at: datetime | None = None) -> bool:
        """Marks chat history as exported for an account."""
        try:
            if exported_at is None:
                exported_at = datetime.now()
            await self.execute(
                f"ALTER TABLE chat_history UPDATE exported_at = '{exported_at.isoformat()}' "
                f"WHERE account_id = {account_id} AND exported_at IS NULL"
            )
            return True
        except Exception as e:
            logger.error(f"Error marking history as exported for account {account_id}: {e}")
            return False
