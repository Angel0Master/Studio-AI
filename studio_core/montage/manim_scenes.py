"""Animaciones con Manim en vertical (1080x1920) para explainers y facts.

Tipos (spec["tipo"]):
  counter : número que sube.        {"desde": 0, "hasta": 40000, "prefijo": "$", "sufijo": "", "etiqueta": "..."}
  bars    : barras que crecen.      {"items": [["Coffee", 1095], ["Gym", 480]], "prefijo": "$", "etiqueta": "..."}
  growth  : curva de crecimiento.   {"inicio": 1000, "tasa": 0.07, "anios": 30, "prefijo": "$", "etiqueta": "..."}
  compare : comparación de tamaño.  {"a": ["Earth", 1], "b": ["Jupiter", 11.2], "etiqueta": "diameter"}
  stat    : dato gigante.           {"valor": "71%", "etiqueta": "of Earth is covered by water"}
Cada animación dura `duration` segundos y se guarda como MP4 (se usa como fondo de una escena).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


def _hex(c: str) -> str:
    return c if c.startswith("#") else "#" + c


def render_anim(spec: dict, out: str | Path, duration: float, colors: dict, fonts_dir: str | Path,
                font_title: str = "Anton", font_body: str = "Montserrat", cache_dir: str | Path | None = None) -> Path:
    import manimpango
    from manim import (DOWN, LEFT, ORIGIN, RIGHT, UP, Axes, Circle, Create, DecimalNumber, FadeIn, GrowFromCenter,
                       GrowFromEdge, Rectangle, Scene, Text, ValueTracker, VGroup, Write, always_redraw, linear,
                       rate_functions, tempconfig)

    out = Path(out)
    key = hashlib.md5(json.dumps([spec, round(duration, 2), colors], sort_keys=True).encode()).hexdigest()[:12]
    if cache_dir:
        cached = Path(cache_dir) / f"anim_{key}.mp4"
        if cached.exists():
            shutil.copy(cached, out)
            return out

    C = {k: _hex(v) for k, v in colors.items()}
    D = max(1.5, duration)

    def fmt(v: float) -> str:
        return f"{spec.get('prefijo', '')}{v:,.0f}{spec.get('sufijo', '')}"

    class Anim(Scene):
        def construct(self):
            self.camera.background_color = C["fondo"]
            t = spec["tipo"]
            label = spec.get("etiqueta", "")
            lab = Text(label.upper(), font=font_body, weight="HEAVY", color=C["texto"]).scale_to_fit_width(7.6) if label else None
            if lab and lab.height > 0.9:
                lab.scale_to_fit_height(0.9)

            if t == "counter":
                tr = ValueTracker(float(spec.get("desde", 0)))
                num = always_redraw(lambda: Text(fmt(tr.get_value()), font=font_title, color=C["acento"])
                                    .scale_to_fit_width(min(8.0, 1.1 * len(fmt(float(spec["hasta"]))))).move_to(UP * 1.2))
                self.add(num)
                if lab:
                    lab.next_to(num, DOWN, buff=0.8)
                    self.play(FadeIn(lab, shift=UP * 0.3), run_time=0.4)
                self.play(tr.animate.set_value(float(spec["hasta"])), run_time=D * 0.7, rate_func=rate_functions.ease_out_cubic)
                self.wait(max(0.1, D * 0.3 - 0.4))

            elif t == "bars":
                items = spec["items"]
                mx = max(v for _, v in items) or 1
                group = VGroup()
                pal = [C["acento"], C["secundario"], C["positivo"], C["texto"]]
                for i, (name, val) in enumerate(items):
                    w = 7.0 * val / mx
                    bar = Rectangle(width=max(w, 0.05), height=0.9, fill_color=pal[i % 4], fill_opacity=1, stroke_width=0)
                    bar.move_to(LEFT * 3.5 + RIGHT * w / 2 + DOWN * i * 1.9)
                    name_t = Text(str(name).upper(), font=font_body, weight="HEAVY", color=C["texto"]).scale(0.55)
                    name_t.next_to(bar, UP, buff=0.15).align_to(bar, LEFT)
                    val_t = Text(fmt(val), font=font_title, color=pal[i % 4]).scale(0.7)
                    val_t.next_to(bar, RIGHT, buff=0.2) if w < 5.2 else val_t.move_to(bar).set_color(C["fondo"])
                    group.add(VGroup(bar, name_t, val_t))
                group.move_to(ORIGIN + UP * 0.5)
                if lab:
                    lab.to_edge(UP, buff=2.2)
                    self.add(lab)
                per = D * 0.7 / len(items)
                for g in group:
                    self.play(GrowFromEdge(g[0], LEFT), FadeIn(g[1]), run_time=per * 0.7)
                    self.play(FadeIn(g[2], scale=1.4), run_time=per * 0.3)
                self.wait(max(0.1, D * 0.3))

            elif t == "growth":
                p0, r, n = float(spec.get("inicio", 1000)), float(spec.get("tasa", 0.07)), int(spec.get("anios", 30))
                end = p0 * (1 + r) ** n
                ax = Axes(x_range=[0, n, max(1, n // 5)], y_range=[0, end * 1.1, end / 4], x_length=7.5, y_length=8,
                          axis_config={"color": C["texto"], "stroke_opacity": 0.5, "include_ticks": False})
                ax.move_to(DOWN * 0.6)
                curve = ax.plot(lambda x: p0 * (1 + r) ** x, x_range=[0, n], color=C["acento"], stroke_width=10)
                tr = ValueTracker(0)
                dot = always_redraw(lambda: Circle(radius=0.16, color=C["acento"], fill_opacity=1)
                                    .move_to(ax.c2p(tr.get_value(), p0 * (1 + r) ** tr.get_value())))
                val = always_redraw(lambda: Text(fmt(p0 * (1 + r) ** tr.get_value()), font=font_title,
                                                 color=C["acento"]).scale(1.1).to_edge(UP, buff=2.0))
                if lab:
                    lab.next_to(ax, DOWN, buff=0.5)
                    self.add(lab)
                self.play(Create(ax), run_time=0.4)
                self.add(dot, val)
                self.play(Create(curve), tr.animate.set_value(n), run_time=D * 0.75, rate_func=linear)
                self.wait(max(0.1, D * 0.25 - 0.4))

            elif t == "compare":
                (na, va), (nb, vb) = spec["a"], spec["b"]
                big = max(va, vb)
                ra, rb = 3.2 * va / big, 3.2 * vb / big
                ca = Circle(radius=max(ra, 0.08), color=C["positivo"], fill_opacity=0.9, stroke_width=0)
                cb = Circle(radius=max(rb, 0.08), color=C["secundario"], fill_opacity=0.9, stroke_width=0)
                ca.move_to(DOWN * 1.0 + LEFT * 0)
                cb.move_to(DOWN * 1.0)
                if ra < rb:
                    ca.move_to(cb.get_bottom() + UP * ra)
                else:
                    cb.move_to(ca.get_bottom() + UP * rb)
                ta = Text(str(na).upper(), font=font_title, color=C["positivo"]).scale(0.8).to_edge(UP, buff=2.3)
                tb = Text(str(nb).upper(), font=font_title, color=C["secundario"]).scale(0.8).next_to(ta, DOWN, buff=0.25)
                ratio = Text(f"{max(va, vb) / max(min(va, vb), 1e-9):.1f}x", font=font_title,
                             color=C["acento"]).scale(1.3).next_to(cb if rb > ra else ca, DOWN, buff=0.3)
                self.play(GrowFromCenter(ca if ra < rb else cb), FadeIn(ta if ra < rb else tb), run_time=D * 0.25)
                self.play(GrowFromCenter(cb if ra < rb else ca), FadeIn(tb if ra < rb else ta), run_time=D * 0.4)
                self.play(FadeIn(ratio, scale=1.6), run_time=0.3)
                if lab:
                    lab.to_edge(DOWN, buff=1.2)
                    self.add(lab)
                self.wait(max(0.1, D * 0.35 - 0.3))

            else:  # stat
                v = Text(str(spec.get("valor", "")), font=font_title, color=C["acento"]).scale_to_fit_width(6.5)
                if v.height > 3.5:
                    v.scale_to_fit_height(3.5)
                v.move_to(UP * 1.0)
                self.play(GrowFromCenter(v), run_time=0.45, rate_func=rate_functions.ease_out_back)
                if lab:
                    lab.next_to(v, DOWN, buff=0.7)
                    self.play(Write(lab), run_time=min(0.8, D * 0.3))
                self.wait(max(0.1, D - 1.3))

    fonts = [str(p) for p in Path(fonts_dir).glob("*.ttf")]
    media = out.parent / "_manim"
    cfg = {"pixel_width": 1080, "pixel_height": 1920, "frame_width": 9.0, "frame_height": 16.0,
           "frame_rate": 30, "media_dir": str(media), "output_file": out.stem, "disable_caching": True,
           "verbosity": "WARNING", "progress_bar": "none", "format": "mp4", "write_to_movie": True}
    ctx = [manimpango.register_font(f) for f in fonts]
    try:
        with tempconfig(cfg):
            sc = Anim()
            sc.render()
            produced = Path(sc.renderer.file_writer.movie_file_path)
    finally:
        for f in fonts:
            try:
                manimpango.unregister_font(f)
            except Exception:  # noqa: BLE001
                pass
    shutil.move(str(produced), out)
    if cache_dir:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy(out, Path(cache_dir) / f"anim_{key}.mp4")
    return out


__all__ = ["render_anim"]
