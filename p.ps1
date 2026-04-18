# Script to create llm_tools.py

$basePath = "c:/projects/Telegramm bot"

# Create directory
New-Item -ItemType Directory -Force -Path "$basePath/src/services" | Out-Null

# Create llm_tools.py
$content = @'
"""
Инструменты для LLM (Function Calling).
Предоставляет функции для вызова из LLM.
"""

from typing import Optional, List
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.repositories.category_repository import CategoryRepository
from src.repositories.transaction_repository import TransactionRepository


class LLMTools:
    """Инструменты для вызова из LLM."""

    def __init__(self, session: AsyncSession, user_id: int):
        self.session = session
        self.user_id = user_id
        self.category_repo = CategoryRepository(session)
        self.transaction_repo = TransactionRepository(session)

    async def create_category(
        self,
        name: str,
        is_income: bool = False
    ) -> dict:
        """
        Создать новую категорию.

        Args:
            name: Название категории.
            is_income: True для дохода, False для расхода.

        Returns:
            dict: {"success": bool, "category_id": int|None, "message": str}
        """
        try:
            exists = await self.category_repo.exists_by_name(self.user_id, name)
            if exists:
                logger.warning(f"LLM Tools: Категория '{name}' уже существует")
                return {
                    "success": False,
                    "category_id": None,
                    "message": f"Категория '{name}' уже существует"
                }

            category = await self.category_repo.create_category(
                user_id=self.user_id,
                name=name,
                is_income=is_income
            )
            logger.info(f"LLM Tools: Создана категория '{name}' (ID={category.id})")
            return {
                "success": True,
                "category_id": category.id,
                "message": f"Категория '{name}' успешно создана"
            }

        except Exception as e:
            logger.error(f"LLM Tools: Ошибка создания категории: {e}")
            return {
                "success": False,
                "category_id": None,
                "message": f"Ошибка: {str(e)}"
            }

    async def add_expense(
        self,
        category_id: int,
        amount: float,
        comment: Optional[str] = None
    ) -> dict:
        """
        Добавить расход.
        """
        try:
            category = await self.category_repo.get_by_id(category_id)
            if not category or category.user_id != self.user_id:
                return {
                    "success": False,
                    "transaction_id": None,
                    "message": "Категория не найдена"
                }

            if category.is_income:
                return {
                    "success": False,
                    "transaction_id": None,
                    "message": f"Категория '{category.name}' предназначена для доходов"
                }

            transaction = await self.transaction_repo.create_transaction(
                user_id=self.user_id,
                category_id=category_id,
                amount=amount,
                transaction_type="expense",
                comment=comment
            )
            logger.info(f"LLM Tools: Добавлен расход {amount} в категорию '{category.name}'")
            return {
                "success": True,
                "transaction_id": transaction.id,
                "message": f"Расход {amount} записан в категорию '{category.name}'"
            }

        except Exception as e:
            logger.error(f"LLM Tools: Ошибка добавления расхода: {e}")
            return {
                "success": False,
                "transaction_id": None,
                "message": f"Ошибка: {str(e)}"
            }

    async def add_income(
        self,
        category_id: int,
        amount: float,
        comment: Optional[str] = None
    ) -> dict:
        """
        Добавить доход.
        """
        try:
            category = await self.category_repo.get_by_id(category_id)
            if not category or category.user_id != self.user_id:
                return {
                    "success": False,
                    "transaction_id": None,
                    "message": "Категория не найдена"
                }

            if not category.is_income:
                return {
                    "success": False,
                    "transaction_id": None,
                    "message": f"Категория '{category.name}' предназначена для расходов"
                }

            transaction = await self.transaction_repo.create_transaction(
                user_id=self.user_id,
                category_id=category_id,
                amount=amount,
                transaction_type="income",
                comment=comment
            )
            logger.info(f"LLM Tools: Добавлен доход {amount} в категорию '{category.name}'")
            return {
                "success": True,
                "transaction_id": transaction.id,
                "message": f"Доход {amount} записан в категорию '{category.name}'"
            }

        except Exception as e:
            logger.error(f"LLM Tools: Ошибка добавления дохода: {e}")
            return {
                "success": False,
                "transaction_id": None,
                "message": f"Ошибка: {str(e)}"
            }

    async def get_categories(self) -> List[dict]:
        """
        Получить список категорий пользователя.
        """
        try:
            categories = await self.category_repo.get_by_user_id(self.user_id)
            result = [
                {
                    "id": cat.id,
                    "name": cat.name,
                    "is_income": bool(cat.is_income)
                }
                for cat in categories
            ]
            logger.info(f"LLM Tools: Получено {len(result)} категорий")
            return result

        except Exception as e:
            logger.error(f"LLM Tools: Ошибка получения категорий: {e}")
            return []


def get_tools_schema() -> List[dict]:
    """
    Возвращает схему инструментов для передачи в LLM.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "create_category",
                "description": "Создать новую категорию для учёта расходов или доходов",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Название категории"
                        },
                        "is_income": {
                            "type": "boolean",
                            "description": "True для доходов, False для расходов"
                        }
                    },
                    "required": ["name", "is_income"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "add_expense",
                "description": "Добавить запись о расходе",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category_id": {"type": "integer", "description": "ID категории"},
                        "amount": {"type": "number", "description": "Сумма расхода"},
                        "comment": {"type": "string", "description": "Комментарий"}
                    },
                    "required": ["category_id", "amount"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "add_income",
                "description": "Добавить запись о доходе",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category_id": {"type": "integer", "description": "ID категории"},
                        "amount": {"type": "number", "description": "Сумма дохода"},
                        "comment": {"type": "string", "description": "Комментарий"}
                    },
                    "required": ["category_id", "amount"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "get_categories",
                "description": "Получить список всех категорий",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        }
    ]
'@

Set-Content -Path "$basePath/src/services/llm_tools.py" -Value $content -Encoding UTF8

# Output file info
$file = Get-Item "$basePath/src/services/llm_tools.py"
Write-Host "Path: $($file.FullName)"
Write-Host "Size: $($file.Length) bytes"
