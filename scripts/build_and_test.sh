#!/bin/bash

# Скрипт для проверки кода, прогона тестов и сборки Docker-образа.
# Если тесты падают, сборка не выполняется.

IMAGE_NAME="scam-defender"
ENV_FILE="/home/agruzdov/.envs/.env"

# Проверка наличия .env файла (нужен для тестов)
if [ ! -f "$ENV_FILE" ]; then
    echo "❌ Ошибка: Файл переменных окружения $ENV_FILE не найден!"
    exit 1
fi

echo "🔍 1. Запуск линтера (ruff)..."
uv run ruff check .
if [ $? -ne 0 ]; then
    echo "❌ Линтер нашел ошибки. Исправьте их перед сборкой."
    exit 1
fi
echo "✅ Линтер прошел успешно."

echo "🧪 2. Запуск тестов (pytest)..."
# Запускаем тесты, используя локальный .env файл
# Важно: тесты, требующие реальных кредов, будут использовать этот файл.
# Чтобы uv видел переменные, мы можем загрузить их или положиться на python-dotenv внутри тестов.
# Наш config.py уже умеет грузить .env по абсолютному пути, так что это должно работать.

PYTHONPATH=. uv run pytest
if [ $? -ne 0 ]; then
    echo "❌ Тесты упали. Сборка отменена."
    exit 1
fi
echo "✅ Все тесты прошли успешно."

echo "🐳 3. Сборка Docker-образа..."
docker build -t $IMAGE_NAME:latest .

if [ $? -eq 0 ]; then
    echo "✅ Образ $IMAGE_NAME:latest успешно собран!"
else
    echo "❌ Ошибка при сборке Docker-образа."
    exit 1
fi


