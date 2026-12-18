"""Publicación en YouTube con la YouTube Data API v3 (OAuth de escritorio).

- secrets/client_secret.json: lo descargas de Google Cloud (ver docs/youtube_api.md).
- secrets/youtube_token.json: se crea solo la primera vez (se abre el navegador) y se renueva solo.
- Sube como privado con `publishAt` (YouTube lo hace público a la hora exacta, aunque tu PC esté apagada).
- Marca el contenido sintético (status.containsSyntheticMedia).
- Controla la cuota diaria: subir cuesta ~1,600 unidades de 10,000 → máx. 6 subidas al día.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
UPLOAD_COST, DAILY_QUOTA = 1600, 10000


class QuotaExceeded(RuntimeError):
    pass


def _creds(secrets_dir: Path):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    token_f, client_f = secrets_dir / "youtube_token.json", secrets_dir / "client_secret.json"
    creds = Credentials.from_authorized_user_file(str(token_f), SCOPES) if token_f.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())  # el token se renueva solo
    if not creds or not creds.valid:
        if not client_f.exists():
            raise FileNotFoundError("Falta secrets/client_secret.json (ver docs/youtube_api.md).")
        flow = InstalledAppFlow.from_client_secrets_file(str(client_f), SCOPES)
        creds = flow.run_local_server(port=0)  # abre el navegador una sola vez
    token_f.write_text(creds.to_json(), encoding="utf-8")
    return creds


def service(secrets_dir: Path, api: str = "youtube", version: str = "v3"):
    from googleapiclient.discovery import build

    return build(api, version, credentials=_creds(secrets_dir), cache_discovery=False)


def _quota_check(db) -> None:
    key = f"yt_quota_{date.today().isoformat()}"
    used = int(db.setting(key, "0"))
    if used + UPLOAD_COST > DAILY_QUOTA:
        raise QuotaExceeded(f"Cuota de YouTube de hoy agotada ({used}/{DAILY_QUOTA}). Se sube mañana.")


def _quota_add(db, units: int) -> None:
    key = f"yt_quota_{date.today().isoformat()}"
    db.set_setting(key, str(int(db.setting(key, "0")) + units))


def upload(db, secrets_dir: Path, video_path: str, meta: dict, publish_at: str | None) -> str:
    """Sube el video. Devuelve el enlace."""
    from googleapiclient.http import MediaFileUpload

    _quota_check(db)
    yt = meta.get("plataformas", {}).get("youtube", {})
    body = {
        "snippet": {
            "title": yt.get("titulo", meta["id"])[:100],
            "description": yt.get("descripcion", "")[:4900],
            "tags": [t.lstrip("#") for t in meta.get("plataformas", {}).get("hashtags", [])][:15],
            "categoryId": "27",  # Education
            "defaultLanguage": "en", "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": "private" if publish_at else "public",
            "selfDeclaredMadeForKids": False,          # público general (no "Made for Kids")
            "containsSyntheticMedia": bool(yt.get("contenido_sintetico", True)),
            "embeddable": True,
        },
    }
    if publish_at:
        dt = datetime.fromisoformat(publish_at).astimezone(timezone.utc)
        if dt > datetime.now(timezone.utc):
            body["status"]["publishAt"] = dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        else:
            body["status"]["privacyStatus"] = "public"
    yt_s = service(secrets_dir)
    req = yt_s.videos().insert(part="snippet,status", body=body,
                               media_body=MediaFileUpload(video_path, mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    _quota_add(db, UPLOAD_COST)
    vid = resp["id"]
    portada = meta.get("portada")
    if portada and Path(portada).exists():
        try:
            yt_s.thumbnails().set(videoId=vid, media_body=MediaFileUpload(portada, mimetype="image/jpeg")).execute()
        except Exception:  # noqa: BLE001
            pass
    pinned = meta.get("plataformas", {}).get("comentario_fijado")
    if pinned:  # el comentario fijado se publica tú mismo desde el celular (la API no permite fijarlo)
        meta["_comentario_pendiente"] = pinned
    return f"https://youtube.com/shorts/{vid}"
