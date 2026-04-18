"""Handler for category management."""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession

from src.repositories.category_repository import CategoryRepository
from src.services.user_service import get_user_service
from src.keyboards.categories import (
    get_categories_management_keyboard,
    get_category_type_keyboard,
    get_cancel_keyboard,
    get_categories_list_keyboard,
    get_confirm_delete_keyboard,
)
from src.handlers.categories.states import CategoryStates
from src.keyboards.main_menu import get_main_keyboard
from src.templates import (
    Emoji,
    CATEGORIES_MANAGEMENT,
    CATEGORY_CREATED,
    CATEGORY_UPDATED,
    CATEGORY_DELETED,
    CATEGORY_CANCELLED,
    CATEGORY_MIN_LENGTH,
    CATEGORY_MAX_LENGTH,
    CATEGORY_SELECT,
    CATEGORY_DELETE_CONFIRM,
)
from src.validators import InputValidators
from src.exceptions import handle_errors

router = Router()


@router.message(Command("categories"))
async def cmd_categories(message):
    await message.answer(
        CATEGORIES_MANAGEMENT.format(category=Emoji.MENU_CATEGORIES),
        reply_markup=get_categories_management_keyboard()
    )


@router.message(F.text == f"{Emoji.BACK} Назад")
async def cmd_back(message, state):
    await state.clear()
    await message.answer(
        "🔙 Возврат в главное меню",
        reply_markup=get_main_keyboard()
    )


@router.message(F.text == "➕ Добавить категорию")
async def cmd_add_category(message, state):
    await state.set_state(CategoryStates.creating_name)
    await message.answer(
        f"{Emoji.ADD} Введите название новой категории:",
        reply_markup=get_cancel_keyboard()
    )


@router.message(StateFilter(CategoryStates.creating_name))
async def process_creating_name(message: Message, state: FSMContext, session: AsyncSession):
    if message.text == f"{Emoji.CANCEL} Отмена":
        return

    name = message.text.strip()

    # Получаем пользователя через сервис
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )

    repo = CategoryRepository(session)
    existing_categories = await repo.get_by_user_id(user.id)
    existing_names = [cat.name for cat in existing_categories]

    # Валидация названия категории
    validation_result = InputValidators.validate_category_name(
        name=name,
        existing_names=existing_names,
        ignore_case=True
    )

    if not validation_result.is_valid:
        error_messages = [e.message for e in validation_result.errors]
        error_text = "\n".join(error_messages)
        await message.answer(
            f"{Emoji.ERROR} <b>Ошибка валидации:</b>\n\n{error_text}",
            parse_mode="HTML"
        )
        return

    # Сохраняем валидное название
    await state.update_data(category_name=validation_result.sanitized_value)
    await state.set_state(CategoryStates.creating_type)
    await message.answer(
        f"{Emoji.MENU_STATS} Выберите тип:",
        reply_markup=get_category_type_keyboard()
    )


@router.callback_query(F.data == "cat_type_expense", StateFilter(CategoryStates.creating_type))
async def process_expense(callback, state, session):
    data = await state.get_data()
    name = data.get("category_name")
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)
    await repo.create_category(user.id, name, is_income=False)
    await state.clear()
    await callback.message.answer(
        CATEGORY_CREATED.format(
            success=Emoji.SUCCESS,
            name=name,
            type_text="Расход"
        ),
        reply_markup=get_categories_management_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "cat_type_income", StateFilter(CategoryStates.creating_type))
async def process_income(callback, state, session):
    data = await state.get_data()
    name = data.get("category_name")
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)
    await repo.create_category(user.id, name, is_income=True)
    await state.clear()
    await callback.message.answer(
        CATEGORY_CREATED.format(
            success=Emoji.SUCCESS,
            name=name,
            type_text="Доход"
        ),
        reply_markup=get_categories_management_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "cat_cancel")
async def process_cancel(callback, state):
    await state.clear()
    await callback.message.answer(
        CATEGORY_CANCELLED.format(cancel=Emoji.CANCEL),
        reply_markup=get_categories_management_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "cat_cancel", StateFilter(CategoryStates.deleting_confirm))
async def process_cancel_deleting(callback, state):
    """Отмена удаления категории."""
    await state.clear()
    await callback.message.answer(
        CATEGORY_CANCELLED.format(cancel=Emoji.CANCEL),
        reply_markup=get_categories_management_keyboard()
    )
    await callback.answer()


@router.message(F.text == f"{Emoji.CANCEL} Отмена")
async def process_cancel_text(message, state):
    await state.clear()
    await message.answer(
        CATEGORY_CANCELLED.format(cancel=Emoji.CANCEL),
        reply_markup=get_categories_management_keyboard()
    )


# =============================================================================
# РЕДАКТИРОВАНИЕ КАТЕГОРИЙ
# =============================================================================

@router.message(F.text == "✏️ Редактировать категорию")
async def cmd_edit_category(message, state, session):
    """Начать редактирование категории."""
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )
    repo = CategoryRepository(session)
    categories = await repo.get_by_user_id(user.id)

    if not categories:
        await message.answer(
            f"{Emoji.WARNING} У вас нет категорий для редактирования.\n\n"
            f"Сначала создайте категорию.",
            reply_markup=get_categories_management_keyboard(),
            parse_mode="HTML"
        )
        return

    await state.set_state(CategoryStates.editing_select)
    await state.update_data(editing_page=0)  # Сохраняем текущую страницу
    await message.answer(
        CATEGORY_SELECT.format(category=Emoji.MENU_CATEGORIES),
        reply_markup=get_categories_list_keyboard(categories, "edit", page=0),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("cat_edit_"), StateFilter(CategoryStates.editing_select))
async def on_category_edit_select(callback, state, session):
    """Выбор категории для редактирования."""
    category_id = int(callback.data.split("_")[-1])

    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)
    category = await repo.get_by_id(category_id)

    if not category or category.user_id != user.id:
        await callback.answer("❌ Категория не найдена", show_alert=True)
        return

    await state.update_data(editing_category_id=category_id)
    await state.set_state(CategoryStates.editing_name)

    await callback.message.answer(
        f"{Emoji.EDIT} Введите новое название для категории <b>{category.name}</b>:\n\n"
        f"или нажмите ❌ Отмена",
        reply_markup=get_cancel_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(StateFilter(CategoryStates.editing_name))
async def process_editing_name(message, state, session):
    """Обработка нового названия категории."""
    if message.text == f"{Emoji.CANCEL} Отмена":
        await state.clear()
        await message.answer(
            CATEGORY_CANCELLED.format(cancel=Emoji.CANCEL),
            reply_markup=get_categories_management_keyboard()
        )
        return

    new_name = message.text.strip()

    # Получаем данные
    data = await state.get_data()
    category_id = data.get("editing_category_id")

    if not category_id:
        await message.answer(
            f"{Emoji.ERROR} Ошибка: данные редактирования не найдены.",
            reply_markup=get_categories_management_keyboard()
        )
        await state.clear()
        return

    # Получаем пользователя через сервис
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )
    repo = CategoryRepository(session)
    existing_categories = await repo.get_by_user_id(user.id)
    existing_names = [cat.name for cat in existing_categories if cat.id != category_id]

    # Валидация названия
    validation_result = InputValidators.validate_category_name(
        name=new_name,
        existing_names=existing_names,
        ignore_case=True
    )

    if not validation_result.is_valid:
        error_messages = [e.message for e in validation_result.errors]
        error_text = "\n".join(error_messages)
        await message.answer(
            f"{Emoji.ERROR} <b>Ошибка валидации:</b>\n\n{error_text}",
            parse_mode="HTML"
        )
        return

    # Обновляем категорию
    category = await repo.update_name(category_id, user.id, validation_result.sanitized_value)

    if category:
        await message.answer(
            CATEGORY_UPDATED.format(
                success=Emoji.SUCCESS,
                name=category.name
            ),
            reply_markup=get_categories_management_keyboard(),
            parse_mode="HTML"
        )
    else:
        await message.answer(
            f"{Emoji.ERROR} Не удалось обновить категорию.",
            reply_markup=get_categories_management_keyboard()
        )

    await state.clear()


# =============================================================================
# УДАЛЕНИЕ КАТЕГОРИЙ
# =============================================================================

@router.message(F.text == "🗑️ Удалить категорию")
async def cmd_delete_category(message, state, session):
    """Начать удаление категории."""
    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=message.from_user.id,
        username=message.from_user.username
    )
    repo = CategoryRepository(session)
    categories = await repo.get_by_user_id(user.id)

    if not categories:
        await message.answer(
            f"{Emoji.WARNING} У вас нет категорий для удаления.\n\n"
            f"Сначала создайте категорию.",
            reply_markup=get_categories_management_keyboard(),
            parse_mode="HTML"
        )
        return

    await state.set_state(CategoryStates.deleting_select)
    await state.update_data(deleting_page=0)  # Сохраняем текущую страницу
    await message.answer(
        CATEGORY_SELECT.format(category=Emoji.MENU_CATEGORIES),
        reply_markup=get_categories_list_keyboard(categories, "delete", page=0),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("cat_delete_"), StateFilter(CategoryStates.deleting_select))
async def on_category_delete_select(callback, state, session):
    """Выбор категории для удаления."""
    category_id = int(callback.data.split("_")[-1])

    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)
    category = await repo.get_by_id(category_id)

    if not category or category.user_id != user.id:
        await callback.answer("❌ Категория не найдена", show_alert=True)
        return

    # Переходим в состояние подтверждения удаления
    await state.set_state(CategoryStates.deleting_confirm)
    await state.update_data(deleting_category_id=category_id, deleting_category_name=category.name)

    await callback.message.answer(
        f"{Emoji.WARNING} <b>Удаление категории</b>\n\n"
        f"Вы уверены, что хотите удалить категорию <b>{category.name}</b>?\n\n"
        f"{CATEGORY_DELETE_CONFIRM}",
        reply_markup=get_confirm_delete_keyboard(category_id),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cat_delete_confirm_"), StateFilter(CategoryStates.deleting_confirm))
async def on_category_delete_confirm(callback, state, session):
    """Подтверждение удаления категории."""
    category_id = int(callback.data.split("_")[-1])

    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)

    data = await state.get_data()
    category_name = data.get("deleting_category_name", "категория")

    success = await repo.delete_by_id(category_id, user.id)

    await state.clear()

    if success:
        await callback.message.answer(
            CATEGORY_DELETED.format(
                success=Emoji.SUCCESS,
                name=category_name
            ),
            reply_markup=get_categories_management_keyboard(),
            parse_mode="HTML"
        )
    else:
        await callback.message.answer(
            f"{Emoji.ERROR} Не удалось удалить категорию.",
            reply_markup=get_categories_management_keyboard()
        )

    await callback.answer()


@router.callback_query(F.data.startswith("cat_edit_page_"))
async def on_edit_page_change(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Обработчик изменения страницы при редактировании."""
    page = int(callback.data.split("_")[-1])

    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)
    categories = await repo.get_by_user_id(user.id)

    await state.update_data(editing_page=page)

    await callback.message.edit_text(
        CATEGORY_SELECT.format(category=Emoji.MENU_CATEGORIES),
        reply_markup=get_categories_list_keyboard(categories, "edit", page=page),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cat_delete_page_"))
async def on_delete_page_change(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    """Обработчик изменения страницы при удалении."""
    page = int(callback.data.split("_")[-1])

    user_service = get_user_service(session)
    user = await user_service.get_or_create_by_telegram_id(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username
    )
    repo = CategoryRepository(session)
    categories = await repo.get_by_user_id(user.id)

    await state.update_data(deleting_page=page)

    # Определяем текущее состояние для правильного обновления сообщения
    current_state = await state.get_state()
    if current_state == CategoryStates.deleting_confirm:
        # Если уже в режиме подтверждения, не меняем текст
        await callback.answer()
        return

    await callback.message.edit_text(
        CATEGORY_SELECT.format(category=Emoji.MENU_CATEGORIES),
        reply_markup=get_categories_list_keyboard(categories, "delete", page=page),
        parse_mode="HTML"
    )
    await callback.answer()
