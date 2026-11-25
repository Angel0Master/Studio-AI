"""Piloto automático.

  python main.py ciclo            -> ciclo semanal (domingo): planifica, escribe con claude -p, puntúa,
                                     renderiza y te manda todo a Telegram para aprobar.
  python main.py ciclo --diario   -> clips de campañas activas + pedidos /nuevo + "rehacer".

Si algo falla, te avisa por Telegram en palabras simples y sigue con lo demás.
"""
from __future__ import annotations

import importlib
import json
import math
import random
import traceback
from datetime import date
from pathlib import Path

from studio_core.config import Project, load_yaml
from studio_core.llm import claude_cli
from studio_core.queue_db import QueueDB
from studio_core.telegram_bot import api

FORMAT_MODULES = {"explainer": "formats.explainer.explainer", "facts": "formats.facts.facts",
                  "kids_friendly": "formats.kids_friendly.kids", "story": "formats.story.story"}
EXAMPLES = {"explainer": "formats/explainer/guiones/compound_interest.json",
            "facts": "formats/facts/guiones/animal_superpowers.json",
            "kids_friendly": "formats/kids_friendly/guiones/fox_and_the_lantern.json",
            "story": "formats/story/guiones/ep01_the_moon_blinked.json"}


def _db(project: Project) -> QueueDB:
    return QueueDB(project.root / "data" / "studio.db")


def _paused(project: Project) -> bool:
    return _db(project).setting("piloto", "activo") == "pausado"


def _to_review(project: Project, meta: dict, log) -> None:
    db = _db(project)
    db.add_video(meta)
    if api.configured():
        try:
            api.send_for_review(db, meta["id"])
        except Exception as e:  # noqa: BLE001
            log.warning("No se pudo enviar a Telegram: %s", e)


def _safe(what: str, fn, log, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:  # noqa: BLE001
        log.error("%s falló: %s\n%s", what, e, traceback.format_exc())
        api.notify_error(what, e)
        return None


# ------------------------------------------------------------------ planificación
def plan_week(project: Project) -> dict[str, int]:
    rot = load_yaml(project.config_dir / "rotacion.yaml")
    days = len(rot.get("dias", [])) or 7
    return {fmt: int(math.ceil(float(n) * days)) for fmt, n in rot["por_dia"].items() if float(n) > 0}


def used_topics(project: Project) -> list[str]:
    f = project.root / "data" / "guiones_hist.json"
    hist = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    return [h["texto"][:160] for h in hist]


def write_week_scripts(project: Project, plan: dict[str, int], log) -> dict[str, list[Path]]:
    """Escribe los guiones de la semana con claude -p, en pocas llamadas. Devuelve rutas por formato."""
    from studio_core.llm.writer import write_scripts

    rot = load_yaml(project.config_dir / "rotacion.yaml")
    batch = int(rot.get("guiones_por_llamada", 5))
    out: dict[str, list[Path]] = {}
    for fmt, n in plan.items():
        if fmt not in FORMAT_MODULES:
            continue
        dest = project.root / "formats" / fmt / "guiones" / "auto"
        dest.mkdir(parents=True, exist_ok=True)
        paths = []
        # 1 de cada N videos en estilo pizarra (doodle) para dar variedad (rotacion.yaml -> doodle_cada)
        every = int(rot.get("doodle_cada", {}).get(fmt, 0) or 0)
        n_doodle = n // every if every else 0
        plan_batches = []
        if rot.get("estilo_visual", "auto") == "auto" and fmt in ("facts", "explainer"):
            n_doodle = 0  # Claude elige el estilo según el tema (y los pesos aprendidos)
            plan_batches.append(("auto", n))
            n = 0
        if n_doodle:  # mitad pizarra, mitad neón
            if n_doodle - n_doodle // 2:
                plan_batches.append(("doodle", n_doodle - n_doodle // 2))
            if n_doodle // 2:
                plan_batches.append(("neon", n_doodle // 2))
        if n - n_doodle > 0:
            plan_batches.append((None, n - n_doodle))
        for estilo, total_k in plan_batches:
          remaining = total_k
          while remaining > 0:
            k = min(batch, remaining)
            log.info("Escribiendo %d guiones de %s%s con Claude…", k, fmt, f" ({estilo})" if estilo else "")
            scripts = write_scripts(project.root, fmt, k, project.root / EXAMPLES[fmt],
                                    rot.get("temas", {}).get(fmt, []), used_topics(project),
                                    universe=project.config_dir / "universo.yaml" if fmt == "story" else None,
                                    episodes=project.root / "data" / "episodios.json" if fmt == "story" else None,
                                    logger=log, estilo=estilo)
            for sc in scripts:
                p = dest / f"{sc['id']}.json"
                p.write_text(json.dumps(sc, indent=1, ensure_ascii=False), encoding="utf-8")
                paths.append(p)
            remaining -= max(k, len(scripts))
        out[fmt] = paths
    return out


def refill_quiz_bank(project: Project, log, minimum: int = 12) -> None:
    from formats.quiz.quiz import HERE as QHERE, load_bank
    from studio_core.llm.writer import write_quiz_questions

    used_f = project.root / "data" / "quiz_used.json"
    used = set(json.loads(used_f.read_text(encoding="utf-8"))) if used_f.exists() else set()
    left = [q for q in load_bank() if q["id"] not in used]
    if len(left) >= minimum:
        return
    log.info("Quedan %d preguntas sin usar; pido 30 nuevas a Claude.", len(left))
    bank_f = QHERE / "banco.json"
    new = write_quiz_questions(project.root, 30, bank_f, logger=log)
    data = json.loads(bank_f.read_text(encoding="utf-8"))
    ids = {q["id"] for q in data["preguntas"]}
    for i, q in enumerate(new):
        q["id"] = q.get("id") if q.get("id") not in ids else f"auto_{date.today():%Y%m%d}_{i}"
        data["preguntas"].append(q)
    bank_f.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ ciclos
def weekly_cycle(project: Project, log) -> None:
    if _paused(project):
        log.info("Piloto automático en pausa (/reanudar en Telegram).")
        return
    plan = plan_week(project)
    api.send_text(f"🗓️ Empieza el ciclo semanal: {', '.join(f'{v} {k}' for k, v in plan.items())}.")
    if not claude_cli.available():
        api.send_text("⚠️ No encontré Claude Code (`claude`). Solo haré quizzes del banco esta semana.")
        scripts = {}
    else:
        scripts = _safe("Escribir guiones con Claude", write_week_scripts, log, project, plan, log) or {}
        _safe("Rellenar banco del quiz", refill_quiz_bank, log, project, log)
    made = 0
    # Quizzes (del banco), rotando plantilla
    from formats.quiz.quiz import plan_quiz, render_quiz

    rot = load_yaml(project.config_dir / "rotacion.yaml")
    tpls = rot.get("plantillas", {}).get("quiz", ["classic", "neon", "bold"])
    for i in range(plan.get("quiz", 0)):
        def _one(i=i):
            qz, rep = plan_quiz(project, logger=log)
            meta = render_quiz(project, qz, tpls[i % len(tpls)], logger=log)
            meta["viral_engine"] = rep
            return meta
        meta = _safe(f"Quiz {i + 1}", _one, log)
        if meta:
            _to_review(project, meta, log)
            made += 1
    # Formatos narrados
    for fmt, paths in scripts.items():
        mod = importlib.import_module(FORMAT_MODULES[fmt])
        for p in paths:
            def _one(p=p):
                return mod.produce(project, json.loads(p.read_text(encoding="utf-8")), logger=log)
            meta = _safe(f"{fmt}: {p.stem}", _one, log)
            if meta:
                _to_review(project, meta, log)
                made += 1
    api.send_text(f"✅ Ciclo semanal listo: {made} videos esperando tu aprobación. Escribe <b>súbelos</b> para "
                  "aprobar todo, o revisa uno por uno.")


def daily_cycle(project: Project, log) -> None:
    if _paused(project):
        log.info("Piloto automático en pausa.")
        return
    db = _db(project)
    # 1) Clips de campañas activas
    from formats.clips.clips import active_campaigns, produce_clips

    done_f = project.root / "data" / "clips_hechos.json"
    done = set(json.loads(done_f.read_text(encoding="utf-8"))) if done_f.exists() else set()
    for c in active_campaigns(project):
        for url in c.get("fuentes", []):
            if url in done:
                continue
            metas = _safe(f"Clips de {c['nombre']}", produce_clips, log, project, url, log)
            for m in metas or []:
                _to_review(project, m, log)
            if metas is not None:
                done.add(url)
                done_f.write_text(json.dumps(sorted(done), indent=1), encoding="utf-8")
    # 2) Pedidos /nuevo y "rehacer"
    for req in db.open_requests():
        fmt, tema = req["formato"], req["tema"] or ""
        meta = _safe(f"Pedido #{req['id']} ({fmt})", _make_request, log, project, fmt, tema, log)
        if meta:
            _to_review(project, meta, log)
            db.close_request(req["id"])
        else:
            db.close_request(req["id"], "error")
    # 3) Los domingos, pedir números de TikTok/Instagram
    if date.today().weekday() == 6:
        from studio_core.metrics.report import ask_manual_numbers

        _safe("Pedir métricas", ask_manual_numbers, log, project)


def _make_request(project: Project, fmt: str, tema: str, log) -> dict | None:
    from formats.quiz.quiz import plan_quiz, render_quiz

    if fmt == "quiz":
        cat = tema.split()[0].lower() if tema and not tema.startswith("rehacer:") else None
        qz, rep = plan_quiz(project, categoria=cat, logger=log)
        meta = render_quiz(project, qz, random.choice(["classic", "neon", "bold"]), logger=log)
        meta["viral_engine"] = rep
        return meta
    if fmt == "clips":
        return None
    from studio_core.llm.writer import write_scripts

    rot = load_yaml(project.config_dir / "rotacion.yaml")
    topics = [tema] if tema and not tema.startswith("rehacer:") else rot.get("temas", {}).get(fmt, [])
    sc = write_scripts(project.root, fmt, 1, project.root / EXAMPLES[fmt], topics, used_topics(project),
                       universe=project.config_dir / "universo.yaml" if fmt == "story" else None,
                       episodes=project.root / "data" / "episodios.json" if fmt == "story" else None, logger=log)[0]
    mod = importlib.import_module(FORMAT_MODULES[fmt])
    return mod.produce(project, sc, logger=log)
