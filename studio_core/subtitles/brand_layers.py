"""Capas de marca sobre el video: subtítulos karaoke con el estilo elegido,
gancho en pantalla desde el frame 1, marca de agua y destello de logo en el loop."""
from __future__ import annotations

from ..config import Project
from .ass import AssBuilder, hex_to_ass


def brand_builder(project: Project, sub_style: str = "bold_pop") -> tuple[AssBuilder, dict]:
    b = project.brand
    v = b["video"]
    builder = AssBuilder(v["ancho"], v["alto"])
    styles = project.template("subtitulos")
    cfg = dict(styles[sub_style])
    _, fam = project.font(cfg["fuente"])
    builder.add_style("Sub", fam, cfg["tamano"], project.color(cfg["color"]),
                      outline_color=project.color(cfg.get("color_contorno", "#000000")),
                      outline=cfg["contorno"], shadow=cfg["sombra"])
    cfg["_activo"] = project.color(cfg["color_activo"])

    _, hook_fam = project.font("gancho")
    # Gancho: texto oscuro sobre caja de color acento (BorderStyle 3).
    builder.add_style("Hook", hook_fam, 132, project.color("fondo"), outline_color=project.color("acento"),
                      outline=22, shadow=0, box=True)
    _, mark_fam = project.font("enfasis")
    builder.add_style("Mark", mark_fam, 38, project.color("texto"), outline=2, shadow=0)
    builder.add_style("Flash", hook_fam, 170, project.color("acento"), outline=10, shadow=0)
    _, sub_fam = project.font("subtitulos")
    builder.add_style("Badge", sub_fam, 44, project.color("fondo"), outline_color=project.color("acento"),
                      outline=12, shadow=0, box=True)
    builder.add_style("Head", hook_fam, 140, project.color("texto"), outline=9, shadow=5)
    builder.add_style("HeadBox", hook_fam, 140, project.color("fondo"), outline_color=project.color("acento"),
                      outline=18, shadow=0, box=True)
    return builder, cfg


def _rows(text: str, max_chars: int = 11) -> list[str]:
    rows, cur = [], ""
    for w in text.upper().split():
        test = f"{cur} {w}".strip()
        if len(test) <= max_chars or not cur:
            cur = test
        else:
            rows.append(cur)
            cur = w
    if cur:
        rows.append(cur)
    return rows


def add_headline(builder: AssBuilder, text: str, start: float, end: float, index: int = 0,
                 y_center: float = 0.20) -> list[float]:
    """Titular cinético: filas apiladas que entran una tras otra con rebote.
    La última fila va en caja de color acento. Devuelve los tiempos de entrada (para efectos)."""
    rows = _rows(text)
    row_h = 156
    y0 = builder.h * y_center - (len(rows) - 1) * row_h / 2
    tilt = (-2.5, 2, -1.5, 2.5)[index % 4]
    times = []
    for k, row in enumerate(rows):
        t0 = start + k * 0.16
        style = "HeadBox" if k == len(rows) - 1 and len(rows) > 1 else "Head"
        fx = (f"\\frz{tilt}\\fscx30\\fscy30\\t(0,110,\\fscx118\\fscy118)\\t(110,200,\\fscx100\\fscy100)"
              f"\\fad(0,120)")
        builder.add_text(row, t0, end, style, 0.5, (y0 + k * row_h) / builder.h, fx=fx, layer=15)
        times.append(t0)
    return times


def add_brand_layers(builder: AssBuilder, project: Project, duration: float, hook_text: str | None = None,
                     hook_end: float = 2.5) -> None:
    b = project.brand
    if hook_text:
        # Visible desde 0.00 s (frame 1), sin animación de entrada; sale con un fundido corto.
        for k, row in enumerate(_rows(hook_text, 16)):
            builder.add_text(row, 0.0, hook_end, "Hook", 0.5, 0.16 + k * 0.075, fx="\\fad(0,150)", layer=20)
    wm = b.get("marca_de_agua", {})
    if wm:
        alpha = int(255 * (1 - float(wm.get("opacidad", 0.5))))
        x, y = {"arriba_derecha": (0.80, 0.045), "arriba_izquierda": (0.20, 0.045),
                "abajo_derecha": (0.80, 0.955)}.get(wm.get("posicion", "arriba_derecha"), (0.80, 0.045))
        builder.add_text(wm["texto"], 0.0, duration, "Mark", x, y, fx=f"\\alpha&H{alpha:02X}&", layer=1)
    flash = float(b.get("cierre_loop", {}).get("destello_logo_seg", 0))
    if flash > 0 and wm:
        # Pantalla de color de fondo que tapa la escena, y encima el logo.
        bg = hex_to_ass(project.color("fondo"))
        builder.events.append((29, max(0.0, duration - flash), duration, "Flash",
                               f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c{bg}\\fad(60,0)}}"
                               f"m 0 0 l {builder.w} 0 {builder.w} {builder.h} 0 {builder.h}{{\\p0}}"))
        builder.add_text(wm["texto"], max(0.0, duration - flash), duration, "Flash", 0.5, 0.5,
                         fx="\\fad(60,60)\\t(\\fscx112\\fscy112)", layer=30)
