import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

# Add project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bot.telegram_client import TelegramBot
from src.core.config import config


class TestSchedulerLogic(unittest.TestCase):
    def setUp(self):
        # Mock config to have deterministic delays
        config.PROACTIVE_DELAY_MIN_MINUTES = 10
        config.PROACTIVE_DELAY_MAX_MINUTES = 20
        
        # Mock external dependencies
        with patch('src.bot.telegram_client.TelegramClient'), \
             patch('src.bot.telegram_client.AsyncClickHouseClient'), \
             patch('src.bot.telegram_client.AIEngine'):
            self.bot = TelegramBot()
            # Ensure chat_states is init
            self.bot.chat_states = {}
            # Mock targets cache
            self.bot.targets_cache = {
                123: {'target_role': 'scammer'},
                456: {'target_role': 'wife'} 
            }

    def test_schedule_next_check_bot_last_scammer(self):
        """Test check scheduled for scammer (standard delay)."""
        chat_id = 123
        state = self.bot.get_chat_state(chat_id)
        state["last_sender"] = 'bot'
        state["last_message_time"] = datetime.now()
        
        self.bot.schedule_next_check(chat_id)
        
        state = self.bot.get_chat_state(chat_id)
        self.assertIsNotNone(state["next_check_time"])
        
        diff_minutes = (state["next_check_time"] - state["last_message_time"]).total_seconds() / 60
        # Standard delay 10-20
        self.assertGreaterEqual(diff_minutes, 10)
        self.assertLessEqual(diff_minutes, 20)

    def test_schedule_next_check_bot_last_family(self):
        """Test check scheduled for family (doubled delay)."""
        chat_id = 456
        state = self.bot.get_chat_state(chat_id)
        state["last_sender"] = 'bot'
        state["last_message_time"] = datetime.now()
        
        self.bot.schedule_next_check(chat_id)
        
        state = self.bot.get_chat_state(chat_id)
        self.assertIsNotNone(state["next_check_time"])
        
        diff_minutes = (state["next_check_time"] - state["last_message_time"]).total_seconds() / 60
        # Doubled delay 20-40.
        # Since random is used, we mock it to be deterministic or check range.
        # BUT: if random.uniform(min, max) uses the modified min/max, it should be >= 20.
        # The failure was 13.01, which means it used the original range (10, 20).
        # This implies self.bot.targets_cache[456] was NOT accessed or 'role' was default.
        # schedule_next_check calls self.targets_cache.get(chat_id).
        # self.bot is created in setUp.
        # Is it possible that schedule_next_check logic failed to see the mocked cache?
        # Ah, the code uses self.targets_cache directly.
        # Wait, random.uniform(10, 20) can return 13.
        # random.uniform(20, 40) must return >= 20.
        
        self.assertGreaterEqual(diff_minutes, 20)
        self.assertLessEqual(diff_minutes, 40)

    def test_schedule_next_check_scammer_last(self):
        """Test check cancelled if other sent last message."""
        chat_id = 123
        state = self.bot.get_chat_state(chat_id)
        state["next_check_time"] = datetime.now() + timedelta(minutes=15)
        
        state["last_sender"] = 'scammer'
        state["last_message_time"] = datetime.now()
        
        self.bot.schedule_next_check(chat_id)
        
        self.assertIsNone(state["next_check_time"])

if __name__ == '__main__':
    unittest.main()
