import asyncio
import logging
import random

from telethon import TelegramClient, errors, events, types

from src.core.ai_engine import AIEngine
from src.core.config import config
from src.core.database import AsyncClickHouseClient
from src.core.prompts import STARTUP_TRIGGER_MESSAGE
from src.utils.utils import calculate_llm_cost

logger = logging.getLogger(__name__)

class TelegramBot:
    def __init__(self):
        self.api_id = config.API_ID_TG
        self.api_hash = config.API_HASH_TG
        self.target_user_id = config.TARGET_USER_ID
        
        if not self.api_id or not self.api_hash:
            raise ValueError("API_ID_TG and API_HASH_TG must be set in .env")
            
        if self.target_user_id and self.target_user_id.isdigit():
            self.target_user_id = int(self.target_user_id)
            
        self.client = TelegramClient('scam_defender_session', self.api_id, self.api_hash)
        
        self.db = AsyncClickHouseClient()
        self.ai = AIEngine()
        
        # Lock to prevent race conditions in conversation
        self.processing_lock = asyncio.Lock()

    async def start(self):
        """Starts the bot and database."""
        await self.db.init_db()
        await self.client.start()
        
        logger.info("Telegram Bot started.")
        logger.info(f"Monitoring messages from target: {self.target_user_id}")
        
        # Run startup logic (analyze history and maybe send message)
        await self.on_startup()
        
        # Register event handlers
        self.client.add_event_handler(self.handle_new_message, events.NewMessage(incoming=True))
        
        # Run until disconnected
        await self.client.run_until_disconnected()

    async def on_startup(self):
        """Analyzes chat history on startup and proactively sends a message if needed."""
        if not self.target_user_id:
            logger.warning("Target user ID not set, skipping startup analysis.")
            return

        logger.info("Running startup analysis...")
        # Delegate to the proactive message handler which shares logic
        await self.send_proactive_ai_message(STARTUP_TRIGGER_MESSAGE, is_startup=True)

    async def send_proactive_ai_message(
        self, system_prompt: str, is_startup: bool = False, last_content_check: str = ""
    ):
        """
        Generates and sends a message to the target based on a system trigger.
        Used by Startup analysis and Scheduler (silence breaker).
        Returns the text of the sent message, or None if skipped/failed.
        """
        async with self.processing_lock:
            try:
                # Retrieve History
                history = await self.db.get_history(self.target_user_id, limit=20)
                
                if not history and not is_startup:
                    # If scheduler runs but no history, weird.
                    return None
                
                # Call AI
                response = await self.ai.generate_response(
                    history=history,
                    new_message=system_prompt
                )
                
                if not response:
                    logger.warning("AI returned empty response (error occurred). Staying silent.")
                    return None

                reply_text = response.get("text", "")
                thinking = response.get("thinking", "")
                tool_calls = response.get("tool_calls", "")
                usage = response.get("usage", {})
                
                # Check SKIP or Empty
                if not reply_text or reply_text.strip().upper() == "SKIP":
                    logger.info(f"Model decided to skip proactive message. Thinking: {thinking[:50]}...")
                    return None
                    
                # Check Duplicate (Scheduler passed the last content it sent)
                if last_content_check and reply_text.strip() == last_content_check.strip():
                    logger.warning(f"Generated duplicate proactive message: '{reply_text}'. Skipping.")
                    return None

                # Calculate Cost
                input_tokens = usage.get("input_tokens", 0)
                output_tokens = usage.get("output_tokens", 0)
                model_name = usage.get("model", "")
                cost = calculate_llm_cost(input_tokens, output_tokens, model_name)
                
                # Log thoughts
                logger.info(f"Proactive thought: {thinking}")
                logger.info(f"Proactive reply: {reply_text}")

                # Log to DB
                await self.db.insert_message(
                    chat_id=self.target_user_id,
                    sender="bot",
                    content=reply_text,
                    thinking_process=f"[PROACTIVE] {thinking}",
                    tool_calls=tool_calls,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cost=cost,
                    model=model_name
                )
                
                # Send to Telegram
                entity = await self.client.get_entity(self.target_user_id)
                await self.client.send_message(entity, reply_text)
                logger.info(f"Sent proactive message: {reply_text} (Cost: ${cost:.6f})")
                
                return reply_text

            except Exception as e:
                logger.error(f"Error sending proactive message: {e}", exc_info=True)
                return None

    async def handle_new_message(self, event: events.NewMessage.Event):
        """Handles incoming messages."""
        sender_id = event.sender_id
        
        # Filter: Only respond to target scammer if defined, otherwise respond to all (dangerous!)
        # Ideally we should strict filter.
        if self.target_user_id and sender_id != self.target_user_id:
             # Ignore others
            return

        async with self.processing_lock:
            try:
                chat_id = event.chat_id
                text = event.text or ""
                
                logger.info(f"Received message from {sender_id}: {text}")
                
                # Handle Media
                # media_content = None
                media_type = "text"
                
                if event.media:
                    # Download media to memory (or temp file)
                    # For Gemini Vision, we need bytes.
                    media_type = "photo" if isinstance(event.media, types.MessageMediaPhoto) else "other"
                    # file_bytes = await event.download_media(file=bytes) 
                    # Implementing simple photo download for now
                    if media_type == "photo":
                         # Limit size?
                         pass
                
                # 1. Save Scammer Message to DB
                await self.db.insert_message(
                    chat_id=chat_id,
                    sender="scammer",
                    content=text,
                    media_type=media_type
                )
                
                # 2. Retrieve History (Context Re-hydration)
                history = await self.db.get_history(chat_id, limit=20)
                
                # 3. Generate Response (Thinking...)
                # Emulate reading time (Configurable)
                delay = random.uniform(config.REPLY_DELAY_MIN, config.REPLY_DELAY_MAX)
                logger.info(f"Emulating reading time: {delay:.2f}s")
                await asyncio.sleep(delay)
                
                # Send typing action
                async with self.client.action(chat_id, 'typing'):
                    # AI Generation
                    response = await self.ai.generate_response(
                        history=history,
                        new_message=text
                        # media_content=...
                    )
                    
                    if not response:
                        logger.warning("AI returned empty response. Staying silent.")
                        return

                    reply_text = response.get("text", "")
                    thinking = response.get("thinking", "")
                    tool_calls = response.get("tool_calls", "")
                    usage = response.get("usage", {})
                    
                    # Calculate Cost
                    input_tokens = usage.get("input_tokens", 0)
                    output_tokens = usage.get("output_tokens", 0)
                    model_name = usage.get("model", "")
                    cost = calculate_llm_cost(input_tokens, output_tokens, model_name)
                    
                    # Log internal thought process to DB
                    await self.db.insert_message(
                        chat_id=chat_id,
                        sender="bot",
                        content=reply_text,
                        thinking_process=thinking,
                        tool_calls=tool_calls,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        cost=cost,
                        model=model_name
                    )
                    
                    # Emulate typing time based on length (Configurable)
                    typing_delay = min(len(reply_text) * config.TYPING_SPEED_CHAR_SEC, config.MAX_TYPING_DURATION)
                    logger.info(f"Emulating typing: {typing_delay:.2f}s")
                    await asyncio.sleep(typing_delay)
                    
                    # 4. Send Reply
                    await event.reply(reply_text)
                    logger.info(f"Sent reply: {reply_text} (Cost: ${cost:.6f})")

            except errors.FloodWaitError as e:
                logger.warning(f"FloodWait: Sleeping for {e.seconds} seconds")
                await asyncio.sleep(e.seconds)
            except Exception as e:
                logger.error(f"Error handling message: {e}", exc_info=True)

    async def send_proactive_message(self, chat_id: int, text: str):
        """Sends a raw text message (legacy method)."""
        # This method sends explicit text without AI generation.
        # Renamed the AI one to send_proactive_ai_message
        async with self.processing_lock:
            try:
                 await self.client.send_message(chat_id, text)
                 await self.db.insert_message(
                    chat_id=chat_id,
                    sender="bot",
                    content=text,
                    thinking_process="[Proactive Scheduler Raw]"
                )
            except Exception as e:
                logger.error(f"Error sending proactive message: {e}")
