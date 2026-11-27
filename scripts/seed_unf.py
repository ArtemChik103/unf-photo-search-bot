"""Seed 1C:UNF build/ib with 14 realistic products, prices, stocks, characteristics, and PNG images."""

import base64
import subprocess
import time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parent.parent
V8 = r"C:\Program Files (x86)\1cv8t\8.5.1.1150\bin\1cv8t.exe"
IB = str(ROOT / "build" / "ib")
SEED_EXT = str(ROOT / "build" / "SeedHelper")
HTTPD = str(ROOT / "tools" / "Apache24" / "bin" / "httpd.exe")
IMG_DIR = ROOT / "assets" / "products"

ITEMS = [
    {
        "article": "LOGI-M330-BLK",
        "name": "Беспроводная мышь Logitech M330 Silent Plus",
        "full_name": "Мышь беспроводная Logitech M330 Silent Plus оптическая черная 1000 DPI",
        "category": "Компьютерная периферия",
        "characteristic": "Черный, 1000 DPI, 2.4 ГГц",
        "comment": "Бесшумные кнопки, USB нано-приемник, эргономичный корпус, черный цвет",
        "price": 1890,
        "stock_main": 10,
        "stock_showroom": 4,
    },
    {
        "article": "KEY-K380-GRY",
        "name": "Клавиатура беспроводная Logitech K380",
        "full_name": "Клавиатура беспроводная Logitech K380 Multi-Device Bluetooth темно-серая",
        "category": "Компьютерная периферия",
        "characteristic": "Темно-серый, Bluetooth, TKL",
        "comment": "Мультиустройство до 3 ПК/планшетов, круглые клавиши, компактная",
        "price": 3490,
        "stock_main": 5,
        "stock_showroom": 2,
    },
    {
        "article": "MECH-RK61-WHT",
        "name": "Механическая клавиатура RK61 RGB",
        "full_name": "Игровая механическая клавиатура Royal Kludge RK61 RGB белая Red Switch",
        "category": "Компьютерная периферия",
        "characteristic": "Белый, Red Switch, RGB, USB-C",
        "comment": "60% форм-фактор, линейные переключатели Red Switch, RGB подсветка",
        "price": 5290,
        "stock_main": 4,
        "stock_showroom": 1,
    },
    {
        "article": "HP-SONY-WH720",
        "name": "Беспроводные наушники Sony WH-CH720N",
        "full_name": "Наушники беспроводные Sony WH-CH720N с активным шумоподавлением синие",
        "category": "Компьютерная периферия",
        "characteristic": "Синий, ANC, Bluetooth 5.2",
        "comment": "Полноразмерные наушники с ANC, автономность до 35 часов",
        "price": 11990,
        "stock_main": 3,
        "stock_showroom": 1,
    },
    {
        "article": "CBL-USBC-2M",
        "name": "Кабель Baseus USB-C 100W 2м",
        "full_name": "Кабель Baseus Cafule USB-C - USB-C 100W PD 2 метра черный",
        "category": "Кабели и зарядные устройства",
        "characteristic": "Черный, 2 м, 100W PD, нейлон",
        "comment": "Быстрая зарядка ноутбуков и смартфонов до 100 Вт, прочная оплетка",
        "price": 790,
        "stock_main": 25,
        "stock_showroom": 7,
    },
    {
        "article": "PWR-ANK-20K",
        "name": "Внешний аккумулятор Anker PowerCore 20000",
        "full_name": "Портативный аккумулятор Anker PowerCore 20000 мАч 22.5W черный",
        "category": "Кабели и зарядные устройства",
        "characteristic": "Черный, 20000 mAh, 22.5W",
        "comment": "Power Bank 20000 мАч, USB-C + 2x USB-A, быстрая зарядка",
        "price": 4590,
        "stock_main": 7,
        "stock_showroom": 2,
    },
    {
        "article": "CHG-GAN-65W",
        "name": "Зарядное устройство Ugreen GaN 65W",
        "full_name": "Сетевое зарядное устройство Ugreen Nexode GaN 65W 3 порта белое",
        "category": "Кабели и зарядные устройства",
        "characteristic": "Белый, GaN 65W, 2x USB-C + USB-A",
        "comment": "Компактная GaN зарядка для ноутбука и телефона, евровилка",
        "price": 2690,
        "stock_main": 12,
        "stock_showroom": 3,
    },
    {
        "article": "LMP-XIA-LED1",
        "name": "Настольная лампа Xiaomi Mi LED 1S",
        "full_name": "Умная настольная LED-лампа Xiaomi Mi Desk Lamp 1S белая",
        "category": "Умное освещение и аксессуары",
        "characteristic": "Белый, 2600-5000K, Wi-Fi",
        "comment": "Регулировка яркости и цветовой температуры, умный дом",
        "price": 3890,
        "stock_main": 4,
        "stock_showroom": 2,
    },
    {
        "article": "HUB-UGR-6IN1",
        "name": "USB-C хаб Ugreen 6-в-1 HDMI 4K",
        "full_name": "Многопортовый USB-C концентратор Ugreen 6-в-1 HDMI 4K серый алюминий",
        "category": "Умное освещение и аксессуары",
        "characteristic": "Серый алюминий, HDMI 4K, 3x USB 3.0",
        "comment": "Адаптер Type-C с HDMI 4K, кардридером SD/TF и USB 3.0",
        "price": 2990,
        "stock_main": 9,
        "stock_showroom": 2,
    },
    {
        "article": "STN-ALU-LAP",
        "name": "Подставка для ноутбука NexStand Pro",
        "full_name": "Складная алюминиевая подставка для ноутбука NexStand Pro серебристая",
        "category": "Умное освещение и аксессуары",
        "characteristic": "Серебристый, алюминий, 6 уровней",
        "comment": "Эргономичная складная подставка для ноутбуков 11-17 дюймов",
        "price": 1950,
        "stock_main": 6,
        "stock_showroom": 2,
    },
    {
        "article": "MUG-CER-WHT",
        "name": "Кружка керамическая Nordic Matte 350 мл",
        "full_name": "Кружка керамическая матовая Nordic Matte 350 мл белая",
        "category": "Посуда и товары для дома",
        "characteristic": "Белый матовый, 350 мл, керамика",
        "comment": "Стильная белая кружка для кофе и чая, подходит для ПММ",
        "price": 590,
        "stock_main": 18,
        "stock_showroom": 6,
    },
    {
        "article": "TRM-STL-500",
        "name": "Термос из нержавеющей стали 500 мл",
        "full_name": "Термос вакуумный из нержавеющей стали 500 мл темно-зеленый",
        "category": "Посуда и товары для дома",
        "characteristic": "Темно-зеленый, сталь 304, 500 мл",
        "comment": "Вакуумный термос для напитков, держит температуру до 12 часов",
        "price": 2190,
        "stock_main": 9,
        "stock_showroom": 3,
    },
    {
        "article": "DRL-BOS-12V",
        "name": "Аккумуляторный шуруповерт Bosch GSR 120-LI",
        "full_name": "Дрель-шуруповерт аккумуляторная Bosch GSR 120-LI 12V синяя",
        "category": "Электроинструменты",
        "characteristic": "Синий/черный, 12V Li-Ion, 30 Нм",
        "comment": "Компактный шуруповерт 12В, 2 аккумулятора в комплекте, кейс",
        "price": 8990,
        "stock_main": 2,
        "stock_showroom": 1,
    },
    {
        "article": "TAPE-PRO-5M",
        "name": "Рулетка измерительная Stanley FatMax 5м",
        "full_name": "Рулетка строительная измерительная Stanley FatMax 5 м x 32 мм желтая",
        "category": "Электроинструменты",
        "characteristic": "Желтый/черный, 5 м, лента 32 мм",
        "comment": "Ударопрочный корпус, магнитный зацеп, усиленная лента",
        "price": 1250,
        "stock_main": 15,
        "stock_showroom": 4,
    },
]


def run_1c(args: list[str], log_name: str) -> tuple[int, str]:
    log = ROOT / "build" / f"{log_name}.log"
    cmd = [
        V8, "DESIGNER", "/F", IB, *args,
        "/DisableStartupDialogs", "/DisableStartupMessages", "/ClearCache", "/Out", str(log)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    txt = log.read_text(encoding="utf-8-sig", errors="replace").strip() if log.exists() else ""
    return res.returncode, txt


def main() -> None:
    print("1. Deleting SeedHelper if present and loading BotCatalog with /v1/seed...")
    run_1c(["/DeleteCfg", "-Extension", "SeedHelper"], "seed_del")
    ext_dir = str(ROOT / "1c_extension" / "BotCatalog")
    print("Load:", run_1c(["/LoadConfigFromFiles", ext_dir, "-Extension", "BotCatalog"], "seed_load"))
    print("Update:", run_1c(["/UpdateDBCfg", "-Extension", "BotCatalog"], "seed_upd"))
    chk = run_1c(["/CheckModules", "-Extension", "BotCatalog", "-Server", "-ExternalConnection"], "seed_chk")
    print("CheckModules:", chk)
    if chk[0] != 0:
        raise RuntimeError(f"BotCatalog check failed: {chk}")

    payload_items = []
    for item in ITEMS:
        img_path = IMG_DIR / f"{item['article']}.png"
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        payload_items.append({**item, "image_base64": b64})

    print("2. Starting Apache and calling /bot_api/v1/seed...")
    subprocess.run(["taskkill", "/F", "/IM", "httpd.exe"], capture_output=True)
    time.sleep(1.0)
    ap = subprocess.Popen([HTTPD])
    try:
        time.sleep(2.5)
        r = httpx.post("http://localhost:8081/unf_bot/hs/bot_api/v1/seed", json={"items": payload_items}, timeout=60)
        print("Seed HTTP status:", r.status_code, r.text)
        if r.status_code != 200:
            raise RuntimeError(f"Seed failed: {r.status_code} {r.text}")

        ping = httpx.get("http://localhost:8081/unf_bot/hs/bot_api/v1/ping", timeout=20)
        print("PING after seed:", ping.status_code, ping.text)

        search = httpx.get("http://localhost:8081/unf_bot/hs/bot_api/v1/search?q=мышь&limit=3", timeout=20)
        print("SEARCH(мышь):", search.status_code, search.text[:500])
        data = search.json()
        if data["items"]:
            first_id = data["items"][0]["id"]
            item_resp = httpx.get(f"http://localhost:8081/unf_bot/hs/bot_api/v1/item/{first_id}?include_image=false", timeout=20)
            print("ITEM:", item_resp.status_code, item_resp.text)
            img_resp = httpx.get(f"http://localhost:8081/unf_bot/hs/bot_api/v1/item/{first_id}/image", timeout=20)
            print("IMAGE:", img_resp.status_code, img_resp.headers.get("content-type"), len(img_resp.content))
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(ap.pid)], capture_output=True)
        subprocess.run(["taskkill", "/F", "/IM", "httpd.exe"], capture_output=True)


if __name__ == "__main__":
    main()
