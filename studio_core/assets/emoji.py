"""Stickers de emoji con caché local.

1) Microsoft Fluent Emoji 3D (licencia MIT — uso comercial; crédito "Emoji: Microsoft Fluent Emoji"):
   se ven como objetos renderizados en 3D.
2) Respaldo: Google Noto Emoji (Apache 2.0 / CC BY 4.0) si el 3D no existe para ese emoji.
"""
from __future__ import annotations

import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests

NOTO = "https://fonts.gstatic.com/s/e/notoemoji/latest/{code}/512.png"
FLUENT = "https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/assets/{folder}/{sub}{file}"
# Nombres de Fluent que no coinciden con el nombre Unicode
FLUENT_ALIASES = {"HOCHO": "Kitchen knife", "BLACK TELEPHONE": "Telephone", "MOBILE PHONE": "Mobile phone",
                  "SMILING FACE WITH OPEN MOUTH AND TIGHTLY-CLOSED EYES": "Grinning squinting face",
                  "FACE SCREAMING IN FEAR": "Face screaming in fear", "FACE WITH TEARS OF JOY": "Face with tears of joy",
                  "SHOOTING STAR": "Shooting star", "WATER WAVE": "Water wave", "SNOWFLAKE": "Snowflake"}
STYLE = "3d"  # "3d" (Fluent) o "plano" (Noto)


def emoji_code(char: str) -> str:
    return "_".join(f"{ord(c):x}" for c in char if ord(c) not in (0xFE0F, 0x200D))


def _fluent_name(char: str) -> str | None:
    base = "".join(c for c in char if ord(c) not in (0xFE0F, 0x200D))
    if len(base) != 1:
        return None  # banderas y combinaciones: usar Noto
    try:
        uname = unicodedata.name(base)
    except ValueError:
        return None
    return FLUENT_ALIASES.get(uname, uname.capitalize())


def _get(url: str) -> bytes | None:
    try:
        r = requests.get(url, timeout=30)
        if r.status_code == 200 and r.content[:4] == b"\x89PNG":
            return r.content
    except requests.RequestException:
        pass
    return None


def emoji_png(char: str, cache_dir: str | Path, log_fn=None, style: str | None = None) -> Path | None:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    style = style or STYLE
    code = emoji_code(char)
    if style == "3d":
        dest = cache_dir / f"fluent3d_u{code}.png"
        if dest.exists():
            return dest
        name = _fluent_name(char)
        if name:
            snake = name.lower().replace(" ", "_").replace("-", "_")
            for sub, fname in (("3D/", f"{snake}_3d.png"), ("Default/3D/", f"{snake}_3d_default.png")):
                data = _get(FLUENT.format(folder=quote(name), sub=sub, file=fname))
                if data:
                    dest.write_bytes(data)
                    if log_fn:
                        log_fn(dest, "emoji", "Microsoft Fluent Emoji 3D", "MIT — crédito: Emoji by Microsoft Fluent Emoji")
                    return dest
    dest = cache_dir / f"emoji_u{code}.png"  # respaldo plano (Noto)
    if dest.exists():
        return dest
    data = _get(NOTO.format(code=code))
    if not data:
        return None
    dest.write_bytes(data)
    if log_fn:
        log_fn(dest, "emoji", "Google Noto Emoji (fonts.gstatic.com)", "Apache 2.0 / CC BY 4.0 — acreditar: Emoji: Microsoft Fluent Emoji (MIT) / Google Noto")
    return dest
