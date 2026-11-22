"""Imágenes IA gratis con Pollinations.ai (sin clave). Con caché, reintentos y registro.
Se usa para story y kids_friendly. La semilla fija + descripción visual fija mantienen
a los personajes consistentes entre episodios."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from urllib.parse import quote

import requests

URL = "https://image.pollinations.ai/prompt/{p}?width={w}&height={h}&seed={seed}&nologo=true&model={model}"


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
