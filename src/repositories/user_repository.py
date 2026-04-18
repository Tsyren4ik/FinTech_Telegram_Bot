"""Репозиторий для работы с пользователями."""

from typing import Optional
from sqlalchemy import select, exists
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import User
from src.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Репозиторий для работы с пользователями."""

    def __init__(self, session: AsyncSession):
        super().__init__(User, session)

    async def get_by_telegram_id(self, telegram_id: str) -> Optional[User]:
        """Получить пользователя по Telegram ID."""
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_or_create(self, telegram_id: str, username: Optional[str] = None) -> User:
        """Получить пользователя или создать нового."""
        user = await self.get_by_telegram_id(telegram_id)
        if user:
            return user
        return await self.create({
            "telegram_id": telegram_id,
            "username": username
        })

    async def exists(self, telegram_id: str) -> bool:
        """Проверить существование пользователя."""
        query = select(exists().where(User.telegram_id == telegram_id))
        result = await self.session.execute(query)
        return result.scalar()

    async def update_username(self, telegram_id: str, username: str) -> Optional[User]:
        """Обновить имя пользователя."""
        user = await self.get_by_telegram_id(telegram_id)
        if user:
            user.username = username
            await self.session.flush()
            await self.session.refresh(user)
        return user
