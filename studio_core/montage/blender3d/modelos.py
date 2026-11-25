"""Modelos 3D animados de animales (low-poly profesionales con esqueleto y animaciones).

Fuente: Quaternius — "Ultimate Animated Animals" (quaternius.com), licencia CC0 1.0 (dominio público:
uso comercial libre, sin crédito obligatorio; damos crédito igual por cortesía).
Se descargan la primera vez a assets/modelos/animales/ (no se suben al repositorio).

Cada modelo trae: Walk, Gallop, Gallop_Jump, Jump_ToIdle, Idle, Idle_2, Idle_HeadLow, Eating, Attack,
Idle_HitReact1/2, Death.
"""
from __future__ import annotations

from pathlib import Path

import requests

MIRRORS = [
    "https://raw.githubusercontent.com/Dustyluc123/goblo/HEAD/client/assets/quaternius/ultimate-animated-animals/{n}.glb",
]
# especie (como la escribe el guion) -> archivo
ESPECIES = {
    "zorro": "Fox", "lobo": "Wolf", "husky": "Husky", "perro": "ShibaInu", "shiba": "ShibaInu",
    "vaca": "Cow", "caballo": "Horse", "venado": "Deer", "ciervo": "Stag", "alpaca": "Alpaca",
    "toro": "Bull", "burro": "Donkey",
    "fox": "Fox", "wolf": "Wolf", "dog": "ShibaInu", "cow": "Cow", "horse": "Horse", "deer": "Deer",
    "stag": "Stag", "bull": "Bull", "donkey": "Donkey",
}
CREDITO = "3D animals: Quaternius (CC0)"


def model_path(especie: str, root: str | Path) -> Path | None:
    """Ruta local del .glb de la especie (lo descarga si hace falta). None si no hay modelo para esa especie."""
    name = ESPECIES.get((especie or "").lower())
    if not name:
        return None
    dest = Path(root) / "assets" / "modelos" / "animales" / f"{name}.glb"
    if dest.exists() and dest.stat().st_size > 10_000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    for url in MIRRORS:
        try:
            r = requests.get(url.format(n=name), timeout=60)
            if r.status_code == 200 and r.content[:4] == b"glTF":
                dest.write_bytes(r.content)
                return dest
        except requests.RequestException:
            continue
    return None
