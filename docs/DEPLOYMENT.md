# Руководство по развёртыванию

## Быстрый старт

### 1. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 2. Настройка окружения

Скопируйте `.env.example` в `.env` и заполните значения:

```bash
BOT_TOKEN=your_bot_token_here
OPENROUTER_API_KEY=your_openrouter_key_here
```

### 3. Запуск

```bash
python main.py
```

## Проверка работы

### Чек-лист функциональности

- [ ] **Команда /start** — бот отправляет приветственное сообщение с туториалом
- [ ] **Команда /help** — бот отправляет справку
- [ ] **Главное меню** — отображаются кнопки: Доход, Расход, Статистика, Категории, Помощь
- [ ] **Создание категории** — создание категории расхода/дохода
- [ ] **Редактирование категории** — изменение названия категории
- [ ] **Удаление категории** — удаление с подтверждением
- [ ] **Текстовая транзакция** — отправка сообщения "Купил кофе за 350₽" → подтверждение → запись
- [ ] **Голосовая транзакция** — отправка голосового сообщения → транскрибация → подтверждение → запись
- [ ] **Статистика** — просмотр статистики за текущий месяц
- [ ] **Навигация по месяцам** — переключение между месяцами в статистике
- [ ] **Rate limiting** — проверка ограничения запросов к LLM

### Тестовые сценарии

#### Сценарий 1: Первый запуск
1. Отправьте `/start`
2. Пройдите туториал (4 шага)
3. Нажмите "Начать работу"

**Ожидаемый результат:** Главное меню отображается

#### Сценарий 2: Создание категории
1. Нажмите "🏷️ Категории"
2. Нажмите "➕ Добавить категорию"
3. Введите название: "Тестовая"
4. Выберите тип: "Расход"

**Ожидаемый результат:** Категория создана

#### Сценарий 3: Запись расхода (текст)
1. Отправьте сообщение: "Купил кофе за 350₽"
2. Подтвердите транзакцию

**Ожидаемый результат:** Расход записан

#### Сценарий 4: Запись расхода (голос)
1. Отправьте голосовое сообщение: "Купил хлеб за 50 рублей"
2. Подтвердите транзакцию

**Ожидаемый результат:** Голос распознан, расход записан

#### Сценарий 5: Просмотр статистики
1. Нажмите "📊 Статистика"
2. Проверьте отображение данных за текущий месяц

**Ожидаемый результат:** Статистика отображается

## Диагностика проблем

### Бот не запускается

**Проблема:** Ошибка при запуске

**Решение:**
1. Проверьте наличие `.env` файла
2. Убедитесь, что `BOT_TOKEN` указан корректно
3. Проверьте логи в `logs/bot.log`

### Ошибка "ModuleNotFoundError"

**Проблема:** Не установлены зависимости

**Решение:**
```bash
pip install -r requirements.txt
```

### Whisper не работает

**Проблема:** Ошибка транскрибации

**Решение:**
1. Проверьте установку `faster-whisper`:
   ```bash
   pip install faster-whisper
   ```
2. Убедитесь, что достаточно памяти для загрузки модели

### LLM не отвечает

**Проблема:** Ошибка OpenRouter API

**Решение:**
1. Проверьте `OPENROUTER_API_KEY` в `.env`
2. Проверьте баланс аккаунта OpenRouter
3. Проверьте логи на наличие ошибок 429 (rate limit)

### База данных не создаётся

**Проблема:** Ошибка SQLite

**Решение:**
1. Удалите `data/budget_bot.db`
2. Перезапустите бота
3. Проверьте права доступа к папке `data/`

## Production развёртывание

### Переменные окружения для production

```env
ENVIRONMENT=production
ENABLE_RATE_LIMIT=true
LLM_RATE_LIMIT=10
MAX_RETRIES=3
RETRY_DELAY=2
```

### Docker (опционально)

Создайте `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "main.py"]
```

Запуск:

```bash
docker build -t telegram-budget-bot .
docker run -d --env-file .env telegram-budget-bot
```

### Systemd сервис (Linux)

Создайте `/etc/systemd/system/telegram-budget-bot.service`:

```ini
[Unit]
Description=Telegram Budget Bot
After=network.target

[Service]
Type=simple
User=botuser
WorkingDirectory=/opt/telegram-budget-bot
ExecStart=/opt/telegram-budget-bot/venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Запуск:

```bash
sudo systemctl enable telegram-budget-bot
sudo systemctl start telegram-budget-bot
sudo systemctl status telegram-budget-bot
```

## Мониторинг

### Логи

- Файл логов: `logs/bot.log`
- Ротация: 10 MB, хранение 7 дней

### Метрики для отслеживания

- Количество пользователей
- Количество транзакций в день
- Ошибки LLM API
- Ошибки Whisper

## Резервное копирование

### База данных

```bash
cp data/budget_bot.db backups/budget_bot_$(date +%Y%m%d).db
```

### Логи

```bash
tar -czf logs_$(date +%Y%m%d).tar.gz logs/
```

## Обновление

```bash
git pull
pip install -r requirements.txt
python main.py
```

## Контакты поддержки

- Telegram: @your_support_bot
- Email: support@example.com
