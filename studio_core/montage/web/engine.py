"""Motor web: animaciones hechas en HTML/canvas que se graban cuadro por cuadro con Playwright.

Cada estilo es una plantilla en studio_core/montage/web/plantillas/<estilo>.html que expone:
    window.ready      -> Promise (fuentes e imágenes cargadas)
    window.renderAt(t) -> dibuja el instante t (segundos). Debe ser determinista: el mismo t = el mismo cuadro.
La plantilla recibe window.SPEC = {"beats": [...], "total": s, "w": 1080, "h": 1920, "datos": {...}}.

Así se graban exactamente los cuadros que hacen falta (sin perder ninguno), aunque la PC sea lenta.
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLANTILLAS = HERE / "plantillas"
FUENTES = HERE.parents[2] / "assets" / "fuentes"
ESTILOS = sorted(p.stem for p in PLANTILLAS.glob("*.html") if not p.stem.startswith("_"))


def _launch(p):
    try:
        return p.chromium.launch()
    except Exception:  # noqa: BLE001  — navegador preinstalado en otra ruta
        for exe in [os.environ.get("STUDIO_CHROMIUM", "")] + glob.glob("/opt/pw-browsers/chromium") + \
                glob.glob("/opt/pw-browsers/chromium-*/chrome-linux/chrome"):
            if exe and Path(exe).exists():
                return p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        raise


ICONOS = HERE.parents[2] / "assets" / "doodle_icons"


def _with_icons(spec: dict) -> dict:
    """Mete en datos.iconos el SVG de cada ícono Tabler que pidan las frases (estilo lápiz, etc.)."""
    names = set()
    for b in spec.get("beats", []):
        for o in b.get("iconos", []) or []:
            names.add(o if isinstance(o, str) else o.get("nombre", ""))
    import re

    icons = dict(spec.get("datos", {}).get("iconos", {}))
    for n in names:
        f = ICONOS / f"{n}.svg"
        if n and f.exists():
            body = f.read_text(encoding="utf-8")
            icons[n] = re.sub(r"^.*?<svg[^>]*>|</svg>\s*$", "", body, flags=re.S).strip()
    return dict(spec, datos=dict(spec.get("datos", {}), iconos=icons))


def _page_html(estilo: str, spec: dict) -> str:
    spec = _with_icons(spec)
    if estilo == "mapa":  # contornos de países (Natural Earth, dominio público)
        f = HERE.parents[2] / "assets" / "mapas" / "paises_110m.json"
        spec = dict(spec, datos=dict(spec["datos"], paises=json.loads(f.read_text(encoding="utf-8"))))
    tpl = (PLANTILLAS / f"{estilo}.html").read_text(encoding="utf-8")
    common = (PLANTILLAS / "_comun.js").read_text(encoding="utf-8")
    fonts = "\n".join(
        f"@font-face{{font-family:'{n}';src:url('{(FUENTES / f).as_uri()}');}}"
        for n, f in (("Montserrat", "Montserrat-SemiBold.ttf"), ("MontserratXB", "Montserrat-ExtraBold.ttf"),
                     ("MontserratBlack", "Montserrat-Black.ttf"), ("Anton", "Anton-Regular.ttf"),
                     ("Hand", "PatrickHand-Regular.ttf")))
    head = (f"<style>{fonts}html,body{{margin:0;padding:0;overflow:hidden;background:#000}}"
            f"canvas{{display:block}}</style>"
            f"<script>window.SPEC={json.dumps(spec, ensure_ascii=False)};</script><script>{common}</script>")
    return tpl.replace("<!--HEAD-->", head)


def render_web_video(estilo: str, beats: list[dict], total: float, out: str | Path, work_dir: str | Path,
                     fps: int = 30, w: int = 1080, h: int = 1920, datos: dict | None = None, logger=None,
                     scale: float = 1.0) -> Path:
    """Graba la plantilla `estilo` a un mp4 sin audio. `scale` < 1 renderiza más chico (pruebas rápidas)."""
    from playwright.sync_api import sync_playwright

    say = logger.info if logger else print
    if estilo not in ESTILOS:
        raise ValueError(f"Estilo web desconocido: {estilo}. Disponibles: {', '.join(ESTILOS)}")
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    spec = {"beats": beats, "total": total, "w": w, "h": h, "datos": datos or {}}
    html = work / f"web_{estilo}.html"  # archivo local: así carga las fuentes con file://
    html.write_text(_page_html(estilo, spec), encoding="utf-8")
    n = int(round(total * fps))
    say(f"Animación web «{estilo}» — {n} cuadros…")
    vw, vh = int(w * scale), int(h * scale)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-framerate", str(fps), "-i", "-",
                            "-vf", f"scale={w}:{h}:flags=lanczos", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "17", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    with sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
        page.goto(html.as_uri())
        page.evaluate("window.ready")
        for i in range(n):
            page.evaluate(f"window.renderAt({i / fps})")
            enc.stdin.write(page.screenshot(type="jpeg", quality=93))
            if i and i % (fps * 10) == 0:
                say(f"  {i}/{n} cuadros")
        browser.close()
    enc.stdin.close()
    enc.wait()
    if enc.returncode != 0:
        raise RuntimeError("ffmpeg falló al codificar la animación web")
    return Path(out)
