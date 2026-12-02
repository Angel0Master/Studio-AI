"""Carga de configuración (YAML + .env) y rutas del proyecto."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


def load_yaml(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@dataclass
class Project:
    """Rutas y configuración de un proyecto (una marca)."""

    root: Path
    brand: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, root: str | Path, brand_file: str = "config/marca.yaml") -> "Project":
        root = Path(root).resolve()
        if load_dotenv:
            load_dotenv(root / ".env")
        brand = load_yaml(root / brand_file)
        voz = brand.get("voz", {})
        nar = str(voz.get("narrador", ""))
        if "/" in nar or "\\" in nar:  # referencia de voz propia (archivo): ruta desde la raíz del proyecto
            if (root / nar).exists():
                voz["narrador"] = str(root / nar)
            else:
                voz["narrador"] = voz.get("voz_actual", "am_echo")
                print(f"AVISO: no encontré la voz de referencia {nar}; uso la voz actual ({voz['narrador']}).")
        return cls(root=root, brand=brand)

    # --- rutas -----------------------------------------------------------
    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def fonts_dir(self) -> Path:
        return self.root / "assets" / "fuentes"

    @property
    def music_dir(self) -> Path:
        return self.root / "assets" / "musica"

    @property
    def sfx_dir(self) -> Path:
        return self.root / "assets" / "sfx"

    @property
    def output_dir(self) -> Path:
        return self.root / "output"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def assets_log(self) -> Path:
        return self.root / "data" / "assets_log.csv"

    def template(self, name: str) -> dict[str, Any]:
        return load_yaml(self.config_dir / "plantillas" / f"{name}.yaml")

    # --- ayudas de marca -------------------------------------------------
    def color(self, name_or_hex: str) -> str:
        """Devuelve un '#RRGGBB' a partir de un nombre de marca o un hex."""
        if name_or_hex.startswith("#"):
            return name_or_hex
        return self.brand["colores"][name_or_hex]

    def font(self, role: str) -> tuple[Path, str]:
        """(ruta del archivo, nombre de familia) para un rol de fuente."""
        f = self.brand["fuentes"][role]
        return self.fonts_dir / f["archivo"], f["familia"]


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)
