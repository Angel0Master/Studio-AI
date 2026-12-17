"""Generación de clips de video IA animados (9:16) usando Gemini Omni 1.2 Flash
(`gemini-omni-1.2-flash`) vía SDK oficial `google-genai` (Interactions API + Files API).

Soporta:
- `first_frame`: anima un fotograma inicial en un clip de video fluido (3-15 s).
- `first_frame` + `last_frame`: transición animada suave entre dos fotogramas (3-10 s).
- Texto a video puro (3-15 s).

Todos los clips se guardan en caché local (`assets/ia/videos/`) para no regenerar ni gastar cuota doble.
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import time
from pathlib import Path

MODEL = "gemini-omni-1.2-flash"


def _upload_and_wait(client, path: Path):
    mime, _ = mimetypes.guess_type(str(path))
    f = client.files.upload(file=str(path), config={"mime_type": mime or "image/png"})
    while getattr(f.state, "name", str(f.state)) == "PROCESSING":
        time.sleep(2)
        f = client.files.get(name=f.name)
    if getattr(f.state, "name", str(f.state)) != "ACTIVE":
        raise RuntimeError(f"Error al subir {path.name}: estado {f.state}")
    return f.uri, (mime or "image/png")


def ai_video_clip(
    prompt: str,
    cache_dir: str | Path,
    first_frame: str | Path | None = None,
    last_frame: str | Path | None = None,
    duration: int = 5,
    aspect_ratio: str = "9:16",
    resolution: str = "720p",
    log_fn=None,
    timeout: int = 600,
) -> Path | None:
    """Genera (o reutiliza desde caché) un clip MP4 animado con Gemini Omni 1.2 Flash."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    dur = max(3, min(10 if last_frame else 15, int(round(duration))))
    sig = f"{prompt}|{first_frame}|{last_frame}|{dur}|{aspect_ratio}|{resolution}|{MODEL}"
    key = hashlib.md5(sig.encode("utf-8")).hexdigest()[:16]
    dest = cache_dir / f"vid_{key}.mp4"
    if dest.exists() and dest.stat().st_size > 20_000:
        return dest

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version="v1beta", timeout=timeout * 1000))
    contents: list = []
    full_prompt = prompt.strip()
    if first_frame and last_frame:
        u1, m1 = _upload_and_wait(client, Path(first_frame))
        u2, m2 = _upload_and_wait(client, Path(last_frame))
        contents.append({"type": "image", "uri": u1, "mime_type": m1})
        contents.append({"type": "image", "uri": u2, "mime_type": m2})
        if "first image" not in full_prompt.lower() and "starting frame" not in full_prompt.lower():
            full_prompt = f"Use the first image as the starting frame and the second image as the final frame. {full_prompt}"
    elif first_frame:
        u1, m1 = _upload_and_wait(client, Path(first_frame))
        contents.append({"type": "image", "uri": u1, "mime_type": m1})
        if "starting frame" not in full_prompt.lower():
            full_prompt = f"Use this image as the starting frame. {full_prompt}"
    contents.append({"type": "text", "text": f"{full_prompt}. No dialogue. No text overlays."})

    try:
        interaction = client.interactions.create(
            model=MODEL,
            input=contents,
            response_format={
                "type": "video",
                "delivery": "uri",
                "aspect_ratio": aspect_ratio,
                "resolution": resolution,
                "duration": f"{dur}s",
            },
        )
    except Exception:  # noqa: BLE001  p.ej. 429 en Free Tier -> fallback limpio a 2.5D/3D
        return None
    out_vid = getattr(interaction, "output_video", None)
    uri = getattr(out_vid, "uri", None) if out_vid is not None else None
    if not uri:
        return None
    raw = client.files.download(file=uri)
    dest.write_bytes(raw)
    if dest.exists() and dest.stat().st_size > 20_000:
        if log_fn:
            log_fn(dest, "video_ia", f"Gemini Omni 1.2 Flash ({dur}s {resolution})",
                   "Generado por IA — uso libre; etiquetar como contenido IA")
        return dest
    return None
