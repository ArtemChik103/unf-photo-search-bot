# План реализации проекта практики: Чат-бот MAX по поиску товаров по изображению в 1С:УНФ

**Репозиторий:** https://github.com/ArtemChik103/unf-photo-search-bot  
**Направление:** Производственная практика (не ВКР)

## Описание целей и задач

Проект реализует сервис интеллектуального поиска номенклатуры в базе «1С:Управление нашей фирмой 3.0» по изображению товара через мессенджер MAX (и веб-интерфейс тестирования). Сервис принимает фотографию от пользователя, распознает визуальные признаки и текст на упаковке через нейросетевые модели, выполняет сопоставление с каталогом номенклатуры 1С:УНФ и возвращает релевантные карточки товаров с ценами, остатками по складам, характеристиками и изображением.

Основная цель — ускорить поиск номенклатуры, исключить ручные ошибки операторов при подборе позиций и упростить оформление продаж.

---

## Текущий статус реализации (сводка)

- **Выполнено:**
  - Публичный GitHub-репозиторий, `.gitignore`, `requirements.txt` (включая `easyocr>=1.7.1`), `.env.example`, загрузка `.env` через `load_dotenv()` (`load_env()`), подробная документация в `README.md`.
  - База данных **PostgreSQL 19** (`unf_bot`), модели SQLAlchemy 2.0 (`User`, `SearchLog`, `SearchResult`), миграции Alembic (`0001_initial_search_tables`, `0002_users_and_search_metrics` с `image_hash`, `execution_time_ms`, `raw_ocr_text`, `vision_provider`), асинхронные репозитории `UserRepository` и `SearchRepository`.
  - Учебная информационная база **1С:УНФ 3.0.13** наполнена 14 тестовыми товарами (5 категорий, характеристики, цены, остатки на 2 складах, PNG-изображения).
  - Расширение 1С `1c_extension/BotCatalog.cfe` с HTTP-сервисом `Бот_КаталогТоваров` (`/v1/ping`, `/v1/search`, `/v1/item/{id}`, `/v1/item/{id}/image`), опубликовано на Apache 2.4 (`wsap24t.dll`, порт `8081`).
  - Бэкенд **FastAPI** (`backend/app/`): паттерн «Стратегия» (`BaseVisionProvider`), основной `GigaChatClient` (`GigaChat-Pro`, автоконвертация WebP→PNG) и локальный резерв `EasyOCRVisionProvider` (`FallbackVisionProvider`), нормализация тегов и фильтрация шума (`tag_normalizer.py`), переранжирование на Python (`reranker.py`), `OneCClient` и `MaxBotClient` (TLS с хранилищем ОС + `certifi` + `MAX_ROOT_CA_PATH`, загрузка фото и разбор `photos` ответа MAX) с ретраями при временных сбоях, `max_handler.py` с прикреплением фото карточек из 1С и обработкой размытых/нераспознанных фото, глобальная обработка ошибок и веб-форма `/`.
  - Подключён реальный `MAX_BOT_TOKEN` (`@se15108981_bot`), проведена живая проверка в мессенджере MAX в режиме Long Polling (`scripts/run_max_polling.py`): распознавание фото через GigaChat, поиск по тексту, возврат карточек с фото из 1С:УНФ.
  - Расширенный набор тестов `pytest` (`18 passed`: Vision Strategy + EasyOCR, конвертация WebP→PNG, нормализация тегов, переранжирование, вложения и TLS MAX, метрики БД, ретраи, крайние случаи) и сквозная живая проверка `scripts/e2e_verify.py` (Apache + 1С + FastAPI + GigaChat + PostgreSQL).
- **Осталось доделать:**
  - Финальная видео-демонстрация работы проекта.

---

## Исследование и обоснование технологического стека

### 1. Выбор технологии компьютерного зрения и распознавания

| Критерий | Вариант 1: GigaChat API (Сбер) | Вариант 2: Yandex Cloud | Вариант 3: Локальный EasyOCR + RuCLIP |
| :--- | :--- | :--- | :--- |
| **Реестр ПО и 152-ФЗ** | Российский сервис, серверы в РФ | Российское облако | Полностью локально на сервере |
| **Условия и стоимость** | **Бесплатно:** 365 млн токенов на 12 мес. (Freemium для физлиц) | Грант 4000 руб. на 60 дней, далее автосписание с карты | Полностью бесплатно |
| **Привязка банковской карты** | **Не требуется** (вход по Сбер ID) | **Обязательна** (риск нежелательных списаний) | Не требуется |
| **Мультимодальность** | Высокая (`GigaChat-Pro` принимает фото через `POST /v1/files`) | Высокая (OCR + Vision) | Требует связки двух моделей |
| **Требования к серверу** | Минимальные (запросы по HTTPS REST API) | Минимальные (запросы по HTTPS REST API) | Средние/высокие (нагрузка на CPU/RAM) |
| **Скорость отклика** | 600–1200 мс | 400–800 мс | 300–700 мс |

**Выбор стека ИИ:**
1. **Основной провайдер (реализован):** **GigaChat API (Сбер)** (`GigaChat-Pro`). Принимает фото через `POST /api/v1/files` и возвращает структурированный JSON (`category`, `name`, `color`, `characteristics`, `article`, `packaging_text`, `search_queries`).
2. **Локальный резерв (реализован):** библиотека **EasyOCR** (`EasyOCRVisionProvider`) для автономного считывания печатного текста и артикулов на CPU при недоступности GigaChat API.
3. **Архитектурный шаблон (реализован):** «Стратегия» (`BaseVisionProvider`, `FallbackVisionProvider`), изолирующая бизнес-логику от конкретного провайдера.

### 2. Варианты интеграции с 1С:УНФ

| Параметр | HTTP-сервис в расширении (.cfe) | OData (Стандартный интерфейс) | Web-сервисы (SOAP) |
| :--- | :--- | :--- | :--- |
| **Модификация конфигурации** | Расширение без снятия с поддержки | Без модификации (типовой флаг) | Требует изменений или расширения |
| **Производительность** | Высокая (прямой запрос BSL к таблицам остатков) | Средняя (накладные расходы OData-транслятора) | Низкая (тяжелый XML) |
| **Получение остатков** | Точный расчет по `ЗапасыНаСкладах.Остатки` | Сложные запросы к нескольким сущностям | Требует ручной сериализации в XML |
| **Формат данных** | Компактный JSON | OData JSON / XML с метаданными | XML |
| **Безопасность** | Строго ограниченные эндпоинты | Открывает доступ к большинству справочников | Ограниченные методы |

**Выбор интеграции (реализован):** **HTTP-сервис 1С `Бот_КаталогТоваров` в расширении `BotCatalog.cfe`** (`/unf_bot/hs/bot_api`):
- `GET /v1/ping` — проверка доступности и количества активной номенклатуры;
- `GET /v1/search` — поиск и ранжирование по наименованию, артикулу, категории, характеристикам и доп. реквизитам;
- `GET /v1/item/{id}` — детальная карточка с остатками в разрезе складов;
- `GET /v1/item/{id}/image` — двоичное изображение из `НоменклатураПрисоединенныеФайлы`.

### 3. Результирующий стек технологий

- **Язык разработки:** Python 3.11.13.
- **Веб-фреймворк:** **FastAPI** (`>=0.116.0`) + **Uvicorn** (`backend/app/main.py`).
- **СУБД:** **PostgreSQL 19** (`unf_bot`, управление через pgAdmin).
- **ORM и миграции:** **SQLAlchemy 2.0 (asyncio)** + **asyncpg** + **Alembic**.
- **Конфигурация:** **python-dotenv** (`load_dotenv()` через `load_env()`) + **pydantic-settings**.
- **HTTP-клиент:** **httpx** (асинхронные вызовы к MAX Bot API, GigaChat API и 1С:УНФ).
- **Платформа 1С:** **1С:Предприятие 8.5.1 (учебная)**, конфигурация «1С:Управление нашей фирмой 3.0.13», публикация на **Apache 2.4** (`wsap24t.dll`, порт `8081`).
- **Мессенджер:** **MAX Bot API** (`https://platform-api2.max.ru`, обязательный хост с 19.07.2026; TLS через корневой сертификат Минцифры, авторизация `Authorization: <token>`, лимит 30 req/s, `type=image`), режимы Webhook (`POST /subscriptions`, порт 443, `X-Max-Bot-Api-Secret` через `hmac.compare_digest`) и Long Polling (`GET /updates`, интервал ≥ 300 мс).

---

## Диаграмма взаимодействия компонентов системы

```mermaid
sequenceDiagram
    autonumber
    actor User as Пользователь
    participant MAX as Платформа MAX / Web UI
    participant App as Сервис интеграции (FastAPI)
    participant DB as База данных (PostgreSQL)
    participant AI as Модуль ИИ (GigaChat API)
    participant UNF as 1С:УНФ 3.0 (HTTP-сервис)

    User->>MAX: Отправляет фото товара
    MAX->>App: POST /api/v1/webhook/max или /api/v1/search/photo
    App->>DB: Запись события в search_logs (статус PENDING)
    opt Запрос из MAX
        App->>MAX: Скачивание бинарных данных изображения
    end
    App->>AI: Загрузка в POST /v1/files и запрос в chat/completions
    AI-->>App: JSON (category, name, color, characteristics, article, search_queries)
    App->>UNF: GET /unf_bot/hs/bot_api/v1/search?q=...&category=...
    UNF-->>App: JSON со списком товаров (id, name, article, price, stock, image)
    alt Товары найдены в каталоге
        App->>DB: Запись в search_results и обновление search_logs (SUCCESS)
        App->>MAX: Отправка карточек найденных товаров
        MAX-->>User: Отображение карточек с фото, ценой и остатком
    else Ошибка обработки
        App->>DB: Обновление search_logs (FAILED, error_message)
        App-->>User: Сообщение об ошибке (структурированный JSON / текст)
    end
```

---

## Архитектура базы данных (PostgreSQL + SQLAlchemy 2.0)

### Текущая реализованная схема (миграции `0001_initial_search_tables`, `0002_users_and_search_metrics`)

```mermaid
erDiagram
    USERS ||--o{ SEARCH_LOGS : "инициирует"
    SEARCH_LOGS ||--o{ SEARCH_RESULTS : "содержит"

    USERS {
        int id PK
        varchar max_user_id UK
        varchar username
        varchar first_name
        varchar last_name
        timestamptz created_at
        timestamptz updated_at
    }

    SEARCH_LOGS {
        int id PK
        int user_id FK
        varchar source "api / max"
        varchar external_user_id
        varchar external_chat_id
        varchar status "PENDING, SUCCESS, FAILED"
        varchar image_filename
        varchar image_hash "SHA-256"
        varchar vision_provider "gigachat / easyocr_fallback"
        text raw_ocr_text
        text recognized_json "JSON ответа Vision"
        varchar query_used
        text error_message
        int execution_time_ms
        int total_found
        timestamptz created_at
        timestamptz updated_at
    }

    SEARCH_RESULTS {
        int id PK
        int search_log_id FK
        varchar onec_item_id "UUID номенклатуры в 1С"
        varchar article
        varchar name
        varchar category
        float price
        varchar currency
        float stock
        float score
        int rank
        timestamptz created_at
    }
```

---

## План проекта практики по спринтам

### Спринт 1: Архитектурное проектирование, выбор стека и запуск репозитория
- [x] **Задача 1.1 (GitHub & Окружение):** Создание публичного репозитория `ArtemChik103/unf-photo-search-bot`. Настройка `.gitignore` (исключены `.env`, `build/`, `tools/`, `*.db`, `__pycache__/`).
- [x] **Задача 1.2 (Спецификация зависимостей):** Формирование `requirements.txt` в корне и `backend/requirements.txt`.
- [x] **Задача 1.3 (Конфигурация окружения):** Создание `.env.example` и `backend/app/core/config.py` с явным вызовом `load_dotenv()` (`load_env()`).
- [x] **Задача 1.4 (Документация практики):** Оформление `README.md` с описанием проекта, полной таблицей переменных `.env`, примером заполнения и инструкцией развертывания.
- [x] **Задача 1.5 (Проектирование БД):** Реализация моделей SQLAlchemy 2.0 (`SearchLog`, `SearchResult`) в `backend/app/db/models.py` и настройка Alembic.

### Спринт 2: Сервисный слой БД, тестовые данные 1С, базовый сервер и клиент MAX
- [x] **Задача 2.1 (Слой доступа к БД):** Применена миграция `0001_initial_search_tables` в PostgreSQL 19 (`unf_bot`), реализован `SearchRepository`.
- [x] **Задача 2.2 (Подготовка базы 1С:УНФ):** В 1С:УНФ созданы 14 товаров по 5 категориям с ценами, характеристиками, остатками на 2 складах и PNG-изображениями (`scripts/seed_unf.py`, `assets/products/`).
- [x] **Задача 2.3 (Клиент MAX Bot API):** Реализован `MaxBotClient` (`backend/app/services/max_client.py`) под актуальный API `https://platform-api2.max.ru`: отправка сообщений (до 4000 символов, без списков в Markdown), ретрай при `attachment.not.ready`, двухшаговая загрузка `POST /uploads?type=image`, скачивание вложений, поддержка `MAX_ROOT_CA_PATH` (сертификат Минцифры) и `get_updates` (Long Polling в `scripts/run_max_polling.py` с паузой ≥ 300 мс).
- [x] **Задача 2.4 (Эндпоинт Webhook и обработчик):** Реализован `POST /api/v1/webhook/max` с проверкой `X-Max-Bot-Api-Secret` через `hmac.compare_digest` (`backend/app/api/routes.py`, `backend/app/services/max_handler.py`), а также веб-форма `/` и REST API `/api/v1/search/photo`, `/api/v1/search/text`.
- [x] **Дополнительно (опционально):** Добавлена таблица `users` и `UserRepository` отдельной миграцией Alembic `0002_users_and_search_metrics`.

### Спринт 3: Модуль компьютерного зрения и HTTP-сервис 1С
- [x] **Задача 3.1 (Интеграция с GigaChat API):** Реализован `GigaChatClient` (`backend/app/services/gigachat_client.py`) — OAuth 2.0, загрузка фото в `/api/v1/files`, структурированное распознавание через `GigaChat-Pro`.
- [x] **Задача 3.1b (Fallback и Стратегия):** Вынесена абстракция `BaseVisionProvider` и реализован резервный локальный провайдер на **EasyOCR** (`EasyOCRVisionProvider` + `FallbackVisionProvider`) для автономного распознавания текста/артикулов при сбое внешнего API.
- [x] **Задача 3.2 (Обработка тегов):** Выделен Python-модуль нормализации и фильтрации шума (`backend/app/services/tag_normalizer.py`) для тегов, категорий, цветов и OCR-артикулов перед отправкой поисковых запросов в 1С.
- [x] **Задача 3.3 (Расширение 1С:УНФ):** Создано расширение `1c_extension/BotCatalog.cfe` с HTTP-сервисом `Бот_КаталогТоваров` (`/v1/ping`, `/v1/search`, `/v1/item/{id}`, `/v1/item/{id}/image`).
- [x] **Задача 3.4 (BSL-запросы):** Реализованы запросы к `Справочник.Номенклатура`, `ХарактеристикиНоменклатуры`, `НоменклатураПрисоединенныеФайлы`, `ЦеныНоменклатуры`, `ЗапасыНаСкладах.Остатки`.
- [x] **Задача 3.5 (Тестирование 1С):** Пройдены `/CheckModules`, `/CheckConfig`, `/DumpCfg`, публикация на Apache 2.4 и проверка HTTP-методов (логи в `docs/logs/`, скриншоты в `docs/screenshots/`).

### Спринт 4: Сквозная интеграция, сопоставление номенклатуры и живой бот MAX
- [x] **Задача 4.1 (Поисковый клиент 1С):** Реализован `OneCClient` (`backend/app/services/onec_client.py`).
- [x] **Задача 4.2 (Алгоритм сопоставления):** Реализовано базовое ранжирование в 1С (`score`), объединение результатов в `ProductSearchPipeline` и расширенный скоринг/переранжирование на стороне Python (`backend/app/services/reranker.py`: нечеткое совпадение `SequenceMatcher`, приоритет артикула, цвета, категории, характеристик и наличия).
- [x] **Задача 4.3 (Сквозной конвейер с MAX):** Код маршрутизации `MAX → ИИ → 1С:УНФ → MAX`, `MaxBotClient.upload_image` (`POST /uploads?type=image`, разбор `photos`), TLS-проверка Минцифры (`_build_ssl_context`), конвертация `WEBP → PNG` для GigaChat и прикрепление фото карточек из 1С (`_prepare_product_attachments` в `max_handler.py`) реализованы, покрыты автотестами и проверены в живом чате бота `@se15108981_bot` в MAX.
- [x] **Задача 4.4 (Обработка крайних случаев):** Реализованы проверка качества и размытости изображений (`inspect_image_quality`), обработка нераспознанных/пустых фото и неподдерживаемых вложений, повторные попытки (`retry`) при временных сетевых сбоях/5xx/429 и понятные подсказки пользователю в MAX.

### Спринт 5: Отказоустойчивость, тестирование, финальная документация и защита
- [x] **Задача 5.1 (Базовая отказоустойчивость):** Реализованы глобальные обработчики ошибок (`backend/app/core/errors.py`), запись статуса `FAILED`, `error_message`, `execution_time_ms`, `image_hash`, `raw_ocr_text` и `vision_provider` в `search_logs`.
- [x] **Задача 5.2 (Автотесты):** Написаны и пройдены тесты `pytest` (`backend/tests/`), включая `BaseVisionProvider` / `EasyOCR`, нормализацию тегов, переранжирование, отправку вложений MAX, метрики БД, ретраи и крайние случаи.
- [x] **Задача 5.3 (Документация):** Обновлён `README.md` (стек, `.env`, PostgreSQL, публикация 1С, запуск тестов) и `.env.example`.
- [~] **Задача 5.4 (Финализация и демонстрация):** Итоговые доработки зафиксированы в GitHub; осталось снять финальную видео-демонстрацию работы системы (Спринт 5).

---

## Спецификация файла `requirements.txt`

Актуальный список зафиксирован в корневом `requirements.txt` (и подключается из `backend/requirements.txt` через `-r ../requirements.txt`). При добавлении резервного распознавания потребуется дописать `easyocr>=1.7.1`.

---

## Спецификация файла `.env`

Актуальный шаблон находится в `.env.example`, а подробная таблица всех переменных (`APP_NAME`, `APP_ENV`, `LOG_LEVEL`, `DATABASE_URL`, `ONEC_*`, `GIGACHAT_*`, `MAX_BOT_TOKEN`, `MAX_API_BASE_URL=https://platform-api2.max.ru`, `MAX_ROOT_CA_PATH`, `MAX_WEBHOOK_SECRET`, `MAX_USE_POLLING`, `MAX_POLL_TIMEOUT_SECONDS`) — в `README.md`.
