# Чат-бот MAX для поиска товаров по фото в 1С:УНФ

Интеллектуальный сервис и чат-бот для мессенджера **MAX**, который принимает фотографию товара, распознает его характеристики с помощью **GigaChat Vision API** и подбирает подходящие позиции в **1С:Управление нашей фирмой (УНФ) 3.0** через HTTP-сервис расширения (`BotCatalog.cfe`), возвращая актуальную цену, остатки по складам, артикул и изображение.

---

## Стек и ключевые решения

- **Веб-фреймворк**: `FastAPI` + `Uvicorn` (асинхронная обработка входящих запросов, Swagger UI, Webhook и Long Polling для MAX).
- **ИИ / Компьютерное зрение**: `BaseVisionProvider` (паттерн «Стратегия») — основной провайдер `GigaChat API` (`GigaChat-Pro`) с загрузкой изображения в `/api/v1/files` и локальный резерв `EasyOCRVisionProvider` (`easyocr`) на случай сбоя внешнего API; нормализация тегов (`tag_normalizer.py`) и многокритериальное переранжирование (`reranker.py`).
- **Интеграция с 1С:УНФ**: собственное расширение `1c_extension/BotCatalog.cfe` с HTTP-сервисом `Бот_КаталогТоваров` (работает без снятия типовой конфигурации с поддержки), публикация на Apache 2.4.
- **База данных и ORM**: **PostgreSQL** + **SQLAlchemy 2.0** (async) + миграции **Alembic**. SQLAlchemy выбран как стандартный промышленный ORM для Python с поддержкой строгой типизации моделей (`Mapped`), асинхронного драйвера `asyncpg` и удобного управления схемой БД через Alembic.
- **Конфигурация и секреты**: загрузка переменных окружения из `.env` с помощью `load_dotenv()` (`load_env()` из `python-dotenv`).

---

## Структура проекта

```text
├── 1c_extension/
│   ├── BotCatalog/                   # Исходники расширения 1С:УНФ (HTTP-сервис Бот_КаталогТоваров)
│   └── BotCatalog.cfe                # Скомпилированный файл расширения 1С
├── assets/
│   └── products/                     # Изображения 14 тестовых товаров
├── backend/
│   ├── alembic/                      # Миграции БД PostgreSQL (users, search_logs, search_results)
│   ├── app/
│   │   ├── api/routes.py             # REST API, Demo UI и MAX Webhook
│   │   ├── core/
│   │   │   ├── config.py             # load_env() через python-dotenv и Settings
│   │   │   └── errors.py             # Исключения и глобальные обработчики ошибок
│   │   ├── db/
│   │   │   ├── models.py             # SQLAlchemy 2.0 модели User, SearchLog и SearchResult
│   │   │   ├── repository.py         # Репозитории UserRepository и SearchRepository
│   │   │   └── session.py            # Асинхронный движок и сессии БД
│   │   ├── schemas/catalog.py        # Pydantic-схемы
│   │   ├── services/
│   │   │   ├── vision_provider.py    # BaseVisionProvider, EasyOCRVisionProvider, FallbackVisionProvider
│   │   │   ├── gigachat_client.py    # OAuth 2.0 и Vision API GigaChat (с ретраями)
│   │   │   ├── tag_normalizer.py     # Очистка шума и нормализация тегов/артикулов/цветов
│   │   │   ├── reranker.py           # Переранжирование кандидатов из 1С на стороне Python
│   │   │   ├── onec_client.py        # Клиент HTTP-сервиса 1С:УНФ (с ретраями)
│   │   │   ├── max_client.py         # Клиент MAX Bot API (send_message, upload_image, get_updates)
│   │   │   ├── max_handler.py        # Обработчик MAX (вложения фото из 1С, подсказки и крайние случаи)
│   │   │   └── search_pipeline.py    # Оркестратор: качество фото -> ИИ/OCR -> 1С -> ранжирование -> БД
│   │   ├── static/index.html         # Веб-форма для тестирования поиска по фото
│   │   └── main.py                   # Точка входа FastAPI
│   ├── tests/                        # Unit и интеграционные тесты (pytest)
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── requirements.txt
├── docs/
│   └── PROJECT_TZ.md                 # Сохранённое ТЗ и требования практики
├── scripts/
│   ├── generate_product_images.py    # Генератор изображений тестовых товаров
│   ├── publish_apache.ps1            # Публикация ИБ 1С на Apache 2.4
│   ├── seed_unf.py                   # Наполнение 1С:УНФ 14 товарами с ценами, остатками и фото
│   ├── run_max_polling.py            # Автономный запуск бота MAX в режиме Long Polling
│   └── e2e_verify.py                 # Сквозная проверка Apache + 1С + FastAPI + GigaChat
├── .env.example                      # Шаблон переменных окружения
├── .gitignore                        # Исключение секретов, БД, бинарников и временных файлов
├── requirements.txt                  # Все Python-зависимости проекта
└── Отчет_Спринт_1.pdf
```

---

## Описание `.env`-файла

Все секретные ключи, строки подключения к PostgreSQL и настройки сервисов передаются через файл `.env` (не попадает в Git благодаря `.gitignore`) и загружаются в приложение вызовом `load_dotenv()` (функция `load_env()` в `backend/app/core/config.py`).

### Таблица параметров `.env`

| Переменная | Обязательна | Описание | Пример значения |
|---|---|---|---|
| `APP_NAME` | Нет | Отображаемое название приложения в FastAPI/Swagger | `1C-UNF Photo Search Bot` |
| `APP_ENV` | Нет | Среда выполнения (`development` / `production`) | `development` |
| `LOG_LEVEL` | Нет | Уровень логирования (`INFO`, `DEBUG`, `WARNING`) | `INFO` |
| `DATABASE_URL` | **Да** | Строка подключения SQLAlchemy к PostgreSQL (`asyncpg`) | `postgresql+asyncpg://postgres:postgres@localhost:5432/unf_bot` |
| `ONEC_BASE_URL` | **Да** | Базовый URL опубликованного HTTP-сервиса 1С:УНФ | `http://localhost:8081/unf_bot/hs/bot_api` |
| `ONEC_USERNAME` | Нет | Имя пользователя 1С (если включена авторизация в ИБ) | `bot_user` *(или пусто)* |
| `ONEC_PASSWORD` | Нет | Пароль пользователя 1С | *(пусто, если без пароля)* |
| `ONEC_TIMEOUT_SECONDS` | Нет | Таймаут HTTP-запросов к 1С (в секундах) | `20` |
| `GIGACHAT_AUTH_KEY` | **Да*** | Base64-ключ авторизации GigaChat (`Basic <key>`) для OAuth | `your_base64_gigachat_auth_key` |
| `GIGACHAT_CLIENT_ID` | **Да*** | Client ID приложения в личном кабинете Сбер (альтернатива `AUTH_KEY`) | `00000000-0000-0000-0000-000000000000` |
| `GIGACHAT_CLIENT_SECRET` | **Да*** | Client Secret приложения GigaChat (в паре с `CLIENT_ID`) | `your_client_secret` |
| `GIGACHAT_SCOPE` | Нет | Область доступа токена GigaChat API | `GIGACHAT_API_PERS` |
| `GIGACHAT_MODEL` | Нет | Модель GigaChat с поддержкой изображений | `GigaChat-Pro` |
| `GIGACHAT_VERIFY_SSL` | Нет | Проверка SSL-сертификата Минцифры (`true`/`false`) | `false` |
| `VISION_FALLBACK_ENABLED` | Нет | Включить автоматический локальный резерв `EasyOCR` при сбое GigaChat | `true` |
| `EASYOCR_LANGUAGES` | Нет | Языки распознавания текста для `EasyOCR` (через запятую) | `ru,en` |
| `EASYOCR_GPU` | Нет | Использовать CUDA GPU для `EasyOCR` (`true`/`false`) | `false` |
| `VISION_RETRY_ATTEMPTS` | Нет | Количество попыток запроса к GigaChat при временных сетевых сбоях | `2` |
| `ONEC_RETRY_ATTEMPTS` | Нет | Количество попыток запроса к 1С HTTP-сервису при сбоях 502/503/504 | `2` |
| `MAX_RETRY_ATTEMPTS` | Нет | Количество повторов при временных сбоях и `429` в MAX Bot API | `3` |
| `MAX_BOT_TOKEN` | Для бота MAX | Токен чат-бота из платформы MAX (`business.max.ru`) | `your_max_bot_token` |
| `MAX_API_BASE_URL` | Нет | Базовый URL Bot API мессенджера MAX (актуальный с 19.07.2026) | `https://platform-api2.max.ru` |
| `MAX_ROOT_CA_PATH` | Для прод/Linux | Путь к корневому сертификату Минцифры (`russian_trusted_root_ca.pem`) для TLS | *(пусто, если в системном хранилище)* |
| `MAX_WEBHOOK_SECRET` | Нет | Секретный заголовок `X-Max-Bot-Api-Secret` для защиты Webhook | `my_webhook_secret` |
| `MAX_USE_POLLING` | Нет | Включение режима Long Polling вместо Webhook (`true`/`false`) | `false` |
| `MAX_POLL_TIMEOUT_SECONDS` | Нет | Таймаут ожидания обновлений в режиме Long Polling (0–90 сек) | `30` |

*\* Достаточно указать `GIGACHAT_AUTH_KEY` или пару `GIGACHAT_CLIENT_ID` + `GIGACHAT_CLIENT_SECRET`.*

### Пример заполнения `.env`

```dotenv
APP_NAME=1C-UNF Photo Search Bot
APP_ENV=development
LOG_LEVEL=INFO

DATABASE_URL=postgresql+asyncpg://postgres:your_pg_password@localhost:5432/unf_bot

ONEC_BASE_URL=http://localhost:8081/unf_bot/hs/bot_api
ONEC_USERNAME=
ONEC_PASSWORD=
ONEC_TIMEOUT_SECONDS=20

GIGACHAT_AUTH_KEY=your_base64_gigachat_authorization_key
GIGACHAT_CLIENT_ID=your_client_id
GIGACHAT_CLIENT_SECRET=your_client_secret
GIGACHAT_SCOPE=GIGACHAT_API_PERS
GIGACHAT_MODEL=GigaChat-Pro
GIGACHAT_VERIFY_SSL=false

MAX_BOT_TOKEN=your_max_bot_token
MAX_API_BASE_URL=https://platform-api2.max.ru
MAX_ROOT_CA_PATH=
MAX_WEBHOOK_SECRET=your_secret_if_webhook_used
MAX_USE_POLLING=true
MAX_POLL_TIMEOUT_SECONDS=30
```

---

## Установка и запуск на Windows

### 1. Установка зависимостей Python

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Настройка PostgreSQL (через pgAdmin / psql)

1. Установите PostgreSQL для Windows с pgAdmin: https://www.postgresql.org/download/windows/
2. Создайте базу данных `unf_bot` в pgAdmin (или через SQL: `CREATE DATABASE unf_bot;`).
3. Скопируйте `.env.example` в `.env` и укажите ваш пароль PostgreSQL в `DATABASE_URL`:
   ```powershell
   Copy-Item .env.example .env
   ```
4. Примените миграции Alembic:
   ```powershell
   cd backend
   alembic upgrade head
   ```

### 3. Публикация 1С:УНФ на Apache 2.4

Расширение [BotCatalog.cfe](1c_extension/BotCatalog.cfe) устанавливается в информационную базу 1С:УНФ без изменения типовой конфигурации.

| Метод | Маршрут | Описание |
|---|---|---|
| `GET` | `/unf_bot/hs/bot_api/v1/ping` | Проверка доступности сервиса и количества активных товаров |
| `GET` | `/unf_bot/hs/bot_api/v1/search` | Поиск по запросу `q`, категории `category`, лимиту `limit` |
| `GET` | `/unf_bot/hs/bot_api/v1/item/{id}` | Карточка товара с ценой и остатками по складам |
| `GET` | `/unf_bot/hs/bot_api/v1/item/{id}/image` | Двоичное изображение товара |

```powershell
powershell -ExecutionPolicy Bypass -File scripts/publish_apache.ps1 -Port 8081
# Запустите веб-сервер Apache:
.\tools\Apache24\bin\httpd.exe
```

### 4. Запуск FastAPI и бота MAX

```powershell
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Веб-интерфейс для демонстрации и загрузки фото: `http://127.0.0.1:8000/`
- Документация API (Swagger UI): `http://127.0.0.1:8000/docs`
- Проверка состояния: `http://127.0.0.1:8000/health`
- Для локального подключения к мессенджеру MAX без публичного домена используйте режим Long Polling (`python scripts/run_max_polling.py`) либо настройте Webhook на `POST /api/v1/webhook/max`.

---

## Тестирование

```powershell
cd backend
pytest -v
```

Сквозная проверка всей цепочки (Apache + 1С:УНФ + FastAPI + GigaChat Vision API):

```powershell
python scripts/e2e_verify.py
```

---

## Загрузка проекта в публичный репозиторий GitHub

```powershell
git branch -M main
git remote add origin https://github.com/<ваш-логин>/<имя-репозитория>.git
git push -u origin main
```

---

## Отчёт и материалы Спринта 2

- [Отчет_Спринт_2.pdf](Отчет_Спринт_2.pdf) — отчёт о выполненном прототипе со сводной таблицей 14 товаров в 1С:УНФ, скриншотами и логами.
- `docs/screenshots/` — скриншоты веб-интерфейса (поиск по фото через GigaChat и по тексту), Swagger UI (`/docs`) и ответа HTTP-сервиса 1С.
- `docs/logs/` — логи проверки конфигурации 1С (`CheckModules`, `CheckConfig`, `DumpCfg`), JSON-ответы 1С, состояние таблиц PostgreSQL (`search_logs`, `search_results`) и вывод `pytest -v`.
- *Примечание по информационной базе 1С*: файл ИБ 1С:УНФ (`1Cv8.1CD` ~2.0 ГБ / `.dt` ~1.14 ГБ) не добавляется в Git из-за ограничения GitHub (100 МБ на файл). База воспроизводится установкой расширения [BotCatalog.cfe](1c_extension/BotCatalog.cfe) и запуском [scripts/seed_unf.py](scripts/seed_unf.py).
