"""Puntuación de guiones contra el playbook (1-10) y detección de repetición.

Formato de guion genérico que entiende el motor:
    {
      "formato": "quiz" | "facts" | "explainer" | "story" | "kids_friendly" | "clips",
      "hooks": [{"tipo": "reto_ego", "pantalla": "...", "voz": "..."}, ...],   # 3 variantes
      "hook": {...},                       # el gancho elegido
      "lines": [{"text": "..."}, ...],     # narración en orden
      "duracion_estimada": 42.0,           # opcional (si no, se estima por palabras)
      "escenas": 18,                       # opcional (cambios visuales)
      "fuentes": ["..."],                  # fuentes de los datos
      "disparadores": ["participacion"],
      "cta": ["comentar", "compartir"],
    }
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

WPS = 2.6  # palabras por segundo aprox. de la narración


@dataclass
class ScoreReport:
    total: float
    partes: dict[str, float]
    problemas: list[str] = field(default_factory=list)
    aprobado: bool = False

    def resumen(self) -> str:
        p = ", ".join(f"{k} {v:.1f}" for k, v in self.partes.items())
        s = f"Puntaje {self.total:.1f}/10 ({p})"
        if self.problemas:
            s += "\n- " + "\n- ".join(self.problemas)
        return s


def _txt(script: dict) -> list[str]:
    return [re.sub(r"\*", "", ln["text"]).strip() for ln in script.get("lines", [])]


def _words(s: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9$%']+", s.lower())


def score_script(script: dict, playbook: dict) -> ScoreReport:
    pb = playbook
    w = pb["pesos"]
    probs: list[str] = []
    lines = _txt(script)
    full = " ".join(lines).lower()
    fmt = script.get("formato", "")
    dur = float(script.get("duracion_estimada") or len(_words(full)) / WPS)

    # --- Gancho (0-1)
    g = 1.0
    hook = script.get("hook") or {}
    screen = hook.get("pantalla", "")
    if not screen:
        g -= 0.5
        probs.append("No hay texto de gancho en pantalla desde el frame 1.")
    elif len(_words(screen)) > pb["gancho"]["max_palabras"]:
        g -= 0.3
        probs.append(f"Gancho en pantalla con {len(_words(screen))} palabras (máx. {pb['gancho']['max_palabras']}).")
    first = lines[0].lower() if lines else ""
    if any(first.startswith(p) or p in first[:40] for p in pb["gancho"]["prohibido_al_inicio"]):
        g -= 0.5
        probs.append("El guion empieza con una introducción ('hi guys', 'in this video'...).")
    hooks = script.get("hooks") or []
    tipos = {h.get("tipo") for h in hooks}
    if len(hooks) < pb["gancho"]["variantes_requeridas"] or len(tipos) < pb["gancho"]["variantes_requeridas"]:
        g -= 0.2
        probs.append("Faltan 3 variantes de gancho de tipos distintos.")
    if hook.get("tipo") not in pb["gancho"]["tipos"]:
        g -= 0.1

    # --- Retención (0-1): re-ganchos cada 5-8 s, escalada, cero relleno
    r = 1.0
    reh = sum(full.count(f) for f in pb["retencion"]["frases_re_gancho"])
    needed = max(1, int(dur / pb["retencion"]["re_gancho_cada_seg"][1]))
    if reh < needed:
        r -= min(0.6, 0.15 * (needed - reh))
        probs.append(f"Pocos re-ganchos: {reh} (se esperan ~{needed} para {dur:.0f}s).")
    filler = ["basically", "you know", "kind of", "sort of", "actually, um", "so yeah", "anyway"]
    nf = sum(full.count(f) for f in filler)
    if nf:
        r -= 0.1 * nf
        probs.append(f"Relleno detectado ({nf}).")
    # Frases repetidas entre líneas seguidas (p. ej. "number five" dos veces)
    for a, b in zip(lines, lines[1:]):
        wa, wb = _words(a)[-6:], _words(b)[:6]
        common = [" ".join(wa[i:i + 2]) for i in range(len(wa) - 1)]
        if any(" ".join(wb[j:j + 2]) in common for j in range(len(wb) - 1)):
            r -= 0.3
            probs.append(f"Frase repetida entre líneas: '{a[-30:]}' / '{b[:30]}'.")
    lo, hi = pb["retencion"]["duracion_seg"]["min"], pb["retencion"]["duracion_seg"][
        "story_max" if fmt == "story" else "max"]
    if not lo <= dur <= hi:
        r -= 0.3
        probs.append(f"Duración estimada {dur:.0f}s fuera de {lo}-{hi}s.")

    # --- Loop y bucle abierto (0-1)
    lp = 1.0
    if len(lines) >= 2:
        fw, lw = set(_words(lines[0])), set(_words(lines[-1]))
        if len(fw & lw - {"the", "a", "you", "to", "is", "it", "and", "of"}) < 1:
            lp -= 0.5
            probs.append("El final no conecta con el inicio (no hace loop).")
    if "?" not in " ".join(lines[:2]) and fmt not in ("quiz",) and not hook.get("pantalla", "").endswith("?"):
        lp -= 0.3
        probs.append("No se plantea una pregunta temprano (bucle abierto).")

    # --- Interacción (0-1)
    it = 0.0
    ctas = pb["interaccion"]["ctas"]
    kinds = [k for k, frases in ctas.items() if any(f in full for f in frases)]
    it += min(1.0, 0.5 * len(kinds))
    if not kinds:
        probs.append("Sin CTA (comentar / compartir / guardar).")
    if "seguir" in kinds and not script.get("tiene_parte_siguiente"):
        it -= 0.5
        probs.append("Dice 'follow for part X' pero no existe una parte siguiente.")

    # --- Ritmo visual (0-1)
    rv = 1.0
    escenas = script.get("escenas")
    if escenas:
        avg = dur / max(escenas, 1)
        if avg > pb["retencion"]["cambio_visual_cada_seg"][1]:
            rv -= 0.5
            probs.append(f"Cambio visual cada {avg:.1f}s (máx. {pb['retencion']['cambio_visual_cada_seg'][1]}s).")

    # --- Límites y fuentes (0-1). Una violación grave bloquea el guion.
    lf = 1.0
    bloqueo = False
    for p in pb["limites"]["palabras_prohibidas"]:
        if p in full:
            bloqueo = True
            probs.append(f"Palabra prohibida (rage bait / miedo): '{p}'.")
    if fmt == "kids_friendly":
        for p in pb["limites"]["kids_friendly_prohibido"]:
            if p in full or p in screen.lower():
                bloqueo = True
                probs.append(f"kids_friendly: táctica de presión no permitida: '{p}'.")
    if pb["limites"].get("datos_con_fuente") and fmt in ("quiz", "facts", "explainer") and not script.get("fuentes"):
        lf -= 0.7
        probs.append("Datos sin fuente.")

    partes = {"gancho": max(0, g) * w["gancho"], "retencion": max(0, r) * w["retencion"],
              "loop_y_bucle": max(0, lp) * w["loop_y_bucle"], "interaccion": max(0, it) * w["interaccion"],
              "ritmo_visual": max(0, rv) * w["ritmo_visual"],
              "limites_y_fuentes": max(0, lf) * w["limites_y_fuentes"]}
    total = round(max(1.0, min(10.0, sum(partes.values()))), 1)
    if bloqueo:
        total = min(total, 3.0)
    return ScoreReport(total, {k: round(v, 2) for k, v in partes.items()}, probs,
                       aprobado=total >= pb.get("puntaje_minimo", 8) and not bloqueo)


# ------------------------------------------------------------------ anti-repetición
def similar_to_history(text: str, history_file: str | Path, threshold: int = 72) -> tuple[bool, float, str]:
    """¿Se parece demasiado a un guion anterior? Devuelve (repetido, similitud, id_parecido)."""
    from rapidfuzz import fuzz

    hf = Path(history_file)
    hist = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() else []
    best, best_id = 0.0, ""
    for h in hist:
        s = fuzz.token_set_ratio(text, h["texto"])
        if s > best:
            best, best_id = s, h["id"]
    return best >= threshold, best, best_id


def add_to_history(vid_id: str, text: str, history_file: str | Path, extra: dict | None = None) -> None:
    hf = Path(history_file)
    hist = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() else []
    hist.append({"id": vid_id, "texto": text, **(extra or {})})
    hf.parent.mkdir(parents=True, exist_ok=True)
    hf.write_text(json.dumps(hist[-2000:], indent=1, ensure_ascii=False), encoding="utf-8")
