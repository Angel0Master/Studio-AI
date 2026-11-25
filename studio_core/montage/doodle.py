"""Estilo DOODLE / pizarra: monitos de palitos, íconos de líneas y texto manuscrito que se
dibujan solos, trazo por trazo, mientras el narrador habla. Renderizado con Manim.

spec (por línea del guion):
  {"figura": "think",            # pose del monito: stand, wave, think, shock, point, run, sleep, sad, happy
   "iconos": ["bed", "clock"],   # 0-3 íconos (nombres de Tabler Icons, assets/doodle_icons)
   "texto": "3 AM",              # palabra o número manuscrito (opcional)
   "resaltar": true}             # subrayado de color bajo el texto
Íconos: 4,900+ de Tabler Icons (MIT). Si el nombre no existe, se busca el más parecido.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from functools import lru_cache
from pathlib import Path

import numpy as np

ICONS_DIR = Path(__file__).resolve().parents[2] / "assets" / "doodle_icons"
INK = "#1B1B1F"
PAPER = "#FBF7EE"

# Poses: articulaciones en unidades (cabeza=centro de la cabeza; manos y pies = puntas)
POSES = {
    "stand": {"hl": (-0.75, -0.9), "hr": (0.75, -0.9), "fl": (-0.5, -3.2), "fr": (0.5, -3.2), "face": "smile"},
    "happy": {"hl": (-1.1, 0.3), "hr": (1.1, 0.3), "fl": (-0.55, -3.2), "fr": (0.55, -3.2), "face": "smile"},
    "wave": {"hl": (-0.75, -0.9), "hr": (1.0, 0.6), "fl": (-0.5, -3.2), "fr": (0.5, -3.2), "face": "smile"},
    "think": {"hl": (-0.75, -0.9), "hr": (0.25, 0.45), "fl": (-0.5, -3.2), "fr": (0.5, -3.2), "face": "flat"},
    "shock": {"hl": (-1.0, 0.8), "hr": (1.0, 0.8), "fl": (-0.6, -3.2), "fr": (0.6, -3.2), "face": "o"},
    "point": {"hl": (-0.75, -0.9), "hr": (1.6, -0.2), "fl": (-0.5, -3.2), "fr": (0.5, -3.2), "face": "smile"},
    "run": {"hl": (-1.0, -0.3), "hr": (0.9, -1.0), "fl": (-1.0, -3.0), "fr": (0.9, -2.9), "face": "smile"},
    "sad": {"hl": (-0.55, -1.3), "hr": (0.55, -1.3), "fl": (-0.4, -3.2), "fr": (0.4, -3.2), "face": "frown"},
}


@lru_cache(maxsize=1)
def icon_names() -> list[str]:
    return sorted(p.stem for p in ICONS_DIR.glob("*.svg"))


def find_icon(name: str) -> Path | None:
    name = name.strip().lower().replace(" ", "-")
    p = ICONS_DIR / f"{name}.svg"
    if p.exists():
        return p
    from rapidfuzz import process

    best = process.extractOne(name, icon_names(), score_cutoff=70)
    return ICONS_DIR / f"{best[0]}.svg" if best else None


def render_doodle(spec: dict, out: str | Path, duration: float, colors: dict, fonts_dir: str | Path,
                  cache_dir: str | Path | None = None) -> Path:
    import manimpango
    from manim import (DOWN, LEFT, ORIGIN, RIGHT, UP, Arc, Circle, Create, Dot, Line, Scene, SVGMobject, Text,
                       VGroup, Write, rate_functions, tempconfig)

    out = Path(out)
    key = hashlib.md5(json.dumps([spec, round(duration, 2), colors, "d5"], sort_keys=True).encode()).hexdigest()[:12]
    if cache_dir:
        cached = Path(cache_dir) / f"doodle_{key}.mp4"
        if cached.exists():
            shutil.copy(cached, out)
            return out
    neon = spec.get("tema") == "neon"
    ink = "#D9EEFF" if neon else INK
    paper = "#0A0F2C" if neon else PAPER
    accent = colors.get("acento", "#FFD60A")
    accent2 = colors.get("secundario", "#FF5A5F")
    D = max(1.5, duration)
    rng = np.random.default_rng(int(key[:6], 16))

    def wobble(m, amt=0.025):  # trazo "a mano": pequeñas ondulaciones (no en neón)
        if neon:
            return m
        ph = rng.uniform(0, 6.28, 2)
        m.apply_function(lambda p: p + np.array([amt * np.sin(p[1] * 3.1 + ph[0]),
                                                 amt * np.sin(p[0] * 2.7 + ph[1]), 0]))
        return m

    def stick(pose: str):
        P = POSES.get(pose, POSES["stand"])
        if pose == "sleep":  # acostado
            head = Circle(radius=0.45, color=ink, stroke_width=9).move_to(LEFT * 1.6 + UP * 0.1)
            body = Line(LEFT * 1.1, RIGHT * 1.3, color=ink, stroke_width=9)
            legs = VGroup(Line(RIGHT * 1.3, RIGHT * 2.4 + DOWN * 0.15, color=ink, stroke_width=9),
                          Line(RIGHT * 1.3, RIGHT * 2.4 + UP * 0.15, color=ink, stroke_width=9))
            arm = Line(LEFT * 0.4, LEFT * 0.4 + DOWN * 0.6 + RIGHT * 0.5, color=ink, stroke_width=9)
            face = VGroup(Line(LEFT * 1.75 + UP * 0.2, LEFT * 1.55 + UP * 0.2, color=ink, stroke_width=6))
            return VGroup(head, body, legs, arm, face)
        neck, hip = np.array([0, 0.0, 0]), np.array([0, -1.8, 0])
        head = Circle(radius=0.55, color=ink, stroke_width=9).move_to(UP * 0.62)
        body = Line(neck, hip, color=ink, stroke_width=9)
        sh = neck + DOWN * 0.35
        arms = VGroup(Line(sh, np.array([*P["hl"], 0]), color=ink, stroke_width=9),
                      Line(sh, np.array([*P["hr"], 0]), color=ink, stroke_width=9))
        legs = VGroup(Line(hip, np.array([*P["fl"], 0]), color=ink, stroke_width=9),
                      Line(hip, np.array([*P["fr"], 0]), color=ink, stroke_width=9))
        eyes = VGroup(Dot(UP * 0.72 + LEFT * 0.2, radius=0.06, color=ink), Dot(UP * 0.72 + RIGHT * 0.2, radius=0.06,
                                                                                 color=ink))
        f = P["face"]
        if f == "o":
            mouth = Circle(radius=0.12, color=ink, stroke_width=6).move_to(UP * 0.4)
        elif f == "flat":
            mouth = Line(UP * 0.42 + LEFT * 0.15, UP * 0.42 + RIGHT * 0.15, color=ink, stroke_width=6)
        else:
            ang = -1 if f == "smile" else 1
            mouth = Arc(radius=0.2, start_angle=np.pi * (1.15 if ang < 0 else 0.15), angle=np.pi * 0.7,
                        color=ink, stroke_width=6).move_to(UP * (0.42 if ang < 0 else 0.36))
        return VGroup(head, body, arms, legs, eyes, mouth)

    tmpdir = out.parent / "_svg"
    tmpdir.mkdir(parents=True, exist_ok=True)

    def icon(name: str, color: str = None):
        color = color or ink
        if isinstance(name, dict):  # {"n": "heart", "color": "#FF4D6D", "relleno": true}
            color = name.get("color", color)
            name = name.get("n", "")
        p = find_icon(name)
        if not p:
            return None
        import re as _re

        svg = _re.sub(r'<path[^>]*stroke="none"[^>]*/>', "", p.read_text(encoding="utf-8"))  # quita el marco invisible
        clean = tmpdir / p.name
        clean.write_text(svg, encoding="utf-8")
        m = SVGMobject(str(clean), stroke_color=color, stroke_width=7, fill_opacity=0)
        m.set_stroke(color=color, width=7)
        m.set_fill(opacity=0)
        return m

    class Doodle(Scene):
        def construct(self):
            self.camera.background_color = paper
            fig = stick(spec["figura"]) if spec.get("figura") else None
            icons = [i for i in (icon(n, ink) for n in spec.get("iconos", [])[:3]) if i is not None]
            txt = None
            if spec.get("texto"):
                txt = Text(str(spec["texto"]), font="Montserrat" if neon else "Patrick Hand",
                           weight="HEAVY" if neon else "NORMAL", color=ink)
                txt.scale_to_fit_height(1.15)
                if txt.width > 7.6:
                    txt.scale_to_fit_width(7.6)
            # Diseño vertical: texto arriba, dibujos en el centro (los subtítulos van abajo)
            if txt:
                txt.move_to(UP * 4.9)
            if fig is not None:
                fig.scale(1.05)
                wobble(fig, 0.02)
            for ic in icons:
                ic.scale_to_fit_height(3.0)
                wobble(ic, 0.03)
            sleeping = spec.get("figura") == "sleep"
            if fig is not None and icons and sleeping:
                fig.scale(1.6).move_to(DOWN * 2.4)
                row = VGroup(*icons).arrange(RIGHT, buff=0.7)
                row.scale_to_fit_height(3.0)
                if row.width > 7.6:
                    row.scale_to_fit_width(7.6)
                row.move_to(UP * 1.6)
            elif fig is not None and icons:
                fig.scale(1.45).move_to(LEFT * 2.0 + DOWN * 1.2)
                col = VGroup(*icons).arrange(DOWN, buff=0.6)
                col.scale_to_fit_height(min(7.2, 3.3 * len(icons)))
                if col.width > 3.9:
                    col.scale_to_fit_width(3.9)
                col.move_to(RIGHT * 2.2 + UP * 0.2)
            elif fig is not None:
                fig.scale(1.8 if not sleeping else 1.9).move_to(DOWN * 0.8)
            elif icons:
                row = VGroup(*icons).arrange(RIGHT if len(icons) < 3 else DOWN, buff=0.7)
                row.scale_to_fit_height(4.6 if len(icons) < 3 else 7.6)
                if row.width > 8.0:
                    row.scale_to_fit_width(8.0)
                row.move_to(UP * 0.3)
            if neon:  # cielo estrellado + resplandor de fondo
                from manim import Circle as _C

                for k_ in range(18):  # resplandor suave (muchas capas tenues = degradado sin anillos)
                    self.add(_C(radius=8.0 - k_ * 0.4, stroke_width=0, fill_color="#2C3FA8",
                                fill_opacity=0.022).move_to(UP * 0.4))
                for _ in range(90):
                    self.add(Dot(np.array([rng.uniform(-4.5, 4.5), rng.uniform(-8, 8), 0]),
                                 radius=float(rng.uniform(0.01, 0.035)), color="#FFFFFF",
                                 fill_opacity=float(rng.uniform(0.25, 0.85))))

            def glow(m):
                if not neon or m is None:
                    return m
                w = 9
                return VGroup(m.copy().set_stroke(width=w * 4.2, opacity=0.07),
                              m.copy().set_stroke(width=w * 2.2, opacity=0.16), m)

            if neon and fig is not None:
                fig = glow(fig)
            if neon:
                icons = [glow(ic) for ic in icons]
                first = spec.get("iconos", [None])[0] if spec.get("iconos") else None
                if icons and (not isinstance(first, dict) or first.get("relleno", True)):
                    col0 = first.get("color", accent2) if isinstance(first, dict) else accent2
                    icons[0].set_stroke(color=col0)
                    core = icons[0][-1]
                    if len(core.family_members_with_points()) <= 2:  # solo formas simples (corazón, gota...)
                        core.set_fill(col0, opacity=0.35)
            # Ritmo: palabra clave primero, luego el dibujo; todo listo en ~55 % de la toma.
            seq = []
            if txt:
                seq.append((Write(txt), 0.13))
            if fig is not None:
                seq.append((Create(fig, lag_ratio=0.12), 0.2 if icons else 0.32))
            for ic in icons:
                seq.append((Create(ic, lag_ratio=0.04), 0.24 / max(len(icons), 1)))
            used = 0.0
            for anim, frac in seq:
                rt = max(0.18, D * frac)
                self.play(anim, run_time=rt, rate_func=rate_functions.ease_out_sine)
                used += rt
            if txt and spec.get("resaltar", True):
                ul = Line(txt.get_corner(DOWN + LEFT) + DOWN * 0.15, txt.get_corner(DOWN + RIGHT) + DOWN * 0.15,
                          color=accent2, stroke_width=14)
                wobble(ul, 0.04)
                self.play(Create(ul), run_time=0.25)
                used += 0.25
            if icons and not neon:  # toque de color: el primer ícono se "colorea"
                self.play(icons[0].animate.set_stroke(color=accent2), run_time=0.2)
                used += 0.2
            dots = VGroup()
            if neon and spec.get("flujo") and (len(icons) >= 2 or (icons and fig is not None)):
                from manim import ArcBetweenPoints, ValueTracker

                a_ = (icons[0] if len(icons) >= 2 or fig is None else fig).get_center()
                b_ = (icons[1] if len(icons) >= 2 else icons[0]).get_center()
                path = ArcBetweenPoints(a_, b_, angle=-0.9)
                tr = ValueTracker(0)
                for j in range(14):
                    d = Dot(radius=0.09, color=accent2)
                    d.add_updater(lambda m, j=j: m.move_to(path.point_from_proportion((tr.get_value() + j / 14) % 1)))
                    dots.add(d)
                self.add(dots)
            rest = max(0.05, D - used)
            if len(dots):
                self.play(tr.animate.set_value(rest * 0.6), run_time=rest, rate_func=rate_functions.linear)
            else:
                drawn = VGroup(*[m for m in (fig, txt, *icons) if m is not None])
                self.play(drawn.animate.scale(1.04), run_time=rest, rate_func=rate_functions.linear)  # "respira"

    fonts = [str(p) for p in Path(fonts_dir).glob("*.ttf")]
    media = out.parent / "_manim"
    cfg = {"pixel_width": 1080, "pixel_height": 1920, "frame_width": 9.0, "frame_height": 16.0, "frame_rate": 30,
           "media_dir": str(media), "output_file": out.stem, "disable_caching": True, "verbosity": "WARNING",
           "progress_bar": "none", "format": "mp4", "write_to_movie": True}
    for f in fonts:
        manimpango.register_font(f)
    with tempconfig(cfg):
        sc = Doodle()
        sc.render()
        produced = Path(sc.renderer.file_writer.movie_file_path)
    shutil.move(str(produced), out)
    if cache_dir:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy(out, Path(cache_dir) / f"doodle_{key}.mp4")
    return out


__all__ = ["render_doodle", "icon_names", "find_icon", "POSES", "ORIGIN"]
