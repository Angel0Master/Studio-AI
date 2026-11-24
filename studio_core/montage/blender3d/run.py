"""Renderiza el estilo diorama en 3D real con Blender y le pone encima etiquetas, reglas y emojis.

Busca Blender así: marca.yaml -> motor_3d.blender (ruta a blender.exe) > "blender" en el PATH >
rutas típicas de Windows > módulo bpy en este Python.
"""
from __future__ import annotations

import glob
import importlib.util
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

from ..iso import _back, _ease, draw_effects, draw_label, draw_ruler

SCENE_PY = Path(__file__).resolve().parent / "scene.py"
WIN_PATHS = [r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
             r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe"]


def find_blender(cfg_path: str | None = None) -> list[str] | None:
    if cfg_path and Path(cfg_path).exists():
        return [cfg_path, "-b", "-P"]
    exe = shutil.which("blender")
    if exe:
        return [exe, "-b", "-P"]
    for pat in WIN_PATHS + ["/Applications/Blender.app/Contents/MacOS/Blender"]:
        hits = sorted(glob.glob(pat))
        if hits:
            return [hits[-1], "-b", "-P"]
    if importlib.util.find_spec("bpy"):
        return [sys.executable]
    return None


def available(cfg: dict | None = None) -> bool:
    return find_blender((cfg or {}).get("blender")) is not None


def _pt(ref, anchors):
    if isinstance(ref, str):
        return list(anchors.get(ref, (7, 7, 0)))
    return [float(ref[0]), float(ref[1]), float(ref[2]) if len(ref) > 2 else 0.0]


def render_blender_video(mundo, beats, total, out, work_dir, emoji_fn=None, fps=30, w=1080, h=1920, cfg=None,
                         logger=None, accent=(255, 214, 10)) -> Path:
    cfg = cfg or {}
    say = logger.info if logger else print
    work = Path(work_dir)
    frames = work / "frames3d"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    anchors = {}
    for o in mundo:
        if o.get("nombre"):
            anchors[o["nombre"]] = (o.get("x", 0) + o.get("w", 2) / 2, o.get("y", 0) + o.get("d", 2) / 2,
                                    o.get("z", 0) + o.get("h", 1))
    # Puntos a proyectar
    pts = {}
    sprites = [o for o in mundo if o.get("tipo") == "sprite"]
    for j, sp in enumerate(sprites):
        pts[f"sp{j}"] = [sp["x"], sp["y"], sp.get("z", 0)]
    for i, b in enumerate(beats):
        for j, et in enumerate(b.get("etiquetas", [])):
            p = _pt(et.get("en"), anchors)
            pts[f"b{i}l{j}"] = [p[0], p[1], p[2] + float(et.get("alto", 0.8))]
        if b.get("regla"):
            pts[f"b{i}ra"] = _pt(b["regla"]["de"], anchors)
            pts[f"b{i}rb"] = _pt(b["regla"]["a"], anchors)
        for j, m in enumerate(b.get("mover", [])):
            pts[f"b{i}m{j}a"] = _pt(m.get("de"), anchors)
            pts[f"b{i}m{j}b"] = _pt(m.get("a"), anchors)
        for j, ef in enumerate(b.get("efectos", [])):
            pts[f"b{i}e{j}"] = _pt(ef.get("en"), anchors)
        if b.get("circulo"):
            pts[f"b{i}c"] = _pt(b["circulo"].get("en"), anchors)
    job = {"mundo": mundo, "beats": beats, "total": total, "fps": fps, "w": w, "h": h,
           "percent": int(cfg.get("resolucion", 100)), "out_dir": str(frames), "engine": cfg.get("motor", "auto"),
           "samples": int(cfg.get("muestras", 16)), "anchors_out": str(work / "proj3d.json"), "puntos": pts}
    job_f = work / "job3d.json"
    job_f.write_text(json.dumps(job, ensure_ascii=False))
    cmd = find_blender(cfg.get("blender"))
    if not cmd:
        raise RuntimeError("No encontré Blender. Instálalo (blender.org, gratis) o activa motor_3d.blender en marca.yaml.")
    say(f"Render 3D con Blender ({Path(cmd[0]).name}) — {int(total * fps)} cuadros…")
    p = subprocess.run(cmd + [str(SCENE_PY), "--", str(job_f)], capture_output=True, text=True)
    if p.returncode != 0 or not any(frames.glob("f_*.png")):
        raise RuntimeError(f"Blender falló: {(p.stderr or p.stdout)[-1500:]}")
    proj = json.loads((work / "proj3d.json").read_text())

    # Capas 2D encima (mismo estilo que el diorama 2.5D)
    cache = {}

    def emo(e, size):
        k = (e, size)
        if k not in cache:
            pth = emoji_fn(e) if emoji_fn else None
            cache[k] = Image.open(pth).convert("RGBA").resize((size, size), Image.LANCZOS) if pth else None
        return cache[k]

    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                            "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    files = sorted(frames.glob("f_*.png"))
    n = len(files)
    bi = 0
    for f, fp in enumerate(files):
        t = f / fps
        while bi + 1 < len(beats) and t >= beats[bi + 1]["t0"]:
            bi += 1
        b = beats[bi]
        ts = t - b["t0"]
        row = proj.get(str(f + 1), {})
        upx = float(row.get("_unit_px", 60)) * (w / (w * int(cfg.get("resolucion", 100)) / 100))
        fr = Image.open(fp).convert("RGB").resize((w, h), Image.BILINEAR)
        S = lambda k: (row[k][0] * w, row[k][1] * h) if k in row else None  # noqa: E731
        items = []
        for j, sp in enumerate(sprites):
            if S(f"sp{j}"):
                items.append((sp["x"] + sp["y"], S(f"sp{j}"), sp["emoji"], float(sp.get("tam", 1.2)), False))
        for j, m in enumerate(b.get("mover", [])):
            a, c = S(f"b{bi}m{j}a"), S(f"b{bi}m{j}b")
            if a and c:
                k = _ease(ts / max(0.1, b["t1"] - b["t0"]))
                items.append((0, (a[0] + (c[0] - a[0]) * k, a[1] + (c[1] - a[1]) * k), m["emoji"],
                              float(m.get("tam", 1.0)), True))
        for _, (px, py), em, tam, wig in sorted(items, key=lambda it: it[0]):
            im = emo(em, max(8, int(upx * tam)))
            if im is not None:
                py += 6 * math.sin(t * 14) if wig else 0
                fr.paste(im, (int(px - im.width / 2), int(py - im.height * 0.9)), im)
        if b.get("regla") and S(f"b{bi}ra") and S(f"b{bi}rb"):
            draw_ruler(fr, S(f"b{bi}ra"), S(f"b{bi}rb"), _ease((ts - 0.5) / 0.6))
        for j, et in enumerate(b.get("etiquetas", [])):
            if S(f"b{bi}l{j}"):
                draw_label(fr, S(f"b{bi}l{j}"), et["texto"], et.get("sub"), _back((ts - 0.6 - j * 0.25) / 0.35))
        b_fx = dict(b, efectos=[dict(ef, en=f"b{bi}e{j}") for j, ef in enumerate(b.get("efectos", []))],
                    circulo=dict(b["circulo"], en=f"b{bi}c") if b.get("circulo") else None)
        draw_effects(fr, b_fx, ts, lambda ref: S(ref) if ref else None, upx)
        import numpy as np

        arr = np.asarray(fr).copy()
        arr[h - 14:h, :int(w * f / max(n - 1, 1))] = accent
        enc.stdin.write(arr.tobytes())
    enc.stdin.close()
    enc.wait()
    return Path(out)
