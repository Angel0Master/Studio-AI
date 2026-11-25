"""Montaje con ffmpeg: escenas con movimiento (Ken Burns), mezcla de audio
con música baja que se agacha bajo la voz, efectos de sonido y subtítulos."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class FFmpegError(RuntimeError):
    pass


def run_ffmpeg(args: list[str], cwd: str | Path | None = None) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise FFmpegError(f"ffmpeg falló:\n{p.stderr[-2000:]}")


def probe_duration(path: str | Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


# ------------------------------------------------------------------ video
@dataclass
class Scene:
    image: Path
    duration: float
    motion: str = "in"  # in | out | left | right | up | still


def _zoompan(motion: str, frames: int, w: int, h: int, fps: int) -> str:
    n = max(frames - 1, 1)
    p = f"(on/{n})"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    z, x, y = "1.0", cx, cy
    if motion == "in":
        z = f"1.0+0.12*{p}"
    elif motion == "out":
        z = f"1.14-0.12*{p}"
    elif motion == "left":
        z, x = "1.12", f"(iw-iw/zoom)*(1-{p})"
    elif motion == "right":
        z, x = "1.12", f"(iw-iw/zoom)*{p}"
    elif motion == "up":
        z, y = "1.12", f"(ih-ih/zoom)*(1-{p})"
    # Escalar al doble antes de zoompan evita el temblor típico.
    return (f"scale={w * 2}:{h * 2},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},"
            f"setsar=1,format=yuv420p")


def scenes_to_video(scenes: list[Scene], out: str | Path, w: int = 1080, h: int = 1920, fps: int = 30) -> Path:
    """Une escenas (imágenes) con movimiento y cortes secos en un video sin audio."""
    args, filters, labels = [], [], []
    for i, sc in enumerate(scenes):
        frames = max(1, round(sc.duration * fps))
        args += ["-i", str(sc.image)]
        filters.append(f"[{i}:v]{_zoompan(sc.motion, frames, w, h, fps)}[v{i}]")
        labels.append(f"[v{i}]")
    filters.append(f"{''.join(labels)}concat=n={len(scenes)}:v=1:a=0[out]")
    out = Path(out)
    run_ffmpeg([*args, "-filter_complex", ";".join(filters), "-map", "[out]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", str(fps), str(out)])
    return out


# ------------------------------------------------------------------ audio
@dataclass
class Sfx:
    path: Path
    at: float
    db: float = -10.0


@dataclass
class AudioMix:
    voice: Path
    duration: float
    music: Path | None = None
    music_db: float = -24.0
    voice_db: float = 0.0
    sfx: list[Sfx] = field(default_factory=list)


def mix_audio(mix: AudioMix, out: str | Path) -> Path:
    """Voz + música (en loop, baja y con 'ducking' bajo la voz) + efectos en sus tiempos."""
    d = mix.duration
    voice_path = Path(mix.voice)
    try:  # cadena de voz de estudio con Pedalboard (Spotify)
        from .audio_fx import enhance_voice

        voice_path = enhance_voice(mix.voice, Path(out).with_name("voice_studio.wav"))
        voice_fx = "anull"
    except Exception:  # noqa: BLE001  respaldo: ecualizador y compresor de ffmpeg
        voice_fx = ("highpass=f=90,equalizer=f=200:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1.2:g=4,"
                    "equalizer=f=10000:t=h:w=2000:g=2,acompressor=threshold=-20dB:ratio=3.5:attack=4:release=60:makeup=4")
    args = ["-i", str(voice_path)]
    f = [f"[0:a]aresample=48000,{voice_fx},volume={mix.voice_db}dB,apad,atrim=0:{d}[vo]"]
    parts = []
    idx = 1
    if mix.music:
        args += ["-stream_loop", "-1", "-i", str(mix.music)]
        f.append("[vo]asplit=2[vmain][vkey]")
        f.append(f"[{idx}:a]aresample=48000,atrim=0:{d},volume={mix.music_db}dB,"
                 f"afade=t=out:st={max(d - 1.0, 0)}:d=1[mraw]")
        f.append("[mraw][vkey]sidechaincompress=threshold=0.06:ratio=2.5:attack=30:release=400[mus]")
        parts += ["[vmain]", "[mus]"]
        idx += 1
    else:
        parts.append("[vo]")
    # Mismo efecto muy seguido cansa: dejar al menos 5 s entre dos efectos iguales.
    kept, last = [], {}
    for sx in sorted(mix.sfx, key=lambda x: x.at):
        key = Path(sx.path).name
        if any(k in key for k in ("tick", "crunch", "chillido", "viento", "lluvia")) or sx.at - last.get(key, -99) >= 5.0:
            kept.append(sx)
            last[key] = sx.at
    for s in kept:
        args += ["-i", str(s.path)]
        ms = int(s.at * 1000)
        f.append(f"[{idx}:a]aresample=48000,volume={s.db}dB,adelay={ms}|{ms}[s{idx}]")
        parts.append(f"[s{idx}]")
        idx += 1
    f.append(f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:duration=first,"
             f"alimiter=limit=0.95,atrim=0:{d}[aout]")
    out = Path(out)
    run_ffmpeg([*args, "-filter_complex", ";".join(f), "-map", "[aout]", "-ac", "2", "-c:a", "pcm_s16le", str(out)])
    try:  # volumen final estándar de redes: -14 LUFS, techo -1 dB
        from .audio_fx import master

        raw = Path(out).with_name("mix_raw.wav")
        Path(out).replace(raw)
        master(raw, out)
    except Exception:  # noqa: BLE001  si el master falla, usar la mezcla sin masterizar (nunca perder el audio)
        raw = Path(out).with_name("mix_raw.wav")
        if not Path(out).exists() and raw.exists():
            raw.replace(out)
    return out


# ------------------------------------------------------------------ final
def compose(video: str | Path, audio: str | Path, ass: str | Path, fonts_dir: str | Path, out: str | Path,
            duration: float, fps: int = 30) -> Path:
    """Video + subtítulos ASS quemados + audio -> MP4 listo para Shorts/TikTok/Reels."""
    ass = Path(ass).resolve()
    # Rutas relativas dentro del filtro: evita problemas con 'C:\' en Windows.
    fonts_rel = os.path.relpath(Path(fonts_dir).resolve(), ass.parent).replace("\\", "/")
    vf = f"ass={ass.name}:fontsdir={fonts_rel},format=yuv420p"
    out = Path(out).resolve()
    run_ffmpeg(["-i", str(Path(video).resolve()), "-i", str(Path(audio).resolve()), "-vf", vf,
                "-map", "0:v", "-map", "1:a", "-t", f"{duration:.3f}", "-r", str(fps),
                "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
                "-profile:v", "high",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)],
               cwd=ass.parent)
    return out
