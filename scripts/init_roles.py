import asyncio
import logging
import os
import sys

# Add project root to python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.database import AsyncClickHouseClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def init_roles():
    """Инициализирует предустановленные категории и роли."""
    db = AsyncClickHouseClient()

    try:
        # Инициализация категорий
        categories = [
            {
                "id": "family",
                "name": "Семья",
                "description": "Члены семьи (дочь, жена, мама и т.д.)",
                "icon": "👨‍👩‍👧‍👦",
                "sort_order": 1,
            },
            {
                "id": "scam",
                "name": "Мошенники",
                "description": "Мошенники и скамеры",
                "icon": "⚠️",
                "sort_order": 2,
            },
            {
                "id": "work",
                "name": "Работа",
                "description": "Коллеги и рабочие контакты",
                "icon": "💼",
                "sort_order": 3,
            },
            {
                "id": "other",
                "name": "Прочее",
                "description": "Другие контакты",
                "icon": "👤",
                "sort_order": 4,
            },
        ]

        logger.info("Инициализация категорий ролей...")
        for cat in categories:
            try:
                # Проверяем существование
                existing = await db.get_role_category(cat["id"])
                if existing:
                    logger.info(f"Категория '{cat['id']}' уже существует, пропускаем")
                    continue

                # Вставляем новую категорию (передаем данные как параметры)
                def _insert_cat(cat_id, cat_name, cat_desc, cat_icon, cat_order):
                    client = db._get_client()
                    client.insert(
                        "role_categories",
                        [[cat_id, cat_name, cat_desc, cat_icon, cat_order]],
                        column_names=["id", "name", "description", "icon", "sort_order"],
                    )

                await asyncio.to_thread(
                    _insert_cat,
                    cat["id"],
                    cat["name"],
                    cat["description"],
                    cat["icon"],
                    cat["sort_order"],
                )
                logger.info(f"Создана категория: {cat['name']} ({cat['id']})")
            except Exception as e:
                logger.error(f"Ошибка при создании категории {cat['id']}: {e}")

        # Инициализация ролей
        roles = [
            {
                "id": "scammer",
                "name": "Скамер",
                "description": "Мошенник или скамер",
                "category_id": "scam",
                "default_persona": "default",
                "response_delay_multiplier": 1.0,
            },
            {
                "id": "daughter",
                "name": "Дочь",
                "description": "Дочь",
                "category_id": "family",
                "default_persona": "default",
                "response_delay_multiplier": 2.0,
            },
            {
                "id": "wife",
                "name": "Жена",
                "description": "Жена",
                "category_id": "family",
                "default_persona": "default",
                "response_delay_multiplier": 2.0,
            },
            {
                "id": "mother",
                "name": "Мама",
                "description": "Мама",
                "category_id": "family",
                "default_persona": "default",
                "response_delay_multiplier": 2.0,
            },
            {
                "id": "friend",
                "name": "Друг",
                "description": "Друг",
                "category_id": "other",
                "default_persona": "default",
                "response_delay_multiplier": 1.5,
            },
            {
                "id": "colleague",
                "name": "Коллега",
                "description": "Коллега по работе",
                "category_id": "work",
                "default_persona": "default",
                "response_delay_multiplier": 1.5,
            },
            {
                "id": "user",
                "name": "Пользователь",
                "description": "Обычный пользователь",
                "category_id": "other",
                "default_persona": "default",
                "response_delay_multiplier": 1.0,
            },
        ]

        logger.info("Инициализация ролей...")
        for role in roles:
            try:
                # Проверяем существование
                existing = await db.get_role(role["id"])
                if existing:
                    logger.info(f"Роль '{role['id']}' уже существует, пропускаем")
                    continue

                # Вставляем новую роль (передаем данные как параметры)
                def _insert_role(
                    role_id, role_name, role_desc, role_cat, role_persona, role_mult
                ):
                    client = db._get_client()
                    client.insert(
                        "roles",
                        [[role_id, role_name, role_desc, role_cat, role_persona, role_mult]],
                        column_names=[
                            "id",
                            "name",
                            "description",
                            "category_id",
                            "default_persona",
                            "response_delay_multiplier",
                        ],
                    )

                await asyncio.to_thread(
                    _insert_role,
                    role["id"],
                    role["name"],
                    role["description"],
                    role["category_id"],
                    role["default_persona"],
                    role["response_delay_multiplier"],
                )
                logger.info(f"Создана роль: {role['name']} ({role['id']})")
            except Exception as e:
                logger.error(f"Ошибка при создании роли {role['id']}: {e}")

        logger.info("Инициализация ролей завершена успешно")

    except Exception as e:
        logger.error(f"Критическая ошибка при инициализации ролей: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(init_roles())
