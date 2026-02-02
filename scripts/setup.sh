#!/bin/bash

set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

question() {
    echo -e "${BLUE}[?]${NC} $1"
}

# Проверка команды
check_command() {
    command -v "$1" &> /dev/null
}

# Проверка компонентов
check_components() {
    info "Проверка установленных компонентов..."
    
    local missing=0
    
    if ! check_command python3; then
        error "Python 3 не найден"
        missing=1
    else
        info "✓ Python 3 найден: $(python3 --version)"
    fi
    
    if ! check_command uv; then
        error "uv не найден. Запустите: ./scripts/install.sh"
        missing=1
    else
        info "✓ uv найден: $(uv --version)"
    fi
    
    # Проверка ClickHouse
    if check_command clickhouse-client || docker ps | grep -q clickhouse; then
        info "✓ ClickHouse найден"
    else
        warn "ClickHouse не найден. Убедитесь, что он установлен или запущен в Docker"
    fi
    
    if [ $missing -eq 1 ]; then
        error "Некоторые компоненты отсутствуют. Установите их перед продолжением."
        exit 1
    fi
}

# Проверка/создание .env файла
setup_env_file() {
    if [ ! -f .env ]; then
        if [ -f .env.example ]; then
            info "Создание .env из .env.example..."
            cp .env.example .env
        else
            error ".env.example не найден. Создайте .env вручную."
            exit 1
        fi
    fi
    
    info ".env файл готов"
}

# Интерактивный ввод переменных
interactive_setup() {
    info "Интерактивная настройка переменных окружения..."
    info "Нажмите Enter, чтобы оставить значение по умолчанию или пропустить"
    echo ""
    
    # Telegram API
    question "Введите API_ID_TG (получить на https://my.telegram.org):"
    read -r api_id
    if [ -n "$api_id" ]; then
        sed -i "s/^API_ID_TG=.*/API_ID_TG=$api_id/" .env
    fi
    
    question "Введите API_HASH_TG:"
    read -r api_hash
    if [ -n "$api_hash" ]; then
        sed -i "s/^API_HASH_TG=.*/API_HASH_TG=$api_hash/" .env
    fi
    
    # ClickHouse
    question "Введите CLICKHOUSE_HOST (по умолчанию: localhost):"
    read -r ch_host
    if [ -n "$ch_host" ]; then
        sed -i "s/^CLICKHOUSE_HOST=.*/CLICKHOUSE_HOST=$ch_host/" .env
    fi
    
    question "Введите CLICKHOUSE_PORT (по умолчанию: 8123):"
    read -r ch_port
    if [ -n "$ch_port" ]; then
        sed -i "s/^CLICKHOUSE_PORT=.*/CLICKHOUSE_PORT=$ch_port/" .env
    fi
    
    question "Введите CLICKHOUSE_DB (по умолчанию: chatbot):"
    read -r ch_db
    if [ -n "$ch_db" ]; then
        sed -i "s/^CLICKHOUSE_DB=.*/CLICKHOUSE_DB=$ch_db/" .env
    fi
    
    question "Введите CLICKHOUSE_USER (по умолчанию: default):"
    read -r ch_user
    if [ -n "$ch_user" ]; then
        sed -i "s/^CLICKHOUSE_USER=.*/CLICKHOUSE_USER=$ch_user/" .env
    fi
    
    question "Введите CLICKHOUSE_PASSWORD (оставьте пустым если нет):"
    read -r ch_pass
    if [ -n "$ch_pass" ]; then
        sed -i "s/^CLICKHOUSE_PASSWORD=.*/CLICKHOUSE_PASSWORD=$ch_pass/" .env
    fi
    
    # Google Cloud
    question "Введите VERTEX_PROJECT_ID:"
    read -r vertex_project
    if [ -n "$vertex_project" ]; then
        sed -i "s/^VERTEX_PROJECT_ID=.*/VERTEX_PROJECT_ID=$vertex_project/" .env
    fi
    
    question "Введите VERTEX_LOCATION (по умолчанию: us-central1):"
    read -r vertex_location
    if [ -n "$vertex_location" ]; then
        sed -i "s/^VERTEX_LOCATION=.*/VERTEX_LOCATION=$vertex_location/" .env
    fi
    
    # TARGET_USER_ID
    question "Введите TARGET_USER_ID (ID пользователей через запятую, можно оставить пустым):"
    read -r target_id
    if [ -n "$target_id" ]; then
        sed -i "s/^TARGET_USER_ID=.*/TARGET_USER_ID=$target_id/" .env
    fi
    
    info "Настройка завершена"
}

# Проверка подключения к ClickHouse
check_clickhouse() {
    info "Проверка подключения к ClickHouse..."
    
    # Загружаем переменные из .env
    export $(grep -v '^#' .env | xargs)
    
    CLICKHOUSE_HOST="${CLICKHOUSE_HOST:-localhost}"
    CLICKHOUSE_PORT="${CLICKHOUSE_PORT:-8123}"
    CLICKHOUSE_DB="${CLICKHOUSE_DB:-chatbot}"
    CLICKHOUSE_USER="${CLICKHOUSE_USER:-default}"
    CLICKHOUSE_PASSWORD="${CLICKHOUSE_PASSWORD:-}"
    
    # Проверка через clickhouse-client или curl
    if check_command clickhouse-client; then
        if clickhouse-client --query "SELECT 1" 2>/dev/null; then
            info "✓ Подключение к ClickHouse успешно"
        else
            error "Не удалось подключиться к ClickHouse через clickhouse-client"
            return 1
        fi
    elif check_command curl; then
        if curl -s "http://${CLICKHOUSE_HOST}:${CLICKHOUSE_PORT}/ping" > /dev/null; then
            info "✓ ClickHouse доступен по HTTP"
        else
            error "Не удалось подключиться к ClickHouse через HTTP"
            return 1
        fi
    else
        warn "Не удалось проверить ClickHouse (нет clickhouse-client или curl)"
    fi
    
    return 0
}

# Создание БД если не существует
create_database() {
    info "Создание базы данных если не существует..."
    
    export $(grep -v '^#' .env | xargs)
    CLICKHOUSE_DB="${CLICKHOUSE_DB:-chatbot}"
    
    if check_command clickhouse-client; then
        clickhouse-client --query "CREATE DATABASE IF NOT EXISTS $CLICKHOUSE_DB" 2>/dev/null || true
        info "✓ База данных $CLICKHOUSE_DB готова"
    else
        warn "clickhouse-client не найден, пропускаем создание БД"
    fi
}

# Инициализация БД
init_database() {
    info "Инициализация базы данных..."
    
    export PATH="$HOME/.cargo/bin:$PATH"
    uv run python scripts/init_db.py
    
    if [ $? -eq 0 ]; then
        info "✓ База данных инициализирована"
    else
        error "Ошибка инициализации базы данных"
        return 1
    fi
}

# Инициализация ролей
init_roles() {
    info "Инициализация ролей и категорий..."
    
    export PATH="$HOME/.cargo/bin:$PATH"
    uv run python scripts/init_roles.py
    
    if [ $? -eq 0 ]; then
        info "✓ Роли инициализированы"
    else
        error "Ошибка инициализации ролей"
        return 1
    fi
}

# Проверка подключения к Telegram
check_telegram() {
    info "Проверка настроек Telegram..."
    
    export $(grep -v '^#' .env | xargs)
    
    if [ -z "$API_ID_TG" ] || [ "$API_ID_TG" = "0" ] || [ -z "$API_HASH_TG" ]; then
        warn "Telegram API не настроен. Настройте API_ID_TG и API_HASH_TG в .env"
        return 1
    fi
    
    info "✓ Telegram API настроен"
    
    # Проверка файла сессии
    if [ -f "scam_defender_session.session" ]; then
        info "✓ Файл сессии Telegram найден"
    else
        warn "Файл сессии Telegram не найден. Он будет создан при первом запуске бота"
    fi
}

# Проверка подключения к Google Cloud
check_google_cloud() {
    info "Проверка настроек Google Cloud..."
    
    export $(grep -v '^#' .env | xargs)
    
    if [ -z "$VERTEX_PROJECT_ID" ]; then
        warn "VERTEX_PROJECT_ID не настроен"
        return 1
    fi
    
    if [ -z "$VERTEX_CLIENT_EMAIL" ] || [ -z "$VERTEX_PRIVATE_KEY" ]; then
        warn "Google Cloud credentials не настроены полностью"
        return 1
    fi
    
    info "✓ Google Cloud настроен"
}

# Основная функция
main() {
    info "=========================================="
    info "Первоначальная настройка проекта"
    info "=========================================="
    echo ""
    
    # Проверка компонентов
    check_components
    echo ""
    
    # Настройка .env
    setup_env_file
    echo ""
    
    # Интерактивная настройка
    question "Хотите настроить переменные окружения интерактивно? (y/n):"
    read -r answer
    if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
        interactive_setup
        echo ""
    else
        info "Пропущена интерактивная настройка. Отредактируйте .env вручную"
        echo ""
    fi
    
    # Проверка ClickHouse
    if check_clickhouse; then
        create_database
        echo ""
    else
        error "Не удалось подключиться к ClickHouse. Проверьте настройки в .env"
        exit 1
    fi
    
    # Инициализация БД
    init_database
    echo ""
    
    # Инициализация ролей
    init_roles
    echo ""
    
    # Проверка Telegram
    check_telegram
    echo ""
    
    # Проверка Google Cloud
    check_google_cloud
    echo ""
    
    info "=========================================="
    info "Настройка завершена!"
    info "=========================================="
    info ""
    info "Следующие шаги:"
    info "1. Убедитесь, что все переменные в .env настроены правильно"
    info "2. Запустите бота: uv run python scripts/main.py"
    info "3. Или используйте Docker: docker-compose up -d"
    info ""
}

main "$@"

