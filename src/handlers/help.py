"""Обработчик команды /help."""

from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command

from src.keyboards.main_menu import get_main_keyboard
from src.templates import (
    Emoji,
    HELP_TITLE,
    HELP_COMMANDS,
    HELP_FEATURES,
    HELP_TIP,
)

router = Router()


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Обработчик команды /help."""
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
