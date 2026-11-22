"""Emojis Noto (Google; Apache 2.0 / CC BY 4.0: acreditar "Emoji by Google Noto") como stickers PNG 512x512, con caché local."""
from __future__ import annotations

from pathlib import Path

import requests

URL = "https://fonts.gstatic.com/s/e/notoemoji/latest/{code}/512.png"


def emoji_code(char: str) -> str:
    return "_".join(f"{ord(c):x}" for c in char if ord(c) not in (0xFE0F, 0x200D))


def emoji_png(char: str, cache_dir: str | Path, log_fn=None) -> Path | None:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    code = emoji_code(char)
    dest = cache_dir / f"emoji_u{code}.png"
    if dest.exists():
        return dest
    try:
        r = requests.get(URL.format(code=code), timeout=30)
        r.raise_for_status()
    except Exception:  # noqa: BLE001
        return None
    dest.write_bytes(r.content)
    if log_fn:
        log_fn(dest, "emoji", "Google Noto Emoji (fonts.gstatic.com)", "Apache 2.0 / CC BY 4.0 — acreditar: Emoji by Google Noto")
    return dest
