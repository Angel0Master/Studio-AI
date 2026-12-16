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


def chillido(d=0.07):
    """Chillido de ratón: un "squeak" muy corto y agudo (no un tono largo que suene a voz)."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 5200 + 1500 * (t / d)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2


def boom(d=1.6):
    """Explosión: golpe grave + ruido que se apaga (más largo y sucio que impact)."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 32 + 90 * np.exp(-t * 7)
    low = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.4)
    noise = np.random.default_rng(9).standard_normal(n)
    rumble = _lowpass(noise, np.full(n, 0.04)) * 6 * np.exp(-t * 2.0)
    crack = noise * np.exp(-t * 30) * 0.5
    return np.tanh((low + rumble + crack) * 1.8)


def splash(d=0.7):
    """Algo que cae en un líquido: 'plop' grave + salpicadura de ruido."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 180 + 520 * np.exp(-t * 30)
    plop_ = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.06)
    noise = np.random.default_rng(11).standard_normal(n)
    hiss = (noise - _lowpass(noise, np.full(n, 0.2))) * np.exp(-t * 7) * 0.5 * np.clip(t / 0.02, 0, 1)
    return plop_ + hiss


def plop(d=0.18):
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 140 + 380 * np.exp(-t * 35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.001, 0.05)


def chop(d=0.22):
    """Cuchillo contra la tabla: clic seco + golpe de madera."""
    n = int(SR * d)
    t = np.arange(n) / SR
    noise = np.random.default_rng(13).standard_normal(n)
    click = (noise - _lowpass(noise, np.full(n, 0.3))) * np.exp(-t * 90)
    wood = np.sin(2 * np.pi * 210 * t) * np.exp(-t * 35) * 0.8
    return click + wood


def sizzle(d=1.8):
    """Chisporroteo de sartén: ruido agudo con chasquidos al azar."""
    n = int(SR * d)
    t = np.arange(n) / SR
    rng = np.random.default_rng(17)
    noise = rng.standard_normal(n)
    hi = noise - _lowpass(noise, np.full(n, 0.5))
    pops = (rng.random(n) < 0.0015) * rng.standard_normal(n) * 6
    env = np.clip(t / 0.05, 0, 1) * np.clip((d - t) / 0.4, 0, 1)
    return (hi * 0.35 + pops) * env


def sparkle(d=0.9):
    """Destellos mágicos: arpegio agudo de campanitas."""
    n = int(SR * d)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k, fr in enumerate([1568, 2093, 2637, 3136, 4186]):
        s = int(k * 0.06 * SR)
        tt = t[: n - s]
        out[s:] += np.sin(2 * np.pi * fr * tt) * np.exp(-tt * 8) * 0.5
    return out


def zap(d=0.38):
    """Chispa eléctrica / arco voltaico: barrido de sierra + chasquidos agudos."""
    n = int(SR * d)
    t = np.arange(n) / SR
    rng = np.random.default_rng(23)
    f = 180 + 1600 * np.exp(-t * 14) + 220 * np.sin(2 * np.pi * 65 * t)
    buzz_ = np.tanh(np.sin(2 * np.pi * np.cumsum(f) / SR) * 3.2) * 0.55
    crackle = (rng.random(n) < 0.012) * rng.standard_normal(n) * 1.4
    return np.tanh((buzz_ + crackle) * _env(n, 0.002, 0.11) * 1.5)


def scan(d=0.85):
    """Barrido holográfico / rayos X: pulso sinusoidal modulando frecuencia."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 420 + 680 * (t / d) + 90 * np.sin(2 * np.pi * 16 * t)
    ph = 2 * np.pi * np.cumsum(f) / SR
    hum = np.sin(ph) * 0.55 + np.sin(ph * 2) * 0.2
    env = np.clip(t / 0.06, 0, 1) * np.clip((d - t) / 0.15, 0, 1)
    return hum * env


def slam(d=0.55):
    """Golpe metálico + sub-drop para enfrentamientos VS y cifras gigantes."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 46 + 110 * np.exp(-t * 18)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5)
    ring = (np.sin(2 * np.pi * 620 * t) * 0.3 + np.sin(2 * np.pi * 980 * t) * 0.2) * np.exp(-t * 18)
    click = np.random.default_rng(31).standard_normal(n) * np.exp(-t * 55) * 0.45
    return np.tanh((sub + ring + click) * 1.7)


def bubble(d=0.65):
    """Burbujas rápidas (ebullición / química / líquido)."""
    n = int(SR * d)
    out = np.zeros(n)
    rng = np.random.default_rng(37)
    for k in range(6):
        s = int((0.03 + k * 0.095 + rng.uniform(-0.015, 0.015)) * SR)
        m = min(int(0.075 * SR), max(0, n - s))
        if m <= 0:
            continue
        tt = np.arange(m) / SR
        f0 = rng.uniform(320, 620)
        f = f0 * (1 + 2.4 * (tt / 0.075) ** 1.4)
        out[s:s + m] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / (m / SR)) ** 1.5 * 0.65
    return out


def rewind(d=0.35):
    """Zip rápido ascendente para giros ('wait a second') y cierres en loop."""
    n = int(SR * d)
    t = np.arange(n) / SR
    f = 280 + 2600 * (t / d) ** 1.8
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.5
    noise = np.random.default_rng(41).standard_normal(n) * 0.18
    return (tone + noise) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 0.8


SFX = {"whoosh": whoosh, "pop": pop, "tick": tick, "ding": ding, "buzz": buzz, "riser": riser, "impact": impact,
       "crunch": crunch, "raton": chillido, "boom": boom, "splash": splash, "plop": plop, "chop": chop,
       "sizzle": sizzle, "sparkle": sparkle, "zap": zap, "scan": scan, "slam": slam, "bubble": bubble,
       "rewind": rewind}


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
    x = _lowpass(rng.standard_normal(n), 0.004 + 0.03 * gust)  # solo ruido: sin tonos (un tono suena a voz)
    fade = np.clip(t / 0.6, 0, 1) * np.clip((d - t) / 0.8, 0, 1)
    return x / (np.max(np.abs(x)) or 1) * gust * fade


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
    p = Path(sfx_dir) / f"gen_{kind}_v2_{d:.1f}.wav"  # v2: viento sin tonos
    if not p.exists():
        Path(sfx_dir).mkdir(parents=True, exist_ok=True)
        _save(p, fn(d))
    return p
