"""
Шаблоны сообщений бота.

Все текстовые сообщения собраны в одном месте для удобства редактирования.
Стиль: деловой, лаконичный, с умеренным использованием эмодзи.
"""

# =============================================================================
# ЭМОДЗИ
# =============================================================================

class Emoji:
    """Набор эмодзи для интерфейса."""
    
    # Основное меню
    MENU_INCOME = "💰"
    MENU_EXPENSE = "💸"
    MENU_STATS = "📊"
    MENU_CATEGORIES = "🏷️"
    MENU_HELP = "📖"
    
    # Статусы
    SUCCESS = "✅"
    ERROR = "❌"
    WARNING = "⚠️"
    INFO = "ℹ️"
    
    # Навигация
    BACK = "🔙"
    CANCEL = "❌"
    CONFIRM = "✅"
    EDIT = "✏️"
    DELETE = "🗑️"
    ADD = "➕"
    
    # Транзакции
    TRANSACTION = "📝"
    COMMENT = "💬"
    AMOUNT = "📊"
    CATEGORY = "🏷️"
    
    # Процессы
    PROCESSING = "🔄"
    VOICE = "🎤"
    SEARCH = "🔍"
    CLOCK = "⏳"
    LIST = "📋"


# =============================================================================
# ПРИВЕТСТВИЕ И СТАРТ
# =============================================================================

START_MESSAGE = """
<b>Добро пожаловать в финансовый ассистент!</b>

Бот для учёта расходов и доходов.

<b>Возможности:</b>
• Запись расходов и доходов
• Анализ трат по категориям
• Статистика за любой период

Выберите действие в меню:
"""

START_TUTORIAL_STEP_1 = """
<b>🎯 Шаг 1 из 4: Главное меню</b>

Используйте кнопки для навигации:

{income} <b>Доход</b> — записать поступление
{expense} <b>Расход</b> — записать трату
{stats} <b>Статистика</b> — просмотр отчётов
{categories} <b>Категории</b> — управление категориями

💡 <b>Совет:</b> Можно отправить голосовое или текстовое сообщение с деталями транзакции — бот автоматически распознает данные.

<i>Нажмите «Далее» для продолжения.</i>
""".format(
    income=Emoji.MENU_INCOME,
    expense=Emoji.MENU_EXPENSE,
    stats=Emoji.MENU_STATS,
    categories=Emoji.MENU_CATEGORIES
)

START_TUTORIAL_STEP_2 = """
<b>📝 Шаг 2 из 4: Запись транзакции</b>

Отправьте сообщение в формате:
<i>«Купил кофе за 350₽»</i> или <i>«Получил зарплату 50000»</i>

Бот определит:
• Сумму
• Категорию
• Тип операции
• Комментарий

Перед записью потребуется подтверждение.

<i>Нажмите «Далее» для продолжения.</i>
"""

START_TUTORIAL_STEP_3 = """
<b>🏷️ Шаг 3 из 4: Категории</b>

Создавайте свои категории учёта:
• Продукты, Транспорт, Развлечения
• Зарплата, Фриланс, Инвестиции

Бот предложит стандартные категории при первом запуске.

<i>Нажмите «Далее» для продолжения.</i>
"""

START_TUTORIAL_STEP_4 = """
<b>📊 Шаг 4 из 4: Статистика</b>

Просматривайте отчёты:
• Доходы и расходы за месяц
• Баланс
• Детализация по категориям

Используйте навигацию для выбора периода.

<b>Готово!</b> Теперь вы знаете все возможности бота.

<i>Нажмите «Начать работу» для запуска.</i>
"""

TUTORIAL_COMPLETE = """
<b>✅ Туториал завершён!</b>

Теперь вы готовы к работе.
Выберите действие в главном меню.
"""


# =============================================================================
# ТРАНСАКЦИИ
# =============================================================================

TRANSACTION_ANALYZING = "{processing} Анализирую сообщение..."
TRANSACTION_VOICE_PROCESSING = "{voice} Распознаю голосовое сообщение..."
TRANSACTION_VOICE_RECOGNIZED = "📝 Распознано:\n<i>{text}</i>\n\nОбрабатываю..."

TRANSACTION_CONFIRM_TITLE = "{emoji} <b>Подтвердите транзакцию:</b>"

TRANSACTION_CONFIRM_DETAILS = """
{amount} Сумма: <b>{amount_value} ₽</b>
{category} Категория: <b>{category_name}</b>
{type} Тип: <i>{type_text}</i>
{comment} Комментарий: <i>{comment_text}</i>

Выберите действие:
""".format(
    amount=Emoji.AMOUNT,
    category=Emoji.CATEGORY,
    type=Emoji.TRANSACTION,
    comment=Emoji.COMMENT,
    amount_value="{amount_value}",
    category_name="{category_name}",
    type_text="{type_text}",
    comment_text="{comment_text}"
)

TRANSACTION_SUCCESS = """
{emoji} <b>{type_name} записан!</b>

{amount_emoji} Сумма: <b>{amount} ₽</b>
{category_emoji} Категория: <b>{category_name}</b>
{comment_emoji} Комментарий: <i>{comment}</i>
""".format(
    emoji=Emoji.SUCCESS,
    amount_emoji=Emoji.AMOUNT,
    category_emoji=Emoji.CATEGORY,
    comment_emoji=Emoji.COMMENT,
    type_name="{type_name}",
    amount="{amount}",
    category_name="{category_name}",
    comment="{comment}"
)

TRANSACTION_CANCELLED = "{cancel} Транзакция отменена"
TRANSACTION_OPERATION_CANCELLED = "{cancel} Отменено"

TRANSACTION_NO_CATEGORIES = """
{warning} Сначала создайте категории для учёта.

Перейдите в раздел {categories} <b>Категории</b> и добавьте нужные.
""".format(warning=Emoji.WARNING, categories=Emoji.MENU_CATEGORIES)

TRANSACTION_NOT_RECOGNIZED = """
{error} Не удалось распознать транзакцию.

Попробуйте сформулировать иначе:
<i>«Купил кофе за 350₽»</i> или <i>«Получил зарплату 50000»</i>
""".format(error=Emoji.ERROR)

TRANSACTION_CATEGORY_NOT_FOUND = "{error} Не удалось определить категорию."
TRANSACTION_AMOUNT_NOT_FOUND = "{error} Не удалось определить сумму или тип операции."


# =============================================================================
# КАТЕГОРИИ
# =============================================================================

CATEGORIES_MANAGEMENT = "{category} Управление категориями\n\nВыберите действие:"

CATEGORY_CREATED = "{success} Категория <b>{name}</b> создана ({type_text})"
CATEGORY_UPDATED = "{success} Категория переименована в <b>{name}</b>"
CATEGORY_DELETED = "{success} Категория <b>{name}</b> удалена"

CATEGORY_CANCELLED = "{cancel} Отменено"

CATEGORY_MIN_LENGTH = "{error} Минимум 2 символа"
CATEGORY_MAX_LENGTH = "{error} Максимум 50 символов"
CATEGORY_EXISTS = "{error} Категория с таким названием уже существует"

CATEGORY_SELECT = "{category} <b>Выберите категорию:</b>"
CATEGORY_DELETE_CONFIRM = "Вы уверены? Это действие нельзя отменить."


# =============================================================================
# СТАТИСТИКА
# =============================================================================

STATS_TITLE = "{stats} <b>Статистика за {month_name} {year}</b>"

STATS_INCOME = "{income} <b>Доходы:</b> {amount}"
STATS_INCOME_DETAIL = "   (транзакций: {count})"

STATS_EXPENSE = "{expense} <b>Расходы:</b> {amount}"
STATS_EXPENSE_DETAIL = "   (транзакций: {count})"

STATS_BALANCE_POSITIVE = "{success} <b>Баланс:</b> +{amount}"
STATS_BALANCE_NEGATIVE = "{warning} <b>Баланс:</b> {amount}"

STATS_CATEGORIES_TITLE = "\n{list} <b>Расходы по категориям:</b>"
STATS_CATEGORY_LINE = "\n{cat_name}\n  {bar} {amount} ({percentage:.1f}%)"

STATS_NO_DATA = "{info} Нет данных за выбранный период"
STATS_FUTURE_UNAVAILABLE = "{warning} Будущие периоды недоступны"


# =============================================================================
# ПОМОЩЬ
# =============================================================================

HELP_TITLE = "{help} <b>Справка</b>"

HELP_COMMANDS = """
<b>Команды:</b>
/start — Запустить бота
/help — Эта справка
/stats — Статистика за месяц
/categories — Управление категориями
"""

HELP_FEATURES = """
<b>Возможности:</b>
{income} Учёт доходов — фиксируйте поступления
{expense} Учёт расходов — записывайте траты
{stats} Статистика — анализируйте финансы
{categories} Категории — управляйте списком
"""

HELP_TIP = """
💡 <b>Совет:</b> Отправьте голосовое или текстовое сообщение с информацией о транзакции — бот автоматически запишет данные.
""".format()


# =============================================================================
# ОШИБКИ
# =============================================================================

ERROR_GENERIC = "{error} Произошла ошибка: {details}"
ERROR_API_UNAVAILABLE = "{error} Сервис временно недоступен. Повторите позже."
ERROR_RATE_LIMIT = "{warning} Слишком много запросов. Подождите немного."
ERROR_AUDIO_NOT_SUPPORTED = """
{info} Аудиофайлы не поддерживаются.

Отправьте голосовое сообщение или напишите текстом.
"""


# =============================================================================
# НАВИГАЦИЯ
# =============================================================================

BACK_TO_MENU = "Возврат в главное меню"
BACK_TO_CATEGORIES = "Возврат к категориям"
NEXT_STEP = "Далее"
PREV_STEP = "Назад"
START_WORK = "Начать работу"


# =============================================================================
# ФОРМАТИРОВАНИЕ
# =============================================================================

def format_currency(amount: float) -> str:
    """Форматировать сумму как валюту."""
    return f"{amount:,.2f} ₽"


def format_category_type(is_income: bool) -> str:
    """Форматировать тип категории."""
    return "Доход" if is_income else "Расход"
