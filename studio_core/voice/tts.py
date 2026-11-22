"""Voz: Kokoro TTS (principal, local y gratis) con respaldo en edge-tts.

Uso:
    nar = synthesize_lines(["Line one.", "Line two."], "out.wav",
                           engine="kokoro", voice="am_michael")
    nar.words  -> [Word(text, start, end), ...]  tiempos en segundos
    nar.spans  -> [(inicio, fin) de cada línea]  para sincronizar escenas
"""
from __future__ import annotations

import asyncio
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 24000
PUNCT = set(".,!?;:…\"')]-—")


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Narration:
    wav: Path
    duration: float
    words: list[Word] = field(default_factory=list)
    spans: list[tuple[float, float]] = field(default_factory=list)
    engine: str = ""
    voice: str = ""


# ---------------------------------------------------------------- Kokoro
_KOKORO = {}


def _kokoro_pipeline(lang: str = "a"):
    if lang not in _KOKORO:
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        from kokoro import KPipeline  # import tardío: es pesado

        _KOKORO[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    return _KOKORO[lang]


def _kokoro_line(text: str, voice: str, speed: float, lang: str) -> tuple[np.ndarray, list[Word]]:
    pipe = _kokoro_pipeline(lang)
    chunks, words, offset = [], [], 0.0
    for res in pipe(text, voice=voice, speed=speed):
        audio = np.asarray(res.audio, dtype=np.float32)
        for t in res.tokens or []:
            if t.start_ts is None or t.end_ts is None:
                continue
            if t.text and all(c in PUNCT for c in t.text) and words:
                words[-1].text += t.text  # pega la puntuación a la palabra anterior
                continue
            words.append(Word(t.text, offset + t.start_ts, offset + t.end_ts))
        chunks.append(audio)
        offset += len(audio) / SR
    return np.concatenate(chunks) if chunks else np.zeros(0, np.float32), words


# ---------------------------------------------------------------- edge-tts
def _decode_to_array(data: bytes) -> np.ndarray:
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"],
        input=data, capture_output=True, check=True,
    ).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def _edge_line(text: str, voice: str, speed: float) -> tuple[np.ndarray, list[Word]]:
    import edge_tts

    rate = f"{round((speed - 1) * 100):+d}%"
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")

    async def run():
        com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary", proxy=proxy)
        audio, words = bytearray(), []
        async for ch in com.stream():
            if ch["type"] == "audio":
                audio += ch["data"]
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append(Word(ch["text"], s, s + ch["duration"] / 1e7))
        return bytes(audio), words

    data, words = asyncio.run(run())
    return _decode_to_array(data), words


# ---------------------------------------------------------------- público
def synthesize_lines(
    lines: list[str],
    out_wav: str | Path,
    engine: str = "kokoro",
    voice: str = "am_michael",
    speed: float = 1.0,
    gap: float = 0.12,
    lang: str = "a",
    fallback: dict | None = None,
    logger=None,
) -> Narration:
    """Sintetiza varias líneas en un solo WAV con tiempos por palabra y por línea.

    Si el motor principal falla y hay `fallback` ({motor, voz}), usa el respaldo.
    """
    try:
        return _synth(lines, out_wav, engine, voice, speed, gap, lang)
    except Exception as e:  # noqa: BLE001
        if not fallback:
            raise
        if logger:
            logger.warning("Voz %s falló (%s). Usando respaldo %s.", engine, e, fallback)
        return _synth(lines, out_wav, fallback["motor"], fallback["voz"], speed, gap, lang)


def _synth(lines, out_wav, engine, voice, speed, gap, lang) -> Narration:
    pieces, words, spans, t = [], [], [], 0.0
    silence = np.zeros(int(gap * SR), np.float32)
    for line in lines:
        if engine == "kokoro":
            audio, ws = _kokoro_line(line, voice, speed, lang)
        elif engine == "edge":
            audio, ws = _edge_line(line, voice, speed)
        else:
            raise ValueError(f"Motor de voz desconocido: {engine}")
        dur = len(audio) / SR
        words += [Word(w.text, w.start + t, w.end + t) for w in ws]
        spans.append((t, t + dur))
        pieces += [audio, silence]
        t += dur + gap
    full = np.concatenate(pieces) if pieces else np.zeros(SR, np.float32)
    peak = float(np.max(np.abs(full))) or 1.0
    full = (full / peak * 0.89).astype(np.float32)  # normaliza a ~-1 dBFS
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, full, SR)
    return Narration(out_wav, len(full) / SR, words, spans, engine, voice)
