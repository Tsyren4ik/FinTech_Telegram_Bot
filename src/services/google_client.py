"""
Клиент для работы с Google Generative AI API (бесплатный).
Анализирует текст пользователя и извлекает данные о транзакциях.
"""

import httpx
import json
import asyncio
from typing import Optional, List, Callable
from loguru import logger
from config.settings import config


class GoogleGenAIClient:
    """Клиент для взаимодействия с Google Generative AI API."""

    TIMEOUT = 60
    MAX_RETRIES = 2

    def __init__(self):
        self.api_key = config.GOOGLE_API_KEY
        self.model = config.GOOGLE_MODEL
        self.api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        logger.info(f"GoogleGenAIClient: {self.model}")

    async def analyze_with_tools(
        self,
        user_message: str,
        categories: list[dict],
        tools: List[dict],
        tool_handlers: dict[str, Callable],
        user_id: Optional[int] = None,
    ) -> Optional[dict]:
        """Анализирует сообщение и вызывает инструменты."""
        
        system_prompt = self._get_system_prompt(categories)
        
        payload = {
            "contents": [{
                "parts": [{
                    "text": f"{system_prompt}\n\nСообщение: {user_message}"
                }]
            }],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 1000,
            }
        }
        
        headers = {
            "Content-Type": "application/json",
        }
        
        for attempt in range(self.MAX_RETRIES):
            try:
                logger.info(f"Google AI запрос (попытка {attempt + 1}/{self.MAX_RETRIES})")
                
                async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
                    response = await client.post(
                        f"{self.api_url}?key={self.api_key}",
                        headers=headers,
                        json=payload,
                    )
                    
                    logger.debug(f"Google AI ответ: статус {response.status_code}")
                    
                    if response.status_code != 200:
                        logger.error(f"Google AI ошибка: {response.status_code} - {response.text[:300]}")
                        if attempt == self.MAX_RETRIES - 1:
                            return None
                        await asyncio.sleep(2)
                        continue
                    
                    data = response.json()
                    content = self._extract_content(data)
                    
                    logger.debug(f"Google AI контент: {content[:300]}")
                    
                    # Парсим JSON из ответа
                    tool_calls = self._parse_tool_calls(content)
                    
                    if tool_calls:
                        logger.info(f"Google AI: найдено {len(tool_calls)} вызовов инструментов")
                        results = []
                        
                        for tool_call in tool_calls:
                            tool_name = tool_call.get("tool")
                            tool_args = tool_call.get("arguments", {})
                            
                            logger.info(f"Google AI: Вызов '{tool_name}' с аргументами {tool_args}")
                            
                            if tool_name in tool_handlers:
                                handler = tool_handlers[tool_name]
                                result = await handler(**tool_args)
                                results.append({
                                    "tool": tool_name,
                                    "result": result,
                                })
                                logger.info(f"Google AI: Инструмент '{tool_name}' выполнен")
                            else:
                                logger.warning(f"Google AI: Обработчик '{tool_name}' не найден")
                        
                        return {"success": True, "tool_results": results}
                    else:
                        logger.warning("Google AI: не найдено вызовов инструментов")
                        return None
                        
            except httpx.TimeoutException:
                logger.error(f"Google AI: Таймаут (попытка {attempt + 1})")
                if attempt == self.MAX_RETRIES - 1:
                    return None
                await asyncio.sleep(2)
            except Exception as e:
                logger.error(f"Google AI: Ошибка: {e}")
                return None
        
        return None

    def _get_system_prompt(self, categories: list[dict]) -> str:
        """Создаёт системный промпт."""
        category_list = "\n".join(
            f"  - ID {cat['id']}: {cat['name']} ({'доход' if cat['is_income'] else 'расход'})"
            for cat in categories
        )
        
        return f"""Ты — ассистент для учёта личных финансов. Анализируй сообщения и записывай транзакции.

ДОСТУПНЫЕ КАТЕГОРИИ:
{category_list}

ИНСТРУМЕНТЫ:
1. create_category - Создать категорию (аргументы: name, is_income)
2. add_expense - Записать расход (аргументы: category_id, amount, comment)
3. add_income - Записать доход (аргументы: category_id, amount, comment)

ПРАВИЛА:
- Если категория не найдена — создай её
- Извлекай сумму и комментарий из сообщения
- Вызывай инструменты последовательно

ФОРМАТ ОТВЕТА (только JSON-массив):
[
  {{"tool": "add_expense", "arguments": {{"category_id": 1, "amount": 500, "comment": "Обед"}}}}
]"""

    def _extract_content(self, data: dict) -> str:
        """Извлекает текст из ответа Google AI."""
        try:
            return data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
        except (KeyError, IndexError):
            return ""

    def _parse_tool_calls(self, content: str) -> Optional[List[dict]]:
        """Парсит JSON из ответа."""
        content = content.strip()
        
        # Ищем JSON
        json_str = self._extract_json(content)
        if not json_str:
            return None
        
        try:
            parsed = json.loads(json_str)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
            return None
        except json.JSONDecodeError:
            logger.warning(f"Google AI: не удалось распарсить JSON: {json_str[:200]}")
            return None

    def _extract_json(self, content: str) -> Optional[str]:
        """Извлекает JSON-строку из текста."""
        content = content.strip()
        
        if content.startswith("[") or content.startswith("{"):
            return content
        
        if "```json" in content:
            start = content.find("```json") + 7
            end = content.find("```", start)
            return content[start:end].strip()
        
        if "```" in content:
            start = content.find("```") + 3
            end = content.find("```", start)
            return content[start:end].strip()
        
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
        
        return None


# Singleton
_google_client: Optional[GoogleGenAIClient] = None

def get_google_client() -> GoogleGenAIClient:
    """Возвращает singleton-экземпляр клиента."""
    global _google_client
    if _google_client is None:
        _google_client = GoogleGenAIClient()
    return _google_client
