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

from ..iso import _back, _ease, draw_effects, draw_label, draw_ruler, label_y

SCENE_PY = Path(__file__).resolve().parent / "scene.py"
WIN_PATHS = [r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
             r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe"]


def find_blender(cfg_path: str | None = None) -> list[str] | None:
    if cfg_path and Path(cfg_path).exists():
        if Path(cfg_path).name.startswith("python"):  # un Python con el módulo bpy instalado
            return [cfg_path]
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


def resolve_animals(mundo: list[dict], beats: list[dict], speed: float = 2.6) -> list[dict]:
    """Convierte las órdenes por frase ("animal": [{"nombre", "ir_a": [x, y], "accion"}]) en ruta y acciones
    con tiempos absolutos, sincronizados con la voz. Devuelve un mundo nuevo."""
    mundo = [dict(o) for o in mundo]
    for b in beats:  # "mostrar": ["rosa"] -> el objeto aparece (con rebote) cuando empieza esa frase
        for nm in b.get("mostrar", []) or []:
            for o in mundo:
                if o.get("nombre") == nm:
                    o.setdefault("aparece", b["t0"] + 0.15)
                    o["desaparece"] = b["t1"]  # la última frase que lo muestra
    byname = {o.get("nombre"): o for o in mundo if o.get("tipo") == "animal" and o.get("nombre")}
    for o in byname.values():
        if not o.get("ruta"):
            o["ruta"] = [[0, o.get("x", 7), o.get("y", 7)]]
        o.setdefault("acciones", [])
    for b in beats:  # el ilustrador pide "temblar" (frío): el animal tiembla si esa frase no tiene otra acción
        if any(ef.get("tipo") == "temblar" for ef in b.get("fx", [])) and byname:
            cmds = b.setdefault("animal", [])
            if not any(c.get("accion") for c in cmds):
                ef = next(ef for ef in b["fx"] if ef.get("tipo") == "temblar")
                cmds.append({"nombre": next(iter(byname)), "accion": "temblar", "dur": ef.get("dur", 1.5),
                             "_t": ef.get("t")})
    for b in beats:
        for cmd in b.get("animal", []) or []:
            o = byname.get(cmd.get("nombre")) or (next(iter(byname.values())) if len(byname) == 1 else None)
            if not o:
                continue
            t = max(b["t0"], o["ruta"][-1][0])
            if cmd.get("ir_a"):
                x0, y0 = o["ruta"][-1][1], o["ruta"][-1][2]
                z0 = o["ruta"][-1][3] if len(o["ruta"][-1]) > 3 else o.get("z", 0)
                x1, y1 = cmd["ir_a"][:2]
                z1 = cmd["ir_a"][2] if len(cmd["ir_a"]) > 2 else 0
                dist = math.hypot(x1 - x0, y1 - y0)
                sp = 7.0 if cmd.get("correr") else speed  # correr = galope
                dur = min(max(0.6, dist / sp), max(0.6, b["t1"] - t - 0.2))
                o["ruta"].append([t, x0, y0, z0])
                if abs(z1 - z0) > 0.3:  # subir/bajar de un mueble: se detiene antes y salta en arco
                    k = max(0.0, 1 - 1.4 / max(dist, 1e-6))
                    xa, ya = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
                    dur = min(max(0.6, dist * k / sp), max(0.6, b["t1"] - t - 1.0))
                    o["ruta"].append([t + dur, xa, ya, z0])
                    o["acciones"].append({"t": t + dur, "tipo": "saltar", "dur": 0.7})
                    o["ruta"].append([t + dur + 0.7, x1, y1, z1])
                    dur += 0.7
                else:
                    o["ruta"].append([t + dur, x1, y1, z1])
                t += dur + 0.4  # se voltea a la cámara antes de actuar
            if cmd.get("accion"):
                if cmd.get("_t"):
                    t = max(t, cmd["_t"])
                d = float(cmd.get("dur", max(0.7, b["t1"] - t)))
                if cmd["accion"] == "saltar":
                    d = 0.7
                o["acciones"].append({"t": t, "tipo": cmd["accion"], "dur": d})
    for o in byname.values():  # quitar puntos repetidos en el mismo tiempo
        r, clean = o["ruta"], []
        for pt in r:
            if clean and abs(pt[0] - clean[-1][0]) < 1e-3:
                clean[-1] = pt
            else:
                clean.append(pt)
        o["ruta"] = clean
        o["x"], o["y"] = clean[-1][1] - 1, clean[-1][2] - 1  # ancla (etiquetas) en su lugar final
        o.setdefault("w", 2), o.setdefault("d", 2), o.setdefault("h", 1.4)
    return mundo


IMPACTO = {"saltar", "atacar", "sorpresa", "asustarse", "golpe"}
ROOT = Path(__file__).resolve().parents[3]


def impact_beat(i: int, b: dict) -> bool:
    """Frases con FLASH + temblor: el gancho, los giros ("but here's..."), y cuando el animal salta/ataca."""
    return i == 0 or bool(b.get("flash")) or bool(b.get("circulo")) or any(
        (c.get("accion") in IMPACTO) for c in (b.get("animal") or []))


def _fx(arr, ts, f, impact, vign, punch=0.0, t=0.0, handheld=False):
    """Efectos de impacto sobre el cuadro (numpy RGB): golpe de zoom, temblor, glitch de color y FLASH.
    punch 0..1 = golpe de zoom en una palabra con énfasis; handheld = cámara en mano muy suave."""
    import numpy as np

    h, w = arr.shape[:2]
    if handheld or punch > 0:
        z = (1.03 if handheld else 1.0) + 0.06 * punch
        cw, ch = int(w / z), int(h / z)
        px = int((w - cw) / 2 + (w - cw) * 0.35 * math.sin(t * 0.9) * (1 if handheld else 0))
        py = int((h - ch) / 2 + (h - ch) * 0.35 * math.cos(t * 0.7) * (1 if handheld else 0))
        arr = np.asarray(Image.fromarray(arr[py:py + ch, px:px + cw]).resize((w, h), Image.BILINEAR))
    if impact and ts < 0.35 or ts < 0.2:  # golpe de zoom en cada corte (más fuerte en los impactos)
        k = (1 - ts / (0.35 if impact else 0.2)) ** 2
        z = 1 + (0.12 if impact else 0.035) * k
        cw, ch = int(w / z), int(h / z)
        x0, y0 = (w - cw) // 2, (h - ch) // 2
        arr = np.asarray(Image.fromarray(arr[y0:y0 + ch, x0:x0 + cw]).resize((w, h), Image.BILINEAR))
    if impact and ts < 0.45:  # temblor de cámara que se apaga
        a = 16 * (1 - ts / 0.45)
        arr = np.roll(arr, (int(a * math.sin(f * 2.7)), int(a * math.cos(f * 3.3))), axis=(0, 1))
    if impact and ts < 0.2:  # glitch: canales de color separados
        d = int(12 * (1 - ts / 0.2)) + 1
        arr = arr.copy()
        arr[..., 0] = np.roll(arr[..., 0], d, axis=1)
        arr[..., 2] = np.roll(arr[..., 2], -d, axis=1)
    out = arr.astype(np.float32) * vign
    if impact and ts < 0.14:  # FLASH blanco
        a = 0.9 * (1 - ts / 0.14)
        out = out * (1 - a) + 255 * a
    return np.clip(out, 0, 255).astype(np.uint8)


def _ilustraciones(fr, b, bi, t, f, S, emo, weather, ambient, animal, zonas=None):
    """Dibuja los efectos que ilustran la frase (ver studio_core/montage/ilustrar.py)."""
    import numpy as np

    from . import fx2d

    w, h = fr.size
    img = fr.convert("RGBA")
    head = S(f"an_{animal}") if animal else None
    body = S(f"ab_{animal}") if animal else None
    head = head or (w / 2, h * 0.42)
    body = body or (w / 2, h * 0.5)
    size = w * 0.15
    zs = zonas or {}
    bandas = [(b0, b1) for b0, b1, t0, t1 in zs.get("bandas", []) if t0 <= t <= t1]

    def libre(p, half):  # íconos sobre el animal: fuera de subtítulos, gancho, CTA y márgenes
        x = min(max(p[0], 120 + half), w - 120 - half)
        return x, label_y(p[1], zs.get("arriba", 250), h - zs.get("abajo", 250), bandas, half, half)

    fx = b.get("fx", [])
    act = [ef for ef in fx if ef["t"] <= t <= ef["t"] + ef["dur"]]
    tipos = {ef["tipo"] for ef in act}
    # clima: nieve suave de ambiente si el escenario es nevado; ventisca/lluvia cuando la voz lo dice
    vent = next((ef for ef in act if ef["tipo"] == "ventisca"), None)
    if vent:
        k = fx2d._fade(t - vent["t"], vent["dur"], 0.5, 0.6)
        weather.snow(img, t, amount=0.3 + 0.7 * k, wind=0.85 * k)
        weather.wind(img, t, strength=1.0, alpha=k)
    elif any(ef["tipo"] == "nevada" for ef in act):  # "snow": nevada fuerte sin ventisca
        nev = next(ef for ef in act if ef["tipo"] == "nevada")
        weather.snow(img, t, amount=0.3 + 0.45 * fx2d._fade(t - nev["t"], nev["dur"], 0.5, 0.6), wind=0.15)
    elif ambient == "nieve":
        weather.snow(img, t, amount=0.3, wind=0.05)
    for ef in act:
        if ef["tipo"] == "lluvia":
            weather.rain(img, t, alpha=fx2d._fade(t - ef["t"], ef["dur"], 0.4, 0.5))
    rgb = np.asarray(img.convert("RGB"))
    if vent:
        rgb = fx2d.frost(rgb, fx2d._fade(t - vent["t"], vent["dur"], 0.5, 0.6))
    cal = next((ef for ef in act if ef["tipo"] == "calor"), None)
    if cal:
        rgb = fx2d.heat(rgb, t, fx2d._fade(t - cal["t"], cal["dur"], 0.4, 0.5))
    # reflector en vez del círculo rojo (en los giros "but here's...")
    if b.get("circulo"):
        rgb = fx2d.spotlight(rgb, body, t - b["t0"] - 0.2, b["t1"] - b["t0"] - 0.2, w * 0.26)
    img = Image.fromarray(rgb).convert("RGBA")
    ic = 0
    for ef in act:
        lt = t - ef["t"]
        e = ef.get("emoji")
        get = (lambda px, _e=e: emo(_e, max(8, int(px) // 8 * 8))) if e else None
        if ef["tipo"] == "icono":
            fx2d.icon_pop(img, get, libre((head[0], head[1] - size * 0.35), size * 0.6), lt, ef["dur"], size, k=ic - 0.5 * (len(
                [x for x in act if x["tipo"] == "icono"]) - 1))
            ic += 1
        elif ef["tipo"] == "orbita":
            fx2d.orbit_icons(img, get, libre(head, size * 1.1), lt, ef["dur"], size * 0.8)
        elif ef["tipo"] == "ondas":
            fx2d.sound_waves(img, head, lt, ef["dur"], size * 0.9)
        elif ef["tipo"] == "velocidad":
            fx2d.speed_lines(img, lt, ef["dur"], center=body)
        elif ef["tipo"] == "magnetico":
            fx2d.magnetic(img, lambda px: emo("🧭", max(8, int(px) // 8 * 8)), lt, ef["dur"], size)
        elif ef["tipo"] == "xray":
            fx2d.xray(img, get, libre((body[0] + size * 0.9, body[1] + size * 0.9), size), lt, ef["dur"], size)
        elif ef["tipo"] == "marca":  # ✅/❌ sobre un animal concreto
            at = S(f"an_{ef.get('en', animal)}")
            if at:
                fx2d.mark(img, get, libre((at[0], at[1] - size * 0.25), size * 0.6), lt, ef["dur"], size * 1.1)
    feet = (S(f"ap_{animal}") if animal else None) or (body[0], body[1] + size * 0.45)
    for tl in b.get("_aterrizajes", []):  # nieve que salpica al aterrizar (desde las patas)
        if 0 <= t - tl < 0.8:
            fx2d.puff(img, feet, t - tl, size * 1.6)
    if ambient == "nieve":  # vida: destellos en la nieve y copos grandes frente a la cámara
        fx2d.sparkles(img, t)
        fx2d.bokeh(img, t)
    if ambient == "nieve" and animal and S(f"an_{animal}"):  # vaho al respirar en el frío
        hb = S(f"an_{animal}")
        bb = S(f"ab_{animal}") or hb
        fx2d.breath(img, hb, t, facing=1 if hb[0] >= bb[0] else -1)
    return img.convert("RGB")


def render_blender_video(mundo, beats, total, out, work_dir, emoji_fn=None, fps=30, w=1080, h=1920, cfg=None,
                         logger=None, accent=(255, 214, 10), punches=None) -> Path:
    cfg = cfg or {}
    say = logger.info if logger else print
    mundo = resolve_animals(mundo, beats)
    for esc in [o for o in mundo if o.get("tipo") == "escenario"]:  # animales de fondo caminando a lo lejos
        for j, fa in enumerate(esc.get("fauna", [])):
            for k in range(int(fa.get("n", 1))):
                R0 = float(fa.get("radio", 20)) + k * 2.5
                a0 = (j * 2.1 + k * 0.7) % 6.28
                ruta, tt = [], 0.0
                while tt <= total + 4:
                    a = a0 + 0.022 * tt * (1 if (j + k) % 2 == 0 else -1)
                    ruta.append([tt, R0 * math.cos(a), R0 * math.sin(a)])
                    tt += 3.0
                mundo.append({"tipo": "animal", "especie": fa.get("especie", "venado"), "nombre": f"fondo{j}_{k}",
                              "tam": float(fa.get("tam", 3.4)), "ruta": ruta, "acciones": [], "x": ruta[-1][1] - 1,
                              "y": ruta[-1][2] - 1})
    from .modelos import model_path

    for o in mundo:  # animales profesionales con esqueleto si hay modelo para esa especie
        if o.get("tipo") == "animal" and not o.get("modelo"):
            mp = model_path(o.get("especie", ""), ROOT)
            if mp:
                o["modelo"] = str(mp)
    out_fps = fps
    fps = int(cfg.get("fps", fps))  # renderizar a menos cuadros (pruebas en CPU) y repetirlos al codificar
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
    rutas = {o["nombre"]: o["ruta"] for o in mundo if o.get("tipo") == "animal" and o.get("nombre") and o.get("ruta")}

    def _at(ref, t):  # un animal se mueve: anclar a donde ESTÁ en esa frase
        if isinstance(ref, str) and ref in rutas:
            r = rutas[ref]
            pos = (r[0][1], r[0][2])
            for p0, p1 in zip(r, r[1:]):
                if t >= p1[0]:
                    pos = (p1[1], p1[2])
                elif p0[0] <= t:
                    k = (t - p0[0]) / max(1e-6, p1[0] - p0[0])
                    pos = (p0[1] + (p1[1] - p0[1]) * k, p0[2] + (p1[2] - p0[2]) * k)
            tam = next((float(o.get("tam", 3)) for o in mundo if o.get("nombre") == ref), 3.0)
            return [pos[0], pos[1], 0.3 * tam]  # a media altura del cuerpo
        return _pt(ref, anchors)

    for i, b in enumerate(beats):
        for j, et in enumerate(b.get("etiquetas", [])):
            p = _at(et.get("en"), b["t0"] + 0.6)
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
            pts[f"b{i}c"] = _at(b["circulo"].get("en"), b["t0"] + 0.6)
    job = {"mundo": mundo, "beats": beats, "total": total, "fps": fps, "w": w, "h": h,
           "percent": int(cfg.get("resolucion", 100)), "out_dir": str(frames), "engine": cfg.get("motor", "auto"),
           "samples": int(cfg.get("muestras", 16)), "contorno": cfg.get("contorno", "hull"), "anchors_out": str(work / "proj3d.json"), "puntos": pts}
    job_f = work / "job3d.json"
    cmd = find_blender(cfg.get("blender"))
    if not cmd:
        raise RuntimeError("No encontré Blender. Instálalo (blender.org, gratis) o activa motor_3d.blender en marca.yaml.")
    say(f"Render 3D con Blender ({Path(cmd[0]).name}) — {int(total * fps)} cuadros…")
    import time
    from collections import deque

    def _blender(job):
        job_f.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        for old in frames.glob("f_*.png"):
            old.unlink()
        import threading

        n_total, t0, tail = int(total * fps), time.time(), deque(maxlen=40)
        p = subprocess.Popen(cmd + [str(SCENE_PY), "--", str(job_f)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")

        def _reader():
            for line in p.stdout:
                tail.append(line)

        th = threading.Thread(target=_reader, daemon=True)
        th.start()
        # Avance en vivo contando los cuadros guardados (Blender retiene sus mensajes cuando no hay consola)
        last, first_t = 0, None
        while p.poll() is None:
            time.sleep(5)
            done = len(list(frames.glob("f_*.png")))
            if done and first_t is None:
                first_t = time.time()
                say(f"  3D: primer cuadro listo ({first_t - t0:.0f} s preparando la escena)")
            if done - last >= 25 or (done and last == 0 and done >= 3):
                rate = (time.time() - t0) / done  # incluye la preparación: estimación conservadora
                say(f"  3D: {done}/{n_total} cuadros · {rate:.1f} s por cuadro · faltan ~{rate * (n_total - done) / 60:.0f} min")
                last = done
        th.join(timeout=5)
        got = len(list(frames.glob("f_*.png")))
        # Blender a veces se cae AL CERRAR (después de guardar todo): si están todos los cuadros, es éxito
        return (p.returncode == 0 and got > 0) or got >= n_total, "".join(tail)

    ok, log = _blender(job)
    if not ok and job["engine"] != "CYCLES":  # EEVEE no arrancó (p.ej. sin tarjeta compatible): probar Cycles
        say("  EEVEE falló; reintento con Cycles…")
        ok, log = _blender(dict(job, engine="CYCLES"))
    if not ok:
        raise RuntimeError(f"Blender falló: {log[-1500:]}")
    proj = json.loads((work / "proj3d.json").read_text(encoding="utf-8"))

    # Capas 2D encima (mismo estilo que el diorama 2.5D)
    cache = {}

    def emo(e, size):
        k = (e, size)
        if k not in cache:
            pth = emoji_fn(e) if emoji_fn else None
            cache[k] = Image.open(pth).convert("RGBA").resize((size, size), Image.LANCZOS) if pth else None
        return cache[k]

    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", str(fps), "-i", "-", "-vf", f"fps={out_fps}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                            "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    files = sorted(frames.glob("f_*.png"))
    n = len(files)
    bi = 0
    vign = None
    main_an = next((o for o in mundo if o.get("tipo") == "animal" and o.get("nombre")), None)
    lands = [a["t"] + max(0.5, min(1.0, a.get("dur", 0.8))) * 0.95 for a in (main_an or {}).get("acciones", [])
             if a.get("tipo") == "saltar"]
    for bt in beats:
        bt["_aterrizajes"] = lands
    cine = any(o.get("tipo") == "escenario" for o in mundo)
    ambient = next((o.get("estilo") for o in mundo if o.get("tipo") == "escenario"), None)
    animal_name = next((o.get("nombre") for o in mundo if o.get("tipo") == "animal" and o.get("nombre")), None)
    from .fx2d import Weather

    weather = Weather(w, h)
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
                lx, ly = S(f"b{bi}l{j}")
                lx = min(max(lx, w * 0.42), w * 0.58)  # que la etiqueta (ancha) no se salga por los lados
                zs = cfg.get("zonas") or {}  # zona segura y bandas ocupadas por textos en este momento
                ly = label_y(ly, zs.get("arriba", h * 0.14), h - zs.get("abajo", h * 0.2),
                             [(b0, b1) for b0, b1, t0, t1 in zs.get("bandas", []) if t0 <= t <= t1])
                draw_label(fr, (lx, ly), et["texto"], et.get("sub"), _back((ts - 0.6 - j * 0.25) / 0.35))
        b_fx = dict(b, efectos=[dict(ef, en=f"b{bi}e{j}") for j, ef in enumerate(b.get("efectos", []))],
                    circulo=dict(b["circulo"], en=f"b{bi}c") if b.get("circulo") and not cine else None)
        draw_effects(fr, b_fx, ts, lambda ref: S(ref) if ref else None, upx)
        import numpy as np

        if cine:  # ilustraciones del 3D de cine (clima, íconos, ondas, reflector...)
            fr = _ilustraciones(fr, b, bi, t, f, S, emo, weather, ambient, animal_name, cfg.get("zonas"))

        if vign is None:
            yy, xx = np.mgrid[0:h, 0:w]
            r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
            vign = (1 - 0.32 * np.clip(r - 0.55, 0, 1) ** 1.5)[..., None].astype(np.float32)
        pk = max([(1 - (t - p) / 0.22) ** 2 for p in (punches or []) if 0 <= t - p < 0.22] or [0.0])
        arr = _fx(np.asarray(fr), ts, f, impact_beat(bi, b), vign, pk, t, handheld=cine)
        arr[h - 264:h - 250, 120:120 + int((w - 240) * f / max(n - 1, 1))] = accent  # barra de avance dentro de la zona segura
        enc.stdin.write(arr.tobytes())
    enc.stdin.close()
    enc.wait()
    return Path(out)
