"""Обработчик статистики расходов и доходов."""

from aiogram import Router, F, types
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from datetime import datetime, timedelta
from calendar import monthrange
from loguru import logger

from src.database import AsyncSessionLocal
from src.repositories.transaction_repository import TransactionRepository
from src.repositories.category_repository import CategoryRepository
from src.keyboards.stats import get_month_navigation_keyboard, get_stats_period_keyboard
from src.templates import (
    Emoji,
    STATS_TITLE,
    STATS_INCOME,
    STATS_INCOME_DETAIL,
    STATS_EXPENSE,
    STATS_EXPENSE_DETAIL,
    STATS_BALANCE_POSITIVE,
    STATS_BALANCE_NEGATIVE,
    STATS_CATEGORIES_TITLE,
    STATS_CATEGORY_LINE,
    STATS_FUTURE_UNAVAILABLE,
    format_currency,
)

router = Router()


class StatsState(StatesGroup):
    """Состояния для навигации по статистике."""
    viewing = State()


def get_month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    """Получить границы месяца."""
    start_date = datetime(year, month, 1)
    _, last_day = monthrange(year, month)
    end_date = datetime(year, month, last_day, 23, 59, 59)
    return start_date, end_date


def get_previous_month(year: int, month: int) -> tuple[int, int]:
    """Получить предыдущий месяц."""
    if month == 1:
        return year - 1, 12
    return year, month - 1


def get_next_month(year: int, month: int) -> tuple[int, int]:
    """Получить следующий месяц."""
    if month == 12:
        return year + 1, 1
    return year, month + 1


def create_expense_bar(amount: float, max_amount: float, max_bars: int = 10) -> str:
    """Создать текстовую диаграмму для расхода."""
    if max_amount == 0:
        return ""
    bars_count = int((amount / max_amount) * max_bars)
    return "█" * bars_count + "░" * (max_bars - bars_count)


async def get_stats_message(
    user_id: int,
    year: int,
    month: int
) -> tuple[str, types.InlineKeyboardMarkup]:
    """Сформировать сообщение со статистикой."""
    async with AsyncSessionLocal() as session:
        transaction_repo = TransactionRepository(session)
        category_repo = CategoryRepository(session)

        start_date, end_date = get_month_bounds(year, month)

        # Получаем данные
        expenses = await transaction_repo.get_expenses_by_period(user_id, start_date, end_date)
        incomes = await transaction_repo.get_incomes_by_period(user_id, start_date, end_date)
        total_expenses = await transaction_repo.get_total_expenses_by_period(user_id, start_date, end_date)
        total_incomes = await transaction_repo.get_total_incomes_by_period(user_id, start_date, end_date)

        # Группировка расходов по категориям
        expenses_by_category: dict[int, float] = {}
        for expense in expenses:
            cat_id = expense.category_id
            expenses_by_category[cat_id] = expenses_by_category.get(cat_id, 0) + expense.amount

        # Получаем названия категорий пользователя
        categories_data = await category_repo.get_by_user_id(user_id)
        categories_map = {cat.id: cat.name for cat in categories_data}

        # Формируем сообщение
        month_name_ru = {
            1: "Январь", 2: "Февраль", 3: "Март", 4: "Апрель", 5: "Май", 6: "Июнь",
            7: "Июль", 8: "Август", 9: "Сентябрь", 10: "Октябрь", 11: "Ноябрь", 12: "Декабрь"
        }.get(month, "Месяц")

        text = STATS_TITLE.format(
            stats=Emoji.MENU_STATS,
            month_name=month_name_ru,
            year=year
        ) + "\n\n"

        # Доходы
        text += STATS_INCOME.format(income=Emoji.MENU_INCOME, amount=format_currency(total_incomes)) + "\n"
        if incomes:
            text += STATS_INCOME_DETAIL.format(count=len(incomes)) + "\n"

        # Расходы
        text += STATS_EXPENSE.format(expense=Emoji.MENU_EXPENSE, amount=format_currency(total_expenses)) + "\n"
        if expenses:
            text += STATS_EXPENSE_DETAIL.format(count=len(expenses)) + "\n"

        # Баланс
        balance = total_incomes - total_expenses
        if balance >= 0:
            text += STATS_BALANCE_POSITIVE.format(success=Emoji.SUCCESS, amount=format_currency(balance)) + "\n"
        else:
            text += STATS_BALANCE_NEGATIVE.format(warning=Emoji.WARNING, amount=format_currency(balance)) + "\n"

        # Детализация по категориям расходов
        if expenses_by_category:
            text += STATS_CATEGORIES_TITLE.format(list=Emoji.AMOUNT)
            max_amount = max(expenses_by_category.values()) if expenses_by_category else 0

            # Сортируем по убыванию и фильтруем удалённые категории
            sorted_categories = sorted(
                expenses_by_category.items(),
                key=lambda x: x[1],
                reverse=True
            )

            for cat_id, amount in sorted_categories:
                cat_name = categories_map.get(cat_id)
                
                # Пропускаем транзакции с удалёнными категориями
                if cat_name is None:
                    continue
                    
                bar = create_expense_bar(amount, max_amount)
                percentage = (amount / total_expenses * 100) if total_expenses > 0 else 0
                text += STATS_CATEGORY_LINE.format(
                    cat_name=cat_name,
                    bar=bar,
                    amount=format_currency(amount),
                    percentage=percentage
                )

        # Кнопки навигации
        keyboard = get_month_navigation_keyboard(year, month)

        return text, keyboard


@router.message(Command("stats"))
async def cmd_stats(message: Message, state: FSMContext):
    """Обработчик команды /stats - просмотр статистики за текущий месяц."""
    user_id = message.from_user.id
    now = datetime.now()

    text, keyboard = await get_stats_message(user_id, now.year, now.month)

    await state.set_state(StatsState.viewing)
    await state.update_data(current_year=now.year, current_month=now.month)

    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "stats_current")
async def cb_stats_current(callback: CallbackQuery, state: FSMContext):
    """Показать статистику за текущий месяц."""
    user_id = callback.from_user.id
    now = datetime.now()

    text, keyboard = await get_stats_message(user_id, now.year, now.month)

    await state.update_data(current_year=now.year, current_month=now.month)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
        if isinstance(e, (TelegramForbiddenError, TelegramBadRequest)):
            logger.debug(f"Не удалось редактировать сообщение: {e}")
        else:
            logger.error(f"Ошибка при редактировании сообщения статистики: {e}")
    await callback.answer()


@router.callback_query(F.data == "stats_prev_month")
async def cb_stats_prev_month(callback: CallbackQuery, state: FSMContext):
    """Показать статистику за предыдущий месяц."""
    user_id = callback.from_user.id
    data = await state.get_data()
    year = data.get("current_year", datetime.now().year)
    month = data.get("current_month", datetime.now().month)

    prev_year, prev_month = get_previous_month(year, month)

    text, keyboard = await get_stats_message(user_id, prev_year, prev_month)

    await state.update_data(current_year=prev_year, current_month=prev_month)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
        if isinstance(e, (TelegramForbiddenError, TelegramBadRequest)):
            logger.debug(f"Не удалось редактировать сообщение: {e}")
        else:
            logger.error(f"Ошибка при редактировании сообщения статистики: {e}")
    await callback.answer()


@router.callback_query(F.data == "stats_next_month")
async def cb_stats_next_month(callback: CallbackQuery, state: FSMContext):
    """Показать статистику за следующий месяц."""
    user_id = callback.from_user.id
    data = await state.get_data()
    year = data.get("current_year", datetime.now().year)
    month = data.get("current_month", datetime.now().month)

    next_year, next_month = get_next_month(year, month)

    # Не показываем будущие месяцы
    now = datetime.now()
    if next_year > now.year or (next_year == now.year and next_month > now.month):
        await callback.answer(
            STATS_FUTURE_UNAVAILABLE.format(warning=Emoji.WARNING),
            show_alert=True
        )
        return

    text, keyboard = await get_stats_message(user_id, next_year, next_month)

    await state.update_data(current_year=next_year, current_month=next_month)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
        if isinstance(e, (TelegramForbiddenError, TelegramBadRequest)):
            logger.debug(f"Не удалось редактировать сообщение: {e}")
        else:
            logger.error(f"Ошибка при редактировании сообщения статистики: {e}")
    await callback.answer()


@router.callback_query(F.data == "stats_future_locked")
async def cb_stats_future_locked(callback: CallbackQuery):
    """Обработчик для заблокированной кнопки будущего."""
    await callback.answer(
        "🔒 Будущие периоды недоступны",
        show_alert=False
    )
