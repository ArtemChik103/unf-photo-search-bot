"""Live end-to-end verification across Apache + 1C:UNF + FastAPI + GigaChat Vision API."""

import subprocess
import time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parent.parent
HTTPD = ROOT / "tools" / "Apache24" / "bin" / "httpd.exe"
BACKEND_DIR = ROOT / "backend"
SAMPLES = [
    ("LOGI-M330-BLK.png", "LOGI-M330-BLK"),
    ("DRL-BOS-12V.png", "DRL-BOS-12V"),
    ("TRM-STL-500.png", "TRM-STL-500"),
]


def main() -> None:
    subprocess.run(["taskkill", "/F", "/IM", "httpd.exe"], capture_output=True)
    time.sleep(1.0)

    apache = subprocess.Popen([str(HTTPD)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    api = subprocess.Popen(
        ["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(BACKEND_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        # Wait for FastAPI + Apache readiness
        for _ in range(20):
            try:
                r = httpx.get("http://127.0.0.1:8000/health", timeout=5)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(1.0)

        health = httpx.get("http://127.0.0.1:8000/health", timeout=15)
        print("HEALTH:", health.status_code, health.json())
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["onec_service"]["items_count"] == 14

        for fname, expected_article in SAMPLES:
            img_path = ROOT / "assets" / "products" / fname
            with img_path.open("rb") as f:
                resp = httpx.post(
                    "http://127.0.0.1:8000/api/v1/search/photo",
                    files={"file": (fname, f, "image/png")},
                    data={"limit": "3", "include_image": "false"},
                    timeout=60,
                )
            data = resp.json()
            articles = [it["article"] for it in data.get("items", [])]
            print(f"PHOTO {fname}: status={resp.status_code} recognized={data['recognition']['name']} | matched={articles}")
            assert resp.status_code == 200
            assert expected_article in articles, f"Expected {expected_article} in {articles}"

        txt_res = httpx.get("http://127.0.0.1:8000/api/v1/search/text?q=термос&include_image=false", timeout=20)
        assert txt_res.status_code == 200
        first_id = txt_res.json()["items"][0]["id"]
        print("TEXT SEARCH:", txt_res.json()["items"][0]["name"], "stock:", txt_res.json()["items"][0]["stock"])

        item_res = httpx.get(f"http://127.0.0.1:8000/api/v1/items/{first_id}?include_image=false", timeout=20)
        assert item_res.status_code == 200
        print("ITEM DETAIL warehouses:", item_res.json()["warehouses"])
        assert len(item_res.json()["warehouses"]) >= 1

        img_res = httpx.get(f"http://127.0.0.1:8000/api/v1/items/{first_id}/image", timeout=20)
        assert img_res.status_code == 200
        print("ITEM IMAGE:", img_res.status_code, img_res.headers.get("content-type"), len(img_res.content))

        logs_res = httpx.get("http://127.0.0.1:8000/api/v1/logs?limit=5", timeout=15)
        assert logs_res.status_code == 200
        print("DB LOGS COUNT:", len(logs_res.json()), "LATEST STATUS:", logs_res.json()[0]["status"])
        print("ALL E2E CHECKS PASSED!")
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(api.pid)], capture_output=True)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(apache.pid)], capture_output=True)
        subprocess.run(["taskkill", "/F", "/IM", "httpd.exe"], capture_output=True)


if __name__ == "__main__":
    main()
