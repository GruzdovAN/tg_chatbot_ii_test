import contextlib

import pytest

from src.bot.telegram_client import TelegramBot


@pytest.mark.asyncio
async def test_send_hello_to_dimed():
    """
    Integration test to verify sending a message to 'Димед'.
    Requires:
    1. A valid 'scam_defender_session.session' in the project root.
    2. The session to be authorized.
    3. A dialog/user named 'Димед' visible to the account.
    """
    bot = TelegramBot()
    try:
        await bot.client.connect()
        
        if not await bot.client.is_user_authorized():
            pytest.skip("Telegram session not authorized. Please authenticate the session first.")
            
        target_name = "Димед"
        target_entity = None
        
        # Try to find the user in open dialogs (most reliable for names)
        async for dialog in bot.client.iter_dialogs():
            if dialog.name == target_name:
                target_entity = dialog.entity
                break
            # Check username if strictly matching (e.g. if Димед was a username, unlikely but possible)
            if hasattr(dialog.entity, 'username') and dialog.entity.username == target_name:
                target_entity = dialog.entity
                break
                
        # Fallback: Search via get_entity (works for usernames, phone numbers, and sometimes names in contacts)
        if not target_entity:
            with contextlib.suppress(Exception):
                target_entity = await bot.client.get_entity(target_name)
                
        if not target_entity:
            pytest.fail(f"User '{target_name}' not found in dialogs or contacts.")
            
        await bot.client.send_message(target_entity, "привет")
        print(f"\nMessage 'привет' sent to '{target_name}' successfully.")
        
    finally:
        if bot.client.is_connected():
            await bot.client.disconnect()


