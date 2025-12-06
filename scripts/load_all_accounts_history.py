import asyncio
import logging
import os
import sys
from datetime import datetime
from typing import Any

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telethon import TelegramClient, errors
from telethon.tl.types import MessageMediaDocument, MessageMediaPhoto

from src.core.config import config
from src.core.database import AsyncClickHouseClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def find_chat_entity(client, identifier):
    """Находит чат по ID, username или имени."""
    # Попытка 1: Если это число, попробуем как ID
    is_numeric = isinstance(identifier, int) or (
        isinstance(identifier, str)
        and (identifier.isdigit() or (identifier.startswith("-") and identifier[1:].isdigit()))
    )
    if is_numeric:
        try:
            entity = await client.get_entity(int(identifier))
            return entity
        except Exception:
            pass

    # Попытка 2: Поиск по username (без @)
    if isinstance(identifier, str) and not identifier.startswith("@"):
        identifier = f"@{identifier}"

    try:
        entity = await client.get_entity(identifier)
        return entity
    except Exception:
        pass

    # Попытка 3: Поиск по имени в диалогах
    async for dialog in client.iter_dialogs():
        if dialog.name == identifier or dialog.name == identifier.lstrip("@"):
            return dialog.entity
        if hasattr(dialog.entity, "username") and dialog.entity.username == identifier.lstrip("@"):
            return dialog.entity

    return None


def format_message(message, me_id: int) -> dict[str, Any]:
    """Форматирует сообщение для сохранения в БД."""
    # Валидация входных данных
    if not message or not hasattr(message, "id"):
        raise ValueError("Invalid message object")

    # Определяем отправителя (проверяем и message.out и from_id для точности)
    if message.out:
        sender = "agent"
    elif (
        hasattr(message, "from_id")
        and message.from_id
        and hasattr(message.from_id, "user_id")
        and message.from_id.user_id == me_id
    ):
        sender = "agent"
    else:
        sender = "user"

    # Обработка медиа с обработкой ошибок
    media_type = "text"
    media_file_id = ""
    try:
        if message.media:
            if isinstance(message.media, MessageMediaPhoto):
                media_type = "photo"
                if hasattr(message.media, "photo") and hasattr(message.media.photo, "id"):
                    media_file_id = str(message.media.photo.id)
            elif isinstance(message.media, MessageMediaDocument):
                media_type = "document"
                if hasattr(message.media, "document"):
                    doc = message.media.document
                    if hasattr(doc, "mime_type") and doc.mime_type:
                        if "image" in doc.mime_type:
                            media_type = "photo"
                        elif "video" in doc.mime_type:
                            media_type = "video"
                    if hasattr(doc, "id"):
                        media_file_id = str(doc.id)
            else:
                media_type = "other"
    except Exception as e:
        logger.warning(f"Ошибка при обработке медиа для сообщения {message.id}: {e}")
        media_type = "other"

    # Валидация timestamp
    timestamp = message.date if message.date else datetime.now()

    return {
        "sender": sender,
        "content": message.text or "",
        "timestamp": timestamp,
        "media_type": media_type,
        "media_file_id": media_file_id,
        "message_id": message.id,
    }


async def load_account_history(
    account_id: int,
    account_name: str,
    limit: int | None = None,
    batch_size: int = 100,
) -> dict[str, Any]:
    """Загружает историю общения для одного аккаунта."""
    client = TelegramClient("scam_defender_session", config.API_ID_TG, config.API_HASH_TG)
    db = AsyncClickHouseClient()

    stats = {
        "loaded": 0,
        "saved": 0,
        "skipped": 0,
        "errors": 0,
    }

    try:
        await client.connect()

        if not await client.is_user_authorized():
            logger.error(f"Не авторизован в Telegram для аккаунта {account_id}")
            return stats

        # Получаем информацию о себе
        me = await client.get_me()
        me_id = me.id

        # Находим чат
        logger.info(f"Поиск чата для аккаунта {account_id} ({account_name})...")
        entity = await find_chat_entity(client, account_id)

        if not entity:
            logger.warning(f"Чат для аккаунта {account_id} не найден")
            return stats

        chat_id = entity.id
        logger.info(f"Найден чат: {chat_id}")

        # Проверяем, есть ли уже история в БД
        existing_history = await db.get_chat_history(account_id, limit=1)
        if existing_history:
            logger.info(f"Для аккаунта {account_id} уже есть сообщения в БД")

        # Собираем сообщения с обработкой ошибок
        logger.info(f"Загрузка истории сообщений для аккаунта {account_id}...")
        messages_to_save = []
        count = 0
        retry_count = 0
        max_retries = 3

        try:
            async for message in client.iter_messages(entity, limit=limit):
                try:
                    # Обрабатываем FloodWaitError
                    msg_data = format_message(message, me_id)
                    messages_to_save.append(msg_data)
                    count += 1
                    stats["loaded"] += 1

                    if count % 100 == 0:
                        logger.info(f"Загружено сообщений: {count}")

                    # Batch-вставка при достижении batch_size
                    if len(messages_to_save) >= batch_size:
                        saved = await save_messages_batch(db, account_id, messages_to_save)
                        stats["saved"] += saved["saved"]
                        stats["skipped"] += saved["skipped"]
                        stats["errors"] += saved["errors"]
                        messages_to_save = []

                except errors.FloodWaitError as e:
                    logger.warning(f"FloodWait: ожидание {e.seconds} секунд...")
                    await asyncio.sleep(e.seconds)
                    retry_count += 1
                    if retry_count > max_retries:
                        logger.error(f"Превышено количество попыток для аккаунта {account_id}")
                        break
                except Exception as e:
                    logger.error(f"Ошибка при обработке сообщения: {e}")
                    stats["errors"] += 1
                    continue

        except errors.FloodWaitError as e:
            logger.warning(f"FloodWait при итерации сообщений: ожидание {e.seconds} секунд...")
            await asyncio.sleep(e.seconds)

        logger.info(f"Всего загружено сообщений для аккаунта {account_id}: {count}")

        # Сохраняем оставшиеся сообщения
        if messages_to_save:
            saved = await save_messages_batch(db, account_id, messages_to_save)
            stats["saved"] += saved["saved"]
            stats["skipped"] += saved["skipped"]
            stats["errors"] += saved["errors"]

        logger.info(
            f"Сохранено сообщений в БД для аккаунта {account_id}: "
            f"{stats['saved']} сохранено, {stats['skipped']} пропущено (дубликаты), "
            f"{stats['errors']} ошибок из {stats['loaded']} загружено"
        )
        return stats

    except Exception as e:
        logger.error(f"Ошибка при загрузке истории для аккаунта {account_id}: {e}")
        import traceback

        traceback.print_exc()
        return stats
    finally:
        await client.disconnect()


async def save_messages_batch(
    db: AsyncClickHouseClient,
    account_id: int,
    messages: list[dict[str, Any]],
) -> dict[str, int]:
    """Сохраняет batch сообщений с проверкой дубликатов."""
    stats = {"saved": 0, "skipped": 0, "errors": 0}

    if not messages:
        return stats

    # Фильтруем дубликаты
    messages_to_insert = []
    for msg in messages:
        try:
            # Проверяем существование сообщения
            exists = await db.check_message_exists(account_id, msg["message_id"])
            if exists:
                stats["skipped"] += 1
                continue

            # Валидация данных перед вставкой
            if not msg.get("timestamp"):
                msg["timestamp"] = datetime.now()

            # Подготавливаем данные для batch-вставки
            msg["account_id"] = account_id
            messages_to_insert.append(msg)

        except Exception as e:
            logger.error(f"Ошибка при проверке сообщения {msg.get('message_id')}: {e}")
            stats["errors"] += 1
            continue

    # Batch-вставка
    if messages_to_insert:
        try:
            saved_count = await db.insert_chat_history_batch(messages_to_insert)
            stats["saved"] = saved_count
        except Exception as e:
            logger.error(f"Ошибка при batch-вставке: {e}")
            stats["errors"] += len(messages_to_insert)
            # Fallback: вставляем по одному
            for msg in messages_to_insert:
                try:
                    result = await db.insert_chat_history(
                        account_id=account_id,
                        timestamp=msg["timestamp"],
                        sender=msg["sender"],
                        content=msg["content"],
                        media_type=msg["media_type"],
                        media_file_id=msg["media_file_id"],
                        message_id=msg["message_id"],
                    )
                    if result:
                        stats["saved"] += 1
                except Exception as e2:
                    logger.error(f"Ошибка при сохранении сообщения {msg.get('message_id')}: {e2}")
                    stats["errors"] += 1

    return stats


async def load_all_accounts_history(
    limit_per_account: int | None = None,
    batch_size: int = 100,
) -> dict[str, Any]:
    """Загружает историю общения для всех аккаунтов из списка."""
    db = AsyncClickHouseClient()

    total_stats = {
        "accounts_processed": 0,
        "accounts_success": 0,
        "accounts_failed": 0,
        "total_loaded": 0,
        "total_saved": 0,
        "total_skipped": 0,
        "total_errors": 0,
    }

    try:
        # Получаем список всех активных аккаунтов
        accounts = await db.list_accounts(status="active")

        if not accounts:
            logger.warning("Активные аккаунты не найдены")
            return total_stats

        logger.info(f"Найдено активных аккаунтов: {len(accounts)}")
        start_time = datetime.now()

        # Загружаем историю для каждого аккаунта
        for idx, account in enumerate(accounts, 1):
            account_id = account["id"]
            account_name = account["name"] or account["username"] or str(account_id)

            logger.info(f"\n{'=' * 60}")
            logger.info(f"[{idx}/{len(accounts)}] Обработка аккаунта: {account_name} (ID: {account_id})")
            logger.info(f"{'=' * 60}")

            try:
                result = await load_account_history(account_id, account_name, limit_per_account, batch_size)

                if result and result.get("loaded", 0) > 0:
                    total_stats["accounts_success"] += 1
                    total_stats["total_loaded"] += result.get("loaded", 0)
                    total_stats["total_saved"] += result.get("saved", 0)
                    total_stats["total_skipped"] += result.get("skipped", 0)
                    total_stats["total_errors"] += result.get("errors", 0)
                else:
                    total_stats["accounts_failed"] += 1

            except Exception as e:
                logger.error(f"Критическая ошибка при обработке аккаунта {account_id}: {e}")
                total_stats["accounts_failed"] += 1
                continue

            total_stats["accounts_processed"] += 1

            # Задержка между аккаунтами для избежания rate limiting
            if idx < len(accounts):
                await asyncio.sleep(2)

        elapsed_time = (datetime.now() - start_time).total_seconds()

        logger.info(f"\n{'=' * 60}")
        logger.info(f"Загрузка завершена за {elapsed_time:.1f} секунд:")
        logger.info(f"  Обработано аккаунтов: {total_stats['accounts_processed']}")
        logger.info(f"  Успешно: {total_stats['accounts_success']}")
        logger.info(f"  Ошибок: {total_stats['accounts_failed']}")
        logger.info(f"  Всего загружено сообщений: {total_stats['total_loaded']}")
        logger.info(f"  Сохранено: {total_stats['total_saved']}")
        logger.info(f"  Пропущено (дубликаты): {total_stats['total_skipped']}")
        logger.info(f"  Ошибок при сохранении: {total_stats['total_errors']}")
        logger.info(f"{'=' * 60}")

        return total_stats

    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        import traceback

        traceback.print_exc()
        return total_stats


async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Загрузка истории общения для всех аккаунтов")
    parser.add_argument("-l", "--limit", type=int, help="Максимальное количество сообщений на аккаунт")
    parser.add_argument("--account-id", type=int, help="Загрузить историю только для указанного аккаунта")
    parser.add_argument(
        "--batch-size", type=int, default=100, help="Размер batch для вставки сообщений (по умолчанию: 100)"
    )

    args = parser.parse_args()

    if args.account_id:
        # Загружаем историю для одного аккаунта
        db = AsyncClickHouseClient()
        account = await db.get_account(args.account_id)
        if not account:
            logger.error(f"Аккаунт {args.account_id} не найден")
            return

        account_name = account["name"] or account["username"] or str(args.account_id)
        result = await load_account_history(args.account_id, account_name, args.limit, args.batch_size)
        logger.info(f"Результат: {result}")
    else:
        # Загружаем историю для всех аккаунтов
        result = await load_all_accounts_history(args.limit, args.batch_size)
        logger.info(f"Итоговая статистика: {result}")


if __name__ == "__main__":
    asyncio.run(main())
