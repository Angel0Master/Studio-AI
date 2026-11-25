"""Escenarios de caricatura dibujados por código (estilo vectorial plano, mismo trazo que la mascota).

escena: kitchen, bathroom, bedroom, living_room, park, city, cave, space, classroom, lab, office
momento: dia | noche
objetos: lista de emojis que se colocan en repisas, mesas o piso (emoji Noto, estilo caricatura)
Cada escenario reserva el tercio inferior para que los personajes se paren al frente.
"""
from __future__ import annotations

import hashlib
import random
from pathlib import Path

from PIL import Image, ImageDraw

W, H = 1080, 1920
S = 2  # supersampling
OUT = "#2A2438"
OW = 7 * S


def _r(d, box, fill, radius=18, outline=OUT, width=OW):
    x0, y0, x1, y1 = [v * S for v in box]
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius * S, fill=fill, outline=outline, width=width)


def _e(d, box, fill, outline=OUT, width=OW):
    d.ellipse([v * S for v in box], fill=fill, outline=outline, width=width)


def _p(d, pts, fill, outline=OUT, width=OW):
    d.polygon([(x * S, y * S) for x, y in pts], fill=fill, outline=outline, width=width)


def _grad(img, top, bottom, y0=0, y1=H):
    d = ImageDraw.Draw(img)
    t = [int(top[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bottom[i:i + 2], 16) for i in (1, 3, 5)]
    for y in range(y0 * S, y1 * S):
        k = (y - y0 * S) / max((y1 - y0) * S, 1)
        d.line([(0, y), (W * S, y)], fill=tuple(int(t[i] + (b[i] - t[i]) * k) for i in range(3)))


def _window(d, box, night, rnd):
    x0, y0, x1, y1 = box
    _r(d, box, "#1B2350" if night else "#9ED8FF", 14)
    if night:
        for _ in range(12):
            x, y = rnd.uniform(x0 + 20, x1 - 20), rnd.uniform(y0 + 20, y1 - 20)
            _e(d, (x - 4, y - 4, x + 4, y + 4), "#FFF6C8", width=0)
        _e(d, (x1 - 110, y0 + 40, x1 - 40, y0 + 110), "#FFF3B0", width=4 * S)
    else:
        for cx in (x0 + 90, x1 - 110):
            cy = y0 + rnd.uniform(60, 150)
            for dx, rr in ((-35, 32), (0, 44), (38, 30)):
                _e(d, (cx + dx - rr, cy - rr, cx + dx + rr, cy + rr), "#FFFFFF", width=0)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    d.line([(mx * S, y0 * S), (mx * S, y1 * S)], fill=OUT, width=OW)
    d.line([(x0 * S, my * S), (x1 * S, my * S)], fill=OUT, width=OW)
    d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=14 * S, outline=OUT, width=OW + 3 * S)


def _plant(d, x, y, scale=1.0):
    _r(d, (x - 45 * scale, y - 70 * scale, x + 45 * scale, y), "#E07A4F", 12)
    for dx, dy, rr in ((-40, -130, 48), (35, -140, 52), (0, -190, 55)):
        _e(d, (x + dx * scale - rr * scale, y + dy * scale - rr * scale, x + dx * scale + rr * scale,
               y + dy * scale + rr * scale), "#4CB86A")


def _floor(d, y0, color, color2=None, tiles=False):
    _r(d, (-20, y0, W + 20, H + 40), color, 0)
    if tiles and color2:
        size = 120
        for i, x in enumerate(range(-20, W + 20, size)):
            for j, y in enumerate(range(y0, H, size)):
                if (i + j) % 2:
                    d.rectangle([x * S, y * S, (x + size) * S, (y + size) * S], fill=color2)
        d.line([(0, y0 * S), (W * S, y0 * S)], fill=OUT, width=OW)


def kitchen(d, img, night, rnd):
    _grad(img, "#FFF1D6", "#F6E2BF", 0, 1300)
    _window(d, (110, 300, 500, 720), night, rnd)
    for x in (580, 800):  # alacenas
        _r(d, (x, 260, x + 200, 560), "#5BC0BE", 16)
        _e(d, (x + 90, 500, x + 110, 520), "#FFD60A", width=4 * S)
    d.line([(540 * S, 0), (540 * S, 230 * S)], fill=OUT, width=5 * S)  # lámpara
    _p(d, [(470, 300), (610, 300), (560, 230), (520, 230)], "#FF8C61")
    for j in range(4):  # azulejos
        for i in range(9):
            _r(d, (40 + i * 112, 800 + j * 60, 140 + i * 112, 850 + j * 60), "#FFFFFF" if (i + j) % 2 else "#DCEFF0",
               6, width=3 * S)
    _r(d, (-20, 1050, W + 20, 1110), "#C98B55", 8)  # encimera
    _r(d, (-20, 1110, W + 20, 1420), "#4A90A4", 0)
    for x in range(40, W, 260):
        _r(d, (x, 1140, x + 230, 1390), "#5DA9BE", 12)
        _e(d, (x + 105, 1170, x + 125, 1190), "#FFD60A", width=4 * S)
    _floor(d, 1420, "#E8D2A8", "#D9BD8C", tiles=True)
    return {"mesa": [(200, 1050), (420, 1050), (880, 1050)], "repisa": [(680, 260), (900, 260)],
            "piso": [(150, 1700)]}


def bathroom(d, img, night, rnd):
    _grad(img, "#DFF3FA", "#C5E6F2", 0, 1420)
    for j in range(0, 1420, 110):
        d.line([(0, j * S), (W * S, j * S)], fill="#B3DCEB", width=3 * S)
    _e(d, (330, 260, 750, 760), "#E9F7FF", width=OW + 2 * S)  # espejo
    _e(d, (380, 310, 700, 710), "#CDEBFA", width=0)
    _r(d, (230, 1000, 850, 1060), "#FFFFFF", 22)  # lavabo
    _r(d, (260, 1060, 820, 1420), "#7C6CF2", 14)
    _r(d, (520, 930, 560, 1000), "#B8C4D6", 6)
    _r(d, (880, 520, 1000, 880), "#FF8FA3", 14)  # toalla
    _floor(d, 1420, "#F3F6FA", "#DCE4EE", tiles=True)
    return {"mesa": [(320, 1000), (760, 1000)], "repisa": [(160, 700)], "piso": [(950, 1700)]}


def bedroom(d, img, night, rnd):
    _grad(img, "#3B3270" if night else "#E9E1FF", "#2A2456" if night else "#D7CCFF", 0, 1380)
    _window(d, (120, 280, 520, 760), night, rnd)
    _r(d, (560, 900, 1060, 1100), "#FFFFFF", 30)  # almohada/cama
    _r(d, (520, 1000, 1100, 1300), "#FF8FA3", 26)
    _r(d, (520, 1280, 1100, 1380), "#8B5E3C", 10)
    _r(d, (120, 1080, 380, 1380), "#A67C52", 12)  # buró
    _p(d, [(190, 900), (310, 900), (280, 820), (220, 820)], "#FFD60A")
    d.line([(250 * S, 900 * S), (250 * S, 1080 * S)], fill=OUT, width=6 * S)
    _floor(d, 1380, "#8E6E9E" if night else "#C9B6D9")
    return {"mesa": [(250, 1080)], "repisa": [(800, 900)], "piso": [(900, 1700)]}


def living_room(d, img, night, rnd):
    _grad(img, "#FFE8D6", "#FFD9C0", 0, 1400)
    _window(d, (600, 260, 980, 720), night, rnd)
    _r(d, (120, 320, 470, 620), "#FFFFFF", 10)  # cuadro
    _r(d, (150, 350, 440, 590), "#9ED8FF", 6)
    _p(d, [(150, 590), (260, 450), (340, 540), (390, 480), (440, 590)], "#4CB86A")
    _r(d, (80, 1000, 1000, 1180), "#2EC4B6", 40)  # sofá
    _r(d, (40, 1100, 1040, 1330), "#2EC4B6", 30)
    _r(d, (120, 1080, 520, 1200), "#3DD6C8", 24)
    _r(d, (560, 1080, 960, 1200), "#3DD6C8", 24)
    _plant(d, 1000, 1000, 0.9)
    _floor(d, 1330, "#C98B55")
    _e(d, (120, 1520, 960, 1760), "#FF9F68")  # alfombra
    return {"mesa": [(300, 1000), (780, 1000)], "repisa": [(300, 320)], "piso": [(540, 1600)]}


def park(d, img, night, rnd):
    _grad(img, "#16204A" if night else "#7CC8FF", "#3B4C8C" if night else "#CFEFFF", 0, 1150)
    if night:
        for _ in range(60):
            x, y = rnd.uniform(0, W), rnd.uniform(0, 900)
            _e(d, (x - 3, y - 3, x + 3, y + 3), "#FFFFFF", width=0)
        _e(d, (760, 200, 900, 340), "#FFF3B0")
    else:
        _e(d, (760, 180, 940, 360), "#FFD60A")
        for cx, cy in ((220, 300), (560, 460)):
            for dx, rr in ((-50, 45), (0, 62), (55, 42)):
                _e(d, (cx + dx - rr, cy - rr, cx + dx + rr, cy + rr), "#FFFFFF", width=0)
    _e(d, (-300, 900, 700, 1500), "#5BBF74" if not night else "#2E6B52")
    _e(d, (400, 950, 1400, 1550), "#4CAF68" if not night else "#285E48")
    _r(d, (-20, 1250, W + 20, H + 40), "#7BD389" if not night else "#2F6E50", 0)
    for x, y, s_ in ((150, 1250, 1.0), (930, 1230, 1.1)):
        _r(d, (x - 25 * s_, y - 230 * s_, x + 25 * s_, y), "#8B5E3C", 8)
        for dx, dy, rr in ((-70, -260, 90), (70, -270, 85), (0, -360, 105)):
            _e(d, (x + dx * s_ - rr * s_, y + dy * s_ - rr * s_, x + dx * s_ + rr * s_, y + dy * s_ + rr * s_),
               "#3E9E5A" if not night else "#2A5E43")
    _p(d, [(420, H), (660, H), (590, 1250), (490, 1250)], "#E8D2A8")
    return {"mesa": [(330, 1250), (760, 1250)], "repisa": [(540, 700)], "piso": [(300, 1600)]}


def city(d, img, night, rnd):
    _grad(img, "#141B3D" if night else "#8FD3FF", "#3A3F7A" if night else "#E0F4FF", 0, 1300)
    x = -20
    while x < W:
        bw, bh = rnd.randint(150, 240), rnd.randint(450, 950)
        col = rnd.choice(["#4B5D9C", "#5E6FB0", "#3E4C85"] if night else ["#7A8FC7", "#8EA2D6", "#6B7FBB"])
        _r(d, (x, 1300 - bh, x + bw, 1320), col, 8)
        for wy in range(1300 - bh + 40, 1260, 70):
            for wx in range(x + 25, x + bw - 40, 55):
                lit = rnd.random() < (0.6 if night else 0.15)
                d.rectangle([wx * S, wy * S, (wx + 28) * S, (wy + 38) * S], fill="#FFE08A" if lit else "#C9D6F2")
        x += bw + 10
    _r(d, (-20, 1300, W + 20, 1420), "#9AA3B5", 0)
    _r(d, (-20, 1420, W + 20, H + 40), "#4A4F63", 0)
    for xx in range(0, W, 220):
        d.rectangle([(xx + 40) * S, 1650 * S, (xx + 150) * S, 1670 * S], fill="#FFFFFF")
    return {"mesa": [(540, 1300)], "repisa": [(800, 500)], "piso": [(850, 1600)]}


def cave(d, img, night, rnd):
    _grad(img, "#5A3B28", "#3A2618", 0, H)
    for i in range(6):
        x = rnd.uniform(-100, W)
        _p(d, [(x, 0), (x + 120, 0), (x + 60, rnd.uniform(150, 320))], "#4A3020")
    _e(d, (-400, 200, 1480, 1900), "#7A5235", width=OW + 4 * S)
    for _ in range(25):
        x, y = rnd.uniform(0, W), rnd.uniform(400, 1300)
        d.line([(x * S, y * S), ((x + 60) * S, (y + 8) * S)], fill="#6A462C", width=5 * S)
    _r(d, (-20, 1350, W + 20, H + 40), "#8C6A4A", 0)
    for _ in range(14):
        x, y = rnd.uniform(0, W), rnd.uniform(1400, 1880)
        _e(d, (x - 22, y - 16, x + 22, y + 16), "#A07D5A", width=4 * S)
    return {"mesa": [(540, 1350)], "repisa": [(250, 900)], "piso": [(540, 1500)]}


def space(d, img, night, rnd):
    _grad(img, "#070B24", "#1B1F4F", 0, H)
    for _ in range(160):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(1.5, 4)
        _e(d, (x - r, y - r, x + r, y + r), "#FFFFFF", width=0)
    _e(d, (600, 260, 1000, 660), "#FF9F68")
    d.arc([520 * S, 400 * S, 1080 * S, 520 * S], 160, 380, fill="#FFE08A", width=12 * S)
    _e(d, (-500, 1350, 1580, 2600), "#5BC0BE", width=OW + 4 * S)
    for _ in range(9):
        x, y = rnd.uniform(0, W), rnd.uniform(1450, 1880)
        _e(d, (x - 40, y - 25, x + 40, y + 25), "#4AA8A6", width=4 * S)
    return {"mesa": [(540, 1350)], "repisa": [(250, 500)], "piso": [(800, 1550)]}


def classroom(d, img, night, rnd):
    _grad(img, "#FFF4D6", "#FBE7B5", 0, 1380)
    _r(d, (90, 250, 990, 800), "#2F5D4E", 14, width=OW + 6 * S)  # pizarrón
    _r(d, (110, 270, 970, 780), "#2F6B57", 8, width=0)
    for y in (380, 470, 560):
        d.line([(170 * S, y * S), (rnd.randint(500, 880) * S, y * S)], fill="#E7F2EC", width=6 * S)
    _e(d, (860, 840, 980, 960), "#FFFFFF")  # reloj
    d.line([(920 * S, 900 * S), (920 * S, 860 * S)], fill=OUT, width=5 * S)
    d.line([(920 * S, 900 * S), (950 * S, 905 * S)], fill=OUT, width=5 * S)
    _r(d, (80, 1080, 1000, 1140), "#C98B55", 8)  # escritorio
    _r(d, (120, 1140, 180, 1380), "#A06A3C", 6)
    _r(d, (900, 1140, 960, 1380), "#A06A3C", 6)
    _floor(d, 1380, "#D6B98C")
    return {"mesa": [(280, 1080), (540, 1080), (800, 1080)], "repisa": [(540, 250)], "piso": [(160, 1650)]}


def lab(d, img, night, rnd):
    _grad(img, "#E3F7F5", "#C8ECEA", 0, 1380)
    for x in (100, 560):
        _r(d, (x, 260, x + 420, 300), "#FFFFFF", 6)  # repisas
    _r(d, (-20, 1060, W + 20, 1120), "#2EC4B6", 8)
    _r(d, (-20, 1120, W + 20, 1400), "#FFFFFF", 0)
    for x in range(60, W, 250):
        _r(d, (x, 1150, x + 220, 1370), "#E8F4F3", 12)
    _floor(d, 1400, "#B9D7D5", "#A7CAC8", tiles=True)
    return {"mesa": [(200, 1060), (540, 1060), (880, 1060)], "repisa": [(220, 260), (420, 260), (700, 260)],
            "piso": [(900, 1650)]}


def office(d, img, night, rnd):
    _grad(img, "#E8EEF8", "#D3DDF0", 0, 1380)
    _window(d, (560, 260, 1000, 760), night, rnd)
    _r(d, (80, 300, 460, 700), "#FFFFFF", 10)
    for i, hgt in enumerate((140, 230, 180, 300)):
        _r(d, (120 + i * 80, 660 - hgt, 170 + i * 80, 660), ["#FF5A5F", "#FFD60A", "#2EC4B6", "#7C6CF2"][i], 4)
    _r(d, (60, 1060, 1020, 1120), "#8B5E3C", 8)
    _r(d, (100, 1120, 160, 1380), "#6E4A2E", 6)
    _r(d, (920, 1120, 980, 1380), "#6E4A2E", 6)
    _plant(d, 1000, 1060, 0.8)
    _floor(d, 1380, "#9FAAC6")
    return {"mesa": [(300, 1060), (600, 1060)], "repisa": [(270, 300)], "piso": [(150, 1650)]}


SCENES = {"kitchen": kitchen, "bathroom": bathroom, "bedroom": bedroom, "living_room": living_room, "park": park,
          "city": city, "cave": cave, "space": space, "classroom": classroom, "lab": lab, "office": office}
KEYWORDS = {"kitchen": ["kitchen", "cocina", "cook", "fridge", "cutting board", "onion", "stove"],
            "bathroom": ["bathroom", "baño", "mirror", "sink", "shower"],
            "bedroom": ["bedroom", "bed", "cama", "sleep", "night room"],
            "living_room": ["living room", "sofa", "couch", "sala", "home"],
            "park": ["park", "forest", "outside", "nature", "tree", "field", "garden", "hill"],
            "city": ["city", "street", "town", "building", "ciudad"], "cave": ["cave", "prehistoric", "stone age"],
            "space": ["space", "planet", "moon", "star", "orbit", "galaxy"],
            "classroom": ["classroom", "school", "class", "teacher"], "lab": ["lab", "science", "experiment"],
            "office": ["office", "work", "desk", "computer", "money", "bank"]}


def guess_scene(text: str) -> str:
    t = (text or "").lower()
    for name, kws in KEYWORDS.items():
        if any(k in t for k in kws):
            return name
    return "living_room"


def render_scene(escena: str, out_dir: str | Path, momento: str = "dia", objetos: list | None = None,
                 emoji_fn=None) -> Path:
    """Dibuja el escenario (cacheado) y coloca los objetos (emojis) en repisas, mesas y piso."""
    escena = escena if escena in SCENES else guess_scene(escena)
    objetos = objetos or []
    key = hashlib.md5(f"{escena}|{momento}|{objetos}|v2-fluent".encode()).hexdigest()[:12]
    out = Path(out_dir) / f"scene_{escena}_{key}.png"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(escena + momento)
    img = Image.new("RGB", (W * S, H * S), "#FFFFFF")
    d = ImageDraw.Draw(img)
    anchors = SCENES[escena](d, img, momento == "noche", rnd)
    img = img.resize((W, H), Image.LANCZOS).convert("RGBA")
    slots = anchors.get("mesa", []) + anchors.get("repisa", []) + anchors.get("piso", [])
    for (x, y), em in zip(slots, objetos):
        p = emoji_fn(em) if emoji_fn else None
        if not p:
            continue
        o = Image.open(p).convert("RGBA")
        size = 210 if y > 900 else 150
        o = o.resize((size, size), Image.LANCZOS)
        img.alpha_composite(o, (int(x - size / 2), int(y - size + 12)))
    img.convert("RGB").save(out, quality=95)
    return out
