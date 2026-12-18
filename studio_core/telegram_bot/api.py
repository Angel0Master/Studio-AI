"""Envío directo a Telegram (sin el bot corriendo): avisos, errores y videos para revisión.
Usa la Bot API por HTTPS. Se puede llamar desde cualquier script (ciclo semanal, render)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import requests

MAX_VIDEO_MB = 49  # límite de la Bot API para subir archivos


def _cfg():
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    return (tok, chat) if tok and chat else (None, None)


def configured() -> bool:
    return all(_cfg())


def _call(method: str, data: dict, files: dict | None = None) -> dict:
    tok, _ = _cfg()
    r = requests.post(f"https://api.telegram.org/bot{tok}/{method}", data=data, files=files, timeout=300)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method}: {j.get('description')}")
    return j["result"]


def send_text(text: str, markup: dict | None = None) -> dict | None:
    tok, chat = _cfg()
    if not tok:
        return None
    data = {"chat_id": chat, "text": text[:4096], "parse_mode": "HTML", "disable_web_page_preview": True}
    if markup:
        data["reply_markup"] = json.dumps(markup)
    return _call("sendMessage", data)


def send_video(path: str | Path, caption: str = "", markup: dict | None = None) -> dict | None:
    tok, chat = _cfg()
    if not tok:
        return None
    path = Path(path)
    data = {"chat_id": chat, "caption": caption[:1024], "parse_mode": "HTML", "supports_streaming": True}
    if markup:
        data["reply_markup"] = json.dumps(markup)
    if path.stat().st_size / 1e6 > MAX_VIDEO_MB - 4:
        path = _preview(path)  # vista previa ligera (720p) solo para revisar en el celular
        if path.stat().st_size / 1e6 > MAX_VIDEO_MB:
            data["text"] = caption + f"\n\n(El video es muy pesado para Telegram; está en {path})"
            data.pop("caption")
            return _call("sendMessage", data)
    with open(path, "rb") as f:
        return _call("sendVideo", data, files={"video": (path.name, f, "video/mp4")})


def send_photo(path: str | Path, caption: str = "") -> dict | None:
    tok, chat = _cfg()
    if not tok:
        return None
    path = Path(path)
    if not path.exists():
        return None
    data = {"chat_id": chat, "caption": caption[:1024], "parse_mode": "HTML"}
    with open(path, "rb") as f:
        return _call("sendPhoto", data, files={"photo": (path.name, f, "image/jpeg")})


def _preview(path: Path) -> Path:
    import subprocess

    out = path.with_name(path.stem + "_preview.mp4")
    if not out.exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-vf", "scale=720:1280",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-maxrate", "3M", "-bufsize", "6M",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)], check=True)
    return out


# ------------------------------------------------------------------ revisión
def review_markup(vid: str) -> dict:
    return {"inline_keyboard": [
        [{"text": "✅ Aprobar", "callback_data": f"a|{vid}"}, {"text": "❌ Rechazar", "callback_data": f"r|{vid}"}],
        [{"text": "🔁 Rehacer", "callback_data": f"h|{vid}"}, {"text": "✏️ Cambiar título", "callback_data": f"t|{vid}"}],
    ]}


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def review_caption(v: dict) -> str:
    m = v["meta"]
    pf = m.get("plataformas", {})
    ve = m.get("viral_engine", {})
    return (f"🎬 <b>{_esc(m.get('formato', '').upper())}</b> · {m.get('duracion', '?')} s · plantilla "
            f"{_esc(m.get('plantilla', '-'))}\n"
            f"🪝 Gancho ({_esc(m.get('gancho_tipo', '-'))}): <i>{_esc(m.get('gancho', ''))}</i>\n"
            f"📈 Viral engine: {ve.get('puntaje', '-')}/10\n"
            f"▶️ Título: <b>{_esc(v.get('titulo', ''))}</b>\n"
            f"🎵 TikTok: {_esc(pf.get('tiktok', {}).get('caption', ''))}\n"
            f"🆔 <code>{_esc(v['id'])}</code>")


def send_for_review(db, vid: str) -> int | None:
    """Manda un video pendiente a Telegram con los 4 botones y su portada automática. Devuelve el id del mensaje."""
    v = db.get(vid)
    if not v or not configured():
        return None
    res = send_video(v["archivo"], review_caption(v), review_markup(vid))
    if res:
        db.set_msg(vid, res["message_id"])
        portada = (v.get("meta") or {}).get("portada")
        if portada:
            try:
                pf = (v.get("meta") or {}).get("plataformas", {})
                ab = "\n".join(f"• {x['titulo']} ({x['puntaje']}/10)" for x in pf.get("titulos_ab", [])[:3])
                cap = f"🖼️ <b>Portada automática</b> · <code>{_esc(vid)}</code>" + (f"\n\n<b>Títulos A/B:</b>\n{_esc(ab)}" if ab else "")
                send_photo(portada, cap)
            except Exception:  # noqa: BLE001
                pass
        return res["message_id"]
    return None


def notify_error(what: str, err: Exception | str) -> None:
    """Aviso de error en palabras simples."""
    msg = str(err)
    simple = "Algo salió mal."
    low = msg.lower()
    if "no space" in low or "disk" in low:
        simple = "El disco está lleno. Borra videos viejos de la carpeta output."
    elif "ffmpeg" in low:
        simple = "Falló el programa que arma el video (ffmpeg). Puede ser un clip dañado; se reintentará."
    elif "429" in low or "limit" in low:
        simple = "Un servicio pidió esperar por exceso de uso. Se reintentará más tarde."
    elif "connection" in low or "timeout" in low or "network" in low:
        simple = "No hubo internet o un servicio no respondió. Se reintentará."
    elif "claude" in low:
        simple = "Claude no respondió (¿sesión cerrada o límite de Claude Pro?). Se reintentará más tarde."
    try:
        send_text(f"⚠️ <b>{_esc(what)}</b>\n{simple}\n\n<code>{_esc(msg[-500:])}</code>")
    except Exception:  # noqa: BLE001
        pass
