"""Verificación automática antes de entregar un video (reglas del playbook).

Revisa: duración, ninguna toma de más de 3 s, planos seguidos distintos, gancho en pantalla igual al guion,
movimiento/contraste en el frame 1, final en loop, llamada a la acción final, cifras con fuente,
audio a -14 LUFS / techo -1 dBTP y MP4 válido. Escribe `verificacion.md` (con la tabla de fuentes) junto al video.

Uso suelto:  python -m studio_core.verificar output/<id>        (lee meta.json y el guion de ese video)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from .config import Project, load_yaml

STOP = {"the", "a", "an", "you", "to", "is", "it", "and", "of", "in", "this", "that", "for", "on", "with", "got",
        "do", "does", "be", "are", "was", "so", "just", "its", "it's", "i", "me", "my", "your", "they", "them"}
NUM = re.compile(r"\d|percent|\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
                 r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|"
                 r"ninety|hundred|thousand|million|billion|half|twice)\b", re.I)


def _words(t: str) -> set[str]:
    return {w for w in re.sub(r"[^a-z' ]", " ", t.lower().replace("*", "")).split() if w not in STOP and len(w) > 2}


def loop_conecta(primera: str, ultima: str) -> bool:
    """La última frase lleva de vuelta a la primera: comparte palabras clave con ella
    (misma regla que el evaluador del motor viral) o termina en puente (…, 'because', 'and')."""
    fin = ultima.strip().lower()
    return bool(_words(primera) & _words(ultima)) or fin.endswith(("…", "...", ",", " because", " and", " so"))


assert loop_conecta("This fox is about to catch a mouse it can't even see.", "That's how a fox catches a mouse.")
assert not loop_conecta("This fox is about to catch a mouse.", "Did you know?")


def tiene_cifra(t: str) -> bool:
    """¿La frase da un dato numérico? ("Question three", "part two"... son numeración, no datos.)"""
    t = re.sub(r"\b(question|number|part|step|round|level)\s+\w+|\ball\s+\w+|\b\w+\s+(questions?|seconds?)\b",
               "", t.replace("*", ""), flags=re.I)  # numeración y reglas del juego, no datos
    return bool(NUM.search(t))


assert tiene_cifra("about seventy-three percent were a hit") and not tiene_cifra("Question three is the tricky one")
assert not tiene_cifra("Bet you can't get all three right. Three seconds each. Go!")
assert tiene_cifra("Cheetahs reach 120 km/h")


def _probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                       capture_output=True, text=True)
    return json.loads(r.stdout or "{}") if r.returncode == 0 else {}


def _loudness(path: Path) -> tuple[float, float]:
    """(LUFS integrado, pico verdadero dBTP) medidos por ffmpeg (ebur128, filtro estándar EBU R128)."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    p = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail)
    return (float(i.group(1)) if i else float("nan"),
            float(p.group(1)) if p and p.group(1) != "-inf" else float("-inf"))


def _first_frames(path: Path, w: int = 108, h: int = 192):
    """Cuadros 0 y ~0.2 s en miniatura (gris) para medir movimiento y contraste del frame 1."""
    import numpy as np

    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h},format=gray",
                        "-frames:v", "7", "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    n = len(a) // (w * h)
    return (a[:w * h].reshape(h, w).astype(float), a[(n - 1) * w * h:n * w * h].reshape(h, w).astype(float)) \
        if n >= 2 else (None, None)


def frac_negros(path: Path, w: int = 54, h: int = 96) -> float:
    """Fracción de cuadros (1 por segundo) casi negros: solo subtítulos sobre fondo vacío (render 3D fallido)."""
    import numpy as np

    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps=1,scale={w}:{h},format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    n = len(a) // (w * h)
    if not n:
        return 0.0
    return float(((a[:n * w * h].reshape(n, -1) < 12).mean(axis=1) > 0.9).mean())


def verificar(project: Project, meta: dict, script: dict, formato: str = "") -> dict:
    pb = load_yaml(project.root / "config" / "playbook.yaml")
    ret = pb["retencion"]
    lo, hi = ret["duracion_seg"]["min"], ret["duracion_seg"]["story_max" if formato == "story" else "max"]
    max_toma = float(ret["cambio_visual_cada_seg"][1])
    mp4 = Path(meta["archivo"])
    checks = []

    def check(nombre, ok, detalle):
        checks.append({"regla": nombre, "ok": bool(ok), "detalle": detalle})

    # MP4 válido
    pr = _probe(mp4)
    vs = [s for s in pr.get("streams", []) if s.get("codec_type") == "video"]
    au = [s for s in pr.get("streams", []) if s.get("codec_type") == "audio"]
    dur = float(pr.get("format", {}).get("duration", 0) or 0)
    check("MP4 válido (ffprobe)", vs and au and dur > 0,
          f"{vs[0]['codec_name']} {vs[0]['width']}x{vs[0]['height']} + {au[0]['codec_name']}" if vs and au
          else "ffprobe no encontró video y audio")
    # Duración
    check(f"Duración {lo}-{hi} s", lo <= dur <= hi, f"{dur:.1f} s")
    # Tomas
    cortes = sorted(meta.get("cortes") or [])
    largos = [(a, b) for a, b in zip(cortes, cortes[1:] + [dur or meta.get("duracion", 0)]) if b - a > max_toma + 0.05]
    tomas = [b - a for a, b in zip(cortes, cortes[1:] + [dur])]
    check(f"Ninguna toma de más de {max_toma:g} s", cortes and not largos,
          (f"{len(cortes)} tomas, la más larga {max(tomas):.2f} s" if tomas else "sin lista de cortes")
          + (f"; largas: {[(round(a, 2), round(b, 2)) for a, b in largos]}" if largos else ""))
    planos = meta.get("planos_3d") or []
    rep = [i + 1 for i, (p, q) in enumerate(zip(planos, planos[1:]))
           if (p.get("ver"), p.get("plano"), p.get("angulo"), p.get("dist")) ==
           (q.get("ver"), q.get("plano"), q.get("angulo"), q.get("dist"))]
    if planos:
        check("Planos seguidos distintos", not rep, f"{len(planos)} planos" + (f"; repetidos tras: {rep}" if rep else ""))
    # Gancho
    hook = script.get("hook")
    pantalla = hook.get("pantalla") if isinstance(hook, dict) else hook
    check("Gancho en pantalla = guion (frame 1)", pantalla and meta.get("hook") == pantalla,
          f"pantalla: {meta.get('hook')!r} / guion: {pantalla!r}")
    if meta.get("estilo") == "escenas3d" or script.get("estilo") == "escenas3d":
        dims = (vs[0].get("width"), vs[0].get("height")) if vs else (None, None)
        check("Short vertical 9:16 (1080x1920)", dims == (1080, 1920), f"{dims[0]}x{dims[1]}")
        sin_ancla = [(i, k) for i, ln in enumerate(script.get("lines", []), 1)
                     for k, shot in enumerate(ln.get("tomas", []), 1)
                     if shot.get("en") and not re.search(r"(?<!\w)" + re.escape(str(shot["en"])) + r"(?!\w)",
                                                       ln.get("text", "").replace("*", ""), re.I)]
        check("Anclas 3D presentes en su frase", not sin_ancla, f"anclas inválidas: {sin_ancla}" if sin_ancla else "OK")
        from .montage.escenas3d.run import _obj

        planos = [(i, o) for i, ln in enumerate(script.get("lines", []), 1) for shot in ln.get("tomas", [])
                  for o in (list(shot.get("objetos", []))
                            + [p.get("modelo") for p in (shot.get("mesa") or shot.get("props") or []) if isinstance(p, dict) and p.get("modelo")]
                            + [a.get("objeto_mano") for a in (shot.get("actores") or []) if isinstance(a, dict) and a.get("objeto_mano")])
                  if not _obj(o)[2]]
        check("Objetos 3D reales (sin emojis planos)", not planos,
              f"sin modelo 3D: {[(i, o) for i, o in planos][:6]}" if planos else "todos son modelos de Blender")
    f0, f1 = _first_frames(mp4)
    if f0 is not None:
        mov, con = float(abs(f1 - f0).mean()), float(f0.std())
        check("Movimiento o contraste fuerte en el frame 1", mov > 4 or con > 45,
              f"cambio medio en 0.2 s: {mov:.1f} · contraste: {con:.0f}")
    negros = frac_negros(mp4)
    check("Imagen visible (sin cuadros en negro)", negros <= 0.2, f"{negros:.0%} de los segundos casi negros")
    # Loop + CTA
    lines = [ln["text"] for ln in script.get("lines", [])]
    if pb["retencion"].get("final_en_loop") and len(lines) >= 2:
        check("Loop: la última frase conecta con la primera", loop_conecta(lines[0], lines[-1]),
              f"última: {lines[-1].replace('*', '')!r}")
    if script.get("cta"):
        check("Llamada a la acción en los últimos 3 s", bool(meta.get("cta_pantalla")),
              f"{meta.get('cta_pantalla')!r} (cta: {script['cta']})")
    # La fuente se refiere a la narración realmente renderizada, no a un guion editado después.
    rendered = [f.get("texto", "") for f in meta.get("frases", [])]
    if not rendered and (script.get("estilo") == "escenas3d" or meta.get("estilo") == "escenas3d"):
        check("Narración renderizada registrada", False, "faltan frases en meta.json")
    if rendered:
        distinto = [i + 1 for i in range(max(len(lines), len(rendered)))
                    if i >= len(lines) or i >= len(rendered)
                    or lines[i].replace("*", "").strip() != rendered[i].replace("*", "").strip()]
        check("Narración renderizada coincide con guion", not distinto,
              "coincide" if not distinto else f"frases diferentes: {distinto}; requiere regenerar video")
    afs = script.get("afirmaciones", [])
    cubiertas = {a.get("frase") for a in afs if a.get("estado") in ("verificado", "reformulado") and a.get("fuente")}
    sin = [i + 1 for i, t in enumerate(rendered or lines) if tiene_cifra(t) and i + 1 not in cubiertas]
    pendientes = [a.get("frase") for a in afs if a.get("estado") not in ("verificado", "reformulado") or not a.get("fuente")]
    check("Cada cifra tiene fuente (campo afirmaciones)", not sin and not pendientes,
          f"{len(afs)} afirmaciones" + (f"; frases con cifras sin fuente: {sin}" if sin else "")
          + (f"; afirmaciones pendientes: {pendientes}" if pendientes else ""))
    # Audio
    if au:
        lufs, peak = _loudness(mp4)
        check("Audio a -14 LUFS (±1) y pico ≤ -1 dBTP", abs(lufs + 14) <= 1.0 and peak <= -1.0 + 0.05,
              f"{lufs:.1f} LUFS · pico verdadero {peak:.1f} dBTP")
    # Voz
    check("Voz", True, meta.get("voz", "?"))

    ok = all(c["ok"] for c in checks)
    md = [f"# Verificación — {meta.get('id')}", "", f"Archivo: `{mp4.name}` · {'TODO OK' if ok else 'CON FALLAS'}", "",
          "| Regla | Resultado | Detalle |", "|---|---|---|"]
    md += [f"| {c['regla']} | {'✅' if c['ok'] else '❌'} | {c['detalle']} |" for c in checks]
    if afs:
        md += ["", "## Fuentes", "", "| Frase | Afirmación | Fuente | Estado |", "|---|---|---|---|"]
        md += [f"| {a.get('frase', '')} | {a.get('afirmacion', '')} | {a.get('fuente', '')} | {a.get('estado', '')} |"
               for a in afs]
    if meta.get("gancho_reescrito"):
        g = meta["gancho_reescrito"]
        md += ["", f"Gancho reescrito por el motor viral: {g['reescrito']!r}. Se usó el original: {g['original']!r}."]
    (mp4.parent / "verificacion.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return {"ok": ok, "checks": checks}


if __name__ == "__main__":  # python -m studio_core.verificar output/<id> [ruta_guion.json]
    root = Path(__file__).resolve().parents[1]
    d = Path(sys.argv[1])
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    from formats.common import load_script

    sp = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    fmt = meta.get("formato", meta["id"].split("_")[0])
    script = json.loads(sp.read_text(encoding="utf-8")) if sp else \
        load_script(root / "formats" / fmt, meta["id"].split("_", 1)[1])
    res = verificar(Project.load(root), meta, script, fmt)
    meta["verificacion"] = res
    (d / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print((d / "verificacion.md").read_text(encoding="utf-8"))
    sys.exit(0 if res["ok"] else 1)
