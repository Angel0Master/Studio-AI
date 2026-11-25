"""ai_studio_en (MastaMind) — punto de entrada.

    python main.py demo [--estilo bold_pop|clean_line|neon_single]
    python main.py quiz [--plantilla classic|neon|bold] [--categoria science]
    python main.py video facts animal_superpowers   # explainer | facts | kids_friendly
    python main.py clips [url]     # clips de campañas autorizadas
    python main.py ciclo [--diario]  # piloto automático
    python main.py voces           # muestras de las voces masculinas
    python main.py bot             # bot de Telegram (dejar corriendo)

Próximas fases agregan: ciclo, nuevo, bot, publicar, reporte.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from studio_core.config import Project  # noqa: E402
from studio_core.log import get_logger  # noqa: E402

DEMO_SCRIPT = {
    "id": "demo_fase1",
    "hook": "Why are airplanes always white?",
    "lines": [
        {"text": "*Nobody* tells you why airplanes are almost always *white*.",
         "emoji": "✈️", "broll": "airliner takeoff"},
        {"text": "Reason one: heat.", "card": "Heat", "emoji": "☀️", "broll": "airport tarmac aircraft"},
        {"text": "White paint *reflects sunlight*, so the cabin stays cooler on the ground.",
         "card": "Reflects sunlight", "emoji": "🌡️", "broll": "airliner parked apron"},
        {"text": "But here's the part *most people miss*.", "card": "But...", "emoji": "🤯",
         "broll": "airport terminal crowd"},
        {"text": "On white paint, *cracks* and *oil leaks* are much easier to spot during inspections.",
         "card": "Cracks & leaks", "emoji": "🔍", "broll": "aircraft maintenance", "sfx": "ding"},
        {"text": "And when a plane is *sold*, a white body is *quick to repaint* for the next airline.",
         "card": "Easy resale", "emoji": "💰", "broll": "airliner landing"},
        {"text": "Now you know what *nobody* tells you.", "card": "Now you know", "emoji": "🧠",
         "broll": "airplane flying clouds"},
    ],
}


def cmd_demo(args) -> None:
    from studio_core.pipeline import render_narrated

    project = Project.load(ROOT)
    log = get_logger("demo", project.logs_dir)
    script = dict(DEMO_SCRIPT, id=f"demo_fase1_{args.estilo}")
    meta = render_narrated(project, script, sub_style=args.estilo, logger=log)
    log.info("Listo: %s", json.dumps(meta, ensure_ascii=False))


def cmd_quiz(args) -> None:
    import json as _json

    from formats.quiz.quiz import plan_quiz, render_quiz
    from studio_core.viral_engine import add_to_history

    project = Project.load(ROOT)
    log = get_logger("quiz", project.logs_dir)
    quiz, report = plan_quiz(project, args.categoria, args.semilla, args.id, logger=log)
    if not report["aprobado"]:
        log.warning("El guion no llegó a %s/10 (%.1f). Se renderiza igual para revisión.", 8, report["puntaje"])
    meta = render_quiz(project, quiz, args.plantilla, logger=log)
    meta["viral_engine"] = report
    from pathlib import Path as _P
    (_P(meta["archivo"]).parent / "meta.json").write_text(_json.dumps(meta, indent=2, ensure_ascii=False),
                                                          encoding="utf-8")
    add_to_history(meta["id"], " ".join(q["pregunta"] for q in quiz["questions"]),
                   project.root / "data" / "guiones_hist.json", {"formato": "quiz"})
    _to_review(project, meta, log)


def _to_review(project, meta: dict, log) -> None:
    """Registra el video en la cola y, si Telegram está configurado, te lo manda para aprobar."""
    from studio_core.queue_db import QueueDB
    from studio_core.telegram_bot import api

    db = QueueDB(project.root / "data" / "studio.db")
    db.add_video(meta)
    if api.configured():
        try:
            api.send_for_review(db, meta["id"])
            log.info("Enviado a Telegram para aprobación.")
        except Exception as e:  # noqa: BLE001
            log.warning("No se pudo enviar a Telegram: %s", e)
    else:
        log.info("Telegram no configurado (.env): el video quedó en la cola como pendiente.")


def cmd_bot(args) -> None:
    from studio_core.queue_db import QueueDB
    from studio_core.telegram_bot.bot import StudioBot

    project = Project.load(ROOT)
    log = get_logger("bot", project.logs_dir)
    pub = project.brand.get("publicacion", {}).get("plataformas", ["youtube", "tiktok", "instagram"])
    try:
        from studio_core.publishing.dispatcher import make_publisher
        publish_fn = make_publisher(project, log)
    except ImportError:
        publish_fn = None
    StudioBot(QueueDB(project.root / "data" / "studio.db"), pub, publish_fn, logger=log, project=project).run()


def cmd_explainer(args) -> None:
    from formats.explainer.explainer import load_script, produce

    project = Project.load(ROOT)
    log = get_logger("explainer", project.logs_dir)
    meta = produce(project, load_script(args.guion), args.estilo, logger=log)
    log.info("Listo: %s (%ss) puntaje=%s", meta["archivo"], meta["duracion"], meta["viral_engine"]["puntaje"])
    _to_review(project, meta, log)


FORMAT_MODULES = {"explainer": "formats.explainer.explainer", "facts": "formats.facts.facts",
                  "kids_friendly": "formats.kids_friendly.kids", "story": "formats.story.story"}


def cmd_video(args) -> None:
    import importlib

    mod = importlib.import_module(FORMAT_MODULES[args.formato])
    project = Project.load(ROOT)
    log = get_logger(args.formato, project.logs_dir)
    meta = mod.produce(project, mod.load_script(args.guion), args.estilo, logger=log)
    log.info("Listo: %s (%ss) puntaje=%s", meta["archivo"], meta["duracion"], meta["viral_engine"]["puntaje"])
    _to_review(project, meta, log)


def cmd_clips(args) -> None:
    import json as _json

    from formats.clips.clips import NotAuthorized, active_campaigns, produce_clips

    project = Project.load(ROOT)
    log = get_logger("clips", project.logs_dir)
    done_f = project.root / "data" / "clips_hechos.json"
    done = set(_json.loads(done_f.read_text(encoding="utf-8"))) if done_f.exists() else set()
    urls = [args.url] if args.url else [u for c in active_campaigns(project) for u in c.get("fuentes", [])
                                        if u not in done]
    if not urls:
        log.info("No hay videos nuevos de campañas activas.")
    for url in urls:
        try:
            for meta in produce_clips(project, url, logger=log):
                _to_review(project, meta, log)
            done.add(url)
            done_f.write_text(_json.dumps(sorted(done), indent=1), encoding="utf-8")
        except NotAuthorized as e:
            log.error("RECHAZADO: %s", e)


def cmd_ciclo(args) -> None:
    import piloto

    project = Project.load(ROOT)
    log = get_logger("piloto", project.logs_dir)
    if args.diario:
        piloto.daily_cycle(project, log)
    else:
        piloto.weekly_cycle(project, log)
        from studio_core.metrics.report import send_weekly_report

        try:
            send_weekly_report(project)
        except Exception as e:  # noqa: BLE001
            log.warning("Reporte semanal: %s", e)


def cmd_youtube_login(args) -> None:
    from studio_core.publishing.youtube import service

    project = Project.load(ROOT)
    yt = service(project.root / "secrets")
    ch = yt.channels().list(part="snippet", mine=True).execute()
    name = ch["items"][0]["snippet"]["title"] if ch.get("items") else "(sin canal)"
    print(f"Conectado a YouTube. Canal: {name}")


def cmd_tiktok_login(args) -> None:
    import getpass

    from studio_core.publishing.tiktok import login

    project = Project.load(ROOT)
    key = input("Client key de tu app de TikTok: ").strip()
    secret = getpass.getpass("Client secret (no se muestra al escribir): ").strip()
    redirect = input("Redirect URI registrada en tu app: ").strip()
    login(project, key, secret, redirect)
    print("Listo: secrets/tiktok.json creado. Activa 'tiktok: true' en config/marca.yaml (publicacion.apis).")


def cmd_voces(args) -> None:
    from studio_core.voice import synthesize_lines

    project = Project.load(ROOT)
    out = project.output_dir / "muestras_voz"
    text = ["Only one percent of people can answer this.", "Think you're one of them? Let's find out."]
    for v in ["am_echo", "am_michael", "am_fenrir", "am_puck", "am_eric"]:
        n = synthesize_lines(text, out / f"{v}.wav", voice=v, speed=1.05)
        print(f"{v}: {n.wav} ({n.duration:.1f}s)")


def _version() -> str:
    """Versión del código (commit de git) y aviso si hay una más nueva sin bajar."""
    import subprocess

    try:
        h = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h %cd", "--date=format:%d/%m %H:%M"],
                           capture_output=True, text=True, timeout=5).stdout.strip()
        return h or "?"
    except Exception:  # noqa: BLE001
        return "?"


def main() -> None:
    print(f"MastaMind — versión del código: {_version()}  (si no coincide con la última, corre: git pull)")
    p = argparse.ArgumentParser(description="MastaMind — fábrica de contenido")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="video de prueba de las herramientas compartidas")
    d.add_argument("--estilo", default="bold_pop", choices=["viral_center", "bold_pop", "clean_line", "neon_single"])
    d.set_defaults(fn=cmd_demo)
    q = sub.add_parser("quiz", help="genera un video de quiz (3 preguntas)")
    q.add_argument("--plantilla", default="classic", choices=["classic", "neon", "bold"])
    q.add_argument("--categoria", default=None, help="geography, science, history, animals, food, culture")
    q.add_argument("--semilla", type=int, default=None)
    q.add_argument("--id", default=None)
    q.set_defaults(fn=cmd_quiz)
    ex = sub.add_parser("explainer", help="video explicativo animado desde un guion JSON")
    ex.add_argument("guion", help="nombre en formats/explainer/guiones (sin .json) o ruta a un .json")
    ex.add_argument("--estilo", default=None, choices=["viral_center", "bold_pop", "clean_line", "neon_single"])
    ex.set_defaults(fn=cmd_explainer)
    vd = sub.add_parser("video", help="video narrado de un formato desde su guion JSON")
    vd.add_argument("formato", choices=list(FORMAT_MODULES))
    vd.add_argument("guion", help="nombre en formats/<formato>/guiones (sin .json) o ruta a un .json")
    vd.add_argument("--estilo", default=None, choices=["viral_center", "bold_pop", "clean_line", "neon_single"])
    vd.set_defaults(fn=cmd_video)
    cl = sub.add_parser("clips", help="clips de campañas autorizadas (config/campañas.yaml)")
    cl.add_argument("url", nargs="?", default=None, help="enlace de la campaña (vacío = todas las activas)")
    cl.set_defaults(fn=cmd_clips)
    cy = sub.add_parser("ciclo", help="piloto automático: semanal (por defecto) o --diario")
    cy.add_argument("--diario", action="store_true", help="clips de campañas + pedidos /nuevo + rehacer")
    cy.set_defaults(fn=cmd_ciclo)
    sub.add_parser("voces", help="muestras de voces").set_defaults(fn=cmd_voces)
    sub.add_parser("bot", help="bot de Telegram (aprobación y publicación programada)").set_defaults(fn=cmd_bot)
    sub.add_parser("youtube-login", help="conectar tu canal de YouTube (una vez)").set_defaults(fn=cmd_youtube_login)
    sub.add_parser("tiktok-login", help="conectar TikTok (cuando tu app esté aprobada)").set_defaults(fn=cmd_tiktok_login)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
