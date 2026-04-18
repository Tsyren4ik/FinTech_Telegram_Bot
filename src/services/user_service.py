"""Сервис для работы с пользователями."""

from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from loguru import logger

from src.models import User
from src.repositories.user_repository import UserRepository


class UserService:
    """Сервис для управления пользователями."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = UserRepository(session)

    async def get_or_create_by_telegram_id(
        self,
        telegram_id: int,
        username: Optional[str] = None
    ) -> User:
        """
        Получить пользователя или создать нового.

        Args:
            telegram_id: Telegram ID пользователя
            username: Имя пользователя (опционально)

        Returns:
            Объект пользователя
        """
        user = await self.repo.get_by_telegram_id(str(telegram_id))

        if not user:
            logger.info(f"Создание нового пользователя: telegram_id={telegram_id}")
            user = await self.repo.create({
                "telegram_id": str(telegram_id),
                "username": username,
            })
            logger.info(f"Пользователь создан: id={user.id}, telegram_id={user.telegram_id}")
        else:
            # Обновляем username если изменился
            if username and user.username != username:
                await self.repo.update_username(str(telegram_id), username)
                logger.debug(f"Username обновлён для пользователя {user.id}")

        return user

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        """
        Получить пользователя по Telegram ID.

        Args:
            telegram_id: Telegram ID пользователя

        Returns:
            Объект пользователя или None
        """
        return await self.repo.get_by_telegram_id(str(telegram_id))


def get_user_service(session: AsyncSession) -> UserService:
    """Фабричный метод для создания сервиса пользователей."""
    return UserService(session)
