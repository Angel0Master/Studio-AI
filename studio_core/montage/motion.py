"""Motor de animación cuadro por cuadro (numpy + Pillow -> ffmpeg).

Cada frame se compone así:
  fondo (video real con paneo / foto con Ken Burns / fondo animado)
  -> oscurecido para que el texto se lea + viñeta
  -> sticker (emoji) que entra con rebote y flota
  -> cámara: golpe de zoom y sacudida al empezar cada escena, empuje lento
  -> transición (barrido con desenfoque / destello / zoom)
  -> barra de progreso + grano de película
Los textos (titulares cinéticos, subtítulos, gancho) se queman después con ASS.
"""
from __future__ import annotations

import math
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from .render import probe_duration


def _probe_size(path: str) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
    try:
        return int(out[0]), int(out[1])
    except (ValueError, IndexError):
        return 16, 9


@dataclass
class MotionScene:
    start: float
    end: float
    bg: str | None = None          # ruta de video o foto
    bg_kind: str | None = None     # video | photo | None (fondo animado)
    sticker: str | None = None     # PNG con transparencia (emoji)
    sticker_side: str = "right"    # right | left | center
    transition: str = "whip"       # whip | flash | zoom | cut
    sticker_y: float = 0.405       # altura del sticker (entre titular y subtítulos)
    sticker_at: float = 0.12       # segundos tras el inicio de la escena en que aparece
    sticker_size: int = 260
    dim: float = 0.0               # oscurecer el fondo extra (0-1), p. ej. para el quiz
    mask: bool = True              # False = sin oscurecer (animaciones Manim que ya traen su diseño)
    mascot: dict | list | None = None  # personaje(s): {"expresion","pose","lado","paleta","objeto","entrada","habla"}
    lupa: dict | None = None       # {"zoom": [x, y]} o {"_png": ruta}, posición x/y opcional


def _rgb(h: str):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


# ---------------------------------------------------------------- fondos
class _VideoSource:
    """Lee frames de un clip con ffmpeg.

    - Clip vertical: pantalla completa.
    - Clip horizontal: se ve casi completo en el centro (con paneo suave) sobre una
      copia difuminada del mismo clip (estilo Shorts). Así no se ve "demasiado cerca".
    """

    def __init__(self, path: str, dur: float, w: int, h: int, fps: int, seed: int):
        self.w, self.h = w, h
        clip_d = probe_duration(path)
        cw, ch = _probe_size(path)
        rnd = random.Random(seed)
        off = 0.0 if clip_d <= dur + 1 else rnd.uniform(clip_d * 0.1, max(clip_d * 0.1, clip_d - dur - 0.5))
        a, b = (0.3, 0.7) if rnd.random() < 0.5 else (0.7, 0.3)
        d = max(dur, 0.1)
        grade = "eq=contrast=1.06:saturation=1.18"
        if cw / max(ch, 1) <= 0.8:
            fc = (f"[0:v]fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},{grade},"
                  f"format=rgb24[out]")
        else:
            fg_h = int(h * 0.46) // 2 * 2
            fc = (f"[0:v]fps={fps},split[a][b];"
                  f"[a]scale={w // 4}:{h // 4}:force_original_aspect_ratio=increase,crop={w // 4}:{h // 4},"
                  f"boxblur=12:2,eq=brightness=-0.10:saturation=1.35,scale={w}:{h}[bg];"
                  f"[b]scale=-2:{fg_h}:flags=bicubic,crop='min(iw,{w})':{fg_h}:"
                  f"x='(iw-min(iw,{w}))*({a}+({b - a})*t/{d:.3f})':y=0,{grade}[fg];"
                  f"[bg][fg]overlay=x='(W-w)/2':y='(H-h)/2-{int(h * 0.02)}',format=rgb24[out]")
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-stream_loop", "-1", "-ss", f"{off:.2f}", "-i", path, "-t", f"{dur + 0.5:.2f}",
             "-filter_complex", fc, "-map", "[out]", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.last = np.zeros((h, w, 3), np.uint8)

    def frame(self, _p: float) -> np.ndarray:
        raw = self.p.stdout.read(self.w * self.h * 3)
        if len(raw) == self.w * self.h * 3:
            self.last = np.frombuffer(raw, np.uint8).reshape(self.h, self.w, 3)
        return self.last

    def close(self):
        self.p.kill()


class _PhotoSource:
    """Foto con movimiento. Vertical: pantalla completa con Ken Burns.
    Horizontal: casi completa en el centro (paneo + zoom) sobre su copia difuminada."""

    def __init__(self, path: str, w: int, h: int, seed: int):
        self.w, self.h = w, h
        img = Image.open(path).convert("RGB")
        rnd = random.Random(seed)
        self.z0, self.z1 = (1.0, 1.12) if rnd.random() < 0.5 else (1.12, 1.0)
        self.dx = rnd.choice([-1, 1])
        self.fill = img.width / img.height > 0.8
        if self.fill:
            sbg = max(w / 4 / img.width, h / 4 / img.height)
            bg = img.resize((max(1, int(img.width * sbg)), max(1, int(img.height * sbg))), Image.BILINEAR)
            bg = bg.crop(((bg.width - w // 4) // 2, (bg.height - h // 4) // 2,
                          (bg.width - w // 4) // 2 + w // 4, (bg.height - h // 4) // 2 + h // 4))
            bg = bg.filter(ImageFilter.GaussianBlur(6)).resize((w, h), Image.BICUBIC)
            self.bg = Image.fromarray((np.asarray(bg).astype(np.float32) * 0.85).astype(np.uint8))
            self.fg_h = int(h * 0.46)
            sc = max(self.fg_h * 1.12 / img.height, w * 1.12 / img.width)
            self.img = img.resize((int(img.width * sc), int(img.height * sc)), Image.LANCZOS)
            self.fg_w = min(w, int(self.img.width / 1.12))
        else:
            s = max(w * 1.15 / img.width, h * 1.15 / img.height)
            self.img = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)

    def frame(self, p: float) -> np.ndarray:
        W, H = self.img.size
        z = self.z0 + (self.z1 - self.z0) * p
        if self.fill:
            tw, th = self.fg_w, self.fg_h
            cw, ch = min(W, tw * 1.12 / z), min(H, th * 1.12 / z)
            cx = W / 2 + self.dx * (W - cw) / 2 * (p * 2 - 1) * 0.8
            cy = H / 2
            fg = self.img.resize((tw, th), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))
            out = self.bg.copy()
            out.paste(fg, ((self.w - tw) // 2, (self.h - th) // 2 - int(self.h * 0.02)))
            return np.asarray(out)
        cw, ch = min(W, self.w * 1.15 / z), min(H, self.h * 1.15 / z)
        cx = W / 2 + self.dx * (W - cw) / 2 * (p - 0.5)
        cy = H / 2
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        return np.asarray(self.img.resize((self.w, self.h), Image.BILINEAR, box=box))

    def close(self):
        pass


class _AnimatedBg:
    """Fondo de marca con manchas de color que se mueven (sin stock)."""

    def __init__(self, colors: dict, w: int, h: int, seed: int):
        self.w, self.h = w, h
        sw, sh = w // 8, h // 8
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        self.xx, self.yy, self.sw, self.sh = xx, yy, sw, sh
        self.base = _rgb(colors["fondo"])
        self.blobs = []
        rnd = random.Random(seed)
        for c in ("acento", "secundario", "positivo", "fondo_2"):
            self.blobs.append((_rgb(colors.get(c, colors["fondo_2"])), rnd.random() * 6.28, rnd.uniform(0.6, 1.4)))
        self.t = 0.0

    def frame(self, p: float) -> np.ndarray:
        self.t += 1 / 30
        img = np.tile(self.base, (self.sh, self.sw, 1))
        for i, (col, ph, sp) in enumerate(self.blobs):
            cx = self.sw * (0.5 + 0.38 * math.sin(self.t * 0.7 * sp + ph))
            cy = self.sh * (0.5 + 0.4 * math.cos(self.t * 0.5 * sp + ph * 1.3))
            d2 = ((self.xx - cx) ** 2 + (self.yy - cy) ** 2) / (self.sw * 0.45) ** 2
            a = np.exp(-d2)[..., None] * (0.55 if i < 3 else 0.8)
            img = img * (1 - a) + col * a
        small = Image.fromarray(img.clip(0, 255).astype(np.uint8))
        return np.asarray(small.resize((self.w, self.h), Image.BICUBIC))

    def close(self):
        pass


# ---------------------------------------------------------------- render
def _ease_out_back(x: float) -> float:
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _emoji_img(path: str, size: int) -> Image.Image:
    return Image.open(path).convert("RGBA").resize((size, size), Image.BILINEAR)


def _paste_mascot(img: Image.Image, spec: dict, tg: float, ts: float, voice_level: float, w: int, h: int,
                  changed: bool) -> None:
    """Dibuja a un personaje con su acción: cortar, llorar, pensar, saltar, temblar, dormir,
    además de boca según la voz, parpadeo, balanceo, entrada caminando y objeto en la mano."""
    from PIL import ImageDraw

    from .mascot import draw_mascot, eye_positions, hand_position, head_top

    act = spec.get("accion")
    speaks = spec.get("habla", True)
    mouth = 0 if (not speaks or voice_level < 0.18) else (1 if voice_level < 0.45 else 2)
    seed = hash(spec.get("paleta", "masta")) % 7
    blink = ((tg + seed * 0.37) % 3.3) < 0.1
    side = spec.get("lado", "right")
    flip = side in ("right", "far_right")  # brazo "de afuera" apunta hacia el centro de la pantalla
    tx = {"left": 0.26, "center": 0.5, "far_left": 0.16, "far_right": 0.84}.get(side, 0.74) * w
    scale = float(spec.get("escala", 0.82))
    t_in = float(spec.get("aparece", 0.0))  # segundo de la escena en que entra (para "sale alguien")
    if ts < t_in:
        return
    ta = ts - t_in
    walking = spec.get("entrada") == "walk" and ta < 0.9
    step = int(ta / 0.15) % 2 if walking else -1
    pose = "idle" if walking else spec.get("pose", "idle")
    expr = spec.get("expresion", "neutral")
    arms = None
    if act == "cortar" and not walking:
        chop = abs(math.sin(ta * 8.5))  # golpe del cuchillo arriba-abajo
        arms = ((15, 10), (int(40 + 40 * chop) // 5 * 5, -50))
    elif act == "llorar" and not walking:
        expr = "crying"
        sway = int(8 * math.sin(ta * 7)) // 2 * 2
        arms = ((30 + sway, 20), (30 - sway, 20))  # brazos caídos, temblando
    elif act == "saltar" and not walking:
        arms = ((150, 10), (150, 10))
    spr = draw_mascot(expr, pose, mouth, blink, flip, spec.get("paleta", "masta"), step, arms)
    pop = 1.0 + (0.12 * math.exp(-ta * 10) if changed and not spec.get("entrada") else 0.0)
    k = scale * pop
    sw, sh = int(spr.width * k), int(spr.height * k)
    spr = spr.resize((sw, sh), Image.BILINEAR)
    bob = int((14 * abs(math.sin(ta * 21)) if walking else 8 * math.sin(tg * 2.2 + seed)))
    if act == "saltar" and not walking:
        bob = int(140 * abs(math.sin(ta * 5.5)))
    x = tx - sw / 2
    if act == "temblar":
        x += 9 * math.sin(ta * 60)
    if walking:  # entra desde el borde más cercano
        start = -sw if tx < w / 2 else w
        q = min(1.0, ta / 0.9)
        x = start + (x - start) * (1 - (1 - q) ** 2)
    y = h - sh - 30 - bob

    # Tabla de cortar y cebolla delante del personaje (acción "cortar")
    board_png = spec.get("_corte_png")
    if act == "cortar" and not walking:
        hx, hy = hand_position(pose, flip, ((15, 10), (40, -50)))  # mano en el punto más bajo del golpe
        bx, by = x + hx * k + (-40 if flip else 40), y + hy * k + 30
        d = ImageDraw.Draw(img)
        for lx in (bx - 110, bx + 110):  # mesita
            d.line([(lx, by + 30), (lx, h - 40)], fill="#2A2438", width=12)
        d.rounded_rectangle([bx - 160, by + 20, bx + 160, by + 60], radius=10, fill="#A06A3C", outline="#2A2438",
                            width=6)
        d.rounded_rectangle([bx - 130, by, bx + 130, by + 28], radius=12, fill="#E0B27A", outline="#2A2438",
                            width=5)
    img.paste(spr, (int(x), int(y)), spr)
    if act == "cortar" and not walking and board_png:
        size = 150
        o = _emoji_img(board_png, size)
        cuts = int(ta * 8.5 / math.pi)  # cuántos golpes van
        if cuts < 3:
            img.paste(o, (int(bx - size / 2), int(by - size + 18)), o)
        else:  # partida en dos, con pedacitos
            left, right = o.crop((0, 0, size // 2, size)), o.crop((size // 2, 0, size, size))
            sep = min(40, (cuts - 2) * 12)
            img.paste(left, (int(bx - size / 2 - sep), int(by - size + 18)), left)
            img.paste(right, (int(bx + sep), int(by - size + 18)), right)
            d = ImageDraw.Draw(img)
            for j in range(min(10, cuts * 2)):
                px = bx - 90 + (j * 37) % 180
                d.ellipse([px - 9, by - 14, px + 9, by + 2], fill="#F2E6C9", outline="#2A2438", width=3)

    # Lágrimas (acción "llorar")
    if act == "llorar" and not walking:  # chorros de lágrimas de caricatura
        d = ImageDraw.Draw(img)
        from .mascot import W as MW

        for ex, ey in eye_positions(flip):
            out = -1 if ex < MW / 2 else 1
            x0, y0 = x + ex * k, y + (ey + 20) * k
            pts = [(x0 + out * (20 + 90 * q ** 0.8), y0 + 120 * q * q + 30 * q) for q in [i / 10 for i in range(11)]]
            d.line(pts, fill=(110, 190, 255), width=26, joint="curve")
            for j in range(4):  # gotas que salpican
                q = ((ta * 1.8 + j / 4) % 1.0)
                gx = x0 + out * (110 + 60 * q)
                gy = y0 + 150 + q * 380
                r = 15 * (1 - q * 0.35)
                d.ellipse([gx - r, gy - r * 1.3, gx + r, gy + r], fill=(110, 190, 255), outline="#2A2438", width=3)

    # Burbuja de pensamiento (acción "pensar")
    if act == "pensar" and spec.get("_burbuja_png") and ta > 0.3:
        hx, hy = head_top()
        bx, by = x + hx * k + (-160 if flip else 160), y + hy * k - 140
        q = min(1.0, (ta - 0.3) / 0.35)
        r = int(150 * _ease_out_back(q))
        if r > 10:
            d = ImageDraw.Draw(img)
            for j, rr in enumerate((16, 26)):
                cx_ = x + hx * k + (-60 - 40 * j if flip else 60 + 40 * j)
                cy_ = y + hy * k - 20 - 50 * j
                d.ellipse([cx_ - rr, cy_ - rr, cx_ + rr, cy_ + rr], fill="#FFFFFF", outline="#2A2438", width=5)
            d.ellipse([bx - r, by - r * 0.8, bx + r, by + r * 0.8], fill="#FFFFFF", outline="#2A2438", width=6)
            o = _emoji_img(spec["_burbuja_png"], int(r * 1.1))
            img.paste(o, (int(bx - o.width / 2), int(by - o.height / 2)), o)

    # Zzz (acción "dormir")
    if act == "dormir":
        d = ImageDraw.Draw(img)
        hx, hy = head_top()
        for j in range(3):
            q = (ta * 0.6 + j / 3) % 1.0
            zx, zy = x + hx * k + 80 + q * 120, y + hy * k - q * 220
            fs = int(40 + 30 * q)
            d.line([(zx, zy), (zx + fs, zy), (zx, zy + fs), (zx + fs, zy + fs)], fill="#2A2438", width=7)

    prop = spec.get("_objeto_png")
    if prop and not walking and act not in ("llorar", "saltar"):
        hx, hy = hand_position(pose, flip, arms)
        o = Image.open(prop).convert("RGBA")
        size = int(190 * scale)
        o = o.resize((size, size), Image.BILINEAR).rotate(-12 if not flip else 12, Image.BILINEAR, expand=True)
        img.paste(o, (int(x + hx * k - o.width / 2), int(y + hy * k - o.height * 0.75)), o)


def _paste_lupa(img: Image.Image, spec: dict, ts: float, w: int, h: int) -> None:
    """Lupa de detalle (estilo ArkoExplica): círculo con zoom a una zona o con un objeto grande."""
    from PIL import ImageDraw

    t = ts - float(spec.get("desde", 0.35))
    if t <= 0:
        return
    k = min(1.0, _ease_out_back(min(t / 0.35, 1.0)))
    r = int(w * float(spec.get("tam", 0.17)) * k)
    if r < 8:
        return
    cx, cy = int(w * spec.get("x", 0.5)), int(h * spec.get("y", 0.265))
    inner = Image.new("RGBA", (2 * r, 2 * r), (245, 245, 240, 255))
    if spec.get("zoom"):
        zx, zy = spec["zoom"]
        zr = int(r / float(spec.get("aumento", 2.4)))
        box = (int(zx * w) - zr, int(zy * h) - zr, int(zx * w) + zr, int(zy * h) + zr)
        inner = img.crop(box).resize((2 * r, 2 * r), Image.BILINEAR).convert("RGBA")
    elif spec.get("_png"):
        o = Image.open(spec["_png"]).convert("RGBA").resize((int(1.4 * r), int(1.4 * r)), Image.BILINEAR)
        inner.paste(o, (int(0.3 * r), int(0.3 * r)), o)
    m = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(m).ellipse([0, 0, 2 * r - 1, 2 * r - 1], fill=255)
    d = ImageDraw.Draw(img)
    hx, hy = cx + int(r * 0.75), cy + int(r * 0.75)
    d.line([(hx, hy), (hx + int(r * 0.55), hy + int(r * 0.55))], fill=(30, 27, 46), width=max(6, r // 7))
    img.paste(inner, (cx - r, cy - r), m)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(30, 27, 46), width=max(6, r // 12))
    d.ellipse([cx - r + 8, cy - r + 8, cx + r - 8, cy + r - 8], outline=(255, 255, 255), width=max(4, r // 18))


def render_motion(scenes: list[MotionScene], out: str | Path, total: float, colors: dict,
                  w: int = 1080, h: int = 1920, fps: int = 30, logger=None,
                  punches: list[float] | None = None, voice_env=None) -> Path:
    """`voice_env`: nivel de voz 0-1 por frame (para mover la boca de la mascota)."""
    """`punches`: tiempos (s) de palabras enfatizadas -> golpe de zoom extra de la cámara."""
    punches = sorted(punches or [])
    out = Path(out)
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE)

    # Máscara: oscurece arriba (titulares) y abajo-centro (subtítulos) + viñeta.
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    xs = np.linspace(-1, 1, w, dtype=np.float32)[None, :]
    top = 1 - 0.55 * np.clip((0.42 - ys) / 0.42, 0, 1) ** 0.8
    low = 1 - 0.45 * np.exp(-((ys - 0.68) / 0.14) ** 2)
    vig = 1 - 0.35 * np.clip((xs ** 2 + ((ys - 0.5) * 2) ** 2) / 2, 0, 1)
    mask = ((top * low * vig).clip(0, 1) * 256).astype(np.uint16)[..., None]
    rng = np.random.default_rng(7)
    grains = [rng.integers(-6, 7, (h // 2, w // 2, 1), dtype=np.int16).repeat(2, 0).repeat(2, 1) for _ in range(4)]
    acc = _rgb(colors["acento"]).astype(np.uint8)

    n_total = int(round(total * fps))
    prev_frame = np.zeros((h, w, 3), np.uint8)
    fidx = 0
    for si, sc in enumerate(scenes):
        f0, f1 = int(round(sc.start * fps)), int(round(sc.end * fps))
        if si == len(scenes) - 1:
            f1 = n_total
        n = max(1, f1 - f0)
        dur = n / fps
        seed = si * 7919 + 13
        if sc.bg and sc.bg_kind == "video":
            src = _VideoSource(sc.bg, dur, w, h, fps, seed)
        elif sc.bg and sc.bg_kind == "photo":
            src = _PhotoSource(sc.bg, w, h, seed)
        else:
            src = _AnimatedBg(colors, w, h, seed)
        sticker = Image.open(sc.sticker).convert("RGBA") if sc.sticker else None
        sx = {"right": 0.74, "left": 0.26, "center": 0.5}.get(sc.sticker_side, 0.74)

        for k in range(n):
            ts = k / fps
            p = k / max(n - 1, 1)
            frame = src.frame(p)
            if sc.mask:
                m = mask if not sc.dim else (mask * (1 - sc.dim)).astype(np.uint16)
                frame = ((frame.astype(np.uint16) * m) >> 8).astype(np.uint8)
            img = Image.fromarray(frame)

            if sticker is not None:
                st = max(0.0, ts - sc.sticker_at)
                sc_k = 0.0 if st <= 0 else min(1.0, _ease_out_back(min(st / 0.35, 1.0)))
                if sc_k > 0.02:
                    size = int(sc.sticker_size * sc_k)
                    ang = 8 * math.sin(ts * 2.4 + si)
                    spr = sticker.resize((size, size), Image.BILINEAR).rotate(ang, Image.BILINEAR, expand=True)
                    cx = int(w * sx + 10 * math.sin(ts * 1.7))
                    cy = int(h * sc.sticker_y + 16 * math.sin(ts * 2.6 + 1))
                    img.paste(spr, (cx - spr.width // 2, cy - spr.height // 2), spr)

            if sc.mascot:
                lvl = float(voice_env[min(f0 + k, len(voice_env) - 1)]) if voice_env is not None and len(voice_env) else 0.0
                chars = sc.mascot if isinstance(sc.mascot, list) else [sc.mascot]
                prev = scenes[si - 1].mascot if si > 0 else None
                prev = prev if isinstance(prev, list) else ([prev] if prev else [])
                for ci, ch in enumerate(chars):
                    pv = prev[ci] if ci < len(prev) else None
                    changed = not pv or (pv.get("pose"), pv.get("expresion")) != (ch.get("pose"), ch.get("expresion"))
                    _paste_mascot(img, ch, (f0 + k) / fps, ts, lvl, w, h, changed)
            if sc.lupa:
                _paste_lupa(img, sc.lupa, ts, w, h)

            # Cámara: golpe de zoom + sacudida al inicio, empuje lento después.
            tg = (f0 + k) / fps
            # Movimiento de cámara SUAVE: un leve acercamiento al empezar y un empuje lento.
            if si == 0:  # frame 1: pequeño acercamiento hacia atrás (llama la atención sin marear)
                punch = 0.08 * math.exp(-ts * 5)
            else:
                punch = 0.0 if sc.transition == "cut" else 0.025 * math.exp(-ts * 7)
            for pt in punches:  # palabras clave: un empujoncito apenas visible
                if 0 <= tg - pt < 0.6:
                    punch += 0.03 * math.exp(-(tg - pt) * 7)
            z = 1.0 + 0.02 * p + punch
            cw, ch = w / z, h / z
            x0 = (w - cw) / 2
            y0 = (h - ch) / 2
            img = img.resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))

            # Transiciones: fundido rápido (sin barridos, destellos ni desenfoques fuertes).
            tr_n = 5
            if si > 0 and k < tr_n and sc.transition != "cut":
                q = (k + 1) / tr_n
                a = q * q * (3 - 2 * q)  # suavizado
                prev = np.asarray(Image.fromarray(prev_frame)).astype(np.float32)
                cur = np.asarray(img).astype(np.float32)
                img = Image.fromarray((prev * (1 - a) + cur * a).astype(np.uint8))

            arr = np.asarray(img).astype(np.int16)
            arr = np.clip(arr + grains[fidx % 4], 0, 255).astype(np.uint8)
            # Barra de progreso (abajo, discreta, dentro de la zona segura: 250 px abajo, 120 px a los lados)
            bw = int((w - 240) * (f0 + k) / max(n_total - 1, 1))
            arr[h - 264:h - 250, 120:120 + bw] = acc
            enc.stdin.write(arr.tobytes())
            if k == n - 1:
                prev_frame = arr
            fidx += 1
        src.close()
        if logger:
            logger.info("  escena %d/%d lista (%s)", si + 1, len(scenes), sc.bg_kind or "animado")
    enc.stdin.close()
    enc.wait()
    if enc.returncode != 0:
        raise RuntimeError("ffmpeg no pudo codificar el video animado")
    return out
