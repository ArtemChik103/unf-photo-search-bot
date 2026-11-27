"""Generate Отчет_Спринт_2.pdf matching Sprint 1 report styling with real screenshots and logs."""

import base64
import html
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS_DIR = ROOT / "docs" / "screenshots"
LOGS_DIR = ROOT / "docs" / "logs"
OUT_PDF = ROOT / "Отчет_Спринт_2.pdf"


def img_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def parse_1c_items() -> list[dict]:
    txt = (LOGS_DIR / "1c_http_responses.txt").read_text(encoding="utf-8")
    marker = "=== GET /unf_bot/hs/bot_api/v1/search?q=&limit=20&include_image=false (14 товаров) ===\nHTTP 200\n"
    raw_json = txt.split(marker, 1)[1].strip()
    return json.loads(raw_json)["items"]


def build_html() -> str:
    items = parse_1c_items()
    rows_html = []
    for idx, it in enumerate(items, start=1):
        chars = ", ".join(it.get("characteristics") or [])
        rows_html.append(
            f"<tr>"
            f"<td class='num'>{idx}</td>"
            f"<td><code>{html.escape(it['article'])}</code></td>"
            f"<td>{html.escape(it['name'])}</td>"
            f"<td>{html.escape(it['category'])}</td>"
            f"<td>{html.escape(chars)}</td>"
            f"<td class='num'>{it['price']} {html.escape(it['currency'])}</td>"
            f"<td class='num'>{it['stock']} {html.escape(it['unit'])}</td>"
            f"<td class='ok'>Да</td>"
            f"</tr>"
        )

    log_1c_val = html.escape((LOGS_DIR / "1c_validation_logs.txt").read_text(encoding="utf-8").strip())
    log_pg = html.escape((LOGS_DIR / "postgres_tables_and_rows.txt").read_text(encoding="utf-8").strip())
    log_pytest = html.escape((LOGS_DIR / "pytest_results.txt").read_text(encoding="utf-8").strip())

    shot_mouse = img_data_uri(SHOTS_DIR / "01_web_ui_mouse_search.png")
    shot_drill = img_data_uri(SHOTS_DIR / "02_web_ui_drill_search.png")
    shot_text = img_data_uri(SHOTS_DIR / "03_web_ui_text_search.png")
    shot_swagger = img_data_uri(SHOTS_DIR / "04_fastapi_swagger_health.png")
    shot_1c_json = img_data_uri(SHOTS_DIR / "05_1c_http_service_json.png")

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
    font-size: 9.5pt;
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
    font-size: 13.5pt;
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
    margin: 14px 0 6px 0;
    padding-bottom: 3px;
    border-bottom: 1px solid #cbd5e1;
    page-break-after: avoid;
  }}
  p {{ margin: 0 0 7px 0; text-align: left; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; text-align: left; }}
  li {{ margin-bottom: 3px; text-align: left; }}
  code {{
    font-family: Consolas, "Courier New", monospace;
    font-size: 8.4pt;
    background: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    color: #0f172a;
  }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 10px 0;
    font-size: 8.1pt;
  }}
  table.data th {{
    background: #e8eef5;
    color: #0f172a;
    font-weight: 700;
    text-align: left;
    padding: 5px 6px;
    border: 1px solid #cbd5e1;
  }}
  table.data td {{
    padding: 4px 6px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  table.data td.num {{ text-align: right; white-space: nowrap; }}
  table.data td.ok {{ color: #15803d; font-weight: 600; text-align: center; }}
  .log-box {{
    font-family: Consolas, "Courier New", monospace;
    font-size: 7.9pt;
    line-height: 1.35;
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
    font-size: 8.8pt;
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
  <div class="header-title">ОТЧЕТ ПО СПРИНТУ 2 (ПРОТОТИП СИСТЕМЫ)</div>
  <table class="meta-grid">
    <tr>
      <td><span class="meta-label">Проект:</span> Чат-бот MAX для поиска товаров по фото в 1С:УНФ</td>
      <td><span class="meta-label">Сложность:</span> 2</td>
    </tr>
    <tr>
      <td><span class="meta-label">Направление:</span> Практика</td>
      <td><span class="meta-label">Стек:</span> 1С:УНФ 3.0 (.cfe), Apache 2.4, FastAPI, GigaChat API, PostgreSQL</td>
    </tr>
    <tr>
      <td colspan="2"><span class="meta-label">Репозиторий GitHub:</span> https://github.com/ArtemChik103/unf-photo-search-bot</td>
    </tr>
  </table>
</div>

<h2>1. ПОДГОТОВКА ИНФОРМАЦИОННОЙ БАЗЫ 1С:УНФ</h2>
<p>На локальной учебной платформе 1С:Предприятие 8.5.1 развернута информационная база 1С:УНФ 3.0.13 (из шаблона <code>1cv8new.dt</code>). Справочник <code>Номенклатура</code> наполнен 14 тестовыми товарами по 5 категориям с характеристиками, актуальными ценами (<code>ЦеныНоменклатуры</code>), остатками на двух складах («Основной склад» и «Витрина (розничный зал)», регистр <code>ЗапасыНаСкладах</code>) и прикреплёнными PNG-изображениями (<code>НоменклатураПрисоединенныеФайлы</code>).</p>

<table class="data">
  <thead>
    <tr>
      <th>#</th><th>Артикул</th><th>Наименование</th><th>Категория</th><th>Характеристики</th><th>Цена</th><th>Остаток</th><th>Фото</th>
    </tr>
  </thead>
  <tbody>
    {"".join(rows_html)}
  </tbody>
</table>

<div class="note-box">
  <strong>Воспроизводимость ИБ без загрузки 1.1 ГБ в Git:</strong> выгрузка полной ИБ 1С:УНФ (<code>.dt</code> ~1.14 ГБ, <code>1Cv8.1CD</code> ~2.0 ГБ) превышает лимит GitHub (100 МБ). Для воспроизведения в репозитории размещены расширение <code>1c_extension/BotCatalog.cfe</code>, скрипт наполнения <code>scripts/seed_unf.py</code> и изображения <code>assets/products/</code>.
</div>

<h2>2. HTTP-СЕРВИС 1С:УНФ В РАСШИРЕНИИ И ПУБЛИКАЦИЯ НА APACHE</h2>
<p>Разработано расширение конфигурации <code>BotCatalog</code> (файл <code>1c_extension/BotCatalog.cfe</code>) с HTTP-сервисом <code>Бот_КаталогТоваров</code> (корневой URL <code>/unf_bot/hs/bot_api</code>), опубликованное на веб-сервере Apache 2.4 (порт <code>8081</code>, модуль <code>wsap24t.dll</code>) без снятия типовой конфигурации УНФ с поддержки.</p>
<ul>
  <li><code>GET /v1/ping</code> — проверка доступности сервиса и подсчет активной номенклатуры (<code>items_count: 14</code>).</li>
  <li><code>GET /v1/search?q=&amp;category=&amp;limit=5&amp;include_image=true</code> — поиск и ранжирование по наименованию, артикулу, категории, характеристикам и доп. реквизитам.</li>
  <li><code>GET /v1/item/{{id}}</code> — детальная карточка товара с разбивкой остатков по складам.</li>
  <li><code>GET /v1/item/{{id}}/image</code> — выдача двоичного изображения из <code>НоменклатураПрисоединенныеФайлы</code>.</li>
</ul>

<div class="log-box">{log_1c_val}</div>

<div class="shot-card">
  <div class="shot-caption">Рис. 1. Ответ опубликованного HTTP-сервиса 1С:УНФ через Apache (GET /unf_bot/hs/bot_api/v1/search?q=мышь)</div>
  <img src="{shot_1c_json}" alt="1C HTTP Service JSON" />
</div>

<div class="page-break"></div>

<h2>3. СЕРВЕРНАЯ ЧАСТЬ НА PYTHON (FASTAPI + GIGACHAT API + POSTGRESQL)</h2>
<p>Реализован бэкенд в каталоге <code>backend/</code> с загрузкой секретов из <code>.env</code> через <code>load_dotenv()</code> (<code>load_env()</code>) и базой данных PostgreSQL 19 (<code>unf_bot</code>) под управлением SQLAlchemy 2.0 и Alembic:</p>
<ul>
  <li><strong>Распознавание изображений (<code>gigachat_client.py</code>):</strong> OAuth 2.0 с кешированием токена, загрузка фото в <code>POST /api/v1/files</code> и структурированный запрос в <code>GigaChat-Pro</code> (возвращает JSON: <code>category</code>, <code>name</code>, <code>color</code>, <code>characteristics</code>, <code>article</code>, <code>packaging_text</code>, <code>search_queries</code>).</li>
  <li><strong>Интеграция с 1С (<code>onec_client.py</code>) и оркестратор (<code>search_pipeline.py</code>):</strong> регистрация запроса в <code>search_logs</code> (<code>PENDING</code>) &rarr; распознавание в GigaChat &rarr; многошаговый поиск и дедупликация в 1С &rarr; сохранение результатов в <code>search_results</code> (<code>SUCCESS</code> / <code>FAILED</code>).</li>
  <li><strong>API и обработка ошибок (<code>routes.py</code>, <code>errors.py</code>):</strong> <code>/health</code>, <code>/api/v1/search/photo</code>, <code>/api/v1/search/text</code>, <code>/api/v1/items/{{id}}</code>, <code>/api/v1/logs</code>, <code>/api/v1/webhook/max</code> + веб-интерфейс тестирования <code>/</code>.</li>
</ul>

<div class="shot-card">
  <div class="shot-caption">Рис. 2. Тестовый веб-интерфейс FastAPI: распознавание фото LOGI-M330-BLK.png через GigaChat и карточка из 1С:УНФ</div>
  <img src="{shot_mouse}" alt="Web UI Mouse Search" />
</div>

<div class="shot-card">
  <div class="shot-caption">Рис. 3. Распознавание фото шуруповерта DRL-BOS-12V.png через GigaChat и сопоставление с 1С:УНФ</div>
  <img src="{shot_drill}" alt="Web UI Drill Search" />
</div>

<div class="page-break"></div>

<h2>4. ДОКУМЕНТАЦИЯ API, ТЕСТЫ И ЛОГИ POSTGRESQL</h2>

<div class="shot-card">
  <div class="shot-caption">Рис. 4. Поиск по текстовому запросу через FastAPI и вывод карточек с остатками и ценами из 1С</div>
  <img src="{shot_text}" alt="Web UI Text Search" />
</div>

<div class="shot-card">
  <div class="shot-caption">Рис. 5. Swagger UI (/docs): выполнение проверки GET /health (FastAPI + PostgreSQL + 1С:УНФ)</div>
  <img src="{shot_swagger}" alt="Swagger Health" />
</div>

<div class="log-block" style="page-break-inside: avoid;">
  <p style="page-break-after: avoid;"><strong>Лог состояния базы данных PostgreSQL 19 (<code>unf_bot</code>) после миграций Alembic и живых запросов:</strong></p>
  <div class="log-box">{log_pg}</div>
</div>

<div class="log-block" style="page-break-inside: avoid;">
  <p style="page-break-after: avoid;"><strong>Лог прохождения модульных и интеграционных тестов (<code>pytest -v</code>):</strong></p>
  <div class="log-box">{log_pytest}</div>
</div>

<h2>5. ИТОГИ ЭТАПА И ГОТОВНОСТЬ ПРОТОТИПА</h2>
<ul>
  <li>База 1С:УНФ 3.0 наполнена 14 товарами с ценами, остатками по складам и изображениями; HTTP-сервис <code>BotCatalog.cfe</code> опубликован на Apache 2.4 и проверен.</li>
  <li>Серверная часть на FastAPI интегрирована с GigaChat Vision API, HTTP-сервисом 1С и PostgreSQL (SQLAlchemy 2.0 + Alembic); модульные и сквозные тесты пройдены.</li>
  <li>Реализованы обработчики для подключения мессенджера MAX (Webhook и Long Polling) — для финального включения достаточно указать токен бота в <code>.env</code> и записать видео-демонстрацию.</li>
</ul>

</body>
</html>
"""


def main() -> None:
    html_content = build_html()
    tmp_html = ROOT / "build" / "sprint2_report.html"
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
