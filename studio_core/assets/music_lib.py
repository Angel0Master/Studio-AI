"""Música real sin copyright (licencias libres con uso comercial) vía Openverse (Jamendo, Wikimedia...).

- Solo CC0 o CC BY (uso comercial permitido; CC BY exige crédito -> se pone solo en la descripción).
- Rota canciones: no repite una pista hasta haber usado las demás del mismo estilo.
- Caché local en assets/musica_libre/ y registro en assets_log.csv.
Orden de preferencia en los videos: tu música (assets/musica) -> esta biblioteca -> música generada.
"""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path

import requests

API = "https://api.openverse.org/v1/audio/"
UA = "StudioMusicFetcher/0.1 (automated, low-volume)"
MOODS = {
    "upbeat": ["upbeat instrumental", "energetic instrumental", "happy instrumental", "electronic instrumental",
               "corporate upbeat", "funk instrumental"],
    "mystery": ["mystery instrumental", "cinematic instrumental", "suspense", "dark ambient", "epic cinematic"],
    "chill": ["piano instrumental", "acoustic instrumental", "calm instrumental", "lofi chill"],
}
BLOCK = re.compile(r"birthday|christmas|xmas|navidad|vocal|remix|feat\.|karaoke|anthem|national|prayer|halloween",
                   re.I)


@dataclass
class Track:
    path: Path
    title: str
    artist: str
    license: str
    url: str

    def credit(self) -> str:
        lic = "CC BY" if self.license == "by" else self.license.upper()
        return f"Music: \"{self.title}\" by {self.artist} ({lic}) — {self.url}"


def _search(q: str) -> list[dict]:
    r = requests.get(API, params={"q": q, "license": "by,cc0", "category": "music", "page_size": 20},
                     headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    out = []
    for x in r.json().get("results", []):
        dur = (x.get("duration") or 0) / 1000
        if 45 <= dur <= 360 and x.get("url") and not BLOCK.search(x.get("title", "")):  # ni cortas ni largas
            out.append(x)
    return out


def get_track(mood: str, cache_dir: str | Path, used_file: str | Path, log_fn=None, logger=None) -> Track | None:
    cache_dir, used_file = Path(cache_dir), Path(used_file)
    cache_dir.mkdir(parents=True, exist_ok=True)
    used = json.loads(used_file.read_text()) if used_file.exists() else {}
    seen = set(used.get(mood, []))
    queries = MOODS.get(mood, MOODS["upbeat"])[:]
    random.shuffle(queries)
    for q in queries:
        try:
            cands = [c for c in _search(q) if c["id"] not in seen]
        except Exception as e:  # noqa: BLE001
            if logger:
                logger.warning("Openverse (música) falló: %s", e)
            return None
        if not cands:
            continue
        c = random.choice(cands[:15])
        safe = re.sub(r"[^a-z0-9]+", "_", c["id"].lower())[:40]
        dest = cache_dir / f"{safe}.mp3"
        if not dest.exists():
            try:
                with requests.get(c["url"], headers={"User-Agent": UA}, stream=True, timeout=120) as r:
                    r.raise_for_status()
                    with open(dest, "wb") as f:
                        for ch in r.iter_content(1 << 16):
                            f.write(ch)
            except Exception as e:  # noqa: BLE001
                if logger:
                    logger.warning("No se pudo bajar la canción: %s", e)
                dest.unlink(missing_ok=True)
                time.sleep(1)
                continue
        t = Track(dest, c.get("title", ""), c.get("creator", ""), c.get("license", "by"),
                  c.get("foreign_landing_url") or c["url"])
        used.setdefault(mood, []).append(c["id"])
        used[mood] = used[mood][-60:]  # rota entre las últimas 60
        used_file.write_text(json.dumps(used, indent=1))
        if log_fn:
            log_fn(t)
        return t
    return None


def pick_music(project, formato: str, log_asset_fn=None, logger=None) -> tuple[Path, str | None]:
    """Elige la música de un video: tu música > biblioteca libre (Openverse) > música generada.
    Devuelve (ruta, crédito para la descripción o None)."""
    from .music_gen import MOOD_BY_FORMAT, ensure_tracks

    real = sorted(p for p in project.music_dir.glob("*")
                  if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"} and not p.name.startswith("gen_"))
    if real:
        return random.choice(real), None
    mood = MOOD_BY_FORMAT.get(formato) or "upbeat"

    def _log(t):
        if log_asset_fn:
            log_asset_fn(t.path, "musica", f"Openverse/Jamendo — {t.artist}", f"{t.license.upper()} — {t.url}")

    t = get_track(mood, project.root / "assets" / "musica_libre", project.root / "data" / "musica_usada.json",
                  log_fn=_log, logger=logger)
    if t:
        return t.path, t.credit()
    return ensure_tracks(project.music_dir)[mood], None
