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

# Если запускаем из терминала вручную, то просто запускаем скрипт run_docker.sh
# Но чтобы он понял, что нам нужен ФОНОВЫЙ режим (Prod), 
# мы можем передать ему аргумент или изменить его логику.
# Сейчас run_docker.sh смотрит на [ -t 0 ] (есть ли tty).
# Перенаправление < /dev/null эмулирует отсутствие tty.

bash "$RUN_SCRIPT" < /dev/null

# Проверяем код возврата run_docker.sh (если тесты упали, он вернет 1)
if [ $? -ne 0 ]; then
    echo "❌ Ошибка: Скрипт запуска завершился с ошибкой."
    exit 1
fi

# Проверка запуска
sleep 2
if docker ps -q -f name=$CONTAINER_NAME | grep -q .; then
    echo "✅ Перезапуск завершен. Контейнер работает."
    echo "📜 Последние 5 строк логов:"
    docker logs --tail 5 $CONTAINER_NAME
    echo "👀 Полные логи: docker logs -f $CONTAINER_NAME"
else
    echo "❌ Ошибка: Контейнер не запустился!"
    docker logs --tail 10 $CONTAINER_NAME
fi


