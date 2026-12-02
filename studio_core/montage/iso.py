"""Motor isométrico 2.5D (estilo "diorama con trazo de caricatura", tipo @bru3D).

Mundo en coordenadas (x, y, z) -> pantalla isométrica. Se dibuja UNA escena grande con contornos y
colores planos; la cámara se desliza y hace zoom entre puntos (sin cortes). Encima: etiquetas de
medidas en amarillo (ej. "85 °F / 29 °C"), reglas, y objetos (emoji) que se mueven.

mundo (lista de objetos):
  {"tipo": "cuarto", "ancho": 14, "fondo": 14, "alto": 7, "piso": "#DDE6EE", "pared": "#CFE0EE"}
  {"tipo": "caja", "x":..,"y":..,"z":0,"w":..,"d":..,"h":.., "color": "#hex", "madera": true, "abierta": true,
   "nombre": "box"}
  {"tipo": "lavadora" | "refri" | "mesa" | "lampara", "x":..,"y":.., "nombre": "..."}
  {"tipo": "sprite", "emoji": "🐶", "x":..,"y":..,"z":0,"tam":1.2, "nombre": "dog"}
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = (36, 30, 44)
U = 120          # px por unidad del mundo (en el lienzo grande)
CW, CH = 3400, 3400  # lienzo del mundo
OX, OY = CW // 2, int(CH * 0.30)
C30, S30 = math.cos(math.radians(30)), math.sin(math.radians(30))


def to_screen(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    return OX + (x - y) * C30 * U, OY + (x + y) * S30 * U - z * U


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def _poly(d, pts, fill, w=6):
    d.polygon(pts, fill=fill)
    d.line(pts + [pts[0]], fill=OUT, width=w, joint="curve")


def _planks(d, p0, p1, p2, p3, n, color):
    """Líneas de tablas de madera sobre una cara (p0-p1 arriba, p3-p2 abajo)."""
    for i in range(1, n):
        t = i / n
        a = (p0[0] + (p3[0] - p0[0]) * t, p0[1] + (p3[1] - p0[1]) * t)
        b = (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)
        d.line([a, b], fill=color, width=3)


def box(d, x, y, z, w, dd, h, color="#E2B77E", wood=False, open_top=False, inner=None):
    c = _hex(color)
    top, left, right = c, _shade(c, 0.86), _shade(c, 0.72)
    P = lambda a, b, cc: to_screen(a, b, cc)  # noqa: E731
    # caras visibles: frente-izquierda (y=y+dd), frente-derecha (x=x+w), arriba
    fl = [P(x, y + dd, z + h), P(x + w, y + dd, z + h), P(x + w, y + dd, z), P(x, y + dd, z)]
    fr = [P(x + w, y, z + h), P(x + w, y + dd, z + h), P(x + w, y + dd, z), P(x + w, y, z)]
    tp = [P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + dd, z + h), P(x, y + dd, z + h)]
    if open_top:  # caja abierta: se ve el interior (paredes traseras por dentro + piso)
        _poly(d, [P(x, y, z), P(x + w, y, z), P(x + w, y + dd, z), P(x, y + dd, z)], _shade(c, 0.95))
        _poly(d, [P(x, y, z + h), P(x + w, y, z + h), P(x + w, y, z), P(x, y, z)], _shade(c, 0.8))
        _poly(d, [P(x, y, z + h), P(x, y + dd, z + h), P(x, y + dd, z), P(x, y, z)], _shade(c, 0.9))
        if wood:
            _planks(d, P(x, y, z + h), P(x + w, y, z + h), P(x + w, y, z), P(x, y, z), max(3, int(h * 3)),
                    _shade(c, 0.65))
            _planks(d, P(x, y, z + h), P(x, y + dd, z + h), P(x, y + dd, z), P(x, y, z), max(3, int(h * 3)),
                    _shade(c, 0.7))
    if open_top and inner:  # piso interior de color (antes de las paredes del frente)
        d.polygon([P(x + 0.12, y + 0.12, z + 0.02), P(x + w - 0.12, y + 0.12, z + 0.02),
                   P(x + w - 0.12, y + dd - 0.12, z + 0.02), P(x + 0.12, y + dd - 0.12, z + 0.02)], fill=_hex(inner))
    _poly(d, fl, left)
    _poly(d, fr, right)
    if wood:
        _planks(d, fl[0], fl[1], fl[2], fl[3], max(3, int(h * 3)), _shade(c, 0.62))
        _planks(d, fr[0], fr[1], fr[2], fr[3], max(3, int(h * 3)), _shade(c, 0.55))
    if not open_top:
        _poly(d, tp, top)
    else:  # borde superior de las paredes
        t = 0.18
        for a, b in (((x, y), (x + w, y)), ((x, y), (x, y + dd)), ((x, y + dd), (x + w, y + dd)),
                     ((x + w, y), (x + w, y + dd))):
            d.line([P(a[0], a[1], z + h), P(b[0], b[1], z + h)], fill=_shade(c, 1.08), width=int(t * U * 0.5))
            d.line([P(a[0], a[1], z + h), P(b[0], b[1], z + h)], fill=OUT, width=5)


def room(d, W_, D_, H_, floor="#DDE6EE", wall="#CFE0EE", dots=True):
    f, wcol = _hex(floor), _hex(wall)
    _poly(d, [to_screen(0, 0, 0), to_screen(W_, 0, 0), to_screen(W_, D_, 0), to_screen(0, D_, 0)], f)
    if dots:
        for i in range(int(W_ * 2)):
            for j in range(int(D_ * 2)):
                if (i + j) % 3 == 0:
                    sx, sy = to_screen(i / 2 + 0.25, j / 2 + 0.25, 0)
                    d.ellipse([sx - 7, sy - 4, sx + 7, sy + 4], fill=_shade(f, 0.85))
    _poly(d, [to_screen(0, 0, H_), to_screen(W_, 0, H_), to_screen(W_, 0, 0), to_screen(0, 0, 0)], wcol)
    _poly(d, [to_screen(0, 0, H_), to_screen(0, D_, H_), to_screen(0, D_, 0), to_screen(0, 0, 0)], _shade(wcol, 0.92))
    for i in range(1, int(W_)):  # motas en la pared
        for k in range(1, int(H_)):
            sx, sy = to_screen(i + 0.5 * (k % 2), 0, k)
            d.ellipse([sx - 6, sy - 6, sx + 6, sy + 6], fill=_shade(wcol, 0.88))


def washer(d, x, y, z=0, color="#F4F6F8"):
    box(d, x, y, z, 2.2, 2.2, 2.6, color)
    cx, cy = to_screen(x + 2.2, y + 1.1, z + 1.2)
    d.ellipse([cx - 95, cy - 120, cx + 95, cy + 120], fill=(205, 214, 224), outline=OUT, width=6)
    d.ellipse([cx - 70, cy - 92, cx + 70, cy + 92], fill=(120, 160, 205), outline=OUT, width=5)
    px, py = to_screen(x + 2.2, y + 0.4, z + 2.35)
    d.rounded_rectangle([px - 40, py - 14, px + 40, py + 14], radius=6, fill=(40, 46, 60), outline=OUT, width=3)


def fridge(d, x, y, z=0, color="#EEF2F6"):
    box(d, x, y, z, 2.0, 2.0, 5.0, color)
    a, b = to_screen(x + 2.0, y + 0.15, z + 3.2), to_screen(x + 2.0, y + 1.85, z + 3.2)
    d.line([a, b], fill=OUT, width=6)
    for zz in (3.8, 2.2):
        hx, hy = to_screen(x + 2.0, y + 1.6, z + zz)
        d.line([(hx, hy - 60), (hx, hy + 60)], fill=(150, 160, 175), width=14)


def table(d, x, y, z=0, color="#C98B55"):
    for lx, ly in ((x + 0.2, y + 0.2), (x + 2.6, y + 0.2), (x + 0.2, y + 1.6), (x + 2.6, y + 1.6)):
        box(d, lx, ly, z, 0.25, 0.25, 2.2, color)
    box(d, x, y, z + 2.2, 3.0, 2.0, 0.25, color)


def lamp(d, x, y, z, color="#E6E9EE"):
    top = to_screen(x, y, z + 6)
    base = to_screen(x, y, z)
    d.line([top, (base[0], base[1] - 0.6 * U)], fill=OUT, width=6)
    cx, cy = base
    d.chord([cx - 140, cy - 160, cx + 140, cy + 60], 180, 360, fill=_hex(color), outline=OUT, width=6)
    d.ellipse([cx - 40, cy - 30, cx + 40, cy + 30], fill=(255, 140, 90), outline=OUT, width=4)


def sofa(d, x, y, z=0, color="#2EC4B6"):
    c = color
    box(d, x, y, z, 3.6, 1.6, 0.9, c)                       # base
    box(d, x, y, z + 0.9, 3.6, 0.45, 1.1, _hexs(c, 0.9))     # respaldo
    box(d, x, y + 0.45, z + 0.9, 0.4, 1.15, 0.55, _hexs(c, 0.95))       # brazo izq
    box(d, x + 3.2, y + 0.45, z + 0.9, 0.4, 1.15, 0.55, _hexs(c, 0.95))  # brazo der
    box(d, x + 0.45, y + 0.5, z + 0.9, 1.3, 1.0, 0.25, _hexs(c, 1.12))  # cojines
    box(d, x + 1.85, y + 0.5, z + 0.9, 1.3, 1.0, 0.25, _hexs(c, 1.12))


def bed(d, x, y, z=0, color="#FF8FA3"):
    box(d, x, y, z, 2.6, 0.25, 1.9, "#8B5E3C")               # cabecera (atrás, se dibuja primero)
    box(d, x, y + 0.25, z, 2.6, 3.95, 0.6, "#A67C52")         # base de madera
    box(d, x, y + 0.25, z + 0.6, 2.6, 3.95, 0.45, "#FFFFFF")  # colchón
    box(d, x + 0.15, y + 1.3, z + 1.05, 2.3, 2.9, 0.18, color)  # cobija
    box(d, x + 0.35, y + 0.35, z + 1.05, 1.9, 0.8, 0.3, "#F3F6FA")  # almohada


def shelf(d, x, y, z=0, color="#A67C52"):
    box(d, x, y, z, 2.8, 1.0, 4.2, color, wood=True)
    import random as _r

    rnd = _r.Random(int(x * 10 + y))
    for k, zz in enumerate((0.4, 1.7, 3.0)):  # libros
        bx = x + 0.15
        while bx < x + 2.5:
            bw = rnd.uniform(0.14, 0.28)
            col = rnd.choice(["#FF5A5F", "#2EC4B6", "#FFD60A", "#7C6CF2", "#4CB86A", "#F4F6F8"])
            box(d, bx, y + 1.0, z + zz, bw, 0.12, rnd.uniform(0.7, 1.0), col)
            bx += bw + 0.02


def tv(d, x, y, z=0):
    box(d, x, y, z, 3.4, 1.2, 1.1, "#5C4033")                # mueble
    box(d, x + 0.4, y + 0.4, z + 1.1, 2.6, 0.18, 1.7, "#22252F")  # pantalla
    a = [to_screen(x + 0.5, y + 0.58, z + 1.2), to_screen(x + 2.9, y + 0.58, z + 1.2),
         to_screen(x + 2.9, y + 0.58, z + 2.7), to_screen(x + 0.5, y + 0.58, z + 2.7)]
    d.polygon(a, fill=(70, 110, 170))


def tub(d, x, y, z=0):
    box(d, x, y, z, 2.2, 4.0, 1.4, "#F4F6F8", open_top=True, inner="#9ED8FF")
    box(d, x + 0.9, y - 0.05, z + 1.4, 0.35, 0.35, 0.6, "#B8C4D6")  # grifo


def stove(d, x, y, z=0):
    box(d, x, y, z, 2.2, 2.2, 2.4, "#E8ECF1")
    for bx, by in ((0.55, 0.55), (1.55, 0.55), (0.55, 1.55), (1.55, 1.55)):
        cx, cy = to_screen(x + bx, y + by, z + 2.4)
        d.ellipse([cx - 34, cy - 18, cx + 34, cy + 18], fill=(50, 52, 60), outline=OUT, width=4)
    a = [to_screen(x + 2.2, y + 0.3, z + 1.6), to_screen(x + 2.2, y + 1.9, z + 1.6),
         to_screen(x + 2.2, y + 1.9, z + 0.4), to_screen(x + 2.2, y + 0.3, z + 0.4)]
    _poly(d, a, (40, 44, 56))  # puerta del horno


def stairs(d, x, y, z=0, color="#C98B55", steps=6):
    for k in range(steps):
        box(d, x + k * 0.6, y, z, 0.6, 2.0, 0.5 * (k + 1), color, wood=False)


def door(d, x, y, z=0, color="#A06A3C", pared="fondo"):
    """Puerta sobre la pared del fondo (y=0) o la izquierda (x=0)."""
    if pared == "izquierda":
        pts = [to_screen(0.02, y, 0), to_screen(0.02, y + 2.2, 0), to_screen(0.02, y + 2.2, 4.4), to_screen(0.02, y, 4.4)]
        k = to_screen(0.02, y + 1.8, 2.2)
    else:
        pts = [to_screen(x, 0.02, 0), to_screen(x + 2.2, 0.02, 0), to_screen(x + 2.2, 0.02, 4.4), to_screen(x, 0.02, 4.4)]
        k = to_screen(x + 1.8, 0.02, 2.2)
    _poly(d, pts, _hex(color))
    d.ellipse([k[0] - 12, k[1] - 12, k[0] + 12, k[1] + 12], fill=(255, 214, 10), outline=OUT, width=4)


def window(d, x, y, z=2.4, pared="fondo", noche=False):
    sky = (40, 50, 110) if noche else (158, 216, 255)
    if pared == "izquierda":
        P = lambda a, b: to_screen(0.02, y + a, z + b)  # noqa: E731
    else:
        P = lambda a, b: to_screen(x + a, 0.02, z + b)  # noqa: E731
    _poly(d, [P(0, 0), P(2.6, 0), P(2.6, 2.2), P(0, 2.2)], sky)
    d.line([P(1.3, 0), P(1.3, 2.2)], fill=OUT, width=6)
    d.line([P(0, 1.1), P(2.6, 1.1)], fill=OUT, width=6)
    if not noche:
        cx, cy = P(0.7, 1.6)
        d.ellipse([cx - 40, cy - 22, cx + 40, cy + 22], fill=(255, 255, 255))


def _hexs(c, f):
    r, g, b = _shade(_hex(c), f)
    return "#%02X%02X%02X" % (r, g, b)


DRAW = {"lavadora": washer, "refri": fridge, "mesa": table, "sofa": sofa, "cama": bed, "librero": shelf, "tv": tv,
        "tina": tub, "estufa": stove, "escalera": stairs}
WALL = {"puerta": door, "ventana": window}


ANIMAL_EMOJI = {"gato": "🐈", "perro": "🐕", "conejo": "🐇"}


def animals_as_sprites(mundo: list[dict]) -> list[dict]:
    """En 2.5D los animales 3D (tipo "animal") se dibujan como su emoji en el último punto de la ruta."""
    out = []
    for o in mundo:
        if o.get("tipo") == "animal":
            r = o.get("ruta") or [[0, o.get("x", 7), o.get("y", 7)]]
            o = {"tipo": "sprite", "emoji": ANIMAL_EMOJI.get(o.get("especie"), "🐈"), "x": r[-1][1],
                 "y": r[-1][2], "z": o.get("z", 0), "tam": o.get("tam", 1.3), "nombre": o.get("nombre")}
        out.append(o)
    return out


def build_world(mundo: list[dict], cache_dir: Path, emoji_fn=None) -> tuple[Path, dict]:
    """Dibuja el mundo estático (cacheado). Devuelve (imagen, anclas por nombre)."""
    mundo = animals_as_sprites(mundo)
    key = hashlib.md5(json.dumps([mundo, "v3"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    out = Path(cache_dir) / f"iso_{key}.png"
    anchors = {}
    for o in mundo:
        if o.get("nombre"):
            cx = o.get("x", 0) + o.get("w", 2) / 2
            cy = o.get("y", 0) + o.get("d", 2) / 2
            anchors[o["nombre"]] = (cx, cy, o.get("z", 0) + o.get("h", 1))
    if out.exists():
        return out, anchors
    out.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (CW, CH), "#E9EFF5")
    d = ImageDraw.Draw(img)
    statics = [o for o in mundo if o.get("tipo") != "sprite"]
    rooms = [o for o in statics if o["tipo"] == "cuarto"]
    for r in rooms:
        room(d, r.get("ancho", 14), r.get("fondo", 14), r.get("alto", 7), r.get("piso", "#DDE6EE"),
             r.get("pared", "#CFE0EE"))
    others = sorted([o for o in statics if o["tipo"] != "cuarto"],
                    key=lambda o: (0 if o["tipo"] in ("puerta", "ventana") else 1, o.get("x", 0) + o.get("y", 0),
                                   o.get("z", 0)))
    for o in others:
        t = o["tipo"]
        if t == "caja":
            box(d, o["x"], o["y"], o.get("z", 0), o["w"], o["d"], o["h"], o.get("color", "#E2B77E"),
                o.get("madera", False), o.get("abierta", False), o.get("alfombra"))
        elif t == "lampara":
            lamp(d, o["x"], o["y"], o.get("z", 3.5))
        elif t in DRAW:
            kw = {"color": o["color"]} if o.get("color") and t in ("sofa", "cama", "librero", "mesa", "escalera") else {}
            DRAW[t](d, o["x"], o["y"], o.get("z", 0), **kw)
        elif t in WALL:
            kw = {"pared": o.get("pared", "fondo")}
            if t == "ventana":
                kw["noche"] = bool(o.get("noche"))
            WALL[t](d, o.get("x", 2), o.get("y", 2), **({"z": o["z"]} if "z" in o else {}), **kw)
    img.save(out)
    return out, anchors


class IsoCamera:
    """Cámara: centro (x,y,z del mundo) y zoom; interpolación suave entre tomas."""

    def __init__(self, w=1080, h=1920):
        self.w, self.h = w, h

    def crop_box(self, center, zoom):
        sx, sy = to_screen(*center)
        zoom = max(zoom, max(self.w / CW, self.h / CH) * 1.001)
        cw, ch = self.w / zoom, self.h / zoom
        x0 = min(max(sx - cw / 2, 0), CW - cw)  # sin salirse del lienzo
        y0 = min(max(sy - ch / 2, 0), CH - ch)
        return x0, y0, x0 + cw, y0 + ch

    def frame(self, big: Image.Image, center, zoom) -> Image.Image:
        return big.resize((self.w, self.h), Image.BILINEAR, box=self.crop_box(center, zoom))

    def world_to_frame(self, p, center, zoom):
        x0, y0, x1, _ = self.crop_box(center, zoom)
        z = self.w / (x1 - x0)
        sx, sy = to_screen(*p)
        return (sx - x0) * z, (sy - y0) * z


def _font(size):
    from pathlib import Path as _P

    f = _P(__file__).resolve().parents[2] / "assets" / "fuentes" / "Montserrat-Black.ttf"
    return ImageFont.truetype(str(f), size)


LADOS = 120  # px libres a cada lado (zona segura)
LABEL_UP, LABEL_DOWN = 125, 85  # alto de la etiqueta por encima / por debajo de su punto (texto + subtítulo)


def label_y(y: float, top: float, bottom: float, bandas: list[tuple[float, float]],
            up: float = LABEL_UP, down: float = LABEL_DOWN) -> float:
    """Altura para una etiqueta o ícono (alto `up` por encima y `down` por debajo de su punto) que no se salga
    de [top, bottom] ni se cruce con ninguna banda ocupada (subtítulos, gancho, llamada a la acción).
    Elige la posición libre más cercana a la pedida."""
    lo, hi = top + up, bottom - down
    libre = lambda c: lo <= c <= hi and all(c + down <= b0 or c - up >= b1 for b0, b1 in bandas)  # noqa: E731
    cands = [min(max(y, lo), hi)] + [b0 - down for b0, _ in bandas] + [b1 + up for _, b1 in bandas]
    ok = [c for c in cands if libre(c)]
    return min(ok, key=lambda c: abs(c - y)) if ok else min(max(y, lo), hi)


assert label_y(1150, 250, 1650, [(1040, 1260)]) == 1040 - LABEL_DOWN
assert label_y(500, 250, 1650, []) == 500


def draw_label(img, xy, text, sub=None, appear=1.0):
    """Etiqueta grande amarilla con contorno (ej. '85 °F' y debajo '29 °C')."""
    if appear <= 0.02:
        return
    d = ImageDraw.Draw(img)
    s = max(0.2, appear)
    f1, f2 = _font(int(118 * s)), _font(int(64 * s))
    W = img.size[0] - 2 * LADOS  # que nunca se salga de la zona segura: si no cabe, se achica
    k = min(1.0, W / max(1, d.textlength(text, font=f1)), W / max(1, d.textlength(sub or "", font=f2) or 1))
    if k < 1:
        s *= k
        f1, f2 = _font(int(118 * s)), _font(int(64 * s))
    x, y = xy
    x = min(max(x, img.size[0] / 2 - (img.size[0] - W) * 4), img.size[0] / 2 + (img.size[0] - W) * 4)
    tw = d.textlength(text, font=f1)
    x = min(max(x, tw / 2 + LADOS), img.size[0] - LADOS - tw / 2)
    if sub:
        sw0 = d.textlength(sub, font=f2)
        x = min(max(x, sw0 / 2 + LADOS), img.size[0] - LADOS - sw0 / 2)
    d.text((x - tw / 2, y - 120 * s), text, font=f1, fill=(255, 214, 10), stroke_width=int(10 * s),
           stroke_fill=OUT)
    if sub:
        sw = d.textlength(sub, font=f2)
        d.text((x - sw / 2, y + 8 * s), sub, font=f2, fill=(255, 214, 10), stroke_width=int(7 * s), stroke_fill=OUT)


def draw_ruler(img, a, b, appear=1.0):
    d = ImageDraw.Draw(img)
    bx = (a[0] + (b[0] - a[0]) * appear, a[1] + (b[1] - a[1]) * appear)
    d.line([a, bx], fill=OUT, width=14)
    d.line([a, bx], fill=(255, 214, 10), width=8)
    for p in (a, bx):
        d.line([(p[0] - 26, p[1]), (p[0] + 26, p[1])], fill=OUT, width=12)
        d.line([(p[0] - 22, p[1]), (p[0] + 22, p[1])], fill=(255, 214, 10), width=6)


# ------------------------------------------------------------------ animación
def _pt(ref, anchors, default=(7, 7, 0)):
    if isinstance(ref, str):
        return anchors.get(ref, default)
    if isinstance(ref, (list, tuple)) and len(ref) >= 2:
        return (float(ref[0]), float(ref[1]), float(ref[2]) if len(ref) > 2 else 0.0)
    return default


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _back(t):
    t = max(0.0, min(1.0, t))
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def render_iso_video(mundo: list[dict], beats: list[dict], total: float, out: str | Path, cache_dir: Path,
                     emoji_fn=None, fps: int = 30, w: int = 1080, h: int = 1920, accent=(255, 214, 10),
                     logger=None, mundo_alt: list[dict] | None = None) -> Path:
    """beats: [{"t0","t1","camara": {"ver": nombre|[x,y,z], "zoom"}, "etiquetas": [...], "regla": {...},
    "mover": [...]}] — la cámara viaja suavemente de un beat al siguiente (sin cortes)."""
    import subprocess

    import numpy as np

    big_p, anchors = build_world(mundo, cache_dir, emoji_fn)
    big = Image.open(big_p).convert("RGB")
    alt_big = Image.open(build_world(mundo_alt, cache_dir, emoji_fn)[0]).convert("RGB") if mundo_alt else big
    cam = IsoCamera(w, h)
    sprites = [o for o in animals_as_sprites(mundo) if o.get("tipo") == "sprite"]
    cache = {}

    def emo(e, size):
        k = (e, size)
        if k not in cache:
            p = emoji_fn(e) if emoji_fn else None
            cache[k] = Image.open(p).convert("RGBA").resize((size, size), Image.LANCZOS) if p else None
        return cache[k]

    cams = []
    for b in beats:
        c = b.get("camara") or {}
        cams.append((_pt(c.get("ver"), anchors), float(c.get("zoom", 0.8))))
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                            "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    n = int(round(total * fps))
    bi = 0
    for f in range(n):
        t = f / fps
        while bi + 1 < len(beats) and t >= beats[bi + 1]["t0"]:
            bi += 1
        b = beats[bi]
        ts = t - b["t0"]
        (c1, z1) = cams[bi]
        (c0, z0) = cams[bi - 1] if bi > 0 else (c1, z1 * 0.85)
        q = _ease(ts / 0.9)  # viaje de cámara de ~0.9 s
        center = tuple(c0[i] + (c1[i] - c0[i]) * q for i in range(3))
        zoom = z0 + (z1 - z0) * q
        zoom *= 1 + 0.015 * ts  # empuje lento
        # cámara viva: deriva lateral suave mientras se habla
        drift = 0.35 * math.sin(t * 0.45) * _ease(ts / 1.5)
        center = (center[0] + drift, center[1] - drift, center[2])
        # golpecito de zoom al aparecer cada etiqueta (revelación)
        for j in range(len(b.get("etiquetas", []))):
            dt = ts - 0.6 - j * 0.25
            if 0 <= dt < 0.6:
                zoom *= 1 + 0.045 * math.sin(math.pi * dt / 0.6)
        if b.get("dividir"):
            fr = _split_frame(b["dividir"], ts, cam, big, alt_big, anchors, w, h)
            arr = np.asarray(fr).copy()
            arr[h - 264:h - 250, 120:120 + int((w - 240) * f / max(n - 1, 1))] = accent  # barra de avance dentro de la zona segura
            enc.stdin.write(arr.tobytes())
            continue
        fr = cam.frame(big, center, zoom)
        zf = w / (cam.crop_box(center, zoom)[2] - cam.crop_box(center, zoom)[0])
        # sprites del mundo (estáticos) + que se mueven en este beat
        moving = []
        for m in b.get("mover", []):
            p0, p1 = _pt(m.get("de"), anchors), _pt(m.get("a"), anchors)
            k = _ease(ts / max(0.1, b["t1"] - b["t0"]))
            pos = tuple(p0[i] + (p1[i] - p0[i]) * k for i in range(3))
            moving.append(dict(m, x=pos[0], y=pos[1], z=pos[2], _wiggle=True))
        for sp in sorted(sprites + moving, key=lambda o: o.get("x", 0) + o.get("y", 0)):
            size = int(U * float(sp.get("tam", 1.2)) * zf)
            im = emo(sp["emoji"], max(8, size))
            if im is None:
                continue
            px, py = cam.world_to_frame((sp["x"], sp["y"], sp.get("z", 0)), center, zoom)
            if sp.get("_wiggle"):
                py += 6 * math.sin(t * 14)
            fr.paste(im, (int(px - im.width / 2), int(py - im.height * 0.9)), im)
        # reglas y etiquetas
        rg = b.get("regla")
        if rg:
            a = cam.world_to_frame(_pt(rg.get("de"), anchors), center, zoom)
            c = cam.world_to_frame(_pt(rg.get("a"), anchors), center, zoom)
            draw_ruler(fr, a, c, _ease((ts - 0.5) / 0.6))
        for j, et in enumerate(b.get("etiquetas", [])):
            pos = _pt(et.get("en"), anchors)
            pos = (pos[0], pos[1], pos[2] + float(et.get("alto", 0.8)))
            ap = _back((ts - 0.6 - j * 0.25) / 0.35)
            draw_label(fr, cam.world_to_frame(pos, center, zoom), et["texto"], et.get("sub"), ap)
        draw_effects(fr, b, ts, lambda ref: cam.world_to_frame(_pt(ref, anchors), center, zoom) if ref else None,
                     U * zf * 0.5)
        draw_dust(fr, t, w, h)
        arr = np.asarray(fr).copy()
        arr[h - 264:h - 250, 120:120 + int((w - 240) * f / max(n - 1, 1))] = accent  # barra de avance dentro de la zona segura
        enc.stdin.write(arr.tobytes())
    enc.stdin.close()
    enc.wait()
    return Path(out)


# ------------------------------------------------------------------ efectos visuales (enganches)
def draw_heat(img, xy, t, scale=1.0, color=(255, 120, 40)):
    """Ondas de calor: líneas onduladas que suben y se desvanecen."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img, "RGBA")
    x0, y0 = xy
    for j in range(3):
        q = (t * 0.7 + j / 3) % 1.0
        alpha = int(230 * (1 - q) * min(1, q * 4))
        pts = []
        for k in range(14):
            yy = y0 - (q * 260 + k * 14) * scale
            xx = x0 + (j - 1) * 46 * scale + math.sin(k * 0.9 + t * 7 + j) * 16 * scale
            pts.append((xx, yy))
        d.line(pts, fill=(*color, alpha), width=int(11 * scale), joint="curve")
        d.line(pts, fill=(255, 220, 120, alpha), width=int(4 * scale), joint="curve")


def draw_cold(img, xy, t, scale=1.0):
    """Frío: copos/partículas azules que caen alrededor de un punto."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img, "RGBA")
    x0, y0 = xy
    for j in range(10):
        q = (t * 0.5 + j / 10) % 1.0
        x = x0 + math.sin(j * 2.1 + t) * 120 * scale
        y = y0 - 160 * scale + q * 320 * scale
        r = (6 + (j % 3) * 3) * scale
        a = int(255 * (1 - abs(q - 0.5) * 2))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(170, 225, 255, a), outline=(36, 30, 44, a), width=2)


def draw_sparks(img, xy, t, scale=1.0):
    """Chispas/estrellitas que saltan (para algo importante o eléctrico)."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img, "RGBA")
    x0, y0 = xy
    for j in range(8):
        q = (t * 1.4 + j / 8) % 1.0
        ang = j * math.pi / 4 + 0.3
        rr = (40 + q * 130) * scale
        x, y = x0 + math.cos(ang) * rr, y0 + math.sin(ang) * rr
        a = int(255 * (1 - q))
        s_ = 14 * scale * (1 - q * 0.5)
        d.line([(x - s_, y), (x + s_, y)], fill=(255, 214, 10, a), width=int(5 * scale))
        d.line([(x, y - s_), (x, y + s_)], fill=(255, 214, 10, a), width=int(5 * scale))


def draw_circle_annot(img, xy, r, progress, color=(255, 59, 48)):
    """Círculo rojo "dibujado a mano" que se traza alrededor de algo, con flecha que lo señala."""
    from PIL import ImageDraw

    if progress <= 0:
        return
    d = ImageDraw.Draw(img)
    cx, cy = xy
    n = int(60 * min(1.0, progress))
    pts = []
    for k in range(n + 1):
        a = -math.pi / 2 + k / 60 * 2.15 * math.pi  # da un poco más de una vuelta (trazo a mano)
        wob = 1 + 0.06 * math.sin(k * 0.5)
        pts.append((cx + math.cos(a) * r * 1.15 * wob, cy + math.sin(a) * r * 0.85 * wob))
    if len(pts) > 1:
        d.line(pts, fill=(255, 255, 255), width=20, joint="curve")
        d.line(pts, fill=color, width=12, joint="curve")
    if progress > 0.8:  # flecha
        ax, ay = cx + r * 1.9, cy - r * 1.5
        bx, by = cx + r * 1.05, cy - r * 0.62
        d.line([(ax, ay), (bx, by)], fill=(255, 255, 255), width=20)
        d.line([(ax, ay), (bx, by)], fill=color, width=12)
        ang = math.atan2(by - ay, bx - ax)
        for s_ in (-0.5, 0.5):
            hx, hy = bx - 46 * math.cos(ang + s_), by - 46 * math.sin(ang + s_)
            d.line([(bx, by), (hx, hy)], fill=color, width=12)


def draw_effects(img, beat, ts, project_fn, upx=60.0):
    """Dibuja los efectos de un beat. project_fn(ref) -> (x, y) en pantalla."""
    for ef in beat.get("efectos", []):
        p = project_fn(ef.get("en"))
        if not p:
            continue
        sc = max(0.5, min(2.2, upx / 60 * float(ef.get("tam", 1.0))))
        {"calor": draw_heat, "frio": draw_cold, "chispas": draw_sparks}.get(ef.get("tipo"), draw_heat)(img, p, ts, sc)
    c = beat.get("circulo")
    if c:
        p = project_fn(c.get("en"))
        if p:
            draw_circle_annot(img, p, float(c.get("radio", 1.0)) * upx, _ease((ts - float(c.get("desde", 0.7))) / 0.5))


def draw_dust(img, t, w, h, n=26):
    """Partículas de polvo flotando en la luz (la escena se siente viva)."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img, "RGBA")
    for j in range(n):
        ph = j * 2.399
        x = (w * ((j * 0.137) % 1.0) + 40 * math.sin(t * 0.3 + ph)) % w
        y = (h * ((j * 0.291) % 1.0) - t * (12 + j % 5 * 4)) % h
        r = 3 + (j % 4)
        a = int(70 + 50 * math.sin(t * 1.3 + ph))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, max(0, a)))


def _split_frame(spec, ts, cam, big, alt_big, anchors, w, h):
    """Pantalla dividida ANTES / DESPUÉS: izquierda = mundo base, derecha = mundo alternativo."""
    from PIL import ImageDraw

    out = Image.new("RGB", (w, h), (20, 18, 28))
    half = w // 2
    for side, (img_src, key) in enumerate(((big, "izq"), (alt_big, "der"))):
        c = spec.get(key, {})
        img_src = alt_big if c.get("mundo") == "alt" else (big if c.get("mundo") == "base" else img_src)
        center = _pt(c.get("ver"), anchors)
        zoom = float(c.get("zoom", 0.8)) * (1 + 0.02 * ts)
        fr = cam.frame(img_src, center, zoom)
        x0b, y0b, x1b, _ = cam.crop_box(center, zoom)
        zf = w / (x1b - x0b)
        proj = lambda ref, c_=center, z_=zoom: cam.world_to_frame(_pt(ref, anchors), c_, z_) if ref else None  # noqa
        draw_effects(fr, {"efectos": c.get("efectos", [])}, ts, proj, U * zf * 0.5)
        part = fr.crop((w // 4, 0, w // 4 + half, h))
        q = _ease(ts / 0.45)  # cada mitad entra deslizándose
        off = int((1 - q) * half * (-1 if side == 0 else 1))
        out.paste(part, (side * half + off, 0))
    d = ImageDraw.Draw(out)
    d.line([(half, 0), (half, h)], fill=(255, 255, 255), width=10)
    d.line([(half, 0), (half, h)], fill=OUT, width=4)
    for side, txt in enumerate(spec.get("textos", ["BEFORE", "AFTER"])):
        ap = _back((ts - 0.5 - side * 0.3) / 0.35)
        if ap > 0.05:
            txt = txt.replace("❌", "").replace("✅", "").replace("✔", "").strip()
            f = _font(int(58 * ap))
            tw = d.textlength(txt, font=f)
            icon = 54 * ap
            cx = side * half + half / 2
            col = (255, 90, 95) if side == 0 else (46, 230, 166)
            bx0, bx1 = cx - (tw + icon + 18) / 2 - 22, cx + (tw + icon + 18) / 2 + 22
            d.rounded_rectangle([bx0, 300 - 50 * ap, bx1, 300 + 50 * ap], radius=20, fill=col, outline=OUT, width=6)
            ix, iy = bx0 + 22 + icon / 2, 300
            if side == 0:  # ✗ dibujada
                for a, b_ in (((-1, -1), (1, 1)), ((-1, 1), (1, -1))):
                    d.line([(ix + a[0] * icon * 0.35, iy + a[1] * icon * 0.35), (ix + b_[0] * icon * 0.35,
                            iy + b_[1] * icon * 0.35)], fill=(255, 255, 255), width=int(10 * ap))
            else:  # ✓ dibujada
                d.line([(ix - icon * 0.38, iy), (ix - icon * 0.1, iy + icon * 0.3), (ix + icon * 0.4, iy - icon * 0.35)],
                       fill=(255, 255, 255), width=int(10 * ap), joint="curve")
            d.text((ix + icon / 2 + 14, 300 - 36 * ap), txt, font=f, fill=(255, 255, 255), stroke_width=4,
                   stroke_fill=OUT)
    return out
