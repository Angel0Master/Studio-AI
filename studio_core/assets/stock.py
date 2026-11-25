"""Búsqueda y descarga de material de stock con licencia verificable.

Proveedores (en orden de preferencia, según qué claves existan en .env):
  - pixabay    (PIXABAY_API_KEY)  licencia Pixabay: uso comercial, sin atribución
  - pexels     (PEXELS_API_KEY)   licencia Pexels: uso comercial, sin atribución
  - wikimedia  (sin clave)        SOLO dominio público, CC0 o CC BY (con atribución)

Cada descarga se registra en assets_log.csv y en data/stock_used.json para no
repetir el mismo clip en videos distintos.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

UA = "StudioStockFetcher/0.1 (automated, low-volume; python-requests)"
ALLOWED_WIKI = re.compile(r"^(public domain|pd\b|cc0|cc[- ]by \d)", re.I)  # sin SA, sin NC, sin ND


class RateLimited(Exception):
    pass


@dataclass
class StockItem:
    path: str
    kind: str          # video | photo
    source: str
    license: str
    author: str
    url: str
    item_id: str


class StockLibrary:
    def __init__(self, cache_dir: str | Path, used_file: str | Path, log_fn=None, logger=None):
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.used_file = Path(used_file)
        self.used: dict = json.loads(self.used_file.read_text(encoding="utf-8")) if self.used_file.exists() else {}
        self.log_fn, self.logger = log_fn, logger
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.blocked: set[str] = set()

    # ------------------------------------------------------------ público
    def get(self, query: str, kind: str = "video", used_in: str = "", allow_reuse: bool = False) -> StockItem | None:
        providers = []
        if os.environ.get("PIXABAY_API_KEY"):
            providers.append(self._pixabay)
        if os.environ.get("PEXELS_API_KEY"):
            providers.append(self._pexels)
        providers.append(self._wikimedia)
        for prov in providers:
            if prov.__name__ in self.blocked:
                continue
            try:
                for cand in prov(query, kind):
                    if cand["id"] in self.used and not allow_reuse:
                        continue
                    item = self._download(cand, kind)
                    if item:
                        self._mark(item, used_in)
                        return item
            except RateLimited:
                self.blocked.add(prov.__name__)  # no insistir con este proveedor en este video
                msg = f"Stock: {prov.__name__} pidió esperar (límite de uso); lo salto en este video."
                (self.logger.warning(msg) if self.logger else print(msg))
            except Exception as e:  # noqa: BLE001
                if not self.logger:
                    print(f"[stock] {prov.__name__} falló para '{query}': {e}")
                else:
                    self.logger.warning("Stock %s falló para '%s': %s", prov.__name__, query, e)
        return None

    def get_any(self, query: str, prefer: str = "video", used_in: str = "") -> StockItem | None:
        """Intenta video y foto, y si no hay nada, búsquedas más simples
        ("airliner parked apron" -> "airliner parked" -> "airliner")."""
        kinds = [prefer, "photo" if prefer == "video" else "video"]
        for q in simplify_queries(query):
            for kind in kinds:
                item = self.get(q, kind, used_in=used_in)
                if item:
                    return item
        return None

    # ------------------------------------------------------------ proveedores
    def _wikimedia(self, query: str, kind: str):
        ftype = "video" if kind == "video" else "bitmap"
        params = {
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
            "gsrsearch": f"{query} filetype:{ftype}", "gsrlimit": 25,
        }
        if kind == "video":
            params.update(prop="videoinfo", viprop="url|size|mime|extmetadata|derivatives")
        else:
            params.update(prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1280)
        r = self._get("https://commons.wikimedia.org/w/api.php", params=params)
        pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for p in pages:
            info = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            lic = meta.get("LicenseShortName", {}).get("value", "")
            if not ALLOWED_WIKI.match(lic.strip()):
                continue
            author = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()[:120]
            if kind == "video":
                if info.get("duration", 0) and not 4 <= info["duration"] <= 240:
                    continue  # ni muy cortos ni muy largos (descargas pesadas)
                derivs = [d for d in info.get("derivatives", []) if d.get("transcodekey", "").endswith(".webm")
                          and d.get("height", 0) and 700 <= d["height"] <= 1080]
                derivs.sort(key=lambda d: d.get("height", 0))  # 720p basta y pesa menos
                url = derivs[0]["src"] if derivs else (info["url"] if info.get("size", 0) < 60e6 else None)
            else:
                if info.get("width", 0) < 1000:
                    continue
                # Wikimedia pide usar miniaturas en tamaños estándar (1280 px basta para el fondo).
                url = (info.get("thumburl") or info.get("url") or "").replace("//thumb.wikimedia.org/",
                                                                             "//upload.wikimedia.org/")
            if not url:
                continue
            yield {"id": f"wikimedia:{p['pageid']}", "url": url, "page": info.get("descriptionurl", ""),
                   "license": lic, "author": author or "Wikimedia Commons contributor", "source": "Wikimedia Commons"}

    def _pixabay(self, query: str, kind: str):
        key = os.environ["PIXABAY_API_KEY"]
        if kind == "video":
            r = self.s.get("https://pixabay.com/api/videos/", params={"key": key, "q": query, "per_page": 20,
                                                                      "safesearch": "true"}, timeout=30)
            r.raise_for_status()
            for h in r.json().get("hits", []):
                v = h["videos"].get("large") or h["videos"].get("medium")
                if v and v.get("url"):
                    yield {"id": f"pixabay:{h['id']}", "url": v["url"], "page": h["pageURL"],
                           "license": "Pixabay Content License", "author": h.get("user", ""), "source": "Pixabay"}
        else:
            r = self.s.get("https://pixabay.com/api/", params={"key": key, "q": query, "per_page": 20,
                                                               "image_type": "photo", "safesearch": "true"},
                           timeout=30)
            r.raise_for_status()
            for h in r.json().get("hits", []):
                yield {"id": f"pixabay:{h['id']}", "url": h["largeImageURL"], "page": h["pageURL"],
                       "license": "Pixabay Content License", "author": h.get("user", ""), "source": "Pixabay"}

    def _pexels(self, query: str, kind: str):
        hdr = {"Authorization": os.environ["PEXELS_API_KEY"]}
        if kind == "video":
            r = self.s.get("https://api.pexels.com/videos/search", headers=hdr,
                           params={"query": query, "orientation": "portrait", "per_page": 15}, timeout=30)
            r.raise_for_status()
            for v in r.json().get("videos", []):
                files = [f for f in v["video_files"] if f.get("height") and 1280 <= f["height"] <= 2160]
                files.sort(key=lambda f: abs(f["height"] - 1920))
                if files:
                    yield {"id": f"pexels:{v['id']}", "url": files[0]["link"], "page": v["url"],
                           "license": "Pexels License", "author": v["user"]["name"], "source": "Pexels"}
        else:
            r = self.s.get("https://api.pexels.com/v1/search", headers=hdr,
                           params={"query": query, "orientation": "portrait", "per_page": 15}, timeout=30)
            r.raise_for_status()
            for ph in r.json().get("photos", []):
                yield {"id": f"pexels:{ph['id']}", "url": ph["src"]["large2x"], "page": ph["url"],
                       "license": "Pexels License", "author": ph["photographer"], "source": "Pexels"}

    # ------------------------------------------------------------ interno
    def _get(self, url: str, **kw) -> requests.Response:
        """GET con reintentos si el servidor pide esperar (429/503)."""
        for attempt in range(3):
            if "api.php" in url:  # Wikimedia pide no saturar su API
                wait = 1.5 - (time.time() - getattr(self, "_last_api", 0))
                if wait > 0:
                    time.sleep(wait)
                self._last_api = time.time()
            r = self.s.get(url, timeout=60, **kw)
            if r.status_code in (429, 503):
                wait = float(r.headers.get("Retry-After", 0) or 0) or 2 ** attempt * 2
                time.sleep(min(wait, 10))
                continue
            r.raise_for_status()
            return r
        raise RateLimited(url)

    def _download(self, cand: dict, kind: str) -> StockItem | None:
        safe = re.sub(r"[^a-z0-9]+", "_", cand["id"].lower())
        ext = Path(cand["url"].split("?")[0]).suffix.lower() or (".mp4" if kind == "video" else ".jpg")
        dest = self.cache / f"{safe}{ext}"
        if not dest.exists():
            time.sleep(0.5)
            with self._get(cand["url"], stream=True) as r:
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                tmp.rename(dest)
        if kind == "video" and not _has_video(dest):
            return None
        return StockItem(str(dest), kind, cand["source"], cand["license"], cand["author"], cand["page"], cand["id"])

    def _mark(self, item: StockItem, used_in: str) -> None:
        self.used.setdefault(item.item_id, []).append(used_in)
        self.used_file.parent.mkdir(parents=True, exist_ok=True)
        self.used_file.write_text(json.dumps(self.used, indent=1), encoding="utf-8")
        if self.log_fn:
            self.log_fn(item, used_in)


def _has_video(path: Path) -> bool:
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return p.returncode == 0 and bool(p.stdout.strip())


STOP = {"a", "an", "the", "of", "on", "in", "at", "with", "and", "for", "to"}


def simplify_queries(query: str) -> list[str]:
    words = [w for w in query.split() if w.lower() not in STOP]
    out = [query]
    for n in range(len(words) - 1, 0, -1):
        q = " ".join(words[:n])
        if q not in out:
            out.append(q)
    return out


def credit_line(item: StockItem) -> str:
    """Texto de atribución para la descripción (obligatorio en CC BY)."""
    return f"{item.source}: {item.author} — {item.license} — {item.url}"


__all__ = ["StockLibrary", "StockItem", "credit_line", "asdict"]
