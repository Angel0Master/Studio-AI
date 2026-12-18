"""Generador automático de Portadas / Miniaturas 9:16 de alto CTR (v13, $0):
- Analiza cuadros candidatos del MP4 (evitando transiciones, desenfoques o cuadros oscuros)
  y selecciona automáticamente el frame con mayor nitidez, contraste y saturación.
- Aplica acabado visual de miniatura (contraste/color pop, nitidez, viñeta y degradado
  superior/inferior en zona segura de YouTube Shorts, TikTok e Instagram Reels).
- Dibuja titular gigante de 2-4 palabras con borde negro grueso, sombra y palabra clave
  resaltada en amarillo viral (#FFE600).
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from ..viral_engine.packaging import POWER_WORDS, cover_text_from_hook


def _probe_duration(video_path: Path) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(video_path)],
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        return max(1.0, float(out))
    except Exception:  # noqa: BLE001
        return 15.0


def _frame_score(im: Image.Image) -> float:
    """Puntúa un frame por nitidez de bordes + saturación + contraste + luminosidad sana."""
    small = im.resize((270, 480), Image.BILINEAR).convert("RGB")
    arr = np.asarray(small, dtype=np.float32)
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    mean_l = float(luma.mean())
    if mean_l < 28.0 or mean_l > 235.0:
        return -1.0  # demasiado oscuro o quemado
    # Contraste (desviación estándar en el tercio central donde vive el sujeto)
    center = luma[110:370, 35:235]
    contrast = float(center.std())
    # Nitidez (energía de gradiente horizontal + vertical)
    gx = np.abs(np.diff(center, axis=1)).mean()
    gy = np.abs(np.diff(center, axis=0)).mean()
    sharpness = float(gx + gy)
    # Saturación (diferencia max-min RGB)
    sat = float((arr.max(axis=2) - arr.min(axis=2)).mean())
    # Penalizar levemente frames extremadamente planos
    return sharpness * 2.4 + contrast * 1.1 + sat * 0.75


def _pick_best_frame(video_path: Path, cortes: list[float] | None = None) -> Image.Image:
    dur = _probe_duration(video_path)
    times = [min(dur - 0.3, t) for t in (0.45, 1.1, 2.2, dur * 0.22, dur * 0.38, dur * 0.55, dur * 0.72) if t > 0.15]
    if cortes:
        for c in cortes[:8]:
            t_mid = float(c) + 0.65
            if 0.3 <= t_mid <= dur - 0.3:
                times.append(t_mid)
    # Deduplicar tiempos cercanos (<0.4s)
    uniq: list[float] = []
    for t in sorted(times):
        if not uniq or abs(t - uniq[-1]) >= 0.45:
            uniq.append(round(t, 2))
    uniq = uniq[:10]

    best_im, best_sc = None, -1e9
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(uniq):
            out_png = Path(tmp) / f"c_{i}.jpg"
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video_path),
                 "-frames:v", "1", "-q:v", "2", str(out_png)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if r.returncode != 0 or not out_png.exists():
                continue
            im = Image.open(out_png).convert("RGB")
            sc = _frame_score(im)
            # Ligero bono a frames de la primera mitad (coherencia con el gancho)
            if t <= dur * 0.55:
                sc *= 1.08
            if sc > best_sc:
                best_sc = sc
                best_im = im.copy()
    if best_im is None:
        best_im = Image.new("RGB", (1080, 1920), (18, 22, 38))
    return best_im


def _load_font(font_path: Path | str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if font_path:
        candidates.append(Path(font_path))
    candidates += [
        Path(r"C:\Windows\Fonts\impact.ttf"),
        Path(r"C:\Windows\Fonts\ariblk.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
    ]
    for p in candidates:
        if p and Path(p).exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:  # noqa: BLE001
                continue
    return ImageFont.load_default()


def _split_two_lines(text: str) -> list[str]:
    words = text.strip().split()
    if len(words) <= 2 or len(text) <= 13:
        return [text.strip()]
    mid = (len(words) + 1) // 2
    return [" ".join(words[:mid]), " ".join(words[mid:])]


def _pick_highlight_word(words: list[str]) -> int:
    for i, w in enumerate(words):
        clean = "".join(ch for ch in w.upper() if ch.isalnum())
        if clean in POWER_WORDS or any(ch.isdigit() for ch in clean):
            return i
    return len(words) - 1  # última palabra suele llevar el remate


def generate_cover(video_path: str | Path, out_path: str | Path, title_text: str = "",
                   font_path: str | Path | None = None, cortes: list[float] | None = None,
                   w: int = 1080, h: int = 1920) -> Path:
    """Genera una portada vertical 1080x1920 de alto CTR (JPG 95%) lista para Shorts/Reels/TikTok."""
    vpath, opath = Path(video_path), Path(out_path)
    opath.parent.mkdir(parents=True, exist_ok=True)

    im = _pick_best_frame(vpath, cortes=cortes)
    if im.size != (w, h):
        s = max(w / im.width, h / im.height)
        im = im.resize((int(round(im.width * s)), int(round(im.height * s))), Image.LANCZOS)
        x0, y0 = (im.width - w) // 2, (im.height - h) // 2
        im = im.crop((x0, y0, x0 + w, y0 + h))

    # Acabado visual de miniatura: más viveza, contraste limpio y nitidez
    im = ImageEnhance.Color(im).enhance(1.18)
    im = ImageEnhance.Contrast(im).enhance(1.10)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.8, percent=125, threshold=3))

    # Degradado superior (para legibilidad total del titular) + viñeta sutil inferior
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ov_arr = np.zeros((h, w, 4), dtype=np.uint8)
    top_h = int(h * 0.38)
    grad_top = np.linspace(210, 0, top_h, dtype=np.float32)[:, None]
    ov_arr[:top_h, :, 0] = 10
    ov_arr[:top_h, :, 1] = 14
    ov_arr[:top_h, :, 2] = 28
    ov_arr[:top_h, :, 3] = grad_top.astype(np.uint8)
    bot_h = int(h * 0.22)
    grad_bot = np.linspace(0, 150, bot_h, dtype=np.float32)[:, None]
    ov_arr[h - bot_h:, :, 0] = 10
    ov_arr[h - bot_h:, :, 1] = 14
    ov_arr[h - bot_h:, :, 2] = 28
    ov_arr[h - bot_h:, :, 3] = grad_bot.astype(np.uint8)
    ov = Image.fromarray(ov_arr, mode="RGBA")
    im = Image.alpha_composite(im.convert("RGBA"), ov)

    # Titular gigante en zona segura superior (y = 14%..30%, libre de iconos de Shorts/Reels/TikTok)
    label = (title_text or cover_text_from_hook(vpath.stem)).strip().upper()
    lines = _split_two_lines(label)
    all_words = label.split()
    hi_global = _pick_highlight_word(all_words)

    # Ajustar tamaño de fuente para que quepa holgado en el 86% del ancho
    font_size = 132 if len(lines) == 1 else 118
    font = _load_font(font_path, font_size)
    dr_tmp = ImageDraw.Draw(im)
    while font_size > 64:
        max_w = max(dr_tmp.textbbox((0, 0), ln, font=font, stroke_width=10)[2] for ln in lines)
        if max_w <= int(w * 0.86):
            break
        font_size -= 6
        font = _load_font(font_path, font_size)

    # Capa de sombra suave detrás del texto
    txt_shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr_sh = ImageDraw.Draw(txt_shadow)
    txt_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(txt_layer)

    line_h = int(font_size * 1.16)
    y_start = int(h * 0.145) if len(lines) == 2 else int(h * 0.175)
    word_idx = 0
    for li, ln in enumerate(lines):
        y = y_start + li * line_h
        words_ln = ln.split()
        # Medir cada palabra + espacio para colorear la palabra clave
        space_w = dr.textbbox((0, 0), " ", font=font)[2]
        widths = [dr.textbbox((0, 0), wd, font=font, stroke_width=10)[2] for wd in words_ln]
        total_w = sum(widths) + space_w * max(0, len(words_ln) - 1)
        x = (w - total_w) // 2
        for wi, wd in enumerate(words_ln):
            is_hi = (word_idx == hi_global)
            fill = (255, 230, 0, 255) if is_hi else (255, 255, 255, 255)
            dr_sh.text((x + 6, y + 10), wd, font=font, fill=(0, 0, 0, 220), stroke_width=14, stroke_fill=(0, 0, 0, 220))
            dr.text((x, y), wd, font=font, fill=fill, stroke_width=11, stroke_fill=(12, 14, 24, 255))
            x += widths[wi] + space_w
            word_idx += 1

    txt_shadow = txt_shadow.filter(ImageFilter.GaussianBlur(8))
    im = Image.alpha_composite(im, txt_shadow)
    im = Image.alpha_composite(im, txt_layer).convert("RGB")
    im.save(opath, format="JPEG", quality=95, optimize=True)
    return opath
