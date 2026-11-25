"""Tiempos por palabra con faster-whisper, para audio que no trae tiempos
(clips de campañas, voces externas)."""
from __future__ import annotations

import os
from pathlib import Path

from ..voice.tts import Word

_MODELS: dict[str, object] = {}


def load_16k(audio_path: str | Path):
    """Audio -> numpy float32 mono 16 kHz usando ffmpeg. Así faster-whisper no depende de la versión de PyAV."""
    import subprocess

    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio_path), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def words_from_audio(audio_path: str | Path, model: str = "base.en", language: str | None = None) -> list[Word]:
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from faster_whisper import WhisperModel

    if model not in _MODELS:
        _MODELS[model] = WhisperModel(model, device="cpu", compute_type="int8")
    segments, _ = _MODELS[model].transcribe(load_16k(audio_path), word_timestamps=True, language=language)
    return [Word(w.word.strip(), float(w.start), float(w.end)) for s in segments for w in (s.words or [])]
