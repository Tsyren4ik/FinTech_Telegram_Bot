"""Клавиатуры для статистики."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime


def get_month_navigation_keyboard(year: int, month: int) -> InlineKeyboardMarkup:
    """Клавиатура навигации по месяцам."""
    now = datetime.now()

    # Кнопка "Назад" - всегда доступна
    prev_btn = InlineKeyboardButton(
        text="◀️ Назад",
        callback_data="stats_prev_month"
    )

    # Кнопка "Вперёд" - неактивна для текущего месяца
    is_current_month = (year == now.year and month == now.month)
    next_btn = InlineKeyboardButton(
        text="Вперёд ▶️",
        callback_data="stats_next_month"
    )
    if is_current_month:
        next_btn.callback_data = "stats_future_locked"

    # Кнопка "Текущий месяц"
    current_btn = InlineKeyboardButton(
        text="📅 Текущий",
        callback_data="stats_current"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [prev_btn, current_btn, next_btn]
        ]
    )

    return keyboard


def get_stats_period_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура выбора периода (для будущего расширения)."""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="За неделю", callback_data="stats_week"),
                InlineKeyboardButton(text="За месяц", callback_data="stats_month")
            ],
            [
                InlineKeyboardButton(text="За год", callback_data="stats_year"),
                InlineKeyboardButton(text="Все время", callback_data="stats_all")
            ]
        ]
    )
    return keyboard
