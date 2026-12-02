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
    # fondo para narración: suave y limpio (nada de funk/electrónica chillona que pelea con la voz)
    "upbeat": ["light positive background", "documentary background music", "soft piano background",
               "acoustic background instrumental", "inspiring ambient instrumental"],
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


def has_voice(path: str | Path, logger=None) -> bool:
    """¿La canción tiene voz (canto o alguien hablando, en cualquier idioma)? Escucha 3 trozos con
    faster-whisper; si reconoce palabras con confianza, se descarta."""
    try:
        import numpy as np
        from faster_whisper import WhisperModel

        from ..subtitles.align import load_16k

        global _VAD
        try:
            _VAD
        except NameError:
            _VAD = WhisperModel("base", device="cpu", compute_type="int8")
        a = load_16k(path)
        n = len(a)
        words = 0
        for k in (0.15, 0.45, 0.75):  # inicio, medio y final (20 s cada uno)
            seg = a[int(n * k): int(n * k) + 16000 * 20]
            if len(seg) < 16000 * 3:
                continue
            segs, _ = _VAD.transcribe(np.ascontiguousarray(seg), vad_filter=True)
            for sg in segs:
                if sg.no_speech_prob < 0.5 and len(sg.text.strip()) > 3:
                    words += len(sg.text.split())
        if words >= 4 and logger:
            logger.info("Canción descartada (tiene voz): %s", Path(path).name)
        return words >= 4
    except Exception as e:  # noqa: BLE001
        if logger:
            logger.warning("No pude revisar si la canción tiene voz: %s", e)
        return False


def get_track(mood: str, cache_dir: str | Path, used_file: str | Path, log_fn=None, logger=None) -> Track | None:
    cache_dir, used_file = Path(cache_dir), Path(used_file)
    cache_dir.mkdir(parents=True, exist_ok=True)
    used = json.loads(used_file.read_text(encoding="utf-8")) if used_file.exists() else {}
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
        if has_voice(dest, logger):  # canciones con voz/canto/habla: no sirven de fondo (tapan la narración)
            used.setdefault(mood, []).append(c["id"])
            dest.unlink(missing_ok=True)
            continue
        t = Track(dest, c.get("title", ""), c.get("creator", ""), c.get("license", "by"),
                  c.get("foreign_landing_url") or c["url"])
        # crédito junto al archivo: así se puede reusar la canción sin internet (CC BY exige crédito)
        dest.with_suffix(".json").write_text(json.dumps(t.__dict__ | {"path": dest.name, "mood": mood}), encoding="utf-8")
        used.setdefault(mood, []).append(c["id"])
        used[mood] = used[mood][-60:]  # rota entre las últimas 60
        used_file.write_text(json.dumps(used, indent=1), encoding="utf-8")
        if log_fn:
            log_fn(t)
        return t
    return None


AMBIENTES = ["suspenso", "epica", "alegre", "calma", "misterio"]
AUDIO = {".mp3", ".wav", ".m4a", ".ogg"}
# ambiente según el tema del guion (si el guion no dice "musica")
AMBIENTE_TEMA = [(("animal", "nature", "wild", "hunt", "predator", "ocean"), "suspenso"),
                 (("space", "universe", "history", "war", "record", "biggest"), "epica"),
                 (("money", "invest", "tech", "how it works", "explained"), "alegre"),
                 (("sleep", "calm", "mind", "relax", "health"), "calma"),
                 (("mystery", "secret", "unsolved", "strange", "weird"), "misterio")]


def mood_for(script: dict | None) -> str | None:
    if not script:
        return None
    if script.get("musica") in AMBIENTES:
        return script["musica"]
    text = " ".join([script.get("tema", ""), script.get("categoria", "")]).lower()
    for keys, mood in AMBIENTE_TEMA:
        if any(k in text for k in keys):
            return mood
    return None


def _recent(project) -> list[str]:
    f = project.root / "data" / "musica_propia_usada.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))[-6:]
    except Exception:  # noqa: BLE001
        return []


def _remember(project, name: str) -> None:
    f = project.root / "data" / "musica_propia_usada.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps((_recent(project) + [name])[-20:]), encoding="utf-8")


def pick_music(project, formato: str, log_asset_fn=None, logger=None, script: dict | None = None) -> tuple[Path, str | None]:
    """Elige la música: tu música del ambiente correcto (assets/musica/<ambiente>/) > tu música suelta >
    biblioteca libre (Openverse) > música generada. Sin repetir las últimas. Devuelve (ruta, crédito o None)."""
    from .music_gen import MOOD_BY_FORMAT

    for m in AMBIENTES:  # carpetas listas para que pongas tus canciones
        (project.music_dir / m).mkdir(parents=True, exist_ok=True)
    mood = mood_for(script)
    pools = []
    if mood:
        pools.append(sorted(p for p in (project.music_dir / mood).glob("*") if p.suffix.lower() in AUDIO))
    pools.append(sorted(p for p in project.music_dir.glob("*") if p.suffix.lower() in AUDIO and not p.name.startswith("gen_")))
    pools.append(sorted(p for p in project.music_dir.glob("*/*") if p.suffix.lower() in AUDIO))
    for real in pools:
        if real:
            fresh = [p for p in real if p.name not in _recent(project)] or real
            choice = random.choice(fresh)
            _remember(project, choice.name)
            if logger:
                logger.info("Música: %s (%s)", choice.name, mood or "sin ambiente")
            return choice, None
    if logger:
        logger.warning("No hay música tuya en assets/musica/: uso Openverse (calidad variable). "
                       "Pon canciones en assets/musica/%s/", mood or "suspenso")
    mood = MOOD_BY_FORMAT.get(formato) or "upbeat"

    def _log(t):
        if log_asset_fn:
            log_asset_fn(t.path, "musica", f"Openverse/Jamendo — {t.artist}", f"{t.license.upper()} — {t.url}")

    t = get_track(mood, project.root / "assets" / "musica_libre", project.root / "data" / "musica_usada.json",
                  log_fn=_log, logger=logger)
    if t:
        return t.path, t.credit()
    # sin internet / límite de Openverse: reusar una canción libre ya bajada (con su crédito guardado)
    cache = project.root / "assets" / "musica_libre"
    cached = [json.loads(j.read_text(encoding="utf-8")) for j in sorted(cache.glob("*.json"))]
    cached = [c for c in cached if (cache / c["path"]).exists()]
    if cached:
        c = random.choice([c for c in cached if c.get("mood") == mood] or cached)
        t = Track(cache / c["path"], c["title"], c["artist"], c["license"], c["url"])
        return t.path, t.credit()
    # la música sintetizada sonaba fea: mejor sin música que con ella
    if logger:
        logger.warning("SIN MÚSICA: no hay canciones tuyas ni libres. Pon .mp3 en assets/musica/<ambiente>/")
    return None, None
