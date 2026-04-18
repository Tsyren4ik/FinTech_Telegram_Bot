"""FSM states."""

from aiogram.fsm.state import State, StatesGroup

class CategoryStates(StatesGroup):
    creating_name = State()
    creating_type = State()
    editing_name = State()
    editing_select = State()
    deleting_select = State()
    deleting_confirm = State()


class TransactionConfirmStates(StatesGroup):
    """Состояния для подтверждения транзакции."""

    # Ожидание подтверждения (да/нет)
    waiting_confirmation = State()

    # Ожидание выбора категории (если LLM ошиблась)
    waiting_category_select = State()
