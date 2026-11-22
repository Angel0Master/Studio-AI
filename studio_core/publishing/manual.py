"""Publicación asistida (TikTok / Instagram mientras sus APIs no estén aprobadas):
a la hora programada el bot te manda el video y, aparte, el caption listo para copiar."""
from __future__ import annotations

from ..telegram_bot import api

TIPS = {
    "tiktok": "💡 En TikTok puedes agregar un <b>sonido en tendencia</b> a volumen muy bajo (≈5 %) "
              "debajo de la voz. Marca \"Contenido generado por IA\" en los ajustes de la publicación.",
    "instagram": "💡 En Instagram elige una portada atractiva (se ve en tu perfil) y activa la etiqueta de IA "
                 "si te la pide.",
}


def send_manual(platform: str, video_path: str, meta: dict) -> str:
    pf = meta.get("plataformas", {})
    caption = pf.get(platform, {}).get("caption", "")
    api.send_video(video_path, f"⏰ Hora de publicar en <b>{platform.upper()}</b> — {meta.get('id')}")
    api.send_text(caption)  # mensaje aparte: mantener pulsado → copiar
    pinned = pf.get("comentario_fijado")
    if pinned:
        api.send_text(f"📌 Comentario para fijar:\n{pinned}")
    api.send_text(TIPS.get(platform, ""))
    return "manual"
