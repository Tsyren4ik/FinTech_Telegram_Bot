"""Сервис для транскрибации голосовых сообщений через Whisper."""

import os
import tempfile
from typing import Optional
from loguru import logger
from config.settings import config

try:
    from faster_whisper import WhisperModel
    WHISPER_AVAILABLE = True
except ImportError as e:
    WHISPER_AVAILABLE = False
    logger.error(f"Whisper не установлен: {e}")
    logger.error("Установите: pip install faster-whisper")

class WhisperService:
    # Маппинг имён моделей для faster-whisper
    MODEL_MAP = {
        "tiny": "tiny",
        "base": "base",
        "small": "small",
        "medium": "medium",
        "large": "large-v3",
        "turbo": "large-v3-turbo"
    }

    def __init__(self):
        self.model = None
        self.model_name = self.MODEL_MAP.get(config.WHISPER_MODEL, config.WHISPER_MODEL)
        logger.info(f"WhisperService инициализирован, модель: {self.model_name}")

    def load_model(self):
        if not WHISPER_AVAILABLE:
            logger.error("Whisper библиотека не доступна")
            return False
        if self.model is None:
            try:
                logger.info(f"Загрузка Whisper '{self.model_name}'...")
                self.model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
                logger.info("Whisper модель загружена успешно")
                return True
            except Exception as e:
                logger.error(f"Ошибка загрузки Whisper: {e}")
                logger.error(f"Попробуйте модель поменьше: tiny или base")
                return False
        logger.debug("Whisper модель уже загружена")
        return True

    async def transcribe_bytes(self, audio_bytes: bytes) -> Optional[str]:
        """Транскрибация аудио в текст."""
        logger.info(f"Начинаем транскрибацию, размер аудио: {len(audio_bytes)} байт")
        
        if not self.load_model():
            logger.error("Не удалось загрузить Whisper модель")
            return None
            
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as f:
            f.write(audio_bytes)
            path = f.name
            
        try:
            logger.debug(f"Транскрибация файла {path}")
            segments, _ = self.model.transcribe(path, language="ru", beam_size=5)
            text = " ".join([segment.text for segment in segments]).strip()
            logger.info(f"Результат транскрибации: '{text}'")
            return text if text else None
        except Exception as e:
            logger.error(f"Ошибка транскрибации: {e}")
            logger.error(f"Тип ошибки: {type(e).__name__}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return None
        finally:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception as e:
                    logger.warning(f"Не удалось удалить временный файл: {e}")

_whisper_service = None

def get_whisper_service():
    """Получить singleton экземпляр WhisperService."""
    global _whisper_service
    if _whisper_service is None:
        _whisper_service = WhisperService()
    return _whisper_service