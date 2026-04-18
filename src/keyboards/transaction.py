"""Клавиатуры для транзакций."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from typing import Optional


def get_confirm_transaction_keyboard(data: dict) -> InlineKeyboardMarkup:
    """
    Клавиатура подтверждения транзакции.

    Args:
        data: Данные транзакции

    Returns:
        InlineKeyboardMarkup с кнопками подтверждения
    """
    keyboard = [
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data="trans_confirm_yes"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="trans_confirm_no")
        ],
        [
            InlineKeyboardButton(text="🏷️ Изменить категорию", callback_data="trans_change_category")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_category_select_keyboard(
    categories: list,
    transaction_type: str
) -> InlineKeyboardMarkup:
    """
    Клавиатура выбора категории для транзакции.

    Args:
        categories: Список категорий
        transaction_type: Тип транзакции ("expense" или "income")

    Returns:
        InlineKeyboardMarkup с категориями
    """
    keyboard = []

    # Фильтруем категории по типу транзакции
    filtered = [
        cat for cat in categories
        if (transaction_type == "income" and cat.is_income) or
           (transaction_type == "expense" and not cat.is_income)
    ]

    for cat in filtered:
        emoji = "💰" if cat.is_income else "💸"
        keyboard.append([
            InlineKeyboardButton(
                text=f"{emoji} {cat.name}",
                callback_data=f"trans_cat_select_{cat.id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="trans_cancel")
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_manual_entry_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для ручного ввода транзакции."""
    keyboard = [
        [
            InlineKeyboardButton(text="💰 Доход", callback_data="trans_manual_income"),
            InlineKeyboardButton(text="💸 Расход", callback_data="trans_manual_expense")
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="trans_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
