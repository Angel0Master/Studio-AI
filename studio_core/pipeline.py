"""Pipeline base reutilizable: guion narrado -> voz -> escenas animadas -> textos -> MP4.

Formato del guion (dict):
    {
      "id": "demo_001",
      "hook": "Why are airplanes white?",     # en pantalla desde el frame 1
      "lines": [
        {"text": "Narración…",                # lo que dice el narrador
         "card": "Titular corto",             # titular cinético en pantalla
         "emoji": "✈️",                        # sticker animado (opcional)
         "broll": "airliner takeoff",         # búsqueda de stock (opcional)
         "broll_kind": "video",               # video | photo
         "sfx": "ding"},                      # efecto extra (opcional)
      ]
    }
Cada línea es una escena; si dura más de 3 s se parte en sub-tomas con otra cámara o imagen
(cambio visual cada 1.5-3 s, regla del motor de viralidad).
"""
from __future__ import annotations

import os

import itertools
import json
import math
import re
from pathlib import Path

from .assets import ensure_sfx_pack, log_asset
from .assets.emoji import emoji_png
from .assets.stock import StockLibrary, credit_line
from .config import Project
from .montage import AudioMix, Sfx, compose, mix_audio
from .montage.motion import MotionScene, render_motion
from .subtitles.brand_layers import add_brand_layers, add_cta, add_headline, brand_builder
from .voice import change_tempo, synthesize_lines

TRANSITIONS = ["whip", "flash", "whip", "zoom"]
MAX_SCENE = 1.6  # como los virales: imagen nueva cada ~1.5 s
EMPH = re.compile(r"\*([^*]+)\*")


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9%$']", "", t.lower())


def _rel(project: Project, path) -> str:
    p = Path(path).resolve()
    return str(p.relative_to(project.root)) if p.is_relative_to(project.root) else str(path)


CARTOON_STYLE = ("flat 2D cartoon vector illustration background, thick dark outlines, flat colors, simple shapes, "
                 "animated explainer show style, empty scene, no people, no characters, no text, vertical composition")


def _cartoon_bg(project: Project, fondo: str, log_fn):
    """Fondo de caricatura: IA (mismo texto = mismo dibujo, para continuidad) + filtro de caricatura."""
    import hashlib

    import cv2
    import numpy as np

    from .assets.ai_images import ai_image

    seed = int(hashlib.md5(fondo.lower().encode()).hexdigest()[:6], 16) % 100000
    img = ai_image(f"{fondo}, {CARTOON_STYLE}", project.root / "assets" / "ia", seed=seed, log_fn=log_fn)
    if not img:
        return None
    out = img.with_name(img.stem + "_toon2.jpg")
    if not out.exists():
        a = cv2.imread(str(img))
        b = cv2.edgePreservingFilter(a, flags=1, sigma_s=60, sigma_r=0.45)  # colores planos, bordes nítidos
        hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[..., 1] *= 1.35                       # más saturado (caricatura)
        hsv[..., 2] = hsv[..., 2] * 1.08 + 10     # más luminoso
        b = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)
        g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
        ed = cv2.dilate(cv2.Canny(cv2.GaussianBlur(g, (5, 5), 0), 60, 140), np.ones((2, 2), np.uint8))
        b[ed > 0] = (40, 30, 35)                  # contornos finos
        cv2.imwrite(str(out), b, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return out


def _voice_envelope(wav, total: float, fps: int):
    """Nivel de voz 0-1 por frame (para la boca de la mascota)."""
    import numpy as np
    import soundfile as sf

    a, sr = sf.read(str(wav), dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    n = int(total * fps)
    hop = sr / fps
    env = np.zeros(n, np.float32)
    for f in range(n):
        seg = a[int(f * hop):int((f + 1) * hop)]
        env[f] = float(np.sqrt((seg ** 2).mean())) if len(seg) else 0.0
    peak = np.percentile(env[env > 0], 95) if (env > 0).any() else 1.0
    return np.clip(env / (peak or 1.0), 0, 1)


def _iso_beats(lines, starts, ends):
    """Beats del diorama; en las frases con giro ("but here's...") marca solo un círculo rojo en lo importante."""
    beats = []
    for ln, s_, e_ in zip(lines, starts, ends):
        b = dict(ln.get("iso", {}), t0=s_, t1=e_)
        t = ln["text"].lower()
        if not b.get("circulo") and any(k in t for k in ("but here's", "wait for it", "crazy part", "here's the fix")):
            ref = (b.get("etiquetas") or [{}])[0].get("en") or (b.get("efectos") or [{}])[0].get("en") or \
                (b.get("camara") or {}).get("ver")
            if ref:
                b["circulo"] = {"en": ref, "radio": 1.1}
        beats.append(b)
    return beats


def _fresh(item, uses: dict) -> bool:
    n = uses.get(item.path, 0)
    return n == 0 or (item.kind == "video" and n < 2)


def _web_styles() -> list[str]:
    from pathlib import Path as _P

    return sorted(p.stem for p in (_P(__file__).parent / "montage" / "web" / "plantillas").glob("*.html")
                  if not p.stem.startswith("_"))


WEB_STYLES = _web_styles()  # plantillas web disponibles (dashboard, …)
WEB_SUBS = {"dashboard": "clean_bajo", "espacio": "clean_bajo", "noche": "clean_bajo", "mapa": "clean_bajo", "lapiz": "doodle"}

def rango_cortes(project: Project) -> tuple[float, float]:
    """Cambio visual cada X-Y s (playbook.yaml: retencion.cambio_visual_cada_seg)."""
    from .config import load_yaml

    lo, hi = load_yaml(project.root / "config" / "playbook.yaml")["retencion"]["cambio_visual_cada_seg"]
    return float(lo), float(hi)


def subtomas(t0: float, t1: float, rango: tuple[float, float] = (1.5, 3.0)) -> list[tuple[float, float]]:
    """Parte [t0, t1] en tomas iguales de rango[0]-rango[1] s (apunta al centro del rango; nunca más de rango[1])."""
    lo, hi = rango
    d = t1 - t0
    n = max(1, min(round(d / ((lo + hi) / 2)), int(d // lo)))
    n = max(n, math.ceil(d / hi - 1e-9))
    return [(t0 + d * k / n, t0 + d * (k + 1) / n) for k in range(n)]


assert all(b - a <= 3.0 + 1e-6 for d in (0.8, 2.9, 3.1, 4.6, 7.3, 12.0) for a, b in subtomas(0, d))
assert len(subtomas(0, 2.9)) == 1 and len(subtomas(0, 7.3)) == 3

# Plano alterno para la sub-toma siguiente (nunca el mismo plano dos veces seguidas)
ALT_PLANO = {"general": "primer", "primer": "medio", "medio": "contrapicado", "contrapicado": "primer",
             "picado": "medio", "detalle": "medio"}
AUTO_PLANOS = ["general", "primer", "medio", "contrapicado", "primer", "medio", "picado"]  # igual que blender3d/scene.py
ANGULOS = [40, -35, 60, -50, 20, -60, 35]


def plan_tomas_3d(beats: list[dict], rango: tuple[float, float]) -> None:
    """Parte cada frase del 3D en sub-tomas ≤ rango[1] s; cada sub-toma cambia solo la cámara
    (plano, lado o distancia), nunca la acción. Dos tomas seguidas nunca repiten encuadre."""
    prev, n = None, 0
    for i, b in enumerate(beats):
        cm = b.get("camara") or {}
        plano = cm.get("plano") or AUTO_PLANOS[i % len(AUTO_PLANOS)]
        b["tomas"] = []
        for k, (t0, t1) in enumerate(subtomas(b["t0"], b["t1"], rango)):
            tk = {"t0": t0, "t1": t1}
            if "dist" in cm:  # encuadre fijo (p. ej. de frente a un corte): alternar distancia
                tk["dist"] = float(cm["dist"]) * (0.68 if k % 2 else 1.0)
                tk["plano"] = plano
            else:
                if k > 0 or (prev and prev[0] == cm.get("ver") and prev[1] == plano):
                    plano = ALT_PLANO.get(plano, "medio")
                tk["plano"] = plano
                tk["angulo"] = cm.get("angulo", ANGULOS[n % len(ANGULOS)]) if k == 0 else ANGULOS[n % len(ANGULOS)]
            b["tomas"].append(tk)
            prev = (cm.get("ver"), tk["plano"], tk.get("dist"))
            n += 1


def punch_in(video: Path, cortes: list[float], total: float, rango: tuple[float, float], out: Path) -> tuple[Path, list[float]]:
    """Si una toma dura más de rango[1] s (motores de una sola toma: web, 2.5D, Manim, pizarra),
    la parte con cortes de cámara: acercamiento alterno de la misma imagen (punch-in)."""
    import subprocess

    bounds = sorted(set(round(c, 3) for c in cortes if c < total)) + [total]
    nuevos, zoom = [], []
    for a, b_ in zip(bounds, bounds[1:]):
        for k, (t0, t1) in enumerate(subtomas(a, b_, rango)[1:], 1):
            nuevos.append(t0)
            if k % 2:
                zoom.append((t0, t1))
    if not nuevos:
        return video, bounds[:-1]
    en = "+".join(f"between(t,{a:.3f},{b_:.3f})" for a, b_ in zoom)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-filter_complex",
                    f"[0:v]split[a][b];[b]crop=iw/1.18:ih/1.18,scale=iw*1.18:ih*1.18[z];"
                    f"[a][z]overlay=enable='{en}'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out, sorted(bounds[:-1] + nuevos)


SHOTS = ["", ", close-up detail shot", ", wide establishing shot", ", dramatic low angle", ", top-down view"]


def _ai_fallback(project: Project, query: str, i: int, log_fn, variant: int = 0):
    """Si no hay stock (sin clave de Pixabay o límite de uso), genera una foto realista con IA.
    `variant` cambia el encuadre para que dos tomas seguidas nunca se vean iguales."""
    from .assets.ai_images import ai_image
    from .assets.stock import StockItem

    img = ai_image(f"photorealistic photo of {query}{SHOTS[variant % len(SHOTS)]}, cinematic lighting, high detail, "
                   "vertical composition, no text", project.root / "assets" / "ia", seed=1000 + i, log_fn=log_fn,
                   retries=4)
    return StockItem(str(img), "photo", "Pollinations.ai (IA)", "AI", "", "", f"ai:{img.stem}") if img else None


def line_energies(lines: list[dict], base: float = 0.65) -> list[float]:
    """Energía de la voz por frase (combinación de estilos): gancho y remate con fuerza,
    giros ("but", "here's the crazy part", preguntas) enérgicos, explicaciones normales.
    Una línea puede fijarla a mano con "energia": 0.3-0.9."""
    out = []
    n = len(lines)
    for i, ln in enumerate(lines):
        if "energia" in ln:
            out.append(float(ln["energia"]))
            continue
        t = ln["text"].lower()
        if i == 0:
            e = 0.85
        elif i == n - 1:
            e = 0.8
        elif any(k in t for k in ("but ", "here's", "crazy", "insane", "actually", "wrong", "secret")) \
                or t.rstrip().endswith(("?", "!")):
            e = 0.78
        elif t.count("*") >= 4:
            e = 0.7
        else:
            e = max(0.4, base - 0.15)
        out.append(e)
    return out


def render_narrated(project: Project, script: dict, out_dir: str | Path | None = None,
                    sub_style: str = "bold_pop", music: Path | None = None, logger=None) -> dict:
    b = project.brand
    v, voz, aud = b["video"], b["voz"], b["audio"]
    voz = dict(voz, **(script.get("voz_ajustes") or {}))  # p.ej. historias: narrador más rápido (tempo)
    aud = dict(aud, **(script.get("audio_ajustes") or {}))
    vid_id = script["id"]
    work = Path(out_dir or project.output_dir / vid_id)
    tmp = work / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    say = logger.info if logger else print

    def _log(path, tipo, fuente, licencia):
        log_asset(project.assets_log, _rel(project, path), tipo, fuente, licencia, usado_en=vid_id)

    def _log_stock(item, used_in):
        log_asset(project.assets_log, _rel(project, item.path), item.kind, item.source, item.license,
                  url=item.url, autor=item.author, usado_en=used_in)

    sfx = ensure_sfx_pack(project.sfx_dir, project.music_dir, log=_log)
    m3d0 = dict(b.get("motor_3d", {}))
    if script.get("estilo") == "escenas3d":  # tomas 3D en Blender; sin Blender -> stock con búsquedas de cada línea
        from .montage.blender3d.run import available as _blender_ok

        if not _blender_ok(m3d0):
            say("No encontré Blender: el estilo escenas3d pasa a stock.")
            script = dict(script, estilo="stock")
    if music is None:
        from .assets.music_lib import pick_music

        music, music_credit = pick_music(project, script.get("formato", ""), _log, logger, script=script)
    else:
        music_credit = None

    # 1) Voz
    say(f"Voz: {voz['motor']} / {voz['narrador']}")
    lines = script["lines"]
    clean = [EMPH.sub(r"\1", ln["text"]) for ln in lines]
    nar = synthesize_lines(clean, tmp / "voice.wav", engine=voz["motor"],
                           voice=voz["narrador"], speed=float(voz.get("velocidad", 1.0)), gap=0.06,
                           fallback=voz.get("respaldo"), logger=logger,
                           opts={"exageracion": voz.get("exageracion", 0.65), "cfg": voz.get("cfg", 0.35),
                                 "energias": line_energies(lines, float(voz.get("exageracion", 0.65))),
                                 "voces": [ln.get("voz") for ln in lines],
                                 "log": (logger.info if logger else print),
                                 "ref_dir": project.root / "assets" / "voz"})

    if voz.get("motor") == "chatterbox":  # Chatterbox no tiene velocidad: se acelera después, sin cambiar el tono
        nar = change_tempo(nar, float(voz.get("tempo", 1.12)), tmp / "voice_fast.wav")

    # Palabras clave (*así* en el guion): índices y tiempos para énfasis visual.
    emph_idx, punches = set(), []
    for i, ln in enumerate(lines):
        s0, s1 = nar.spans[i]
        targets = [_norm(t) for ph in EMPH.findall(ln["text"]) for t in ph.split()]
        for gi, wd in enumerate(nar.words):
            if s0 - 0.01 <= wd.start <= s1 and _norm(wd.text) in targets:
                emph_idx.add(gi)
                targets.remove(_norm(wd.text))
                if not punches or wd.start - punches[-1] > 0.5:
                    punches.append(wd.start)
    tail = float(b.get("cierre_loop", {}).get("destello_logo_seg", 0.3)) + 0.15
    total = nar.duration + tail

    # 2) Material: stock real + stickers
    say("Buscando material de stock…")
    lib = StockLibrary(project.root / "assets" / "stock", project.root / "data" / "stock_used.json",
                       log_fn=_log_stock, logger=logger)
    emoji_dir = project.root / "assets" / "emoji"
    starts = [0.0] + [nar.spans[i + 1][0] - 0.05 for i in range(len(nar.spans) - 1)]
    ends = starts[1:] + [total]
    trans = itertools.cycle(TRANSITIONS)
    rango = rango_cortes(project)
    scenes, credits, sfx_events = [], [], []
    side = itertools.cycle(["right", "left"])
    last_good = None
    uses: dict[str, int] = {}  # cuántas veces se usó cada archivo en este video
    for i, (ln, s, e) in enumerate(zip(lines, starts, ends)):
        if script.get("estilo") in ("iso", "escenas3d", "cine_ia") or script.get("estilo") in WEB_STYLES:
            continue  # el diorama / la animación web / las tomas 3D / cine IA se hacen aparte
        parts = max(1, math.ceil((e - s) / MAX_SCENE))
        sticker = emoji_png(ln["emoji"], emoji_dir, _log) if ln.get("emoji") else None
        query = ln.get("broll")
        prev_item, origen = None, "animado"
        if script.get("estilo") == "cartoon" and (ln.get("escena") or ln.get("fondo")):  # caricatura con mascota
            from .montage.scenes2d import SCENES, guess_scene, render_scene

            esc = ln.get("escena") or guess_scene(ln.get("fondo", ""))
            if esc in SCENES:  # escenario vectorial dibujado por código (mismo estilo que la mascota)
                img = render_scene(esc, project.root / "assets" / "escenas", ln.get("momento", "dia"),
                                   ln.get("objetos", []), lambda em: emoji_png(em, emoji_dir, _log))
            else:  # respaldo: fondo IA con filtro de caricatura
                img = _cartoon_bg(project, ln.get("fondo") or esc, _log)
            nparts = len(subtomas(s, e, rango))
            raw = ln.get("mascota") or {"expresion": "neutral", "pose": "explain"}
            chars = [dict(c) for c in (raw if isinstance(raw, list) else [raw])]
            habla = ln.get("habla", 0)  # índice del personaje que habla (None = narrador fuera de cuadro)
            for ci, c in enumerate(chars):
                c.setdefault("habla", habla is not None and ci == habla)
                if c.get("accion") == "cortar" and not c.get("objeto"):
                    c["objeto"] = "🔪"
                if c.get("objeto"):  # objeto en la mano (emoji de caricatura)
                    c["_objeto_png"] = str(emoji_png(c["objeto"], emoji_dir, _log) or "") or None
                if c.get("accion") == "cortar":  # lo que se corta (por defecto, cebolla)
                    c["_corte_png"] = str(emoji_png(c.get("corta", "🧅"), emoji_dir, _log) or "") or None
                if c.get("accion") == "pensar" and c.get("burbuja"):
                    c["_burbuja_png"] = str(emoji_png(c["burbuja"], emoji_dir, _log) or "") or None
                prev_sc = (lines[i - 1].get("escena"), lines[i - 1].get("fondo")) if i > 0 else None
                if i > 0 and prev_sc != (ln.get("escena"), ln.get("fondo")) and c.get("entrada") is None and ci == 0:
                    c["entrada"] = "walk"  # escenario nuevo: el personaje entra caminando
            lupa = dict(ln["lupa"]) if ln.get("lupa") else None
            if lupa and lupa.get("emoji"):
                lupa["_png"] = str(emoji_png(lupa["emoji"], emoji_dir, _log) or "") or None
            for k in range(nparts):
                t0, t1 = s + (e - s) * k / nparts, s + (e - s) * (k + 1) / nparts
                take = [dict(c) for c in chars]
                if k % 2 == 1:  # toma par: otra pose para que haya movimiento
                    take[0]["pose"] = {"idle": "explain", "explain": "point", "point": "explain"}.get(
                        take[0].get("pose"), "idle")
                    for c in take:
                        c.pop("entrada", None)
                        c.pop("aparece", None)  # ya está en escena
                tr = "cut" if i == 0 and k == 0 else ("whip" if k == 0 else "cut")
                scenes.append(MotionScene(t0, t1, str(img) if img else None, "photo" if img else None, None,
                                          next(side), tr, mascot=take, mask=False,
                                          lupa=lupa if (lupa and k == nparts - 1) else None))
                if tr == "whip":
                    sfx_events.append(Sfx(sfx["whoosh"], max(0.0, t0 - 0.12), aud["sfx_db"] - 6))
            say(f"  línea {i + 1}: caricatura / {nparts} toma(s)")
            continue
        if ln.get("doodle"):  # estilo pizarra: uno o varios dibujos que se trazan solos
            from .montage.doodle import render_doodle

            specs = ln["doodle"] if isinstance(ln["doodle"], list) else [ln["doodle"]]
            for k, spec in enumerate(specs):
                spec = dict(spec)
                if script.get("estilo") == "neon":
                    spec.setdefault("tema", "neon")
                if i == 0 and k == 0 and script.get("hook"):
                    spec.pop("texto", None)  # arriba manda el gancho
                t0, t1 = s + (e - s) * k / len(specs), s + (e - s) * (k + 1) / len(specs)
                clip = render_doodle(spec, tmp / f"doodle_{i:02d}_{k}.mp4", t1 - t0 + 0.3, b["colores"],
                                     project.fonts_dir, cache_dir=project.root / "assets" / "anim_cache")
                tr = "cut" if i == 0 and k == 0 else ("whip" if k == 0 else "cut")
                scenes.append(MotionScene(t0, t1, str(clip), "video", None, next(side), tr, mask=False))
                if tr == "whip":
                    sfx_events.append(Sfx(sfx["whoosh"], max(0.0, t0 - 0.12), aud["sfx_db"] - 6))
            say(f"  línea {i + 1}: doodle / {len(specs)} dibujo(s)")
            continue
        if ln.get("anim"):  # animación Manim como fondo de toda la línea (una sola toma)
            from .montage.manim_scenes import render_anim

            say(f"  línea {i + 1}: animación {ln['anim'].get('tipo')}")
            clip = render_anim(ln["anim"], tmp / f"anim_{i:02d}.mp4", e - s + 0.3, b["colores"], project.fonts_dir,
                               cache_dir=project.root / "assets" / "anim_cache")
            tr = "cut" if i == 0 else next(trans)
            scenes.append(MotionScene(s, e, str(clip), "video", str(sticker) if sticker else None,
                                      next(side), tr, mask=False, sticker_size=200))
            if tr == "whip":
                sfx_events.append(Sfx(sfx["whoosh"], max(0.0, s - 0.12), aud["sfx_db"] - 6))
            continue
        if ln.get("imagen_ia"):  # ilustraciones IA (story / kids): una por toma, misma semilla de estilo
            from .assets.ai_images import ai_image
            from .assets.stock import StockItem

            style = script.get("estilo_visual", "")
            for k in range(parts):
                shot = ["", ", close-up shot", ", wide shot"][k % 3]
                seed0 = int(ln.get("semilla_ia", int(script.get("semilla", 42)) + i * 10))
                img = ai_image(f"{ln['imagen_ia']}{shot}. {style}", project.root / "assets" / "ia",
                               seed=seed0 + k, log_fn=_log)
                t0, t1 = s + (e - s) * k / parts, s + (e - s) * (k + 1) / parts
                tr = "cut" if i == 0 and k == 0 else next(trans)
                scenes.append(MotionScene(t0, t1, str(img) if img else (last_good.path if last_good else None),
                                          "photo" if img else (last_good.kind if last_good else None),
                                          str(sticker) if sticker and k == 0 else None, next(side), tr,
                                          dim=float(script.get("oscurecer", 0.0))))
                if img:
                    last_good = StockItem(str(img), "photo", "Pollinations.ai", "AI", "", "", f"ai:{img.stem}")
                if tr == "whip":
                    sfx_events.append(Sfx(sfx["whoosh"], max(0.0, t0 - 0.12), aud["sfx_db"] - 6))
            say(f"  línea {i + 1}: ilustración IA / {parts} toma(s)")
            continue
        for k in range(parts):
            # Regla: cada toma con imagen NUEVA. Una foto nunca se repite; un video solo se reusa
            # (otro momento del clip) como máximo 2 veces. Sin stock -> foto realista IA distinta.
            q = query or ln.get("card") or " ".join(EMPH.sub(r"\1", ln["text"]).split()[:6])
            item = None
            if query and k == 0:
                item = lib.get_any(query, ln.get("broll_kind", "video"), used_in=vid_id)
            elif query:
                item = lib.get(query, "photo", used_in=vid_id)
            if item is not None and not _fresh(item, uses):
                item = None
            if item is None:
                item = _ai_fallback(project, q, i * 10 + k, _log, variant=k)
            if item is None and prev_item is not None and prev_item.kind == "video" and _fresh(prev_item, uses):
                item = prev_item  # otro momento del mismo clip
            if item is None and last_good is not None and last_good.kind == "video" and _fresh(last_good, uses):
                item = last_good
            if item is not None:
                uses[item.path] = uses.get(item.path, 0) + 1
            if item and item is not prev_item and item is not last_good:
                credits.append(credit_line(item))
            if item:
                origen = "stock"
            prev_item = item
            t0, t1 = s + (e - s) * k / parts, s + (e - s) * (k + 1) / parts
            tr = "cut" if i == 0 and k == 0 else next(trans)
            scenes.append(MotionScene(t0, t1, item.path if item else None, item.kind if item else None,
                                      str(sticker) if sticker and k == 0 else None, next(side), tr))
            if tr == "whip":
                sfx_events.append(Sfx(sfx["whoosh"], max(0.0, t0 - 0.12), aud["sfx_db"] - 6))
        if prev_item:
            last_good = prev_item
        say(f"  línea {i + 1}: {origen} / {parts} toma(s)")

    # 3) Video animado
    say("Animando escenas…")
    cortes = None  # inicio de cada toma (para partir las largas y para la verificación)
    m3d = dict(b.get("motor_3d", {}))
    if os.environ.get("STUDIO_MOTOR3D"):  # ajustes temporales (pruebas), p.ej. '{"resolucion": 40}'
        m3d.update(json.loads(os.environ["STUDIO_MOTOR3D"]))
    if script.get("estilo") == "iso" and m3d.get("activo"):
        from .montage.blender3d.run import available as _blender_ok

        if not _blender_ok(m3d):  # sin Blender: hacer el diorama 2.5D en vez de fallar
            say("No encontré Blender: hago el diorama en 2.5D. (Instálalo para el 3D real.)")
            m3d = dict(m3d, activo=False)
    if script.get("estilo") == "iso" and m3d.get("activo"):  # diorama en 3D real con Blender (tarjeta gráfica)
        from .montage.blender3d.run import render_blender_video

        beats = _iso_beats(lines, starts, ends)
        m3d["cortes_dinamicos"] = bool(script.get("cortes_dinamicos"))
        plan_tomas_3d(beats, (1.2, 2.2) if m3d["cortes_dinamicos"] else rango)
        if any(o.get("tipo") == "escenario" for o in script.get("mundo", [])):  # ilustrar lo que dice la voz
            from .assets.synth import ambience
            from .montage.ilustrar import ilustrar

            fx_lines, fx_sfx = ilustrar(lines, starts, ends, nar.words, nar.spans)
            from .montage.blender3d.run import resolve_animals

            for o in resolve_animals(script.get("mundo", []), [dict(bt, fx=f) for bt, f in zip(beats, fx_lines)]):
                if o.get("tipo") != "animal" or o.get("nombre") != next(
                        (a.get("nombre") for a in script["mundo"] if a.get("tipo") == "animal"), None):
                    continue
                for p0, p1 in zip(o["ruta"], o["ruta"][1:]):  # pasos crujiendo en la nieve mientras camina
                    if math.hypot(p1[1] - p0[1], p1[2] - p0[2]) > 0.3:
                        tt = p0[0]
                        while tt < p1[0]:
                            fx_sfx.append(("crunch", tt, 0.15))
                            tt += 0.27
                for a in o.get("acciones", []):  # golpe sordo al aterrizar
                    if a.get("tipo") == "saltar":
                        fx_sfx.append(("crunch", a["t"] + 0.75, 0.2))
                        fx_sfx.append(("crunch", a["t"] + 0.8, 0.2))
            for bt, fx in zip(beats, fx_lines):
                bt["fx"] = fx
            for name, t_, d_ in fx_sfx:
                amb = ambience(name, d_, project.root / "assets" / "sfx")
                if amb:
                    sfx_events.append(Sfx(amb, t_, aud["sfx_db"] - 1))
                elif name in sfx and name != "pop":
                    sfx_events.append(Sfx(sfx[name], t_, aud["sfx_db"] - (9 if name == "crunch" else 14 if name == "raton" else 5)))
                elif name == "pop":
                    sfx_events.append(Sfx(sfx["pop"], t_ + 0.05, aud["sfx_db"] - 6))
        zs = v.get("zona_segura", {"arriba": 250, "abajo": 250, "lados": 120})
        sub_y = float(project.template("subtitulos")["una_palabra"]["posicion_y"]) * v["alto"]
        from .subtitles.brand_layers import BAND_END, CTA_Y

        m3d["zonas"] = {"arriba": zs["arriba"] + 60, "abajo": zs["abajo"] + 20,  # 60: marca de agua; 20: barra de avance
                        "bandas": [(sub_y - 110, sub_y + 110, 0, total),  # subtítulos
                                   (0, v["alto"] * BAND_END, 0, ends[0]),  # gancho (primera frase)
                                   (CTA_Y * v["alto"] - 50, CTA_Y * v["alto"] + 50, total - 3.0, total)]}  # CTA
        video = render_blender_video(script.get("mundo", []), beats, total, tmp / "video.mp4", tmp,
                                     lambda em: emoji_png(em, emoji_dir, _log), v["fps"], v["ancho"], v["alto"],
                                     m3d, logger, punches=punches)
        scenes = [None] * len(lines)
        cortes = [tk["t0"] for bt in beats for tk in bt["tomas"]]
    elif script.get("estilo") == "escenas3d":  # muchas tomas 3D cortas: pasa lo que dice la voz, cuando lo dice
        from .montage.escenas3d.run import plan_shots, render_escenas3d

        shots3d, ev3d, cortes = plan_shots(lines, nar.words, nar.spans, starts, ends, total, v["fps"],
                                           lambda em: emoji_png(em, emoji_dir, _log),
                                           fondo=script.get("fondo", "estudio"), emph_times=punches)
        for name, t_, db in ev3d:
            if name in sfx:
                sfx_events.append(Sfx(sfx[name], t_, aud["sfx_db"] + db))
        m3d = dict(m3d, activo=False)
        if script.get("estilo_render"):
            m3d["estilo_render"] = script["estilo_render"]
        video = render_escenas3d(shots3d, total, tmp / "video.mp4", tmp, v["fps"], v["ancho"], v["alto"],
                                 dict(b.get("motor_3d", {}), **m3d), project.font("gancho")[0], logger)
        # mezcla con cine IA: efectos vivos ("fx" en la toma) pintados sobre el 3D en su palabra
        fx3d = [(sp["_t0"], sp["_t0"] + sp["frames"] / v["fps"], str(sp["fx"]).lower(), sp["tm"], sp["seed"])
                for sp in shots3d if sp.get("fx") and sp["_k"][1] == 0]
        if fx3d:
            from .montage.cine_ia import fx_sobre_video

            video = fx_sobre_video(video, tmp / "video_fx.mp4", fx3d, v["ancho"], v["alto"], v["fps"])
        scenes = [None] * len(shots3d)
        say(f"  {len(shots3d)} tomas 3D: " + ", ".join(sp["tipo"] for sp in shots3d))
    elif script.get("estilo") == "cine_ia":  # cine vertical híbrido IA (video animado Omni Flash + fotogramas 2.5D)
        from .assets.ai_images import ai_image
        from .assets.ai_video import ai_video_clip
        from .montage.cine_ia import STYLE_BIBLES, plan_cine_shots, render_cine_ia

        bible_key = str(script.get("biblia_estilo", "ricks_toon"))
        bible_txt = STYLE_BIBLES.get(bible_key, bible_key)

        def _resolve_ia(tk: dict, li: int, ki: int):
            if tk.get("imagen"):
                p = Path(tk["imagen"])
                if not p.is_absolute():
                    p = project.root / p
                if p.exists():
                    return p
            prompt = tk.get("prompt") or ""
            if prompt:
                return ai_image(f"{prompt}. {bible_txt}", project.root / "assets" / "ia",
                                seed=int(script.get("semilla", 77)) + li * 10 + ki, log_fn=_log)
            return None

        def _resolve_vid(tk: dict, li: int, ki: int, seg_dur: float):
            if tk.get("video"):
                p = Path(tk["video"])
                if not p.is_absolute():
                    p = project.root / p
                if p.exists():
                    return p
            if tk.get("animar_ia"):
                ff = _resolve_ia(tk, li, ki)
                lf = None
                if tk.get("imagen_fin"):
                    p2 = Path(tk["imagen_fin"])
                    lf = p2 if p2.is_absolute() else project.root / p2
                    if not lf.exists():
                        lf = None
                dur_clip = max(3, min(10, int(math.ceil(seg_dur + 0.5))))
                return ai_video_clip(
                    str(tk["animar_ia"]),
                    project.root / "assets" / "ia" / "videos",
                    first_frame=ff,
                    last_frame=lf,
                    duration=dur_clip,
                    resolution=str(tk.get("resolucion_ia", "720p")),
                    log_fn=_log,
                )
            return None

        shots_ia, ev_ia, cortes = plan_cine_shots(lines, nar.words, nar.spans, starts, ends, total,
                                                  _resolve_ia, _resolve_vid)
        for name, t_, db in ev_ia:
            if name in sfx:
                sfx_events.append(Sfx(sfx[name], t_, aud["sfx_db"] + db))
        video = render_cine_ia(shots_ia, total, tmp / "video.mp4", v["ancho"], v["alto"], v["fps"],
                               punches=punches, logger=logger)
        scenes = [None] * len(shots_ia)
        say(f"  {len(shots_ia)} tomas cine_ia listas")
    elif script.get("estilo") in WEB_STYLES:  # animación HTML/canvas grabada con Playwright (dashboard, etc.)
        from .montage.web.engine import render_web_video

        beats = [dict(ln.get("web", {}), t0=s_, t1=e_, texto=ln["text"]) for ln, s_, e_ in zip(lines, starts, ends)]
        video = render_web_video(script["estilo"], beats, total, tmp / "video.mp4", tmp, v["fps"], v["ancho"],
                                 v["alto"], datos=script.get("web_datos"), logger=logger)
        scenes = [None] * len(lines)
    elif script.get("estilo") == "iso":  # diorama isométrico: una escena, la cámara viaja entre puntos
        from .montage.iso import render_iso_video

        beats = _iso_beats(lines, starts, ends)
        video = render_iso_video(script.get("mundo", []), beats, total, tmp / "video.mp4",
                                 project.root / "assets" / "escenas", lambda em: emoji_png(em, emoji_dir, _log),
                                 v["fps"], v["ancho"], v["alto"], logger=logger, mundo_alt=script.get("mundo_alt"))
        scenes = [None] * len(lines)
    else:
        env = _voice_envelope(nar.wav, total, v["fps"]) if any(sc.mascot for sc in scenes) else None
        video = render_motion(scenes, tmp / "video.mp4", total, b["colores"], v["ancho"], v["alto"], v["fps"],
                              logger, punches=punches, voice_env=env)
        cortes = [sc.start for sc in scenes]
    if cortes is None:  # motores de una sola toma por frase
        cortes = list(starts)
    video, cortes = punch_in(video, cortes, total, rango, tmp / "video_cortes.mp4")

    # Enganches de sonido: golpe en el frame 1, "riser" antes de cada giro, pop al aparecer etiquetas
    REHOOK = ("but here's", "wait for it", "crazy part", "that's not even", "it gets", "here's the thing")
    sfx_events.append(Sfx(sfx["impact"], 0.0, aud["sfx_db"] + 2))
    for ln, (s0, _) in zip(lines, nar.spans):
        if any(k in ln["text"].lower() for k in REHOOK):
            sfx_events.append(Sfx(sfx["riser"], max(0.0, s0 - 1.0), aud["sfx_db"] - 2))
    if script.get("estilo") == "iso":
        for ln, s0 in zip(lines, starts):
            for j, _et in enumerate(ln.get("iso", {}).get("etiquetas", [])):
                sfx_events.append(Sfx(sfx["pop"], s0 + 0.6 + j * 0.25, aud["sfx_db"] - 3))
        if any(o.get("tipo") == "escenario" for o in script.get("mundo", [])):  # 3D de cine: golpe en cada FLASH
            from .montage.blender3d.run import impact_beat

            for i, (bt, s0) in enumerate(zip(_iso_beats(lines, starts, ends), starts)):
                if i and impact_beat(i, bt):
                    sfx_events.append(Sfx(sfx["impact"], max(0.0, s0 - 0.03), aud["sfx_db"] + 1))
                    sfx_events.append(Sfx(sfx["whoosh"], max(0.0, s0 - 0.25), aud["sfx_db"] - 4))

    # 4) Textos: subtítulos karaoke, titulares cinéticos, gancho, marca
    if script.get("estilo") in ("doodle", "neon", "cartoon", "iso"):
        sub_style = {"doodle": "doodle", "neon": "foco", "cartoon": "cartoon", "iso": "una_palabra"}[script["estilo"]]
    elif script.get("estilo") in WEB_STYLES:
        sub_style = WEB_SUBS.get(script["estilo"], "clean_bajo")  # abajo: no tapa la animación
    builder, cfg = brand_builder(project, sub_style)
    if script.get("estilo") == "escenas3d":  # en 3D las caras de los actores quedan en el tercio medio: subtítulos más abajo
        cfg["posicion_y"] = max(float(cfg.get("posicion_y", 0.6)), 0.74)
    _, _hf = project.font("gancho")
    builder.add_style("Palabra", _hf, 210, "#FFFFFF", outline_color="#1E1B2E", outline=14, shadow=6)
    if script.get("estilo") == "doodle":  # marca de agua en tinta sobre el papel
        from .subtitles.ass import hex_to_ass

        builder.styles["Mark"].primary = hex_to_ass("#1B1B1F")
    builder.add_karaoke(nar.words, "Sub", cfg, cfg["_activo"], emph_idx, project.color("secundario"))
    hook = script.get("hook")
    if isinstance(hook, dict):
        hook = hook.get("pantalla")
    for i, (ln, s, e) in enumerate(zip(lines, starts, ends)):
        if i == 0 and hook:
            continue  # en la primera escena manda el gancho
        if ln.get("palabra"):  # palabra clave gigante arriba (estilo ArkoExplica)
            builder.add_text(ln["palabra"].upper(), s + 0.05, e, "Palabra", 0.5, 0.20,
                             fx="\\fscx40\\fscy40\\t(0,120,\\fscx110\\fscy110)\\t(120,200,\\fscx100\\fscy100)",
                             layer=15)
        if ln.get("card") and not ln.get("anim") and not ln.get("doodle") and script.get("estilo") != "escenas3d":
            add_headline(builder, ln["card"], s + 0.05, e, i)
        if ln.get("sfx") in sfx:
            sfx_events.append(Sfx(sfx[ln["sfx"]], nar.spans[i][0], aud["sfx_db"]))
    add_brand_layers(builder, project, total, hook, ends[0] if hook else 2.5)
    cta_txt = add_cta(builder, script.get("cta"), total, float(b.get("cierre_loop", {}).get("destello_logo_seg", 0)))
    if script.get("parte"):  # etiqueta de serie, p. ej. "PART 1"
        builder.add_text(script["parte"].upper(), 0.0, total, "Badge", 0.5, 0.075, layer=16)
    ass = builder.write(tmp / "subs.ass")

    # 5) Audio + render final
    audio = mix_audio(AudioMix(nar.wav, total, music, float(aud.get("musica_bajo_voz", 20)), aud["voz_db"], sfx_events), tmp / "mix.wav")
    say("Render final…")
    final = compose(video, audio, ass, project.fonts_dir, work / f"{vid_id}.mp4", total, v["fps"])
    meta = {
        "id": vid_id, "archivo": str(final), "duracion": round(total, 2), "escenas": len(scenes),
        "plantilla_subtitulos": sub_style, "voz": f"{nar.engine}:{nar.voice}", "musica": Path(music).name if music else None,
        "hook": hook, "creditos": sorted(set(credits)) + ([music_credit] if music_credit else []),
        "tomas": [Path(sc.bg).name if sc and sc.bg else "animado" for sc in scenes],
        "cortes": [round(c, 3) for c in cortes], "cta_pantalla": cta_txt,
        "frases": [{"texto": t, "t0": round(a, 3), "t1": round(z, 3)} for t, (a, z) in zip(clean, nar.spans)],
    }
    if script.get("estilo") == "iso" and m3d.get("activo"):
        meta["planos_3d"] = [{"frase": i + 1, "ver": (bt.get("camara") or {}).get("ver"), **tk}
                             for i, bt in enumerate(beats) for tk in bt["tomas"]]
    (work / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta
