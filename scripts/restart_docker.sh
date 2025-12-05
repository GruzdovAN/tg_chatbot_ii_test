#!/bin/bash

# Скрипт для полного перезапуска бота в ПРОДАКШЕН режиме (в фоне).
# 1. Останавливает и удаляет текущий контейнер.
# 2. Пересобирает образ.
# 3. Запускает новый контейнер в фоновом режиме (через run_docker.sh).

CONTAINER_NAME="scam-defender"
SCRIPT_DIR=$(dirname "$0")
RUN_SCRIPT="$SCRIPT_DIR/run_docker.sh"

echo "♻️  Начинаем перезапуск бота..."

# 1. Остановка
if docker ps -aq -f name=$CONTAINER_NAME | grep -q .; then
    echo "🛑 Остановка и удаление старого контейнера..."
    docker rm -f $CONTAINER_NAME
else
    echo "👻 Старый контейнер не найден."
fi

# 2. Запуск
echo "🚀 Запуск новой версии..."
# Перенаправляем ввод из /dev/null, чтобы скрипт run_docker.sh 
# подумал, что мы не в интерактивном терминале, и запустил бота в фоне.
bash "$RUN_SCRIPT" < /dev/null

echo "✅ Перезапуск завершен. Проверьте логи: docker logs -f $CONTAINER_NAME"

