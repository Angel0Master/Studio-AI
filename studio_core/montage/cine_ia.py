"""Motor visual `cine_ia` (v7): cine vertical 9:16 con ilustraciones/fotogramas IA de alta
calidad (estilo @RicksClips3000 + cortes anatómicos rayos X + recetas hiperrealistas),
coreografía de cámara 2.5D, transiciones whip-pan/flash y efectos animados sincronizados
a la palabra exacta narrada (`en`).

Ventajas frente al 3D procedural:
- Personajes ultra-expresivos con rostro, gestos, rayos X anatómicos exactos (lengua, hielo,
  vasos sanguíneos, nervios) y comida hiperrealista cortándose y cocinándose en tiempo real.
- Renderizado 20x más rápido (~20-30 s en 1080x1920 @ 30 fps) que Blender.
"""
from __future__ import annotations

import math
import random
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Biblias de estilo reutilizables para mantener 100% consistencia entre tomas
STYLE_BIBLES = {
    "ricks_toon": (
        "Vertical 9:16 stylized 2D cartoon animation frame inspired by viral explainer shorts "
        "(Ricks Clips style): crisp bold black ink outlines, cel-shaded vibrant colors, expressive "
        "oval-headed cartoon characters with big emotive eyes, eyebrows, dynamic mouths and thin "
        "expressive limbs, rich painterly soft-focus cinematic background with strong directional "
        "lighting, rim light and long shadows, NO text, NO letters, NO watermarks."
    ),
    "anat_xray": (
        "Vertical 9:16 stylized 2D/3D-lit anatomical cutaway illustration matching a cartoon "
        "character's profile head: translucent glowing cyan X-ray overlay revealing internal anatomy "
        "in vivid detail, dramatic studio rim lighting, clean high-contrast educational viral short "
        "aesthetic, NO text, NO labels, NO watermarks."
    ),
    "food_cinema": (
        "Vertical 9:16 hyper-realistic 8K commercial food cinematography, Sony FX6 macro lens, "
        "shallow depth of field f/2.0, rich warm golden lighting, crisp appetizing textures, "
        "dynamic mid-action motion, steam and glossy highlights, studio dark-wood kitchen "
        "background, NO text, NO letters, NO watermarks."
    ),
}

# Palabra narrada -> SFX automático extra
KEY_SFX_IA = [
    (r"^(boom|explod\w*|slam\w*|crash\w*|smash\w*|hit\w*)$", "slam"),
    (r"^(chop\w*|slic\w*|cut|cuts|dice\w*|mince\w*)$", "chop"),
    (r"^(sizzl\w*|fry|fried|fries|sear\w*|crisp\w*|melt\w*|cook\w*|toast\w*)$", "sizzle"),
    (r"^(spark\w*|shock\w*|zap\w*|nerve\w*|shoot\w*|bolt)$", "zap"),
    (r"^(scan\w*|xray|inside|brain|vessels?)$", "scan"),
    (r"^(splash\w*|pour\w*|gulp\w*|drink\w*|drizzle\w*)$", "splash"),
    (r"^(freez\w*|ice|icy|cold|frost\w*)$", "sparkle"),
    (r"^(wait|actually|wrong|crazy|trick)$", "rewind"),
    (r"^(pop|done|ready|perfect|fast|stop)$", "ding"),
]


@dataclass
class CineShot:
    start: float
    end: float
    image: Path | None = None
    video: Path | None = None       # clip MP4 animado real (Omni 1.2 Flash / Blender / Stock real)
    motion: str = "zoom_in"         # zoom_in | zoom_out | pan_left | pan_right | push_fast | dramatic_in
    transition: str = "whip"        # cut | whip | flash | zoom_cut
    fx: str = ""                    # xray_scan | sparks | frost | steam | sizzle | chop | glow | shake
    fx_at: float = 0.25             # segundos relativos desde el inicio de la toma
    seed: int = 7
    speed: float = 1.0              # velocidad de reproducción del clip real (ej. 1.35 en recetas)
    offset: float = 0.0             # segundo inicial del clip real para entrar directo en la acción


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _match_word(words, phrase: str | None, t0: float, t1: float) -> float | None:
    if not phrase:
        return None
    tok = _norm(str(phrase).split()[0])
    if not tok:
        return None
    for w in words:
        if t0 - 0.08 <= w.start <= t1 + 0.08:
            wn = _norm(w.text)
            if wn == tok or (len(tok) > 3 and wn.startswith(tok[:max(4, len(tok) - 2)])):
                return float(w.start)
    return None


def plan_cine_shots(lines: list[dict], words, spans, starts, ends, total: float,
                    resolve_image_fn, resolve_video_fn=None) -> tuple[list[CineShot], list[tuple[str, float, float]], list[float]]:
    """Convierte las líneas del guion `cine_ia` en tomas híbridas (video IA real + fotogramas 2.5D)."""
    shots: list[CineShot] = []
    sfx: list[tuple[str, float, float]] = []
    motions = ["push_fast", "zoom_in", "pan_right", "dramatic_in", "zoom_out", "pan_left"]
    transitions = ["whip", "flash", "whip", "zoom_cut"]
    idx = 0

    for i, (ln, s, e) in enumerate(zip(lines, starts, ends)):
        tomas = ln.get("escenas_ia") or [{"imagen": ln.get("imagen"), "video": ln.get("video"),
                                          "prompt": ln.get("imagen_ia"), "fx": ln.get("fx", ""),
                                          "en": ln.get("en"), "camara": ln.get("camara")}]
        s0, s1 = spans[i]
        n = len(tomas)
        for k, tk in enumerate(tomas):
            t0 = s + (e - s) * k / n
            t1 = s + (e - s) * (k + 1) / n
            vid_path = resolve_video_fn(tk, i, k, t1 - t0) if resolve_video_fn else None
            img_path = resolve_image_fn(tk, i, k) if vid_path is None else None
            if vid_path is None and img_path is None:
                continue
            anchor = _match_word(words, tk.get("en"), t0, t1)
            fx_at = max(0.05, min((t1 - t0) - 0.1, (anchor - t0) if anchor is not None else (t1 - t0) * 0.28))
            fx = str(tk.get("fx") or "").lower()
            mot = str(tk.get("camara") or motions[idx % len(motions)])
            tr = "cut" if idx == 0 else str(tk.get("transicion") or transitions[idx % len(transitions)])
            shots.append(CineShot(
                t0, t1, Path(img_path) if img_path else None,
                Path(vid_path) if vid_path else None, mot, tr, fx, fx_at,
                seed=100 + idx * 13,
                speed=float(tk.get("velocidad") or 1.0),
                offset=float(tk.get("desde") or 0.0),
            ))

            # SFX sincronizado con transición y efecto visual
            if tr == "whip":
                sfx.append(("whoosh", max(0.0, t0 - 0.10), -6))
            elif tr == "flash":
                sfx.append(("impact", max(0.0, t0 - 0.02), -5))

            abs_fx = t0 + fx_at
            if fx == "xray_scan":
                sfx.append(("scan", max(0.0, abs_fx - 0.15), -4))
            elif fx == "sparks":
                sfx.append(("zap", abs_fx, -2))
            elif fx == "frost":
                sfx.append(("sparkle", abs_fx, -4))
            elif fx == "chop":
                sfx.append(("chop", abs_fx, -1))
            elif fx == "sizzle":
                sfx.append(("sizzle", max(0.0, t0 + 0.05), -4))
            elif fx == "steam":
                sfx.append(("bubble", abs_fx, -7))
            elif fx == "glow":
                sfx.append(("ding", abs_fx, -5))
            elif fx == "shake":
                sfx.append(("slam", abs_fx, -2))
            idx += 1

    # SFX por palabras clave narradas
    for w in words:
        tok = _norm(w.text)
        for pat, name in KEY_SFX_IA:
            if re.match(pat, tok):
                if not any(n == name and abs(t - w.start) < 0.7 for n, t, _ in sfx):
                    sfx.append((name, float(w.start), -5 if name != "slam" else -2))
                break

    if shots:
        shots[-1].end = total
    return shots, sfx, [sc.start for sc in shots]


# ------------------------------------------------------------------ render cuadro a cuadro 2.5D + FX


def _prepare_canvas(path: Path, w: int, h: int, pad: float = 1.24) -> Image.Image:
    im = Image.open(path).convert("RGB")
    tw, th = int(round(w * pad)), int(round(h * pad))
    s = max(tw / im.width, th / im.height)
    im = im.resize((int(round(im.width * s)), int(round(im.height * s))), Image.LANCZOS)
    x0 = max(0, (im.width - tw) // 2)
    y0 = max(0, (im.height - th) // 2)
    return im.crop((x0, y0, x0 + tw, y0 + th))


def _e_out(x: float) -> float:
    x = 0.0 if x < 0 else 1.0 if x > 1 else x
    return 1.0 - (1.0 - x) ** 3


def _apply_fx(frame: np.ndarray, fx: str, lt: float, fx_at: float, dur: float, seed: int) -> np.ndarray:
    """Aplica efectos visuales dinámicos en tiempo real sobre el frame RGB uint8."""
    if not fx:
        return frame
    h, w, _ = frame.shape
    dt = lt - fx_at
    out = frame

    if fx == "xray_scan":
        # Banda láser cian escaneando verticalmente + brillo sutil en la línea
        k = (lt / max(0.4, dur)) % 1.0
        cy = int(h * (0.18 + 0.64 * (0.5 - 0.5 * math.cos(k * 2 * math.pi))))
        band = max(18, h // 45)
        y0, y1 = max(0, cy - band), min(h, cy + band)
        yy = np.abs(np.arange(y0, y1) - cy).astype(np.float32) / band
        glow = np.exp(-yy * yy * 4.5)[:, None, None]
        patch = out[y0:y1].astype(np.float32)
        cyan = np.array([20.0, 245.0, 235.0], dtype=np.float32)
        patch = np.clip(patch * (1.0 - glow * 0.35) + cyan * (glow * 0.85), 0, 255)
        out = out.copy()
        out[y0:y1] = patch.astype(np.uint8)
        # Línea central brillante
        if 1 <= cy < h - 1:
            out[cy - 2:cy + 2] = np.clip(out[cy - 2:cy + 2].astype(np.float32) + 150, 0, 255).astype(np.uint8)

    elif fx == "chop" and -0.02 <= dt <= 0.28:
        # Destello diagonal de corte de cuchillo + brillo blanco breve
        im = Image.fromarray(out)
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(ov)
        k = _e_out(max(0.0, dt) / 0.14)
        alpha = int(245 * max(0.0, 1.0 - max(0.0, dt - 0.05) / 0.22))
        x_end = int(w * (0.1 + 0.82 * k))
        y_end = int(h * (0.28 + 0.42 * k))
        dr.line([(int(w * 0.12), int(h * 0.28)), (x_end, y_end)], fill=(255, 255, 255, alpha), width=18)
        dr.line([(int(w * 0.12), int(h * 0.28)), (x_end, y_end)], fill=(255, 230, 120, alpha // 2), width=38)
        im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
        out = np.asarray(im)

    elif fx in ("sparks", "frost", "sizzle", "steam", "glow"):
        im = Image.fromarray(out).convert("RGBA")
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(ov)
        rng = random.Random(seed)

        if fx == "sparks" and dt >= -0.05:
            fade = max(0.0, 1.0 - max(0.0, dt) / 0.75)
            if fade > 0.02:
                cx, cy = w // 2, int(h * 0.46)
                for _ in range(22):
                    ang = rng.uniform(0, 6.28)
                    spd = rng.uniform(220, 760)
                    r = max(0.0, dt + 0.05) * spd
                    px, py = int(cx + math.cos(ang) * r), int(cy + math.sin(ang) * r)
                    col = (255, 230, 70, int(240 * fade)) if rng.random() > 0.35 else (90, 225, 255, int(230 * fade))
                    sz = rng.randint(5, 13)
                    dr.ellipse([px - sz, py - sz, px + sz, py + sz], fill=col)

        elif fx == "frost":
            for k in range(24):
                x0 = rng.uniform(0.08, 0.92) * w
                y0 = rng.uniform(0.12, 0.85) * h
                px = int((x0 + 28 * math.sin(lt * 2.2 + k)) % w)
                py = int((y0 + lt * rng.uniform(60, 140)) % h)
                sz = rng.randint(4, 11)
                a = int(165 * (0.5 + 0.5 * math.sin(lt * 4 + k)))
                dr.ellipse([px - sz, py - sz, px + sz, py + sz], fill=(186, 230, 253, a))

        elif fx == "sizzle":
            for k in range(18):
                phase = (lt * 2.6 + rng.uniform(0, 3.0)) % 1.0
                px = int(w * rng.uniform(0.18, 0.82))
                py = int(h * rng.uniform(0.38, 0.72) - phase * 110)
                sz = int(rng.randint(4, 10) * (1.0 - phase * 0.6))
                a = int(210 * math.sin(math.pi * phase))
                dr.ellipse([px - sz, py - sz, px + sz, py + sz], fill=(255, 215, 95, a))

        elif fx == "steam":
            for k in range(12):
                phase = (lt * 0.65 + k / 12.0) % 1.0
                px = int(w * (0.26 + 0.48 * ((k * 37) % 10) / 9.0) + 32 * math.sin(lt * 2.0 + k))
                py = int(h * (0.68 - 0.46 * phase))
                sz = int(42 + 65 * phase)
                a = int(58 * math.sin(math.pi * phase))
                dr.ellipse([px - sz, py - sz, px + sz, py + sz], fill=(255, 255, 255, a))
            ov = ov.filter(ImageFilter.GaussianBlur(14))

        elif fx == "glow" and dt >= 0:
            fade = math.sin(math.pi * min(1.0, dt / 0.65))
            if fade > 0.02:
                cx, cy = w // 2, int(h * 0.44)
                for r, a in ((280, int(45 * fade)), (170, int(75 * fade))):
                    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 232, 120, a))
                ov = ov.filter(ImageFilter.GaussianBlur(24))

        out = np.asarray(Image.alpha_composite(im, ov).convert("RGB"))
    return out


class _ClipReader:
    """Lee cuadros RGB 1080x1920 @ fps de un clip MP4 animado real con velocidad y offset opcionales."""

    def __init__(self, path: Path, w: int, h: int, fps: int, speed: float = 1.0, offset: float = 0.0):
        self.w, self.h = w, h
        spd = max(0.5, min(3.0, float(speed or 1.0)))
        pts = f"setpts=PTS/{spd:.3f}," if abs(spd - 1.0) > 0.02 else ""
        vf = f"{pts}fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=rgb24"
        cmd = ["ffmpeg", "-v", "error", "-stream_loop", "-1"]
        if offset and offset > 0.05:
            cmd += ["-ss", f"{float(offset):.2f}"]
        cmd += ["-i", str(path), "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.last = np.zeros((h, w, 3), np.uint8)

    def next_frame(self) -> np.ndarray:
        raw = self.p.stdout.read(self.w * self.h * 3)
        if len(raw) == self.w * self.h * 3:
            self.last = np.frombuffer(raw, np.uint8).reshape(self.h, self.w, 3)
        return self.last

    def close(self):
        try:
            self.p.kill()
        except Exception:  # noqa: BLE001
            pass


def render_cine_ia(shots: list[CineShot], total: float, out: Path, w: int = 1080, h: int = 1920,
                   fps: int = 30, punches: list[float] | None = None, logger=None) -> Path:
    """Renderiza video híbrido 1080x1920 @ 30fps mezclando clips de video IA reales y tomas 2.5D."""
    say = logger.info if logger else print
    punches = list(punches or [])
    n_vid = sum(1 for sc in shots if sc.video is not None)
    say(f"Cine IA híbrido: {len(shots)} tomas ({n_vid} video animado real + {len(shots) - n_vid} 2.5D) en {w}x{h} @ {fps}fps…")
    canvases = [(_prepare_canvas(sc.image, w, h, pad=1.24) if sc.image and not sc.video else None) for sc in shots]
    readers: dict[int, _ClipReader] = {}

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
         "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
         "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE,
    )
    nf = int(round(total * fps))
    si = 0

    try:
        for f in range(nf):
            t = f / fps
            while si + 1 < len(shots) and t >= shots[si].end:
                if si in readers:
                    readers.pop(si).close()
                si += 1
            sc = shots[si]
            dur = max(0.15, sc.end - sc.start)
            lt = max(0.0, t - sc.start)
            p = min(1.0, lt / dur)

            if sc.video is not None:
                if si not in readers:
                    readers[si] = _ClipReader(sc.video, w, h, fps, speed=sc.speed, offset=sc.offset)
                arr = readers[si].next_frame()
                # Golpe de zoom sutil en palabras clave o sacudida en impacto
                z_punch = 1.0
                for tp in punches:
                    if tp - 0.04 <= t <= tp + 0.32:
                        z_punch = max(z_punch, 1.0 + 0.045 * math.sin(math.pi * max(0.0, min(1.0, (t - tp + 0.04) / 0.36))))
                if z_punch > 1.005:
                    im_v = Image.fromarray(arr)
                    cw, ch = w / z_punch, h / z_punch
                    arr = np.asarray(im_v.resize((w, h), Image.BILINEAR,
                                                 box=((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)))
            else:
                im = canvases[si]
                W, H = im.size
                z0, z1, px0, px1, py0, py1 = 1.02, 1.15, 0.0, 0.0, 0.0, 0.0
                if sc.motion == "zoom_in":
                    z0, z1 = 1.02, 1.16
                elif sc.motion == "zoom_out":
                    z0, z1 = 1.18, 1.03
                elif sc.motion == "push_fast":
                    z0, z1 = 1.02, 1.19
                    p = _e_out(p)
                elif sc.motion == "dramatic_in":
                    z0, z1 = 1.03, 1.22
                elif sc.motion == "pan_right":
                    z0, z1, px0, px1 = 1.12, 1.15, -0.45, 0.45
                elif sc.motion == "pan_left":
                    z0, z1, px0, px1 = 1.12, 1.15, 0.45, -0.45

                z = z0 + (z1 - z0) * p
                for tp in punches:
                    if tp - 0.04 <= t <= tp + 0.34:
                        z *= 1.0 + 0.055 * math.sin(math.pi * max(0.0, min(1.0, (t - tp + 0.04) / 0.38)))

                shx = shy = 0.0
                if sc.fx in ("chop", "sparks", "shake") and sc.fx_at <= lt <= sc.fx_at + 0.32:
                    amp = 22.0 * math.exp(-(lt - sc.fx_at) * 9.0)
                    shx = amp * math.sin(lt * 75.0)
                    shy = amp * math.cos(lt * 63.0)

                hhx = 5.5 * math.sin(t * 1.9 + sc.seed)
                hhy = 4.5 * math.cos(t * 2.3 + sc.seed)

                whip_off = 0.0
                if sc.transition == "whip" and lt < 0.14:
                    sgn = 1.0 if si % 2 == 0 else -1.0
                    whip_off = sgn * (1.0 - _e_out(lt / 0.14)) * (W - w) * 0.42

                cw = min(W - 2, max(w * 0.5, W / z))
                ch = min(H - 2, max(h * 0.5, H / z))
                cx = W * 0.5 + (px0 + (px1 - px0) * p) * (W - cw) * 0.45 + shx + hhx + whip_off
                cy = H * 0.5 + (py0 + (py1 - py0) * p) * (H - ch) * 0.45 + shy + hhy
                cx = max(cw * 0.5, min(W - cw * 0.5, cx))
                cy = max(ch * 0.5, min(H - ch * 0.5, cy))

                crop = im.resize((w, h), Image.BILINEAR, box=(cx - cw * 0.5, cy - ch * 0.5, cx + cw * 0.5, cy + ch * 0.5))
                arr = np.asarray(crop)

            # En video real omitimos overlays PIL dibujados (puntitos/rayas) que lucen artificiales;
            # los SFX reales y los golpes de cámara se mantienen íntegros.
            if not (sc.video is not None and sc.fx in ("sizzle", "steam", "chop", "frost")):
                arr = _apply_fx(arr, sc.fx, lt, sc.fx_at, dur, sc.seed)

            if sc.transition == "flash" and lt < 0.12:
                k_fl = (1.0 - lt / 0.12) ** 2 * 0.65
                arr = np.clip(arr.astype(np.float32) * (1.0 - k_fl) + 255.0 * k_fl, 0, 255).astype(np.uint8)

            proc.stdin.write(arr.tobytes())
    finally:
        for r in readers.values():
            r.close()

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg falló al renderizar cine_ia")
    return out


def fx_sobre_video(src: Path, out: Path, ventanas: list[tuple[float, float, str, float, int]],
                   w: int = 1080, h: int = 1920, fps: int = 30) -> Path:
    """Mezcla 3D + cine IA: pinta los efectos vivos (escarcha, chispas, escaneo, brillo, vapor…)
    sobre un video ya animado. ventanas = [(t0, t1, fx, fx_at relativo a t0, semilla)]."""
    if not ventanas:
        return src
    rd = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{w}x{h}", "-"], stdout=subprocess.PIPE)
    wr = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                           "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                           "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    n, f = w * h * 3, 0
    while True:
        buf = rd.stdout.read(n)
        if len(buf) < n:
            break
        t = f / fps
        arr = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        for t0, t1, fx, fx_at, seed in ventanas:
            if t0 <= t < t1:
                arr = _apply_fx(arr, fx, t - t0, fx_at, t1 - t0, seed)
        wr.stdin.write(np.ascontiguousarray(arr).tobytes())
        f += 1
    wr.stdin.close()
    if rd.wait() != 0 or wr.wait() != 0 or f == 0:
        raise RuntimeError("ffmpeg falló al pintar los efectos sobre el 3D")
    return out
