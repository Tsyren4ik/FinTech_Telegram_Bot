import asyncio
import logging
import sys
import traceback
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from aiogram.exceptions import TelegramNetworkError, TelegramAPIError
from loguru import logger

from config import config
from src.database import create_db_and_tables, AsyncSessionLocal
from src.handlers import start_router, help_router, categories_router, voice_router, text_router, stats_router, menu_router
from src.exceptions import log_errors

# Создаём директорию для логов
log_path = Path(config.LOGS_PATH)
log_path.parent.mkdir(parents=True, exist_ok=True)

# Настройка loguru
logger.remove()  # Удаляем стандартный обработчик
logger.add(
    str(log_path),
    level="DEBUG" if config.get_environment() == "development" else "INFO",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{line} | {message}",
    rotation="10 MB",
    retention="7 days",
    compression="zip",
    encoding="utf-8",
    backtrace=True,
    diagnose=True,
)
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | <cyan>{name}:{line}</cyan> | {message}",
    backtrace=True,
    diagnose=True,
)

# Стандартный logging для aiogram
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(str(log_path), encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logging.getLogger("aiogram").setLevel(logging.WARNING)


async def on_startup(dp):
    """Bot startup handler."""
    logger.info("Bot starting...")
    await create_db_and_tables()
    logger.info("Database ready")


async def on_shutdown():
    """Bot shutdown handler."""
    logger.info("Bot stopping...")


async def db_session_middleware(handler, event, data):
    """Middleware для передачи сессии во все хендлеры."""
    async with AsyncSessionLocal() as session:
        data['session'] = session
        try:
            result = await handler(event, data)
            await session.commit()
            return result
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@log_errors(prefix="main")
async def process_update(dp, bot):
    """Обработчик обновлений с обработкой ошибок."""
    try:
        await dp.start_polling(bot)
    except (TelegramNetworkError, TelegramAPIError) as e:
        logger.error(f"Telegram API error during polling: {e}")
        await asyncio.sleep(5)
        raise
    except Exception as e:
        logger.error(f"Unexpected error during polling: {e}")
        raise


async def main():
    """Main function."""
    try:
        bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))

        # Устанавливаем команды бота
        await bot.set_my_commands([
            BotCommand(command="start", description="Запустить бота"),
            BotCommand(command="help", description="Справка"),
            BotCommand(command="stats", description="Статистика"),
            BotCommand(command="categories", description="Категории")
        ])
        me = await bot.get_me()
        logger.info(f"Bot @{me.username} authorized")

        dp = Dispatcher(storage=MemoryStorage())
        
        # Порядок роутеров важен! Menu router должен быть перед text router
        dp.include_router(start_router)
        dp.include_router(help_router)
        dp.include_router(menu_router)  # Обработчик кнопок меню
        dp.include_router(categories_router)
        dp.include_router(voice_router)
        dp.include_router(text_router)  # Текстовые сообщения (после меню)
        dp.include_router(stats_router)
        dp.shutdown.register(on_shutdown)

        # Регистрируем middleware
        dp.message.middleware(db_session_middleware)
        dp.callback_query.middleware(db_session_middleware)
        dp.edited_message.middleware(db_session_middleware)

        # Инициализируем middleware и БД
        await on_startup(dp)
        
        logger.info("Starting polling...")
        await dp.start_polling(bot)

    except (TelegramNetworkError, TelegramAPIError) as e:
        logger.error(f"Telegram API error: {e}")
        logger.info("Attempting to restart in 5 seconds...")
        await asyncio.sleep(5)
        raise
    except Exception as e:
        logger.error(f"Critical error: {e}")
        logger.error(f"Traceback:\n{traceback.format_exc()}")
        raise
    finally:
        await on_shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.critical(f"Fatal error: {e}")
        logger.critical(f"Traceback:\n{traceback.format_exc()}")
        sys.exit(1)
