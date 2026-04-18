"""Keyboards for category management."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, KeyboardButton, ReplyKeyboardMarkup


def get_category_type_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for selecting category type."""
    keyboard = [
        [
            InlineKeyboardButton(text="💸 Расход", callback_data="cat_type_expense"),
            InlineKeyboardButton(text="💰 Доход", callback_data="cat_type_income")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_categories_list_keyboard(
    categories: list,
    action: str,
    page: int = 0,
    page_size: int = 10
) -> InlineKeyboardMarkup:
    """
    Keyboard with categories list for action with pagination.

    Args:
        categories: Список категорий
        action: Действие ("edit" или "delete")
        page: Текущая страница (0-based)
        page_size: Количество категорий на странице
    """
    callback_prefix = "cat_edit" if action == "edit" else "cat_delete"
    total_pages = (len(categories) + page_size - 1) // page_size if categories else 1

    #确保 page в допустимых пределах
    page = max(0, min(page, total_pages - 1))

    # Получаем категории для текущей страницы
    start_idx = page * page_size
    end_idx = start_idx + page_size
    page_categories = categories[start_idx:end_idx]

    keyboard = []

    # Добавляем кнопки категорий
    for cat in page_categories:
        type_emoji = "💰" if cat.is_income else "💸"
        keyboard.append([
            InlineKeyboardButton(
                text=f"{type_emoji} {cat.name}",
                callback_data=f"{callback_prefix}_{cat.id}"
            )
        ])

    # Добавляем навигацию, если страниц больше одной
    if total_pages > 1:
        nav_row = []

        # Кнопка "Назад"
        if page > 0:
            nav_row.append(InlineKeyboardButton(
                text="◀️ Назад",
                callback_data=f"cat_{action}_page_{page - 1}"
            ))

        # Кнопка "Вперёд"
        if page < total_pages - 1:
            nav_row.append(InlineKeyboardButton(
                text="Вперёд ▶️",
                callback_data=f"cat_{action}_page_{page + 1}"
            ))

        if nav_row:
            keyboard.append(nav_row)

    # Кнопка "Отмена"
    keyboard.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cat_cancel")])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_confirm_delete_keyboard(category_id: int) -> InlineKeyboardMarkup:
    """Keyboard for confirming deletion."""
    keyboard = [
        [
            InlineKeyboardButton(text="✅ Удалить", callback_data=f"cat_delete_confirm_{category_id}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="cat_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_categories_management_keyboard() -> ReplyKeyboardMarkup:
    """Categories management keyboard."""
    keyboard = [
        [KeyboardButton(text="➕ Добавить категорию")],
        [KeyboardButton(text="✏️ Редактировать категорию")],
        [KeyboardButton(text="🗑️ Удалить категорию")],
        [KeyboardButton(text="🔙 Назад")]
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def get_cancel_keyboard() -> ReplyKeyboardMarkup:
    """Cancel keyboard."""
    keyboard = [[KeyboardButton(text="❌ Отмена")]]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)
