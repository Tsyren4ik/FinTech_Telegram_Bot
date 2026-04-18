from pathlib import Path
from dotenv import load_dotenv
import os
import sys
from loguru import logger

load_dotenv(override=True)


class ConfigError(Exception):
    """Ошибка конфигурации."""
    pass


class Config:
    """Конфигурация проекта."""

    BASE_DIR = Path(__file__).resolve().parent.parent

    # Telegram Bot
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")

    # OpenRouter API (платный, закомментирован в .env)
    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "")
    OPENROUTER_URL: str = "https://openrouter.ai/api/v1/chat/completions"
    OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "")

    # Local LLM - Ollama (бесплатный, локально)
    OLLAMA_URL: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

    # Google Generative AI (бесплатный, облачный - не работает в РФ)
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    GOOGLE_MODEL: str = os.getenv("GOOGLE_MODEL", "gemini-2.0-flash-lite")

    # Hugging Face Inference API (бесплатный, работает в РФ)
    HUGGINGFACE_TOKEN: str = os.getenv("HUGGINGFACE_TOKEN", "")
    HUGGINGFACE_MODEL: str = os.getenv("HUGGINGFACE_MODEL", "mistralai/Mistral-7B-Instruct-v0.3")

    # GigaChat API (Сбер, Россия) - БЕСПЛАТНЫЙ СТАРТОВЫЙ ПАКЕТ ✅
    GIGACHAT_CLIENT_ID: str = os.getenv("GIGACHAT_CLIENT_ID", "")
    GIGACHAT_CLIENT_SECRET: str = os.getenv("GIGACHAT_CLIENT_SECRET", "")
    GIGACHAT_MODEL: str = os.getenv("GIGACHAT_MODEL", "GigaChat")

    # Database
    DATABASE_PATH: Path = BASE_DIR / "data" / "budget_bot.db"

    # Logs
    LOGS_PATH: Path = BASE_DIR / "logs" / "bot.log"

    # Whisper
    WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "turbo")

    # Rate limiting
    LLM_RATE_LIMIT: int = int(os.getenv("LLM_RATE_LIMIT", "10"))  # запросов в минуту
    ENABLE_RATE_LIMIT: bool = os.getenv("ENABLE_RATE_LIMIT", "true").lower() == "true"

    # Retry settings
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    RETRY_DELAY: int = int(os.getenv("RETRY_DELAY", "2"))  # секунд

    def validate(self) -> list[str]:
        """
        Валидация конфигурации.

        Returns:
            Список ошибок конфигурации
        """
        errors = []

        # Проверка BOT_TOKEN
        if not self.BOT_TOKEN:
            errors.append("BOT_TOKEN не указан в .env файле")
        elif ":" not in self.BOT_TOKEN or not self.BOT_TOKEN.split(":")[0].isdigit():
            errors.append("BOT_TOKEN имеет некорректный формат")

        # Проверка LLM (Ollama, Google AI, Hugging Face, GigaChat, или OpenRouter)
        has_llm = bool(
            self.GIGACHAT_CLIENT_ID and self.GIGACHAT_CLIENT_SECRET or
            self.HUGGINGFACE_TOKEN or
            self.GOOGLE_API_KEY or
            self.OLLAMA_URL or
            self.OPENROUTER_API_KEY
        )
        if not has_llm:
            errors.append("Не указан GIGACHAT_CLIENT_ID/SECRET, HUGGINGFACE_TOKEN, GOOGLE_API_KEY, OLLAMA_URL или OPENROUTER_API_KEY")

        # Проверка GIGACHAT (если используется)
        if self.GIGACHAT_CLIENT_ID and not self.GIGACHAT_CLIENT_SECRET:
            errors.append("GIGACHAT_CLIENT_SECRET не указан")
        if self.GIGACHAT_CLIENT_SECRET and not self.GIGACHAT_CLIENT_ID:
            errors.append("GIGACHAT_CLIENT_ID не указан")

        # Проверка HUGGINGFACE_TOKEN (если используется)
        if self.HUGGINGFACE_TOKEN and not self.HUGGINGFACE_TOKEN.startswith("hf_"):
            errors.append("HUGGINGFACE_TOKEN должен начинаться с 'hf_'")

        # Проверка OPENROUTER_API_KEY (если используется)
        if self.OPENROUTER_API_KEY and len(self.OPENROUTER_API_KEY) < 10:
            errors.append("OPENROUTER_API_KEY слишком короткий")

        # Проверка DATABASE_PATH
        db_dir = self.DATABASE_PATH.parent
        if not db_dir.exists():
            try:
                db_dir.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                errors.append(f"Не удалось создать директорию БД: {e}")

        # Проверка LOGS_PATH
        log_dir = self.LOGS_PATH.parent
        if not log_dir.exists():
            try:
                log_dir.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                errors.append(f"Не удалось создать директорию логов: {e}")

        # Проверка WHISPER_MODEL
        if self.WHISPER_MODEL not in ("tiny", "base", "small", "medium", "large", "turbo"):
            errors.append(f"Неподдерживаемая модель Whisper: {self.WHISPER_MODEL}")

        return errors

    def validate_strict(self):
        """
        Строгая валидация с выбрасыванием исключения.

        Raises:
            ConfigError: При ошибках конфигурации
        """
        errors = self.validate()
        if errors:
            error_msg = "Ошибки конфигурации:\n" + "\n".join(f"  - {e}" for e in errors)
            raise ConfigError(error_msg)

    def is_production(self) -> bool:
        """Проверка, запущен ли бот в production-режиме."""
        return os.getenv("ENVIRONMENT", "development").lower() == "production"

    def get_environment(self) -> str:
        """Получить текущее окружение."""
        return os.getenv("ENVIRONMENT", "development")


config = Config()

# Валидация при загрузке модуля (для быстрого обнаружения проблем)
try:
    config.validate_strict()
    logger.info("Конфигурация проверена успешно")
except ConfigError as e:
    logger.error(str(e))
    logger.error("Запустите бота с корректным .env файлом")
    sys.exit(1)
