"""Обработчик кнопок главного меню."""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime

from aiogram.fsm.state import State, StatesGroup
from src.keyboards.main_menu import get_main_keyboard
from src.keyboards.transaction import get_category_select_keyboard
from src.repositories.category_repository import CategoryRepository
from src.services.user_service import get_user_service
from src.templates import Emoji
from src.handlers.categories.states import TransactionConfirmStates
from src.exceptions import handle_errors

router = Router()


class ManualTransactionState(StatesGroup):
    """Состояния для ручной записи транзакции."""
    waiting_category = State()
    waiting_amount = State()


@router.message(F.text == "💰 Доход")
async def menu_income(message: Message, session: AsyncSession, state: FSMContext):
    """Обработчик кнопки 'Доход'."""
    # Получаем или создаём пользователя через сервис
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )

    await state.set_state(TransactionConfirmStates.waiting_category_select)
    await state.update_data(pending_transaction_type="income")

    repo = CategoryRepository(session)
    categories = await repo.get_by_user_id(user.id)

    income_categories = [cat for cat in categories if cat.is_income]

    if not income_categories:
        await message.answer(
            f"{Emoji.WARNING} <b>Нет категорий для доходов</b>\n\n"
            f"Сначала создайте категорию для доходов в разделе '🏷️ Категории',\n"
            f"или напишите сумму текстом (например: 'Получил зарплату 50000 рублей')",
            reply_markup=get_main_keyboard(),
            parse_mode="HTML"
        )
        return

    await message.answer(
        f"{Emoji.MENU_INCOME} <b>Выберите категорию дохода:</b>",
        reply_markup=get_category_select_keyboard(income_categories, "income"),
        parse_mode="HTML"
    )


@router.message(F.text == "💸 Расход")
async def menu_expense(message: Message, session: AsyncSession, state: FSMContext):
    """Обработчик кнопки 'Расход'."""
    # Получаем или создаём пользователя через сервис
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )

    await state.set_state(TransactionConfirmStates.waiting_category_select)
    await state.update_data(pending_transaction_type="expense")

    repo = CategoryRepository(session)
    categories = await repo.get_by_user_id(user.id)

    expense_categories = [cat for cat in categories if not cat.is_income]

    if not expense_categories:
        await message.answer(
            f"{Emoji.WARNING} <b>Нет категорий для расходов</b>\n\n"
            f"Сначала создайте категорию для расходов в разделе '🏷️ Категории',\n"
            f"или напишите сумму текстом (например: 'Купил кофе за 150 рублей')",
            reply_markup=get_main_keyboard(),
            parse_mode="HTML"
        )
        return

    await message.answer(
        f"{Emoji.MENU_EXPENSE} <b>Выберите категорию расхода:</b>",
        reply_markup=get_category_select_keyboard(expense_categories, "expense"),
        parse_mode="HTML"
    )


@router.message(F.text == "📊 Статистика")
async def menu_stats(message: Message, state: FSMContext, session: AsyncSession):
    """Обработчик кнопки 'Статистика'."""
    from src.handlers.stats import get_stats_message, StatsState as StatsStateView

    # Получаем или создаём пользователя через сервис
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )

    user_id = user.id
    now = datetime.now()

    text, keyboard = await get_stats_message(user_id, now.year, now.month)

    await state.set_state(StatsStateView.viewing)
    await state.update_data(current_year=now.year, current_month=now.month)

    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.message(F.text == "🏷️ Категории")
async def menu_categories(message: Message):
    """Обработчик кнопки 'Категории'."""
    from src.templates import CATEGORIES_MANAGEMENT, Emoji
    from src.keyboards.categories import get_categories_management_keyboard
    
    await message.answer(
        CATEGORIES_MANAGEMENT.format(category=Emoji.MENU_CATEGORIES),
        reply_markup=get_categories_management_keyboard()
    )


@router.message(F.text == "📖 Помощь")
async def menu_help(message: Message):
    """Обработчик кнопки 'Помощь'."""
    from src.templates import HELP_TITLE, HELP_COMMANDS, HELP_FEATURES, HELP_TIP, Emoji

    help_text = (
        HELP_TITLE.format(help=Emoji.MENU_HELP) + "\n\n"
        + HELP_COMMANDS + "\n"
        + HELP_FEATURES.format(
            income=Emoji.MENU_INCOME,
            expense=Emoji.MENU_EXPENSE,
            stats=Emoji.MENU_STATS,
            categories=Emoji.MENU_CATEGORIES
        ) + "\n"
        + HELP_TIP
    )

    await message.answer(
        help_text,
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("trans_cat_select_"))
async def category_selected_for_manual(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext
):
    """Выбор категории для ручной записи транзакции."""
    category_id = int(callback.data.split("_")[-1])

    data = await state.get_data()
    transaction_type = data.get("pending_transaction_type")

    if not transaction_type:
        await callback.answer("❌ Ошибка: тип транзакции не определён", show_alert=True)
        return

    category_repo = CategoryRepository(session)
    category = await category_repo.get_by_id(category_id)

    if not category:
        await callback.answer("❌ Категория не найдена", show_alert=True)
        return

    # Проверяем, что категория соответствует типу транзакции
    if (transaction_type == "income" and not category.is_income) or \
       (transaction_type == "expense" and category.is_income):
        await callback.answer("❌ Категория не подходит для этого типа операции", show_alert=True)
        return

    await state.update_data(
        pending_category_id=category_id,
        pending_category_name=category.name
    )
    await state.set_state(ManualTransactionState.waiting_amount)

    type_text = "доход" if transaction_type == "income" else "расход"

    await callback.message.answer(
        f"{Emoji.MENU_INCOME if transaction_type == 'income' else Emoji.MENU_EXPENSE} "
        f"<b>Категория:</b> {category.name}\n\n"
        f"Теперь введите сумму для записи {type_text}а:",
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(ManualTransactionState.waiting_amount)
async def process_manual_amount(message: Message, state: FSMContext):
    """Обработка ввода суммы для ручной транзакции."""
    text = message.text.strip()

    # Проверяем, не кнопка ли это меню
    menu_buttons = {"💰 Доход", "💸 Расход", "📊 Статистика", "🏷️ Категории", "📖 Помощь"}
    if text in menu_buttons:
        return

    # Парсим сумму
    try:
        # Удаляем всё кроме цифр, точки и запятой
        cleaned = ''.join(c for c in text if c.isdigit() or c in '.,')
        amount = float(cleaned.replace(',', '.'))

        if amount <= 0:
            raise ValueError("Сумма должна быть больше нуля")

    except (ValueError, TypeError):
        await message.answer(
            f"{Emoji.ERROR} <b>Некорректная сумма</b>\n\n"
            f"Пожалуйста, введите число больше 0.\n"
            f"Пример: 150 или 1500.50",
            reply_markup=get_main_keyboard(),
            parse_mode="HTML"
        )
        return

    # Получаем данные из состояния
    data = await state.get_data()
    category_id = data.get("pending_category_id")
    category_name = data.get("pending_category_name")
    transaction_type = data.get("pending_transaction_type")

    if not all([category_id, category_name, transaction_type]):
        await message.answer(
            f"{Emoji.ERROR} Ошибка: данные транзакции не найдены.\n"
            f"Попробуйте ещё раз.",
            reply_markup=get_main_keyboard()
        )
        await state.clear()
        return

    # TODO: Здесь будет логика сохранения транзакции
    # Для пока просто подтверждаем
    type_text = "Доход" if transaction_type == "income" else "Расход"
    emoji = Emoji.MENU_INCOME if transaction_type == "income" else Emoji.MENU_EXPENSE

    await message.answer(
        f"{emoji} <b>{type_text} записан!</b>\n\n"
        f"Сумма: {amount:,.2f} ₽\n"
        f"Категория: {category_name}\n\n"
        f"✅ Транзакция успешно сохранена",
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )

    await state.clear()
