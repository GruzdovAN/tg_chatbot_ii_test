import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta
import sys
import os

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

    def test_schedule_next_check_bot_last(self):
        """Test that next check is scheduled if bot sent the last message."""
        self.bot.last_sender = 'bot'
        self.bot.last_message_time = datetime.now()
        
        self.bot.schedule_next_check()
        
        self.assertIsNotNone(self.bot.next_proactive_check_time)
        self.assertTrue(self.bot.next_proactive_check_time > self.bot.last_message_time)
        
        # Check if it's within range
        diff_minutes = (self.bot.next_proactive_check_time - self.bot.last_message_time).total_seconds() / 60
        self.assertGreaterEqual(diff_minutes, 10)
        self.assertLessEqual(diff_minutes, 20)

    def test_schedule_next_check_scammer_last(self):
        """Test that next check is cancelled if scammer sent the last message."""
        # First set a schedule
        self.bot.next_proactive_check_time = datetime.now() + timedelta(minutes=15)
        
        # Update state
        self.bot.last_sender = 'scammer'
        self.bot.last_message_time = datetime.now()
        
        self.bot.schedule_next_check()
        
        self.assertIsNone(self.bot.next_proactive_check_time)

    def test_schedule_next_check_missing_state(self):
        """Test that nothing happens if state is missing."""
        self.bot.last_sender = None
        self.bot.last_message_time = None
        self.bot.next_proactive_check_time = None
        
        self.bot.schedule_next_check()
        
        self.assertIsNone(self.bot.next_proactive_check_time)

if __name__ == '__main__':
    unittest.main()
