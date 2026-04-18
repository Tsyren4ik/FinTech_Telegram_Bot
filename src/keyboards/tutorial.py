"""Клавиатуры для туториала."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_tutorial_keyboard(step: int = 1, total: int = 4) -> InlineKeyboardMarkup:
    """
    Клавиатура для навигации по туториалу.
    
    Args:
        step: Текущий шаг (1-4)
        total: Всего шагов
    
    Returns:
        InlineKeyboardMarkup с кнопками навигации
    """
    keyboard = []
    row = []
    
    # Кнопка "Назад" (не показываем на первом шаге)
    if step > 1:
        row.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"tutorial_prev_{step}"))
    
    # Кнопка "Далее" (не показываем на последнем шаге)
    if step < total:
        row.append(InlineKeyboardButton(text="Далее ▶️", callback_data=f"tutorial_next_{step}"))
    
    if row:
        keyboard.append(row)
    
    # Кнопка "Начать работу" (только на последнем шаге)
    if step == total:
        keyboard.append([InlineKeyboardButton(text="✅ Начать работу", callback_data="tutorial_finish")])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_tutorial_start_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для старта туториала."""
    keyboard = [
        [InlineKeyboardButton(text="🎯 Пройти обучение", callback_data="tutorial_start")],
        [InlineKeyboardButton(text="⏭️ Пропустить", callback_data="tutorial_skip")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
