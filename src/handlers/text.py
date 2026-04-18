"""Обработчик текстовых сообщений о расходах и доходах."""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from aiogram.exceptions import TelegramBadRequest
from loguru import logger

from src.services.transaction_service import get_transaction_service
from src.services.user_service import get_user_service
from src.repositories.category_repository import CategoryRepository
from src.handlers.categories.states import CategoryStates, TransactionConfirmStates
from src.keyboards.main_menu import get_main_keyboard, get_main_inline_keyboard
from src.keyboards.transaction import (
    get_confirm_transaction_keyboard,
    get_category_select_keyboard,
)
from src.templates import (
    Emoji,
    TRANSACTION_ANALYZING,
    TRANSACTION_NOT_RECOGNIZED,
    TRANSACTION_CONFIRM_TITLE,
    TRANSACTION_CONFIRM_DETAILS,
    TRANSACTION_CANCELLED,
    TRANSACTION_OPERATION_CANCELLED,
    TRANSACTION_NO_CATEGORIES,
)
from src.exceptions import handle_errors

router = Router()


@router.message(F.text)
async def handle_text_transaction(
    message: Message,
    session: AsyncSession,
    state: FSMContext
):
    """Обработчик текстовых сообщений о расходах и доходах."""
    text = message.text.strip()
    
    # Логирование для отладки
    logger.info(f"📝 Получено сообщение: '{text}' от user_id={message.from_user.id}")

    # Игнорируем команды
    if text.startswith("/"):
        logger.debug("❌ Это команда (начинается с /)")
        return

    # Игнорируем короткие сообщения
    if len(text) < 3:
        logger.debug("❌ Сообщение слишком короткое")
        return

    # Игнорируем кнопки меню
    menu_buttons = {
        "💰 Доход",
        "💸 Расход",
        "📊 Статистика",
        "🏷️ Категории",
        "📖 Помощь",
        "📝 Записать трату",
        "🔙 Назад",
        "❌ Отмена",
        "➕ Добавить категорию",
        "🗑️ Удалить категорию",
        "✏️ Изменить категорию",
    }

    if text in menu_buttons:
        logger.debug(f"❌ Это кнопка меню: {text}")
        return
    
    logger.info(f"✅ Обрабатываем как транзакцию...")

    # Получаем или создаём пользователя через сервис
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )

    transaction_service = get_transaction_service(session, user.id)

    try:
        logger.info("🔄 Отправляем запрос к GigaChat...")
        processing_msg = await message.answer(TRANSACTION_ANALYZING.format(processing=Emoji.PROCESSING))
    except TelegramBadRequest as e:
        logger.error(f"❌ Ошибка отправки сообщения: {e}")
        return

    # Анализируем текст через LLM
    success, data, response_text = await transaction_service.analyze_text(text)

    logger.info(f"📊 Результат анализа: success={success}, data={data}")

    if not success:
        logger.warning("❌ GigaChat не распознал транзакцию")
        try:
            await processing_msg.edit_text(
                TRANSACTION_NOT_RECOGNIZED.format(error=Emoji.ERROR),
                parse_mode="HTML"
            )
        except TelegramBadRequest:
            await message.answer(
                TRANSACTION_NOT_RECOGNIZED.format(error=Emoji.ERROR),
                reply_markup=get_main_keyboard(),
                parse_mode="HTML"
            )
        return

    # Если транзакция уже записана автоматически (data=None, но success=True)
    if data is None and success:
        logger.info("✅ Транзакция записана автоматически")
        try:
            await processing_msg.edit_text(
                response_text,
                parse_mode="HTML"
            )
        except TelegramBadRequest:
            await message.answer(
                response_text,
                reply_markup=get_main_keyboard(),
                parse_mode="HTML"
            )
        return

    # Если данные получены - запрашиваем подтверждение
    if data:
        await state.set_state(TransactionConfirmStates.waiting_confirmation)
        await state.update_data(pending_transaction=data)

        emoji = Emoji.MENU_INCOME if data["transaction_type"] == "income" else Emoji.MENU_EXPENSE
        type_text = "Доход" if data["transaction_type"] == "income" else "Расход"
        comment_text = data.get("comment") or "нет"

        confirm_text = (
            TRANSACTION_CONFIRM_TITLE.format(emoji=emoji) + "\n\n" +
            TRANSACTION_CONFIRM_DETAILS.format(
                amount_value=data["amount"],
                category_name=data["category_name"],
                type_text=type_text,
                comment_text=comment_text
            )
        )

        try:
            await processing_msg.edit_text(
                confirm_text,
                reply_markup=get_confirm_transaction_keyboard(data),
                parse_mode="HTML"
            )
        except TelegramBadRequest:
            await message.answer(
                confirm_text,
                reply_markup=get_confirm_transaction_keyboard(data),
                parse_mode="HTML"
            )
        return

    # Если транзакция уже записана (автоматический режим)
    try:
        await processing_msg.edit_text(
            response_text,
            reply_markup=get_main_keyboard(),
            parse_mode="HTML"
        )
    except TelegramBadRequest:
        await message.answer(
            response_text,
            reply_markup=get_main_keyboard(),
            parse_mode="HTML"
        )


@router.callback_query(F.data == "trans_confirm_yes")
async def confirm_transaction_yes(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext
):
    """Подтверждение транзакции."""
    data = await state.get_data()
    pending = data.get("pending_transaction")

    if not pending:
        await callback.answer("❌ Данные транзакции не найдены", show_alert=True)
        return

    transaction_service = get_transaction_service(session, callback.from_user.id)

    success, message_text = await transaction_service.confirm_transaction(
        amount=pending["amount"],
        category_id=pending["category_id"],
        transaction_type=pending["transaction_type"],
        comment=pending.get("comment"),
    )

    await state.clear()

    await callback.message.edit_text(
        message_text,
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )

    await callback.answer()


@router.callback_query(F.data == "trans_confirm_no")
async def confirm_transaction_no(
    callback: CallbackQuery,
    state: FSMContext
):
    """Отмена транзакции."""
    await state.clear()
    await callback.message.edit_text(
        TRANSACTION_CANCELLED.format(cancel=Emoji.CANCEL),
        reply_markup=get_main_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "trans_change_category")
async def change_category(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext
):
    """Изменение категории для транзакции."""
    data = await state.get_data()
    pending = data.get("pending_transaction")

    if not pending:
        await callback.answer("❌ Данные транзакции не найдены", show_alert=True)
        return

    category_repo = CategoryRepository(session)
    categories = await category_repo.get_by_user_id(callback.from_user.id)

    await state.set_state(TransactionConfirmStates.waiting_category_select)

    await callback.message.edit_text(
        f"{Emoji.CATEGORY} <b>Выберите категорию:</b>",
        reply_markup=get_category_select_keyboard(categories, pending["transaction_type"]),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("trans_cat_select_"))
async def category_selected(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext
):
    """Выбор категории для транзакции."""
    category_id = int(callback.data.split("_")[-1])

    data = await state.get_data()
    pending = data.get("pending_transaction")

    if not pending:
        await callback.answer("❌ Данные транзакции не найдены", show_alert=True)
        return

    category_repo = CategoryRepository(session)
    category = await category_repo.get_by_id(category_id)

    if not category:
        await callback.answer("❌ Категория не найдена", show_alert=True)
        return

    # Обновляем данные транзакции
    pending["category_id"] = category_id
    pending["category_name"] = category.name
    await state.update_data(pending_transaction=pending)
    await state.set_state(TransactionConfirmStates.waiting_confirmation)

    emoji = Emoji.MENU_INCOME if pending["transaction_type"] == "income" else Emoji.MENU_EXPENSE
    type_text = "Доход" if pending["transaction_type"] == "income" else "Расход"
    comment_text = pending.get("comment") or "нет"

    confirm_text = (
        TRANSACTION_CONFIRM_TITLE.format(emoji=emoji) + "\n\n" +
        TRANSACTION_CONFIRM_DETAILS.format(
            amount_value=pending["amount"],
            category_name=category.name,
            type_text=type_text,
            comment_text=comment_text
        )
    )

    await callback.message.edit_text(
        confirm_text,
        reply_markup=get_confirm_transaction_keyboard(pending),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "trans_cancel")
async def cancel_transaction(
    callback: CallbackQuery,
    state: FSMContext
):
    """Отмена операции с транзакцией."""
    await state.clear()
    await callback.message.edit_text(
        TRANSACTION_OPERATION_CANCELLED.format(cancel=Emoji.CANCEL),
        reply_markup=get_main_inline_keyboard(),
    )
    await callback.answer()
