"""Formato EXPLAINER: explicaciones animadas (Manim + stock) sobre dinero, ciencia, historia,
"how X actually works" y "what if...". 1-2 datos verificables con fuente en la descripción y
espacio para un enlace de afiliado.

Los guiones viven en formats/explainer/guiones/*.json (en la Fase 10 los escribe `claude -p`).
"""
from __future__ import annotations

import json
from pathlib import Path

from studio_core.config import Project
from studio_core.pipeline import render_narrated
from studio_core.viral_engine import improve

HERE = Path(__file__).resolve().parent
SUB_STYLES = ["bold_pop", "clean_line", "neon_single"]


def load_script(name_or_path: str) -> dict:
    p = Path(name_or_path)
    if not p.exists():
        p = HERE / "guiones" / f"{name_or_path}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def engine_view(script: dict) -> dict:
    v = dict(script)
    v["escenas"] = sum(2 if not ln.get("anim") else 2 for ln in script["lines"]) + \
        sum(ln["text"].count("*") // 2 for ln in script["lines"])  # tomas + golpes en palabras clave
    return v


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
            "Emoji by Google Noto. Made with AI-assisted narration.\n" + " ".join(tags))
    return {
        "youtube": {"titulo": f"{tema} 🤯"[:100], "descripcion": desc, "contenido_sintetico": True},
        "tiktok": {"caption": f"Did you know this? 👇 {' '.join(tags[:4])}"},
        "instagram": {"caption": f"Save this for later 📌 and send it to someone who needs it.\n\n{' '.join(tags)}"},
        "comentario_fijado": "Did you already know this? Yes or no 👇",
        "hashtags": tags,
    }


def produce(project: Project, script: dict, sub_style: str | None = None, logger=None) -> dict:
    script, rep, hist = improve(engine_view(script), project.root, logger=logger)
    if logger:
        logger.info("Viral engine: %s", rep.resumen())
    n_prev = len(list(project.output_dir.glob("explainer_*")))
    style = sub_style or SUB_STYLES[n_prev % len(SUB_STYLES)]
    meta = render_narrated(project, script, sub_style=style, logger=logger)
    meta.update({
        "formato": "explainer", "plantilla": style, "gancho_tipo": script["hook"]["tipo"],
        "gancho": script["hook"]["pantalla"], "disparador": ",".join(script.get("disparadores", [])),
        "cta": "save + share", "fuentes": script.get("fuentes", []),
        "viral_engine": {"puntaje": rep.total, "aprobado": rep.aprobado, "problemas": rep.problemas, "rondas": hist},
        "plataformas": platform_metadata(script, meta.get("creditos", []),
                                         project.brand.get("afiliado_por_defecto", "")),
    })
    (Path(meta["archivo"]).parent / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                                            encoding="utf-8")
    return meta
