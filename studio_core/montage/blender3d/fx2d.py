"""Efectos 2D encima del render 3D (rápidos, deterministas: el mismo t da el mismo cuadro).

Clima: nieve (suave o ventisca), viento, lluvia, calor. Expresiones: íconos 3D que saltan sobre la cabeza.
Ilustración: ondas de sonido, líneas de velocidad, brújula + campo magnético, "rayos X" bajo el suelo,
reflector (foco) que reemplaza al círculo rojo.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _ease_back(k):
    k = max(0.0, min(1.0, k))
    c = 1.70158
    return 1 + (c + 1) * (k - 1) ** 3 + c * (k - 1) ** 2


def _fade(t, dur, fin=0.25, fout=0.35):
    if t < 0 or t > dur:
        return 0.0
    return max(0.0, min(1.0, t / fin, (dur - t) / fout))


# ------------------------------------------------------------------ clima
class Weather:
    """Partículas que no dependen del cuadro anterior (posición = función del tiempo)."""

    def __init__(self, w, h, seed=3, n=420):
        r = random.Random(seed)
        self.w, self.h = w, h
        self.p = [(r.random(), r.random(), 0.35 + r.random() * 0.65, r.random() * 6.28, r.random()) for _ in range(n)]

    def snow(self, img, t, amount=0.35, wind=0.0, alpha=1.0):
        """amount 0..1 (cuántos copos), wind 0..1 (ventisca: copos rápidos y estirados en diagonal)."""
        if amount <= 0 or alpha <= 0:
            return
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        n = int(len(self.p) * amount)
        for (x0, y0, z, ph, s) in self.p[:n]:
            fall = (0.10 + 0.16 * z) * (1 + wind * 1.6)
            y = ((y0 + t * fall) % 1.0) * (self.h + 40) - 20
            drift = (0.03 + wind * 0.55) * z
            x = ((x0 + t * drift + 0.012 * math.sin(t * 1.7 + ph)) % 1.0) * self.w
            r = (2 + 5.5 * z) * (self.w / 1080)
            a = int(255 * alpha * (0.45 + 0.55 * z))
            if wind > 0.3:  # ventisca: trazos
                L = r * (2 + 7 * wind)
                d.line((x - L * 0.9, y - L * 0.35, x, y), fill=(255, 255, 255, a), width=max(1, int(r * 0.8)))
            else:
                d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, a))
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(0.6)))

    def wind(self, img, t, strength=1.0, alpha=1.0):
        """Ráfagas: líneas curvas blancas que cruzan la pantalla."""
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for i in range(int(9 * strength)):
            ph = (t * (0.9 + 0.13 * i) + i * 0.37) % 1.6
            if ph > 1.0:
                continue
            y = self.h * (0.12 + 0.76 * ((i * 0.618) % 1))
            x0 = -0.4 * self.w + ph * 1.8 * self.w
            pts = [(x0 + k * 22, y + 26 * math.sin(k * 0.22 + i + t * 3)) for k in range(18)]
            a = int(170 * alpha * math.sin(math.pi * ph))
            d.line(pts, fill=(255, 255, 255, a), width=max(2, int(4 * self.w / 1080)), joint="curve")
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.2)))

    def rain(self, img, t, amount=0.6, alpha=1.0):
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for (x0, y0, z, ph, s) in self.p[:int(len(self.p) * amount)]:
            y = ((y0 + t * (1.4 + z)) % 1.0) * self.h
            x = ((x0 + t * 0.15) % 1.0) * self.w
            L = 26 + 30 * z
            d.line((x, y, x - L * 0.25, y - L), fill=(200, 220, 255, int(150 * alpha * z)), width=2)
        img.alpha_composite(layer)


def heat(arr, t, alpha=1.0):
    """Calor: tono cálido + ondulación del aire."""
    h = arr.shape[0]
    rows = (np.sin(np.arange(h) * 0.05 + t * 9) * 3 * alpha).astype(int)
    out = arr.copy()
    for y in range(0, h, 2):
        out[y:y + 2] = np.roll(arr[y:y + 2], rows[y], axis=1)
    tint = np.array([255, 150, 60], np.float32)
    return np.clip(out * (1 - 0.12 * alpha) + tint * 0.12 * alpha, 0, 255).astype(np.uint8)


def frost(arr, alpha=1.0):
    """Frío: tono azul y bordes escarchados."""
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    edge = np.clip(1 - np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy)) / (0.16 * w), 0, 1) ** 2
    tint = np.array([200, 230, 255], np.float32)
    k = (0.08 + 0.55 * edge)[..., None] * alpha
    return np.clip(arr * (1 - k) + tint * k, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ expresiones e ilustraciones
def icon_pop(img, emo, xy, t, dur, size, k=0):
    """Ícono que salta (rebote), se mece y flota. emo(emoji, px) -> PIL RGBA."""
    a = _fade(t, dur, 0.12, 0.3)
    if a <= 0:
        return
    s = _ease_back(t / 0.35) * size
    im = emo(int(max(8, s)))
    if im is None:
        return
    im = im.rotate(10 * math.sin(t * 6 + k), resample=Image.BICUBIC, expand=True)
    if a < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    x, y = xy[0] + k * size * 0.75 - im.width / 2, xy[1] - im.height - 12 * t - 6 * math.sin(t * 4 + k)
    img.alpha_composite(im, (int(x), int(y)))


def orbit_icons(img, emo, xy, t, dur, size, n=3):
    """Iconitos (p.ej. ❄️) girando alrededor de la cabeza."""
    a = _fade(t, dur, 0.2, 0.3)
    if a <= 0:
        return
    for i in range(n):
        ang = t * 2.4 + i * 2 * math.pi / n
        x = xy[0] + math.cos(ang) * size * 1.3
        y = xy[1] - size * 0.4 + math.sin(ang) * size * 0.45
        im = emo(int(size * (0.45 + 0.12 * math.sin(ang))))
        if im is not None:
            im = im.copy()
            if a < 1:
                im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
            img.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))


def sound_waves(img, xy, t, dur, size):
    """Ondas de sonido ")))" a los dos lados de la cabeza."""
    a = _fade(t, dur, 0.15, 0.3)
    if a <= 0:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(3):
        ph = ((t * 1.4) + i / 3) % 1.0
        r = size * (0.5 + ph * 1.2)
        al = int(230 * a * (1 - ph))
        wd = max(3, int(size * 0.07))
        for sgn, (a0, a1) in ((1, (-40, 40)), (-1, (140, 220))):
            box = (xy[0] - r, xy[1] - r, xy[0] + r, xy[1] + r)
            d.arc(box, a0, a1, fill=(255, 255, 255, al), width=wd)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(0.8)))


def speed_lines(img, t, dur, center=None, alpha=1.0):
    """Líneas de velocidad estilo anime desde los bordes hacia el centro."""
    a = _fade(t, dur, 0.05, 0.25) * alpha
    if a <= 0:
        return
    w, h = img.size
    cx, cy = center or (w / 2, h / 2)
    r = random.Random(int(t * 24))  # cambian cada cuadro (parpadeo)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    R = math.hypot(w, h) * 0.6
    for _ in range(46):
        ang = r.random() * 2 * math.pi
        r0 = R * (0.55 + r.random() * 0.25)
        x0, y0 = cx + math.cos(ang) * R * 1.1, cy + math.sin(ang) * R * 1.1
        x1, y1 = cx + math.cos(ang) * r0, cy + math.sin(ang) * r0
        d.polygon([(x0 + math.sin(ang) * 6, y0 - math.cos(ang) * 6), (x0 - math.sin(ang) * 6, y0 + math.cos(ang) * 6),
                   (x1, y1)], fill=(255, 255, 255, int(200 * a)))
    img.alpha_composite(layer)


def magnetic(img, emo, t, dur, size):
    """Brújula que gira hacia el noreste + líneas de campo magnético que fluyen."""
    a = _fade(t, dur, 0.25, 0.35)
    if a <= 0:
        return
    w, h = img.size
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(7):
        yb = h * (0.18 + i * 0.1)
        pts = []
        for k in range(40):
            x = 120 + (w - 240) * k / 39  # dentro de los márgenes laterales (zona segura)
            pts.append((x, yb + 60 * math.sin(k * 0.25 + i * 0.7) - 40 * math.cos((x / w) * math.pi)))
        ph = (t * 2 + i * 0.3) % 1.0
        for k in range(0, 39, 2):  # trazos discontinuos que avanzan (sensación de flujo)
            if ((k / 39) - ph) % 1.0 < 0.5:
                d.line((pts[k], pts[k + 1]), fill=(120, 210, 255, int(170 * a)), width=4)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.5)))
    im = emo(int(size))
    if im is not None:
        ang = -45 * _ease_back(min(1, t / 0.8)) + 4 * math.sin(t * 5)
        im = im.rotate(ang, resample=Image.BICUBIC, expand=True)
        if a < 1:
            im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
        # abajo a la derecha, entre los subtítulos y la zona segura: arriba van etiquetas y marca de agua
        img.alpha_composite(im, (int(w * 0.76 - im.width / 2), int(h * 0.71 - im.height / 2)))


def xray(img, emo, xy, t, dur, size, label=None):
    """Algo escondido bajo el suelo: círculo discontinuo que late + ícono semitransparente."""
    a = _fade(t, dur, 0.25, 0.35)
    if a <= 0:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = size * (0.75 + 0.06 * math.sin(t * 6))
    for k in range(24):
        if k % 2 == 0:
            a0 = k * 15 + t * 40
            d.arc((xy[0] - r, xy[1] - r * 0.6, xy[0] + r, xy[1] + r * 0.6), a0, a0 + 13,
                  fill=(255, 255, 255, int(230 * a)), width=5)
    img.alpha_composite(layer)
    im = emo(int(size * 0.9))
    if im is not None:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: int(v * 0.75 * a)))
        img.alpha_composite(im, (int(xy[0] - im.width / 2), int(xy[1] - im.height / 2)))


def spotlight(arr, xy, t, dur, radius):
    """Reflector: oscurece alrededor, aro brillante que late y flecha que rebota. Reemplaza al círculo rojo."""
    a = _fade(t, dur, 0.25, 0.4)
    if a <= 0:
        return arr
    h, w = arr.shape[:2]
    yy, xx = np.ogrid[0:h, 0:w]
    r = radius * (1.0 + 0.04 * math.sin(t * 5))
    dist = np.sqrt((xx - xy[0]) ** 2 + (yy - xy[1]) ** 2)
    shade = 1 - 0.55 * a * np.clip((dist - r) / (r * 0.5), 0, 1)
    out = (arr.astype(np.float32) * shade[..., None]).astype(np.uint8)
    img = Image.fromarray(out).convert("RGBA")
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(2):  # aros que salen del borde
        ph = (t * 0.9 + i * 0.5) % 1.0
        rr = r * (1 + ph * 0.35)
        d.ellipse((xy[0] - rr, xy[1] - rr, xy[0] + rr, xy[1] + rr), outline=(255, 255, 255, int(220 * a * (1 - ph))),
                  width=max(3, int(radius * 0.03)))
    # flecha amarilla que rebota, desde la izquierda apuntando al centro (no choca con los íconos de arriba)
    s = radius * 0.22
    bx = xy[0] - r - 30 - 22 * abs(math.sin(t * 5))
    ay = xy[1]
    d.polygon([(bx + s, ay), (bx - s * 0.2, ay - s * 0.8), (bx - s * 0.2, ay - s * 0.3), (bx - s * 1.1, ay - s * 0.3),
               (bx - s * 1.1, ay + s * 0.3), (bx - s * 0.2, ay + s * 0.3), (bx - s * 0.2, ay + s * 0.8)],
              fill=(255, 214, 10, int(255 * a)), outline=(30, 27, 46, int(255 * a)))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(0.6)))
    return np.asarray(img.convert("RGB"))


def breath(img, xy, t, facing=1, every=2.3):
    """Vaho de la respiración en el frío: nubecita blanca que sale del hocico y se deshace."""
    ph = (t % every) / 1.1
    if ph > 1:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w = img.size[0]
    for k in range(5):
        u = ph - k * 0.06
        if u <= 0:
            continue
        r = w * (0.012 + 0.03 * u)
        x = xy[0] + facing * w * 0.05 * u * (1 + k * 0.15)
        y = xy[1] - w * 0.03 * u - k * 4
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(150 * (1 - u))))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(w * 0.006)))


def mark(img, emo, xy, t, dur, size):
    """Marca grande (✅/❌) que cae y rebota sobre un animal."""
    a = _fade(t, dur, 0.1, 0.3)
    if a <= 0:
        return
    k = _ease_back(t / 0.4)
    im = emo(int(max(8, size * k)))
    if im is None:
        return
    im = im.copy()
    if a < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    img.alpha_composite(im, (int(xy[0] - im.width / 2), int(xy[1] - im.height - (1 - min(1, t / 0.3)) * 60)))


def puff(img, xy, t, size):
    """Nieve que salpica hacia los lados al aterrizar (corona de partículas que se abre y cae)."""
    if t < 0 or t > 0.8:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = random.Random(11)
    for i in range(34):
        ang = math.pi * (1.05 + 0.9 * r.random())  # hacia arriba y a los lados
        v = size * (0.6 + r.random() * 0.9)
        x = xy[0] + math.cos(ang) * v * t * 1.6
        y = xy[1] + math.sin(ang) * v * t * 1.2 + 900 * t * t * size / 400
        rad = size * (0.03 + 0.05 * r.random()) * (1 - t * 0.6)
        d.ellipse((x - rad, y - rad, x + rad, y + rad), fill=(255, 255, 255, int(235 * (1 - t / 0.8))))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.0)))


def bokeh(img, t, n=7, seed=21):
    """Copos grandes y desenfocados muy cerca de la cámara: dan profundidad y movimiento al cuadro."""
    w, h = img.size
    r = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(n):
        x0, sp, sz, ph = r.random(), 0.05 + r.random() * 0.06, w * (0.025 + r.random() * 0.04), r.random()
        y = ((ph + t * sp) % 1.2 - 0.1) * h
        x = (x0 + 0.03 * math.sin(t * 0.8 + i)) * w
        d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=(255, 255, 255, 70))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(w * 0.012)))


def sparkles(img, t, n=26, seed=5):
    """Destellos que titilan sobre la nieve (mitad de abajo del cuadro)."""
    w, h = img.size
    r = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(n):
        x, y = r.random() * w, h * (0.55 + 0.4 * r.random())
        k = max(0.0, math.sin(t * (2.5 + r.random() * 3) + r.random() * 6.28)) ** 6
        if k < 0.05:
            continue
        L = w * 0.012 * k
        a = int(255 * k)
        d.line((x - L, y, x + L, y), fill=(255, 255, 255, a), width=2)
        d.line((x, y - L, x, y + L), fill=(255, 255, 255, a), width=2)
    img.alpha_composite(layer)
