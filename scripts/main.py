import asyncio
import logging
import os
import random
import sys
from datetime import datetime

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bot.telegram_client import TelegramBot
from src.core.config import config
from src.core.prompts import PROACTIVE_TRIGGER_MESSAGE

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

async def scheduler(bot: TelegramBot):
    """
    Background task to send proactive messages if scammer is silent.
    Checks every minute. If silent for random(3, 5) minutes since last BOT message,
    triggers AI to generate a follow-up.
    """
    logger.info("Scheduler started.")
    
    # State to track last time we TRIGGERED a proactive message
    # This prevents rapid re-triggering even if DB is lagging
    last_trigger_time = datetime.min
    
    # NEW: Track the content of the last proactive message to avoid duplicates
    last_proactive_content = ""

    while True:
        try:
            # Sleep for a minute
            await asyncio.sleep(60)
            
            if not bot.target_user_id:
                continue
                
            # Logic:
            # 1. Get last message from DB
            history = await bot.db.get_history(bot.target_user_id, limit=1)
            if not history:
                continue
                
            last_msg = history[-1]
            last_sender = last_msg['sender']
            last_time = last_msg['timestamp']
            
            # If last message was from SCAMMER, we are fine (bot should have replied or is thinking)
            # If last message was from BOT, and time passed > interval, we might want to nudge.
            
            if last_sender == 'bot':
                # Check in-memory state first (more reliable than DB lag)
                time_since_trigger = datetime.now() - last_trigger_time
                
                # Calculate time since last DB message
                time_diff = datetime.now() - last_time
                minutes_passed = time_diff.total_seconds() / 60
                
                # Calculate time since last TRIGGER (memory state)
                # If we triggered less than X minutes ago, don't trigger again.
                # Use a large buffer (e.g. 10 minutes) to absolutely prevent spam loops
                if time_since_trigger.total_seconds() < 600: 
                    continue

                # Threshold check
                threshold = random.uniform(config.PROACTIVE_DELAY_MIN_MINUTES, config.PROACTIVE_DELAY_MAX_MINUTES)
                
                if minutes_passed > threshold:
                    # Check for consecutive messages to prevent infinite spam loop
                    full_history = await bot.db.get_history(bot.target_user_id, limit=5)
                    consecutive_bot_msgs = 0
                    for m in reversed(full_history):
                        if m['sender'] == 'bot':
                            consecutive_bot_msgs += 1
                        else:
                            break
                            
                    if consecutive_bot_msgs >= 2:
                        # We already sent a reply + a nudge (or 2 nudges). Stop.
                        continue

                    logger.info(f"Silence detected ({minutes_passed:.1f} min). Sending proactive message.")
                    
                    # Generate Nudge
                    prompt = f"{PROACTIVE_TRIGGER_MESSAGE} (Прошло {int(minutes_passed)} минут тишины)"
                    
                    # Update trigger time BEFORE sending to prevent race conditions
                    last_trigger_time = datetime.now()
                    
                    # Send message and capture content
                    sent_text = await bot.send_proactive_ai_message(prompt, last_content_check=last_proactive_content)
                    if sent_text:
                        last_proactive_content = sent_text
            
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
