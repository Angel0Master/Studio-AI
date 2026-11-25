"""Efectos de sonido y una pista de música de relleno generados por código.
Son 100 % originales (sin problemas de licencia). Sirven para pruebas y como
respaldo; la música real la pones tú en assets/musica."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000


def _env(n, attack=0.005, decay=0.2):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay)


def _save(path: Path, x: np.ndarray) -> Path:
    x = x / (np.max(np.abs(x)) or 1) * 0.9
    sf.write(path, np.stack([x, x], 1).astype(np.float32), SR)
    return path


def whoosh(d=0.45):
    n = int(SR * d)
    noise = np.random.default_rng(1).standard_normal(n)
    t = np.linspace(0, 1, n)
    out, y = np.zeros(n), 0.0
    for i in range(n):  # filtro paso bajo que se abre y se cierra
        a = 0.02 + 0.35 * np.sin(np.pi * t[i])
        y += a * (noise[i] - y)
        out[i] = y
    return out * np.sin(np.pi * t) ** 1.5


def pop(d=0.12):
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t * 25) + 300
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.001, 0.03)


def tick(d=0.06):
    n = int(SR * d)
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * 2200 * t) * _env(n, 0.0005, 0.012)


def ding(d=1.2):
    n = int(SR * d)
    t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * f * t) * a for f, a in [(1318.5, 1), (2637, 0.35), (1975.5, 0.25)])
    return x * _env(n, 0.002, 0.35)


def buzz(d=0.5):
    n = int(SR * d)
    t = np.arange(n) / SR
    x = np.sign(np.sin(2 * np.pi * 110 * t)) * 0.6 + np.sin(2 * np.pi * 116 * t) * 0.4
    return x * _env(n, 0.005, 0.25)


def riser(d=1.0):
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 200 + 1400 * (t / d) ** 2
    noise = np.random.default_rng(2).standard_normal(n) * 0.15
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.6 + noise) * (t / d) ** 2


def pad_music(seconds=32.0, bpm=100):
    """Pista ambiental suave (acordes + pulso) para pruebas."""
    n = int(SR * seconds)
    t = np.arange(n) / SR
    chords = [[220.0, 277.18, 329.63], [196.0, 246.94, 293.66], [174.61, 220.0, 261.63], [196.0, 246.94, 329.63]]
    bar = 4 * 60 / bpm
    out = np.zeros(n)
    for i, ch in enumerate(chords * int(np.ceil(seconds / (bar * 4)))):
        s, e = int(i * bar * SR), min(int((i + 1) * bar * SR), n)
        if s >= n:
            break
        tt = t[s:e] - t[s]
        env = np.minimum(1, tt / 0.3) * np.minimum(1, (bar - tt) / 0.3)
        for f in ch:
            out[s:e] += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2 * tt)) * env * 0.2
    beat = 60 / bpm
    for k in range(int(seconds / beat)):  # pulso suave
        s = int(k * beat * SR)
        m = min(int(SR * 0.15), n - s)
        if m > 0:
            out[s:s + m] += np.sin(2 * np.pi * 55 * np.arange(m) / SR) * _env(m, 0.002, 0.06) * 0.8
    return out


def impact(d=1.1):
    """Golpe grave cinematográfico (para el primer cuadro / grandes revelaciones)."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 38 + 70 * np.exp(-t * 9)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.2)
    noise = np.random.default_rng(5).standard_normal(n) * np.exp(-t * 22) * 0.35
    return np.tanh((boom + noise) * 1.6)


def crunch(d=0.14):
    """Paso en la nieve: crujido corto (ruido con granos)."""
    n = int(SR * d)
    rng = np.random.default_rng(5)
    t = np.arange(n) / SR
    grains = rng.standard_normal(n) * (rng.random(n) < 0.35)
    x = grains - _lowpass(grains, np.full(n, 0.25))
    return x * np.exp(-t / 0.045) * np.clip(t / 0.004, 0, 1)


def chillido(d=0.22):
    """Chillido de ratón: dos pitidos agudos que suben."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 3200 + 1800 * (t / d) + 300 * np.sin(2 * np.pi * 38 * t)
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) * (0.6 + 0.4 * (np.sin(2 * np.pi * 9 * t) > 0))
    return np.sin(ph) * env


SFX = {"whoosh": whoosh, "pop": pop, "tick": tick, "ding": ding, "buzz": buzz, "riser": riser, "impact": impact,
       "crunch": crunch, "chillido": chillido}


def ensure_sfx_pack(sfx_dir: str | Path, music_dir: str | Path | None = None, log=None) -> dict[str, Path]:
    """Crea los efectos (si no existen) y devuelve {nombre: ruta}. `log` = función de registro."""
    sfx_dir = Path(sfx_dir)
    sfx_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, fn in SFX.items():
        p = sfx_dir / f"gen_{name}.wav"
        if not p.exists():
            _save(p, fn())
            if log:
                log(p, "sfx", "generado por código (studio_core.assets.synth)", "original / sin restricciones")
        paths[name] = p
    if music_dir:
        music_dir = Path(music_dir)
        music_dir.mkdir(parents=True, exist_ok=True)
        p = music_dir / "gen_pad_placeholder.wav"
        if not p.exists():
            _save(p, pad_music())
            if log:
                log(p, "musica", "generado por código (placeholder)", "original / sin restricciones")
        paths["music_placeholder"] = p
    return paths


# ------------------------------------------------------------------ ambientes de duración variable
def _lowpass(x, a):
    """Filtro paso bajo de 1 polo con coeficiente variable a[i] (0..1)."""
    out, y = np.empty_like(x), 0.0
    for i in range(len(x)):
        y += a[i] * (x[i] - y)
        out[i] = y
    return out


def viento(d=4.0):
    """Viento con ráfagas: ruido filtrado cuyo brillo y volumen suben y bajan."""
    n = int(SR * d)
    rng = np.random.default_rng(7)
    t = np.arange(n) / SR
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * 0.35 * t + 1.3) * np.sin(2 * np.pi * 0.13 * t)
    x = _lowpass(rng.standard_normal(n), 0.004 + 0.03 * gust)
    whistle = 0.25 * np.sin(2 * np.pi * (520 + 140 * gust) * t) * gust ** 3  # silbido suave en las ráfagas
    fade = np.clip(t / 0.6, 0, 1) * np.clip((d - t) / 0.8, 0, 1)
    return (x / (np.max(np.abs(x)) or 1) * gust + whistle * 0.15) * fade


def lluvia(d=4.0):
    n = int(SR * d)
    rng = np.random.default_rng(9)
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    x = x - _lowpass(x, np.full(n, 0.08))  # paso alto: siseo
    drops = (rng.random(n) < 0.0009) * rng.random(n) * 6
    fade = np.clip(t / 0.5, 0, 1) * np.clip((d - t) / 0.6, 0, 1)
    return (x * 0.5 + drops) * fade


AMBIENTES = {"viento": viento, "lluvia": lluvia}


def ambience(kind: str, dur: float, sfx_dir: str | Path) -> Path | None:
    """Archivo de ambiente (viento/lluvia) de la duración pedida (cacheado por duración)."""
    fn = AMBIENTES.get(kind)
    if not fn:
        return None
    d = round(max(1.0, min(12.0, dur)), 1)
    p = Path(sfx_dir) / f"gen_{kind}_{d:.1f}.wav"
    if not p.exists():
        Path(sfx_dir).mkdir(parents=True, exist_ok=True)
        _save(p, fn(d))
    return p
