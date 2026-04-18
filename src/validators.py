"""
Модуль валидации пользовательских входных данных.
Обеспечивает безопасность и корректность вводимых данных.
"""

import re
from typing import Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class ValidationErrorType(Enum):
    """Типы ошибок валидации."""
    EMPTY = "empty"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    INVALID_CHARS = "invalid_chars"
    INVALID_FORMAT = "invalid_format"
    INVALID_AMOUNT = "invalid_amount"
    NEGATIVE_AMOUNT = "negative_amount"
    DUPLICATE = "duplicate"


@dataclass
class ValidationError:
    """Ошибка валидации."""
    field: str
    error_type: ValidationErrorType
    message: str


@dataclass
class ValidationResult:
    """Результат валидации."""
    is_valid: bool
    errors: list[ValidationError]
    sanitized_value: Optional[str] = None

    def __bool__(self) -> bool:
        return self.is_valid


class InputValidators:
    """Валидаторы входных данных."""

    # Максимальная длина названия категории
    MAX_CATEGORY_NAME_LENGTH = 50

    # Максимальная длина комментария
    MAX_COMMENT_LENGTH = 200

    # Минимальная длина названия категории
    MIN_CATEGORY_NAME_LENGTH = 2

    # Максимальная сумма транзакции
    MAX_AMOUNT = 1_000_000_000

    # Минимальная сумма транзакции
    MIN_AMOUNT = 0.01

    # Разрешённые символы в названии категории (буквы, цифры, пробел, базовая пунктуация)
    CATEGORY_NAME_PATTERN = re.compile(r'^[\w\s\-.,!?()\'"]+$', re.UNICODE)

    # Паттерн для поиска суммы в тексте
    AMOUNT_PATTERN = re.compile(r'(\d+[.,]?\d*)\s*(?:₽|руб|рублей|\$|USD|€|EUR|тенге|₸|KZT)?', re.IGNORECASE)

    @classmethod
    def validate_category_name(
        cls,
        name: str,
        existing_names: Optional[list[str]] = None,
        ignore_case: bool = True
    ) -> ValidationResult:
        """
        Валидация названия категории.

        Args:
            name: Название категории
            existing_names: Список существующих названий для проверки на дубликат
            ignore_case: Игнорировать регистр при проверке дубликатов

        Returns:
            ValidationResult с результатом валидации
        """
        errors = []

        # Проверка на пустоту
        if not name or not name.strip():
            errors.append(ValidationError(
                field="name",
                error_type=ValidationErrorType.EMPTY,
                message="Название категории не может быть пустым"
            ))
            return ValidationResult(is_valid=False, errors=errors)

        name = name.strip()

        # Проверка минимальной длины
        if len(name) < cls.MIN_CATEGORY_NAME_LENGTH:
            errors.append(ValidationError(
                field="name",
                error_type=ValidationErrorType.TOO_SHORT,
                message=f"Название должно содержать минимум {cls.MIN_CATEGORY_NAME_LENGTH} символа"
            ))

        # Проверка максимальной длины
        if len(name) > cls.MAX_CATEGORY_NAME_LENGTH:
            errors.append(ValidationError(
                field="name",
                error_type=ValidationErrorType.TOO_LONG,
                message=f"Название не должно превышать {cls.MAX_CATEGORY_NAME_LENGTH} символов"
            ))

        # Проверка допустимых символов
        if not cls.CATEGORY_NAME_PATTERN.match(name):
            errors.append(ValidationError(
                field="name",
                error_type=ValidationErrorType.INVALID_CHARS,
                message="Название содержит недопустимые символы"
            ))

        # Проверка на дубликат
        if existing_names:
            check_name = name.lower() if ignore_case else name
            for existing in existing_names:
                check_existing = existing.lower() if ignore_case else existing
                if check_name == check_existing:
                    errors.append(ValidationError(
                        field="name",
                        error_type=ValidationErrorType.DUPLICATE,
                        message="Категория с таким названием уже существует"
                    ))
                    break

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            sanitized_value=name if errors else name
        )

    @classmethod
    def validate_amount(cls, amount: float) -> ValidationResult:
        """
        Валидация суммы транзакции.

        Args:
            amount: Сумма для валидации

        Returns:
            ValidationResult с результатом валидации
        """
        errors = []

        # Проверка на положительное значение
        if amount <= 0:
            errors.append(ValidationError(
                field="amount",
                error_type=ValidationErrorType.NEGATIVE_AMOUNT,
                message="Сумма должна быть положительной"
            ))
        elif amount < cls.MIN_AMOUNT:
            errors.append(ValidationError(
                field="amount",
                error_type=ValidationErrorType.INVALID_AMOUNT,
                message=f"Минимальная сумма: {cls.MIN_AMOUNT}"
            ))
        elif amount > cls.MAX_AMOUNT:
            errors.append(ValidationError(
                field="amount",
                error_type=ValidationErrorType.INVALID_AMOUNT,
                message=f"Максимальная сумма: {cls.MAX_AMOUNT}"
            ))

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            sanitized_value=str(amount) if not errors else None
        )

    @classmethod
    def validate_comment(cls, comment: Optional[str]) -> ValidationResult:
        """
        Валидация комментария к транзакции.

        Args:
            comment: Текст комментария

        Returns:
            ValidationResult с результатом валидации
        """
        if comment is None:
            return ValidationResult(is_valid=True, errors=[])

        errors = []
        comment = comment.strip()

        # Проверка максимальной длины
        if len(comment) > cls.MAX_COMMENT_LENGTH:
            errors.append(ValidationError(
                field="comment",
                error_type=ValidationErrorType.TOO_LONG,
                message=f"Комментарий не должен превышать {cls.MAX_COMMENT_LENGTH} символов"
            ))
            # Обрезаем до максимальной длины
            comment = comment[:cls.MAX_COMMENT_LENGTH]

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            sanitized_value=comment if comment else None
        )

    @classmethod
    def validate_text_message(cls, text: str) -> ValidationResult:
        """
        Валидация текстового сообщения пользователя.

        Args:
            text: Текст сообщения

        Returns:
            ValidationResult с результатом валидации
        """
        errors = []

        if not text or not text.strip():
            errors.append(ValidationError(
                field="text",
                error_type=ValidationErrorType.EMPTY,
                message="Сообщение не может быть пустым"
            ))
            return ValidationResult(is_valid=False, errors=errors)

        text = text.strip()

        # Проверка максимальной длины
        if len(text) > 1000:
            errors.append(ValidationError(
                field="text",
                error_type=ValidationErrorType.TOO_LONG,
                message="Сообщение слишком длинное"
            ))

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            sanitized_value=text
        )

    @classmethod
    def extract_amount_from_text(cls, text: str) -> Optional[float]:
        """
        Извлечь сумму из текстового сообщения.

        Args:
            text: Текст сообщения

        Returns:
            Сумма или None
        """
        match = cls.AMOUNT_PATTERN.search(text)
        if match:
            amount_str = match.group(1).replace(',', '.')
            try:
                return float(amount_str)
            except ValueError:
                return None
        return None


class TransactionValidator:
    """Валидатор для транзакций."""

    @staticmethod
    def validate_transaction_data(
        amount: float,
        category_id: int,
        transaction_type: str,
        comment: Optional[str] = None
    ) -> ValidationResult:
        """
        Комплексная валидация данных транзакции.

        Args:
            amount: Сумма транзакции
            category_id: ID категории
            transaction_type: Тип транзакции ("expense" или "income")
            comment: Комментарий (опционально)

        Returns:
            ValidationResult с результатом валидации
        """
        errors = []

        # Валидация суммы
        amount_result = InputValidators.validate_amount(amount)
        if not amount_result.is_valid:
            errors.extend(amount_result.errors)

        # Валидация ID категории
        if category_id <= 0:
            errors.append(ValidationError(
                field="category_id",
                error_type=ValidationErrorType.INVALID_FORMAT,
                message="Некорректный ID категории"
            ))

        # Валидация типа транзакции
        if transaction_type not in ("expense", "income"):
            errors.append(ValidationError(
                field="transaction_type",
                error_type=ValidationErrorType.INVALID_FORMAT,
                message="Некорректный тип транзакции"
            ))

        # Валидация комментария
        comment_result = InputValidators.validate_comment(comment)
        if not comment_result.is_valid:
            errors.extend(comment_result.errors)

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors
        )


def validate_category_name(
    name: str,
    existing_names: Optional[list[str]] = None
) -> Tuple[bool, Optional[str], list[str]]:
    """
    Утилита для быстрой валидации названия категории.

    Args:
        name: Название категории
        existing_names: Список существующих названий

    Returns:
        Tuple[bool, Optional[str], list[str]]: (успех, нормализованное имя, ошибки)
    """
    result = InputValidators.validate_category_name(name, existing_names)
    return (
        result.is_valid,
        result.sanitized_value,
        [e.message for e in result.errors]
    )


def validate_amount(amount: float) -> Tuple[bool, list[str]]:
    """
    Утилита для быстрой валидации суммы.

    Args:
        amount: Сумма для валидации

    Returns:
        Tuple[bool, list[str]]: (успех, ошибки)
    """
    result = InputValidators.validate_amount(amount)
    return result.is_valid, [e.message for e in result.errors]
