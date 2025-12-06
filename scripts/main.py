import asyncio
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bot.telegram_client import TelegramBot
from src.core.prompts import PROACTIVE_TRIGGER_MESSAGE

# Configure logging
logging.getLogger('telethon').setLevel(logging.WARNING) # Silence telethon noise
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

STATE_FILE = Path("scheduler_state.json")

def load_last_trigger_time() -> datetime:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text())
            ts = data.get("last_trigger_time")
            if ts:
                return datetime.fromisoformat(ts)
        except Exception as e:
            logger.error(f"Failed to load scheduler state: {e}")
    return datetime.min

def save_last_trigger_time(dt: datetime):
    try:
        STATE_FILE.write_text(json.dumps({"last_trigger_time": dt.isoformat()}))
    except Exception as e:
        logger.error(f"Failed to save scheduler state: {e}")

async def scheduler(bot: TelegramBot):
    """
    Background task to send proactive messages if scammer is silent.
    Iterates over all active chats in bot.chat_states.
    """
    logger.info("Scheduler started (Multi-Chat Event-Driven mode).")
    
    # We use a global cooldown per bot instance, or per chat?
    # Per chat makes more sense for multi-user support, BUT for safety (API limits/cost) maybe global too.
    # Let's stick to per-chat logic but reuse the global trigger time for safety if needed.
    # Actually, let's track last_trigger per chat in memory too? Or just use the DB timestamp.
    # Using global last_trigger_time from file is a good safety net for the whole bot.
    
    last_trigger_time = load_last_trigger_time()
    last_proactive_content = "" # Should also be per chat ideally, but global is safer against dupes across chats

    while True:
        try:
            # Sleep for a minute
            await asyncio.sleep(60)
            
            # Check Global Cooldown (prevent massive spam burst across all chats)
            # If we triggered ANY proactive message less than 1 minute ago, wait.
            # This spreads out load.
            if (datetime.now() - last_trigger_time).total_seconds() < 60: 
                continue

            # Iterate over a COPY of items to avoid modification during iteration
            # (though keys shouldn't change often, it's safer)
            current_chats = list(bot.chat_states.items())
            
            if not current_chats:
                logger.info("Scheduler: No active chats found in state.")
                continue
            else:
                # Debug dump of chat states
                log_msg = "Scheduler State Dump:\n"
                for chat_id, state in current_chats:
                    log_msg += (
                        f"  - Chat {chat_id}: Sender={state.get('last_sender')}, "
                        f"Next Check={state.get('next_check_time')}\n"
                    )
                logger.info(log_msg.strip())

            for chat_id, state in current_chats:
                next_check = state.get("next_check_time")
                
                if not next_check:
                    continue
                
                if datetime.now() > next_check:
                    logger.info(
                        f"[Chat {chat_id}] Target time {next_check.strftime('%H:%M:%S')} reached. "
                        "Checking history..."
                    )
                    
                    # Double check consecutive messages
                    full_history = await bot.db.get_history(chat_id, limit=5)
                    consecutive_bot_msgs = 0
                    for m in reversed(full_history):
                        if m['sender'] == 'bot':
                            consecutive_bot_msgs += 1
                        else:
                            break
                            
                    if consecutive_bot_msgs >= 2:
                        logger.info(
                            f"[Chat {chat_id}] Too many consecutive bot messages. "
                            "Skipping and cancelling schedule."
                        )
                        state["next_check_time"] = None
                        continue

                    # Generate Nudge
                    minutes_passed = 0
                    last_msg_time = state.get("last_message_time")
                    if last_msg_time:
                        minutes_passed = (datetime.now() - last_msg_time).total_seconds() / 60
                    
                    prompt = f"{PROACTIVE_TRIGGER_MESSAGE} (Прошло {int(minutes_passed)} минут тишины)"
                    
                    # Update GLOBAL trigger time
                    last_trigger_time = datetime.now()
                    save_last_trigger_time(last_trigger_time)
                    
                    # Send message (updates chat state internally)
                    # Note: send_proactive_ai_message needs to accept chat_id now!
                    sent_text = await bot.send_proactive_ai_message(
                        prompt, 
                        is_startup=False, 
                        last_content_check=last_proactive_content, 
                        chat_id=chat_id
                    )
                    
                    if sent_text:
                        last_proactive_content = sent_text
                    
                    # Reset schedule after triggering
                    state["next_check_time"] = None
                    
                    # Break loop to respect global cooldown (wait 60s before checking next chat)
                    break 

        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
            await asyncio.sleep(60)

async def main():
    # load_dotenv("/home/agruzdov/.envs/.env") # Handled by src.core.config
    
    bot = TelegramBot()
    
    # Create scheduler task
    scheduler_task = asyncio.create_task(scheduler(bot))
    
    try:
        await bot.start()
    finally:
        scheduler_task.cancel()
        if bot.db._client:
            await bot.db._client.close()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped by user")
