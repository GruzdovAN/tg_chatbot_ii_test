# RolePlay Bot Platform 🤖

Универсальная платформа для ролевого общения на базе **Gemini 2.5 Flash**. 
Изначально создана как "Scam Defender" для автоматического общения с мошенниками, но теперь поддерживает любые роли и сценарии.

## 🎭 Концепция

Платформа позволяет создавать AI-агентов с различными персонажами (personas), поведение которых настраивается через базу данных без изменения кода. 
Сценарий "анти-скам" — лишь один из множества возможных (обучение, поддержка, развлечение и т.д.).

## 🚀 Возможности

*   **Gemini 2.5 Flash Integration**:
    *   **Thinking Mode**: Модель "думает" перед ответом, выстраивая стратегию поведения (мысли сохраняются в БД).
    *   **Code Execution**: Генерирует валидные фейковые данные (номера карт с алгоритмом Луна, ИНН и т.д.) через Python-код, чтобы повысить доверие.
    *   **Safety Filters**: Настроены специальные параметры безопасности (BLOCK_NONE) для корректной обработки контекста мошенничества.
*   **Persistence (ClickHouse)**:
    *   Полное сохранение истории переписки, мыслей модели и вызовов инструментов.
    *   Восстановление контекста ("регидратация") при каждом ответе.
    *   **Cost Tracking**: Подсчет токенов и стоимости каждого запроса к LLM.
*   **Telegram Userbot (Telethon)**:
    *   Эмуляция действий человека (статус "typing...", случайные задержки чтения и набора).
    *   Работа от имени реального аккаунта (Userbot).

## 🧠 Логика работы

1.  **Мониторинг**: Бот слушает входящие сообщения. Если сообщение от "целевого" скамера (`TARGET_USER_ID`), процесс запускается.
2.  **Анализ**:
    *   Сообщение сохраняется в ClickHouse.
    *   Загружается история последних сообщений (для контекста).
    *   Выполняется задержка (эмуляция чтения, 2-5 сек).
3.  **Генерация ответа (Gemini)**:
    *   Отправляется запрос в Vertex AI с системным промптом "наивной жертвы".
    *   Модель может использовать **Code Execution** для генерации данных или **Thinking**, чтобы продумать ход (например, "нужно потянуть время, спрошу про условия возврата").
4.  **Ответ**:
    *   Бот отправляет статус "typing..." (имитация набора текста, скорость ~0.1 сек/символ).
    *   Отправляется сгенерированный текст.
    *   В БД сохраняется ответ, ход мыслей (hidden), использование инструментов и стоимость запроса.
5.  **Startup Check**: При перезапуске бот анализирует историю. Если скамер ждет ответа, бот может проявить инициативу и написать первым.
6.  **Сценарий "Тишина" (Scheduler)**:
    *   Бот проверяет чат раз в минуту.
    *   Если последнее сообщение было от бота (мы ответили) и прошло более **2 часов** (настраиваемый интервал), бот анализирует ситуацию.
    *   Если уместно (скамер молчит, а мы ждем ответа), бот отправляет контекстное напоминание. Это не просто "Ау?", а осмысленная фраза, зависящая от предыдущего диалога (например: "Так что с возвратом?", "У меня не получается найти кнопку, вы поможете?", "Мне долго еще ждать?").
    *   Это позволяет вернуть внимание скамера и продолжить тратить его время.

## 🗄️ Схема Базы Данных (ClickHouse)

Платформа использует универсальную схему БД с тремя основными таблицами:

### Основные таблицы

#### 1. `personas` — Конфигурации ролей агента

Хранит настройки персонажей бота. Позволяет создавать новые роли без изменения кода.

| Поле | Тип | Описание |
| :--- | :--- | :--- |
| `id` | `String` | Уникальный идентификатор (slug, например: 'default', 'scam_victim') |
| `name` | `String` | Отображаемое имя роли |
| `description` | `String` | Краткое описание |
| `system_prompt_template` | `String` | Шаблон системного промпта для роли |
| `style_guide` | `String` | Инструкции по стилю общения |
| `engagement_policy` | `String` | Политика вовлеченности: 'reactive' (ждет пользователя) или 'proactive' (инициирует) |
| `proactive_delay_min_minutes` | `Int32` | Минимальная задержка для проактивных сообщений |
| `proactive_delay_max_minutes` | `Int32` | Максимальная задержка для проактивных сообщений |
| `dynamic_context_fields` | `String` | JSON-схема полей контекста (факты, имена и т.д.) |
| `created_at` | `DateTime` | Дата создания |
| `updated_at` | `DateTime` | Дата обновления |

#### 2. `conversations` — Сессии диалогов

Хранит информацию о текущих диалогах и их настройках.

| Поле | Тип | Описание |
| :--- | :--- | :--- |
| `chat_id` | `Int64` | ID чата (Telegram) |
| `username` | `String` | Username собеседника |
| `status` | `Enum('active', 'paused', 'blocked')` | Статус диалога |
| `agent_persona` | `String` | ID роли агента (ссылка на `personas.id`) |
| `user_role` | `String` | Роль пользователя (например: 'student', 'client', 'scammer') |
| `context_log` | `String` | Ментальная карта / контекст диалога |
| `agent_style_analysis` | `String` | Анализ стиля агента |
| `user_style_analysis` | `String` | Анализ стиля пользователя |
| `generated_system_prompt` | `String` | Динамически сгенерированный промпт |
| `created_at` | `DateTime` | Дата создания |
| `updated_at` | `DateTime` | Дата обновления |
| `notes` | `String` | Заметки |

#### 3. `messages` — История сообщений

Хранит всю историю переписки.

| Поле | Тип | Описание |
| :--- | :--- | :--- |
| `timestamp` | `DateTime` | Время сообщения |
| `chat_id` | `Int64` | ID чата (ссылка на `conversations.chat_id`) |
| `sender` | `Enum('user', 'agent')` | Отправитель: 'user' (собеседник) или 'agent' (бот) |
| `content` | `String` | Текст сообщения |
| `media_type` | `String` | Тип медиа (text, photo, etc.) |
| `thinking_process` | `String` | "Мысли" модели (скрытые от пользователя) |
| `tool_calls` | `String` | Лог вызова инструментов (код, результаты) |
| `input_tokens` | `Int32` | Количество входных токенов |
| `output_tokens` | `Int32` | Количество выходных токенов |
| `cost` | `Float64` | Стоимость запроса ($) |
| `model` | `String` | Имя использованной модели |

### Связи между таблицами

```
┌─────────────────┐
│    personas     │
│  (id: String)   │
│  - name         │
│  - prompt       │
│  - policy       │
└────────┬────────┘
         │
         │ agent_persona (FK)
         │
         ▼
┌─────────────────┐
│ conversations   │
│ (chat_id: Int64)│
│  - username     │
│  - status       │
│  - user_role    │
│  - context_log  │
└────────┬────────┘
         │
         │ chat_id (FK)
         │
         ▼
┌─────────────────┐
│    messages     │
│  (chat_id,      │
│   timestamp)    │
│  - sender       │
│  - content      │
│  - thinking     │
│  - cost         │
└─────────────────┘
```

**Пример данных:**

1. **Persona** `scam_victim` определяет поведение "наивной жертвы"
2. **Conversation** с `chat_id=123456` использует эту persona (`agent_persona='scam_victim'`)
3. **Messages** для этого `chat_id` содержат всю историю переписки

**Пример запросов:**

```sql
-- Получить все активные диалоги с их ролями
SELECT c.chat_id, c.username, p.name as persona_name, c.user_role
FROM conversations c
JOIN personas p ON c.agent_persona = p.id
WHERE c.status = 'active';

-- Получить последние сообщения для чата
SELECT timestamp, sender, content
FROM messages
WHERE chat_id = 123456
ORDER BY timestamp DESC
LIMIT 20;

-- Статистика по стоимости для роли
SELECT p.name, SUM(m.cost) as total_cost, COUNT(*) as message_count
FROM messages m
JOIN conversations c ON m.chat_id = c.chat_id
JOIN personas p ON c.agent_persona = p.id
WHERE m.sender = 'agent'
GROUP BY p.name;
```

**Описание связей:**

1. **`conversations.agent_persona` → `personas.id`**
   - Каждая сессия диалога привязана к роли агента из таблицы `personas`
   - Определяет поведение бота в этом диалоге

2. **`messages.chat_id` → `conversations.chat_id`**
   - Каждое сообщение принадлежит сессии диалога
   - Позволяет получать историю и контекст для конкретного чата

3. **`messages.sender`**
   - `'user'` — сообщение от собеседника
   - `'agent'` — сообщение от бота

### Legacy таблицы (для обратной совместимости)

Старые таблицы сохранены и продолжают работать:
- `scam_targets` → заменена на `conversations`
- `scam_messages` → заменена на `messages`
- `bot_personas` → заменена на `personas`

Подробнее о миграции см. [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)

## 📂 Структура проекта

*   `src/` — Основной исходный код.
    *   `core/` — Ядро: Движок AI (`ai_engine.py`), Клиент БД (`database.py`), Конфиг (`config.py`), Промпты (`prompts.py`).
    *   `bot/` — Логика Telegram клиента (`telegram_client.py`).
    *   `utils/` — Утилиты (расчет стоимости и пр.).
    *   `sql/` — SQL-схемы миграций.
*   `scripts/` — Скрипты запуска и обслуживания.
    *   `main.py` — Основная точка входа (запуск бота и планировщика).
    *   `init_db.py` — Инициализация таблиц в ClickHouse.
    *   `import_history.py` — Импорт старой переписки из текста в БД.
    *   `check_db.py` — Диагностика подключения к БД.
    *   `get_scammer_id.py` — Утилита для поиска ID пользователя по имени.
    *   `list_models.py` — Проверка доступных моделей в Vertex AI.

## 🛠 Установка и Запуск

Проект использует менеджер пакетов **uv**.

1.  **Установка зависимостей**:
    ```bash
    uv sync
    ```

2.  **Настройка окружения**:
    Проект ожидает переменные окружения в файле `/home/agruzdov/.envs/.env` (путь можно изменить в `src/core/config.py`).
    
    Необходимые переменные:
    *   `API_ID_TG`, `API_HASH_TG` — Telegram API.
    *   `TARGET_USER_ID` — ID пользователя (скамера), которому будет отвечать бот.
    *   `VERTEX_PROJECT_ID`, `VERTEX_LOCATION` — Google Cloud Project.
    *   `VERTEX_CLIENT_EMAIL`, `VERTEX_PRIVATE_KEY`... — Credentials для Service Account.
    *   `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`... — Доступы к ClickHouse.

3.  **Первый запуск**:
    ```bash
    # 1. Инициализация БД (создает все таблицы)
    uv run python scripts/init_db.py

    # 2. Загрузка personas из legacy промптов
    uv run python scripts/init_personas.py

    # 3. Проверка подключения и схемы
    uv run python scripts/check_db.py
    ```

4.  **Запуск бота**:
    ```bash
    uv run python scripts/main.py
    ```

## 🎨 Создание новых ролей

Новые роли можно создавать прямо в БД без изменения кода:

```sql
INSERT INTO personas (id, name, description, system_prompt_template, engagement_policy)
VALUES (
    'english_tutor',
    'Репетитор английского',
    'Роль репетитора для обучения английскому языку',
    'Ты — опытный репетитор английского языка. Твоя задача — помочь студенту улучшить навыки...',
    'proactive'
);
```

Затем используйте эту роль в conversation:
```python
from src.core.database import AsyncClickHouseClient

db = AsyncClickHouseClient()
await db.upsert_conversation(
    chat_id=123456,
    agent_persona='english_tutor',
    user_role='student'
)
```

Подробнее см. [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)

## 🐳 Запуск в Docker

Для запуска в изолированном контейнере предусмотрен `Dockerfile` и `docker-compose.yml`.

### Быстрый запуск

```bash
# Запуск с ClickHouse в Docker
docker-compose up -d

# Просмотр логов
docker-compose logs -f
```

### Что включает docker-compose

- **clickhouse** - сервис ClickHouse (автоматически запускается)
- **scam-defender** - основной бот

### Требования

- Файл `.env` в корне проекта (скопируйте из `.env.example`)
- Файл сессии `scam_defender_session.session` (создается при первом запуске)

### Настройка

1. Скопируйте `.env.example` в `.env` и заполните переменные
2. Запустите: `docker-compose up -d`
3. При первом запуске авторизуйтесь в Telegram (проверьте логи)

### Использование скриптов

```bash
# Запуск через скрипт (с проверками)
./scripts/run_docker.sh

# Перезапуск
docker-compose restart

# Остановка
docker-compose down
```

## 🧪 Тестирование

Проект покрыт интеграционными тестами (включая реальную отправку сообщений).

```bash
uv run python -m pytest
```

Для работы тестов требуется файл сессии `scam_defender_session.session` в корне проекта (можно скопировать от реального аккаунта).
