"""Música original generada por código (sin derechos de autor): batería, bajo, acordes y melodía.

Presets: upbeat (facts/quiz/explainer), mystery (story), chill (kids). Son pistas de 64 compases cortos
que hacen loop sin corte. Si pones tu propia música en assets/musica, se usa esa en su lugar.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}

PRESETS = {
    # bpm, tónica, progresión (grados en semitonos desde la tónica, tipo de acorde), swing, brillo
    "upbeat": {"bpm": 118, "root": "A", "prog": [(0, "maj"), (7, "maj"), (9, "min"), (5, "maj")], "bright": 1.0},
    "mystery": {"bpm": 92, "root": "D", "prog": [(0, "min"), (8, "maj"), (3, "maj"), (10, "maj")], "bright": 0.6},
    "chill": {"bpm": 84, "root": "F", "prog": [(0, "maj7"), (9, "min7"), (2, "min7"), (7, "dom7")], "bright": 0.5},
}
CHORDS = {"maj": [0, 4, 7], "min": [0, 3, 7], "maj7": [0, 4, 7, 11], "min7": [0, 3, 7, 10], "dom7": [0, 4, 7, 10]}


def _f(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _env(n: int, a: float, d: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)


def _add(buf: np.ndarray, sig: np.ndarray, at: int) -> None:
    end = min(len(buf), at + len(sig))
    if at < end:
        buf[at:end] += sig[: end - at]


def _kick():
    n = int(SR * 0.35)
    t = np.arange(n) / SR
    f = 45 + 95 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.001, 0.18)


def _snare(rng):
    n = int(SR * 0.2)
    noise = rng.standard_normal(n)
    noise = noise - np.convolve(noise, np.ones(8) / 8, mode="same")  # quita graves
    tone = np.sin(2 * np.pi * 185 * np.arange(n) / SR)
    return (noise * 0.6 + tone * 0.4) * _env(n, 0.001, 0.07)


def _hat(rng, open_=False):
    n = int(SR * (0.12 if open_ else 0.04))
    noise = rng.standard_normal(n)
    noise = noise - np.convolve(noise, np.ones(4) / 4, mode="same")
    return noise * _env(n, 0.0005, 0.05 if open_ else 0.012)


def _pluck(freq, dur, bright):
    n = int(SR * dur)
    t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * freq * k * t) * (bright ** (k - 1)) / k for k in range(1, 5))
    return x * _env(n, 0.003, dur * 0.35)


def _bass(freq, dur):
    n = int(SR * dur)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * freq * t) + 0.3 * np.sign(np.sin(2 * np.pi * freq * t)) * 0.5
    return x * _env(n, 0.005, dur * 0.6)


def _pad(freqs, dur):
    n = int(SR * dur)
    t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.003 * t) for f in freqs)
    env = np.minimum(1, t / 0.4) * np.minimum(1, (dur - t) / 0.4)
    return x * env / max(len(freqs), 1)


def make_track(preset: str, out: str | Path, bars: int = 16, seed: int = 7) -> Path:
    p = PRESETS[preset]
    rng = np.random.default_rng(seed)
    beat = 60 / p["bpm"]
    bar = beat * 4
    total = int(SR * bar * bars)
    drums, bass, keys, pad = (np.zeros(total) for _ in range(4))
    root = 57 + NOTE[p["root"]] - 9  # alrededor de A3
    kick, snare, hats = _kick(), _snare(rng), [_hat(rng), _hat(rng, True)]
    for b in range(bars):
        deg, kind = p["prog"][b % len(p["prog"])]
        chord = [root + deg + i for i in CHORDS[kind]]
        b0 = int(b * bar * SR)
        pad_on = b >= 2  # entra después de 2 compases (intro con batería y bajo)
        for k in range(4):  # negras
            at = b0 + int(k * beat * SR)
            if preset != "chill" or k % 2 == 0:
                _add(drums, kick, at)
            if k in (1, 3):
                _add(drums, snare * (0.8 if preset != "chill" else 0.5), at)
        for k in range(8):  # corcheas: hi-hat y bajo
            at = b0 + int(k * beat / 2 * SR)
            _add(drums, hats[1 if k == 7 else 0] * (0.35 if k % 2 else 0.22), at)
            if k % 2 == 0 or preset == "upbeat":
                _add(bass, _bass(_f(chord[0] - 12), beat / 2 * 0.95), at)
        if pad_on:
            _add(pad, _pad([_f(n) for n in chord], bar), b0)
            for k in range(16 if preset == "upbeat" else 8):  # arpegio
                step = beat / 4 if preset == "upbeat" else beat / 2
                note = chord[(k * 2 + b) % len(chord)] + (12 if k % 4 == 3 else 0)
                _add(keys, _pluck(_f(note + 12), step * 1.8, p["bright"]), b0 + int(k * step * SR))
    mix = drums * 0.55 + bass * 0.35 + keys * 0.22 + pad * 0.18
    mix = np.tanh(mix * 1.4) / np.tanh(1.4)  # compresión suave
    mix /= np.max(np.abs(mix)) or 1
    stereo = np.stack([mix, np.roll(mix, 220)], 1) * 0.9  # ligera apertura estéreo
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, stereo.astype(np.float32), SR)
    return out


def ensure_tracks(music_dir: str | Path, log=None) -> dict[str, Path]:
    music_dir = Path(music_dir)
    out = {}
    for name in PRESETS:
        f = music_dir / f"gen_{name}.wav"
        if not f.exists():
            make_track(name, f)
            if log:
                log(f, "musica", f"generada por código ({name})", "original / sin restricciones")
        out[name] = f
    return out


MOOD_BY_FORMAT = {"story": "mystery", "kids_friendly": "chill", "facts": "upbeat", "quiz": "upbeat",
                  "explainer": "upbeat", "clips": None}
