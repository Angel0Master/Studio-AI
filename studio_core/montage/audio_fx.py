"""Mejora de audio de estudio con Pedalboard (Spotify, código abierto) + normalización de volumen.

- enhance_voice: cadena de voz de locutor (limpieza, calidez, presencia, compresión, brillo, limitador)
- master: normaliza la mezcla final a -14 LUFS (estándar de YouTube/TikTok/Instagram) con techo de -1 dBTP
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf


def enhance_voice(wav_in: str | Path, wav_out: str | Path) -> Path:
    from pedalboard import (Compressor, Gain, HighpassFilter, HighShelfFilter, Limiter, LowShelfFilter, NoiseGate,
                            PeakFilter, Pedalboard)

    audio, sr = sf.read(str(wav_in), dtype="float32", always_2d=True)
    board = Pedalboard([
        HighpassFilter(cutoff_frequency_hz=95),                 # quita retumbes graves
        NoiseGate(threshold_db=-48, ratio=2.0, release_ms=120),  # silencios limpios
        LowShelfFilter(cutoff_frequency_hz=160, gain_db=-1.5),  # menos "boca pegada al micrófono"
        PeakFilter(cutoff_frequency_hz=280, gain_db=-4.0, q=1.0),  # quita lodo/opacidad
        PeakFilter(cutoff_frequency_hz=3200, gain_db=4.5, q=0.9),  # presencia (se entiende mejor)
        PeakFilter(cutoff_frequency_hz=6500, gain_db=-2.5, q=3.0),  # "s" sin silbar (de-esser suave)
        HighShelfFilter(cutoff_frequency_hz=9000, gain_db=2.5),  # aire/brillo
        Compressor(threshold_db=-20, ratio=3.2, attack_ms=6, release_ms=90),  # voz pareja y "de radio"
        Limiter(threshold_db=-2.0, release_ms=80),
        Gain(gain_db=-2.0),  # el limitador sube a 0 dB: se devuelve el margen
    ])
    out = board(audio.T, sr).T
    sf.write(str(wav_out), out, sr)
    return Path(wav_out)


def master(wav_in: str | Path, wav_out: str | Path, target_lufs: float = -14.0, peak_db: float = -1.0) -> Path:
    import pyloudnorm as pyln
    from pedalboard import Gain, Limiter, Pedalboard

    audio, sr = sf.read(str(wav_in), dtype="float32", always_2d=True)
    meter = pyln.Meter(sr)
    # El limitador de Pedalboard sube el nivel hasta 0 dB; se compensa con Gain y se ajusta en 3 pasadas.
    # 1.5 dB extra bajo el techo: el pico verdadero (entre muestras) y el códec AAC suben ~1 dB el pico medido
    lim = Pedalboard([Limiter(threshold_db=peak_db, release_ms=60), Gain(gain_db=peak_db - 1.5)])
    loud0 = meter.integrated_loudness(audio)
    g = (target_lufs - loud0) if np.isfinite(loud0) else 0.0
    out = audio
    for _ in range(5):  # ganancia de entrada -> limitador -> medir; corregir hasta llegar al objetivo
        out = lim((audio * 10 ** (g / 20)).astype(np.float32).T, sr).T
        loud = meter.integrated_loudness(out)
        if not np.isfinite(loud) or abs(target_lufs - loud) < 0.3:
            break
        g += target_lufs - loud
    sf.write(str(wav_out), out, sr, subtype="PCM_16")
    return Path(wav_out)
