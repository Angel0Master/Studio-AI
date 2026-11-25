"""Formato EXPLAINER: explicaciones animadas (Manim + stock) sobre dinero, ciencia, historia,
"how X actually works" y "what if...". 1-2 datos verificables con fuente en la descripción y
espacio para un enlace de afiliado.

Los guiones viven en formats/explainer/guiones/*.json (en la Fase 10 los escribe `claude -p`).
"""
from __future__ import annotations

import json
from pathlib import Path

from studio_core.config import Project

HERE = Path(__file__).resolve().parent


def load_script(name_or_path: str) -> dict:
    p = Path(name_or_path)
    if not p.exists():
        p = HERE / "guiones" / f"{name_or_path}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def platform_metadata(script: dict, credits: list[str], afiliado_default: str = "") -> dict:
    tema = script.get("tema", script["id"])
    cat = script.get("categoria", "explained")
    tags = ["#shorts", f"#{cat}", "#explained", "#learnontiktok", "#didyouknow"]
    if cat == "money":
        tags += ["#personalfinance", "#investing", "#moneytips"]
    fuentes = "\n".join(f"• {f}" for f in script.get("fuentes", []))
    afil = script.get("afiliado") or afiliado_default
    desc = (f"{tema}.\n\nSources:\n{fuentes}\n\n" + (f"🔗 {afil}\n\n" if afil else "🔗 [AFFILIATE LINK]\n\n") +
            ("Not financial advice. For education only.\n\n" if cat == "money" else "") +
            ("Footage/photos:\n" + "\n".join(credits) + "\n" if credits else "") +
            "Emoji: Microsoft Fluent Emoji (MIT) / Google Noto. Made with AI-assisted narration.\n" + " ".join(tags))
    return {
        "youtube": {"titulo": f"{tema} 🤯"[:100], "descripcion": desc, "contenido_sintetico": True},
        "tiktok": {"caption": f"Did you know this? 👇 {' '.join(tags[:4])}"},
        "instagram": {"caption": f"Save this for later 📌 and send it to someone who needs it.\n\n{' '.join(tags)}"},
        "comentario_fijado": "Did you already know this? Yes or no 👇",
        "hashtags": tags,
    }


def produce(project: Project, script: dict, sub_style: str | None = None, logger=None) -> dict:
    from formats.common import produce as _produce

    afil = project.brand.get("afiliado_por_defecto", "")
    return _produce(project, script, "explainer", lambda sc, cr: platform_metadata(sc, cr, afil),
                    sub_style, logger=logger)
