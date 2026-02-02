import asyncio
import logging
import random
import os
import pathlib
from datetime import datetime, timedelta

from telethon import TelegramClient, errors, events, types

from src.core.ai_engine import AIEngine
from src.core.config import config
from src.core.database import AsyncClickHouseClient
from src.utils.utils import calculate_llm_cost

logger = logging.getLogger(__name__)

class TelegramBot:
    def __init__(self):
        self.api_id = config.API_ID_TG
        self.api_hash = config.API_HASH_TG
        self.target_user_id = config.TARGET_USER_ID
        
        if not self.api_id or not self.api_hash:
            raise ValueError("API_ID_TG and API_HASH_TG must be set in .env")
            
        # Определяем путь к сессии
        # Приоритет:
        # 1. Переменная окружения TELEGRAM_SESSION_PATH
        # 2. Дефолт: scam_defender_session (текущая директория)
        
        env_session_path = os.getenv('TELEGRAM_SESSION_PATH')
        
        if env_session_path:
            session_path = env_session_path
        else:
            session_path = 'scam_defender_session'
            
        # Если это путь к файлу с расширением, убираем его для Telethon
        if session_path.endswith('.session'):
            session_arg = session_path[:-8]
            # Создаем директорию если нужно
            pathlib.Path(session_path).parent.mkdir(parents=True, exist_ok=True)
        else:
            session_arg = session_path
            
        logger.info(f"Using session path: {session_arg}.session")

        self.client = TelegramClient(session_arg, self.api_id, self.api_hash)
        
        self.db = AsyncClickHouseClient()
        self.ai = AIEngine(db_client=self.db)  # Pass DB client for dynamic personas
        
        # Lock to prevent race conditions in conversation
        self.processing_lock = asyncio.Lock()
        
        # Multi-user state storage
        # Format: { chat_id: { "last_message_time": datetime, "last_sender": str, "next_check_time": datetime } }
        self.chat_states = {}
        
        # Target Config Cache: { chat_id: { status, persona, target_role, context_log, ... } }
        self.targets_cache = {}
        self.last_cache_update = datetime.min

    async def update_targets_cache(self):
        """Refreshes the local cache of active targets from DB."""
        # Reload every 60 seconds
        if (datetime.now() - self.last_cache_update).total_seconds() < 60:
            return

        try:
            self.last_cache_update = datetime.now()
            active_targets = await self.db.get_active_targets()
            
            # Clear and rebuild cache
            self.targets_cache = {
                t['chat_id']: {'status': 'active', 'persona': t['persona']} 
                for t in active_targets
            }
            logger.info(f"Refreshed targets cache. Active targets: {len(self.targets_cache)}")
        except Exception as e:
            logger.error(f"Failed to update targets cache: {e}")

    async def get_cached_target_info(self, chat_id):
        """Gets target info from cache or DB."""
        await self.update_targets_cache()
        
        if chat_id in self.targets_cache:
            # Fetch full details if missing (cache might only have partial info from get_active_targets)
            # Actually get_active_targets only returns chat_id and persona.
            # We need target_role and context_log too.
            # Let's just use get_target_info if we need full details, or update get_active_targets.
            # For filtering, cache is enough. For generation, we might need more.
            # Let's fetch from DB if we are about to generate.
            return self.targets_cache[chat_id]
            
        # If not in cache, might be new or inactive. Check DB once.
        target_info = await self.db.get_target_info(chat_id)
        if target_info:
            if target_info['status'] == 'active':
                 self.targets_cache[chat_id] = target_info
            return target_info
            
        return None
        
    def get_chat_state(self, chat_id):
        if chat_id not in self.chat_states:
            self.chat_states[chat_id] = {
                "last_message_time": None,
                "last_sender": None,
                "next_check_time": None
            }
        return self.chat_states[chat_id]

    def schedule_next_check(self, chat_id):
        """Calculates and logs the next proactive check time based on current state."""
        state = self.get_chat_state(chat_id)
        
        if not state["last_message_time"] or not state["last_sender"]:
            return

        if state["last_sender"] == 'bot':
            # Fetch target info from cache to check for role-based delays
            target_info = self.targets_cache.get(chat_id)
            role = target_info.get('target_role', 'scammer') if target_info else 'scammer'
            
            # Adjust delay based on role
            min_delay = config.PROACTIVE_DELAY_MIN_MINUTES
            max_delay = config.PROACTIVE_DELAY_MAX_MINUTES
            
            if role != 'scammer':
                # Slower pace for non-scammers (e.g. family)
                min_delay *= 2
                max_delay *= 2
            
            print(f"DEBUG: schedule_next_check for {chat_id}. Role: {role}. Delay range: {min_delay}-{max_delay}")
            minutes_delay = random.uniform(min_delay, max_delay)
            state["next_check_time"] = state["last_message_time"] + timedelta(minutes=minutes_delay)
            
            logger.info(
                f"[Chat {chat_id}] Next check scheduled for {state['next_check_time'].strftime('%H:%M:%S')} "
                f"(Role: {role})"
            )
        else:
            state["next_check_time"] = None
            logger.info(
                f"[Chat {chat_id}] State Updated: Last msg from SCAMMER at "
                f"{state['last_message_time'].strftime('%H:%M')}. Proactive check cancelled."
            )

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
        logger.info("Running startup analysis for active targets...")
        await self.update_targets_cache()
        
        active_chats = list(self.targets_cache.keys())
        if not active_chats and self.target_user_id:
             active_chats = [self.target_user_id]
             
        for chat_id in active_chats:
            try:
                # Init state
                history = await self.db.get_history(chat_id, limit=1)
                state = self.get_chat_state(chat_id)
                
                # Get role/persona for this chat
                target_info = self.targets_cache.get(chat_id)
                target_role = target_info.get('target_role', 'scammer') if target_info else 'scammer'
                bot_persona = target_info.get('persona', 'default') if target_info else 'default'
                
                # Need persona description to inject into prompt if PERSONAS has it
                from src.core.prompts import PERSONAS
                bot_persona_desc = PERSONAS.get(bot_persona, "Обычный человек")
                
                should_greet = False
                reason = ""
                
                if history:
                    last_msg = history[-1]
                    state["last_message_time"] = last_msg['timestamp']
                    state["last_sender"] = last_msg['sender']
                    
                    # Check silence duration
                    minutes_since = (datetime.now() - state["last_message_time"]).total_seconds() / 60
                    
                    # If silent for > 2 hours, maybe send a startup greeting?
                    if minutes_since > 120:
                        should_greet = True
                        reason = f"Silence detected ({int(minutes_since)}m)"
                        
                else:
                    # No history? First run. Send greeting.
                    state["last_message_time"] = datetime.now()
                    state["last_sender"] = 'bot'
                    should_greet = True
                    reason = "No history found"
                
                if should_greet:
                    logger.info(f"[Chat {chat_id}] {reason}. Initiating Role-based Greeting.")
                    
                    # Generate greeting prompt with EXPLICIT role injection
                    startup_prompt = f"""
[SYSTEM]: Ты только что включился/проснулся.
Твоя задача — поздороваться с собеседником ({target_role}).

ВАЖНО: ДЕЙСТВУЙ СТРОГО В РАМКАХ СВОЕЙ РОЛИ:
{bot_persona_desc[:300]}...

1. Кратко представься или начни разговор (В ОБРАЗЕ, не как бот!).
2. Задай вопрос, основанный на контексте (если он есть) или общий вопрос, подходящий твоей роли.
3. НЕ говори "Я тут новенький", если это не часть твоей роли.
"""
                    await self.send_proactive_ai_message(startup_prompt, is_startup=True, chat_id=chat_id)
                    
                # Schedule next check based on updated state
                self.schedule_next_check(chat_id)
                
            except Exception as e:
                logger.error(f"Error in startup for {chat_id}: {e}", exc_info=True)

    async def send_proactive_ai_message(
        self, system_prompt: str, is_startup: bool = False, last_content_check: str = "", chat_id: int = None
    ):
        """
        Generates and sends a message to the target based on a system trigger.
        """
        # Determine target
        target = chat_id if chat_id else self.target_user_id
        
        if not target:
            logger.error("Cannot send proactive message: No target ID specified")
            return None

        async with self.processing_lock:
            try:
                # Retrieve History
                history = await self.db.get_history(target, limit=20)
                
                if not history and not is_startup:
                    # If scheduler runs but no history, weird.
                    return None
                
                # Call AI
                # Fetch Persona and Context
                target_info = await self.get_cached_target_info(target)
                persona = target_info.get('persona', 'default') if target_info else 'default'
                context_log = target_info.get('context_log', '') if target_info else ''
                system_prompt_override = target_info.get('generated_system_prompt', '') if target_info else ''
                
                response = await self.ai.generate_response(
                    history=history,
                    new_message=system_prompt,
                    persona=persona,
                    context_log=context_log,
                    system_prompt_override=system_prompt_override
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
                    chat_id=target,
                    sender="bot",
                    content=reply_text,
                    thinking_process=f"[PROACTIVE] {thinking}",
                    tool_calls=tool_calls,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cost=cost,
                    model=model_name
                )
                
                # Update Cache
                state = self.get_chat_state(target)
                state["last_message_time"] = datetime.now()
                state["last_sender"] = "bot"
                self.schedule_next_check(target)
                
                # Send to Telegram
                entity = await self.client.get_entity(target)
                await self.client.send_message(entity, reply_text)
                logger.info(f"Sent proactive message to {target}: {reply_text} (Cost: ${cost:.6f})")
                
                return reply_text

            except Exception as e:
                logger.error(f"Error sending proactive message: {e}", exc_info=True)
                return None

    async def handle_new_message(self, event: events.NewMessage.Event):
        """Handles incoming messages."""
        sender_id = event.sender_id
        
        # NEW: Log sender info to help user find IDs
        try:
            username = event.sender.username if hasattr(event.sender, 'username') else 'N/A'
            logger.info(f"Incoming message from USERNAME=@{username} ID={sender_id}")
        except Exception:
            pass

        # Status Check & Filtering (Replaces config.TARGET_USER_IDS check)
        target_info = await self.get_cached_target_info(sender_id)
        
        if not target_info or target_info.get('status') != 'active':
            # Ignore unknown or non-active users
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

                # Update Cache
                self.last_message_time = datetime.now()
                self.last_sender = "scammer"
                self.schedule_next_check(chat_id)
                
                # 2. Retrieve History (Context Re-hydration)
                history = await self.db.get_history(chat_id, limit=20)
                
                # 3. Generate Response (Thinking...)
                # Fetch Persona and Context from cached target info
                target_info = await self.get_cached_target_info(chat_id)
                persona = target_info.get('persona', 'default') if target_info else 'default'
                context_log = target_info.get('context_log', '') if target_info else ''
                system_prompt_override = target_info.get('generated_system_prompt', '') if target_info else ''
                
                # Emulate reading time (Configurable)
                delay = random.uniform(config.REPLY_DELAY_MIN, config.REPLY_DELAY_MAX)
                logger.info(f"Emulating reading time: {delay:.2f}s")
                await asyncio.sleep(delay)
                
                # Send typing action
                async with self.client.action(chat_id, 'typing'):
                    # AI Generation
                    response = await self.ai.generate_response(
                        history=history,
                        new_message=text,
                        persona=persona,
                        context_log=context_log,
                        system_prompt_override=system_prompt_override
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
                    
                    # Update Cache
                    self.last_message_time = datetime.now()
                    self.last_sender = "bot"
                    self.schedule_next_check(chat_id)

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
