from datetime import datetime

import pytest

# Используем фикстуру real_db из conftest.py


@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_role_category(real_db):
    """Тест получения категории роли."""
    db = real_db
    # Сначала инициализируем категории
    from scripts.init_roles import init_roles

    await init_roles()

    category = await db.get_role_category("family")
    assert category is not None
    assert category["id"] == "family"
    assert category["name"] == "Семья"

    # Тест несуществующей категории
    category = await db.get_role_category("nonexistent")
    assert category is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_role(real_db):
    """Тест получения роли."""
    db = real_db
    # Сначала инициализируем роли
    from scripts.init_roles import init_roles

    await init_roles()

    role = await db.get_role("scammer")
    assert role is not None
    assert role["id"] == "scammer"
    assert role["name"] == "Скамер"
    assert role["category_id"] == "scam"

    # Тест несуществующей роли
    role = await db.get_role("nonexistent")
    assert role is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_list_roles(real_db):
    """Тест получения списка ролей."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    roles = await db.list_roles()
    assert len(roles) > 0

    # Проверяем наличие основных ролей
    role_ids = [r["id"] for r in roles]
    assert "scammer" in role_ids
    assert "daughter" in role_ids
    assert "wife" in role_ids


@pytest.mark.asyncio
@pytest.mark.integration
async def test_upsert_account(real_db):
    """Тест создания и обновления аккаунта."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 999999999

    # Создание аккаунта
    result = await db.upsert_account(
        account_id=test_id,
        name="Тестовый аккаунт",
        username="test_user",
        role_id="scammer",
        status="active",
        phone="+79991234567",
        notes="Тестовые заметки",
    )
    assert result is True

    # Проверка создания
    account = await db.get_account(test_id)
    assert account is not None
    assert account["name"] == "Тестовый аккаунт"
    assert account["username"] == "test_user"
    assert account["role_id"] == "scammer"
    assert account["status"] == "active"

    # Обновление аккаунта
    result = await db.upsert_account(
        account_id=test_id,
        name="Обновленное имя",
        role_id="daughter",
        status="paused",
    )
    assert result is True

    # Проверка обновления
    account = await db.get_account(test_id)
    assert account["name"] == "Обновленное имя"
    assert account["role_id"] == "daughter"
    assert account["status"] == "paused"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_account(real_db):
    """Тест получения аккаунта."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 888888888

    # Создаем тестовый аккаунт
    await db.upsert_account(
        account_id=test_id,
        name="Аккаунт для получения",
        role_id="wife",
    )

    # Получаем аккаунт
    account = await db.get_account(test_id)
    assert account is not None
    assert account["id"] == test_id
    assert account["name"] == "Аккаунт для получения"
    assert account["role_id"] == "wife"

    # Тест несуществующего аккаунта
    account = await db.get_account(777777777)
    assert account is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_list_accounts(real_db):
    """Тест получения списка аккаунтов."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    # Создаем несколько тестовых аккаунтов
    await db.upsert_account(account_id=111111111, name="Аккаунт 1", role_id="scammer", status="active")
    await db.upsert_account(account_id=222222222, name="Аккаунт 2", role_id="daughter", status="active")
    await db.upsert_account(account_id=333333333, name="Аккаунт 3", role_id="wife", status="paused")

    # Получаем все аккаунты
    accounts = await db.list_accounts()
    assert len(accounts) >= 3

    # Фильтр по статусу
    active_accounts = await db.list_accounts(status="active")
    assert len(active_accounts) >= 2

    paused_accounts = await db.list_accounts(status="paused")
    assert len(paused_accounts) >= 1


@pytest.mark.asyncio
@pytest.mark.integration
async def test_insert_chat_history(real_db):
    """Тест вставки истории общения."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 666666666

    # Создаем аккаунт
    await db.upsert_account(account_id=test_id, name="Тест истории", role_id="user")

    # Вставляем сообщение от пользователя
    result = await db.insert_chat_history(
        account_id=test_id,
        timestamp=datetime.now(),
        sender="user",
        content="Привет, это тестовое сообщение",
        media_type="text",
    )
    assert result is True

    # Вставляем сообщение от агента
    result = await db.insert_chat_history(
        account_id=test_id,
        timestamp=datetime.now(),
        sender="agent",
        content="Привет! Как дела?",
        thinking_process="Думаю, как ответить",
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
        model="gemini-2.5-flash",
    )
    assert result is True

    # Получаем историю
    history = await db.get_chat_history(test_id, limit=10)
    assert len(history) == 2
    assert history[0]["sender"] == "user"
    assert history[0]["content"] == "Привет, это тестовое сообщение"
    assert history[1]["sender"] == "agent"
    assert history[1]["content"] == "Привет! Как дела?"
    assert history[1]["thinking_process"] == "Думаю, как ответить"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_chat_history(real_db):
    """Тест получения истории общения."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 555555555

    # Создаем аккаунт и добавляем несколько сообщений
    await db.upsert_account(account_id=test_id, name="Тест истории 2", role_id="scammer")

    messages = [
        ("user", "Сообщение 1"),
        ("agent", "Ответ 1"),
        ("user", "Сообщение 2"),
    ]

    base_time = datetime.now()
    for i, (sender, content) in enumerate(messages):
        await db.insert_chat_history(
            account_id=test_id,
            timestamp=base_time.replace(second=i),
            sender=sender,
            content=content,
        )

    # Получаем историю
    history = await db.get_chat_history(test_id, limit=10)
    assert len(history) == 3

    # Проверяем порядок (старые первыми)
    assert history[0]["content"] == "Сообщение 1"
    assert history[1]["content"] == "Ответ 1"
    assert history[2]["content"] == "Сообщение 2"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_mark_history_exported(real_db):
    """Тест пометки истории как экспортированной."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 444444444

    # Создаем аккаунт и добавляем сообщение
    await db.upsert_account(account_id=test_id, name="Тест экспорта", role_id="user")
    await db.insert_chat_history(
        account_id=test_id,
        timestamp=datetime.now(),
        sender="user",
        content="Тестовое сообщение",
    )

    # Помечаем как экспортированное
    result = await db.mark_history_exported(test_id)
    assert result is True


@pytest.mark.asyncio
@pytest.mark.integration
async def test_invalid_role_id(real_db):
    """Тест валидации: попытка использовать несуществующий role_id."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 333333333

    # Попытка создать аккаунт с несуществующей ролью
    # В ClickHouse нет foreign keys, поэтому это технически возможно,
    # но мы должны проверить, что метод не падает
    result = await db.upsert_account(
        account_id=test_id,
        name="Тест невалидной роли",
        role_id="nonexistent_role",
    )
    # Метод должен выполниться, но роль будет невалидной
    assert result is True

    account = await db.get_account(test_id)
    assert account is not None
    assert account["role_id"] == "nonexistent_role"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_duplicate_account_id(real_db):
    """Тест создания дубликата аккаунта (должен обновить существующий)."""
    db = real_db
    from scripts.init_roles import init_roles

    await init_roles()

    test_id = 222222222

    # Создаем первый раз
    await db.upsert_account(account_id=test_id, name="Первое имя", role_id="scammer")

    # Создаем второй раз с другими данными
    await db.upsert_account(account_id=test_id, name="Второе имя", role_id="daughter")

    # Проверяем, что обновилось, а не создалось дубликат
    accounts = await db.list_accounts()
    matching = [a for a in accounts if a["id"] == test_id]
    assert len(matching) == 1
    assert matching[0]["name"] == "Второе имя"
    assert matching[0]["role_id"] == "daughter"
