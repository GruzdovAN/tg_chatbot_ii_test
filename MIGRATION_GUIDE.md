# Миграция на Universal RolePlay Bot Platform

## Обзор изменений

Проект трансформирован из "scam-defender" в универсальную платформу для ролевого общения. Теперь поведение бота определяется конфигурациями, хранящимися в базе данных, а не хардкодом.

## Новые таблицы

1. **personas** - Конфигурации ролей бота (заменяет хардкод в prompts.py)
2. **conversations** - Универсальные сессии диалогов (заменяет scam_targets)
3. **messages** - Универсальная история сообщений (заменяет scam_messages)

Старые таблицы (`scam_targets`, `scam_messages`) сохранены для обратной совместимости.

## Шаги миграции

1. **Инициализация новых таблиц:**
   ```bash
   # Запустит init_db, который создаст новые таблицы
   python scripts/init_db.py
   ```

2. **Загрузка personas из legacy промптов:**
   ```bash
   python scripts/init_personas.py
   ```

3. **Проверка:**
   ```bash
   python scripts/debug_db.py
   ```

## Использование новых API

### Работа с personas

```python
from src.core.database import AsyncClickHouseClient

db = AsyncClickHouseClient()

# Получить persona
persona = await db.get_persona('scam_victim')

# Создать/обновить persona
await db.upsert_persona(
    persona_id='new_role',
    name='New Role',
    description='Описание роли',
    system_prompt_template='Промпт для роли...',
    engagement_policy='proactive',
    proactive_delay_min_minutes=5,
    proactive_delay_max_minutes=30
)
```

### Работа с conversations

```python
# Получить conversation
conv = await db.get_conversation(chat_id=123456)

# Создать/обновить conversation
await db.upsert_conversation(
    chat_id=123456,
    username='user123',
    agent_persona='scam_victim',
    user_role='scammer',
    context_log='Контекст диалога...'
)
```

### Работа с messages

```python
# Вставить сообщение
await db.insert_message_universal(
    chat_id=123456,
    sender='user',  # или 'agent'
    content='Текст сообщения',
    timestamp=datetime.now()
)

# Получить историю
history = await db.get_history_universal(chat_id=123456, limit=50)
```

## Обратная совместимость

Старые методы (`get_target_info`, `insert_message`, `get_history`) продолжают работать со старыми таблицами. Постепенно мигрируйте на новые методы с суффиксом `_universal` или без специфичных названий.

## Создание новых ролей

Новые роли можно создавать прямо в БД, без изменения кода:

```sql
INSERT INTO personas (id, name, description, system_prompt_template, engagement_policy)
VALUES (
    'english_tutor',
    'Репетитор английского',
    'Роль репетитора для обучения английскому',
    'Ты — опытный репетитор английского языка...',
    'proactive'
);
```

Затем используйте эту роль в conversation:
```python
await db.upsert_conversation(
    chat_id=123456,
    agent_persona='english_tutor',
    user_role='student'
)
```
