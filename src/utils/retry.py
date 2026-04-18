"""
Утилиты для повторных попыток выполнения операций.
Поддержка exponential backoff и различных стратегий retry.
"""

import asyncio
import random
from typing import Callable, Any, Optional, TypeVar, Awaitable
from functools import wraps
from loguru import logger
from config.settings import config

T = TypeVar('T')


class RetryError(Exception):
    """Исключение при исчерпании попыток."""
    def __init__(self, message: str, last_exception: Optional[Exception] = None):
        self.message = message
        self.last_exception = last_exception
        super().__init__(message)


def retry(
    max_retries: int = None,
    delay: float = None,
    backoff: float = 2.0,
    max_delay: Optional[float] = None,
    jitter: bool = True,
    exceptions: tuple = (Exception,),
    logger_func: Callable = logger.warning,
):
    """
    Декоратор для повторных попыток выполнения асинхронных функций.

    Args:
        max_retries: Максимальное количество попыток (по умолчанию из config)
        delay: Начальная задержка в секундах (по умолчанию из config)
        backoff: Множитель задержки (exponential backoff)
        max_delay: Максимальная задержка между попытками
        jitter: Добавлять случайность к задержке
        exceptions: Кортеж исключений для обработки
        logger_func: Функция для логирования ошибок

    Usage:
        @retry(max_retries=3, delay=1.0, exceptions=(ConnectionError,))
        async def fetch_data():
            ...
    """
    max_retries = max_retries or config.MAX_RETRIES
    delay = delay or config.RETRY_DELAY

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            _delay = delay
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_retries:
                        logger_func(
                            f"Исчерпаны попытки выполнения {func.__name__}: {e}"
                        )
                        raise RetryError(
                            f"Failed after {max_retries + 1} attempts",
                            last_exception=e
                        )

                    logger_func(
                        f"Попытка {attempt + 1}/{max_retries + 1} не удалась: {e}. "
                        f"Следующая попытка через {_delay:.1f} сек"
                    )

                    await asyncio.sleep(_delay)

                    # Exponential backoff
                    _delay *= backoff

                    # Ограничение максимальной задержки
                    if max_delay:
                        _delay = min(_delay, max_delay)

                    # Добавление случайности (jitter)
                    if jitter:
                        _delay += random.uniform(0, _delay * 0.1)

            # Должно быть достигнуто в except блоке
            raise RetryError("Unexpected retry loop exit", last_exception=last_exception)

        return wrapper
    return decorator


async def retry_async(
    func: Callable[..., Awaitable[T]],
    *args,
    max_retries: int = None,
    delay: float = None,
    backoff: float = 2.0,
    max_delay: Optional[float] = None,
    jitter: bool = True,
    exceptions: tuple = (Exception,),
    **kwargs
) -> T:
    """
    Функция для повторных попыток выполнения асинхронной операции.

    Args:
        func: Асинхронная функция для выполнения
        *args: Позиционные аргументы для функции
        max_retries: Максимальное количество попыток
        delay: Начальная задержка в секундах
        backoff: Множитель задержки
        max_delay: Максимальная задержка
        jitter: Добавлять случайность к задержке
        exceptions: Кортеж исключений для обработки
        **kwargs: Именованные аргументы для функции

    Returns:
        Результат выполнения функции

    Raises:
        RetryError: При исчерпании попыток

    Usage:
        result = await retry_async(
            fetch_data,
            url,
            max_retries=3,
            exceptions=(ConnectionError, TimeoutError)
        )
    """
    max_retries = max_retries or config.MAX_RETRIES
    delay = delay or config.RETRY_DELAY
    _delay = delay
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except exceptions as e:
            last_exception = e

            if attempt == max_retries:
                logger.warning(
                    f"Исчерпаны попытки выполнения: {e}"
                )
                raise RetryError(
                    f"Failed after {max_retries + 1} attempts",
                    last_exception=e
                )

            logger.warning(
                f"Попытка {attempt + 1}/{max_retries + 1} не удалась: {e}. "
                f"Следующая попытка через {_delay:.1f} сек"
            )

            await asyncio.sleep(_delay)

            # Exponential backoff
            _delay *= backoff

            # Ограничение максимальной задержки
            if max_delay:
                _delay = min(_delay, max_delay)

            # Добавление случайности (jitter)
            if jitter:
                _delay += random.uniform(0, _delay * 0.1)

    raise RetryError("Unexpected retry loop exit", last_exception=last_exception)


def retry_on_exception(
    exception_type: type[Exception],
    message: str = "",
    max_retries: int = None,
    delay: float = None,
):
    """
    Декоратор для повторных попыток при конкретном исключении.

    Args:
        exception_type: Тип исключения для обработки
        message: Сообщение для логирования
        max_retries: Максимальное количество попыток
        delay: Задержка между попытками

    Usage:
        @retry_on_exception(ConnectionError, "Connection failed", max_retries=3)
        async def connect():
            ...
    """
    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            return await retry_async(
                func,
                *args,
                max_retries=max_retries,
                delay=delay,
                exceptions=(exception_type,),
                **kwargs
            )
        return wrapper
    return decorator


class RetryConfig:
    """Конфигурация для повторных попыток."""

    def __init__(
        self,
        max_retries: int = None,
        delay: float = None,
        backoff: float = 2.0,
        max_delay: Optional[float] = 60.0,
        jitter: bool = True,
    ):
        self.max_retries = max_retries or config.MAX_RETRIES
        self.delay = delay or config.RETRY_DELAY
        self.backoff = backoff
        self.max_delay = max_delay
        self.jitter = jitter

    def create_retry_decorator(self, exceptions: tuple = (Exception,)):
        """
        Создать декоратор retry с данной конфигурацией.

        Args:
            exceptions: Кортеж исключений для обработки

        Returns:
            Декоратор retry
        """
        return retry(
            max_retries=self.max_retries,
            delay=self.delay,
            backoff=self.backoff,
            max_delay=self.max_delay,
            jitter=self.jitter,
            exceptions=exceptions,
        )


# Предустановленные конфигурации для типичных сценариев

# Для HTTP запросов (агрессивный retry)
http_retry_config = RetryConfig(
    max_retries=5,
    delay=0.5,
    backoff=2.0,
    max_delay=30.0,
)

# Для баз данных (консервативный retry)
db_retry_config = RetryConfig(
    max_retries=3,
    delay=1.0,
    backoff=2.0,
    max_delay=10.0,
)

# Для внешних API (умеренный retry)
api_retry_config = RetryConfig(
    max_retries=4,
    delay=1.0,
    backoff=2.0,
    max_delay=60.0,
)


async def with_retry(
    operation: str,
    func: Callable[..., Awaitable[T]],
    *args,
    config: RetryConfig = None,
    exceptions: tuple = None,
    **kwargs
) -> T:
    """
    Выполнить операцию с повторными попытками.

    Args:
        operation: Название операции для логирования
        func: Асинхронная функция для выполнения
        *args: Позиционные аргументы
        config: Конфигурация retry
        exceptions: Исключения для обработки (по умолчанию все)
        **kwargs: Именованные аргументы

    Returns:
        Результат выполнения функции

    Usage:
        result = await with_retry(
            "fetch LLM response",
            llm_client.request,
            payload,
            config=api_retry_config,
            exceptions=(httpx.RequestError,)
        )
    """
    config = config or api_retry_config
    exceptions = exceptions or (Exception,)

    _delay = config.delay
    last_exception = None

    for attempt in range(config.max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except exceptions as e:
            last_exception = e

            if attempt == config.max_retries:
                logger.error(
                    f"Не удалось выполнить '{operation}' после {config.max_retries + 1} попыток: {e}"
                )
                raise RetryError(
                    f"Operation '{operation}' failed after {config.max_retries + 1} attempts",
                    last_exception=e
                )

            logger.warning(
                f"Попытка '{operation}' #{attempt + 1} не удалась: {e}. "
                f"Повтор через {_delay:.1f} сек"
            )

            await asyncio.sleep(_delay)

            # Exponential backoff
            _delay *= config.backoff

            # Ограничение максимальной задержки
            if config.max_delay:
                _delay = min(_delay, config.max_delay)

            # Добавление случайности (jitter)
            if config.jitter:
                _delay += random.uniform(0, _delay * 0.1)

    raise RetryError("Unexpected retry loop exit", last_exception=last_exception)
