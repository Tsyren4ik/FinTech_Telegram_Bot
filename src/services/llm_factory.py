"""
Фабрика LLM клиентов.
Предоставляет единый интерфейс для работы с различными LLM провайдерами.
"""

from typing import Optional, Protocol, List, Callable, Any
from loguru import logger
from config.settings import config


class LLMProvider(Protocol):
    """Интерфейс LLM провайдера."""

    async def analyze_with_tools(
        self,
        user_message: str,
        categories: list[dict],
        tools: List[dict],
        tool_handlers: dict[str, Callable],
        user_id: Optional[int] = None,
    ) -> Optional[dict]:
        """
        Анализирует сообщение с использованием Function Calling.

        Args:
            user_message: Текст сообщения от пользователя.
            categories: Список категорий пользователя.
            tools: Схема инструментов для LLM.
            tool_handlers: Словарь обработчиков инструментов.
            user_id: ID пользователя для rate limiting.

        Returns:
            Словарь с результатом выполнения или None при ошибке.
        """
        ...


class LLMFactory:
    """
    Фабрика для создания LLM клиентов.

    Поддерживаемые провайдеры:
    - GigaChat (Сбер, Россия) - приоритетный
    - Ollama (локальный)
    - Google Generative AI
    - Hugging Face Inference API
    - OpenRouter
    """

    # Кэш для singleton экземпляров
    _instances: dict[str, Any] = {}

    @classmethod
    def get_client(cls) -> Any:
        """
        Получить LLM клиент на основе конфигурации.

        Returns:
            Экземпляр LLM клиента
        """
        # Приоритет: GigaChat > Ollama > Google > HuggingFace > OpenRouter
        if config.GIGACHAT_CLIENT_ID and config.GIGACHAT_CLIENT_SECRET:
            logger.info("Используем GigaChat как основной LLM")
            return cls._get_gigachat()

        if config.OLLAMA_URL:
            logger.info("Используем Ollama как основной LLM")
            return cls._get_ollama()

        if config.GOOGLE_API_KEY:
            logger.info("Используем Google AI как основной LLM")
            return cls._get_google()

        if config.HUGGINGFACE_TOKEN:
            logger.info("Используем Hugging Face как основной LLM")
            return cls._get_huggingface()

        if config.OPENROUTER_API_KEY:
            logger.info("Используем OpenRouter как основной LLM")
            return cls._get_openrouter()

        raise ValueError(
            "Не настроен ни один LLM провайдер. "
            "Укажите GIGACHAT_CLIENT_ID/SECRET, OLLAMA_URL, "
            "GOOGLE_API_KEY, HUGGINGFACE_TOKEN или OPENROUTER_API_KEY"
        )

    @classmethod
    def _get_gigachat(cls) -> Any:
        """Получить клиент GigaChat."""
        from src.services.gigachat_client import get_gigachat_client
        return get_gigachat_client()

    @classmethod
    def _get_ollama(cls) -> Any:
        """Получить клиент Ollama."""
        from src.services.ollama_client import get_ollama_client
        return get_ollama_client()

    @classmethod
    def _get_google(cls) -> Any:
        """Получить клиент Google AI."""
        from src.services.google_client import get_google_client
        return get_google_client()

    @classmethod
    def _get_huggingface(cls) -> Any:
        """Получить клиент Hugging Face."""
        from src.services.huggingface_client import get_hf_client
        return get_hf_client()

    @classmethod
    def _get_openrouter(cls) -> Any:
        """Получить клиент OpenRouter."""
        from src.services.llm_client import get_llm_client
        return get_llm_client()

    @classmethod
    def get_available_providers(cls) -> list[str]:
        """
        Получить список доступных LLM провайдеров.

        Returns:
            Список названий провайдеров
        """
        providers = []

        if config.GIGACHAT_CLIENT_ID and config.GIGACHAT_CLIENT_SECRET:
            providers.append("GigaChat")
        if config.OLLAMA_URL:
            providers.append("Ollama")
        if config.GOOGLE_API_KEY:
            providers.append("Google AI")
        if config.HUGGINGFACE_TOKEN:
            providers.append("Hugging Face")
        if config.OPENROUTER_API_KEY:
            providers.append("OpenRouter")

        return providers


def get_llm_factory():
    """Получить фабрику LLM клиентов."""
    return LLMFactory()
