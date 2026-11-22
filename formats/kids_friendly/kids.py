"""Formato KIDS_FRIENDLY: fábulas y moralejas animadas, aptas para niños pero publicadas para
público general (NO "Made for Kids").

Reglas extra (las vigila el viral_engine): nada de retos al ego, presión, urgencia ni CTAs
manipuladores. Voz tranquila, ilustraciones suaves (Pollinations, semilla fija por historia).
"""
from __future__ import annotations

from pathlib import Path

from formats.common import load_script as _load, produce as _produce
from studio_core.config import Project

HERE = Path(__file__).resolve().parent


def load_script(name: str) -> dict:
    return _load(HERE, name)


def platform_metadata(script: dict, credits: list[str]) -> dict:
    tema = script.get("tema", script["id"])
    tags = ["#shorts", "#fable", "#storytime", "#bedtimestory", "#moralstory"]
    return {
        "youtube": {"titulo": f"{tema.split(' — ')[0]} 🦊✨"[:100],
                    "descripcion": (f"{tema}.\nMoral: {script.get('moraleja', '')}\n\n"
                                    "An original short fable for the whole family.\n"
                                    "Illustrations generated with AI (Pollinations.ai). AI-assisted narration.\n"
                                    + " ".join(tags)),
                    "contenido_sintetico": True, "hecho_para_ninos": False},
        "tiktok": {"caption": f"A tiny story with a big heart ✨ {' '.join(tags[:4])}"},
        "instagram": {"caption": f"Share this little story with someone you love 💛\n\n{' '.join(tags)}"},
        "comentario_fijado": "What's your favorite fable? 💛",
        "hashtags": tags,
    }


def produce(project: Project, script: dict, sub_style: str | None = None, logger=None) -> dict:
    # Voz más tranquila y subtítulos limpios
    return _produce(project, script, "kids_friendly", platform_metadata, sub_style or "clean_line",
                    logger=logger)
