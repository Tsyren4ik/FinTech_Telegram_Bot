"""Handlers."""
from src.handlers.start import router as start_router
from src.handlers.help import router as help_router
from src.handlers.categories import router as categories_router
from src.handlers.voice import router as voice_router
from src.handlers.text import router as text_router
from src.handlers.stats import router as stats_router
from src.handlers.menu import router as menu_router

__all__ = [
    "start_router",
    "help_router",
    "categories_router",
    "voice_router",
    "text_router",
    "stats_router",
    "menu_router",
]
