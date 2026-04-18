"""
Клиент для работы с локальной LLM через Ollama API.
Анализирует текст пользователя и извлекает данные о транзакциях.
Поддерживает Function Calling для вызова инструментов.
"""

import httpx
import json
import asyncio
from typing import Optional, List, Callable, Any
from loguru import logger
from config.settings import config


class OllamaClient:
    """Клиент для взаимодействия с Ollama API."""

    # Таймаут запроса (очень большой для первого запуска модели)
    TIMEOUT = 300

    # Максимальное количество попыток при ошибке
    MAX_RETRIES = 1

    def __init__(self):
        self.api_url = config.OLLAMA_URL
        self.model = config.OLLAMA_MODEL
        logger.info(f"OllamaClient инициализирован: {self.api_url}, модель: {self.model}")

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
        Ollama не поддерживает native tool calling, поэтому используем JSON-формат.
        """
        system_prompt = self._get_system_prompt(categories)
        user_prompt = f"Сообщение пользователя: \"{user_message}\""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": 0.1,
            }
        }

        return await self._send_request(payload, tool_handlers)

    def _get_system_prompt(self, categories: list[dict]) -> str:
        """Создаёт системный промпт для LLM с JSON-форматом."""

        category_list = "\n".join(
            f"  - ID {cat['id']}: {cat['name']} ({'доход' if cat['is_income'] else 'расход'})"
            for cat in categories
        )

        return f"""Ты — ассистент для учёта личных финансов. Твоя задача — анализировать сообщения пользователя и записывать транзакции.

ДОСТУПНЫЕ КАТЕГОРИИ:
{category_list}

ТВОИ ВОЗМОЖНОСТИ:
1. create_category - Создать новую категорию (если нужной нет в списке)
2. add_expense - Записать расход (требует category_id, amount, опционально comment)
3. add_income - Записать доход (требует category_id, amount, опционально comment)

ПРАВИЛА:
1. Если категория не найдена — создай её через create_category.
2. Для записи расхода используй add_expense, для дохода — add_income.
3. Извлекай сумму, категорию и комментарий из сообщения.
4. Вызывай инструменты последовательно.

ФОРМАТ ОТВЕТА:
Верни ТОЛЬКО JSON-массив с вызовами инструментов:
[
  {{"tool": "add_expense", "arguments": {{"category_id": 1, "amount": 500, "comment": "Обед"}}}}
]

Или для создания категории:
[
  {{"tool": "create_category", "arguments": {{"name": "Такси", "is_income": false}}}},
  {{"tool": "add_expense", "arguments": {{"category_id": 1, "amount": 350, "comment": "Поездка"}}}}
]"""

    async def _send_request(
        self,
        payload: dict,
        tool_handlers: dict[str, Callable],
    ) -> Optional[dict]:
        """Отправляет запрос к Ollama API с обработкой ошибок."""

        for attempt in range(self.MAX_RETRIES):
            try:
                logger.info(f"Ollama запрос (попытка {attempt + 1}/{self.MAX_RETRIES})")

                async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
                    response = await client.post(
                        f"{self.api_url}/api/chat",
                        json=payload,
                    )

                    logger.debug(f"Ollama ответ: статус {response.status_code}")

                    if response.status_code != 200:
                        logger.error(f"Ollama ошибка: {response.status_code} - {response.text[:200]}")
                        if attempt == self.MAX_RETRIES - 1:
                            return None
                        await asyncio.sleep(2)
                        continue

                    data = response.json()
                    content = data.get("message", {}).get("content", "")

                    logger.debug(f"Ollama контент: {content[:300]}")

                    # Парсим JSON из ответа
                    tool_calls = self._parse_tool_calls(content)

                    if tool_calls:
                        logger.info(f"Ollama: найдено {len(tool_calls)} вызовов инструментов")
                        results = []

                        for tool_call in tool_calls:
                            tool_name = tool_call.get("tool")
                            tool_args = tool_call.get("arguments", {})

                            logger.info(f"Ollama: Вызов инструмента '{tool_name}' с аргументами {tool_args}")

                            if tool_name in tool_handlers:
                                handler = tool_handlers[tool_name]
                                result = await handler(**tool_args)
                                results.append({
                                    "tool": tool_name,
                                    "result": result,
                                })
                                logger.info(f"Ollama: Инструмент '{tool_name}' выполнен: {result}")
                            else:
                                logger.warning(f"Ollama: Обработчик для '{tool_name}' не найден")

                        return {
                            "success": True,
                            "tool_results": results,
                        }
                    else:
                        logger.warning("Ollama: не найдено вызовов инструментов в ответе")
                        return None

            except httpx.TimeoutException:
                logger.error(f"Ollama: Таймаут запроса (попытка {attempt + 1})")
                if attempt == self.MAX_RETRIES - 1:
                    return None
                await asyncio.sleep(2)

            except httpx.RequestError as e:
                logger.error(f"Ollama: Ошибка запроса: {e}")
                logger.error("Убедитесь, что Ollama запущен: ollama serve")
                return None

            except json.JSONDecodeError as e:
                logger.error(f"Ollama: Ошибка парсинга JSON: {e}")
                return None

            except Exception as e:
                logger.error(f"Ollama: Неожиданная ошибка: {e}")
                return None

        return None

    def _parse_tool_calls(self, content: str) -> Optional[List[dict]]:
        """Парсит JSON из ответа и извлекает вызовы инструментов."""

        content = content.strip()

        # Пробуем найти JSON в ответе
        json_str = self._extract_json(content)

        if not json_str:
            return None

        try:
            parsed = json.loads(json_str)

            # Если это массив - возвращаем как есть
            if isinstance(parsed, list):
                return parsed

            # Если это объект - оборачиваем в массив
            if isinstance(parsed, dict):
                return [parsed]

            return None

        except json.JSONDecodeError:
            logger.warning(f"Ollama: не удалось распарсить JSON: {json_str[:200]}")
            return None

    def _extract_json(self, content: str) -> Optional[str]:
        """Извлекает JSON-строку из текста ответа."""

        content = content.strip()

        # Если весь ответ - JSON
        if content.startswith("[") or content.startswith("{"):
            return content

        # Ищем JSON в коде
        if "```json" in content:
            start = content.find("```json") + 7
            end = content.find("```", start)
            return content[start:end].strip()

        if "```" in content:
            start = content.find("```") + 3
            end = content.find("```", start)
            return content[start:end].strip()

        # Ищем первый [ или {
        start = max(content.find("["), content.find("{"))
        if start == -1:
            return None

        # Находим соответствующую закрывающую скобку
        bracket = content[start]
        close_bracket = "]" if bracket == "[" else "}"
        depth = 0

        for i in range(start, len(content)):
            if content[i] == bracket:
                depth += 1
            elif content[i] == close_bracket:
                depth -= 1
                if depth == 0:
                    return content[start:i+1]

        return None


# Singleton instance
_ollama_client: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    """Возвращает singleton-экземпляр Ollama клиента."""
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = OllamaClient()
    return _ollama_client
