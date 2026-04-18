"""Главное меню бота."""

from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def get_main_keyboard() -> ReplyKeyboardMarkup:
    """Создать клавиатуру главного меню."""
    keyboard = [
        [KeyboardButton(text="💰 Доход"), KeyboardButton(text="💸 Расход")],
        [KeyboardButton(text="📊 Статистика"), KeyboardButton(text="🏷️ Категории")],
        [KeyboardButton(text="📖 Помощь")]
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True, one_time_keyboard=False)


def get_main_inline_keyboard() -> InlineKeyboardMarkup:
    """Создать inline-версию клавиатуры главного меню."""
    keyboard = [
        [InlineKeyboardButton(text="💰 Доход", callback_data="main_income")],
        [InlineKeyboardButton(text="💸 Расход", callback_data="main_expense")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="main_stats")],
        [InlineKeyboardButton(text="🏷️ Категории", callback_data="main_categories")],
        [InlineKeyboardButton(text="📖 Помощь", callback_data="main_help")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
