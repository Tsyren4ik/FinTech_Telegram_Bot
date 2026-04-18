"""Обработчик команды /start."""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from src.keyboards.main_menu import get_main_keyboard
from src.keyboards.tutorial import get_tutorial_start_keyboard, get_tutorial_keyboard
from src.templates import (
    START_MESSAGE,
    START_TUTORIAL_STEP_1,
    START_TUTORIAL_STEP_2,
    START_TUTORIAL_STEP_3,
    START_TUTORIAL_STEP_4,
    TUTORIAL_COMPLETE,
)

router = Router()


class TutorialState(StatesGroup):
    """Состояния для прохождения туториала."""
    in_tutorial = State()


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    """Обработчик команды /start."""
    await state.clear()
    
    user_name = message.from_user.first_name or "Пользователь"
    greeting = f"👋 <b>Привет, {user_name}!</b>\n\n"
    
    await message.answer(
        greeting + START_MESSAGE,
        reply_markup=get_tutorial_start_keyboard(),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "tutorial_start")
async def tutorial_start(callback: CallbackQuery, state: FSMContext):
    """Начать туториал."""
    await state.set_state(TutorialState.in_tutorial)
    await state.update_data(tutorial_step=1)
    
    await callback.message.edit_text(
        START_TUTORIAL_STEP_1,
        reply_markup=get_tutorial_keyboard(step=1),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "tutorial_skip")
async def tutorial_skip(callback: CallbackQuery, state: FSMContext):
    """Пропустить туториал."""
    await state.clear()

    await callback.message.answer(
        "⏭️ Туториал пропущен.\n\nИспользуйте меню для работы:",
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tutorial_next_"))
async def tutorial_next(callback: CallbackQuery, state: FSMContext):
    """Следующий шаг туториала."""
    data = await state.get_data()
    current_step = data.get("tutorial_step", 1)
    next_step = current_step + 1
    
    if next_step > 4:
        return
    
    await state.update_data(tutorial_step=next_step)
    
    tutorials = {
        1: START_TUTORIAL_STEP_1,
        2: START_TUTORIAL_STEP_2,
        3: START_TUTORIAL_STEP_3,
        4: START_TUTORIAL_STEP_4,
    }
    
    await callback.message.edit_text(
        tutorials[next_step],
        reply_markup=get_tutorial_keyboard(step=next_step),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tutorial_prev_"))
async def tutorial_prev(callback: CallbackQuery, state: FSMContext):
    """Предыдущий шаг туториала."""
    data = await state.get_data()
    current_step = data.get("tutorial_step", 1)
    prev_step = current_step - 1
    
    if prev_step < 1:
        return
    
    await state.update_data(tutorial_step=prev_step)
    
    tutorials = {
        1: START_TUTORIAL_STEP_1,
        2: START_TUTORIAL_STEP_2,
        3: START_TUTORIAL_STEP_3,
        4: START_TUTORIAL_STEP_4,
    }
    
    await callback.message.edit_text(
        tutorials[prev_step],
        reply_markup=get_tutorial_keyboard(step=prev_step),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "tutorial_finish")
async def tutorial_finish(callback: CallbackQuery, state: FSMContext):
    """Завершение туториала."""
    await state.clear()

    await callback.message.answer(
        TUTORIAL_COMPLETE,
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()
