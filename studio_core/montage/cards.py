"""Tarjetas visuales (fondos con texto grande) generadas con Pillow.
Se usan como escenas en quiz/facts/explainer o como respaldo si no hay stock."""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if draw.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _fit_font(draw, text, font_path, max_w, max_h, start=260, min_size=70):
    size = start
    while size > min_size:
        font = ImageFont.truetype(str(font_path), size)
        lines = _wrap(draw, text, font, max_w)
        lh = font.getbbox("Ag")[3] * 1.08
        if len(lines) * lh <= max_h and all(draw.textlength(l, font=font) <= max_w for l in lines):
            return font, lines, lh
        size -= 8
    font = ImageFont.truetype(str(font_path), min_size)
    return font, _wrap(draw, text, font, max_w), font.getbbox("Ag")[3] * 1.08


def make_card(
    out: str | Path,
    title: str,
    colors: dict[str, str],
    title_font: str | Path,
    subtitle: str = "",
    subtitle_font: str | Path | None = None,
    variant: str = "gradient",
    title_color: str | None = None,
    size: tuple[int, int] = (1080, 1920),
    title_y: float = 0.36,
    seed: int | None = None,
) -> Path:
    """Crea un PNG 1080x1920 con fondo de marca y un título grande.

    variant: 'gradient' (círculos suaves), 'band' (franja diagonal de acento),
             'dots' (cuadrícula de puntos), 'burst' (rayos desde el centro).
    """
    rnd = random.Random(seed if seed is not None else title)
    W, H = size
    bg1, bg2 = _rgb(colors["fondo"]), _rgb(colors["fondo_2"])
    acc = _rgb(colors["acento"])
    sec = _rgb(colors.get("secundario", colors["acento"]))
    pos = _rgb(colors.get("positivo", colors["acento"]))

    img = Image.new("RGB", (W, H), bg1)
    d = ImageDraw.Draw(img)
    for y in range(H):  # degradado vertical
        d.line([(0, y), (W, y)], fill=_mix(bg1, bg2, y / H))

    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    if variant == "gradient":
        # Cada círculo: capa de color sólido + máscara difuminada (evita bordes grises).
        base = img.convert("RGBA")
        for _ in range(5):
            r = rnd.randint(220, 520)
            x, y = rnd.randint(-100, W + 100), rnd.randint(-100, H + 100)
            c = rnd.choice([acc, sec, pos])
            mask = Image.new("L", (W, H), 0)
            ImageDraw.Draw(mask).ellipse([x - r, y - r, x + r, y + r], fill=60)
            mask = mask.filter(ImageFilter.GaussianBlur(70))
            base = Image.composite(Image.new("RGBA", (W, H), (*c, 255)), base, mask)
        img = base.convert("RGB")
    elif variant == "band":
        y0 = int(H * title_y)
        dd.polygon([(0, y0 - 330), (W, y0 - 470), (W, y0 + 300), (0, y0 + 440)], fill=(*acc, 235))
        title_color = title_color or colors["fondo"]
    elif variant == "dots":
        step = 72
        for yy in range(0, H, step):
            for xx in range(0, W, step):
                dd.ellipse([xx - 5, yy - 5, xx + 5, yy + 5], fill=(*pos, 60))
    elif variant == "burst":
        cx, cy = W / 2, H * title_y
        for k in range(24):
            if k % 2:
                continue
            a0, a1 = k * math.pi / 12, (k + 1) * math.pi / 12
            pts = [(cx, cy), (cx + 3000 * math.cos(a0), cy + 3000 * math.sin(a0)),
                   (cx + 3000 * math.cos(a1), cy + 3000 * math.sin(a1))]
            dd.polygon(pts, fill=(*sec, 40))
    img = Image.alpha_composite(img.convert("RGBA"), deco)
    d = ImageDraw.Draw(img)

    # Título
    font, lines, lh = _fit_font(d, title.upper(), title_font, W - 160, H * 0.30)
    total = len(lines) * lh
    y = H * title_y - total / 2
    tcol = _rgb(title_color or colors["texto"])
    for line in lines:
        tw = d.textlength(line, font=font)
        x = (W - tw) / 2
        d.text((x + 8, y + 10), line, font=font, fill=(0, 0, 0, 120))  # sombra
        d.text((x, y), line, font=font, fill=tcol)
        y += lh

    if subtitle and subtitle_font:
        sf = ImageFont.truetype(str(subtitle_font), 54)
        for line in _wrap(d, subtitle, sf, W - 200):
            tw = d.textlength(line, font=sf)
            d.text(((W - tw) / 2, y + 30), line, font=sf, fill=_rgb(colors["texto"]))
            y += 70

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out)
    return out
