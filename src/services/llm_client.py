"""
Клиент для работы с OpenRouter API.
Анализирует текст пользователя и извлекает данные о транзакциях.
Поддерживает Function Calling для вызова инструментов.
"""

import httpx
import json
import asyncio
from typing import Optional, List, Callable, Any
from loguru import logger
from config.settings import config
from src.services.rate_limiter import get_rate_limiter, RateLimitExceeded


class LLMClient:
    """Клиент для взаимодействия с OpenRouter API."""

    # Модель по умолчанию (читается из конфига при каждом запросе)
    # MODEL = config.OPENROUTER_MODEL  # НЕ используем константу

    # Таймаут запроса в секундах
    TIMEOUT = 30

    # Максимальное количество попыток при ошибке
    MAX_RETRIES = 3

    def __init__(self):
        self.api_key = config.OPENROUTER_API_KEY
        self.api_url = config.OPENROUTER_URL
        self.model = config.OPENROUTER_MODEL  # Читаем из конфига при инициализации
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/telegram-budget-bot",
            "X-Title": "Telegram Budget Bot",
        }

    async def analyze_transaction(
        self,
        user_message: str,
        categories: list[dict],
        user_id: Optional[int] = None,
    ) -> Optional[dict]:
        """
        Анализирует сообщение пользователя и извлекает данные о транзакции.

        Args:
            user_message: Текст сообщения от пользователя.
            categories: Список категорий пользователя.
            user_id: ID пользователя для rate limiting.

        Returns:
            Словарь с данными транзакции или None при ошибке.
        """
        # Проверка rate limit
        if user_id is not None:
            limiter = get_rate_limiter()
            if not limiter.record_request(user_id):
                retry_after = limiter.get_reset_time(user_id)
                logger.warning(f"LLM: Rate limit превышен для пользователя {user_id}")
                raise RateLimitExceeded(user_id, retry_after)

        system_prompt = self._get_system_prompt(categories)
        user_prompt = self._get_user_prompt(user_message, categories)

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 500,
        }

        return await self._send_request(payload)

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
            tool_handlers: Словарь обработчиков инструментов {name: async_func}.
            user_id: ID пользователя для rate limiting.

        Returns:
            Словарь с результатом выполнения или None при ошибке.
        """
        # Проверка rate limit
        if user_id is not None:
            limiter = get_rate_limiter()
            if not limiter.record_request(user_id):
                retry_after = limiter.get_reset_time(user_id)
                logger.warning(f"LLM: Rate limit превышен для пользователя {user_id}")
                raise RateLimitExceeded(user_id, retry_after)

        system_prompt = self._get_system_prompt_for_tools(categories)
        user_prompt = f"Сообщение пользователя: \"{user_message}\""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "temperature": 0.1,
            "max_tokens": 1000,
        }

        return await self._send_request_with_tools(payload, tool_handlers)

    def _get_system_prompt(self, categories: list[dict]) -> str:
        """Создаёт системный промпт для LLM."""

        category_list = "\n".join(
            f"  - ID {cat['id']}: {cat['name']} ({'доход' if cat['is_income'] else 'расход'})"
            for cat in categories
        )

        return f"""Ты — ассистент для учёта личных финансов. Твоя задача — анализировать сообщения пользователя и извлекать структурированные данные о транзакциях (расходах или доходах).

ДОСТУПНЫЕ КАТЕГОРИИ:
{category_list}

ПРАВИЛА:
1. Определи тип операции: "expense" (расход) или "income" (доход).
2. Найди сумму транзакции. Сумма может быть указана в различных форматах:
   - Число с валютой: "1000₽", "1000 руб", "1000 рублей", "$50", "50 долларов", "50 евро", "€50"
   - С предлогом "на": "купил на 1000 рублей", "потратил на 500₽"
   - С сокращениями: "10 тыс", "10 тыс руб", "10 тысяч рублей", "1 млн", "100к"
   - Число прописью: "сто рублей", "пятьсот рублей", "тысяча рублей"
   - Примеры: "10 тыс рублей" = 10000, "5к" = 5000, "100к" = 100000, "1 млн" = 1000000
3. Выбери подходящую категорию из списка выше по ID.
4. Если категория не найдена — укажи null в category_id.
5. Извлеки комментарий (если есть), иначе null.
6. Если в сообщении несколько транзакций — выбери первую/основную.
7. Если не удалось определить сумму или тип операции — верни null.

ФОРМАТ ОТВЕТА:
Верни ТОЛЬКО JSON-объект без дополнительного текста:
{{
    "category_id": <int или null>,
    "category_name": "<название категории или null>",
    "amount": <float или null>,
    "transaction_type": "expense" | "income" | null,
    "comment": "<строка или null>"
}}"""

    def _get_system_prompt_for_tools(self, categories: list[dict]) -> str:
        """Создаёт системный промпт для LLM с поддержкой Function Calling."""

        category_list = "\n".join(
            f"  - ID {cat['id']}: {cat['name']} ({'доход' if cat['is_income'] else 'расход'})"
            for cat in categories
        )

        # Создаём список с примерами семантического сопоставления
        category_mapping_hint = ""
        if categories:
            category_mapping_hint = """
ПРИМЕРЫ СЕМАНТИЧЕСКОГО СОВПАДЕНИЯ КАТЕГОРИЙ:
- "хлеб", "молоко", "продукты", "еда", "купил еду", "булка", "батон", "продуктовый" → используй категорию "еда" (или "продукты")
- "бензин", "топливо", "заправка", "ГСМ", "АИ95", "заправил" → используй категорию "бензин" (или "транспорт", "авто")
- "такси", "метро", "билет", "общественный транспорт", "каршеринг" → используй категорию "транспорт"
- "кино", "театр", "ресторан", "развлечения", "досуг", "кафе" → используй соответствующую категорию

ВАЖНО: Если точное название категории не совпадает, но смысл похож — используй существующую категорию!"""

        return f"""Ты — ассистент для учёта личных финансов с поддержкой Function Calling.

ДОСТУПНЫЕ КАТЕГОРИИ:
{category_list}
{category_mapping_hint}

ТВОИ ИНСТРУМЕНТЫ:
- create_category: Создать новую категорию (если нужной категории нет в списке)
- add_expense: Записать расход (требует category_id, amount, опционально comment)
- add_income: Записать доход (требует category_id, amount, опционально comment)
- get_categories: Получить список категорий

ПРАВИЛА:
1. Используй инструменты для выполнения действий.
2. Если категории не существует — сначала создай её через create_category.
3. Для записи расхода используй add_expense, для дохода — add_income.
4. Извлекай сумму, категорию и комментарий из сообщения пользователя.
5. Вызывай инструменты последовательно, если нужно несколько действий.
6. ВАЖНО: Сумма может быть указана в форматах:
   - "1000 рублей", "на 1000 рублей", "1000₽", "1000 руб", "$50", "50 евро"
   - "10 тыс", "10 тыс руб", "10 тысяч рублей", "1 млн", "100к"
   - Примеры: "10 тыс рублей" = 10000, "5к" = 5000, "100к" = 100000, "1 млн" = 1000000
7. ВАЖНО: Сопоставляй слова из сообщения с существующими категориями по смыслу, а не только по точному совпадению.
8. НЕ создавай новую категорию, если есть подходящая существующая по смыслу!
9. Сначала вызови add_expense/add_income для записи транзакции.

Отвечай, используя вызовы инструментов в формате JSON."""

    def _get_user_prompt(self, user_message: str, categories: list[dict]) -> str:
        """Создаёт пользовательский промпт."""
        return f"""Проанализируй сообщение и извлеки данные о транзакции:

Сообщение пользователя: "{user_message}"

Напоминание — доступные категории:
{json.dumps(categories, ensure_ascii=False, indent=2)}

Верни результат в формате JSON."""

    async def _send_request(self, payload: dict) -> Optional[dict]:
        """Отправляет запрос к OpenRouter API с обработкой ошибок."""

        for attempt in range(self.MAX_RETRIES):
            try:
                logger.info(f"LLM запрос (попытка {attempt + 1}/{self.MAX_RETRIES})")

                async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
                    response = await client.post(
                        self.api_url,
                        headers=self.headers,
                        json=payload,
                    )

                    logger.debug(f"LLM ответ: статус {response.status_code}")

                    if response.status_code == 429:
                        logger.warning("LLM: Превышен лимит запросов (429). Повторная попытка...")
                        await self._wait_retry(attempt)
                        continue

                    if response.status_code >= 500:
                        logger.warning(f"LLM: Ошибка сервера ({response.status_code}). Повторная попытка...")
                        await self._wait_retry(attempt)
                        continue

                    response.raise_for_status()
                    data = response.json()

                    logger.debug(f"LLM полный ответ: {json.dumps(data, ensure_ascii=False)[:500]}")

                    return self._parse_response(data)

            except httpx.TimeoutException:
                logger.error(f"LLM: Таймаут запроса (попытка {attempt + 1})")
                if attempt == self.MAX_RETRIES - 1:
                    return None
                await self._wait_retry(attempt)

            except httpx.RequestError as e:
                logger.error(f"LLM: Ошибка запроса: {e}")
                return None

            except json.JSONDecodeError as e:
                logger.error(f"LLM: Ошибка парсинга JSON: {e}")
                return None

            except Exception as e:
                logger.error(f"LLM: Неожиданная ошибка: {e}")
                return None

        return None

    async def _send_request_with_tools(
        self,
        payload: dict,
        tool_handlers: dict[str, Callable],
    ) -> Optional[dict]:
        """
        Отправляет запрос к OpenRouter API с поддержкой Function Calling.

        Args:
            payload: Данные запроса.
            tool_handlers: Словарь обработчиков инструментов.

        Returns:
            Результат выполнения инструментов или None при ошибке.
        """
        messages = payload.get("messages", [])

        for attempt in range(self.MAX_RETRIES):
            try:
                logger.info(f"LLM запрос с инструментами (попытка {attempt + 1}/{self.MAX_RETRIES})")

                payload["messages"] = messages

                async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
                    response = await client.post(
                        self.api_url,
                        headers=self.headers,
                        json=payload,
                    )

                    logger.debug(f"LLM ответ: статус {response.status_code}")

                    if response.status_code == 429:
                        logger.warning("LLM: Превышен лимит запросов (429). Повторная попытка...")
                        await self._wait_retry(attempt)
                        continue

                    if response.status_code >= 500:
                        logger.warning(f"LLM: Ошибка сервера ({response.status_code}). Повторная попытка...")
                        await self._wait_retry(attempt)
                        continue

                    response.raise_for_status()
                    data = response.json()

                    logger.debug(f"LLM полный ответ: {json.dumps(data, ensure_ascii=False)[:500]}")

                    # Проверяем наличие tool_calls
                    tool_calls = self._extract_tool_calls(data)

                    if tool_calls:
                        logger.info(f"LLM вернул {len(tool_calls)} вызовов инструментов")
                        results = []

                        for tool_call in tool_calls:
                            tool_name = tool_call.get("name")
                            tool_args = tool_call.get("arguments", {})

                            logger.info(f"LLM: Вызов инструмента '{tool_name}' с аргументами {tool_args}")

                            if tool_name in tool_handlers:
                                handler = tool_handlers[tool_name]
                                result = await handler(**tool_args)
                                results.append({
                                    "tool": tool_name,
                                    "result": result,
                                })
                                logger.info(f"LLM: Инструмент '{tool_name}' выполнен: {result}")
                            else:
                                logger.warning(f"LLM: Обработчик для инструмента '{tool_name}' не найден")

                        return {
                            "success": True,
                            "tool_results": results,
                        }
                    else:
                        # Если tool_calls нет, пробуем распарсить обычный ответ
                        return self._parse_response(data)

            except httpx.TimeoutException:
                logger.error(f"LLM: Таймаут запроса (попытка {attempt + 1})")
                if attempt == self.MAX_RETRIES - 1:
                    return None
                await self._wait_retry(attempt)

            except httpx.RequestError as e:
                logger.error(f"LLM: Ошибка запроса: {e}")
                return None

            except json.JSONDecodeError as e:
                logger.error(f"LLM: Ошибка парсинга JSON: {e}")
                return None

            except Exception as e:
                logger.error(f"LLM: Неожиданная ошибка: {e}")
                return None

        return None

    def _extract_tool_calls(self, data: dict) -> Optional[List[dict]]:
        """
        Извлекает вызовы инструментов из ответа LLM.

        Поддерживает форматы:
        1. OpenAI-style: message.tool_calls
        2. JSON в content с полем "tool" или "function"
        """
        message = data.get("choices", [{}])[0].get("message", {})

        # Проверяем tool_calls (OpenAI-style)
        tool_calls = message.get("tool_calls")
        if tool_calls:
            return [
                {
                    "name": tc.get("function", {}).get("name"),
                    "arguments": json.loads(tc.get("function", {}).get("arguments", "{}")),
                }
                for tc in tool_calls
            ]

        # Проверяем content на наличие JSON с вызовом инструмента
        content = message.get("content", "")
        if content:
            # Пробуем извлечь JSON
            json_str = self._extract_json(content)
            if json_str:
                try:
                    parsed = json.loads(json_str)
                    # Проверяем формат с полем "tool" или "function"
                    if isinstance(parsed, dict):
                        if "tool" in parsed or "function" in parsed:
                            tool_name = parsed.get("tool") or parsed.get("function")
                            return [{
                                "name": tool_name,
                                "arguments": parsed.get("arguments") or parsed.get("parameters") or {},
                            }]
                        # Проверяем формат с прямым указанием метода
                        if "name" in parsed and "arguments" in parsed:
                            return [{
                                "name": parsed.get("name"),
                                "arguments": parsed.get("arguments") or {},
                            }]
                except json.JSONDecodeError:
                    pass

        return None

    def _parse_response(self, data: dict) -> Optional[dict]:
        """Парсит ответ от LLM и возвращает структурированные данные."""

        try:
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

            if not content:
                logger.warning("LLM: Пустой ответ от API")
                return None

            json_str = self._extract_json(content)

            if not json_str:
                logger.warning(f"LLM: Не удалось найти JSON в ответе: {content[:200]}")
                return None

            result = json.loads(json_str)

            parsed = {
                "category_id": result.get("category_id"),
                "category_name": result.get("category_name"),
                "amount": float(result["amount"]) if result.get("amount") else None,
                "transaction_type": result.get("transaction_type"),
                "comment": result.get("comment"),
            }

            if parsed["amount"] is None or parsed["transaction_type"] is None:
                logger.warning(f"LLM: Недостаточно данных в ответе: {parsed}")
                return None

            logger.info(f"LLM: Успешный парсинг: {parsed}")
            return parsed

        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"LLM: Ошибка при парсинге ответа: {e}")
            return None

    def _extract_json(self, content: str) -> Optional[str]:
        """Извлекает JSON-строку из текста ответа."""

        content = content.strip()

        if content.startswith("{") and content.endswith("}"):
            return content

        if "```json" in content:
            start = content.find("```json") + 7
            end = content.find("```", start)
            return content[start:end].strip()

        if "```" in content:
            start = content.find("```") + 3
            end = content.find("```", start)
            return content[start:end].strip()

        start = content.find("{")
        end = content.rfind("}") + 1

        if start != -1 and end > start:
            return content[start:end]

        return None

    async def _wait_retry(self, attempt: int):
        """Ожидание перед повторной попыткой (exponential backoff)."""
        import asyncio
        wait_time = 2 ** attempt
        await asyncio.sleep(wait_time)


# Singleton instance
_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Возвращает singleton-экземпляр LLM клиента."""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client