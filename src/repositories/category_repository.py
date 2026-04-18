"""Репозиторий для работы с категориями."""

from typing import List, Optional
from sqlalchemy import select, exists, and_
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Category
from src.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    """Репозиторий для работы с категориями."""

    def __init__(self, session: AsyncSession):
        super().__init__(Category, session)

    async def get_by_user_id(self, user_id: int) -> List[Category]:
        """Получить все категории пользователя."""
        result = await self.session.execute(
            select(Category).where(Category.user_id == user_id)
        )
        return list(result.scalars().all())

    async def get_by_name(self, user_id: int, name: str) -> Optional[Category]:
        """Получить категорию по имени."""
        result = await self.session.execute(
            select(Category).where(
                and_(
                    Category.user_id == user_id,
                    Category.name == name
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_expenses(self, user_id: int) -> List[Category]:
        """Получить категории расходов."""
        result = await self.session.execute(
            select(Category).where(
                and_(
                    Category.user_id == user_id,
                    Category.is_income == 0
                )
            )
        )
        return list(result.scalars().all())

    async def get_incomes(self, user_id: int) -> List[Category]:
        """Получить категории доходов."""
        result = await self.session.execute(
            select(Category).where(
                and_(
                    Category.user_id == user_id,
                    Category.is_income == 1
                )
            )
        )
        return list(result.scalars().all())

    async def exists(self, user_id: int, name: str) -> bool:
        """Проверить существование категории."""
        query = select(exists().where(
            and_(
                Category.user_id == user_id,
                Category.name == name
            )
        ))
        result = await self.session.execute(query)
        return result.scalar()

    async def create_category(
        self,
        user_id: int,
        name: str,
        is_income: bool = False
    ) -> Category:
        """Создать новую категорию."""
        return await self.create({
            "user_id": user_id,
            "name": name,
            "is_income": 1 if is_income else 0
        })

    async def update_name(
        self,
        category_id: int,
        user_id: int,
        new_name: str
    ) -> Optional[Category]:
        """Обновить название категории."""
        category = await self.get_by_id(category_id)
        if category and category.user_id == user_id:
            category.name = new_name
            await self.session.commit()
            await self.session.refresh(category)
            return category
        return None

    async def delete_by_id(self, category_id: int, user_id: int) -> bool:
        """Удалить категорию по ID."""
        category = await self.get_by_id(category_id)
        if category and category.user_id == user_id:
            await self.session.delete(category)
            await self.session.commit()
            return True
        return False

    async def exists_by_name(self, user_id: int, name: str) -> bool:
        """Проверить существование категории по названию (без учёта регистра)."""
        from sqlalchemy import func
        query = select(exists().where(
            and_(
                Category.user_id == user_id,
                func.lower(Category.name) == func.lower(name)
            )
        ))
        result = await self.session.execute(query)
        return result.scalar()
