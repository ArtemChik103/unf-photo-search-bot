"""Generate 14 crisp, recognizable studio-style product images for 1C:UNF seeding and vision tests."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "products"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def get_font(size: int, bold: bool = False):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/seguisb.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def draw_mouse(d: ImageDraw.ImageDraw):
    # Ergonomic black wireless mouse + scroll wheel + Logitech badge
    d.rounded_rectangle([205, 130, 435, 480], radius=110, fill="#1f242b", outline="#3c4450", width=5)
    d.line([210, 275, 430, 275], fill="#38404c", width=4)
    d.line([320, 132, 320, 275], fill="#38404c", width=4)
    d.rounded_rectangle([306, 165, 334, 232], radius=12, fill="#5b6574", outline="#9aa4b2", width=2)
    d.ellipse([300, 390, 340, 430], fill="#2d3440", outline="#4f8ef7", width=3)


def draw_keyboard_compact(d: ImageDraw.ImageDraw):
    # Dark gray compact Bluetooth keyboard with circular/rounded keys
    d.rounded_rectangle([70, 190, 570, 420], radius=24, fill="#2e333b", outline="#4d5563", width=5)
    for r in range(5):
        for c in range(13):
            x0 = 92 + c * 35
            y0 = 212 + r * 38
            if r == 4 and 3 <= c <= 8:
                if c == 3:
                    d.rounded_rectangle([x0, y0, x0 + 6 * 35 - 6, y0 + 28], radius=8, fill="#434a54", outline="#667080", width=2)
                continue
            d.rounded_rectangle([x0, y0, x0 + 28, y0 + 28], radius=10, fill="#434a54", outline="#667080", width=2)
    d.ellipse([98, 220, 114, 236], fill="#f5b041")


def draw_keyboard_rgb(d: ImageDraw.ImageDraw):
    # White mechanical RGB keyboard
    d.rounded_rectangle([70, 185, 570, 425], radius=18, fill="#f3f5f8", outline="#cfd6e0", width=5)
    colors = ["#ff4d6d", "#ff9e00", "#ffd60a", "#38b000", "#00bbf9", "#9b5de5"]
    for r in range(5):
        for c in range(13):
            x0 = 90 + c * 35
            y0 = 205 + r * 40
            glow = colors[(r + c) % len(colors)]
            d.rounded_rectangle([x0 - 2, y0 - 2, x0 + 30, y0 + 32], radius=6, fill=glow)
            d.rounded_rectangle([x0, y0, x0 + 28, y0 + 30], radius=5, fill="#ffffff", outline="#d9e0ea", width=1)


def draw_headphones(d: ImageDraw.ImageDraw):
    # Blue over-ear wireless headphones
    d.arc([165, 110, 475, 420], start=180, end=360, fill="#1f4e8c", width=28)
    d.arc([172, 118, 468, 412], start=195, end=345, fill="#2e6ec2", width=10)
    # Left earcup
    d.rounded_rectangle([135, 250, 215, 415], radius=38, fill="#1c457d", outline="#3c79cc", width=4)
    d.rounded_rectangle([185, 268, 222, 398], radius=16, fill="#263142")
    # Right earcup
    d.rounded_rectangle([425, 250, 505, 415], radius=38, fill="#1c457d", outline="#3c79cc", width=4)
    d.rounded_rectangle([418, 268, 455, 398], radius=16, fill="#263142")


def draw_cable(d: ImageDraw.ImageDraw):
    # Black braided USB-C to USB-C cable coiled
    d.arc([155, 150, 485, 460], start=0, end=360, fill="#1b1e24", width=22)
    d.arc([175, 170, 465, 440], start=0, end=360, fill="#2d323c", width=12)
    # Connectors
    d.rounded_rectangle([130, 320, 210, 365], radius=10, fill="#2b303a", outline="#7f8c9f", width=3)
    d.rounded_rectangle([95, 330, 132, 355], radius=4, fill="#c0c7d1")
    d.rounded_rectangle([430, 320, 510, 365], radius=10, fill="#2b303a", outline="#7f8c9f", width=3)
    d.rounded_rectangle([508, 330, 545, 355], radius=4, fill="#c0c7d1")


def draw_powerbank(d: ImageDraw.ImageDraw):
    # Black Anker-style powerbank with LED indicator & USB ports
    d.rounded_rectangle([195, 120, 445, 480], radius=28, fill="#1c2026", outline="#444c58", width=5)
    d.rounded_rectangle([215, 140, 425, 240], radius=16, fill="#282e37")
    for i in range(4):
        d.ellipse([280 + i * 22, 182, 294 + i * 22, 196], fill="#3ea6ff")
    # Ports at top edge preview
    d.rounded_rectangle([250, 125, 295, 138], radius=4, fill="#0d0f12", outline="#6c7685", width=2)
    d.rounded_rectangle([320, 125, 370, 138], radius=4, fill="#0d0f12", outline="#3ea6ff", width=2)


def draw_charger(d: ImageDraw.ImageDraw):
    # White GaN 65W wall charger with EU plug & USB-C ports
    d.rounded_rectangle([205, 160, 435, 410], radius=30, fill="#f7f9fc", outline="#cfd7e3", width=5)
    # Plug prongs
    d.rounded_rectangle([265, 410, 287, 470], radius=8, fill="#b0b8c4")
    d.rounded_rectangle([353, 410, 375, 470], radius=8, fill="#b0b8c4")
    # Ports
    d.rounded_rectangle([260, 210, 315, 232], radius=8, fill="#20262e")
    d.rounded_rectangle([260, 250, 315, 272], radius=8, fill="#20262e")
    d.rounded_rectangle([340, 230, 388, 258], radius=6, fill="#20262e")


def draw_lamp(d: ImageDraw.ImageDraw):
    # White minimalist Xiaomi LED desk lamp
    d.ellipse([220, 415, 420, 475], fill="#f4f6f9", outline="#cfd6e0", width=4)
    d.line([320, 435, 320, 175], fill="#eceff4", width=18)
    d.line([320, 180, 480, 180], fill="#f4f6f9", width=16)
    d.line([335, 192, 475, 192], fill="#ffe484", width=8)
    d.ellipse([308, 434, 332, 458], fill="#e85d04")


def draw_hub(d: ImageDraw.ImageDraw):
    # Space gray aluminum 6-in-1 USB-C hub
    d.rounded_rectangle([140, 240, 500, 345], radius=16, fill="#8b94a1", outline="#5a626e", width=4)
    # Cable tail
    d.line([140, 292, 85, 292], fill="#303640", width=12)
    d.rounded_rectangle([55, 276, 90, 308], radius=6, fill="#5a626e")
    # Ports
    for idx in range(3):
        d.rectangle([180 + idx * 70, 278, 225 + idx * 70, 304], fill="#1d2229", outline="#3b82f6", width=2)
    d.rectangle([405, 278, 465, 304], fill="#1d2229", outline="#d0d7e2", width=2)


def draw_stand(d: ImageDraw.ImageDraw):
    # Silver folding laptop stand
    d.polygon([(140, 430), (500, 430), (460, 405), (180, 405)], fill="#c8d0da", outline="#8f98a6", width=3)
    d.line([190, 415, 390, 200], fill="#b7c0cc", width=22)
    d.line([450, 415, 385, 210], fill="#9aa4b2", width=16)
    d.rounded_rectangle([165, 390, 205, 425], radius=6, fill="#495057")


def draw_mug(d: ImageDraw.ImageDraw):
    # White ceramic Nordic mug
    d.arc([385, 215, 485, 365], start=-90, end=90, fill="#e2e6ec", width=22)
    d.rounded_rectangle([195, 180, 415, 425], radius=24, fill="#ffffff", outline="#cfd6e0", width=5)
    d.ellipse([195, 165, 415, 205], fill="#f1f4f8", outline="#cfd6e0", width=4)
    d.ellipse([212, 175, 398, 197], fill="#5c3d2e")


def draw_thermos(d: ImageDraw.ImageDraw):
    # Dark green stainless steel thermos bottle
    d.rounded_rectangle([240, 175, 400, 465], radius=28, fill="#1f5c43", outline="#143d2c", width=5)
    d.rounded_rectangle([252, 115, 388, 185], radius=16, fill="#c4ccd6", outline="#8c96a4", width=4)
    d.rectangle([252, 170, 388, 186], fill="#2b313a")


def draw_drill(d: ImageDraw.ImageDraw):
    # Blue/black cordless drill driver
    # Handle + battery
    d.rounded_rectangle([235, 275, 305, 425], radius=14, fill="#1e242b", outline="#38404c", width=3)
    d.rounded_rectangle([205, 415, 345, 470], radius=12, fill="#1a1f26", outline="#d9381e", width=4)
    # Motor body
    d.rounded_rectangle([175, 165, 405, 285], radius=28, fill="#0b5ed7", outline="#084298", width=5)
    # Chuck
    d.polygon([(405, 185), (495, 200), (495, 250), (405, 265)], fill="#2b3038", outline="#6c757d", width=3)
    d.rectangle([495, 218, 535, 232], fill="#adb5bd")


def draw_tape(d: ImageDraw.ImageDraw):
    # Yellow/black measuring tape 5m
    d.rounded_rectangle([170, 175, 435, 425], radius=75, fill="#f5b800", outline="#212529", width=16)
    d.ellipse([235, 235, 370, 365], fill="#212529")
    d.rectangle([420, 385, 535, 422], fill="#f8d210", outline="#212529", width=3)
    d.rectangle([525, 375, 540, 435], fill="#6c757d")


PRODUCTS = [
    ("LOGI-M330-BLK", "Беспроводная мышь Logitech M330 Silent Plus", "Компьютерная периферия", "Logitech M330 | 2.4 GHz | Black", "#eef2f7", draw_mouse),
    ("KEY-K380-GRY", "Клавиатура беспроводная Logitech K380", "Компьютерная периферия", "Logitech K380 | Bluetooth | Dark Gray", "#eef2f7", draw_keyboard_compact),
    ("MECH-RK61-WHT", "Механическая клавиатура RK61 RGB", "Компьютерная периферия", "RK61 | Red Switch | RGB White", "#eef2f7", draw_keyboard_rgb),
    ("HP-SONY-WH720", "Беспроводные наушники Sony WH-CH720N", "Компьютерная периферия", "Sony WH-CH720N | ANC | Blue", "#eef2f7", draw_headphones),
    ("CBL-USBC-2M", "Кабель Baseus USB-C 100W 2м", "Кабели и зарядные устройства", "Baseus USB-C | 100W PD | 2m Black", "#f4f6f8", draw_cable),
    ("PWR-ANK-20K", "Внешний аккумулятор Anker PowerCore 20000", "Кабели и зарядные устройства", "Anker 20000 mAh | 22.5W", "#f4f6f8", draw_powerbank),
    ("CHG-GAN-65W", "Зарядное устройство Ugreen GaN 65W", "Кабели и зарядные устройства", "Ugreen GaN 65W | 2x USB-C", "#e9eff7", draw_charger),
    ("LMP-XIA-LED1", "Настольная лампа Xiaomi Mi LED 1S", "Умное освещение и аксессуары", "Xiaomi Mi Lamp 1S | Wi-Fi | White", "#edf2f8", draw_lamp),
    ("HUB-UGR-6IN1", "USB-C хаб Ugreen 6-в-1 HDMI 4K", "Умное освещение и аксессуары", "Ugreen 6-in-1 | HDMI 4K | Gray", "#eef2f7", draw_hub),
    ("STN-ALU-LAP", "Подставка для ноутбука NexStand Pro", "Умное освещение и аксессуары", "NexStand Pro | Aluminum | Silver", "#eef2f7", draw_stand),
    ("MUG-CER-WHT", "Кружка керамическая Nordic Matte 350 мл", "Посуда и товары для дома", "Nordic Matte | Ceramic 350ml", "#f2ede7", draw_mug),
    ("TRM-STL-500", "Термос из нержавеющей стали 500 мл", "Посуда и товары для дома", "Thermos 500ml | Steel 304 | Green", "#eef5f0", draw_thermos),
    ("DRL-BOS-12V", "Аккумуляторный шуруповерт Bosch GSR 120-LI", "Электроинструменты", "Bosch GSR 120-LI | 12V | 30Nm", "#eef3fa", draw_drill),
    ("TAPE-PRO-5M", "Рулетка измерительная Stanley FatMax 5м", "Электроинструменты", "Stanley FatMax | 5m x 32mm", "#f7f5eb", draw_tape),
]


def main() -> None:
    font_title = get_font(22, bold=True)
    font_sub = get_font(18, bold=False)

    for art, name, cat, badge, bg, drawer in PRODUCTS:
        img = Image.new("RGB", (640, 640), bg)
        d = ImageDraw.Draw(img)
        # Subtle card frame
        d.rounded_rectangle([24, 24, 616, 616], radius=24, fill="#ffffff", outline="#dce3ec", width=3)
        d.rounded_rectangle([40, 40, 600, 96], radius=12, fill="#f5f7fa")
        d.text((58, 56), f"ART: {art}", fill="#1f2937", font=font_title)
        drawer(d)
        d.rounded_rectangle([40, 515, 600, 594], radius=12, fill="#1f2937")
        d.text((58, 526), name[:42], fill="#ffffff", font=font_title)
        d.text((58, 558), badge, fill="#93c5fd", font=font_sub)
        img.save(OUT_DIR / f"{art}.png", format="PNG")
    print(f"Generated {len(PRODUCTS)} images in {OUT_DIR}")


if __name__ == "__main__":
    main()
