"""Imágenes IA con soporte para Gemini Image API (si GEMINI_API_KEY está configurada)
y respaldo gratis en Pollinations.ai (sin clave), con caché, reintentos y registro."""
from __future__ import annotations

import base64
import hashlib
import os
import time
from pathlib import Path
from urllib.parse import quote

import requests

URL = "https://image.pollinations.ai/prompt/{p}?width={w}&height={h}&seed={seed}&nologo=true&model={model}"
GEMINI_IMG_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent"


def _gemini_image(prompt: str, dest: Path, api_key: str) -> bool:
    """Genera una imagen vertical 9:16 vía Gemini Image API (Nano Banana) si hay clave configurada."""
    try:
        r = requests.post(
            f"{GEMINI_IMG_URL}?key={api_key}",
            json={
                "contents": [{"parts": [{"text": f"Generate a vertical 9:16 image, no text: {prompt}"}]}],
                "generationConfig": {"responseModalities": ["IMAGE"]},
            },
            timeout=90,
        )
        if r.status_code != 200:
            return False
        for cand in r.json().get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    dest.write_bytes(base64.b64decode(inline["data"]))
                    return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _save_without_mark(data: bytes, dest: Path) -> None:
    """El plan gratis a veces pone una marca pequeña abajo: se recorta el 6 % inferior."""
    import io

    from PIL import Image

    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = im.size
    im.crop((0, 0, w, int(h * 0.94))).save(dest, quality=93)


def ai_image(prompt: str, cache_dir: str | Path, seed: int = 42, w: int = 768, h: int = 1344,
             model: str = "flux", log_fn=None, retries: int = 8) -> Path | None:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.md5(f"{prompt}|{seed}|{w}x{h}|{model}".encode()).hexdigest()[:16]
    dest = cache_dir / f"ai_{key}.jpg"
    if dest.exists():
        return dest
    gkey = os.environ.get("GEMINI_API_KEY", "").strip()
    if gkey and _gemini_image(prompt, dest, gkey):
        if log_fn:
            log_fn(dest, "imagen_ia", "Gemini Image API (Nano Banana)",
                   "Generada por IA — uso libre; etiquetar como contenido IA")
        return dest
    url = URL.format(p=quote(prompt[:900]), w=w, h=h, seed=seed, model=model)
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=180)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                _save_without_mark(r.content, dest)
                if log_fn:
                    log_fn(dest, "imagen_ia", f"Pollinations.ai ({model}) seed={seed}",
                           "Generada por IA — uso libre; etiquetar como contenido IA")
                return dest
        except requests.RequestException:
            pass
        time.sleep(min(10 + attempt * 5, 40))  # el plan gratis a veces está saturado
    return None
