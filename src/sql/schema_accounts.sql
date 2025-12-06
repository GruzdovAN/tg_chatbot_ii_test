-- Схема для работы с аккаунтами и историей общения
-- Создает таблицы: role_categories, roles, accounts, chat_history

-- Таблица категорий ролей пользователей
-- Используется для группировки ролей (семья, мошенники, работа и т.д.)
CREATE TABLE IF NOT EXISTS role_categories (
    id String COMMENT 'Уникальный идентификатор категории (slug: family, scam, work, other)',
    name String COMMENT 'Отображаемое имя категории (например: "Семья", "Мошенники", "Работа")',
    description String DEFAULT '' COMMENT 'Описание категории',
    icon String DEFAULT '' COMMENT 'Иконка или эмодзи для категории (опционально)',
    sort_order Int32 DEFAULT 0 COMMENT 'Порядок сортировки для отображения',
    created_at DateTime DEFAULT now() COMMENT 'Дата создания',
    updated_at DateTime DEFAULT now() COMMENT 'Дата обновления'
) ENGINE = MergeTree()
ORDER BY id
COMMENT 'Категории ролей пользователей для группировки (семья, мошенники, работа и т.д.)';

-- Таблица ролей пользователей
-- Хранит все возможные роли (скамер, дочь, жена и т.д.) с настройками поведения бота
CREATE TABLE IF NOT EXISTS roles (
    id String COMMENT 'Уникальный идентификатор роли (slug: scammer, daughter, wife, mother, friend, colleague, user)',
    name String COMMENT 'Отображаемое имя роли (например: "Скамер", "Дочь", "Жена")',
    description String DEFAULT '' COMMENT 'Описание роли',
    category_id String DEFAULT 'other' COMMENT 'Категория роли (ссылка на role_categories.id)',
    default_persona String DEFAULT 'default' COMMENT 'Роль бота по умолчанию для этой роли пользователя (ссылка на personas.id)',
    response_delay_multiplier Float32 DEFAULT 1.0 COMMENT 'Множитель задержки ответа (для семьи обычно больше, для скамеров меньше)',
    created_at DateTime DEFAULT now() COMMENT 'Дата создания',
    updated_at DateTime DEFAULT now() COMMENT 'Дата обновления'
) ENGINE = MergeTree()
ORDER BY id
COMMENT 'Справочник ролей пользователей (скамер, дочь, жена и т.д.) с настройками поведения бота';

-- Таблица аккаунтов для общения
-- Хранит информацию о всех контактах с именами и ролями
CREATE TABLE IF NOT EXISTS accounts (
    id Int64 COMMENT 'Telegram chat_id (уникальный идентификатор аккаунта)',
    name String DEFAULT '' COMMENT 'Имя/псевдоним контакта (например: "Иван", "Мама", "Скамер #1")',
    username String DEFAULT '' COMMENT 'Telegram username (@username, если есть)',
    role_id String DEFAULT 'user' COMMENT 'Роль контакта (ссылка на roles.id)',
    status Enum('active' = 1, 'paused' = 2, 'blocked' = 3) DEFAULT 'active' COMMENT 'Статус: active (активен), paused (приостановлен), blocked (заблокирован)',
    phone String DEFAULT '' COMMENT 'Номер телефона (если известен)',
    notes String DEFAULT '' COMMENT 'Заметки о контакте',
    created_at DateTime DEFAULT now() COMMENT 'Дата создания',
    updated_at DateTime DEFAULT now() COMMENT 'Дата обновления'
) ENGINE = MergeTree()
ORDER BY id
COMMENT 'Список аккаунтов для общения с именами, ролями и статусами';

-- Таблица истории общения
-- Хранит всю историю переписки, привязанную к аккаунтам
CREATE TABLE IF NOT EXISTS chat_history (
    id UInt64 COMMENT 'Автоинкремент ID сообщения',
    account_id Int64 COMMENT 'Ссылка на accounts.id (Telegram chat_id)',
    timestamp DateTime COMMENT 'Время сообщения',
    sender Enum('user' = 1, 'agent' = 2) COMMENT 'Отправитель: user (собеседник) или agent (бот)',
    content String COMMENT 'Текст сообщения',
    media_type String DEFAULT 'text' COMMENT 'Тип медиа: text, photo, video, document, voice',
    media_file_id String DEFAULT '' COMMENT 'Telegram file_id для медиа',
    media_path String DEFAULT '' COMMENT 'Локальный путь к скачанному медиа (если есть)',
    message_id Int64 DEFAULT 0 COMMENT 'Telegram message_id (для связи с Telegram)',
    is_forwarded UInt8 DEFAULT 0 COMMENT 'Флаг пересланного сообщения (0 или 1)',
    forwarded_from String DEFAULT '' COMMENT 'От кого переслано',
    thinking_process String DEFAULT '' COMMENT 'Мысли модели (для сообщений от бота)',
    tool_calls String DEFAULT '' COMMENT 'Лог вызова инструментов',
    input_tokens Int32 DEFAULT 0 COMMENT 'Токены входа (для AI)',
    output_tokens Int32 DEFAULT 0 COMMENT 'Токены выхода (для AI)',
    cost Float64 DEFAULT 0.0 COMMENT 'Стоимость запроса ($)',
    model String DEFAULT '' COMMENT 'Модель AI',
    exported_at DateTime DEFAULT NULL COMMENT 'Когда было экспортировано (для выгрузки истории)'
) ENGINE = MergeTree()
ORDER BY (account_id, timestamp)
COMMENT 'История общения с аккаунтами для выгрузки и анализа';
