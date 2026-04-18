"""Обработчик голосовых сообщений."""

from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from aiogram.exceptions import TelegramBadRequest
from loguru import logger

from src.services.whisper_service import get_whisper_service
from src.services.transaction_service import get_transaction_service
from src.services.user_service import get_user_service
from src.repositories.category_repository import CategoryRepository
from src.handlers.categories.states import CategoryStates, TransactionConfirmStates
from src.keyboards.main_menu import get_main_keyboard, get_main_inline_keyboard
from src.keyboards.transaction import get_confirm_transaction_keyboard
from src.templates import (
    Emoji,
    TRANSACTION_VOICE_PROCESSING,
    TRANSACTION_VOICE_RECOGNIZED,
    TRANSACTION_NOT_RECOGNIZED,
    TRANSACTION_CONFIRM_TITLE,
    TRANSACTION_CONFIRM_DETAILS,
    ERROR_AUDIO_NOT_SUPPORTED,
)
from src.exceptions import handle_errors

router = Router()


@router.message(F.voice)
async def handle_voice(
    message: Message,
    session: AsyncSession,
    state: FSMContext
):
    """Обработчик голосовых сообщений."""
    logger.info(f"🎤 Получено голосовое сообщение от user_id={message.from_user.id}")
    
    # Загружаем модель Whisper при первом запуске
    whisper_service = get_whisper_service()

    # Скачиваем голосовое сообщение
    file = await message.bot.get_file(file_id=message.voice.file_id)
    file_io = await message.bot.download_file(file.file_path)
    audio_bytes = file_io.read()
    
    logger.info(f"📊 Размер аудио: {len(audio_bytes)} байт, duration={message.voice.duration}сек")

    # Отправляем сообщение о начале обработки
    try:
        processing_msg = await message.answer(
            TRANSACTION_VOICE_PROCESSING.format(voice=Emoji.VOICE)
        )
    except TelegramBadRequest as e:
        logger.error(f"❌ Не удалось отправить сообщение о обработке: {e}")
        return

    # Транскрибируем
    logger.info("🔄 Начинаем транскрибацию...")
    text = await whisper_service.transcribe_bytes(audio_bytes)
    logger.info(f"📝 Результат транскрибации: '{text}'")

    if not text:
        logger.warning("⚠️ Whisper не распознал текст")
        try:
            await processing_msg.delete()
        except TelegramBadRequest:
            pass
        await message.answer(
            "❌ Не удалось распознать голосовое сообщение.\n\n"
            "Попробуйте отправить ещё раз или напишите текстом.",
            reply_markup=get_main_keyboard()
        )
        return

    # Показываем распознанный текст
    try:
        await processing_msg.edit_text(
            TRANSACTION_VOICE_RECOGNIZED.format(text=text)
        )
    except TelegramBadRequest:
        await message.answer(
            TRANSACTION_VOICE_RECOGNIZED.format(text=text)
        )

    # Обрабатываем текст через LLM
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )

    logger.info(f"🔄 Отправляем текст на анализ в LLM...")
    transaction_service = get_transaction_service(session, user.id)
    success, data, response_text = await transaction_service.analyze_text(text)
    logger.info(f"📊 Результат анализа LLM: success={success}, data={data}")

    if not success:
        logger.warning("❌ LLM не распознал транзакцию")
        try:
            await processing_msg.delete()
        except TelegramBadRequest:
            pass
        await message.answer(
            TRANSACTION_NOT_RECOGNIZED.format(error=Emoji.ERROR),
            reply_markup=get_main_keyboard(),
            parse_mode="HTML"
        )
        return

    # Если данные получены - запрашиваем подтверждение
    if data:
        logger.info("✅ Данные получены, запрашиваем подтверждение")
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
    logger.info("✅ Транзакция записана автоматически")
    try:
        await processing_msg.delete()
    except TelegramBadRequest:
        pass
    await message.answer(
        response_text,
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )


@router.message(F.audio)
async def handle_audio(message: Message):
    """Обработчик аудиофайлов (не голосовых сообщений)."""
    await message.answer(
        ERROR_AUDIO_NOT_SUPPORTED.format(info=Emoji.INFO),
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )
