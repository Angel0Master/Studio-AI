"""Formato CLIPS: recortes de campañas de clipping AUTORIZADAS (config/campañas.yaml).

1. Valida que el enlace esté en una campaña activa y vigente (si no, lo rechaza).
2. Descarga con yt-dlp.
3. Transcribe con faster-whisper (tiempos por palabra).
4. Detecta los mejores momentos (energía de voz, densidad, palabras fuertes, frases completas;
   con `claude -p` si está disponible).
5. Recorta a vertical siguiendo la cara (OpenCV) con movimiento suave.
6. Subtítulos con palabra activa + gancho en pantalla desde el frame 1.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path

import numpy as np

from studio_core.assets import log_asset
from studio_core.config import Project, load_yaml
from studio_core.montage.render import compose, probe_duration
from studio_core.subtitles.align import words_from_audio
from studio_core.subtitles.brand_layers import add_brand_layers, brand_builder

STRONG = {"never", "always", "crazy", "insane", "secret", "nobody", "everyone", "million", "billion", "worst",
          "best", "biggest", "mistake", "truth", "actually", "literally", "why", "how", "stop", "money", "free"}


class NotAuthorized(Exception):
    pass


# ------------------------------------------------------------------ campañas
def find_campaign(project: Project, url: str) -> dict:
    data = load_yaml(project.config_dir / "campañas.yaml")
    norm = url.strip().rstrip("/")
    for c in data.get("campañas", []):
        fuentes = [f.strip().rstrip("/") for f in c.get("fuentes", [])]
        if norm in fuentes:
            if not c.get("activa"):
                raise NotAuthorized(f"La campaña '{c['nombre']}' no está activa.")
            lim = c.get("fecha_limite")
            if lim and date.fromisoformat(str(lim)) < date.today():
                raise NotAuthorized(f"La campaña '{c['nombre']}' venció el {lim}.")
            return c
    raise NotAuthorized("Este enlace NO está en ninguna campaña autorizada de config/campañas.yaml. "
                        "Por legalidad no se recorta.")


def active_campaigns(project: Project) -> list[dict]:
    data = load_yaml(project.config_dir / "campañas.yaml")
    out = []
    for c in data.get("campañas", []):
        lim = c.get("fecha_limite")
        if c.get("activa") and (not lim or date.fromisoformat(str(lim)) >= date.today()):
            out.append(c)
    return out


# ------------------------------------------------------------------ descarga
def download(url: str, dest_dir: Path) -> Path:
    if url.startswith("file://"):
        return Path(url[7:])
    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)
    opts = {"format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b", "merge_output_format": "mp4",
            "outtmpl": str(dest_dir / "%(id)s.%(ext)s"), "quiet": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        return Path(y.prepare_filename(info)).with_suffix(".mp4")


# ------------------------------------------------------------------ mejores momentos
def _rms_curve(video: Path, sr: int = 16000) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32)
    hop = sr // 10
    n = len(a) // hop
    return np.sqrt((a[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-9)  # una muestra cada 0.1 s


def find_moments(words, rms: np.ndarray, n: int = 3, min_len: float = 18, max_len: float = 45) -> list[tuple[float, float, float]]:
    """Ventanas candidatas que empiezan y terminan en frase completa, puntuadas por energía,
    densidad de palabras y palabras fuertes. Devuelve [(inicio, fin, puntaje)] sin solaparse."""
    if not words:
        return []
    starts = [0] + [i + 1 for i, w in enumerate(words[:-1]) if w.text.rstrip().endswith((".", "?", "!"))]
    ends = [i for i, w in enumerate(words) if w.text.rstrip().endswith((".", "?", "!"))] or [len(words) - 1]
    cands = []
    for si in starts:
        for ei in ends:
            if ei <= si:
                continue
            t0, t1 = words[si].start, words[ei].end
            d = t1 - t0
            if d < min_len:
                continue
            if d > max_len:
                break
            seg = words[si:ei + 1]
            dens = len(seg) / d
            strong = sum(re.sub(r"[^a-z]", "", w.text.lower()) in STRONG for w in seg)
            q = sum(w.text.rstrip().endswith("?") for w in seg)
            e = rms[int(t0 * 10):int(t1 * 10)]
            energy = float(e.mean() / (rms.mean() + 1e-9)) if len(e) else 1.0
            first_strong = sum(re.sub(r"[^a-z]", "", w.text.lower()) in STRONG for w in seg[:12])
            score = energy * 2 + dens * 0.6 + strong * 0.5 + q * 0.4 + first_strong * 0.8
            cands.append((t0, t1, score))
    cands.sort(key=lambda c: -c[2])
    chosen = []
    for c in cands:
        if all(c[1] <= o[0] or c[0] >= o[1] for o in chosen):
            chosen.append(c)
        if len(chosen) >= n:
            break
    return sorted(chosen)


# ------------------------------------------------------------------ recorte vertical con cara
def face_track(video: Path, t0: float, t1: float, fps: int = 30) -> tuple[list[float], int, int]:
    """Centro x (0-1) de la cara principal por frame, suavizado."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    xs, times = [], np.arange(t0, t1, 0.5)
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        x = None
        if ok:
            small = cv2.resize(fr, (W // 2, H // 2))
            faces = det.detectMultiScale(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 1.1, 5, minSize=(40, 40))
            if len(faces):
                fx, fy, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                x = (fx + fw / 2) * 2 / W
        xs.append(x)
    cap.release()
    last = 0.5
    filled = []
    for x in xs:  # sin cara: mantener la última posición
        last = x if x is not None else last
        filled.append(last)
    n = max(1, int((t1 - t0) * fps))
    per_frame = np.interp(np.linspace(t0, t1, n), times, filled) if len(times) > 1 else np.full(n, 0.5)
    k = max(1, int(fps * 0.8))  # suavizado ~0.8 s para que la cámara no tiemble
    sm = np.convolve(np.pad(per_frame, (k, k), mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    return list(sm), W, H


def vertical_crop(video: Path, t0: float, t1: float, out: Path, fps: int = 30) -> Path:
    xs, W, H = face_track(video, t0, t1, fps)
    ow, oh = 1080, 1920
    cw = int(H * 9 / 16) // 2 * 2
    cw = min(cw, W)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", str(video), "-t", f"{t1 - t0:.3f}",
                            "-vf", f"fps={fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{cw}x{H}",
                            "-r", str(fps), "-i", "-", "-vf", f"scale={ow}:{oh}:flags=lanczos", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    i = 0
    fsz = W * H * 3
    while True:
        raw = dec.stdout.read(fsz)
        if len(raw) < fsz:
            break
        fr = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
        cx = xs[min(i, len(xs) - 1)] * W
        x0 = int(min(max(cx - cw / 2, 0), W - cw))
        enc.stdin.write(np.ascontiguousarray(fr[:, x0:x0 + cw]).tobytes())
        i += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    return out


# ------------------------------------------------------------------ producción
def make_hook(words, t0: float) -> str:
    seg = [w.text for w in words if t0 <= w.start < t0 + 6]
    txt = " ".join(seg)
    first = re.split(r"(?<=[.?!])\s", txt)[0]
    hook = " ".join(first.split()[:8])
    return hook.rstrip(".,") + ("..." if len(first.split()) > 8 else "")


def produce_clips(project: Project, url: str, logger=None) -> list[dict]:
    say = logger.info if logger else print
    camp = find_campaign(project, url)  # lanza NotAuthorized si no está permitido
    say(f"Campaña: {camp['nombre']} (${camp.get('tarifa_por_1000_vistas', '?')}/1000 vistas)")
    work = project.output_dir / f"clips_{camp['id']}"
    src = download(url, project.root / "assets" / "campañas" / camp["id"])
    log_asset(project.assets_log, src, "video_campaña", camp.get("plataforma_origen", "campaña"),
              f"Autorizado por campaña {camp['id']}", url=url, usado_en=camp["id"])
    say("Transcribiendo…")
    words = words_from_audio(src, model="base.en")
    rms = _rms_curve(src)
    moments = find_moments(words, rms, n=int(camp.get("clips_por_video", 3)))
    metas = []
    b = project.brand
    for k, (t0, t1, sc) in enumerate(moments):
        cid = f"clips_{camp['id']}_{datetime.now():%Y%m%d}_{k + 1}"
        out_dir = project.output_dir / cid
        tmp = out_dir / "_tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        say(f"Clip {k + 1}: {t0:.1f}-{t1:.1f}s (puntaje {sc:.1f}) — recorte vertical siguiendo la cara")
        vid = vertical_crop(src, t0, t1, tmp / "vertical.mp4", b["video"]["fps"])
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t0:.3f}", "-i", str(src), "-t", f"{t1 - t0:.3f}",
                        "-vn", "-ac", "2", "-ar", "48000", str(tmp / "audio.wav")], check=True)
        seg_words = [type(w)(w.text, w.start - t0, w.end - t0) for w in words if t0 <= w.start < t1]
        builder, cfg = brand_builder(project, "bold_pop")
        builder.add_karaoke(seg_words, "Sub", cfg, cfg["_activo"])
        hook = make_hook(words, t0)
        add_brand_layers(builder, project, t1 - t0, hook, min(3.0, t1 - t0))
        ass = builder.write(tmp / "subs.ass")
        final = compose(vid, tmp / "audio.wav", ass, project.fonts_dir, out_dir / f"{cid}.mp4", t1 - t0,
                        b["video"]["fps"])
        tags = list(dict.fromkeys(camp.get("hashtags_obligatorios", []) + ["#shorts", "#clips"]))
        mention = camp.get("mencion", "")
        meta = {
            "id": cid, "formato": "clips", "archivo": str(final), "duracion": round(t1 - t0, 2),
            "campaña": camp["id"], "tarifa_por_1000": camp.get("tarifa_por_1000_vistas"), "fuente": url,
            "segmento": [round(t0, 2), round(t1, 2)], "gancho": hook, "gancho_tipo": "accion",
            "plantilla": "bold_pop", "reglas": camp.get("reglas", []),
            "plataformas": {
                "youtube": {"titulo": f"{hook} {mention}"[:100],
                            "descripcion": f"Clip from {mention}. {' '.join(tags)}", "contenido_sintetico": False},
                "tiktok": {"caption": f"{hook} {mention} {' '.join(tags)}"},
                "instagram": {"caption": f"{hook}\n{mention}\n{' '.join(tags)}"},
                "comentario_fijado": "", "hashtags": tags,
            },
        }
        (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        metas.append(meta)
    return metas


__all__ = ["produce_clips", "find_campaign", "active_campaigns", "NotAuthorized", "probe_duration"]
