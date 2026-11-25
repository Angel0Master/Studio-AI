"""Instagram Reels con la Instagram Graph API. Se activa con publicacion.apis.instagram: true.

Usa la subida "resumable" (rupload.facebook.com): el video se sube directo desde tu PC, así que
NO hace falta ponerlo en una URL pública. Si tu app no tuviera esa opción, el plan B es
`video_url` con un enlace público temporal (ver docs/instagram_api.md).

secrets/instagram.json: {"ig_user_id": "...", "access_token": "<token de larga duración>",
                         "app_id": "...", "app_secret": "...", "expires_at": 0}
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com/v21.0"


def _secrets(project) -> dict:
    f = project.root / "secrets" / "instagram.json"
    if not f.exists():
        raise FileNotFoundError("Falta secrets/instagram.json (ver docs/instagram_api.md).")
    s = json.loads(f.read_text(encoding="utf-8"))
    # Los tokens de larga duración duran 60 días: renovar si faltan menos de 10.
    if s.get("app_id") and s.get("expires_at") and time.time() > s["expires_at"] - 10 * 86400:
        r = requests.get(f"{GRAPH}/oauth/access_token", params={
            "grant_type": "fb_exchange_token", "client_id": s["app_id"], "client_secret": s["app_secret"],
            "fb_exchange_token": s["access_token"]}, timeout=30).json()
        if "access_token" in r:
            s.update(access_token=r["access_token"], expires_at=time.time() + int(r.get("expires_in", 5184000)))
            f.write_text(json.dumps(s, indent=1), encoding="utf-8")
    return s


def upload(project, video_path: str, meta: dict) -> str:
    s = _secrets(project)
    tok, uid = s["access_token"], s["ig_user_id"]
    caption = meta.get("plataformas", {}).get("instagram", {}).get("caption", "")[:2200]
    # 1) Crear contenedor con subida resumable
    r = requests.post(f"{GRAPH}/{uid}/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption, "share_to_feed": "true",
        "access_token": tok}, timeout=60).json()
    if "id" not in r:
        raise RuntimeError(f"Instagram (crear contenedor): {r}")
    cid, uri = r["id"], r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{r['id']}"
    # 2) Subir el archivo
    size = Path(video_path).stat().st_size
    with open(video_path, "rb") as f:
        up = requests.post(uri, data=f, timeout=600, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
    if up.status_code != 200:
        raise RuntimeError(f"Instagram (subida): HTTP {up.status_code} {up.text[:200]}")
    # 3) Esperar procesamiento
    for _ in range(60):
        st = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code,status", "access_token": tok},
                          timeout=30).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram no pudo procesar el video: {st.get('status')}")
        time.sleep(5)
    # 4) Publicar
    pub = requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok},
                        timeout=60).json()
    if "id" not in pub:
        raise RuntimeError(f"Instagram (publicar): {pub}")
    link = requests.get(f"{GRAPH}/{pub['id']}", params={"fields": "permalink", "access_token": tok},
                        timeout=30).json().get("permalink", f"instagram:{pub['id']}")
    return link
