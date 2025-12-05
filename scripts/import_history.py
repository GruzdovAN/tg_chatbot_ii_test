import asyncio
import logging
import os
import re
import sys
from datetime import datetime

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from src.core.database import AsyncClickHouseClient

load_dotenv("/home/agruzdov/.envs/.env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

RAW_HISTORY = """Artem Gruzdov, [5 дек. 2025 г., 12:21:49]: вы живой человек или бот? Support, [5 дек. 2025 г., 12:22:24]: Я живой человек, мне нужно получить от Вас команду. Выбирете пожалуйста — какой вариант для Вас более подходит Artem Gruzdov, [5 дек. 2025 г., 12:22:45]: почему только 2 варианта? Support, [5 дек. 2025 г., 12:23:19]: Потому что в данной ситуации можем только их предложить В любом другом случае вынужден покинуть Вас, меня ждут еще 37 человек моего ответа Artem Gruzdov, [5 дек. 2025 г., 12:23:56]: я оплатил 5 дней назад, почему вариант только сейчас появился? Support, [5 дек. 2025 г., 12:24:10]: Потому что ждали ответ от провайдера Artem Gruzdov, [5 дек. 2025 г., 12:24:47]: ок, как заполнить за]явление на возврат? Support, [5 дек. 2025 г., 12:26:29]: Для заполнения возврата мне необходимо 1. Фотография паспорт 1 страница 2. Ваш контактный номер телефона 3. Реквизиты на которые должен поступить возврат 4. Полная выписка из банка где Вы оплачивали наши услуги Artem Gruzdov, [5 дек. 2025 г., 12:27:09]: а можно прислать правила в котором все это прописано? пришлете? я немного опасаюсь за свои перс данные"""

MONTH_MAP = {
    "янв": 1, "фев": 2, "мар": 3, "апр": 4, "май": 5, "июн": 6,
    "июл": 7, "авг": 8, "сен": 9, "окт": 10, "ноя": 11, "дек": 12
}

def parse_date(date_str):
    # Example: "5 дек. 2025 г., 12:21:49"
    # Regex to extract parts
    match = re.search(r'(\d{1,2})\s([а-я]{3})\.\s(\d{4})\sг\.,\s(\d{2}:\d{2}:\d{2})', date_str)
    if not match:
        return datetime.now()
    
    day, month_str, year, time_str = match.groups()
    month = MONTH_MAP.get(month_str, 1)
    
    dt_str = f"{year}-{month:02d}-{day} {time_str}"
    return datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")

async def import_history():
    db = AsyncClickHouseClient()
    # Ensure DB is connected/init
    await db.init_db()
    
    # Get target chat ID from env, default to 0 or a placeholder
    target_user_id = int(os.getenv("TARGET_USER_ID", "0"))
    if target_user_id == 0:
        logger.warning("TARGET_USER_ID not set or 0. Using dummy chat_id=123456.")
        target_user_id = 123456

    # Split raw history by "Name, [" pattern
    # We can assume the text starts with a name.
    # A regex lookahead might help, or just simple split if we know the names.
    
    # Strategy: Find all occurrences of "Name, [Date]: " and split text accordingly.
    # Names are "Artem Gruzdov" and "Support".
    
    pattern = r'(Artem Gruzdov|Support),\s\[(.*?)\]:\s'
    parts = re.split(pattern, RAW_HISTORY)
    # parts[0] empty (if starts with match)
    # parts[1] Name
    # parts[2] Date
    # parts[3] Message content (up to next match)
    # parts[4] Name ...
    
    if not parts[0]:
        parts = parts[1:]
        
    messages = []
    for i in range(0, len(parts), 3):
        if i+2 >= len(parts):
            break
        name = parts[i]
        date_str = parts[i+1]
        content = parts[i+2].strip()
        
        dt = parse_date(date_str)
        
        # Determine sender
        # Artem Gruzdov = User (Victim) -> In our DB, the BOT represents the user side. So sender='bot'.
        # Support = Scammer -> sender='scammer'.
        
        if "Artem" in name:
            sender = "bot"
        else:
            sender = "scammer"
            
        messages.append({
            "timestamp": dt,
            "sender": sender,
            "content": content,
            "chat_id": target_user_id
        })

    logger.info(f"Parsed {len(messages)} messages.")
    
    for msg in messages:
        await db.insert_message(
            chat_id=msg['chat_id'],
            sender=msg['sender'],
            content=msg['content'],
            # Override timestamp in DB? 
            # The insert_message method currently uses datetime.now().
            # I need to modify insert_message or manually insert to support custom timestamp.
            # Let's check database.py.
        )
        # insert_message uses datetime.now(). 
        # I should modify database.py to accept timestamp or use execute directly here.
        
    # Since insert_message hardcodes datetime.now(), we'll use a direct query here for import.
    
    client = db._get_client()
    data = []
    for msg in messages:
        data.append([
            msg['timestamp'],
            msg['chat_id'],
            msg['sender'],
            msg['content'],
            "text", # media_type
            "", # thinking
            "", # tool_calls
            0, 0, 0.0, "" # metrics
        ])
    
    def _insert_batch():
        client.insert('scam_messages', data, column_names=[
            'timestamp', 'chat_id', 'sender', 'content', 'media_type', 
            'thinking_process', 'tool_calls', 'input_tokens', 'output_tokens', 'cost', 'model'
        ])
    
    await asyncio.to_thread(_insert_batch)
    logger.info("Successfully imported messages to ClickHouse.")

if __name__ == "__main__":
    asyncio.run(import_history())

