#!/bin/bash

set -e  # Exit on error

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Функции для вывода
info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Определение дистрибутива Linux
detect_distro() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        DISTRO=$ID
        VERSION=$VERSION_ID
    else
        error "Не удалось определить дистрибутив Linux"
        exit 1
    fi
    info "Обнаружен дистрибутив: $DISTRO $VERSION"
}

# Проверка наличия команды
check_command() {
    if command -v "$1" &> /dev/null; then
        return 0
    else
        return 1
    fi
}

# Установка uv
install_uv() {
    if check_command uv; then
        info "uv уже установлен: $(uv --version)"
        return 0
    fi

    info "Установка uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
    
    if check_command uv; then
        info "uv успешно установлен: $(uv --version)"
    else
        error "Ошибка установки uv"
        exit 1
    fi
}

# Установка ClickHouse через Docker
install_clickhouse_docker() {
    if check_command docker; then
        info "Docker найден, используем ClickHouse в Docker"
        return 0
    else
        warn "Docker не найден. ClickHouse будет установлен через пакетный менеджер"
        return 1
    fi
}

# Установка ClickHouse через пакетный менеджер
install_clickhouse_package() {
    info "Установка ClickHouse через пакетный менеджер..."
    
    case $DISTRO in
        ubuntu|debian)
            info "Установка ClickHouse для Ubuntu/Debian..."
            sudo apt-get update
            sudo apt-get install -y apt-transport-https ca-certificates dirmngr
            sudo apt-key adv --keyserver hkp://keyserver.ubuntu.com:80 --recv 8919F6BD2B48D754
            echo "deb https://packages.clickhouse.com/deb stable main" | sudo tee /etc/apt/sources.list.d/clickhouse.list
            sudo apt-get update
            sudo apt-get install -y clickhouse-server clickhouse-client
            sudo service clickhouse-server start
            ;;
        centos|rhel|fedora)
            info "Установка ClickHouse для CentOS/RHEL/Fedora..."
            sudo yum install -y yum-utils
            sudo yum-config-manager --add-repo https://packages.clickhouse.com/rpm/clickhouse.repo
            sudo yum install -y clickhouse-server clickhouse-client
            sudo systemctl start clickhouse-server
            sudo systemctl enable clickhouse-server
            ;;
        arch|manjaro)
            info "Установка ClickHouse для Arch Linux..."
            sudo pacman -S --noconfirm clickhouse
            sudo systemctl start clickhouse-server
            sudo systemctl enable clickhouse-server
            ;;
        *)
            error "Неподдерживаемый дистрибутив: $DISTRO"
            warn "Пожалуйста, установите ClickHouse вручную. См. DEPLOYMENT.md"
            return 1
            ;;
    esac
    
    info "ClickHouse установлен. Проверка статуса..."
    sleep 2
    
    if check_command clickhouse-client; then
        info "ClickHouse успешно установлен"
        return 0
    else
        error "Ошибка установки ClickHouse"
        return 1
    fi
}

# Настройка ClickHouse
setup_clickhouse() {
    info "Настройка ClickHouse..."
    
    # Создание БД если не существует
    CLICKHOUSE_DB="${CLICKHOUSE_DB:-chatbot}"
    CLICKHOUSE_USER="${CLICKHOUSE_USER:-default}"
    CLICKHOUSE_PASSWORD="${CLICKHOUSE_PASSWORD:-}"
    
    if [ -n "$CLICKHOUSE_PASSWORD" ]; then
        clickhouse-client --query "CREATE DATABASE IF NOT EXISTS $CLICKHOUSE_DB" 2>/dev/null || \
        echo "CREATE DATABASE IF NOT EXISTS $CLICKHOUSE_DB" | clickhouse-client
        info "База данных $CLICKHOUSE_DB создана или уже существует"
    else
        warn "CLICKHOUSE_PASSWORD не установлен, используем настройки по умолчанию"
    fi
}

# Установка Python зависимостей
install_python_deps() {
    info "Установка Python зависимостей через uv..."
    
    if ! check_command uv; then
        install_uv
    fi
    
    export PATH="$HOME/.cargo/bin:$PATH"
    uv sync
    
    info "Python зависимости установлены"
}

# Создание структуры директорий
create_directories() {
    info "Создание необходимых директорий..."
    
    mkdir -p logs
    mkdir -p data
    
    info "Директории созданы"
}

# Копирование .env.example
copy_env_example() {
    if [ -f .env.example ] && [ ! -f .env ]; then
        info "Копирование .env.example в .env..."
        cp .env.example .env
        warn "Пожалуйста, отредактируйте .env файл с вашими настройками"
    elif [ -f .env ]; then
        info ".env файл уже существует, пропускаем копирование"
    else
        warn ".env.example не найден, создайте .env вручную"
    fi
}

# Основная функция
main() {
    info "Начало установки проекта..."
    
    # Определение дистрибутива
    detect_distro
    
    # Проверка Python
    if ! check_command python3; then
        error "Python 3 не найден. Установите Python 3.12 или выше"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
    info "Найден Python: $PYTHON_VERSION"
    
    # Установка uv
    install_uv
    export PATH="$HOME/.cargo/bin:$PATH"
    
    # Установка ClickHouse
    if install_clickhouse_docker; then
        info "ClickHouse будет использоваться через Docker (см. docker-compose.yml)"
    else
        install_clickhouse_package
        setup_clickhouse
    fi
    
    # Установка Python зависимостей
    install_python_deps
    
    # Создание директорий
    create_directories
    
    # Копирование .env
    copy_env_example
    
    info ""
    info "=========================================="
    info "Установка завершена!"
    info "=========================================="
    info ""
    info "Следующие шаги:"
    info "1. Отредактируйте .env файл с вашими настройками"
    info "2. Запустите: ./scripts/setup.sh для первоначальной настройки"
    info "3. Или запустите: docker-compose up -d для запуска с Docker"
    info ""
}

# Запуск
main "$@"

