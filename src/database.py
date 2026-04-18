from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from config.settings import config
from src.models import Base

engine = create_async_engine(
    f"sqlite+aiosqlite:///{config.DATABASE_PATH}",
    echo=False,
)
  
AsyncSessionLocal = async_sessionmaker(  
    bind=engine,  
    class_=AsyncSession,  
    expire_on_commit=False,  
)  
  
  
async def create_db_and_tables():  
    async with engine.begin() as conn:  
        await conn.run_sync(Base.metadata.create_all)  
  
  
async def get_session():
    """Генератор сессий БД."""
    async with AsyncSessionLocal() as session:
        yield session
