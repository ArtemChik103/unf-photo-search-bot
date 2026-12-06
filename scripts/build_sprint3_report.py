"""Generate Отчет_Спринт_3.pdf and Отчет_Спринт_3.txt matching Sprint 1/2 report styling with real logs and screenshots."""

import base64
import html
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS_DIR = ROOT / "docs" / "screenshots"
LOGS_DIR = ROOT / "docs" / "logs"
OUT_PDF = ROOT / "Отчет_Спринт_3.pdf"
OUT_TXT = ROOT / "Отчет_Спринт_3.txt"


def img_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def load_logs() -> tuple[str, str, str]:
    log_e2e = (LOGS_DIR / "e2e_verify_sprint3.txt").read_text(encoding="utf-8-sig").strip()
    log_pg = (LOGS_DIR / "postgres_sprint3.txt").read_text(encoding="utf-8-sig").strip()
    log_pytest = (LOGS_DIR / "pytest_results_sprint3.txt").read_text(encoding="utf-8-sig").strip()
    return log_e2e, log_pg, log_pytest


def build_txt(log_e2e: str, log_pg: str, log_pytest: str) -> str:
    return f"""================================================================================
ОТЧЕТ ПО СПРИНТУ 3 (МОДУЛИ РАСПОЗНАВАНИЯ, РАНЖИРОВАНИЯ, НАДЕЖНОСТИ И БД)
================================================================================
Проект:              Чат-бот MAX для поиска товаров по фото в 1С:УНФ
Сложность:           2
Направление:         Практика
Стек:                FastAPI, GigaChat API, EasyOCR, 1С:УНФ 3.0 (.cfe), Apache 2.4, PostgreSQL 19
Репозиторий GitHub:  https://github.com/ArtemChik103/unf-photo-search-bot

--------------------------------------------------------------------------------
1. СТРАТЕГИЯ КОМПЬЮТЕРНОГО ЗРЕНИЯ И РЕЗЕРВНЫЙ OCR (EasyOCR)
--------------------------------------------------------------------------------
Реализован шаблон проектирования «Стратегия» в модуле backend/app/services/vision_provider.py:
- BaseVisionProvider — абстрактный базовый класс (метод recognize_product).
- GigaChatClient (backend/app/services/gigachat_client.py) — основной провайдер (OAuth 2.0 + GigaChat-Pro) с повторными попытками (retry) при временных сетевых сбоях и статусах 429/500/502/503/504.
- EasyOCRVisionProvider — локальный резервный провайдер на базе EasyOCR (easyocr>=1.7.1, языки ru,en, ленивая инициализация reader в asyncio.to_thread). Извлекает печатный текст упаковки, raw_ocr_text, определяет цвет и артикул (включая исправление OCR-подмен кириллицы, например LOGI-MЗЗО-BLK -> LOGI-M330-BLK).
- FallbackVisionProvider — оркестратор провайдеров: при сбое внешнего API или пустом ответе автоматически переключается на локальный EasyOCR (записывая vision_provider="easyocr_fallback").
- inspect_image_quality — проверка входного изображения через Pillow (минимальный размер сторон, пустые/однотонные кадры, оценка резкости границ).

--------------------------------------------------------------------------------
2. НОРМАЛИЗАЦИЯ ТЕГОВ И УЛУЧШЕННОЕ РАНЖИРОВАНИЕ НА PYTHON
--------------------------------------------------------------------------------
- Модуль backend/app/services/tag_normalizer.py:
  * normalize_text и tokenize — приведение регистра, замена «ё» -> «е», очистка пунктуации и фильтрация шумовых стоп-слов (STOP_WORDS).
  * normalize_color и normalize_category — приведение синонимов цветов (COLOR_SYNONYMS) и категорий (CATEGORY_ALIASES) к единому виду.
  * extract_article_candidates и normalize_ocr_article_token — выделение артикулов с контекстным восстановлением цифр и латиницы.
  * build_query_candidates — формирование дедуплицированных пар (q, category) для запросов в 1С.
- Модуль backend/app/services/reranker.py:
  * score_product_match и rerank_products — многокритериальное переранжирование кандидатов из 1С: базовая оценка 1С (score) + бонус за точное/частичное совпадение артикула + нечеткое сравнение наименований (difflib.SequenceMatcher и пересечение токенов) + совпадение OCR-текста, категории, цвета, характеристик и наличия остатка на складе.

--------------------------------------------------------------------------------
3. РАСШИРЕНИЕ БАЗЫ ДАННЫХ POSTGRESQL И МЕТРИКИ (ALEMBIC 0002)
--------------------------------------------------------------------------------
- В backend/app/db/models.py и repository.py добавлены:
  * таблица users (max_user_id, username, first_name, last_name, created_at, updated_at) и репозиторий UserRepository (метод upsert_max_user);
  * новые поля в search_logs: user_id (FK -> users.id), image_hash (SHA-256), vision_provider, raw_ocr_text, execution_time_ms.
- Создана и применена к БД PostgreSQL 19 (unf_bot) миграция:
  backend/alembic/versions/0002_users_and_search_metrics.py.
- В веб-интерфейсе (backend/app/static/index.html) и ответе /api/v1/search/photo отображаются провайдер распознавания, время выполнения (мс) и SHA-256 хеш изображения.

--------------------------------------------------------------------------------
4. ОБРАБОТКА ВЛОЖЕНИЙ MAX, РЕТРАИ И КРАЙНИЕ СЛУЧАИ
--------------------------------------------------------------------------------
- В max_handler.py добавлено получение изображений найденных карточек из 1С (onec.get_item_image) и их загрузка в MAX Bot API (max_client.upload_image -> attachments[] до 3 фото на сообщение, с учетом лимита MAX и раздельного отображения text и attachments[]).
- Добавлена обработка крайних случаев:
  * размытые, пустые и слишком маленькие фото -> понятная подсказка пользователю в MAX и статус HTTP 422 (blurry_image / invalid_image_quality / unrecognized_image) в REST API;
  * неподдерживаемые типы вложений в MAX (стикеры, аудио, файлы) -> дружелюбная инструкция;
  * временные сетевые сбои и 429/5xx в GigaChatClient, OneCClient и MaxBotClient -> повторные попытки (retry) с задержкой, а на webhook MAX — корректный ответ HTTP 200.

--------------------------------------------------------------------------------
5. РЕЗУЛЬТАТЫ ТЕСТИРОВАНИЯ И ПРОВЕРКИ POSTGRESQL
--------------------------------------------------------------------------------
[1] Модульные и интеграционные тесты (pytest -v):
{log_pytest}

[2] Сквозная живая проверка (python scripts/e2e_verify.py: Apache + 1С:УНФ + FastAPI + GigaChat + PostgreSQL):
{log_e2e}

[3] Состояние PostgreSQL 19 (база unf_bot после миграции 0002 и живых запросов):
{log_pg}

--------------------------------------------------------------------------------
6. СТАТУС ПРОЕКТА И СЛЕДУЮЩИЕ ШАГИ
--------------------------------------------------------------------------------
- Выполнены все программные задачи плана (Спринты 1–5): архитектура Vision + EasyOCR fallback, нормализация тегов, переранжирование, миграция PostgreSQL 0002, отправка вложений MAX, ретраи, крайние случаи, тесты (15 passed) и сквозная проверка с 1С:УНФ.
- На этапе финальной сдачи после прохождения модерации бота на платформе MAX остается:
  1) подставить боевой MAX_BOT_TOKEN в .env и проверить сценарий в живом чате мессенджера MAX;
  2) записать финальную видео-демонстрацию работы системы.
"""


def build_html(log_e2e: str, log_pg: str, log_pytest: str) -> str:
    shot_s3 = img_data_uri(SHOTS_DIR / "06_web_ui_sprint3_metrics.png")
    e2e_esc = html.escape(log_e2e)
    pg_esc = html.escape(log_pg)
    pytest_esc = html.escape(log_pytest)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<style>
  @page {{
    size: A4 portrait;
    margin: 14mm 14mm 16mm 14mm;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 9.4pt;
    line-height: 1.42;
    color: #1e293b;
    margin: 0;
  }}
  .header-box {{
    border: 1.5px solid #2b7bba;
    background: #eef6fc;
    border-radius: 10px;
    padding: 12px 16px;
    margin-bottom: 14px;
  }}
  .header-title {{
    color: #155a96;
    font-size: 13pt;
    font-weight: 700;
    margin: 0 0 8px 0;
    letter-spacing: 0.2px;
  }}
  .meta-grid {{
    width: 100%;
    border-collapse: collapse;
    font-size: 9pt;
  }}
  .meta-grid td {{
    padding: 2px 8px 2px 0;
    vertical-align: top;
    border: none;
  }}
  .meta-label {{ font-weight: 600; color: #334155; }}
  h2 {{
    color: #155a96;
    font-size: 11pt;
    font-weight: 700;
    margin: 13px 0 6px 0;
    padding-bottom: 3px;
    border-bottom: 1px solid #cbd5e1;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 7px 0; text-align: left; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; text-align: left; }}
  li {{ margin-bottom: 3px; text-align: left; }}
  code {{
    font-family: Consolas, "Courier New", monospace;
    font-size: 8.3pt;
    background: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    color: #0f172a;
  }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 10px 0;
    font-size: 8.2pt;
  }}
  table.data th {{
    background: #e8eef5;
    color: #0f172a;
    font-weight: 700;
    text-align: left;
    padding: 5px 7px;
    border: 1px solid #cbd5e1;
  }}
  table.data td {{
    padding: 4.5px 7px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  table.data td.ok {{ color: #15803d; font-weight: 600; text-align: center; white-space: nowrap; }}
  .log-box {{
    font-family: Consolas, "Courier New", monospace;
    font-size: 7.7pt;
    line-height: 1.34;
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-left: 3px solid #2b7bba;
    border-radius: 5px;
    padding: 8px 10px;
    white-space: pre-wrap;
    word-break: break-word;
    text-align: left;
    margin: 6px 0 10px 0;
    page-break-inside: avoid;
  }}
  .note-box {{
    background: #f0fdf4;
    border: 1px solid #86efac;
    border-radius: 6px;
    padding: 7px 10px;
    font-size: 8.7pt;
    margin: 6px 0 10px 0;
    page-break-inside: avoid;
  }}
  .shot-card {{
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 8px;
    margin: 8px 0 12px 0;
    background: #ffffff;
    page-break-inside: avoid;
  }}
  .shot-caption {{
    font-size: 8.6pt;
    font-weight: 600;
    color: #155a96;
    margin-bottom: 6px;
  }}
  .shot-card img {{
    width: 100%;
    max-height: 118mm;
    object-fit: contain;
    display: block;
    border-radius: 4px;
    border: 1px solid #e2e8f0;
  }}
  .page-break {{ page-break-before: always; }}
</style>
</head>
<body>

<div class="header-box">
  <div class="header-title">ОТЧЕТ ПО СПРИНТУ 3 (МОДУЛИ ИИ, РАНЖИРОВАНИЕ, НАДЕЖНОСТЬ И БД)</div>
  <table class="meta-grid">
    <tr>
      <td><span class="meta-label">Проект:</span> Чат-бот MAX для поиска товаров по фото в 1С:УНФ</td>
      <td><span class="meta-label">Сложность:</span> 2</td>
    </tr>
    <tr>
      <td><span class="meta-label">Направление:</span> Практика</td>
      <td><span class="meta-label">Стек:</span> FastAPI, GigaChat API, EasyOCR, 1С:УНФ 3.0 (.cfe), PostgreSQL 19</td>
    </tr>
    <tr>
      <td colspan="2"><span class="meta-label">Репозиторий GitHub:</span> https://github.com/ArtemChik103/unf-photo-search-bot</td>
    </tr>
  </table>
</div>

<h2>1. СТРАТЕГИЯ РАСПОЗНАВАНИЯ И ЛОКАЛЬНЫЙ РЕЗЕРВ EASYOCR</h2>
<p>Реализован архитектурный паттерн «Стратегия» в модуле <code>backend/app/services/vision_provider.py</code>, изолирующий бизнес-логику поиска от конкретного провайдера компьютерного зрения:</p>

<table class="data">
  <thead>
    <tr>
      <th>Компонент</th>
      <th>Файл</th>
      <th>Назначение и ключевые механизмы</th>
      <th>Статус</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>BaseVisionProvider</code></td>
      <td><code>services/vision_provider.py</code></td>
      <td>Абстрактный интерфейс распознавания (<code>recognize_product</code>)</td>
      <td class="ok">Готово</td>
    </tr>
    <tr>
      <td><code>GigaChatClient</code></td>
      <td><code>services/gigachat_client.py</code></td>
      <td>Основной провайдер (<code>GigaChat-Pro</code>), кеширование OAuth-токена и повторы при сбоях <code>429/5xx</code></td>
      <td class="ok">Готово</td>
    </tr>
    <tr>
      <td><code>EasyOCRVisionProvider</code></td>
      <td><code>services/vision_provider.py</code></td>
      <td>Локальный резерв (<code>easyocr&gt;=1.7.1</code>, <code>ru,en</code>, ленивая загрузка в <code>asyncio.to_thread</code>), сохранение <code>raw_ocr_text</code></td>
      <td class="ok">Готово</td>
    </tr>
    <tr>
      <td><code>FallbackVisionProvider</code></td>
      <td><code>services/vision_provider.py</code></td>
      <td>Автоматическое переключение на <code>EasyOCR</code> при ошибке внешнего API или пустом распознавании</td>
      <td class="ok">Готово</td>
    </tr>
    <tr>
      <td><code>inspect_image_quality</code></td>
      <td><code>services/vision_provider.py</code></td>
      <td>Проверка размера, однотонности и резкости краев через Pillow для отсечения размытых фото</td>
      <td class="ok">Готово</td>
    </tr>
  </tbody>
</table>

<h2>2. НОРМАЛИЗАЦИЯ ТЕГОВ И PYTHON-ПЕРЕРАНЖИРОВАНИЕ</h2>
<ul>
  <li><strong>Модуль нормализации (<code>backend/app/services/tag_normalizer.py</code>):</strong> приведение «ё» &rarr; «е», очистка пунктуации и шумовых стоп-слов (<code>STOP_WORDS</code>), унификация цветов (<code>COLOR_SYNONYMS</code>) и категорий (<code>CATEGORY_ALIASES</code>), выделение артикулов с контекстным исправлением OCR-подмен кириллицы (например, <code>LOGI-MЗЗО-BLK</code> &rarr; <code>LOGI-M330-BLK</code>), дедупликация поисковых пар <code>(q, category)</code>.</li>
  <li><strong>Модуль переранжирования (<code>backend/app/services/reranker.py</code>):</strong> вычисление итоговой оценки <code>score_product_match</code> поверх базового балла 1С с учетом точного/частичного совпадения артикула, нечеткого сходства названий (<code>SequenceMatcher</code> + пересечение токенов), цвета, категории, характеристик и наличия товара на складе.</li>
</ul>

<h2>3. РАСШИРЕНИЕ СХЕМЫ POSTGRESQL (МИГРАЦИЯ 0002)</h2>
<p>В <code>backend/app/db/models.py</code> и <code>repository.py</code> добавлена таблица <code>users</code> (репозиторий <code>UserRepository</code> для профилей MAX) и аналитические поля в <code>search_logs</code>: <code>user_id</code>, <code>image_hash</code> (SHA-256), <code>vision_provider</code>, <code>raw_ocr_text</code> и <code>execution_time_ms</code>. Применена миграция <code>0002_users_and_search_metrics</code>.</p>

<div class="shot-card">
  <div class="shot-caption">Рис. 1. Веб-интерфейс FastAPI после доработок Спринта 3: нормализация категории/цвета, провайдер, время (мс) и оценка релевантности</div>
  <img src="{shot_s3}" alt="Web UI Sprint 3 Metrics" />
</div>

<div class="page-break"></div>

<h2>4. ВЛОЖЕНИЯ MAX BOT API, РЕТРАИ И КРАЙНИЕ СЛУЧАИ</h2>
<ul>
  <li><strong>Отправка фото из 1С в MAX (<code>max_handler.py</code>):</strong> функция <code>_prepare_product_attachments</code> забирает изображения найденных позиций из 1С (<code>/v1/item/{{id}}/image</code>), загружает их через двухшаговый <code>POST /uploads?type=image</code> и прикрепляет в <code>attachments[]</code> (до 3 фото с учетом ретрая <code>attachment.not.ready</code> и раздельного рендеринга <code>text</code> и <code>attachments[]</code> в MAX).</li>
  <li><strong>Обработка крайних случаев и отказоустойчивость:</strong> размытые/пустые фото отклоняются с понятной подсказкой (<code>422 blurry_image</code> / <code>invalid_image_quality</code> в API и предупреждение в чате MAX); неподдерживаемые вложения (стикеры, аудио) получают текстовую инструкцию; в <code>GigaChatClient</code>, <code>OneCClient</code> и <code>MaxBotClient</code> добавлены повторы при сетевых сбоях и кодах <code>429/5xx</code>; webhook MAX всегда возвращает HTTP 200.</li>
</ul>

<div class="log-block" style="page-break-inside: avoid;">
  <p style="page-break-after: avoid;"><strong>Лог сквозной живой проверки (<code>python scripts/e2e_verify.py</code>: Apache + 1С:УНФ + FastAPI + GigaChat + PostgreSQL):</strong></p>
  <div class="log-box">{e2e_esc}</div>
</div>

<div class="log-block" style="page-break-inside: avoid;">
  <p style="page-break-after: avoid;"><strong>Лог состояния базы данных PostgreSQL 19 (<code>unf_bot</code>) после миграции <code>0002_users_and_search_metrics</code>:</strong></p>
  <div class="log-box">{pg_esc}</div>
</div>

<div class="log-block" style="page-break-inside: avoid;">
  <p style="page-break-after: avoid;"><strong>Лог прохождения расширенного набора автотестов (<code>pytest -v</code>, 15/15):</strong></p>
  <div class="log-box">{pytest_esc}</div>
</div>

<h2>5. ИТОГИ ЭТАПА И ГОТОВНОСТЬ К ЗАЩИТЕ</h2>
<div class="note-box">
  <strong>Выполнены все программные задачи плана (Спринты 1–5):</strong> стратегия <code>BaseVisionProvider</code> с резервным <code>EasyOCR</code>, нормализация тегов, Python-переранжирование, миграция PostgreSQL <code>0002</code>, прикрепление фото карточек MAX, ретраи и крайние случаи. После прохождения модерации бота MAX остается указать <code>MAX_BOT_TOKEN</code> в <code>.env</code>, проверить живой диалог в мессенджере и записать видео-демонстрацию.
</div>

</body>
</html>
"""


def main() -> None:
    log_e2e, log_pg, log_pytest = load_logs()

    txt_content = build_txt(log_e2e, log_pg, log_pytest)
    OUT_TXT.write_text(txt_content, encoding="utf-8")
    print("Generated TXT:", OUT_TXT, "bytes:", OUT_TXT.stat().st_size)

    html_content = build_html(log_e2e, log_pg, log_pytest)
    tmp_html = ROOT / "build" / "sprint3_report.html"
    tmp_html.parent.mkdir(parents=True, exist_ok=True)
    tmp_html.write_text(html_content, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.goto(tmp_html.resolve().as_uri(), wait_until="load")
        page.pdf(
            path=str(OUT_PDF),
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template="<div></div>",
            footer_template=(
                '<div style="width:100%;text-align:center;font-family:Segoe UI,Arial,sans-serif;'
                'font-size:8.5pt;color:#64748b;"><span class="pageNumber"></span></div>'
            ),
            margin={"top": "12mm", "bottom": "14mm", "left": "12mm", "right": "12mm"},
        )
        browser.close()
    print("Generated PDF:", OUT_PDF, "bytes:", OUT_PDF.stat().st_size)


if __name__ == "__main__":
    main()
