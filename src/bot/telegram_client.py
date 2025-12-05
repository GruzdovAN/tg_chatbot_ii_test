import asyncio
import logging
import os
import random

from dotenv import load_dotenv
from telethon import TelegramClient, events, types, errors

from src.core.ai_engine import AIEngine
from src.core.database import AsyncClickHouseClient
from src.utils.utils import calculate_llm_cost

load_dotenv("/home/agruzdov/.envs/.env")

logger = logging.getLogger(__name__)

class TelegramBot:
    def __init__(self):
        self.api_id = int(os.getenv("API_ID_TG", "0"))
        self.api_hash = os.getenv("API_HASH_TG")
        self.target_user_id = os.getenv("TARGET_USER_ID") # ID or username of the scammer
        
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
        
        # Register event handlers
        self.client.add_event_handler(self.handle_new_message, events.NewMessage(incoming=True))
        
        # Run until disconnected
        await self.client.run_until_disconnected()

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
                # Emulate reading time
                await asyncio.sleep(random.uniform(2, 5))
                
                # Send typing action
                async with self.client.action(chat_id, 'typing'):
                    # AI Generation
                    response = await self.ai.generate_response(
                        history=history,
                        new_message=text
                        # media_content=...
                    )
                    
                    reply_text = response["text"]
                    thinking = response["thinking"]
                    tool_calls = response["tool_calls"]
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
                    
                    # Emulate typing time based on length
                    typing_delay = min(len(reply_text) * 0.1, 10) # 0.1 sec per char, max 10s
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
        """Sends a message initiated by the bot (Scheduler)."""
        async with self.processing_lock:
            try:
                 await self.client.send_message(chat_id, text)
                 await self.db.insert_message(
                    chat_id=chat_id,
                    sender="bot",
                    content=text,
                    thinking_process="[Proactive Scheduler]"
                )
            except Exception as e:
                logger.error(f"Error sending proactive message: {e}")
