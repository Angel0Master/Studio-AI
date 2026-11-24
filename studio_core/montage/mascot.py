"""Mascota de MastaMind ("Masta"): personaje de caricatura 2D dibujado por código.

- Expresiones: neutral, happy, surprised, thinking, worried, smug, scared
- Poses de brazos: idle, point, wave, shrug, think, hands_up, explain
- Boca: cerrada / medio / abierta (se sincroniza con la voz), parpadeo.
Se dibuja con supersampling para bordes suaves y se cachea por combinación.
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

OUT = "#1E1B2E"        # contorno
HEAD = "#FFD60A"       # amarillo de la marca
HEAD_SH = "#E8B800"
HOOD = "#1B2350"       # sudadera azul noche
HOOD_HI = "#2C3A7A"
BOLT = "#FFD60A"
SHOE = "#F5F5F0"
SS = 2                 # supersampling

W, H = 680, 930        # tamaño final del sprite (px)
OY = 60                # margen superior (antena)

# Ángulos (grados) de brazo y antebrazo: (hombro, codo) para izquierda y derecha. 0 = abajo, + = hacia afuera
ARMS = {
    "idle": ((15, 10), (15, 10)),
    "point": ((20, 10), (110, 0)),
    "wave": ((15, 10), (150, 30)),
    "shrug": ((70, -80), (70, -80)),
    "think": ((15, 10), (40, -150)),
    "hands_up": ((150, 10), (150, 10)),
    "explain": ((55, -60), (60, -40)),
}


PALETTES = {  # amigos de Masta (mismo diseño, otros colores)
    "masta": ("#FFD60A", "#1B2350", "#2C3A7A", "#FFD60A", "#FF5A5F"),
    "rojo": ("#FF8A80", "#5B1A2B", "#7A2A3E", "#FFD60A", "#2EE6A6"),
    "verde": ("#7CE0A3", "#1F4D3A", "#2E6B52", "#FFFFFF", "#FFD60A"),
    "azul": ("#8EC5FF", "#2A2E6E", "#3B4290", "#FFD60A", "#FF5A5F"),
    "morado": ("#C9A7FF", "#3A1F5C", "#4E2C7A", "#2EE6A6", "#FFD60A"),
}


def _line(d, p0, p1, w, color=OUT):
    d.line([p0, p1], fill=color, width=w)
    r = w / 2
    for (x, y) in (p0, p1):
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)


@lru_cache(maxsize=2048)
def draw_mascot(expr: str = "neutral", pose: str = "idle", mouth: int = 0, blink: bool = False,
                flip: bool = False, palette: str = "masta", step: int = -1, arms: tuple | None = None) -> Image.Image:
    """step: -1 quieto; 0/1 = fases de caminata. arms: ((hombro, codo) izq, (hombro, codo) der) para acciones."""
    HEAD, HOOD, HOOD_HI, BOLT, ANT = PALETTES.get(palette, PALETTES["masta"])
    s = SS
    img = Image.new("RGBA", (W * s, H * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = W * s / 2
    ow = 9 * s  # grosor de contorno

    # --- piernas
    hip_y = (610 + OY) * s
    for dx in (-48, 48):
        x = cx + dx * s
        swing = 0 if step < 0 else (38 if (step == 0) == (dx < 0) else -38)
        _line(d, (x, hip_y), (x + dx * 0.15 * s + swing * s, (800 + OY) * s), 15 * s)
        # zapato
        sx = x + dx * 0.15 * s + swing * s
        d.rounded_rectangle([sx - 40 * s, (790 + OY) * s, sx + 40 * s, (830 + OY) * s], radius=18 * s, fill=SHOE, outline=OUT,
                            width=ow)

    # --- brazos (detrás del cuerpo en parte)
    sh_y = (440 + OY) * s
    (la, le), (ra, re) = arms if arms else ARMS.get(pose, ARMS["idle"])
    upper, fore = 95 * s, 85 * s
    hands = []
    for side, (a, e) in ((-1, (la, le)), (1, (ra, re))):
        sx = cx + side * 92 * s
        ang = math.radians(a)
        ex = sx + side * math.sin(ang) * upper
        ey = sh_y + math.cos(ang) * upper
        ang2 = math.radians(a + e)
        hx = ex + side * math.sin(ang2) * fore
        hy = ey + math.cos(ang2) * fore
        _line(d, (sx, sh_y), (ex, ey), 15 * s)
        _line(d, (ex, ey), (hx, hy), 15 * s)
        hands.append((hx, hy))

    # --- cuerpo (sudadera)
    d.rounded_rectangle([cx - 105 * s, (395 + OY) * s, cx + 105 * s, (640 + OY) * s], radius=70 * s, fill=HOOD, outline=OUT,
                        width=ow)
    d.rounded_rectangle([cx - 70 * s, (405 + OY) * s, cx - 20 * s, (560 + OY) * s], radius=25 * s, fill=HOOD_HI)  # brillo
    # bolsillo
    d.rounded_rectangle([cx - 60 * s, (540 + OY) * s, cx + 60 * s, (600 + OY) * s], radius=20 * s, outline=OUT, width=5 * s)
    # rayo (logo)
    bolt = [(cx + 8, 445), (cx - 25, 500), (cx + 2, 500), (cx - 12, 545), (cx + 30, 482), (cx + 4, 482), (cx + 20, 445)]
    d.polygon([(cx + (x - cx) * s, (y + OY) * s) for x, y in bolt],
              fill=BOLT, outline=OUT, width=4 * s)

    # manos (encima)
    for hx, hy in hands:
        d.ellipse([hx - 24 * s, hy - 24 * s, hx + 24 * s, hy + 24 * s], fill=HEAD, outline=OUT, width=ow)

    # --- cabeza
    hr = 165 * s
    hy0 = (235 + OY) * s
    d.ellipse([cx - hr, hy0 - hr, cx + hr, hy0 + hr], fill=HEAD, outline=OUT, width=ow)
    d.ellipse([cx - hr + 25 * s, hy0 - hr + 20 * s, cx - 20 * s, hy0 - 30 * s], fill=_lighter(HEAD))  # brillo
    # antena (cerebrito)
    _line(d, (cx + 40 * s, hy0 - hr + 5 * s), (cx + 70 * s, hy0 - hr - 55 * s), 10 * s)
    d.ellipse([cx + 52 * s, hy0 - hr - 92 * s, cx + 106 * s, hy0 - hr - 38 * s], fill=ANT, outline=OUT, width=7 * s)

    # --- ojos
    ey = hy0 - 10 * s
    for side in (-1, 1):
        ex = cx + side * 62 * s
        if blink or expr == "crying":  # ojos cerrados / apretados (llorando: forma de ^)
            if expr == "crying":
                _line(d, (ex - 34 * s, ey + 10 * s), (ex, ey - 8 * s), 9 * s)
                _line(d, (ex, ey - 8 * s), (ex + 34 * s, ey + 10 * s), 9 * s)
            else:
                _line(d, (ex - 34 * s, ey + 6 * s), (ex + 34 * s, ey + 6 * s), 9 * s)
            continue
        rx, ry = 42 * s, (58 if expr in ("surprised", "scared") else 50) * s
        d.ellipse([ex - rx, ey - ry, ex + rx, ey + ry], fill="#FFFFFF", outline=OUT, width=7 * s)
        px = ex + (12 * s if expr == "smug" else 0) + (-10 * s if expr == "thinking" else 0)
        py = ey + (-14 * s if expr == "thinking" else 6 * s)
        pr = (17 if expr == "scared" else 24) * s
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=OUT)
        d.ellipse([px - pr * 0.25 - 6 * s, py - pr * 0.6, px + pr * 0.25 - 2 * s, py - pr * 0.1], fill="#FFFFFF")
        # párpado para "smug" / "worried"
        if expr in ("smug",):
            d.rectangle([ex - rx - 3 * s, ey - ry - 3 * s, ex + rx + 3 * s, ey - 8 * s], fill=HEAD)  # párpado
            _line(d, (ex - rx + 4 * s, ey - 8 * s), (ex + rx - 4 * s, ey - 8 * s), 8 * s)

    # --- cejas
    by = ey - 72 * s
    tilt = {"surprised": -14, "scared": 14, "worried": 18, "crying": 20, "thinking": -10, "smug": -6,
            "happy": -4}.get(expr, 0)
    for side in (-1, 1):
        bx = cx + side * 62 * s
        t = tilt * s * (1 if side < 0 else -1) if expr in ("worried", "scared", "crying") else tilt * s
        lift = -18 * s if expr == "surprised" else 0
        if expr == "thinking" and side > 0:
            lift = -16 * s
        _line(d, (bx - 34 * s, by + lift - t * 0.5), (bx + 34 * s, by + lift + t * 0.5), 10 * s)

    # --- boca
    my = hy0 + 85 * s
    if expr == "crying":  # boca de llanto (abierta, temblorosa)
        mh = (40 + 10 * mouth) * s
        d.chord([cx - 55 * s, my - 10 * s, cx + 55 * s, my + mh * 2], 180, 360, fill="#5A1E2C", outline=OUT,
                width=7 * s)
    elif mouth == 0:
        if expr in ("happy", "smug"):
            d.arc([cx - 50 * s, my - 40 * s, cx + 50 * s, my + 20 * s], 20, 160, fill=OUT, width=9 * s)
        elif expr in ("worried", "scared"):
            d.arc([cx - 40 * s, my, cx + 40 * s, my + 45 * s], 200, 340, fill=OUT, width=9 * s)
        elif expr == "surprised":
            d.ellipse([cx - 18 * s, my - 18 * s, cx + 18 * s, my + 18 * s], fill=OUT)
        else:
            _line(d, (cx - 30 * s, my), (cx + 30 * s, my), 9 * s)
    else:
        mh = (26 if mouth == 1 else 48) * s
        mw = (42 if mouth == 1 else 50) * s
        d.ellipse([cx - mw, my - mh * 0.45, cx + mw, my + mh], fill="#5A1E2C", outline=OUT, width=7 * s)
        d.ellipse([cx - mw * 0.5, my + mh * 0.35, cx + mw * 0.5, my + mh * 0.95], fill="#FF7A85")  # lengua

    out = img.resize((W, H), Image.LANCZOS)
    return out.transpose(Image.FLIP_LEFT_RIGHT) if flip else out


def eye_positions(flip: bool = False) -> list[tuple[float, float]]:
    """Centro de los ojos (px, en el sprite final)."""
    cx, ey = W / 2, 235 + OY - 10
    return [((W - (cx + dx)) if flip else (cx + dx), ey) for dx in (-62, 62)]


def head_top() -> tuple[float, float]:
    return W / 2, 235 + OY - 165


def hand_position(pose: str, flip: bool = False, arms: tuple | None = None) -> tuple[float, float]:
    """Posición (px, en el sprite final) de la mano que sostiene objetos (la de afuera)."""
    (la, le), (ra, re) = arms if arms else ARMS.get(pose, ARMS["idle"])
    cx = W / 2
    sx, sh_y = cx + 92, 440 + OY
    a, e = math.radians(ra), math.radians(ra + re)
    hx = sx + math.sin(a) * 95 + math.sin(e) * 85
    hy = sh_y + math.cos(a) * 95 + math.cos(e) * 85
    return (W - hx if flip else hx), hy


def _lighter(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % tuple(min(255, int(c + (255 - c) * 0.45)) for c in (r, g, b))


EXPRESSIONS = ["neutral", "happy", "surprised", "thinking", "worried", "smug", "scared", "crying"]
POSES = list(ARMS)
