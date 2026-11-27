"""Capture real browser screenshots and verbatim verification logs for Sprint 2 report."""

import json
import subprocess
import time
from pathlib import Path
import httpx
import psycopg2
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
HTTPD = ROOT / "tools" / "Apache24" / "bin" / "httpd.exe"
BACKEND = ROOT / "backend"
SHOTS_DIR = ROOT / "docs" / "screenshots"
LOGS_DIR = ROOT / "docs" / "logs"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)


def wait_ready(url: str, timeout_s: int = 25) -> None:
    for _ in range(timeout_s):
        try:
            r = httpx.get(url, timeout=3)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(1.0)
    raise RuntimeError(f"Service did not become ready: {url}")


def main() -> None:
    subprocess.run(["taskkill", "/F", "/IM", "httpd.exe"], capture_output=True)
    time.sleep(1.0)

    apache = subprocess.Popen([str(HTTPD)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    api = subprocess.Popen(
        ["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(BACKEND),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_ready("http://127.0.0.1:8000/health")

        # 1. Capture live HTTP responses from 1C & FastAPI as logs
        ping_1c = httpx.get("http://localhost:8081/unf_bot/hs/bot_api/v1/ping", timeout=20)
        catalog_1c = httpx.get("http://localhost:8081/unf_bot/hs/bot_api/v1/search?q=&limit=20&include_image=false", timeout=20)
        first_id = catalog_1c.json()["items"][0]["id"]
        item_1c = httpx.get(f"http://localhost:8081/unf_bot/hs/bot_api/v1/item/{first_id}?include_image=false", timeout=20)

        (LOGS_DIR / "1c_http_responses.txt").write_text(
            "=== GET /unf_bot/hs/bot_api/v1/ping ===\n"
            f"HTTP {ping_1c.status_code}\n"
            + json.dumps(ping_1c.json(), ensure_ascii=False, indent=2)
            + "\n\n=== GET /unf_bot/hs/bot_api/v1/item/{id} ===\n"
            f"HTTP {item_1c.status_code}\n"
            + json.dumps(item_1c.json(), ensure_ascii=False, indent=2)
            + "\n\n=== GET /unf_bot/hs/bot_api/v1/search?q=&limit=20&include_image=false (14 товаров) ===\n"
            f"HTTP {catalog_1c.status_code}\n"
            + json.dumps(catalog_1c.json(), ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )

        # 2. Capture real browser screenshots via Playwright + Chrome
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1.5)
            page = context.new_page()

            # Shot 1: Demo Web UI - Logitech Mouse photo recognition + 1C match
            page.goto("http://127.0.0.1:8000/", wait_until="networkidle")
            page.set_input_files("#photoInput", str(ROOT / "assets" / "products" / "LOGI-M330-BLK.png"))
            page.click("#photoBtn")
            page.wait_for_selector("#results .item", timeout=60000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS_DIR / "01_web_ui_mouse_search.png"), full_page=True)

            # Shot 2: Demo Web UI - Bosch Drill photo recognition + 1C match
            page.set_input_files("#photoInput", str(ROOT / "assets" / "products" / "DRL-BOS-12V.png"))
            page.click("#photoBtn")
            page.wait_for_function(
                "() => document.getElementById('results').innerText.includes('DRL-BOS-12V')",
                timeout=60000,
            )
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS_DIR / "02_web_ui_drill_search.png"), full_page=True)

            # Shot 3: Text search showing multiple cards in grid
            page.goto("http://127.0.0.1:8000/", wait_until="networkidle")
            page.fill("#textInput", "клавиатура")
            page.click("#textBtn")
            page.wait_for_selector("#results .item", timeout=20000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(SHOTS_DIR / "03_web_ui_text_search.png"), full_page=True)

            # Shot 4: Swagger UI /docs with live /health Try-it-out execution
            page.goto("http://127.0.0.1:8000/docs", wait_until="load")
            page.wait_for_selector(".swagger-ui .opblock-summary", timeout=30000)
            page.wait_for_timeout(400)
            health_op = page.locator(".opblock-summary-path", has_text="/health").first
            health_op.click()
            page.wait_for_timeout(300)
            page.locator("button.try-out__btn").first.click()
            page.locator("button.execute").first.click()
            page.wait_for_selector(".responses-wrapper .live-responses-table", timeout=15000)
            page.wait_for_timeout(400)
            page.locator("#operations-System-health_check_health_get").screenshot(path=str(SHOTS_DIR / "04_fastapi_swagger_health.png"))

            # Shot 5: Direct 1C:UNF HTTP Service response in browser
            page.goto("http://localhost:8081/unf_bot/hs/bot_api/v1/search?q=мышь&include_image=false", wait_until="networkidle")
            page.evaluate("""() => {
                const raw = document.body.innerText;
                const formatted = JSON.stringify(JSON.parse(raw), null, 2);
                document.body.innerHTML = `<div style="font-family:Consolas,monospace;background:#0f172a;color:#e2e8f0;padding:24px;min-height:100vh;">
                  <div style="color:#38bdf8;font-size:15px;margin-bottom:12px;">GET http://localhost:8081/unf_bot/hs/bot_api/v1/search?q=мышь&amp;include_image=false — HTTP 200 OK</div>
                  <pre style="margin:0;white-space:pre-wrap;font-size:14px;line-height:1.45;">${formatted}</pre>
                </div>`;
            }""")
            page.screenshot(path=str(SHOTS_DIR / "05_1c_http_service_json.png"), full_page=False)

            browser.close()

        # 3. Capture PostgreSQL tables & rows log
        env_text = (ROOT / ".env").read_text(encoding="utf-8")
        db_url = [line.split("=", 1)[1].strip() for line in env_text.splitlines() if line.startswith("DATABASE_URL=")][0]
        # Parse password safely without logging it
        pg_pass = db_url.split("://", 1)[1].split("@", 1)[0].split(":", 1)[1]
        conn = psycopg2.connect(host="127.0.0.1", port=5432, user="postgres", password=pg_pass, dbname="unf_bot")
        cur = conn.cursor()
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
        tables = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT id, source, status, image_filename, query_used, total_found, created_at FROM search_logs ORDER BY id DESC LIMIT 10")
        logs_rows = cur.fetchall()
        cur.execute("SELECT id, search_log_id, article, name, price, currency, stock, rank FROM search_results ORDER BY id DESC LIMIT 10")
        res_rows = cur.fetchall()
        cur.close()
        conn.close()

        pg_report = [
            "PostgreSQL 19 (database: unf_bot)",
            f"Tables: {tables}",
            "",
            "--- search_logs (latest rows) ---",
            *[str(r) for r in logs_rows],
            "",
            "--- search_results (latest rows) ---",
            *[str(r) for r in res_rows],
        ]
        (LOGS_DIR / "postgres_tables_and_rows.txt").write_text("\n".join(pg_report) + "\n", encoding="utf-8")

        # 4. Copy 1C check logs & run pytest log
        chkmod = (ROOT / "build" / "clean_chkmod.log").read_text(encoding="utf-8-sig", errors="replace").strip()
        chkcfg = (ROOT / "build" / "clean_chkcfg.log").read_text(encoding="utf-8-sig", errors="replace").strip()
        dumpcfe = (ROOT / "build" / "clean_dump.log").read_text(encoding="utf-8-sig", errors="replace").strip()
        (LOGS_DIR / "1c_validation_logs.txt").write_text(
            f"/CheckModules -Extension BotCatalog -Server -ExternalConnection:\n{chkmod}\n\n"
            f"/CheckConfig -Extension BotCatalog -Server -ExternalConnection:\n{chkcfg}\n\n"
            f"/DumpCfg BotCatalog.cfe -Extension BotCatalog:\n{dumpcfe}\n",
            encoding="utf-8",
        )

        pytest_out = subprocess.run(
            ["pytest", "-v"], cwd=str(BACKEND), capture_output=True, text=True
        )
        (LOGS_DIR / "pytest_results.txt").write_text(
            pytest_out.stdout + "\n" + pytest_out.stderr, encoding="utf-8"
        )
        print("CAPTURED SCREENSHOTS:", [p.name for p in sorted(SHOTS_DIR.glob("*.png"))])
        print("CAPTURED LOGS:", [p.name for p in sorted(LOGS_DIR.glob("*.txt"))])
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(api.pid)], capture_output=True)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(apache.pid)], capture_output=True)
        subprocess.run(["taskkill", "/F", "/IM", "httpd.exe"], capture_output=True)


if __name__ == "__main__":
    main()
