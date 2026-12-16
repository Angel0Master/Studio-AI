"""Subtítulos ASS: bloques cortos con la palabra activa resaltada (karaoke),
más textos fijos (gancho en el frame 1, destello del logo, etc.).

El estilo es un dict resuelto (ver config/plantillas/subtitulos.yaml):
    fuente_familia, tamano, color, color_activo, contorno, sombra,
    mayusculas, palabras_por_bloque, escala_activa, posicion_y
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ENDERS = (".", "!", "?", ",", ";", ":", "…")


def hex_to_ass(hex_color: str, alpha: int = 0) -> str:
    """'#RRGGBB' -> '&HAABBGGRR' (alpha 0 = opaco, 255 = invisible)."""
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", "\\N")


@dataclass
class _Style:
    name: str
    font: str
    size: int
    primary: str
    outline_color: str = "&H00000000"
    back: str = "&H80000000"
    bold: int = 0
    outline: float = 6
    shadow: float = 2
    border_style: int = 1  # 1 = contorno, 3 = caja opaca
    align: int = 5
    margin_v: int = 0

    def line(self) -> str:
        return (
            f"Style: {self.name},{self.font},{self.size},{self.primary},&H000000FF,"
            f"{self.outline_color},{self.back},{self.bold},0,0,0,100,100,0,0,"
            f"{self.border_style},{self.outline},{self.shadow},{self.align},60,60,{self.margin_v},1"
        )


class AssBuilder:
    def __init__(self, width: int = 1080, height: int = 1920):
        self.w, self.h = width, height
        self.styles: dict[str, _Style] = {}
        self.events: list[tuple[int, float, float, str, str]] = []

    # ----------------------------------------------------------- estilos
    def add_style(self, name: str, font: str, size: int, color: str, outline_color: str = "#000000",
                  outline: float = 6, shadow: float = 2, box: bool = False, back: str = "#000000",
                  back_alpha: int = 128) -> None:
        self.styles[name] = _Style(
            name=name, font=font, size=size, primary=hex_to_ass(color),
            outline_color=hex_to_ass(outline_color), back=hex_to_ass(back, back_alpha),
            outline=outline, shadow=shadow, border_style=3 if box else 1,
        )

    # ----------------------------------------------------------- eventos
    def add_text(self, text: str, start: float, end: float, style: str, x: float = 0.5, y: float = 0.5,
                 fx: str = "", layer: int = 5) -> None:
        """Texto fijo en (x, y) como fracciones de la pantalla. `fx` = tags ASS extra."""
        pos = f"\\an5\\pos({int(self.w * x)},{int(self.h * y)})"
        self.events.append((layer, start, end, style, "{" + pos + fx + "}" + _esc(text)))

    def add_karaoke(self, words, style_name: str, cfg: dict, active_color: str,
                    emph: set[int] | None = None, emph_color: str | None = None) -> None:
        """Bloques de N palabras; la palabra que se está diciendo cambia de color y rebota.
        `emph`: índices de palabras clave -> siempre en `emph_color` y más grandes al sonar."""
        emph = emph or set()
        emc = hex_to_ass(emph_color) if emph_color else None
        n = max(1, int(cfg.get("palabras_por_bloque", 3)))
        upper = bool(cfg.get("mayusculas", True))
        scale = int(cfg.get("escala_activa", 115))
        y = float(cfg.get("posicion_y", 0.66))
        act = hex_to_ass(active_color)

        size0 = self.styles[style_name].size
        cw0 = size0 * (0.70 if upper else 0.58)
        limit = self.w - 240  # 120 px libres a cada lado (zona segura)
        peak0 = (scale + 34) / 100

        def _width(ws):  # ancho del bloque contando que UNA palabra (la más larga) se agranda
            base = sum(len(x.text) for x in ws) * cw0 + (len(ws) - 1) * size0 * 0.3
            return base + max(len(x.text) for x in ws) * cw0 * (peak0 - 1)

        chunks, cur = [], []
        for gi, w in enumerate(words):
            w = type(w)(w.text, w.start, w.end)
            w.gi = gi  # índice global (para énfasis)
            if cur and _width(cur + [w]) > limit:  # no cabe: cerrar el bloque antes (letras grandes siempre)
                chunks.append(cur)
                cur = []
            cur.append(w)
            if len(cur) >= n or w.text.rstrip().endswith(ENDERS):
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)

        pos = f"\\an5\\pos({self.w // 2},{int(self.h * y)})"
        for ci, chunk in enumerate(chunks):
            next_start = chunks[ci + 1][0].start if ci + 1 < len(chunks) else None
            texts = [_esc(w.text.upper() if upper else w.text) for w in chunk]
            # Que el bloque NUNCA cambie de renglón: si con la palabra agrandada no cabe, se encoge todo.
            size = self.styles[style_name].size
            cw = size * (0.70 if upper else 0.58)
            has_emph = any(c.gi in emph for c in chunk) and emc
            peak = (scale + (34 if has_emph else 12)) / 100
            est = sum(len(t) for t in texts) * cw + (len(texts) - 1) * size * 0.3
            worst = est + max(len(t) for t in texts) * cw * (peak - 1)
            fit = min(1.0, (self.w - 240) / max(worst, 1))
            F = int(round(fit * 100))
            reset = f"{{\\r\\fscx{F}\\fscy{F}}}"
            for i, w in enumerate(chunk):
                start = w.start
                if i + 1 < len(chunk):
                    end = chunk[i + 1].start
                else:
                    end = w.end + 0.25
                    if next_start is not None:
                        end = min(end, next_start)
                if end <= start:
                    end = start + 0.05
                parts = []
                for j, t in enumerate(texts):
                    is_emph = chunk[j].gi in emph and emc
                    if j == i:
                        col = emc if is_emph else act
                        big = scale + 24 if is_emph else scale
                        mid = big + 16
                        mid, big = int(mid * fit), int(big * fit)
                        tilt = ""
                        if cfg.get("inclinacion") or is_emph:
                            ang = -2.2 if (ci + j) % 2 == 0 else 2.2
                            tilt = f"\\frz{ang}"
                        parts.append(f"{{\\c{col}&{tilt}\\fscx{F}\\fscy{F}\\t(0,65,\\fscx{mid}\\fscy{mid})"
                                     f"\\t(65,145,\\fscx{big}\\fscy{big})}}{t}{reset}")
                    elif is_emph:
                        parts.append(f"{{\\c{emc}&}}{t}{reset}")
                    elif cfg.get("atenuar"):  # estilo "foco": las demás palabras tenues
                        parts.append(f"{{\\alpha&H99&}}{t}{reset}")
                    else:
                        parts.append(t)
                pop = "\\fad(40,0)" if i == 0 else ""
                self.events.append((10, start, end, style_name,
                                    "{" + pos + pop + f"\\q2\\fscx{F}\\fscy{F}" + "}" + " ".join(parts)))

    # ----------------------------------------------------------- salida
    def write(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {self.w}", f"PlayResY: {self.h}",
            "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            *[s.line() for s in self.styles.values()], "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
        for layer, s, e, st, txt in sorted(self.events, key=lambda ev: (ev[1], ev[0])):
            lines.append(f"Dialogue: {layer},{_ts(s)},{_ts(e)},{st},,0,0,0,,{txt}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
