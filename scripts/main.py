import asyncio
import logging
import os
import sys
import random
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bot.telegram_client import TelegramBot
from src.core.config import config
from src.core.prompts import STARTUP_TRIGGER_MESSAGE, PROACTIVE_TRIGGER_MESSAGE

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
    
    # State to track when we should check next
    next_check_time = datetime.now() + timedelta(minutes=1)
    
    # Tracks if we have already sent a proactive message after the last interaction
    # To prevent spamming "Are you there?" repeatedly without reply
    last_message_was_proactive = False 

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
                # Calculate time since last message
                time_diff = datetime.now() - last_time
                minutes_passed = time_diff.total_seconds() / 60
                
                # Determine dynamic threshold (random between MIN and MAX)
                # We regenerate this threshold each time or keep it? 
                # Simpler: check if minutes_passed > random(MIN, MAX)
                # But this runs every minute. We need a target time.
                
                # Better logic:
                # If we just replied (minutes_passed is small), set a target "nudge time".
                # If we passed "nudge time" AND we haven't nudged yet, do it.
                
                # For simplicity in this loop:
                threshold = random.uniform(config.PROACTIVE_DELAY_MIN_MINUTES, config.PROACTIVE_DELAY_MAX_MINUTES)
                
                if minutes_passed > threshold:
                    # Check if we already nudged recently to avoid loop
                    # We can check DB history again for "Proactive" marker or just logic state.
                    # Let's look at the last message content or metadata.
                    # If we just sent a nudge, we shouldn't send another one immediately.
                    # Assumption: If minutes_passed > threshold, it means we sent a message X mins ago.
                    # If that message WAS a nudge, we wait longer?
                    # User req: "если ответа нет, то отправляется рандомно от 3 до 5 минут, главное не дублировать"
                    
                    # To avoid duplicating (sending multiple nudges for the same silence period),
                    # we need to know if the *previous* silence was already handled.
                    # If minutes_passed is HUGE (e.g. 10 mins), it means we sent msg 10 mins ago.
                    # If we send a new one now, minutes_passed becomes 0.
                    # So the logic "send if > threshold" is self-correcting (it resets timer).
                    
                    # RISK: If we send "Are you there?" and wait 3 mins, we send "Are you there?" again.
                    # We need to prevent this chain spam if scammer ignores us completely.
                    # Maybe limit proactive messages to 1 per scammer-turn?
                    
                    # Strategy: Check if the last 3 messages are ALL from 'bot'. If so, stop nudging.
                    full_history = await bot.db.get_history(bot.target_user_id, limit=3)
                    consecutive_bot_msgs = 0
                    for m in reversed(full_history):
                        if m['sender'] == 'bot':
                            consecutive_bot_msgs += 1
                        else:
                            break
                            
                    if consecutive_bot_msgs >= 2:
                        # We already sent a reply + a nudge (or 2 nudges). Stop.
                        # logger.info("Too many consecutive bot messages. Waiting for scammer.")
                        continue

                    logger.info(f"Silence detected ({minutes_passed:.1f} min). Sending proactive message.")
                    
                    # Generate Nudge
                    prompt = f"{PROACTIVE_TRIGGER_MESSAGE} (Прошло {int(minutes_passed)} минут тишины)"
                    await bot.send_proactive_ai_message(prompt)
            
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
            await asyncio.sleep(60)

async def main():
    load_dotenv("/home/agruzdov/.envs/.env")
    
    bot = TelegramBot()
    
    # Create scheduler task
    scheduler_task = asyncio.create_task(scheduler(bot))
    
    try:
        await bot.start()
    finally:
        scheduler_task.cancel()
        await bot.db._client.close() if bot.db._client else None

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped by user")
