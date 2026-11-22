"""Motor de viralidad: puntuar -> (si < mínimo) reescribir -> volver a puntuar.

La reescritura usa `claude -p` (tu Claude Pro) cuando está disponible. Si no, devuelve el
guion con su reporte para que el formato aplique arreglos propios (p. ej. elegir otro gancho).
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ..config import load_yaml
from ..llm import claude_cli
from .score import ScoreReport, score_script

REWRITE_PROMPT = """Eres el guionista de un canal de YouTube Shorts / TikTok / Reels en inglés.
Reescribe el guion del archivo JSON para que cumpla el playbook de viralidad (archivo YAML).
Problemas detectados por el evaluador automático:
{problemas}

Reglas:
- Devuelve el MISMO JSON (mismas claves y estructura), cambiando solo textos ("text", "hooks", "hook").
- El gancho en pantalla: máximo {max_palabras} palabras, sin introducciones.
- Incluye 3 variantes de gancho de tipos distintos en "hooks" (tipos del playbook).
- No inventes datos. Si un dato no es verificable, conviértelo en pregunta u opinión.
- La última frase debe conectar con la primera para que el video haga loop.
- Respeta los límites del playbook (nada de rage bait; en kids_friendly nada de presión ni retos al ego).
"""


def load_playbook(root: str | Path) -> dict:
    return load_yaml(Path(root) / "config" / "playbook.yaml")


def rewrite_with_claude(script: dict, report: ScoreReport, playbook_path: Path, logger=None) -> dict:
    root = Path(playbook_path).resolve().parents[1]
    with tempfile.NamedTemporaryFile("w", suffix="_guion.json", delete=False, encoding="utf-8",
                                     dir=root / "data") as f:  # dentro del proyecto: claude -p puede leerlo
        json.dump(script, f, ensure_ascii=False, indent=1)
        tmp = f.name
    pb = load_yaml(playbook_path)
    prompt = REWRITE_PROMPT.format(problemas="\n".join(f"- {p}" for p in report.problemas) or "- (ninguno)",
                                   max_palabras=pb["gancho"]["max_palabras"])
    try:
        new = claude_cli.ask_json(prompt, input_files=[tmp, playbook_path], logger=logger, cwd=root)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if not isinstance(new, dict) or "lines" not in new:
        raise ValueError("La reescritura no devolvió un guion válido.")
    return new


def improve(script: dict, root: str | Path, max_rounds: int = 2, logger=None) -> tuple[dict, ScoreReport, list[dict]]:
    """Puntúa y reescribe hasta aprobar (o agotar intentos). Devuelve (guion, reporte, historial)."""
    pb_path = Path(root) / "config" / "playbook.yaml"
    pb = load_yaml(pb_path)
    hist = []
    rep = score_script(script, pb)
    hist.append({"ronda": 0, "puntaje": rep.total, "problemas": rep.problemas})
    rounds = 0
    while not rep.aprobado and rounds < max_rounds and claude_cli.available():
        rounds += 1
        if logger:
            logger.info("Viral engine: %.1f/10, reescribiendo con Claude (ronda %d)…", rep.total, rounds)
        try:
            script = rewrite_with_claude(script, rep, pb_path, logger)
        except Exception as e:  # noqa: BLE001
            if logger:
                logger.warning("No se pudo reescribir con Claude: %s", e)
            break
        rep = score_script(script, pb)
        hist.append({"ronda": rounds, "puntaje": rep.total, "problemas": rep.problemas})
    return script, rep, hist
