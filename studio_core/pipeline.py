"""Pipeline base reutilizable: guion narrado -> voz -> escenas -> subtítulos -> MP4.

Formato del guion (dict):
    {
      "id": "demo_001",
      "hook": "Why are airplanes white?",        # texto en pantalla desde el frame 1
      "lines": [
        {"text": "Narración...", "card": "TEXTO GRANDE", "sfx": "ding"},  # sfx opcional
        ...
      ]
    }
Cada línea es una escena; si dura más de ~3 s se parte para que haya un cambio
visual cada 1.5-3 s (regla del motor de viralidad).
"""
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

from .assets import ensure_sfx_pack, log_asset
from .config import Project
from .montage import AudioMix, Scene, Sfx, compose, make_card, mix_audio, scenes_to_video
from .subtitles.brand_layers import add_brand_layers, brand_builder
from .voice import synthesize_lines

MOTIONS = ["in", "left", "out", "right", "up"]
VARIANTS = ["gradient", "band", "dots", "burst"]
MAX_SCENE = 3.0


def render_narrated(project: Project, script: dict, out_dir: str | Path | None = None,
                    sub_style: str = "bold_pop", variants: list[str] | None = None,
                    music: Path | None = None, logger=None) -> dict:
    b = project.brand
    v, voz, aud = b["video"], b["voz"], b["audio"]
    work = Path(out_dir or project.output_dir / script["id"])
    tmp = work / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    say = logger.info if logger else print

    def _log(path, tipo, fuente, licencia):
        rel = Path(path).resolve().relative_to(project.root) if Path(path).resolve().is_relative_to(project.root) else path
        log_asset(project.assets_log, rel, tipo, fuente, licencia, usado_en=script["id"])

    sfx = ensure_sfx_pack(project.sfx_dir, project.music_dir, log=_log)
    if music is None:
        real = sorted(p for p in project.music_dir.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"}
                      and not p.name.startswith("gen_"))
        music = real[0] if real else sfx["music_placeholder"]

    # 1) Voz
    say("Voz: %s / %s" % (voz["motor"], voz["narrador"]))
    lines = [ln["text"] for ln in script["lines"]]
    nar = synthesize_lines(lines, tmp / "voice.wav", engine=voz["motor"], voice=voz["narrador"],
                           speed=float(voz.get("velocidad", 1.0)), fallback=voz.get("respaldo"), logger=logger)
    tail = float(b.get("cierre_loop", {}).get("destello_logo_seg", 0.3)) + 0.15
    total = nar.duration + tail

    # 2) Escenas (tarjetas con movimiento)
    say("Escenas…")
    colors = b["colores"]
    title_font, _ = project.font("gancho")
    variants = variants or VARIANTS
    var_cycle, mot_cycle = itertools.cycle(variants), itertools.cycle(MOTIONS)
    scenes, cut_times = [], []
    starts = [0.0] + [nar.spans[i + 1][0] for i in range(len(nar.spans) - 1)]
    ends = starts[1:] + [total]
    for i, (ln, s, e) in enumerate(zip(script["lines"], starts, ends)):
        dur = e - s
        parts = max(1, math.ceil(dur / MAX_SCENE))
        for k in range(parts):
            variant = next(var_cycle)
            img = make_card(tmp / f"card_{i:02d}_{k}.png", ln.get("card", ""), colors, title_font,
                            variant=variant, seed=hash((script["id"], i, k)) & 0xFFFF)
            scenes.append(Scene(img, dur / parts, next(mot_cycle)))
            t0 = s + k * dur / parts
            if t0 > 0:
                cut_times.append(t0)
    video = scenes_to_video(scenes, tmp / "video.mp4", v["ancho"], v["alto"], v["fps"])

    # 3) Audio: voz + música baja + efectos
    sfx_events = [Sfx(sfx["pop"], 0.0, aud["sfx_db"])]
    sfx_events += [Sfx(sfx["whoosh"], max(0, t - 0.15), aud["sfx_db"] - 6) for t in cut_times]
    for ln, (s, _) in zip(script["lines"], nar.spans):
        if ln.get("sfx") in sfx:
            sfx_events.append(Sfx(sfx[ln["sfx"]], s, aud["sfx_db"]))
    audio = mix_audio(AudioMix(nar.wav, total, music, aud["musica_db"], aud["voz_db"], sfx_events), tmp / "mix.wav")

    # 4) Subtítulos + capas de marca
    builder, cfg = brand_builder(project, sub_style)
    builder.add_karaoke(nar.words, "Sub", cfg, cfg["_activo"])
    hook_end = min(2.6, nar.spans[0][1] + 0.2) if nar.spans else 2.5
    add_brand_layers(builder, project, total, script.get("hook"), hook_end)
    ass = builder.write(tmp / "subs.ass")

    # 5) Render final
    say("Render final…")
    final = compose(video, audio, ass, project.fonts_dir, work / f"{script['id']}.mp4", total, v["fps"])
    meta = {
        "id": script["id"], "archivo": str(final), "duracion": round(total, 2), "escenas": len(scenes),
        "plantilla_subtitulos": sub_style, "voz": f"{nar.engine}:{nar.voice}", "musica": Path(music).name,
        "hook": script.get("hook"),
    }
    (work / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta
