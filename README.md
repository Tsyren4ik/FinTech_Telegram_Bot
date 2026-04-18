# Telegram-бот для учёта расходов и доходов

Финансовый ассистент в Telegram для отслеживания личных финансов с поддержкой голосовых сообщений и автоматическим распознаванием категорий через LLM.

## Возможности

- **Учёт расходов и доходов** — запись транзакций через текст или голосовые сообщения
- **Автоматическое распознавание** — LLM анализирует сообщения и извлекает сумму, категорию, тип операции
- **Голосовые сообщения** — транскрибация через Whisper (локальная модель)
- **Управление категориями** — создание, редактирование, удаление категорий расходов/доходов
- **Статистика** — просмотр отчётов за любой месяц с детализацией по категориям
- **Туториал** — встроенное обучение для новых пользователей

## Структура проекта

```
.
├── config/                 # Конфигурация проекта
│   ├── __init__.py
│   └── settings.py
├── src/
│   ├── handlers/           # Обработчики сообщений
│   │   ├── categories/     # Управление категориями
│   │   ├── start.py
│   │   ├── help.py
│   │   ├── text.py
│   │   ├── voice.py
│   │   └── stats.py
│   ├── keyboards/          # Клавиатуры (Inline + Reply)
│   ├── repositories/       # Работа с БД (CRUD)
│   ├── services/           # Бизнес-логика
│   │   ├── llm_client.py   # OpenRouter API клиент
│   │   ├── llm_tools.py    # Function Calling инструменты
│   │   ├── whisper_service.py  # Whisper транскрибация
│   │   ├── transaction_service.py  # Обработка транзакций
│   │   └── rate_limiter.py # Rate limiting
│   ├── models.py           # SQLAlchemy модели
│   ├── database.py         # Настройка БД
│   ├── templates.py        # Шаблоны сообщений
│   └── validators.py       # Валидация данных
├── data/                   # База данных (SQLite)
├── logs/                   # Логи бота
├── docs/                   # Документация
├── .env.example            # Пример конфигурации
├── requirements.txt        # Зависимости Python
├── main.py                 # Точка входа
└── README.md               # Этот файл
```

## Требования

- Python 3.10+
- Telegram Bot Token (получить у [@BotFather](https://t.me/BotFather))
- OpenRouter API Key (получить на [openrouter.ai](https://openrouter.ai/keys))

## Установка

### 1. Клонирование репозитория

```bash
git clone <repository-url>
cd "Telegramm bot"
```

### 2. Создание виртуального окружения

```bash
python -m venv venv
```

**Windows:**
```bash
venv\Scripts\activate
```

**Linux/macOS:**
```bash
source venv/bin/activate
```

### 3. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 4. Настройка конфигурации

Скопируйте файл `.env.example` в `.env`:

```bash
copy .env.example .env    # Windows
cp .env.example .env      # Linux/macOS
```

Отредактируйте `.env` и укажите необходимые значения:

```env
# Telegram Bot Token (получить у @BotFather)
BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz

# OpenRouter API Key (получить на https://openrouter.ai/keys)
OPENROUTER_API_KEY=your_openrouter_key_here

# Модель Whisper: tiny, base, small, medium, large, turbo
WHISPER_MODEL=turbo

# Rate limiting (запросов в минуту)
LLM_RATE_LIMIT=10
ENABLE_RATE_LIMIT=true

# Окружение: development или production
ENVIRONMENT=development
```

### 5. Запуск бота

```bash
python main.py
```

Или через скрипт запуска:

```bash
python run_bot.py
```

## Использование

### Команды бота

| Команда | Описание |
|---------|----------|
| `/start` | Запустить бота, пройти туториал |
| `/help` | Справка по использованию |
| `/stats` | Статистика за текущий месяц |
| `/categories` | Управление категориями |

### Запись транзакции

**Текстовое сообщение:**
```
Купил кофе за 350₽
Получил зарплату 50000 рублей
```

**Голосовое сообщение:**
Отправьте голосовое сообщение с описанием транзакции — бот распознает текст и автоматически запишет расход/доход.

### Главное меню

- **💰 Доход** — записать поступление
- **💸 Расход** — записать трату
- **📊 Статистика** — просмотр отчётов
- **🏷️ Категории** — управление категориями

## Конфигурация

### Переменные окружения

| Переменная | Описание | По умолчанию |
|------------|----------|--------------|
| `BOT_TOKEN` | Токен Telegram-бота | — |
| `OPENROUTER_API_KEY` | Ключ API OpenRouter | — |
| `WHISPER_MODEL` | Модель Whisper | `turbo` |
| `LLM_RATE_LIMIT` | Лимит запросов к LLM в минуту | `10` |
| `ENABLE_RATE_LIMIT` | Включить rate limiting | `true` |
| `MAX_RETRIES` | Попыток запроса к API | `3` |
| `RETRY_DELAY` | Задержка между попытками (сек) | `2` |
| `ENVIRONMENT` | Окружение | `development` |

### База данных

Бот использует SQLite (файл `data/budget_bot.db`). Структура БД:

- **users** — пользователи бота
- **categories** — категории расходов/доходов
- **transactions** — транзакции

Миграции применяются автоматически при запуске.

## Логирование

Логи сохраняются в `logs/bot.log` с ротацией:
- Максимальный размер: 10 MB
- Срок хранения: 7 дней
- Архивация: ZIP

## Безопасность

- Токены и ключи API хранятся в `.env` (не коммитить в Git!)
- Валидация всех пользовательских данных
- Rate limiting для защиты от злоупотреблений
- ORM с параметризованными запросами (защита от SQL-инъекций)

## Разработка

### Добавление новых обработчиков

1. Создайте файл в `src/handlers/`
2. Импортируйте роутер в `src/handlers/__init__.py`
3. Добавьте роутер в `main.py`

### Тестирование

Запустите бота в режиме `development`:

```env
ENVIRONMENT=development
```

Проверьте логи в `logs/bot.log` для отладки.

## Технологии

- **aiogram 3.x** — асинхронный фреймворк для Telegram Bot API
- **SQLAlchemy 2.x** — ORM для работы с БД
- **aiosqlite** — асинхронный SQLite драйвер
- **faster-whisper** — быстрая транскрибация голоса
- **httpx** — HTTP-клиент для OpenRouter API
- **loguru** — удобное логирование
- **pydantic** — валидация данных

## Структура БД

### users
| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER | Primary key |
| telegram_id | STRING | ID пользователя Telegram |
| username | STRING | Имя пользователя |
| created_at | DATETIME | Дата регистрации |

### categories
| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER | Primary key |
| user_id | INTEGER | Foreign key → users |
| name | STRING | Название категории |
| is_income | INTEGER | 1=доход, 0=расход |
| created_at | DATETIME | Дата создания |

### transactions
| Поле | Тип | Описание |
|------|-----|----------|
| id | INTEGER | Primary key |
| user_id | INTEGER | Foreign key → users |
| category_id | INTEGER | Foreign key → categories |
| amount | FLOAT | Сумма |
| transaction_type | STRING | "expense" или "income" |
| comment | STRING | Комментарий |
| transaction_date | DATETIME | Дата транзакции |
| created_at | DATETIME | Дата создания |

## Лицензия

MIT

## Контакты

- Поддержка: через Telegram-бота
- Issues: GitHub Issues
