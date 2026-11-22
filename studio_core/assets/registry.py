"""Registro legal de recursos: cada imagen, video, música o efecto usado queda
en assets_log.csv con su fuente y licencia."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

FIELDS = ["fecha", "archivo", "tipo", "fuente", "licencia", "url", "autor", "usado_en", "notas"]


def log_asset(csv_path: str | Path, archivo: str | Path, tipo: str, fuente: str, licencia: str,
              url: str = "", autor: str = "", usado_en: str = "", notas: str = "") -> None:
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    new = not csv_path.exists()
    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({
            "fecha": datetime.now().isoformat(timespec="seconds"), "archivo": str(archivo), "tipo": tipo,
            "fuente": fuente, "licencia": licencia, "url": url, "autor": autor, "usado_en": usado_en,
            "notas": notas,
        })
