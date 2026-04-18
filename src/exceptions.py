"""
Модуль обработки исключений.
Централизованная обработка ошибок для бота.
"""

import functools
import traceback
from typing import Callable, Any, Optional, TypeVar
from aiogram.types import Message, CallbackQuery
from loguru import logger
from src.templates import Emoji

# Тип для асинхронных функций
AsyncHandler = TypeVar('AsyncHandler', bound=Callable[..., Any])


class BotException(Exception):
    """Базовое исключение для бота."""
    def __init__(self, message: str, show_alert: bool = False):
        self.message = message
        self.show_alert = show_alert
        super().__init__(message)


class ValidationError(BotException):
    """Исключение валидации данных."""
    pass


class DatabaseError(BotException):
    """Ошибка базы данных."""
    pass


class ExternalAPIError(BotException):
    """Ошибка внешнего API."""
    def __init__(self, message: str, service: str = "API", retry_after: Optional[float] = None):
        self.service = service
        self.retry_after = retry_after
        super().__init__(message)


class LLMError(ExternalAPIError):
    """Ошибка LLM сервиса."""
    def __init__(self, message: str, retry_after: Optional[float] = None):
        super().__init__(message, service="LLM", retry_after=retry_after)


class WhisperError(ExternalAPIError):
    """Ошибка Whisper сервиса."""
    pass


class RateLimitError(BotException):
    """Превышение лимита запросов."""
    def __init__(self, message: str, retry_after: float):
        self.retry_after = retry_after
        super().__init__(message)


def handle_errors(show_alert: bool = False):
    """
    Декоратор для обработки исключений в хендлерах.

    Args:
        show_alert: Показывать alert пользователю

    Usage:
        @router.message(...)
        @handle_errors()
        async def my_handler(message: Message):
            ...
    """
    def decorator(func: AsyncHandler) -> AsyncHandler:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except ValidationError as e:
                logger.warning(f"ValidationError в {func.__name__}: {e.message}")
                await send_error_response(args, f"{Emoji.WARNING} {e.message}", show_alert)
            except DatabaseError as e:
                logger.error(f"DatabaseError в {func.__name__}: {e.message}")
                await send_error_response(
                    args,
                    f"{Emoji.ERROR} Ошибка базы данных. Попробуйте позже.",
                    show_alert
                )
            except LLMError as e:
                logger.warning(f"LLMError в {func.__name__}: {e.message}")
                msg = f"{Emoji.ERROR} Ошибка анализа текста."
                if e.retry_after:
                    msg += f" Подождите {e.retry_after:.0f} сек."
                await send_error_response(args, msg, show_alert)
            except WhisperError as e:
                logger.error(f"WhisperError в {func.__name__}: {e.message}")
                await send_error_response(
                    args,
                    f"{Emoji.ERROR} Не удалось распознать голос. Попробуйте ещё раз.",
                    show_alert
                )
            except RateLimitError as e:
                logger.warning(f"RateLimitError в {func.__name__}: {e.message}")
                await send_error_response(
                    args,
                    f"{Emoji.CLOCK} {e.message}",
                    show_alert
                )
            except BotException as e:
                logger.warning(f"BotException в {func.__name__}: {e.message}")
                await send_error_response(args, f"{Emoji.ERROR} {e.message}", show_alert)
            except Exception as e:
                logger.error(
                    f"Неожиданная ошибка в {func.__name__}: {e}\n"
                    f"Traceback:\n{traceback.format_exc()}"
                )
                await send_error_response(
                    args,
                    f"{Emoji.ERROR} Произошла непредвиденная ошибка. Попробуйте позже.",
                    show_alert
                )
        return wrapper
    return decorator


async def send_error_response(args: tuple, message: str, show_alert: bool = False):
    """
    Отправить сообщение об ошибке пользователю.

    Args:
        args: Аргументы хендлера (первый должен быть Message или CallbackQuery)
        message: Текст сообщения
        show_alert: Показывать alert
    """
    if not args:
        return

    first_arg = args[0]

    if isinstance(first_arg, Message):
        await first_arg.answer(message)
    elif isinstance(first_arg, CallbackQuery):
        await first_arg.answer(message, show_alert=show_alert)


def log_errors(prefix: str = ""):
    """
    Декоратор для логирования ошибок без отправки ответа пользователю.
    Подходит для внутренних функций и сервисов.

    Args:
        prefix: Префикс для логирования

    Usage:
        @log_errors(prefix="TransactionService")
        async def process_transaction(...):
            ...
    """
    def decorator(func: AsyncHandler) -> AsyncHandler:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                func_name = f"{prefix}.{func.__name__}" if prefix else func.__name__
                logger.error(
                    f"Ошибка в {func_name}: {e}\n"
                    f"Traceback:\n{traceback.format_exc()}"
                )
                raise
        return wrapper
    return decorator


async def handle_telegram_error(error: Exception, context: str = "") -> str:
    """
    Обработать ошибку Telegram API и вернуть сообщение.

    Args:
        error: Исключение
        context: Контекст возникновения ошибки

    Returns:
        Сообщение для пользователя
    """
    from aiogram.exceptions import TelegramNetworkError, TelegramAPIError

    if isinstance(error, TelegramNetworkError):
        logger.error(f"Telegram network error ({context}): {error}")
        return f"{Emoji.ERROR} Ошибка соединения. Попробуйте позже."

    if isinstance(error, TelegramAPIError):
        logger.error(f"Telegram API error ({context}): {error}")

        if "bot was blocked" in str(error).lower():
            return ""  # Бот заблокирован, не отправляем сообщение

        if "message can't be edited" in str(error).lower():
            return ""  # Сообщение нельзя редактировать

        if "message is not modified" in str(error).lower():
            return ""  # Сообщение не изменилось

        return f"{Emoji.ERROR} Ошибка Telegram. Попробуйте позже."

    return f"{Emoji.ERROR} Произошла ошибка."


class ErrorHandler:
    """
    Класс для централизованной обработки ошибок.
    Может использоваться в сервисах и репозиториях.
    """

    @staticmethod
    def safe_execute(default: Any = None):
        """
        Декоратор для безопасного выполнения с возвратом значения по умолчанию.

        Args:
            default: Значение по умолчанию при ошибке
        """
        def decorator(func: AsyncHandler) -> AsyncHandler:
            @functools.wraps(func)
            async def wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    logger.error(f"safe_execute error in {func.__name__}: {e}")
                    return default
            return wrapper
        return decorator

    @staticmethod
    def map_to_bot_exception(error: Exception) -> BotException:
        """
        Преобразовать исключение в соответствующее исключение бота.

        Args:
            error: Исключение

        Returns:
            BotException или подкласс
        """
        from sqlalchemy.exc import SQLAlchemyError

        if isinstance(error, BotException):
            return error

        if isinstance(error, SQLAlchemyError):
            return DatabaseError("Ошибка базы данных")

        if isinstance(error, ValueError):
            return ValidationError(f"Некорректные данные: {str(error)}")

        return BotException(f"Произошла ошибка: {str(error)}")
