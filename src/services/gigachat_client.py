"""
Клиент для работы с GigaChat API (Сбер, Россия).
Бесплатный стартовый пакет, работает в РФ без VPN.
Анализирует текст и извлекает данные о транзакциях.
"""

import httpx
import json
import asyncio
from typing import Optional, List, Callable
from loguru import logger
from config.settings import config


class GigaChatClient:
    """Клиент для взаимодействия с GigaChat API."""

    TIMEOUT = 60
    MAX_RETRIES = 2
    AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    API_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"

    def __init__(self):
        self.model = config.GIGACHAT_MODEL
        self._access_token: Optional[str] = None
        self._token_expires: int = 0
        logger.info(f"GigaChatClient: {self.model}")

    async def _get_access_token(self) -> Optional[str]:
        """Получить access token (кэшируется)."""
        import time
        
        # Проверяем кэш
        if self._access_token and time.time() < self._token_expires:
            logger.debug("GigaChat: используем кэшированный токен")
            return self._access_token
        
        try:
            logger.info("GigaChat: получаем новый токен")
            
            # Формируем Basic Auth заголовок
            # Client Secret от Сбера = base64(client_id:actual_secret)
            # Это готовый Authorization key для Basic Auth
            auth_key = config.GIGACHAT_CLIENT_SECRET
            
            headers = {
                "Authorization": f"Basic {auth_key}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "RqUID": "00000000-0000-0000-0000-000000000000",
            }
            
            payload = {
                "scope": "GIGACHAT_API_PERS",
            }
            
            # Отключаем проверку SSL для локального тестирования
            async with httpx.AsyncClient(timeout=self.TIMEOUT, verify=False) as client:
                response = await client.post(
                    self.AUTH_URL,
                    headers=headers,
                    data=payload,
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self._access_token = data.get("access_token")
                    expires_in = data.get("expires_in", 3600)
                    self._token_expires = time.time() + expires_in - 60  # Обновляем за 1 минуту до истечения
                    logger.info(f"GigaChat: токен получен (истекает через {expires_in} сек)")
                    return self._access_token
                else:
                    logger.error(f"GigaChat: ошибка авторизации: {response.status_code} - {response.text[:200]}")
                    return None
                    
        except Exception as e:
            logger.error(f"GigaChat: ошибка получения токена: {e}")
            return None

    async def analyze_with_tools(
        self,
        user_message: str,
        categories: list[dict],
        tools: List[dict],
        tool_handlers: dict[str, Callable],
        user_id: Optional[int] = None,
    ) -> Optional[dict]:
        """Анализирует сообщение и вызывает инструменты."""
        
        token = await self._get_access_token()
        if not token:
            logger.error("GigaChat: нет access токена")
            return None
        
        system_prompt = self._get_system_prompt(categories)
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Сообщение: {user_message}"}
            ],
            "temperature": 0.1,
            "max_tokens": 1000,
        }
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        
        for attempt in range(self.MAX_RETRIES):
            try:
                logger.info(f"GigaChat запрос (попытка {attempt + 1}/{self.MAX_RETRIES})")
                
                async with httpx.AsyncClient(timeout=self.TIMEOUT, verify=False) as client:
                    response = await client.post(
                        self.API_URL,
                        headers=headers,
                        json=payload,
                    )
                    
                    logger.debug(f"GigaChat ответ: статус {response.status_code}")
                    
                    if response.status_code != 200:
                        logger.error(f"GigaChat ошибка: {response.status_code} - {response.text[:300]}")
                        if attempt == self.MAX_RETRIES - 1:
                            return None
                        # Обновляем токен и пробуем снова
                        self._access_token = None
                        await asyncio.sleep(2)
                        continue
                    
                    data = response.json()
                    content = self._extract_content(data)
                    
                    logger.info(f"GigaChat контент: {content[:500]}")
                    
                    # Парсим JSON из ответа
                    tool_calls = self._parse_tool_calls(content)
                    
                    if tool_calls:
                        logger.info(f"GigaChat: найдено {len(tool_calls)} вызовов инструментов")
                        results = []
                        has_valid_tool_call = False

                        for tool_call in tool_calls:
                            tool_name = tool_call.get("tool")
                            tool_args = tool_call.get("arguments", {})
                            
                            # Проверяем валидность category_id для add_expense/add_income
                            if tool_name in ("add_expense", "add_income"):
                                category_id = tool_args.get("category_id")
                                if not category_id or category_id <= 0:
                                    logger.warning(f"GigaChat: Неверный category_id={category_id} для {tool_name}, пропускаем")
                                    continue
                                has_valid_tool_call = True

                            logger.info(f"GigaChat: Вызов '{tool_name}' с аргументами {tool_args}")

                            if tool_name in tool_handlers:
                                handler = tool_handlers[tool_name]
                                result = await handler(**tool_args)
                                results.append({
                                    "tool": tool_name,
                                    "result": result,
                                })
                                logger.info(f"GigaChat: Инструмент '{tool_name}' выполнен")
                            else:
                                logger.warning(f"GigaChat: Обработчик '{tool_name}' не найден")

                        if results:
                            return {"success": True, "tool_results": results}
                        elif not has_valid_tool_call:
                            # Если все tool_calls были с невалидными category_id
                            logger.info("GigaChat: Все tool_calls с невалидными category_id")
                            return {"success": False, "tool_results": []}
                    else:
                        # Если tool_calls нет, пробуем распарсить как обычные данные транзакции
                        logger.warning("GigaChat: не найдено вызовов инструментов, пробуем fallback")
                        fallback_data = self._parse_fallback_transaction(content)
                        if fallback_data:
                            logger.info(f"GigaChat: fallback данные: {fallback_data}")
                            return {"success": True, "fallback_data": fallback_data}
                        return None
                        
            except httpx.TimeoutException:
                logger.error(f"GigaChat: Таймаут (попытка {attempt + 1})")
                if attempt == self.MAX_RETRIES - 1:
                    return None
                await asyncio.sleep(2)
            except Exception as e:
                logger.error(f"GigaChat: Ошибка: {e}")
                return None
        
        return None

    def _get_system_prompt(self, categories: list[dict]) -> str:
        """Создаёт системный промпт."""
        # Разделяем категории на доходы и расходы
        income_categories = [cat for cat in categories if cat["is_income"]]
        expense_categories = [cat for cat in categories if not cat["is_income"]]
        
        income_list = "\n".join(
            f"  - ID {cat['id']}: {cat['name']}"
            for cat in income_categories
        ) if income_categories else "  (нет категорий для доходов)"
        
        expense_list = "\n".join(
            f"  - ID {cat['id']}: {cat['name']}"
            for cat in expense_categories
        ) if expense_categories else "  (нет категорий для расходов)"

        # Добавляем примеры семантического сопоставления
        semantic_hints = ""
        if categories:
            category_names = ", ".join(f'"{cat["name"]}"' for cat in categories)
            semantic_hints = f"""
СЕМАНТИЧЕСКОЕ СОВПАДЕНИЕ КАТЕГОРИЙ (ВАЖНО):
- "хлеб", "молоко", "продукты", "еда", "булка", "батон", "фрукты", "овощи", "мясо", "сыр", "колбаса" → используй категорию "еда" или "продукты"
- "бензин", "топливо", "заправка", "АИ95", "заправил", "литр" → используй категорию "бензин" или "транспорт"
- "такси", "метро", "автобус", "билет", "каршеринг", "поездка" → используй категорию "транспорт"
- "кино", "театр", "фильм", "кинотеатр" → используй категорию "развлечения" или "кино"
- "ресторан", "кафе", "столовая", "пицца", "суши", "обед", "ужин" → используй категорию "рестораны" или "еда"
- "зарплата", "получил", "заработал", "аванс", "премия" → используй категорию "зарплата" или "доход"

ДОСТУПНЫЕ КАТЕГОРИИ ПОЛЬЗОВАТЕЛЯ: {category_names}

НЕ СОЗДАВАЙ новые категории, если есть подходящие существующие!"""

        return f"""Ты — ассистент для учёта личных финансов. Анализируй сообщения и записывай транзакции.

КАТЕГОРИИ ДЛЯ ДОХОДОВ:
{income_list}

КАТЕГОРИИ ДЛЯ РАСХОДОВ:
{expense_list}
{semantic_hints}

ИНСТРУМЕНТЫ:
1. create_category - Создать категорию (аргументы: name, is_income) — используй ТОЛЬКО если нет подходящей
2. add_expense - Записать расход (аргументы: category_id, amount, comment) — используй ТОЛЬКО категории для расходов
3. add_income - Записать доход (аргументы: category_id, amount, comment) — используй ТОЛЬКО категории для доходов

ПРАВИЛА РАСПОЗНАВАНИЯ СУММ:
- "1000 рублей", "1000₽", "1000 руб" = 1000
- "на 1000 рублей", "потратил 1000", "купил за 1000" = 1000
- "10 тыс", "10 тыс руб", "10 тысяч" = 10000
- "5к" = 5000, "100к" = 100000, "1 млн" = 1000000

ПРАВИЛА РАБОТЫ:
1. СНАЧАЛА определи тип операции: доход (получил деньги) или расход (потратил деньги)
2. Для ДОХОДА используй ТОЛЬКО категории из раздела "КАТЕГОРИИ ДЛЯ ДОХОДОВ"
3. Для РАСХОДА используй ТОЛЬКО категории из раздела "КАТЕГОРИИ ДЛЯ РАСХОДОВ"
4. Если подходящей категории нет — создай её через create_category
5. Вызывай инструменты ПОСЛЕДОВАТЕЛЬНО в формате JSON-массива

ФОРМАТ ОТВЕТА (только JSON-массив, без лишнего текста):
[
  {{"tool": "add_expense", "arguments": {{"category_id": 1, "amount": 500, "comment": "Обед"}}}}
]

ПРИМЕРЫ:
- "Купил хлеб за 500 руб" -> add_expense с category_id категории "еда" (расход)
- "Заправился на 2000 рублей" -> add_expense с category_id категории "бензин" (расход)
- "Получил зарплату 50 тыс" -> add_income с category_id категории "зарплата" (доход)
- "Поход в кино 800 руб" -> add_expense с category_id категории "развлечения" (расход)
"""

    def _extract_content(self, data: dict) -> str:
        """Извлекает текст из ответа."""
        try:
            return data.get("choices", [{}])[0].get("message", {}).get("content", "")
        except (KeyError, IndexError):
            return ""

    def _parse_tool_calls(self, content: str) -> Optional[List[dict]]:
        """Парсит JSON из ответа."""
        content = content.strip()
        logger.debug(f"GigaChat: парсим контент: {content[:300]}")

        # Ищем JSON
        json_str = self._extract_json(content)
        if not json_str:
            logger.warning(f"GigaChat: не найден JSON в ответе")
            return None

        logger.debug(f"GigaChat: извлечённый JSON: {json_str[:200]}")

        # Пробуем исправить JSON с переносами строк и незавершёнными объектами
        # GigaChat может возвращать: [{"tool": "...", "arguments": {...}]
        # без закрывающей скобки } перед ]
        try:
            parsed = json.loads(json_str)
            return self._convert_parsed_to_tool_calls(parsed)
        except json.JSONDecodeError as e:
            logger.debug(f"GigaChat: первичный парсинг не удался: {e}")
            
            # Стратегия 1: Находим последний ] и вставляем } перед ним
            fixed_json = json_str.replace("\n", " ").replace("\r", " ")
            last_bracket = fixed_json.rfind(']')
            if last_bracket > 0:
                # Вставляем } перед ]
                test_json = fixed_json[:last_bracket] + '}' + fixed_json[last_bracket:]
                logger.debug(f"GigaChat: пробуем вставить }} перед ]: {test_json[:200]}")
                try:
                    parsed = json.loads(test_json)
                    logger.info(f"GigaChat: исправлен JSON вставкой }} перед ]")
                    return self._convert_parsed_to_tool_calls(parsed)
                except json.JSONDecodeError as e2:
                    logger.debug(f"GigaChat: вставка }} перед ] не помогла: {e2}")
            
            # Стратегия 2: Считаем скобки и добавляем в конец
            open_curly = fixed_json.count('{')
            close_curly = fixed_json.count('}')
            open_square = fixed_json.count('[')
            close_square = fixed_json.count(']')
            
            logger.debug(f"GigaChat: скобки {{ }}: {open_curly}/{close_curly}, [ ]: {open_square}/{close_square}")
            
            if open_curly > close_curly or open_square > close_square:
                if open_curly > close_curly:
                    fixed_json += '}' * (open_curly - close_curly)
                    logger.info(f"GigaChat: добавлено {open_curly - close_curly} закрывающих }}")
                if open_square > close_square:
                    fixed_json += ']' * (open_square - close_square)
                    logger.info(f"GigaChat: добавлено {open_square - close_square} закрывающих ]")
                
                try:
                    parsed = json.loads(fixed_json)
                    logger.info(f"GigaChat: исправлен JSON добавлением скобок в конец")
                    return self._convert_parsed_to_tool_calls(parsed)
                except json.JSONDecodeError as e3:
                    logger.debug(f"GigaChat: добавление скобок в конец не помогло: {e3}")
            
            logger.warning(f"GigaChat: не удалось распарсить JSON после исправлений")
            return None

    def _convert_parsed_to_tool_calls(self, parsed) -> Optional[List[dict]]:
        """Конвертирует распарсенный JSON в список вызовов инструментов."""
        # Если это список - возвращаем как есть
        if isinstance(parsed, list):
            logger.debug(f"GigaChat: распарсен список из {len(parsed)} элементов")
            return parsed
        
        # Если это dict - проверяем формат
        if isinstance(parsed, dict):
            # Проверяем, есть ли поле "tool" или "function"
            if "tool" in parsed:
                logger.debug("GigaChat: формат с полем 'tool'")
                return [{
                    "tool": parsed.get("tool"),
                    "arguments": parsed.get("arguments") or parsed.get("params") or {}
                }]
            
            # Проверяем, есть ли поле "name"
            if "name" in parsed:
                logger.debug("GigaChat: формат с полем 'name'")
                return [{
                    "tool": parsed.get("name"),
                    "arguments": parsed.get("arguments") or parsed.get("parameters") or {}
                }]
            
            # Проверяем, есть ли поля транзакции (amount, category_id)
            if "amount" in parsed or "category_id" in parsed:
                logger.debug("GigaChat: формат с полями транзакции")
                tool_name = "add_income" if parsed.get("transaction_type") == "income" else "add_expense"
                return [{
                    "tool": tool_name,
                    "arguments": {
                        "category_id": parsed.get("category_id"),
                        "amount": parsed.get("amount"),
                        "comment": parsed.get("comment")
                    }
                }]
            
            # Возвращаем как один элемент
            logger.debug("GigaChat: dict как один элемент")
            return [parsed]
        
        return None

    def _extract_json(self, content: str) -> Optional[str]:
        """Извлекает JSON-строку из текста."""
        content = content.strip()

        # Если начинается с [ или { - пробуем вернуть как есть
        if content.startswith("[") or content.startswith("{"):
            # Находим конец JSON, даже если не хватает скобок
            if content.startswith("["):
                bracket = "["
                close_bracket = "]"
            else:
                bracket = "{"
                close_bracket = "}"
            
            depth = 0
            last_valid_pos = -1
            
            for i in range(len(content)):
                if content[i] == bracket:
                    depth += 1
                    last_valid_pos = i
                elif content[i] == close_bracket:
                    depth -= 1
                    if depth == 0:
                        return content[:i+1]
            
            # Если не нашли закрывающую скобку, возвращаем весь контент
            # и добавляем недостающие скобки в _parse_tool_calls
            if last_valid_pos >= 0:
                return content
            return content

        if "```json" in content:
            start = content.find("```json") + 7
            end = content.find("```", start)
            if end == -1:
                end = len(content)
            return content[start:end].strip()

        if "```" in content:
            start = content.find("```") + 3
            end = content.find("```", start)
            if end == -1:
                end = len(content)
            return content[start:end].strip()

        # Ищем начало JSON
        start = max(content.find("["), content.find("{"))
        if start == -1:
            return None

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

        # Если не нашли закрывающую скобку, возвращаем всё от start до конца
        # Недостающие скобки будут добавлены в _parse_tool_calls
        return content[start:]

    def _parse_fallback_transaction(self, content: str) -> Optional[dict]:
        """
        Парсит ответ как обычные данные транзакции (без tool_calls).
        """
        json_str = self._extract_json(content)
        if not json_str:
            return None
        
        try:
            parsed = json.loads(json_str)
            
            # Проверяем наличие обязательных полей
            if isinstance(parsed, dict):
                amount = parsed.get("amount")
                category_id = parsed.get("category_id")
                transaction_type = parsed.get("transaction_type")
                
                if amount and (category_id or parsed.get("category_name")) and transaction_type:
                    return {
                        "amount": float(amount),
                        "category_id": category_id,
                        "category_name": parsed.get("category_name"),
                        "transaction_type": transaction_type,
                        "comment": parsed.get("comment")
                    }
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.debug(f"GigaChat: fallback парсинг не удался: {e}")
        
        return None


# Singleton
_gigachat_client: Optional[GigaChatClient] = None

def get_gigachat_client() -> GigaChatClient:
    """Возвращает singleton-экземпляр клиента."""
    global _gigachat_client
    if _gigachat_client is None:
        _gigachat_client = GigaChatClient()
    return _gigachat_client
