import asyncio
import logging
import os
import sys

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def list_accounts():
    """Выводит список всех аккаунтов с именами и ролями."""
    db = AsyncClickHouseClient()

    try:
        accounts = await db.list_accounts()

        if not accounts:
            print("\nАккаунты не найдены.")
            return

        print("\n" + "=" * 100)
        print("СПИСОК АККАУНТОВ")
        print("=" * 100)
        print(f"{'ID':<15} | {'Имя':<20} | {'Username':<20} | {'Роль':<15} | {'Статус':<10} | {'Телефон':<15}")
        print("-" * 100)

        for acc in accounts:
            account_id = acc["id"]
            name = acc["name"] or "N/A"
            username = acc["username"] or "N/A"
            role_id = acc["role_id"] or "N/A"

            # Получаем информацию о роли
            role_info = await db.get_role(role_id)
            role_name = role_info["name"] if role_info else role_id

            status = acc["status"] or "N/A"
            phone = acc["phone"] or "N/A"

            print(f"{account_id:<15} | {name:<20} | {username:<20} | {role_name:<15} | {status:<10} | {phone:<15}")

        print("=" * 100)
        print(f"Всего аккаунтов: {len(accounts)}")

        # Статистика по ролям
        role_stats = {}
        for acc in accounts:
            role_id = acc["role_id"] or "unknown"
            role_stats[role_id] = role_stats.get(role_id, 0) + 1

        if role_stats:
            print("\nСтатистика по ролям:")
            for role_id, count in sorted(role_stats.items()):
                role_info = await db.get_role(role_id)
                role_name = role_info["name"] if role_info else role_id
                print(f"  {role_name}: {count}")

    except Exception as e:
        logger.error(f"Ошибка при получении списка аккаунтов: {e}")
        print(f"\nОШИБКА: {e}")


if __name__ == "__main__":
    asyncio.run(list_accounts())
