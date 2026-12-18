"""Productor común de los formatos narrados (explainer, facts, kids_friendly, story):
viral engine -> anti-repetición -> render -> metadata por plataforma -> meta.json."""
from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Callable

from studio_core.config import Project
from studio_core.pipeline import render_narrated
from studio_core.viral_engine import add_to_history, improve, similar_to_history

SUB_STYLES = ["viral_center", "bold_pop", "viral_center", "neon_single"]  # viral_center pesa doble


def load_script(fmt_dir: Path, name_or_path: str) -> dict:
    p = Path(name_or_path)
    if not p.exists():
        p = fmt_dir / "guiones" / f"{name_or_path}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def engine_view(script: dict) -> dict:
    v = dict(script)
    v.setdefault("escenas", 2 * len(script["lines"]) + sum(ln["text"].count("*") // 2 for ln in script["lines"]))
    return v


def credits_block(credits: list[str]) -> str:
    return ("Footage/photos:\n" + "\n".join(credits) + "\n") if credits else ""


def produce(project: Project, script: dict, formato: str, meta_fn: Callable[[dict, list[str]], dict],
            sub_style: str | None = None, styles: list[str] | None = None, logger=None,
            check_repeat: bool = True) -> dict:
    script = dict(script, formato=formato)
    hist_f = project.root / "data" / "guiones_hist.json"
    text = " ".join(re.sub(r"\*", "", ln["text"]) for ln in script["lines"])
    if check_repeat:
        rep_, sim, pid = similar_to_history(text, hist_f)
        if rep_ and pid not in (script["id"], script.get("reemplaza")):
            raise ValueError(f"El guion se parece {sim:.0f}% a {pid}. Escribe otro tema.")
    hook0 = script.get("hook")
    original_lines = deepcopy(script["lines"])
    original_afirmaciones = deepcopy(script.get("afirmaciones", []))
    original_fuentes = deepcopy(script.get("fuentes", []))
    script, rep, hist = improve(engine_view(script), project.root, logger=logger)
    if logger:
        logger.info("Viral engine: %s", rep.resumen())
    gancho_cambio = None
    if hook0 and script.get("hook") != hook0:  # el frame 1 lleva EXACTAMENTE el gancho del guion: se usa el original
        gancho_cambio = {"original": hook0, "reescrito": script.get("hook"), "usado": "original"}
        script = dict(script, hook=hook0)
    if formato in ("what_if", "how_it_works", "recetas") and script.get("estilo") in ("escenas3d", "cine_ia"):
        # El motor viral no debe alterar una narración con acciones y fuentes ya sincronizadas por frase.
        script = dict(script, lines=[dict(ln) for ln in original_lines],
                      afirmaciones=original_afirmaciones, fuentes=original_fuentes)
    styles = styles or SUB_STYLES
    n_prev = len(list(project.output_dir.glob(f"{formato}_*")))
    style = sub_style or styles[n_prev % len(styles)]
    meta = render_narrated(project, script, sub_style=style, logger=logger)
    hook = script.get("hook") or {}
    meta.update({
        "formato": formato, "plantilla": style, "gancho_tipo": hook.get("tipo", ""),
        "gancho": hook.get("pantalla", ""), "disparador": ",".join(script.get("disparadores", [])),
        "cta": script.get("cta", ""), "fuentes": script.get("fuentes", []),
        "estilo": script.get("estilo") or ("graficas" if any(ln.get("anim") for ln in script["lines"]) else
                                          "ilustracion" if any(ln.get("imagen_ia") for ln in script["lines"]) else
                                          "stock"),
        "viral_engine": {"puntaje": rep.total, "aprobado": rep.aprobado, "problemas": rep.problemas, "rondas": hist},
        "gancho_reescrito": gancho_cambio,
        "afirmaciones": script.get("afirmaciones", []),
    })
    meta["plataformas"] = meta_fn(script, meta.get("creditos", []))
    from studio_core.verificar import verificar

    meta["verificacion"] = verificar(project, meta, script, formato)
    if logger:
        logger.info("Verificación: %s", "OK" if meta["verificacion"]["ok"] else "CON FALLAS (ver verificacion.md)")
    (Path(meta["archivo"]).parent / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                                            encoding="utf-8")
    add_to_history(script["id"], text, hist_f, {"formato": formato})
    return meta


def metadata_3d(script: dict, credits: list[str], tags: list[str], ig_cta: str, pregunta: str) -> dict:
    """Textos por plataforma para Shorts 3D (lo que hacen los canales grandes en 2026):
    YouTube = título claro y buscable (el gancho en forma de pregunta); TikTok = gancho + pregunta
    para comentarios; Reels = guardar/compartir. Sin logos ni relleno; la pregunta fija abre debate."""
    htags = [t if t.startswith("#") else f"#{t}" for t in tags]
    tema = script.get("tema", script["id"])
    gancho = (script.get("hook") or {}).get("pantalla") or tema
    fuentes = "\n".join(f"• {f}" for f in script.get("fuentes", []))
    desc = (f"{gancho}\n{tema}.\n\n" + (f"Sources:\n{fuentes}\n\n" if fuentes else "") +
            ("Footage/photos:\n" + "\n".join(credits) + "\n" if credits else "") +
            "3D animation made in Blender. Made with AI-assisted narration.\n" + " ".join(htags))
    titulo = gancho if len(gancho) >= 12 else tema
    # Estudio 3,098 Shorts (mq-lTGn-ykM): hashtags en título dan +5% de alcance (1.01x vs 0.95x)
    title_tags = " ".join(htags[:2] if "#shorts" in [h.lower() for h in htags[:2]] else (["#shorts"] + htags[:1]))
    return {
        "youtube": {"titulo": f"{titulo} 🤯 {title_tags}"[:100], "descripcion": desc, "contenido_sintetico": True},
        "tiktok": {"caption": f"{gancho} {pregunta} {' '.join(htags[:4])}"[:150]},
        "instagram": {"caption": f"{gancho}\n\n{ig_cta}\n{pregunta}\n\n{' '.join(htags)}"},
        "comentario_fijado": pregunta,
        "hashtags": htags,
    }
