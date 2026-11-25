"""Ilustra lo que dice la voz: si dice "cold", cae nieve con viento, suena el viento y el animal tiembla;
si dice "listens", salen ondas de sonido de sus orejas; "leaps" = líneas de velocidad; etc.

Cada efecto arranca en el momento exacto en que la voz dice la palabra (tiempos de faster-whisper/TTS).
El guion también puede pedirlos a mano: "iso": {"fx": [{"tipo": "ventisca"}, {"tipo": "icono", "emoji": "❗"}]}.
"""
from __future__ import annotations

import re

# (expresión, efectos) — el orden importa poco; se aplican todos los que coincidan
REGLAS = [
    (r"\b(cold|freez\w*|frozen|winter|icy|chill\w*|frost\w*|blizzard)\b",
     [{"tipo": "ventisca"}, {"tipo": "icono", "emoji": "🥶"}, {"tipo": "orbita", "emoji": "❄️"},
      {"tipo": "temblar"}]),
    (r"\b(snow\w*)\b", [{"tipo": "nevada"}]),
    (r"\b(wind\w*|storm\w*|blow\w*|gust\w*)\b", [{"tipo": "ventisca"}]),
    (r"\b(rain\w*|wet|storm)\b", [{"tipo": "lluvia"}]),
    (r"\b(hot|heat|sun|desert|summer|burn\w*)\b", [{"tipo": "calor"}, {"tipo": "icono", "emoji": "🥵"}]),
    (r"\b(listen\w*|hear\w*|sound\w*|ears?|noise\w*|quiet\w*|squeak\w*)\b", [{"tipo": "ondas"}]),
    (r"\b(see|sees|look\w*|eyes?|watch\w*|spot\w*|sight)\b", [{"tipo": "icono", "emoji": "👀"}]),
    (r"(crazy|surpris\w*|sudden\w*|\bwow\b|insane|shock\w*|unbelievable|actually)",
     [{"tipo": "icono", "emoji": "❗"}]),
    (r"\b(think\w*|why|scientists?|study|research\w*|guess\w*|wonder\w*)\b",
     [{"tipo": "icono", "emoji": "🤔"}]),
    (r"\b(sleep\w*|nap\w*|tired|rest\w*)\b", [{"tipo": "icono", "emoji": "💤"}]),
    (r"\b(love\w*|heart\w*|cute)\b", [{"tipo": "icono", "emoji": "❤️"}]),
    (r"\b(angry|fight\w*|attack\w*)\b", [{"tipo": "icono", "emoji": "💢"}]),
    (r"\b(eat\w*|food|hungry|caught|got it|meal|dinner|snack|yum\w*)\b",
     [{"tipo": "icono", "emoji": "😋"}, {"tipo": "icono", "emoji": "✨"}]),
    (r"\b(fast|speed\w*|leap\w*|jump\w*|pounc\w*|dives?|diving|sprint\w*|dash\w*)\b", [{"tipo": "velocidad"}]),
    (r"\b(magnet\w*|compass|north\w*|field)\b", [{"tipo": "magnetico"}]),
]
OCULTO = r"\b(under|hidden|tunnels?|beneath|can'?t (even )?see|buried)\b"
PRESA = r"\b(mouse|mice|rats?|rodents?|prey)\b"
SFX = {"ventisca": "viento", "nevada": "viento", "lluvia": "lluvia", "icono": "pop", "velocidad": "whoosh", "magnetico": "ding",
       "ondas": "tick", "xray": "ding"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9']", "", s.lower())


def _word_time(words, s0, s1, pattern) -> float | None:
    rx = re.compile(pattern, re.I)
    for w in words:
        if s0 - 0.05 <= w.start <= s1 and rx.search(w.text.lower()):
            return w.start
    return None


def ilustrar(lines: list[dict], starts: list[float], ends: list[float], words, spans) -> tuple[list[list[dict]], list[tuple]]:
    """Devuelve (efectos por frase con tiempos absolutos, sonidos [(nombre, t, dur)])."""
    out, sfx = [], []
    for i, ln in enumerate(lines):
        text = ln["text"].replace("*", "")
        t0, t1 = starts[i], ends[i]
        s0, s1 = spans[i] if i < len(spans) else (t0, t1)
        fx, seen = [], set()
        for pat, efs in REGLAS:
            m = re.search(pat, text, re.I)
            if not m:
                continue
            tw = _word_time(words, s0, s1, pat) or (t0 + 0.3)
            for ef in efs:
                key = (ef["tipo"], ef.get("emoji"))
                if key in seen:
                    continue
                seen.add(key)
                long_fx = ef["tipo"] in ("ventisca", "nevada", "lluvia", "calor", "magnetico", "temblar", "orbita")
                start = t0 if ef["tipo"] in ("ventisca", "nevada", "lluvia", "calor") else tw
                dur = (t1 - start) if long_fx else (0.9 if ef["tipo"] == "velocidad" else max(1.2, min(2.2, t1 - tw)))
                fx.append(dict(ef, t=start, dur=max(0.4, dur)))
        if re.search(OCULTO, text, re.I):  # "can't see": no poner 👀
            fx = [ef for ef in fx if ef.get("emoji") != "👀"]
        if any(ef["tipo"] == "ventisca" for ef in fx):  # la ventisca ya incluye la nevada
            fx = [ef for ef in fx if ef["tipo"] != "nevada"]
        if re.search(PRESA, text, re.I):  # la presa: escondida (rayos X) o a la vista (ícono)
            tw = _word_time(words, s0, s1, PRESA) or (t0 + 0.3)
            if re.search(OCULTO, text, re.I):
                fx.append({"tipo": "xray", "emoji": "🐭", "t": tw, "dur": max(1.0, t1 - tw)})
            else:
                fx.append({"tipo": "icono", "emoji": "🐭", "t": tw, "dur": 1.6})
        quitar = set(ln.get("iso", {}).get("sin_fx") or [])  # efectos automáticos que el guion no quiere
        fx = [ef for ef in fx if ef["tipo"] not in quitar]
        for ef in (ln.get("iso", {}).get("fx") or []):  # los que pide el guion a mano
            d0 = float(ef.get("retraso", 0.2))
            fx.append(dict({"t": t0 + d0, "dur": max(0.5, t1 - t0 - d0)}, **ef))
        # máx. 2 íconos por frase (que no se amontonen)
        n_ic = 0
        clean = []
        for ef in sorted(fx, key=lambda e: e["t"]):
            if ef["tipo"] == "icono":
                n_ic += 1
                if n_ic > 2:
                    continue
            clean.append(ef)
        for ef in clean:
            if ef["tipo"] in SFX:
                sfx.append((SFX[ef["tipo"]], ef["t"], ef["dur"]))
        out.append(clean)
    return out, sfx
