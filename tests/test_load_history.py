from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
async def test_format_message_user(real_db):
    """Тест форматирования сообщения от пользователя."""
    from scripts.load_all_accounts_history import format_message

    # Создаем mock сообщение от пользователя
    message = MagicMock()
    message.id = 12345
    message.text = "Привет, это тестовое сообщение"
    message.out = False
    message.from_id = MagicMock()
    message.from_id.user_id = 99999
    message.date = datetime.now()
    message.media = None

    me_id = 11111

    result = format_message(message, me_id)

    assert result["sender"] == "user"
    assert result["content"] == "Привет, это тестовое сообщение"
    assert result["message_id"] == 12345
    assert result["media_type"] == "text"
    assert result["timestamp"] is not None


@pytest.mark.asyncio
async def test_format_message_agent(real_db):
    """Тест форматирования сообщения от агента."""
    from scripts.load_all_accounts_history import format_message

    # Создаем mock сообщение от агента
    message = MagicMock()
    message.id = 12346
    message.text = "Ответ от бота"
    message.out = True
    message.from_id = None
    message.date = datetime.now()
    message.media = None

    me_id = 11111

    result = format_message(message, me_id)

    assert result["sender"] == "agent"
    assert result["content"] == "Ответ от бота"
    assert result["message_id"] == 12346


@pytest.mark.asyncio
async def test_format_message_with_photo(real_db):
    """Тест форматирования сообщения с фото."""
    from telethon.tl.types import MessageMediaPhoto

    from scripts.load_all_accounts_history import format_message

    # Создаем mock сообщение с фото
    message = MagicMock()
    message.id = 12347
    message.text = "Фото"
    message.out = False
    message.from_id = None
    message.date = datetime.now()

    # Mock медиа
    photo = MagicMock()
    photo.id = 98765
    media = MessageMediaPhoto()
    media.photo = photo
    message.media = media

    me_id = 11111

    result = format_message(message, me_id)

    assert result["media_type"] == "photo"
    assert result["media_file_id"] == "98765"


@pytest.mark.asyncio
async def test_format_message_empty_content(real_db):
    """Тест форматирования сообщения с пустым содержимым."""
    from scripts.load_all_accounts_history import format_message

    message = MagicMock()
    message.id = 12348
    message.text = None
    message.out = False
    message.from_id = None
    message.date = datetime.now()
    message.media = None

    me_id = 11111

    result = format_message(message, me_id)

    assert result["content"] == ""
    assert result["message_id"] == 12348


@pytest.mark.asyncio
async def test_format_message_invalid(real_db):
    """Тест форматирования невалидного сообщения."""
    from scripts.load_all_accounts_history import format_message

    me_id = 11111

    # Невалидное сообщение
    with pytest.raises(ValueError):
        format_message(None, me_id)

    # Сообщение без id
    invalid_message = MagicMock()
    del invalid_message.id
    with pytest.raises(ValueError):
        format_message(invalid_message, me_id)


@pytest.mark.asyncio
async def test_find_chat_entity_by_id(real_db):
    """Тест поиска чата по ID."""
    from scripts.load_all_accounts_history import find_chat_entity

    client = AsyncMock()
    entity = MagicMock()
    entity.id = 123456

    client.get_entity = AsyncMock(return_value=entity)

    result = await find_chat_entity(client, 123456)

    assert result is not None
    assert result.id == 123456
    client.get_entity.assert_called_once_with(123456)


@pytest.mark.asyncio
async def test_find_chat_entity_not_found(real_db):
    """Тест поиска несуществующего чата."""
    from scripts.load_all_accounts_history import find_chat_entity

    client = AsyncMock()
    client.get_entity = AsyncMock(side_effect=Exception("Not found"))
    client.iter_dialogs = AsyncMock(return_value=[])

    result = await find_chat_entity(client, 999999)

    assert result is None


@pytest.mark.asyncio
async def test_save_messages_batch(real_db):
    """Тест batch-вставки сообщений."""
    from scripts.load_all_accounts_history import save_messages_batch

    db = real_db
    from scripts.init_roles import init_roles
    await init_roles()

    test_id = 888888888
    await db.upsert_account(account_id=test_id, name="Тест batch", role_id="user")

    messages = [
        {
            "sender": "user",
            "content": "Сообщение 1",
            "timestamp": datetime.now(),
            "media_type": "text",
            "media_file_id": "",
            "message_id": 1001,
        },
        {
            "sender": "agent",
            "content": "Ответ 1",
            "timestamp": datetime.now(),
            "media_type": "text",
            "media_file_id": "",
            "message_id": 1002,
        },
    ]

    result = await save_messages_batch(db, test_id, messages)

    assert result["saved"] == 2
    assert result["skipped"] == 0
    assert result["errors"] == 0

    # Проверяем, что сообщения сохранены
    history = await db.get_chat_history(test_id, limit=10)
    assert len(history) >= 2


@pytest.mark.asyncio
async def test_save_messages_batch_duplicates(real_db):
    """Тест batch-вставки с дубликатами."""
    from scripts.load_all_accounts_history import save_messages_batch

    db = real_db
    from scripts.init_roles import init_roles
    await init_roles()

    test_id = 777777777
    await db.upsert_account(account_id=test_id, name="Тест дубликатов", role_id="user")

    # Первая вставка
    messages1 = [
        {
            "sender": "user",
            "content": "Сообщение",
            "timestamp": datetime.now(),
            "media_type": "text",
            "media_file_id": "",
            "message_id": 2001,
        },
    ]

    result1 = await save_messages_batch(db, test_id, messages1)
    assert result1["saved"] == 1

    # Вторая вставка тех же сообщений (должны быть пропущены)
    result2 = await save_messages_batch(db, test_id, messages1)
    assert result2["saved"] == 0
    assert result2["skipped"] == 1


@pytest.mark.asyncio
async def test_check_message_exists(real_db):
    """Тест проверки существования сообщения."""
    db = real_db
    from scripts.init_roles import init_roles
    await init_roles()

    test_id = 666666666
    await db.upsert_account(account_id=test_id, name="Тест проверки", role_id="user")

    # Вставляем сообщение
    await db.insert_chat_history(
        account_id=test_id,
        timestamp=datetime.now(),
        sender="user",
        content="Тест",
        message_id=3001,
    )

    # Проверяем существование
    exists = await db.check_message_exists(test_id, 3001)
    assert exists is True

    # Проверяем несуществующее
    exists = await db.check_message_exists(test_id, 9999)
    assert exists is False


@pytest.mark.asyncio
async def test_insert_chat_history_batch(real_db):
    """Тест batch-вставки через database метод."""
    db = real_db
    from scripts.init_roles import init_roles
    await init_roles()

    test_id = 555555555
    await db.upsert_account(account_id=test_id, name="Тест batch DB", role_id="user")

    messages = [
        {
            "account_id": test_id,
            "sender": "user",
            "content": "Batch 1",
            "timestamp": datetime.now(),
            "media_type": "text",
            "message_id": 4001,
        },
        {
            "account_id": test_id,
            "sender": "agent",
            "content": "Batch 2",
            "timestamp": datetime.now(),
            "media_type": "text",
            "message_id": 4002,
        },
    ]

    result = await db.insert_chat_history_batch(messages)
    assert result == 2

    # Проверяем сохранение
    history = await db.get_chat_history(test_id, limit=10)
    assert len(history) >= 2
