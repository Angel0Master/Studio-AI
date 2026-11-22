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


@dataclass
class MotionScene:
    start: float
    end: float
    bg: str | None = None          # ruta de video o foto
    bg_kind: str | None = None     # video | photo | None (fondo animado)
    sticker: str | None = None     # PNG con transparencia (emoji)
    sticker_side: str = "right"    # right | left | center
    transition: str = "whip"       # whip | flash | zoom | cut


def _rgb(h: str):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


# ---------------------------------------------------------------- fondos
class _VideoSource:
    """Lee frames de un clip con ffmpeg, recortado a vertical con paneo lateral."""

    def __init__(self, path: str, dur: float, w: int, h: int, fps: int, seed: int):
        self.w, self.h = w, h
        clip_d = probe_duration(path)
        rnd = random.Random(seed)
        off = 0.0 if clip_d <= dur + 1 else rnd.uniform(clip_d * 0.1, max(clip_d * 0.1, clip_d - dur - 0.5))
        a, b = (0.25, 0.75) if rnd.random() < 0.5 else (0.75, 0.25)
        vf = (f"scale=-2:{int(h * 1.08)}:flags=bicubic,"
              f"crop={w}:{h}:x='(iw-{w})*({a}+({b - a})*t/{max(dur, 0.1):.3f})':y='(ih-{h})/2',"
              f"fps={fps},eq=contrast=1.06:saturation=1.18,format=rgb24")
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-stream_loop", "-1", "-ss", f"{off:.2f}", "-i", path, "-t", f"{dur + 0.5:.2f}",
             "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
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
    """Foto con Ken Burns marcado (zoom + paneo)."""

    def __init__(self, path: str, w: int, h: int, seed: int):
        self.w, self.h = w, h
        img = Image.open(path).convert("RGB")
        s = max(w * 1.3 / img.width, h * 1.3 / img.height)
        self.img = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
        rnd = random.Random(seed)
        self.z0, self.z1 = (1.0, 1.18) if rnd.random() < 0.5 else (1.18, 1.0)
        self.dx = rnd.choice([-1, 1])

    def frame(self, p: float) -> np.ndarray:
        W, H = self.img.size
        z = self.z0 + (self.z1 - self.z0) * p
        cw, ch = W / z * (self.w / (self.w * 1.3)), H / z * (self.h / (self.h * 1.3))
        cw, ch = min(cw, W), min(ch, H)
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


def render_motion(scenes: list[MotionScene], out: str | Path, total: float, colors: dict,
                  w: int = 1080, h: int = 1920, fps: int = 30, logger=None) -> Path:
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
    grains = [rng.integers(-9, 10, (h // 2, w // 2, 1), dtype=np.int16).repeat(2, 0).repeat(2, 1) for _ in range(4)]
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
            frame = ((frame.astype(np.uint16) * mask) >> 8).astype(np.uint8)
            img = Image.fromarray(frame)

            if sticker is not None:
                st = max(0.0, ts - 0.12)
                sc_k = 0.0 if st <= 0 else min(1.0, _ease_out_back(min(st / 0.35, 1.0)))
                if sc_k > 0.02:
                    size = int(300 * sc_k)
                    ang = 8 * math.sin(ts * 2.4 + si)
                    spr = sticker.resize((size, size), Image.BILINEAR).rotate(ang, Image.BILINEAR, expand=True)
                    cx = int(w * sx + 10 * math.sin(ts * 1.7))
                    cy = int(h * 0.475 + 16 * math.sin(ts * 2.6 + 1))
                    img.paste(spr, (cx - spr.width // 2, cy - spr.height // 2), spr)

            # Cámara: golpe de zoom + sacudida al inicio, empuje lento después.
            punch = 0.0 if sc.transition == "cut" else 0.14 * math.exp(-ts * 9)
            z = 1.0 + 0.04 * p + punch
            shake = math.exp(-ts * 11)
            dx = 16 * math.sin(ts * 95) * shake
            dy = 10 * math.cos(ts * 80) * shake
            cw, ch = w / z, h / z
            x0 = (w - cw) / 2 + dx
            y0 = (h - ch) / 2 + dy
            x0, y0 = min(max(x0, 0), w - cw), min(max(y0, 0), h - ch)
            img = img.resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))

            # Transiciones en los primeros frames de cada escena.
            tr_n = 6
            if si > 0 and k < tr_n:
                q = (k + 1) / tr_n
                if sc.transition == "whip":
                    off = int(w * (1 - _ease_out_back(q)) * 0.9)
                    canvas = Image.fromarray(prev_frame)
                    canvas.paste(img, (off, 0))
                    img = canvas.resize((w // 14, h), Image.BILINEAR).resize((w, h), Image.BILINEAR) \
                        if q < 0.85 else canvas
                elif sc.transition == "flash":
                    a = 1 - q
                    arr = np.asarray(img).astype(np.float32)
                    img = Image.fromarray((arr + (255 - arr) * a * 0.9).astype(np.uint8))
                elif sc.transition == "zoom":
                    img = img.filter(ImageFilter.GaussianBlur(radius=12 * (1 - q)))

            arr = np.asarray(img).astype(np.int16)
            arr = np.clip(arr + grains[fidx % 4], 0, 255).astype(np.uint8)
            # Barra de progreso (abajo, discreta)
            bw = int(w * (f0 + k) / max(n_total - 1, 1))
            arr[h - 14:h, :bw] = acc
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
