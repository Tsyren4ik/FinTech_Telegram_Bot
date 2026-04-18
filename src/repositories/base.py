"""Базовый класс репозитория с основными CRUD операциями."""

from typing import TypeVar, Generic, List, Optional, Any, Dict
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from src.models import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Базовый класс репозитория с основными CRUD операциями."""

    def __init__(self, model: type[ModelType], session: AsyncSession):
        self.model = model
        self.session = session

    async def get_by_id(self, id: int) -> Optional[ModelType]:
        """Получить запись по ID."""
        result = await self.session.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalar_one_or_none()

    async def get_all(self) -> List[ModelType]:
        """Получить все записи."""
        result = await self.session.execute(select(self.model))
        return list(result.scalars().all())

    async def create(self, data: Dict[str, Any]) -> ModelType:
        """Создать новую запись."""
        instance = self.model(**data)
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def update(self, id: int, data: Dict[str, Any]) -> Optional[ModelType]:
        """Обновить запись по ID."""
        await self.session.execute(
            update(self.model)
            .where(self.model.id == id)
            .values(**data)
        )
        return await self.get_by_id(id)

    async def delete(self, id: int) -> bool:
        """Удалить запись по ID."""
        result = await self.session.execute(
            delete(self.model).where(self.model.id == id)
        )
        return result.rowcount > 0

    async def delete_all(self) -> int:
        """Удалить все записи."""
        result = await self.session.execute(delete(self.model))
        await self.session.commit()
        return result.rowcount
