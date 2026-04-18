"""Репозиторий для работы с транзакциями."""

from typing import List, Optional
from datetime import datetime
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Transaction
from src.repositories.base import BaseRepository


class TransactionRepository(BaseRepository[Transaction]):
    """Репозиторий для работы с транзакциями."""

    def __init__(self, session: AsyncSession):
        super().__init__(Transaction, session)

    async def get_by_user_id(self, user_id: int) -> List[Transaction]:
        """Получить все транзакции пользователя."""
        result = await self.session.execute(
            select(Transaction).where(Transaction.user_id == user_id)
        )
        return list(result.scalars().all())

    async def get_by_period(
        self,
        user_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> List[Transaction]:
        """Получить транзакции за период."""
        result = await self.session.execute(
            select(Transaction).where(
                and_(
                    Transaction.user_id == user_id,
                    Transaction.transaction_date >= start_date,
                    Transaction.transaction_date <= end_date
                )
            )
        )
        return list(result.scalars().all())

    async def get_expenses_by_period(
        self,
        user_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> List[Transaction]:
        """Получить расходы за период."""
        result = await self.session.execute(
            select(Transaction).where(
                and_(
                    Transaction.user_id == user_id,
                    Transaction.transaction_type == "expense",
                    Transaction.transaction_date >= start_date,
                    Transaction.transaction_date <= end_date
                )
            )
        )
        return list(result.scalars().all())

    async def get_incomes_by_period(
        self,
        user_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> List[Transaction]:
        """Получить доходы за период."""
        result = await self.session.execute(
            select(Transaction).where(
                and_(
                    Transaction.user_id == user_id,
                    Transaction.transaction_type == "income",
                    Transaction.transaction_date >= start_date,
                    Transaction.transaction_date <= end_date
                )
            )
        )
        return list(result.scalars().all())

    async def get_total_expenses_by_period(
        self,
        user_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> float:
        """Получить сумму расходов за период."""
        query = select(func.sum(Transaction.amount)).where(
            and_(
                Transaction.user_id == user_id,
                Transaction.transaction_type == "expense",
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date
            )
        )
        result = await self.session.execute(query)
        total = result.scalar()
        return total or 0.0

    async def get_total_incomes_by_period(
        self,
        user_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> float:
        """Получить сумму доходов за период."""
        query = select(func.sum(Transaction.amount)).where(
            and_(
                Transaction.user_id == user_id,
                Transaction.transaction_type == "income",
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date
            )
        )
        result = await self.session.execute(query)
        total = result.scalar()
        return total or 0.0

    async def get_expenses_by_category(
        self,
        user_id: int,
        category_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> List[Transaction]:
        """Получить расходы по категории за период."""
        result = await self.session.execute(
            select(Transaction).where(
                and_(
                    Transaction.user_id == user_id,
                    Transaction.category_id == category_id,
                    Transaction.transaction_type == "expense",
                    Transaction.transaction_date >= start_date,
                    Transaction.transaction_date <= end_date
                )
            )
        )
        return list(result.scalars().all())

    async def create_transaction(
        self,
        user_id: int,
        category_id: int,
        amount: float,
        transaction_type: str,
        comment: Optional[str] = None,
        transaction_date: Optional[datetime] = None
    ) -> Transaction:
        """Создать транзакцию."""
        return await self.create({
            "user_id": user_id,
            "category_id": category_id,
            "amount": amount,
            "transaction_type": transaction_type,
            "comment": comment,
            "transaction_date": transaction_date or datetime.utcnow()
        })
