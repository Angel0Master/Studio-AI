"""Decide cómo publicar cada elemento programado de la cola.

YouTube: automático (API). Se sube con anticipación y `publishAt`.
TikTok / Instagram: por API si están activados en marca.yaml (publicacion.apis), si no, envío manual por Telegram.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from ..config import Project
from ..telegram_bot import api
from . import manual

LEAD = {"youtube": timedelta(hours=6)}  # YouTube se sube antes y él publica a la hora exacta


def make_publisher(project: Project, logger=None):
    secrets = project.root / "secrets"
    apis = project.brand.get("publicacion", {}).get("apis", {})

    def publish(db, item: dict) -> None:
        vid, pf = item["video_id"], item["plataforma"]
        v = db.get(vid)
        if not v:
            return
        if pf == "youtube":
            if not (secrets / "client_secret.json").exists():
                link = manual.send_manual("youtube", v["archivo"], v["meta"])
            else:
                from .youtube import upload

                link = upload(db, secrets, v["archivo"], v["meta"], item["programado_para"])
                api.send_text(f"✅ Subido a YouTube (se publica a la hora programada): {link}")
        elif pf == "tiktok" and apis.get("tiktok"):
            from .tiktok import upload as tt_upload

            link = tt_upload(project, v["archivo"], v["meta"])
        elif pf == "instagram" and apis.get("instagram"):
            from .instagram import upload as ig_upload

            link = ig_upload(project, v["archivo"], v["meta"])
        else:
            link = manual.send_manual(pf, v["archivo"], v["meta"])
        db.mark_published(vid, pf, link)
        if logger:
            logger.info("Publicado %s en %s: %s", vid, pf, link)

    return publish


def due_items(db, now: datetime | None = None) -> list[dict]:
    """Elementos que ya toca procesar, aplicando la anticipación de cada plataforma."""
    from zoneinfo import ZoneInfo

    now = now or datetime.now(ZoneInfo("America/New_York"))
    items = []
    for pf in ("youtube", "tiktok", "instagram"):
        lead = LEAD.get(pf, timedelta(0))
        items += [i for i in db.due(now + lead) if i["plataforma"] == pf]
    return items


__all__ = ["make_publisher", "due_items", "Path"]
