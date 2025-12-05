#!/bin/bash

# Настройки
IMAGE_NAME="scam-defender"
CONTAINER_NAME="scam-defender"
ENV_FILE="/home/agruzdov/.envs/.env"
SESSION_FILE="scam_defender_session.session"

# 1. Сборка образа (Build) - теперь через безопасный скрипт с тестами
echo "🔨 Запуск build_and_test.sh..."
SCRIPT_DIR=$(dirname "$0")
bash "$SCRIPT_DIR/build_and_test.sh"

if [ $? -ne 0 ]; then
    echo "❌ Ошибка: build_and_test.sh завершился с ошибкой. Контейнер не будет запущен."
    exit 1
fi

# После успешной сборки продолжаем
LATEST_IMAGE="$IMAGE_NAME:latest"
echo "🚀 Используем образ: $LATEST_IMAGE"

# Подготовка аргументов для монтирования
MOUNTS="-v $(pwd):/app"
if [ -f "$SESSION_FILE" ]; then
    MOUNTS="$MOUNTS -v $(pwd)/$SESSION_FILE:/app/$SESSION_FILE"
else
    echo "⚠️ Файл сессии $SESSION_FILE не найден! Бот может не запуститься."
fi

# 2. Проверка состояния контейнера
if docker ps -q -f name=$CONTAINER_NAME | grep -q .; then
    echo "✅ Контейнер $CONTAINER_NAME уже запущен, входим в него..."
    if [ -t 0 ]; then
        docker exec -it $CONTAINER_NAME bash
    else
        docker exec $CONTAINER_NAME bash
    fi

elif docker ps -aq -f name=$CONTAINER_NAME | grep -q .; then
    echo "🔄 Контейнер $CONTAINER_NAME существует, но остановлен. Запускаем его..."
    docker start $CONTAINER_NAME
    
    if [ -t 0 ]; then
        docker exec -it $CONTAINER_NAME bash
    else
        docker exec $CONTAINER_NAME bash
    fi

else
    echo "🆕 Создаем новый контейнер $CONTAINER_NAME..."
    
    if [ -t 0 ]; then
        # Интерактивный режим (Dev) - запускаем bash
        # --rm удалит контейнер после выхода, удобно для тестов
        # --network host для удобного доступа к локальной БД на Linux
        docker run --rm \
         $MOUNTS \
         --network host \
         --env-file $ENV_FILE \
         --env CLICKHOUSE_HOST=localhost \
         --workdir /app \
         --name $CONTAINER_NAME \
         -it \
         $LATEST_IMAGE \
         bash
    else
        # Фоновый режим (Prod) - запускаем основного бота
        # --restart unless-stopped перезапустит бота при падении
        docker run -d \
         $MOUNTS \
         --network host \
         --env-file $ENV_FILE \
         --env CLICKHOUSE_HOST=localhost \
         --workdir /app \
         --name $CONTAINER_NAME \
         --restart unless-stopped \
         $LATEST_IMAGE \
         uv run scripts/main.py
         
        echo "✅ Контейнер $CONTAINER_NAME запущен в фоновом режиме (Prod)."
    fi
fi

