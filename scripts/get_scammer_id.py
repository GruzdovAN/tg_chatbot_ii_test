import asyncio
import sys
import os

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bot.telegram_client import TelegramBot

async def main():
    bot = TelegramBot()
    await bot.client.connect()
    
    if not await bot.client.is_user_authorized():
        print("ERROR: Not authorized")
        return

    target = "Димед"
    found = None
    
    async for dialog in bot.client.iter_dialogs():
        if dialog.name == target:
            found = dialog.entity
            break
        if hasattr(dialog.entity, 'username') and dialog.entity.username == target:
            found = dialog.entity
            break
            
    if not found:
        try:
            found = await bot.client.get_entity(target)
        except:
            pass
            
    if found:
        print(f"FOUND_ID={found.id}")
    else:
        print("NOT_FOUND")
        
    await bot.client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())

