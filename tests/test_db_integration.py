import pytest
import asyncio
from datetime import datetime

@pytest.mark.asyncio
@pytest.mark.integration
async def test_db_connection(real_db):
    """Test that we can connect and execute a simple query."""
    result = await real_db.query("SELECT 1")
    assert result[0][0] == 1

@pytest.mark.asyncio
@pytest.mark.integration
async def test_target_crud(real_db):
    """Test creating, reading, and updating targets."""
    test_id = 123456789
    
    # Cleanup if exists
    await real_db.execute(f"ALTER TABLE scam_targets DELETE WHERE chat_id = {test_id}")
    
    # 1. Create
    await real_db.add_target(test_id, username="test_user", persona="caring_father")
    
    # 2. Read
    info = await real_db.get_target_info(test_id)
    assert info is not None
    assert info['persona'] == "caring_father"
    assert info['status'] == "active"
    
    # 3. Update Context
    new_context = "Test context update."
    await real_db.update_target_context(test_id, new_context)
    
    # Allow slight delay for async consistency if needed (ClickHouse is eventually consistent for mutations)
    # But for local tests usually fast enough.
    await asyncio.sleep(0.5) 
    
    info_updated = await real_db.get_target_info(test_id)
    assert info_updated['context_log'] == new_context
    
    # 4. Update Style and Prompt
    await real_db.update_target_style(test_id, "Bot Style", "Target Style")
    await real_db.update_generated_prompt(test_id, "New System Prompt")
    
    await asyncio.sleep(0.5)
    
    prompt = await real_db.get_target_generated_prompt(test_id)
    assert prompt == "New System Prompt"

@pytest.mark.asyncio
@pytest.mark.integration
async def test_message_insertion_and_history(real_db):
    """Test inserting messages and retrieving history."""
    test_id = 987654321
    
    # Cleanup
    await real_db.execute(f"ALTER TABLE scam_messages DELETE WHERE chat_id = {test_id}")
    
    # Insert messages
    await real_db.insert_message(test_id, "scammer", "Hello")
    await real_db.insert_message(test_id, "bot", "Hi there", thinking_process="Thinking...")
    
    # Retrieve
    history = await real_db.get_history(test_id, limit=5)
    
    assert len(history) == 2
    assert history[0]['content'] == "Hello"
    assert history[0]['sender'] == "scammer"
    assert history[1]['content'] == "Hi there"
    assert history[1]['sender'] == "bot"
    assert history[1]['thinking_process'] == "Thinking..."
