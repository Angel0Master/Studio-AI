"""Cola de videos en SQLite: estados de revisión y programación de publicaciones.

Estados: pendiente -> aprobado -> programado -> publicado
                   -> rechazado
                   -> rehacer
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY, formato TEXT, archivo TEXT, meta TEXT, estado TEXT DEFAULT 'pendiente',
  titulo TEXT, creado TEXT, actualizado TEXT, telegram_msg INTEGER
);
CREATE TABLE IF NOT EXISTS publicaciones (
  video_id TEXT, plataforma TEXT, programado_para TEXT, estado TEXT DEFAULT 'programado',
  enlace TEXT, publicado TEXT, PRIMARY KEY (video_id, plataforma)
);
CREATE TABLE IF NOT EXISTS pedidos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, formato TEXT, tema TEXT, creado TEXT, estado TEXT DEFAULT 'nuevo'
);
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT);
"""

# Horas de mayor actividad para audiencia de EE. UU. (hora del Este). Ajustables.
SLOTS_ET = {"youtube": ["12:05", "15:05", "19:35"], "tiktok": ["11:35", "17:05", "21:05"],
            "instagram": ["12:35", "18:05", "20:35"]}
ET = ZoneInfo("America/New_York")


class QueueDB:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(self.path)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMA)

    # ---------------------------------------------------------------- videos
    def add_video(self, meta: dict) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        titulo = meta.get("plataformas", {}).get("youtube", {}).get("titulo", meta["id"])
        self.c.execute("INSERT OR REPLACE INTO videos (id, formato, archivo, meta, estado, titulo, creado, actualizado)"
                       " VALUES (?,?,?,?, 'pendiente', ?, ?, ?)",
                       (meta["id"], meta.get("formato", ""), meta["archivo"], json.dumps(meta, ensure_ascii=False),
                        titulo, now, now))
        self.c.commit()

    def get(self, vid: str) -> dict | None:
        r = self.c.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["meta"] = json.loads(d["meta"] or "{}")
        return d

    def set_state(self, vid: str, estado: str) -> None:
        self.c.execute("UPDATE videos SET estado=?, actualizado=? WHERE id=?",
                       (estado, datetime.now().isoformat(timespec="seconds"), vid))
        self.c.commit()

    def set_title(self, vid: str, titulo: str) -> None:
        v = self.get(vid)
        if not v:
            return
        meta = v["meta"]
        meta.setdefault("plataformas", {}).setdefault("youtube", {})["titulo"] = titulo
        self.c.execute("UPDATE videos SET titulo=?, meta=? WHERE id=?", (titulo, json.dumps(meta, ensure_ascii=False), vid))
        self.c.commit()

    def set_msg(self, vid: str, msg_id: int) -> None:
        self.c.execute("UPDATE videos SET telegram_msg=? WHERE id=?", (msg_id, vid))
        self.c.commit()

    def by_state(self, *estados: str) -> list[dict]:
        q = f"SELECT * FROM videos WHERE estado IN ({','.join('?' * len(estados))}) ORDER BY creado"
        out = []
        for r in self.c.execute(q, estados).fetchall():
            d = dict(r)
            d["meta"] = json.loads(d["meta"] or "{}")
            out.append(d)
        return out

    # ---------------------------------------------------------------- publicación
    def schedule(self, vid: str, platforms: list[str], now: datetime | None = None) -> dict[str, str]:
        """Asigna a cada plataforma el siguiente horario libre (hora del Este), sin repetir video."""
        now = (now or datetime.now(ET)).astimezone(ET)
        out = {}
        for pf in platforms:
            if self.c.execute("SELECT 1 FROM publicaciones WHERE video_id=? AND plataforma=?", (vid, pf)).fetchone():
                continue  # nunca dos veces el mismo video en la misma plataforma
            taken = {r[0] for r in self.c.execute(
                "SELECT programado_para FROM publicaciones WHERE plataforma=?", (pf,)).fetchall()}
            slot = None
            for day in range(0, 30):
                d = (now + timedelta(days=day)).date()
                for hm in SLOTS_ET.get(pf, ["12:00"]):
                    h, m = map(int, hm.split(":"))
                    cand = datetime(d.year, d.month, d.day, h, m, tzinfo=ET)
                    if cand > now + timedelta(minutes=20) and cand.isoformat() not in taken:
                        slot = cand
                        break
                if slot:
                    break
            self.c.execute("INSERT INTO publicaciones (video_id, plataforma, programado_para) VALUES (?,?,?)",
                           (vid, pf, slot.isoformat()))
            out[pf] = slot.isoformat()
        self.set_state(vid, "programado")
        self.c.commit()
        return out

    def due(self, now: datetime | None = None) -> list[dict]:
        now = (now or datetime.now(ET)).astimezone(ET).isoformat()
        rows = self.c.execute("SELECT * FROM publicaciones WHERE estado='programado' AND programado_para<=?",
                              (now,)).fetchall()
        return [dict(r) for r in rows]

    def mark_published(self, vid: str, pf: str, enlace: str = "", estado: str = "publicado") -> None:
        self.c.execute("UPDATE publicaciones SET estado=?, enlace=?, publicado=? WHERE video_id=? AND plataforma=?",
                       (estado, enlace, datetime.now().isoformat(timespec="seconds"), vid, pf))
        if not self.c.execute("SELECT 1 FROM publicaciones WHERE video_id=? AND estado='programado'", (vid,)).fetchone():
            self.set_state(vid, "publicado")
        self.c.commit()

    # ---------------------------------------------------------------- pedidos y ajustes
    def add_request(self, formato: str, tema: str) -> int:
        cur = self.c.execute("INSERT INTO pedidos (formato, tema, creado) VALUES (?,?,?)",
                             (formato, tema, datetime.now().isoformat(timespec="seconds")))
        self.c.commit()
        return cur.lastrowid

    def open_requests(self) -> list[dict]:
        return [dict(r) for r in self.c.execute("SELECT * FROM pedidos WHERE estado='nuevo'").fetchall()]

    def close_request(self, rid: int, estado: str = "hecho") -> None:
        self.c.execute("UPDATE pedidos SET estado=? WHERE id=?", (estado, rid))
        self.c.commit()

    def setting(self, key: str, default: str | None = None) -> str | None:
        r = self.c.execute("SELECT valor FROM ajustes WHERE clave=?", (key,)).fetchone()
        return r[0] if r else default

    def set_setting(self, key: str, value: str) -> None:
        self.c.execute("INSERT OR REPLACE INTO ajustes VALUES (?,?)", (key, value))
        self.c.commit()
