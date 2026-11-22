"""Formato STORY: serie de historias ORIGINALES con personajes fijos (config/universo.yaml).

- Cada personaje tiene descripción visual fija + semilla (imágenes consistentes) y su propia voz.
- {mia}, {bolt}, {tejado}... en los prompts se reemplazan por las descripciones del universo.
- Registro de episodios (data/episodios.json) para dar continuidad y no repetir tramas.
- "Follow for part 2" solo si el episodio marca tiene_parte_siguiente = true.
- Hasta 90 s. Apto para familia, publicado para público general (NO "Made for Kids").
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from formats.common import load_script as _load, produce as _produce
from studio_core.config import Project, load_yaml

HERE = Path(__file__).resolve().parent


def load_script(name: str) -> dict:
    return _load(HERE, name)


def load_universe(project: Project) -> dict:
    return load_yaml(project.config_dir / "universo.yaml")


def expand(script: dict, uni: dict) -> dict:
    """Aplica el universo: voces, energía, descripciones visuales, lugares y semillas."""
    chars, places = uni["personajes"], uni.get("lugares", {})
    out = dict(script)
    out["estilo_visual"] = uni["estilo_visual"].strip()
    lines = []
    for ln in script["lines"]:
        ln = dict(ln)
        pj = chars.get(ln.get("personaje", "narrador"), chars["narrador"])
        ln.setdefault("voz", pj.get("voz"))
        ln.setdefault("energia", pj.get("energia", 0.6))
        prompt = ln.get("imagen_ia", "")
        present = [k for k in chars if "{" + k + "}" in prompt]
        for k, c in chars.items():
            if c.get("descripcion_visual"):
                prompt = prompt.replace("{" + k + "}", c["descripcion_visual"].strip())
        for k, v in places.items():
            prompt = prompt.replace("{" + k + "}", v)
        ln["imagen_ia"] = prompt
        if present and "semilla_ia" not in ln:
            ln["semilla_ia"] = int(chars[present[0]].get("semilla", 42))
        lines.append(ln)
    out["lines"] = lines
    return out


def platform_metadata(script: dict, uni: dict, credits: list[str]) -> dict:
    serie = uni.get("serie", "Story")
    tags = ["#shorts", "#story", "#animation", "#series", f"#{re.sub(r'[^a-z]', '', serie.lower())}"]
    parte = script.get("parte", "")
    nxt = " Part 2 coming next!" if script.get("tiene_parte_siguiente") else ""
    return {
        "youtube": {"titulo": f"{serie}: {script['titulo']} ({parte}) 🌙"[:100],
                    "descripcion": (f"{serie} — Episode {script.get('episodio', '')}: {script['titulo']}.{nxt}\n\n"
                                    f"{uni.get('tagline', '')}\n\nAn original animated series. "
                                    "Images generated with AI (Pollinations.ai). AI-assisted voices.\n"
                                    + " ".join(tags)),
                    "contenido_sintetico": True, "hecho_para_ninos": False},
        "tiktok": {"caption": f"{script['titulo']} — {parte} 🌙 What do you think it was? 👇 {' '.join(tags[:4])}"},
        "instagram": {"caption": f"{serie} — {parte}\nSend this to someone who loves a mystery 👀\n\n{' '.join(tags)}"},
        "comentario_fijado": "What do you think stopped in front of the Moon? 👇",
        "hashtags": tags,
    }


def register_episode(project: Project, script: dict, meta: dict) -> None:
    f = project.root / "data" / "episodios.json"
    eps = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    eps = [e for e in eps if e["id"] != script["id"]]
    eps.append({"id": script["id"], "episodio": script.get("episodio"), "parte": script.get("parte"),
                "titulo": script["titulo"], "resumen": script.get("resumen", ""),
                "personajes": script.get("personajes", []), "tiene_parte_siguiente": script.get("tiene_parte_siguiente"),
                "fecha": datetime.now().isoformat(timespec="seconds"), "video": meta.get("archivo")})
    f.write_text(json.dumps(sorted(eps, key=lambda e: e.get("episodio") or 0), indent=1, ensure_ascii=False),
                 encoding="utf-8")


def produce(project: Project, script: dict, sub_style: str | None = None, logger=None) -> dict:
    uni = load_universe(project)
    full = expand(script, uni)
    meta = _produce(project, full, "story", lambda sc, cr: platform_metadata(sc, uni, cr), sub_style or "bold_pop",
                    logger=logger)
    register_episode(project, script, meta)
    return meta
