import asyncio
import logging
import os
import sys
from dotenv import load_dotenv

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bot.telegram_client import TelegramBot

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

async def scheduler(bot: TelegramBot):
    """Background task to send proactive messages."""
    logger.info("Scheduler started.")
    while True:
        try:
            # Check every minute
            await asyncio.sleep(60)
            
            if not bot.target_user_id:
                continue
                
            # Simple logic: 
            # 1. Get last message from DB
            # 2. If last message was from BOT and time passed > 5 min -> maybe send "Ну что?" (rare)
            # 3. If last message from SCAMMER & time > 10 min -> Answer generated? (Usually we answer immediately)
            
            # Let's implement a simple "Are you there?" logic if silence is long
            # This requires checking the DB.
            
            # For now, just a placeholder log to show it's running
            # logger.debug("Scheduler tick...")
            pass
            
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
