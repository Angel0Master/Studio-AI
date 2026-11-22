"""Voz: Chatterbox (expresiva, clona una voz de referencia), Kokoro (rápida y clara)
y edge-tts (respaldo en línea). Todos devuelven tiempos por palabra.

Uso:
    nar = synthesize_lines(["Line one.", "Line two."], "out.wav",
                           engine="kokoro", voice="am_michael")
    nar.words  -> [Word(text, start, end), ...]  tiempos en segundos
    nar.spans  -> [(inicio, fin) de cada línea]  para sincronizar escenas
"""
from __future__ import annotations

import asyncio
import hashlib
import json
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
    if lang == "a" and voice[:1] == "b":
        lang = "b"  # voces británicas (bf_/bm_)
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


# ---------------------------------------------------------------- Chatterbox
_CB = {}


def _chatterbox_model():
    if "m" not in _CB:
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        from chatterbox.tts import ChatterboxTTS  # import tardío: es pesado

        _CB["m"] = ChatterboxTTS.from_pretrained(device="cpu")
    return _CB["m"]


def reference_voice(voice: str, cache_dir: str | Path) -> Path:
    """Voz de referencia para Chatterbox: si `voice` es un .wav lo usa tal cual; si es una
    voz de Kokoro (p. ej. am_echo), genera ~10 s de muestra una sola vez y la guarda."""
    if str(voice).lower().endswith((".wav", ".mp3")):
        return Path(voice)
    ref = Path(cache_dir) / f"ref_{voice}.wav"
    if not ref.exists():
        ref.parent.mkdir(parents=True, exist_ok=True)
        text = ("Nobody tells you why this happens, but here's the crazy part. "
                "Most people get it wrong, and the real answer is way more interesting.")
        audio, _ = _kokoro_line(text, voice, 1.0, "a")
        sf.write(ref, audio, SR)
    return ref


def _chatterbox_line(text: str, ref: Path, exaggeration: float, cfg_weight: float) -> tuple[np.ndarray, list[Word]]:
    import torch

    m = _chatterbox_model()
    with torch.inference_mode():
        wav = m.generate(text, audio_prompt_path=str(ref), exaggeration=exaggeration, cfg_weight=cfg_weight)
    audio = wav.squeeze().cpu().numpy().astype(np.float32)
    if m.sr != SR:  # remuestrear a 24 kHz
        audio = np.interp(np.linspace(0, len(audio), int(len(audio) * SR / m.sr), endpoint=False),
                          np.arange(len(audio)), audio).astype(np.float32)
    audio = _trim_silence(audio)
    tmp = Path(os.environ.get("TEMP", "/tmp")) / f"_cb_{os.getpid()}.wav"
    sf.write(tmp, audio, SR)
    from ..subtitles.align import words_from_audio

    heard = words_from_audio(tmp, language="en")
    tmp.unlink(missing_ok=True)
    return audio, _match_script(text, heard)


def _trim_silence(a: np.ndarray, thr: float = 0.01) -> np.ndarray:
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx):
        return a
    return a[max(0, idx[0] - int(0.03 * SR)): idx[-1] + int(0.08 * SR)]


def _match_script(text: str, heard: list[Word]) -> list[Word]:
    """Usa los tiempos de Whisper pero con las palabras exactas del guion."""
    script = text.split()
    if len(script) == len(heard):
        return [Word(sw, h.start, h.end) for sw, h in zip(script, heard)]
    if not heard:
        return []
    # Distinto número de palabras: reparte el guion proporcionalmente en el tiempo oído.
    t0, t1 = heard[0].start, heard[-1].end
    weights = np.array([max(len(w), 2) for w in script], dtype=float)
    edges = t0 + (t1 - t0) * np.concatenate([[0], np.cumsum(weights) / weights.sum()])
    return [Word(w, float(edges[i]), float(edges[i + 1])) for i, w in enumerate(script)]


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
    opts: dict | None = None,
) -> Narration:
    """Sintetiza varias líneas en un solo WAV con tiempos por palabra y por línea.

    Si el motor principal falla y hay `fallback` ({motor, voz}), usa el respaldo.
    """
    cache = _cache_paths(lines, engine, voice, speed, gap, opts)
    if cache and cache[0].exists() and cache[1].exists():  # misma narración ya generada antes
        import shutil

        out_wav = Path(out_wav)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(cache[0], out_wav)
        d = json.loads(cache[1].read_text())
        return Narration(out_wav, d["duration"], [Word(**w) for w in d["words"]],
                         [tuple(x) for x in d["spans"]], d["engine"], d["voice"])
    try:
        nar = _synth(lines, out_wav, engine, voice, speed, gap, lang, opts)
        if cache:
            import shutil

            cache[0].parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(nar.wav, cache[0])
            cache[1].write_text(json.dumps({"duration": nar.duration, "engine": nar.engine, "voice": nar.voice,
                                            "spans": nar.spans,
                                            "words": [w.__dict__ for w in nar.words]}))
        return nar
    except Exception as e:  # noqa: BLE001
        if not fallback:
            raise
        if logger:
            logger.warning("Voz %s falló (%s). Usando respaldo %s.", engine, e, fallback)
        return _synth(lines, out_wav, fallback["motor"], fallback["voz"], speed, gap, lang)


def _cache_paths(lines, engine, voice, speed, gap, opts):
    opts = opts or {}
    if not opts.get("ref_dir"):
        return None
    key = hashlib.md5(json.dumps([lines, engine, voice, speed, gap, opts.get("energias"), opts.get("cfg"),
                                  opts.get("exageracion"), opts.get("voces")], sort_keys=True).encode()).hexdigest()[:16]
    d = Path(opts["ref_dir"]) / "cache"
    return d / f"{key}.wav", d / f"{key}.json"


def _synth(lines, out_wav, engine, voice, speed, gap, lang, opts=None) -> Narration:
    opts = opts or {}
    pieces, words, spans, t = [], [], [], 0.0
    voces = opts.get("voces") or []  # voz por línea (personajes en story); None = la principal
    refs: dict[str, Path] = {}

    def _ref(v):
        if v not in refs:
            refs[v] = reference_voice(v, opts.get("ref_dir", Path(out_wav).parent))
        return refs[v]
    silence = np.zeros(int(gap * SR), np.float32)
    energias = opts.get("energias") or []
    for li, line in enumerate(lines):
        v = (voces[li] if li < len(voces) and voces[li] else voice)
        if engine == "kokoro":
            audio, ws = _kokoro_line(line, v, speed, lang)
        elif engine == "edge":
            audio, ws = _edge_line(line, voice, speed)
        elif engine == "chatterbox":
            ex = float(energias[li]) if li < len(energias) else float(opts.get("exageracion", 0.65))
            cfg = max(0.25, float(opts.get("cfg", 0.35)) - (ex - 0.65) * 0.3)  # más energía = más suelto
            audio, ws = _chatterbox_line(line, _ref(v), ex, cfg)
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


def insert_pauses(nar: Narration, pauses_after: list[float], out_wav: str | Path) -> Narration:
    """Reconstruye la narración insertando silencios después de cada línea
    (p. ej. la cuenta regresiva del quiz). `pauses_after[i]` = segundos tras la línea i."""
    audio, sr = sf.read(nar.wav, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    pieces, words, spans, t = [], [], [], 0.0
    for i, (s0, s1) in enumerate(nar.spans):
        seg = audio[int(s0 * sr):int(s1 * sr)]
        shift = t - s0
        words += [Word(w.text, w.start + shift, w.end + shift) for w in nar.words if s0 - 0.01 <= w.start < s1]
        dur = len(seg) / sr
        spans.append((t, t + dur))
        pause = pauses_after[i] if i < len(pauses_after) else 0.0
        pieces += [seg, np.zeros(int(pause * sr), np.float32)]
        t += dur + pause
    full = np.concatenate(pieces)
    out_wav = Path(out_wav)
    sf.write(out_wav, full, sr)
    return Narration(out_wav, len(full) / sr, words, spans, nar.engine, nar.voice)
