"""Descarga y caché de esqueletos y animaciones humanas 3D con licencia CC0 1.0 (dominio público).

Fuente del esqueleto y las 85+ animaciones (`Rig_Medium`): Kay Lousberg — KayKit Character Animations (kaylousberg.com, CC0 1.0).
Se guardan localmente en `assets/modelos/humanos/` (fuera de git) la primera vez que se usan.
"""
from __future__ import annotations

from pathlib import Path

import requests

BASE_URL = "https://raw.githubusercontent.com/NoLimitNexus/game-models/HEAD"
FILES = {
    "mannequin": "tools/reference/Mannequin_Medium.glb",
    "anim_general": "library/animations/Rig_Medium_General.glb",
    "anim_move": "library/animations/Rig_Medium_MovementBasic.glb",
    "anim_sim": "library/animations/Rig_Medium_Simulation.glb",
    "anim_tools": "library/animations/Rig_Medium_Tools.glb",
    "anim_special": "library/animations/Rig_Medium_Special.glb",
}
CREDITO_HUMANO = "3D humanoid rig & animations: Kay Lousberg / KayKit (CC0 1.0)"


def ensure_human_rigs(root: str | Path) -> dict[str, Path]:
    """Asegura los .glb base y de animación en assets/modelos/humanos/ y devuelve {clave: ruta}."""
    dest_dir = Path(root) / "assets" / "modelos" / "humanos"
    dest_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    for key, rel in FILES.items():
        fname = rel.rsplit("/", 1)[-1]
        dest = dest_dir / fname
        if not (dest.exists() and dest.stat().st_size > 10_000):
            r = requests.get(f"{BASE_URL}/{rel}", timeout=60)
            r.raise_for_status()
            if r.content[:4] != b"glTF":
                raise RuntimeError(f"Archivo GLB inválido desde {rel}")
            dest.write_bytes(r.content)
        out[key] = dest
    return out
