"""Llamadas a Claude Code en modo no interactivo (`claude -p`) usando tu sesión de Claude Pro.
Sin API de pago. Si se alcanza el límite de uso, espera y reintenta."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

LIMIT_PAT = re.compile(r"(usage limit|rate limit|limit reached|too many requests|overloaded)", re.I)


class ClaudeUnavailable(RuntimeError):
    pass


def available() -> bool:
    return shutil.which("claude") is not None


def ask(prompt: str, input_files: list[str | Path] | None = None, timeout: int = 900,
        max_wait_hours: float = 6, logger=None, cwd: str | Path | None = None) -> str:
    """Ejecuta `claude -p` con el prompt (y archivos de insumo mencionados en él). Devuelve el texto."""
    if not available():
        raise ClaudeUnavailable("No encontré el comando 'claude'. Instala Claude Code e inicia sesión.")
    if input_files:
        prompt += "\n\nArchivos de insumo (léelos):\n" + "\n".join(f"- {Path(f).resolve()}" for f in input_files)
    waited = 0.0
    while True:
        # Solo lectura: Claude puede leer los archivos de insumo, pero no editar ni ejecutar nada.
        p = subprocess.run(["claude", "-p", prompt, "--output-format", "text", "--allowedTools", "Read,Glob,Grep"],
                           capture_output=True, text=True,
                           timeout=timeout, cwd=cwd, encoding="utf-8")
        out = (p.stdout or "") + (p.stderr or "")
        if p.returncode == 0 and not LIMIT_PAT.search(p.stderr or ""):
            return p.stdout.strip()
        if LIMIT_PAT.search(out) and waited < max_wait_hours * 3600:
            if logger:
                logger.warning("Claude llegó al límite de uso. Espero 30 min y reintento.")
            time.sleep(1800)
            waited += 1800
            continue
        raise RuntimeError(f"claude -p falló (código {p.returncode}): {out[-800:]}")


def ask_json(prompt: str, **kw):
    """Igual que ask() pero extrae el primer bloque JSON de la respuesta."""
    txt = ask(prompt + "\n\nResponde SOLO con JSON válido, sin texto extra.", **kw)
    m = re.search(r"```(?:json)?\s*(.+?)```", txt, re.S)
    raw = m.group(1) if m else txt[txt.find("{") if "{" in txt else txt.find("["):]
    return json.loads(raw)
