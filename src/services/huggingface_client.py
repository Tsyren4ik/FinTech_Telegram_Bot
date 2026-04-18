"""
Клиент для работы с Hugging Face Inference API.
Бесплатный, работает в России.
Анализирует текст и извлекает данные о транзакциях.
"""

import httpx
import json
import asyncio
from typing import Optional, List, Callable
from loguru import logger
from config.settings import config


class HuggingFaceClient:
    """Клиент для взаимодействия с Hugging Face Inference API."""

    TIMEOUT = 60
    MAX_RETRIES = 2

    def __init__(self):
        self.token = config.HUGGINGFACE_TOKEN
        self.model = config.HUGGINGFACE_MODEL
        self.api_url = f"https://api-inference.huggingface.co/models/{self.model}/v1/chat/completions"
        logger.info(f"HuggingFaceClient: {self.model}")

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
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Сообщение: {user_message}"}
            ],
            "temperature": 0.1,
            "max_tokens": 1000,
        }
        
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        
        for attempt in range(self.MAX_RETRIES):
            try:
                logger.info(f"HF запрос (попытка {attempt + 1}/{self.MAX_RETRIES})")
                
                async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
                    response = await client.post(
                        self.api_url,
                        headers=headers,
                        json=payload,
                    )
                    
                    logger.debug(f"HF ответ: статус {response.status_code}")
                    
                    if response.status_code == 503:
                        # Модель загружается
                        logger.warning("HF: Модель загружается, ждём...")
                        await asyncio.sleep(5)
                        if attempt == self.MAX_RETRIES - 1:
                            return None
                        continue
                    
                    if response.status_code != 200:
                        logger.error(f"HF ошибка: {response.status_code} - {response.text[:300]}")
                        if attempt == self.MAX_RETRIES - 1:
                            return None
                        await asyncio.sleep(2)
                        continue
                    
                    data = response.json()
                    content = self._extract_content(data)
                    
                    logger.debug(f"HF контент: {content[:300]}")
                    
                    # Парсим JSON из ответа
                    tool_calls = self._parse_tool_calls(content)
                    
                    if tool_calls:
                        logger.info(f"HF: найдено {len(tool_calls)} вызовов инструментов")
                        results = []
                        
                        for tool_call in tool_calls:
                            tool_name = tool_call.get("tool")
                            tool_args = tool_call.get("arguments", {})
                            
                            logger.info(f"HF: Вызов '{tool_name}' с аргументами {tool_args}")
                            
                            if tool_name in tool_handlers:
                                handler = tool_handlers[tool_name]
                                result = await handler(**tool_args)
                                results.append({
                                    "tool": tool_name,
                                    "result": result,
                                })
                                logger.info(f"HF: Инструмент '{tool_name}' выполнен")
                            else:
                                logger.warning(f"HF: Обработчик '{tool_name}' не найден")
                        
                        return {"success": True, "tool_results": results}
                    else:
                        logger.warning("HF: не найдено вызовов инструментов")
                        return None
                        
            except httpx.TimeoutException:
                logger.error(f"HF: Таймаут (попытка {attempt + 1})")
                if attempt == self.MAX_RETRIES - 1:
                    return None
                await asyncio.sleep(2)
            except Exception as e:
                logger.error(f"HF: Ошибка: {e}")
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
        """Извлекает текст из ответа."""
        try:
            return data.get("choices", [{}])[0].get("message", {}).get("content", "")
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
            logger.warning(f"HF: не удалось распарсить JSON: {json_str[:200]}")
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
_hf_client: Optional[HuggingFaceClient] = None

def get_hf_client() -> HuggingFaceClient:
    """Возвращает singleton-экземпляр клиента."""
    global _hf_client
    if _hf_client is None:
        _hf_client = HuggingFaceClient()
    return _hf_client
