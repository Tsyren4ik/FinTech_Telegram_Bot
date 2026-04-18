"""
Сервис ограничения частоты запросов (Rate Limiting).
Защищает от злоупотреблений и превышения лимитов API.
"""

import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Optional
from loguru import logger
from config.settings import config


@dataclass
class RateLimitInfo:
    """Информация о rate limit для пользователя."""
    requests: list[float] = field(default_factory=list)
    blocked_until: float = 0.0


class RateLimiter:
    """
    Rate limiter для ограничения частоты запросов.

    Использует скользящее окно для подсчёта запросов.
    """

    def __init__(
        self,
        max_requests: int = None,
        window_seconds: int = 60,
        enabled: bool = None
    ):
        """
        Инициализация rate limiter.

        Args:
            max_requests: Максимальное количество запросов в окно
            window_seconds: Размер окна в секундах
            enabled: Включён ли rate limiting
        """
        self.max_requests = max_requests or config.LLM_RATE_LIMIT
        self.window_seconds = window_seconds
        self.enabled = enabled if enabled is not None else config.ENABLE_RATE_LIMIT

        # Хранилище запросов по пользователям
        self._requests: Dict[int, list[float]] = defaultdict(list)

        logger.info(
            f"RateLimiter инициализирован: {self.max_requests} запросов/"
            f"{self.window_seconds} сек, включён={self.enabled}"
        )

    def _cleanup_old_requests(self, user_id: int) -> None:
        """Удалить устаревшие запросы из окна."""
        current_time = time.time()
        cutoff_time = current_time - self.window_seconds

        self._requests[user_id] = [
            req_time for req_time in self._requests[user_id]
            if req_time > cutoff_time
        ]

    def is_rate_limited(self, user_id: int) -> bool:
        """
        Проверить, превышен ли лимит запросов для пользователя.

        Args:
            user_id: ID пользователя

        Returns:
            True если лимит превышен
        """
        if not self.enabled:
            return False

        self._cleanup_old_requests(user_id)
        return len(self._requests[user_id]) >= self.max_requests

    def record_request(self, user_id: int) -> bool:
        """
        Записать запрос и проверить лимит.

        Args:
            user_id: ID пользователя

        Returns:
            True если запрос разрешён, False если превышен лимит
        """
        if not self.enabled:
            return True

        self._cleanup_old_requests(user_id)

        if len(self._requests[user_id]) >= self.max_requests:
            logger.warning(
                f"Rate limit превышен для пользователя {user_id}: "
                f"{len(self._requests[user_id])} запросов за {self.window_seconds} сек"
            )
            return False

        self._requests[user_id].append(time.time())
        return True

    def get_remaining_requests(self, user_id: int) -> int:
        """
        Получить оставшееся количество запросов.

        Args:
            user_id: ID пользователя

        Returns:
            Количество доступных запросов
        """
        self._cleanup_old_requests(user_id)
        return max(0, self.max_requests - len(self._requests[user_id]))

    def get_reset_time(self, user_id: int) -> float:
        """
        Получить время до сброса лимита.

        Args:
            user_id: ID пользователя

        Returns:
            Время в секундах до доступности следующего запроса
        """
        if not self._requests[user_id]:
            return 0.0

        oldest_request = min(self._requests[user_id])
        reset_time = oldest_request + self.window_seconds - time.time()
        return max(0.0, reset_time)

    def reset_user(self, user_id: int) -> None:
        """
        Сбросить счётчик запросов для пользователя.

        Args:
            user_id: ID пользователя
        """
        self._requests[user_id] = []
        logger.debug(f"Rate limit сброшен для пользователя {user_id}")

    def get_stats(self, user_id: int) -> dict:
        """
        Получить статистику rate limit для пользователя.

        Args:
            user_id: ID пользователя

        Returns:
            Словарь со статистикой
        """
        self._cleanup_old_requests(user_id)
        return {
            "user_id": user_id,
            "requests_made": len(self._requests[user_id]),
            "requests_limit": self.max_requests,
            "requests_remaining": self.get_remaining_requests(user_id),
            "window_seconds": self.window_seconds,
            "reset_in_seconds": round(self.get_reset_time(user_id), 1),
            "is_limited": self.is_rate_limited(user_id),
        }


class RateLimitExceeded(Exception):
    """Исключение при превышении rate limit."""

    def __init__(self, user_id: int, retry_after: float):
        self.user_id = user_id
        self.retry_after = retry_after
        super().__init__(
            f"Rate limit превышен для пользователя {user_id}. "
            f"Повторите через {retry_after:.1f} сек"
        )


# Singleton instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Получить singleton-экземпляр rate limiter."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def check_rate_limit(user_id: int) -> tuple[bool, Optional[str]]:
    """
    Проверить rate limit для пользователя.

    Args:
        user_id: ID пользователя

    Returns:
        Tuple[bool, Optional[str]]: (разрешено, сообщение об ошибке)
    """
    limiter = get_rate_limiter()

    if limiter.is_rate_limited(user_id):
        retry_after = limiter.get_reset_time(user_id)
        return False, (
            f"⏳ Слишком много запросов. "
            f"Пожалуйста, подождите {retry_after:.0f} сек."
        )

    return True, None


def record_request(user_id: int) -> bool:
    """
    Записать запрос пользователя.

    Args:
        user_id: ID пользователя

    Returns:
        True если запрос записан, False если превышен лимит
    """
    limiter = get_rate_limiter()
    return limiter.record_request(user_id)
