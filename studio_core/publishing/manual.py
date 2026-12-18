"""Publicación asistida (TikTok / Instagram mientras sus APIs no estén aprobadas):
a la hora programada el bot te manda el video y, aparte, el caption listo para copiar."""
from __future__ import annotations

from ..telegram_bot import api

TIPS = {
    "youtube": "💡 En YouTube Shorts pega el título y la descripción, y marca \"Contenido alterado o sintético\" "
               "si te lo pide.",
    "tiktok": "💡 En TikTok puedes agregar un <b>sonido en tendencia</b> a volumen muy bajo (≈5 %) "
              "debajo de la voz. Marca \"Contenido generado por IA\" en los ajustes de la publicación.",
    "instagram": "💡 En Instagram elige una portada atractiva (se ve en tu perfil) y activa la etiqueta de IA "
                 "si te la pide.",
}


def send_manual(platform: str, video_path: str, meta: dict) -> str:
    pf = meta.get("plataformas", {})
    pdata = pf.get(platform, {}) or {}
    caption = pdata.get("caption") or ""
    if not caption and platform == "youtube":
        titulo = pdata.get("titulo", "")
        desc = pdata.get("descripcion", "")
        caption = f"{titulo}\n\n{desc}".strip()
    api.send_video(video_path, f"⏰ Hora de publicar en <b>{platform.upper()}</b> — {meta.get('id')}")
    portada = meta.get("portada")
    if portada:
        api.send_photo(portada, f"🖼️ Portada lista para <b>{platform.upper()}</b> ({meta.get('id')})")
    if caption.strip():
        api.send_text(caption)  # mensaje aparte: mantener pulsado → copiar
    pinned = pf.get("comentario_fijado")
    if pinned:
        api.send_text(f"📌 Comentario para fijar:\n{pinned}")
    tip = TIPS.get(platform, "")
    if tip:
        api.send_text(tip)
    return "manual"
