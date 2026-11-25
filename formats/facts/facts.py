"""Formato FACTS: "Did you know", top 5 y comparaciones de tamaño o escala, con stock y narración.

Tipos de guion (campo "tipo"): top5 · did_you_know · compare (usar "anim": {"tipo": "compare", ...}).
En top5 lo mejor va al final (escalada) y el gancho adelanta el #1 (bucle abierto).
"""
from __future__ import annotations

from pathlib import Path

from formats.common import credits_block, load_script as _load, produce as _produce
from studio_core.config import Project

HERE = Path(__file__).resolve().parent


def load_script(name: str) -> dict:
    return _load(HERE, name)


def platform_metadata(script: dict, credits: list[str]) -> dict:
    tema = script.get("tema", script["id"])
    cat = script.get("categoria", "facts")
    tags = ["#shorts", "#facts", "#didyouknow", f"#{cat}", "#mindblown"]
    fuentes = "\n".join(f"• {f}" for f in script.get("fuentes", []))
    return {
        "youtube": {"titulo": f"{tema.capitalize()} 🤯"[:100],
                    "descripcion": (f"{tema}.\n\nSources:\n{fuentes}\n\n{credits_block(credits)}"
                                    "Emoji: Microsoft Fluent Emoji (MIT) / Google Noto. "
                                    + ("3D animals: Quaternius (CC0). " if any(o.get("tipo") == "animal" for o in script.get("mundo", [])) else "")
                                    + "Made with AI-assisted narration.\n" + " ".join(tags)),
                    "contenido_sintetico": True},
        "tiktok": {"caption": f"Which one surprised you most? 👇 {' '.join(tags[:4])}"},
        "instagram": {"caption": f"Send this to someone who needs to know this 😳\n\n{' '.join(tags)}"},
        "comentario_fijado": "Which power would you pick? 👇",
        "hashtags": tags,
    }


def produce(project: Project, script: dict, sub_style: str | None = None, logger=None) -> dict:
    return _produce(project, script, "facts", platform_metadata, sub_style, logger=logger)
