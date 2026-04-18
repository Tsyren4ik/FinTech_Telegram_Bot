"""Сервис для обработки транзакций через LLM."""

from typing import Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger
import time

from src.services.llm_factory import LLMFactory
from src.services.llm_tools import LLMTools, get_tools_schema
from src.repositories.category_repository import CategoryRepository
from src.services.rate_limiter import RateLimitExceeded
from src.validators import TransactionValidator, InputValidators


class TransactionService:
    def __init__(self, session: AsyncSession, user_id: int):
        logger.info(f"🔧 TransactionService инициализирован для user_id={user_id}")
        self.session = session
        self.user_id = user_id
        self.llm_client = LLMFactory.get_client()  # Используем фабрику для выбора LLM
        self.category_repo = CategoryRepository(session)
        # Кэш для категорий (user_id -> (categories, timestamp))
        self._categories_cache: dict = {}
        self._cache_ttl = 60  # секунд

    async def _get_cached_categories(self):
        """Получить кэшированные категории или загрузить из БД."""
        logger.info(f"🔍 _get_cached_categories для user_id={self.user_id}")
        
        current_time = time.time()

        # Проверяем кэш
        if self.user_id in self._categories_cache:
            categories, timestamp = self._categories_cache[self.user_id]
            if current_time - timestamp < self._cache_ttl:
                logger.info(f"✅ Категории в кэше: {len(categories)}")
                return categories
            else:
                logger.info("⏰ Кэш устарел, загружаем из БД")

        # Загружаем из БД
        logger.info("📚 Загружаем категории из БД...")
        categories = await self.category_repo.get_by_user_id(self.user_id)
        categories_data = [
            {"id": cat.id, "name": cat.name, "is_income": bool(cat.is_income)}
            for cat in categories
        ]
        logger.info(f"✅ Загружено категорий из БД: {len(categories_data)}")

        # Обновляем кэш
        self._categories_cache[self.user_id] = (categories_data, current_time)

        return categories_data

    async def analyze_text(self, text: str) -> Tuple[bool, Optional[dict], str]:
        """
        Проанализировать текст и вернуть данные транзакции для подтверждения.

        Returns:
            Tuple[bool, Optional[dict], str]: (успех, данные транзакции или None, сообщение)
        """
        logger.info(f"🔍 analyze_text: начинаем обработку '{text[:50]}...'")

        # Валидация входных данных
        text_result = InputValidators.validate_text_message(text)
        if not text_result.is_valid:
            error_msgs = [e.message for e in text_result.errors]
            logger.warning(f"❌ Валидация не прошла: {error_msgs}")
            return False, None, f"❌ Ошибка валидации: {'; '.join(error_msgs)}"

        # Используем кэшированные категории
        categories_data = await self._get_cached_categories()
        logger.info(f"📋 Категорий в кэше: {len(categories_data)}")

        if not categories_data:
            logger.warning("⚠️ Нет категорий у пользователя")
            return False, None, "🏷️ Сначала создайте категории для учёта расходов и доходов."

        # Создаём инструменты и получаем обработчики
        tools = LLMTools(self.session, self.user_id)
        tool_handlers = tools.get_tool_handlers()
        tools_schema = get_tools_schema()

        logger.info(f"🛠️ Инструменты созданы, вызываем LLM...")

        try:
            logger.info(f"🔄 Вызов LLM с категориями: {len(categories_data)}")
            # Используем Function Calling для анализа
            result = await self.llm_client.analyze_with_tools(
                user_message=text,
                categories=categories_data,
                tools=tools_schema,
                tool_handlers=tool_handlers,
                user_id=self.user_id,
            )
            logger.info(f"📊 LLM результат: {result}")
        except RateLimitExceeded as e:
            logger.warning(f"Rate limit для пользователя {self.user_id}: {e.retry_after} сек")
            return False, None, (
                f"⏳ Слишком много запросов. Пожалуйста, подождите "
                f"{e.retry_after:.0f} секунд перед следующей транзакцией."
            )

        if not result:
            return False, None, "❌ Не удалось распознать транзакцию. Попробуйте сформулировать иначе."

        # Если LLM вызвал инструменты (создал категорию или записал транзакцию)
        if "tool_results" in result:
            # Проверяем, была ли уже записана транзакция
            for tool_result in result["tool_results"]:
                if tool_result.get("tool") in ("add_expense", "add_income"):
                    # Транзакция уже записана (автоматический режим)
                    logger.info("✅ Транзакция записана автоматически")
                    return self._process_tool_results(result["tool_results"])

            # Если tool_results пустой или все инструменты не выполнились
            if not result["tool_results"]:
                logger.info("⚠️ Инструменты не выполнились, пробуем fallback с семантическим поиском")
                return await self._process_fallback_with_semantic_search(text, categories_data)

            # Если только создали категорию, но не записали транзакцию
            # Пытаемся найти семантическое совпадение и перезаписать категорию
            logger.info("🏷️ Категория создана LLM, проверяем семантическое совпадение...")
            return await self._process_created_category_with_semantic(result["tool_results"], categories_data, text)

        # Если LLM вернул fallback данные (обычный JSON без tool_calls)
        if result.get("success") and result.get("fallback_data"):
            logger.info(f"🔄 Получены fallback данные: {result['fallback_data']}")
            return await self._process_fallback_data(result["fallback_data"])

        # Fallback: если LLM вернул обычный JSON-ответ (без tool_calls) или инструменты не сработали
        return await self._process_fallback_result_for_confirm(result)

    async def _process_fallback_with_semantic_search(
        self,
        text: str,
        categories_data: list
    ) -> Tuple[bool, Optional[dict], str]:
        """
        Fallback обработка, когда LLM не смог определить категорию.
        Пытаемся найти категорию по смыслу или создаём новую.
        """
        logger.info(f"🔍 _process_fallback_with_semantic_search: текст='{text[:50]}...', категорий={len(categories_data)}")
        
        # Определяем тип транзакции
        is_income = any(word in text.lower() for word in ["получил", "заработал", "пришло", "зарплата", "доход", "перевод", "возврат"])
        transaction_type = "income" if is_income else "expense"
        
        logger.info(f"📊 Тип транзакции: {'доход' if is_income else 'расход'}")

        # Извлекаем сумму
        amount = self._extract_amount_from_text(text)
        logger.info(f"💰 Сумма: {amount}")

        if not amount:
            logger.warning("❌ Не удалось извлечь сумму")
            return False, None, "❌ Не удалось определить сумму."

        # Ищем подходящую категорию
        # Для расходов ищем категории расходов, для доходов - доходов
        suitable_categories = [c for c in categories_data if c["is_income"] == is_income]
        logger.info(f"📋 Подходящих категорий: {len(suitable_categories)}")
        
        if not suitable_categories:
            # Нет подходящих категорий - создаём новую
            category_name = "Зарплата" if is_income else "Расход"
            logger.info(f"🏷️ Нет категорий для {'доходов' if is_income else 'расходов'}, создаём '{category_name}'...")
            
            tools = LLMTools(self.session, self.user_id)
            create_result = await tools.create_category(category_name, is_income)
            
            if create_result["success"]:
                category_id = create_result["category_id"]
                logger.info(f"✅ Создана категория '{category_name}' (ID={category_id})")
                
                transaction_data = {
                    "amount": amount,
                    "category_id": category_id,
                    "category_name": category_name,
                    "transaction_type": transaction_type,
                    "comment": text[:100],
                }
                
                return True, transaction_data, f"✅ Создана категория '{category_name}' и записана транзакция"
            else:
                logger.error(f"❌ Не удалось создать категорию: {create_result.get('message')}")
                return False, None, f"❌ Нет категорий для {'доходов' if is_income else 'расходов'} и не удалось создать новую."

        # Берём первую подходящую категорию (пользователь сможет изменить)
        category = suitable_categories[0]

        transaction_data = {
            "amount": amount,
            "category_id": category["id"],
            "category_name": category["name"],
            "transaction_type": transaction_type,
            "comment": text[:100],
        }

        logger.info(f"✅ Fallback: найдена категория '{category['name']}' (ID={category['id']}) для суммы {amount}")
        return True, transaction_data, f"✅ Найдена категория '{category['name']}'"

    async def _process_fallback_data(self, fallback_data: dict) -> Tuple[bool, Optional[dict], str]:
        """
        Обработать fallback данные от LLM (обычный JSON без tool_calls).
        """
        category_id = fallback_data.get("category_id")
        category_name = fallback_data.get("category_name")
        amount = fallback_data.get("amount")
        transaction_type = fallback_data.get("transaction_type")
        comment = fallback_data.get("comment")

        if not amount or not transaction_type:
            return False, None, "❌ Не удалось определить сумму или тип операции."

        # Если нет category_id, но есть category_name - ищем семантическое совпадение
        if not category_id and category_name:
            categories_data = await self._get_cached_categories()
            
            # Сначала ищем точное совпадение (без учёта регистра)
            category_name_lower = category_name.lower().strip()
            for cat in categories_data:
                if cat["name"].lower().strip() == category_name_lower:
                    category_id = cat["id"]
                    category_name = cat["name"]
                    logger.info(f"Найдена категория по точному совпадению: {category_name}")
                    break
            
            # Если не нашли, ищем семантическое совпадение
            if not category_id:
                category_id = self._find_semantic_category_match(
                    category_name, categories_data, transaction_type
                )
                if category_id:
                    cat = await self.category_repo.get_by_id(category_id)
                    category_name = cat.name
                    logger.info(f"Найдена семантически похожая категория: {category_name}")

        # Если категорию не нашли - создаём новую
        if not category_id and category_name:
            is_income = transaction_type == "income"
            tools = LLMTools(self.session, self.user_id)
            create_result = await tools.create_category(category_name, is_income)

            if create_result["success"]:
                category_id = create_result["category_id"]
                logger.info(f"Создана новая категория '{category_name}' (ID={category_id})")
            else:
                return False, None, f"❌ Категория '{category_name}' не найдена и не создана."

        if not category_id:
            return False, None, "❌ Не удалось определить категорию."

        # Получаем название категории
        cat = await self.category_repo.get_by_id(category_id)
        if not cat:
            return False, None, "❌ Категория не найдена."

        # Возвращаем данные для подтверждения
        transaction_data = {
            "amount": amount,
            "category_id": category_id,
            "category_name": cat.name,
            "transaction_type": transaction_type,
            "comment": comment,
        }

        return True, transaction_data, f"✅ Данные транзакции получены"

    async def _process_created_category_with_semantic(
        self,
        tool_results: list,
        original_categories_data: list,
        text: str
    ) -> Tuple[bool, Optional[dict], str]:
        """
        Обработать результат, когда LLM создал новую категорию, но нужно проверить семантическое совпадение.
        """
        created_category_id = None
        created_category_name = None
        
        # Находим созданную категорию
        for tool_result in tool_results:
            if tool_result.get("tool") == "create_category":
                result = tool_result.get("result", {})
                if result.get("success"):
                    created_category_id = result.get("category_id")
                    msg = result.get("message", "")
                    if "'" in msg:
                        created_category_name = msg.split("'")[1]
        
        if not created_category_id or not created_category_name:
            return False, None, "🏷️ Категория создана. Теперь укажите сумму и детали транзакции."
        
        # Пытаемся найти семантически подходящую категорию из ОРИГИНАЛЬНОГО списка
        # Определяем тип транзакции из текста (упрощённо)
        is_income = any(word in text.lower() for word in ["получил", "заработал", "пришло", "зарплата", "доход", "перевод", "возврат"])
        transaction_type = "income" if is_income else "expense"
        
        # Ищем семантическое совпадение
        semantic_match_id = self._find_semantic_category_match(
            created_category_name, 
            original_categories_data, 
            transaction_type
        )
        
        if semantic_match_id:
            # Нашли семантическое совпадение! Используем его вместо созданной категории
            cat = await self.category_repo.get_by_id(semantic_match_id)
            if cat:
                logger.info(f"✅ Найдено семантическое совпадение: '{created_category_name}' -> '{cat.name}'")
                
                # Пытаемся извлечь сумму из текста через простой парсинг
                amount = self._extract_amount_from_text(text)
                
                if amount:
                    # Сумма найдена - возвращаем данные для подтверждения
                    transaction_data = {
                        "amount": amount,
                        "category_id": semantic_match_id,
                        "category_name": cat.name,
                        "transaction_type": transaction_type,
                        "comment": text[:100],  # Используем исходный текст как комментарий
                    }
                    return True, transaction_data, f"✅ Найдена подходящая категория '{cat.name}'"
                else:
                    # Сумма не найдена - просим пользователя уточнить
                    return False, None, f"🏷️ Найдена категория '{cat.name}'. Укажите сумму транзакции."
        
        # Семантического совпадения не найдено, используем созданную категорию
        return False, None, "🏷️ Категория создана. Теперь укажите сумму и детали транзакции."

    def _extract_amount_from_text(self, text: str) -> Optional[float]:
        """
        Извлечь сумму из текста через простой парсинг.
        """
        import re
        
        # Паттерны для поиска сумм
        patterns = [
            r'(\d+)\s*тыс\.?\s*(?:руб|₽|рублей)?',  # 10 тыс, 10 тыс руб
            r'(\d+)\s*к\b',  # 5к, 100к
            r'(\d+)\s*млн\.?\s*(?:руб|₽|рублей)?',  # 1 млн
            r'(\d+)\s*(?:руб|₽|рублей)',  # 1000 рублей, 1000₽
            r'на\s+(\d+)\s*(?:руб|₽|рублей)?',  # на 1000 рублей
            r'(\d+(?:\.\d+)?)\s*(?:руб|₽|рублей|\$|€|USD|EUR)',  # 1000 руб, $50
            r'(\d+(?:\.\d+)?)',  # Просто число (последний паттерн)
        ]
        
        text_lower = text.lower()
        
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                value = float(match.group(1))
                # Проверяем множители
                if 'тыс' in text_lower[max(0, match.start()-5):match.end()+5]:
                    value *= 1000
                elif 'млн' in text_lower[max(0, match.start()-5):match.end()+5]:
                    value *= 1000000
                elif match.group(0).endswith('к'):
                    value *= 1000
                    
                return value
        
        return None

    async def confirm_transaction(
        self,
        amount: float,
        category_id: int,
        transaction_type: str,
        comment: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Подтвердить и записать транзакцию в БД.

        Args:
            amount: Сумма транзакции
            category_id: ID категории
            transaction_type: Тип транзакции ("expense" или "income")
            comment: Комментарий (опционально)

        Returns:
            Tuple[bool, str]: (успех, сообщение)
        """
        try:
            # Валидация данных транзакции
            validation_result = TransactionValidator.validate_transaction_data(
                amount=amount,
                category_id=category_id,
                transaction_type=transaction_type,
                comment=comment,
            )

            if not validation_result.is_valid:
                error_msgs = [e.message for e in validation_result.errors]
                return False, f"❌ Ошибка валидации: {'; '.join(error_msgs)}"

            category = await self.category_repo.get_by_id(category_id)
            if not category or category.user_id != self.user_id:
                return False, "❌ Категория не найдена."

            tools = LLMTools(self.session, self.user_id)
            
            if transaction_type == "expense":
                result = await tools.add_expense(category_id, amount, comment)
                emoji = "💸"
                type_name = "Расход"
            else:
                result = await tools.add_income(category_id, amount, comment)
                emoji = "💰"
                type_name = "Доход"
            
            if result["success"]:
                return True, (
                    f"{emoji} <b>{type_name} записан!</b>\n\n"
                    f"📊 Сумма: <b>{amount} ₽</b>\n"
                    f"🏷️ Категория: <b>{category.name}</b>\n"
                    f"📝 Комментарий: <i>{comment or 'нет'}</i>"
                )
            else:
                return False, f"❌ Ошибка: {result['message']}"
                
        except Exception as e:
            logger.error(f"Ошибка при подтверждении транзакции: {e}")
            return False, f"❌ Ошибка: {str(e)}"

    async def process_text(self, text: str) -> Tuple[bool, str]:
        """Обработать текстовое сообщение с использованием Function Calling."""
        # Этот метод теперь используется для автоматического режима (без подтверждения)
        success, data, message = await self.analyze_text(text)
        
        if data:
            # Есть данные для подтверждения
            return True, message
        
        return success, message

    def _process_tool_results(self, tool_results: list) -> Tuple[bool, Optional[dict], str]:
        """
        Обработать результаты выполнения инструментов.

        Returns:
            Tuple[bool, Optional[dict], str]: (успех, данные или None, сообщение)
        """
        messages = []
        has_error = False
        transaction_info = None

        for tool_result in tool_results:
            tool_name = tool_result.get("tool")
            result = tool_result.get("result", {})
            
            logger.debug(f"Tool result: {tool_name} -> {result}")

            if result.get("success"):
                if tool_name == "create_category":
                    messages.append(f"✅ Создана категория: {result.get('message')}")
                elif tool_name in ("add_expense", "add_income"):
                    transaction_info = {
                        "success": True,
                        "type": tool_name,
                        "message": result.get("message"),
                        "transaction_id": result.get("transaction_id"),
                    }
                elif tool_name == "get_categories":
                    categories = result
                    if categories:
                        cat_list = "\n".join(f"  • {c['name']}" for c in categories)
                        messages.append(f"📋 Категории:\n{cat_list}")
            else:
                has_error = True
                messages.append(f"❌ {result.get('message', 'Ошибка выполнения')}")

        if transaction_info:
            emoji = "💸" if transaction_info["type"] == "add_expense" else "💰"
            type_name = "Расход" if transaction_info["type"] == "add_expense" else "Доход"
            # Возвращаем None для data, так как транзакция уже записана
            return True, None, f"{emoji} <b>{type_name} записан!</b>\n\n{transaction_info['message']}"

        if messages:
            return not has_error, None, "\n".join(messages)

        return False, None, "❌ Не удалось выполнить операцию"

    async def _process_fallback_result_for_confirm(self, result: dict) -> Tuple[bool, Optional[dict], str]:
        """
        Обработать результат в формате fallback (обычный JSON-ответ) для подтверждения.
        Возвращает данные транзакции для подтверждения пользователем.
        """
        if not result.get("amount") or not result.get("transaction_type"):
            return False, None, "❌ Не удалось определить сумму или тип операции."

        category_id = result.get("category_id")
        category_name = result.get("category_name")
        amount = result["amount"]
        transaction_type = result["transaction_type"]
        comment = result.get("comment")

        # Если категория не найдена по ID, но есть название — пытаемся найти семантически похожую
        if not category_id and category_name:
            # Сначала ищем точное совпадение (без учёта регистра)
            category_name_lower = category_name.lower().strip()
            categories_data = await self._get_cached_categories()
            
            # Ищем категорию с похожим названием (точное совпадение без учёта регистра)
            for cat in categories_data:
                if cat["name"].lower().strip() == category_name_lower:
                    category_id = cat["id"]
                    category_name = cat["name"]
                    logger.info(f"Найдена категория по точному совпадению (без учёта регистра): {category_name}")
                    break
            
            # Если не нашли, пытаемся найти семантически похожую
            if not category_id:
                category_id = self._find_semantic_category_match(category_name, categories_data, transaction_type)
                if category_id:
                    cat = await self.category_repo.get_by_id(category_id)
                    category_name = cat.name
                    logger.info(f"Найдена семантически похожая категория: {category_name}")

        # Если категорию нашли/определили — создаём новую только если действительно нужно
        if not category_id and category_name:
            is_income = transaction_type == "income"
            tools = LLMTools(self.session, self.user_id)
            create_result = await tools.create_category(category_name, is_income)

            if create_result["success"]:
                category_id = create_result["category_id"]
                logger.info(f"Создана новая категория '{category_name}' (ID={category_id})")
            else:
                return False, None, f"❌ Категория '{category_name}' не найдена и не создана."

        if not category_id:
            # Категория не найдена - используем fallback с семантическим поиском
            logger.info("⚠️ Категория не найдена, используем fallback")
            categories_data = await self._get_cached_categories()
            return await self._process_fallback_with_semantic_search_from_result(
                amount, transaction_type, comment, categories_data
            )

        # Получаем название категории
        cat = await self.category_repo.get_by_id(category_id)
        if not cat:
            return False, None, "❌ Категория не найдена."

        # Возвращаем данные для подтверждения
        transaction_data = {
            "amount": amount,
            "category_id": category_id,
            "category_name": cat.name,
            "transaction_type": transaction_type,
            "comment": comment,
        }

        return True, transaction_data, "Данные транзакции получены"

    async def _process_fallback_with_semantic_search_from_result(
        self,
        amount: float,
        transaction_type: str,
        comment: Optional[str],
        categories_data: list
    ) -> Tuple[bool, Optional[dict], str]:
        """
        Fallback обработка с поиском подходящей категории.
        """
        is_income = transaction_type == "income"
        
        # Ищем подходящую категорию
        suitable_categories = [c for c in categories_data if c["is_income"] == is_income]
        
        if not suitable_categories:
            return False, None, "🏷️ Нет подходящих категорий. Создайте категорию для " + ("доходов" if is_income else "расходов") + "."
        
        # Берём первую подходящую категорию
        category = suitable_categories[0]
        
        transaction_data = {
            "amount": amount,
            "category_id": category["id"],
            "category_name": category["name"],
            "transaction_type": transaction_type,
            "comment": comment,
        }
        
        logger.info(f"✅ Fallback: найдена категория '{category['name']}' для суммы {amount}")
        return True, transaction_data, f"✅ Найдена категория '{category['name']}'"

    def _find_semantic_category_match(
        self, 
        detected_category: str, 
        categories_data: list,
        transaction_type: str
    ) -> Optional[int]:
        """
        Найти семантически похожую категорию из существующих.
        
        Args:
            detected_category: Название категории, которое распознал LLM
            categories_data: Список существующих категорий
            transaction_type: Тип операции ("expense" или "income")
            
        Returns:
            ID найденной категории или None
        """
        detected_lower = detected_category.lower().strip()
        is_income = transaction_type == "income"
        
        # Словари семантических связей
        semantic_groups = {
            # Еда и продукты
            "еда": ["еда", "продукты", "питание", "хлеб", "молоко", "мясо", "овощи", "фрукты", 
                    "сыр", "колбаса", "рыба", "каша", "суп", "завтрак", "обед", "ужин", "перекус",
                    "продуктовый", "супермаркет", "магнит", "пятёрочка", "перекрёсток", "еда продукты",
                    "булка", "батон", "сухари", "печенье", "конфеты", "шоколад", "торт", "пирожное",
                    "яйца", "масло", "сметана", "творог", "кефир", "йогурт", "сыр", "курица", "свинина",
                    "говядина", "фарш", "сосиски", "сардельки", "пельмени", "вареники", "блины",
                    "макароны", "рис", "гречка", "овсянка", "картошка", "капуста", "морковь", "лук",
                    "помидор", "огурец", "перец", "баклажан", "кабачок", "свекла", "редиска", "зелень",
                    "укроп", "петрушка", "салат", "чеснок", "имбирь", "лимон", "яблоко", "груша",
                    "апельсин", "мандарин", "банан", "виноград", "клубника", "малина", "смородина",
                    "вишня", "черешня", "абрикос", "персик", "арбуз", "дыня", "орехи", "семечки",
                    "мед", "варенье", "джем", "повидло", "сгущенка", "майонез", "кетчуп", "соус",
                    "приправа", "специи", "соль", "сахар", "мука", "дрожжи", "разрыхлитель", "ванилин",
                    "какао", "кофе", "чай", "сок", "вода", "лимонад", "кола", "фанта", "спрайт",
                    "пиво", "водка", "вино", "коньяк", "шампанское", "ликер", "напиток"],
            "рестораны": ["ресторан", "кафе", "столовая", "фастфуд", "макдональдс", "бургер", 
                         "пицца", "суши", "роллы", "доставка еды", "яндекс еда", "шаурма",
                         "шаверма", "кебаб", "шашлык", "плов", "хачапури", "хинкали", "пельменная",
                         "блинная", "пышечная", "кофейня", "чайхана", "бар", "паб", "клуб"],
            
            # Транспорт и бензин
            "бензин": ["бензин", "топливо", "заправка", "гсм", "аи92", "аи95", "аи98", "дт", 
                      "лукойл", "роснефть", "газпром", "танеко", "сунок", "тебоил", "кинеф",
                      "бензин аи", "заправил", "заправлять", "полный бак", "литр бензина"],
            "транспорт": ["транспорт", "такси", "метро", "автобус", "трамвай", "троллейбус", 
                         "маршрутка", "каршеринг", "яндекс такси", "убер", "билет", "проезд",
                         "электричка", "поезд", "самолет", "авиа", "рейс", "перелет", "переезд",
                         "каршеринг", "делимобиль", "яндекс драйв", "уралкет", "ситидрайв",
                         "сапсан", "ласточка", "аэроэкспресс", "фликсбус", "междугородний"],
            "авто": ["авто", "машина", "автомобиль", "ремонт авто", "запчасти", "шиномонтаж", 
                    "мойка", "парковка", "штраф", "гибдд", "дтп", "страховка", "осаго", "каско",
                    "техосмотр", "диагностика", "масло", "фильтр", "свечи", "колодки", "шины",
                    "диски", "аккумулятор", "фара", "стекло", "зеркало", "бампер", "дверь",
                    "капот", "багажник", "салон", "чехлы", "коврики", "видеорегистратор",
                    "навигатор", "радар", "антирадар", "домкрат", "насос", "компрессор"],
            
            # Развлечения
            "развлечения": ["кино", "театр", "концерт", "музей", "выставка", "парк", "зоопарк",
                          "боулинг", "бильярд", "квест", "развлечение", "аттракцион", "цирк",
                          "опера", "балет", "филармония", "консерватория", "галерея", "экспозиция",
                          "аквапарк", "дельфинарий", "океанариум", "планетарий", "обсерватория"],
            "кафе_рестораны": ["кафе", "ресторан", "бар", "клуб", "паб", "таверна", "закусочная"],
            
            # Покупки
            "покупки": ["покупки", "магазин", "одежда", "обувь", "техника", "электроника", 
                       "телефон", "ноутбук", "компьютер", "планшет", "телевизор", "холодильник",
                       "стиральная", "посудомойка", "микроволновка", "утюг", "фен", "пылесос",
                       "мебель", "диван", "кровать", "стол", "стул", "шкаф", "полка", "матрас",
                       "постельное", "белье", "полотенце", "шторы", "ковер", "люстра", "светильник",
                       "посуда", "кастрюля", "сковорода", "тарелка", "чашка", "ложка", "вилка",
                       "нож", "бытовая", "химия", "шампунь", "мыло", "зубная", "паста", "щетка",
                       "туалетная", "бумага", "салфетки", "памперсы", "подгузники", "тампоны",
                       "прокладки", "презервативы", "игрушки", "детские", "товары", "канцтовары",
                       "ручка", "карандаш", "тетрадь", "блокнот", "бумага", "папка", "файл"],
            
            # Здоровье
            "здоровье": ["аптека", "лекарства", "врач", "больница", "клиника", "медицина", 
                        "стоматолог", "массаж", "спортзал", "фитнес", "бассейн", "сауна", "баня",
                        "терапевт", "хирург", "кардиолог", "невролог", "окулист", "лор", "дерматолог",
                        "гинеколог", "уролог", "эндокринолог", "гастроэнтеролог", "онколог",
                        "аллерголог", "иммунолог", "психолог", "психиатр", "нарколог", "травматолог",
                        "ортопед", "ревматолог", "нефролог", "пульмонолог", "флеболог", "проктолог",
                        "анализы", "узи", "рентген", "мрт", "кт", "экг", "ээг", "справка", "медкнижка",
                        "прививка", "вакцинация", "диспансеризация", "чекап", "обследование",
                        "рецепт", "таблетки", "мазь", "капли", "спрей", "ингалятор", "шприц",
                        "бинт", "пластырь", "йод", "зеленка", "перекись", "спирт", "градусник",
                        "тонометр", "глюкометр", "ингалятор", "небулайзер", "костыли", "трость",
                        "коляска", "протез", "ортез", "корсет", "бандаж", "очки", "линзы",
                        "слуховой", "аппарат", "зубы", "протезирование", "импланты", "брекеты",
                        "отбеливание", "чистка", "лечение", "удаление", "коронка", "пломба",
                        "абонемент", "тренировка", "персональный", "тренер", "йога", "пилатес",
                        "стретчинг", "аэробика", "зумба", "кроссфит", "бокс", "борьба", "карате",
                        "теннис", "сквош", "бадминтон", "волейбол", "баскетбол", "футбол",
                        "хоккей", "гандбол", "регби", "бег", "велосипед", "ролики", "коньки",
                        "лыжи", "сноуборд", "скейт", "сап", "каяк", "байдарка", "альпинизм",
                        "туризм", "поход", "кемпинг", "рыбалка", "охота"],
            
            # Дом
            "дом": ["дом", "квартира", "аренда", "коммуналка", "электричество", "вода", "газ", 
                   "интернет", "тв", "связь", "мобильная связь", "хозяин", "наймодатель",
                   "ипотека", "кредит", "жкх", "управляющая", "тсж", "консьерж", "охрана",
                   "вывоз", "мусор", "уборка", "клининг", "сантехник", "электрик", "мастер",
                   "ремонт", "отделка", "стройматериалы", "краска", "обои", "плитка", "ламинат",
                   "линолеум", "потолок", "пол", "стены", "окна", "двери", "замки", "ключи",
                   "розетки", "выключатели", "проводка", "трубы", "краны", "смесители", "унитаз",
                   "ванна", "душ", "кабинка", "раковина", "мойка", "кухня", "плита", "духовка",
                   "вытяжка", "посудомойка", "стиралка", "холодильник", "морозилка", "бойлер",
                   "котел", "батареи", "радиаторы", "обогреватель", "кондиционер", "вентилятор",
                   "увлажнитель", "очиститель", "облучатель", "фильтр", "смягчитель", "насос",
                   "скважина", "колодец", "септик", "канализация", "водосток", "ливневка",
                   "забор", "ворота", "калитка", "беседка", "терраса", "балкон", "лоджия",
                   "подвал", "чердак", "гараж", "сарай", "теплица", "парник", "погреб", "ямa"],
            
            # Образование
            "образование": ["образование", "учеба", "школа", "университет", "институт", "колледж",
                          "курсы", "тренинг", "семинар", "вебинар", "лекция", "репетитор",
                          "учебники", "пособия", "тетради", "прописи", "дневник", "дневник",
                          "рюкзак", "портфель", "пенал", "ранец", "форма", "сменка", "физкультурa"],
            
            # Красота
            "красота": ["красота", "салон", "парикмахер", "стрижка", "окрашивание", "укладка",
                       "маникюр", "педикюр", "наращивание", "гель", "лак", "шеллак", "косметолог",
                       "косметика", "макияж", "визаж", "тату", "пирсинг", "эпиляция", "депиляция",
                       "шугаринг", "воск", "лазер", "массаж", "спа", "солярий", "загар", "брови",
                       "ресницы", "наращивание", "ламинирование", "ботокс", "филлеры", "мезотерапия",
                       "биоревитализация", "пилинг", "чистка", "маска", "обертывание", "скраб",
                       "крем", "лосьон", "тоник", "сыворотка", "масло", "бальзам", "кондиционер",
                       "маска", "краска", "шампунь", "гель", "пенка", "мусс", "лак", "спрей"],
            
            # Животные
            "животные": ["животные", "питомцы", "кот", "кошка", "собака", "пес", "щенок", "котенок",
                        "хомяк", "крыса", "мышь", "попугай", "канарейка", "рыбки", "черепаха",
                        "кролик", "морская", "свинка", "шиншилла", "хорек", "ящерица", "змея",
                        "корм", "наполнитель", "туалет", "лоток", "ошейник", "поводок", "намордник",
                        "переноска", "клетка", "аквариум", "террариум", "вольер", "будка", "конура",
                        "домик", "лежанка", "когтеточка", "игрушки", "лакомства", "витамины",
                        "ветеринар", "ветклиника", "прививка", "чип", "паспорт", "родословная",
                        "вязка", "стерилизация", "кастрация", "груминг", "вычесывание", "стрижка"],
            
            # Подарки
            "подарки": ["подарки", "подарок", "день", "рождения", "юбилей", "свадьба", "годовщина",
                       "8 марта", "23 февраля", "новый год", "рождество", "пасха", "валентин",
                       "цветы", "букет", "розы", "тюльпаны", "мимоза", "хризантемы", "гвоздики",
                       "лилии", "орхидеи", "пионы", "ромашки", "подсолнухи", "ирисы", "нарциссы",
                       "конфеты", "коробка", "упаковка", "открытка", "поздравление", "тост"],
            
            # Благотворительность
            "благотворительность": ["благотворительность", "пожертвование", "помощь", "фонд",
                                   "волонтер", "доброволец", "милостыня", "нищий", "безработный"],
            
            # Налоги
            "налоги": ["налоги", "налог", "ндфл", "декларация", "фнс", "налоговая", "штраф",
                      "пени", "сборы", "пошлина", "мс", "транспортный", "имущественный", "земельный"],
            
            # Страхование
            "страхование": ["страхование", "страховка", "осаго", "каско", "дсаго", "ипотека",
                          "жизнь", "здоровье", "имущество", "ответственность", "путешествие",
                          "выезд", "заграница", "виза", "шенген"],
            
            # Связь и интернет
            "связь": ["связь", "интернет", "мобильная", "телефон", "сим", "тариф", "оператор",
                     "мтс", "билайн", "мегафон", "теле2", "йота", "ростелеком", "дом", "триколор",
                     "нтв", "академ", "таттелеком", "эртелеком", "сибирь", "вологда", "архангельск"],
            
            # Доходы
            "зарплата": ["зарплата", "заработная плата", "оклад", "премия", "бонус", 
                        "аванс", "выплата", "вознаграждение", "гонорар", "возмещение",
                        "компенсация", "надбавка", "доплата", "тринадцатая", "отпускные",
                        "больничный", "декретные", "пособие", "алименты", "выплаты"],
            "фриланс": ["фриланс", "подработка", "проект", "заказ", "услуга", "работа",
                       "репетитор", "консультация", "копирайтинг", "дизайн", "программирование",
                       "верстка", "тестирование", "перевод", "транскрибация", "обработка",
                       "фото", "видео", "монтаж", "озвучка", "диктор", "ведущий", "тамада"],
            "инвестиции": ["инвестиции", "дивиденды", "проценты", "вклад", "депозит",
                          "облигации", "акции", "фонды", "пиф", "ифс", "брокер", "трейдинг",
                          "криптовалюта", "биткоин", "эфир", "стейкинг", "фарминг", "кэшбек",
                          "возврат", "налоговый", "вычет", "имущественный", "социальный",
                          "инвестиционный", "продажа", "аренда", "сдача", "найм"],
            "продажа": ["продажа", "продам", "продал", "авито", "юла", "доска", "объявление",
                       "маркетплейс", "озон", "wildberries", "яндекс", "маркет", "мегамаркет",
                       "сделка", "купля", "бартер", "обмен"],
        }
        
        # Фильтруем категории по типу операции
        suitable_categories = [c for c in categories_data if c["is_income"] == is_income]
        
        # Если нет подходящих категорий, возвращаем None
        if not suitable_categories:
            return None
        
        # Создаём обратный маппинг: ключевое слово -> название группы
        keyword_to_group = {}
        for group_name, keywords in semantic_groups.items():
            for keyword in keywords:
                keyword_to_group[keyword] = group_name
        
        # Проверяем, к какой семантической группе относится detected_category
        detected_group = None
        for keyword, group_name in keyword_to_group.items():
            if keyword in detected_lower:
                detected_group = group_name
                break
        
        # Если нашли семантическую группу, ищем категорию пользователя из этой группы
        if detected_group:
            for cat in suitable_categories:
                cat_name_lower = cat["name"].lower().strip()
                # Проверяем, принадлежит ли категория пользователя к той же группе
                for keyword in semantic_groups.get(detected_group, []):
                    if keyword in cat_name_lower:
                        logger.info(f"Семантическое совпадение (группа '{detected_group}'): '{detected_category}' -> '{cat['name']}'")
                        return cat["id"]
        
        # Проверяем частичное совпадение (одно слово содержится в другом)
        detected_words = set(detected_lower.split())
        for cat in suitable_categories:
            cat_name_lower = cat["name"].lower().strip()
            cat_words = set(cat_name_lower.split())
            
            # Проверяем пересечение слов
            if detected_words & cat_words:
                logger.info(f"Частичное совпадение слов: '{detected_category}' -> '{cat['name']}'")
                return cat["id"]
            
            # Проверяем, содержится ли одно в другом
            if detected_lower in cat_name_lower or cat_name_lower in detected_lower:
                logger.info(f"Содержится одно в другом: '{detected_category}' -> '{cat['name']}'")
                return cat["id"]
        
        # Проверяем, содержится ли detected_category в названии категории или наоборот
        for cat in suitable_categories:
            cat_name_lower = cat["name"].lower().strip()
            if detected_lower in cat_name_lower:
                logger.info(f"'{detected_category}' содержится в '{cat['name']}'")
                return cat["id"]
            if cat_name_lower in detected_lower:
                logger.info(f"'{cat['name']}' содержится в '{detected_category}'")
                return cat["id"]
        
        return None

    async def _process_fallback_result(self, result: dict) -> Tuple[bool, str]:
        """
        Обработать результат в формате fallback (обычный JSON-ответ).
        Автоматически записывает транзакцию (устаревший режим).
        """
        if not result.get("amount") or not result.get("transaction_type"):
            return False, "❌ Не удалось определить сумму или тип операции."

        category_id = result.get("category_id")
        category_name = result.get("category_name")
        amount = result["amount"]
        transaction_type = result["transaction_type"]
        comment = result.get("comment")

        if not category_id and category_name:
            is_income = transaction_type == "income"
            tools = LLMTools(self.session, self.user_id)
            create_result = await tools.create_category(category_name, is_income)

            if create_result["success"]:
                category_id = create_result["category_id"]
                logger.info(f"Создана новая категория '{category_name}' (ID={category_id})")
            else:
                return False, f"❌ Категория '{category_name}' не найдена и не создана."

        if not category_id:
            return False, "❌ Не удалось определить категорию. Выберите категорию вручную."

        tools = LLMTools(self.session, self.user_id)

        if transaction_type == "expense":
            trans_result = await tools.add_expense(category_id, amount, comment)
            emoji = "💸"
            type_name = "Расход"
        else:
            trans_result = await tools.add_income(category_id, amount, comment)
            emoji = "💰"
            type_name = "Доход"

        if trans_result["success"]:
            cat = await self.category_repo.get_by_id(category_id)
            return True, (
                f"{emoji} <b>{type_name} записан!</b>\n\n"
                f"📊 Сумма: <b>{amount} ₽</b>\n"
                f"🏷️ Категория: <b>{cat.name if cat else 'N/A'}</b>\n"
                f"📝 Комментарий: <i>{comment or 'нет'}</i>"
            )
        else:
            return False, f"❌ Ошибка: {trans_result['message']}"


def get_transaction_service(session: AsyncSession, user_id: int) -> TransactionService:
    return TransactionService(session, user_id)