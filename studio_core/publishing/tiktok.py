"""TikTok Content Posting API (Direct Post). Se activa con publicacion.apis.tiktok: true en marca.yaml.

Requisitos (ver docs/tiktok_api.md):
- App en TikTok for Developers con "Content Posting API" y el scope video.publish.
- secrets/tiktok.json: {"client_key": "...", "client_secret": "...", "access_token": "...",
                        "refresh_token": "...", "expires_at": 0}
  Lo crea `python main.py tiktok-login`.
- Mientras la app no esté auditada por TikTok, los videos solo se pueden publicar como privados (SELF_ONLY).
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

API = "https://open.tiktokapis.com/v2"
AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
CHUNK = 10 * 1024 * 1024


def _secrets(project) -> Path:
    return project.root / "secrets" / "tiktok.json"


def _token(project) -> str:
    f = _secrets(project)
    if not f.exists():
        raise FileNotFoundError("Falta secrets/tiktok.json. Ejecuta: python main.py tiktok-login")
    s = json.loads(f.read_text(encoding="utf-8"))
    if time.time() > s.get("expires_at", 0) - 300:  # renovar el token
        r = requests.post(f"{API}/oauth/token/", data={
            "client_key": s["client_key"], "client_secret": s["client_secret"],
            "grant_type": "refresh_token", "refresh_token": s["refresh_token"]}, timeout=30).json()
        if "access_token" not in r:
            raise RuntimeError(f"TikTok no renovó el token: {r}")
        s.update(access_token=r["access_token"], refresh_token=r.get("refresh_token", s["refresh_token"]),
                 expires_at=time.time() + int(r.get("expires_in", 86400)))
        f.write_text(json.dumps(s, indent=1), encoding="utf-8")
    return s["access_token"]


def login(project, client_key: str, client_secret: str, redirect_uri: str) -> None:
    """Flujo OAuth: abre el navegador, tú autorizas y pegas aquí (en tu terminal) el `code` de la URL."""
    import webbrowser

    params = {"client_key": client_key, "scope": "user.info.basic,video.publish", "response_type": "code",
              "redirect_uri": redirect_uri, "state": "mastamind"}
    webbrowser.open(AUTH_URL + "?" + urlencode(params))
    code = input("Pega aquí el valor de 'code' de la dirección a la que te llevó TikTok: ").strip()
    r = requests.post(f"{API}/oauth/token/", data={
        "client_key": client_key, "client_secret": client_secret, "code": code,
        "grant_type": "authorization_code", "redirect_uri": redirect_uri}, timeout=30).json()
    if "access_token" not in r:
        raise RuntimeError(f"TikTok rechazó el código: {r}")
    _secrets(project).write_text(json.dumps({
        "client_key": client_key, "client_secret": client_secret, "access_token": r["access_token"],
        "refresh_token": r["refresh_token"], "expires_at": time.time() + int(r.get("expires_in", 86400))}, indent=1), encoding="utf-8")


def upload(project, video_path: str, meta: dict) -> str:
    tok = _token(project)
    h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}
    info = requests.post(f"{API}/post/publish/creator_info/query/", headers=h, timeout=30).json()
    levels = info.get("data", {}).get("privacy_level_options", ["SELF_ONLY"])
    privacy = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0]
    size = Path(video_path).stat().st_size
    n = max(1, math.floor(size / CHUNK)) if size > CHUNK else 1
    chunk = size if n == 1 else CHUNK
    body = {
        "post_info": {"title": meta.get("plataformas", {}).get("tiktok", {}).get("caption", "")[:2200],
                      "privacy_level": privacy, "disable_comment": False, "disable_duet": False,
                      "disable_stitch": False, "is_aigc": True},  # etiqueta de contenido generado por IA
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": n},
    }
    r = requests.post(f"{API}/post/publish/video/init/", headers=h, json=body, timeout=60).json()
    if r.get("error", {}).get("code", "ok") != "ok":
        raise RuntimeError(f"TikTok init: {r['error']}")
    up_url, pub_id = r["data"]["upload_url"], r["data"]["publish_id"]
    with open(video_path, "rb") as f:
        for i in range(n):
            start = i * chunk
            data = f.read(chunk if i < n - 1 else size - start)
            end = start + len(data) - 1
            rr = requests.put(up_url, data=data, timeout=300, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(data)),
                "Content-Range": f"bytes {start}-{end}/{size}"})
            if rr.status_code not in (200, 201, 206):
                raise RuntimeError(f"TikTok subida: HTTP {rr.status_code} {rr.text[:200]}")
    for _ in range(60):  # esperar a que TikTok procese
        st = requests.post(f"{API}/post/publish/status/fetch/", headers=h, json={"publish_id": pub_id},
                           timeout=30).json().get("data", {})
        if st.get("status") in ("PUBLISH_COMPLETE", "FAILED"):
            if st["status"] == "FAILED":
                raise RuntimeError(f"TikTok falló al publicar: {st.get('fail_reason')}")
            break
        time.sleep(5)
    return f"tiktok:{pub_id}" + ("" if privacy == "PUBLIC_TO_EVERYONE" else " (privado hasta la auditoría)")
