"""Planifica y renderiza el estilo "escenas3d" (Blender): muchas tomas cortas, cada una con una acción 3D que
ocurre JUSTO cuando la voz dice la palabra, cámara viva, barridos entre frases y efectos de sonido sincronizados.

Guion (cada línea):
  "tomas": [{"tipo": "cae", "objetos": [{"emoji": "🍅", "en": "tomatoes"}, "🧅"], "recipiente": "olla",
             "en": "drop"}, ...]
Tipos: presenta, cae, corta, crece, explota, choque, proceso, interior, cifra/texto, compara, lluvia, orbita,
planeta, cocina. Ver TIPOS abajo para los campos de cada uno.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from ..blender3d.run import find_blender
from .catalogo import MODELOS, modelo_para_emoji

SHOTS_PY = Path(__file__).resolve().parent / "blender_shots.py"
MAX_TOMA = 2.6   # s: una toma más larga se divide en composiciones distintas, no se repite la acción
MIN_TOMA = 0.7

TIPOS = {
    "presenta": "1-3 objects drop in one by one (each on its own word) and the camera orbits",
    "cae": "objects fall into a container (\"recipiente\": olla|bol|sarten|vaso|plato or none) with splash; "
           "\"liquido\": hex color",
    "corta": "a knife slices the object in half on a cutting board (\"en\" = the cutting word)",
    "crece": "object grows giant next to a tiny reference (2nd object, default 🧍); \"escala\": 3-10",
    "explota": "object shakes then explodes into flying pieces with fire and smoke",
    "choque": "two objects fly into each other and explode on impact",
    "proceso": "2-4 objects appear left to right joined by growing arrows with flowing light (steps of a process)",
    "interior": "a big object splits open revealing 1-3 smaller objects inside (how it works inside)",
    "cifra": "giant 3D number or 1-3 words (\"texto\") counts up and slams in; optional 1-2 decorative objects",
    "compara": "2-3 bars grow to real values (\"valores\": numbers, \"etiquetas\": labels) with objects on top",
    "lluvia": "dozens of copies of 1-2 objects rain down and pile up",
    "orbita": "first object in the middle, the others orbit around it",
    "planeta": "a 3D planet (\"planeta\": tierra|marte|luna|jupiter|venus|sol) in space; optional object that "
               "flies in and hits it (\"impacto\": true/false)",
    "cocina": "pan or pot on a lit stove (\"recipiente\": sarten|olla); objects drop in on their words and sizzle "
              "with steam",
    "rayos_x": "Zack-D-style X-ray / holographic scan reveal: 1st object turns glowing translucent blue while a "
               "neon laser ring scans it and reveals the 2nd object pulsing inside at \"en\"",
    "vs": "high-energy face-off: 2 objects slam in from left and right with a glowing electric divider and 3D VS "
          "badge in the center at \"en\"",
    "reaccion": "chain reaction / energy or thermal cascade across 1-4 objects: glowing shockwave ring + rising "
                "sparks/embers pulse through the objects at \"en\"",
    "actores": "CINEMATIC 3D CHARACTERS (Pixar/Zack-D style): 1-2 articulated 3D humans (\"actores\": [{\"id\": "
               "leo|maya|chef|sam|prof|kid, \"x\": -0.85, \"y\": 0.15, optional \"de\": [-2.2, 0.4] to walk in, "
               "\"habla\": true/false, \"accion\": habla|explica|saluda|celebra|salta|usa|recoge|lanza|sostiene|"
               "corta|mezcla|trabaja|retrocede|bebe (glass to mouth)|dolor (both hands to forehead)|piensa (hand on "
               "chin)|tiembla (shivers)|sienta, optional \"accion_en\": action triggered at \"en\", \"expresion\": "
               "neutral|explica|feliz|rie|sorpresa|shock|panico|duda|esceptico|enojo|orgulloso|dolor|frio|lengua "
               "(sticks the tongue out), optional "
               "\"expresion_en\": expression triggered at \"en\", optional \"objeto_mano\": 3D model held in hand}]) "
               "inside custom lived-in 3D sets (\"escenario\": cocina_isla|laboratorio|sala|calle_cafe|plaza_historica), "
               "with tabletop 3D props (\"mesa\": [{\"modelo\": \"...\", \"x\": 0.0}]), physical events at \"en\" "
               "(\"evento\": chispas|explota|congela|vapor|brilla|escaneo) and multi-camera film angles "
               "(\"camara\": {\"plano\": dos|primer_0|primer_1|ots_0|ots_1|seguimiento|detalle|general, optional \"dutch\"})",
    "anatomia": "DETAILED 3D ANATOMY CUTAWAY of a human head (side view, x-ray skin, open skull): brain with real "
                "folds, roof of mouth, moving tongue, trigeminal nerve with glowing impulses, pulsing arteries and "
                "veins, jaw joint and neck vertebrae. \"foco\": frio (ice hits the roof of the mouth and freezes it)|"
                "vasos (vessels squeeze then swell and throb)|nervio (impulses race along the nerve to the forehead = "
                "pain)|cerebro (the brain itself lights up)|lengua (tongue presses the palate and warms it)|"
                "articulacion (jaw opens on its joint); the action happens at \"en\"; optional \"etiqueta\" (short "
                "on-screen label). No \"objetos\" needed",
    "escena": "STORY MODE (\"modo\": \"historia\"): 2D cartoon characters (assets/personajes/<id>.png) in a 3D toon set "
              "(\"lugar\": calle|oficina|cocina) with ink outlines; \"luz\": dia|dorado|noche; \"personajes\", \"props\", "
              "\"tanque\", \"evento\" (fuga|pinta|gruñe|revienta|ola|espesa) at the \"en\" word, \"camara\" "
              "(plano general|medio|primer, foco, az, el, bajo, dutch, push). See historia.py",
}
FONDOS = ("estudio", "cocina", "lab", "cielo", "espacio")
VARIANTES = [{"az": 28, "dist": 0.8}, {"az": -30, "dist": 0.9, "el": 8}, {"az": 12, "dist": 0.68, "el": -4},
             {"az": -18, "dist": 1.1, "el": 14}, {"az": 42, "dist": 0.75, "el": -10}, {"az": -45, "dist": 1.0, "el": 28},
             {"az": 0, "dist": 0.64, "el": 3}, {"az": 60, "dist": 1.15, "el": 12}]

# palabra dicha -> efecto (se oye lo que se dice)
KEY_SFX = [
    (r"^(boom|explod\w*|explosion|blast\w*|crash\w*|smash\w*|collid\w*|impact\w*|nuke\w*)$", "boom"),
    (r"^(spark\w*|shock\w*|zap\w*|electric\w*|arc\w*|lightning|bolt|volt\w*)$", "zap"),
    (r"^(scan\w*|xray|inside|hidden|secret|microscop\w*)$", "scan"),
    (r"^(versus|vs|fight|battle|beat\w*|slam\w*)$", "slam"),
    (r"^(boil\w*|bubbl\w*|melt\w*|brew\w*|fizz\w*)$", "bubble"),
    (r"^(splash\w*|pour\w*|drip\w*)$", "splash"),
    (r"^(sizzl\w*|fry|fried|fries|frying|sear\w*)$", "sizzle"),
    (r"^(chop\w*|slic\w*|cut|cuts|cutting|dice|diced)$", "chop"),
    (r"^(ding|done|ready|perfect|bingo)$", "ding"),
    (r"^(pop|pops|popped|popping)$", "pop"),
    (r"^(whoosh|zoom\w*|fly|flies|flying|launch\w*|rocket\w*)$", "whoosh"),
    (r"^(tick\w*|clock|seconds?)$", "tick"),
    (r"^(sparkl\w*|magic\w*|shin\w*|glow\w*)$", "sparkle"),
    (r"^(wait|actually|wrong|myth|twist|plot)$", "rewind"),
]


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _match(words, phrase, t_from, t_to):
    """Tiempo de inicio de `phrase` (1+ palabras) dicha entre t_from y t_to, o None."""
    if not phrase:
        return None
    toks = [_norm(x) for x in str(phrase).split() if _norm(x)]
    if not toks:
        return None
    ws = [(w, _norm(w.text)) for w in words if t_from - 0.05 <= w.start <= t_to]
    for i in range(len(ws)):
        ok = all(i + j < len(ws) and (ws[i + j][1] == tk or (len(tk) > 3 and ws[i + j][1].startswith(tk[:max(4, len(tk) - 2)])))
                 for j, tk in enumerate(toks))
        if ok:
            return float(ws[i][0].start)
    return None


def _obj(o):
    """(emoji, palabra 'en', modelo 3D). Acepta {"modelo": "platano", "en": ...}, {"emoji": ...} o un texto."""
    if isinstance(o, dict):
        mod = o.get("modelo") if o.get("modelo") in MODELOS else None
        em = o.get("emoji") or o.get("e")
        return em, o.get("en"), mod or modelo_para_emoji(em)
    if isinstance(o, str) and o in MODELOS:
        return None, None, o
    return o, None, modelo_para_emoji(o)


def objeto_ref(o, emoji_fn):
    """Lo que recibe Blender para un objeto: 'modelo:<nombre>' (3D real) o, si no hay modelo, el PNG del emoji."""
    em, _, mod = _obj(o)
    if mod:
        return f"modelo:{mod}"
    png = emoji_fn(em) if em else None
    if png:
        SIN_MODELO.append(em)
    return str(png) if png else None


SIN_MODELO: list = []  # emojis que no tienen modelo 3D (quedaron como sticker): la verificación los marca


def _auto_toma(ln: dict) -> dict:
    if ln.get("emoji"):
        return {"tipo": "presenta", "objetos": [ln["emoji"]]}
    emph = re.findall(r"\*([^*]+)\*", ln.get("text", ""))
    txt = ln.get("card") or (emph[0] if emph else " ".join(ln.get("text", "").split()[:2]))
    return {"tipo": "texto", "texto": re.sub(r"[*]", "", txt).upper()[:18]}


def _palabras_enteras(palabras, max_chars: int = 13) -> str:
    """Hasta max_chars con palabras completas (un texto 3D cortado a media palabra se lee como error)."""
    out = ""
    for w in palabras:
        test = f"{out} {w}".strip()
        if len(test) > max_chars:
            break
        out = test
    return (out or (palabras[0] if palabras else "")).upper()[:max_chars]


assert _palabras_enteras(["of", "iron", "sold", "for", "scrap"]) == "OF IRON SOLD"


def _texto_narrado(words, a0, a1, p, tk):
    spoken = [w.text.strip(".,!?;:()[]{}\"'") for w in words if a0 <= w.start < a1]
    spoken = [w for w in spoken if w]
    title = _palabras_enteras(spoken, 13)  # nunca cortar una palabra a la mitad (antes: "OF IRON SOLD FO")
    if not title or title == str(tk.get("texto", "")).upper():
        prev = " ".join([w.text for w in words if w.start < a0][-3:]).upper()
        title = f"{prev[:max(0, 17 - len(str(p)))]} {p}".strip() if prev else f"NEXT {p}"
    return title


def _continuacion(tk, words, a0, a1, p):
    """Plan visual nuevo para un corte largo, sin repetir la acción ni el mismo título."""
    objs = tk.get("objetos", [])
    tipo = tk.get("tipo", "presenta")
    base = {key: tk[key] for key in ("fondo",) if key in tk}
    if tipo == "anatomia":  # mismo corte anatómico desde otro ángulo/zoom real (nunca repetir encuadre idéntico)
        cont = {k_: v for k_, v in tk.items() if k_ != "en"}
        ang = 24 if p % 2 else -22
        cont["az"] = float(tk.get("az", 0)) + ang
        cont["dist"] = 0.78 if p % 2 else 1.12
        return cont
    if objs:
        # Un objeto, en otra disposición/acción; nunca se vuelve a representar
        # el golpe, caída o corte del plano original. Su "en" ya no se reutiliza.
        obj = objs[(p - 1) % len(objs)]
        obj = {key: val for key, val in obj.items() if key != "en"} if isinstance(obj, dict) else obj
        tipos = ("crece", "orbita", "presenta") if tipo == "presenta" else ("presenta", "crece", "orbita")
        if p > len(tipos) * len(objs):
            # Sin más combinaciones visuales: pasar a narración, no reiniciar el ciclo.
            return dict(base, tipo="texto", texto=_texto_narrado(words, a0, a1, p, tk))
        nuevo = tipos[(p - 1) % len(tipos)]
        if nuevo == tipo:
            nuevo = "orbita" if tipo != "orbita" else "crece"
        return dict(base, tipo=nuevo, objetos=[obj])
    # Cifras/títulos sin objetos: usar otras palabras de la narración, no
    # volver a golpear exactamente la misma cifra o tarjeta.
    return dict(base, tipo="texto", texto=_texto_narrado(words, a0, a1, p, tk))


ACCION_SIGUE = {"explica": "señala", "habla": "explica", "señala": "habla", "escucha": "piensa", "idle": "escucha",
                "piensa": "escucha", "saluda": "celebra", "celebra": "salta", "usa": "trabaja", "trabaja": "usa",
                "sostiene": "explica", "bebe": "sostiene", "tiembla": "piensa", "dolor": "retrocede"}
# movimientos de cámara: cada toma se mueve distinto que la anterior (nunca solo un acercamiento repetido)
MOVS = ("orbita_izq", "grua_sube", "travelling", "empuje", "orbita_der", "espiral", "grua_baja", "vertigo", "aleja")


def _plano_alterno_actores(tk: dict, ordinal: int, es_antes: bool) -> dict:
    """Corta a otro ángulo cinematográfico real (plano/contraplano/reacción/sobre-hombro) en la misma escena 3D."""
    cam = dict(tk.get("camara") or {})
    actual = str(cam.get("plano", "dos")).lower()
    n_act = len(tk.get("actores") or tk.get("personajes") or [1])
    if n_act >= 2:
        ciclo = {
            "dos": ("primer_0", "ots_1", "primer_1"),
            "seguimiento": ("dos", "primer_1", "ots_0"),
            "primer_0": ("ots_1", "dos", "primer_1"),
            "primer_1": ("ots_0", "dos", "primer_0"),
            "ots_0": ("primer_1", "dos", "ots_1"),
            "ots_1": ("primer_0", "dos", "ots_0"),
            "detalle": ("primer_1", "dos", "ots_0"),
            "mesa": ("primer_1", "dos", "ots_0"),
            "general": ("dos", "primer_0", "ots_1"),
        }.get(actual, ("dos", "primer_0", "ots_1"))
    else:
        ciclo = ("primer_0", "dos", "detalle") if actual != "primer_0" else ("dos", "detalle", "primer_0")
    cam["plano"] = ciclo[(ordinal - 1) % len(ciclo)]
    cam["dutch"] = 0
    out = dict(tk, camara=cam)
    out.pop("evento", None)
    # En sub-tomas posteriores a una caminata o acción puntual, los actores ya están en su sitio
    nuevos_act = []
    for a in (tk.get("actores") or tk.get("personajes") or []):
        ad = dict(a) if isinstance(a, dict) else {"id": str(a)}
        if not es_antes:
            ad.pop("de", None)
            if ad.get("expresion_en"):
                ad["expresion"] = ad.pop("expresion_en")
            # el plano siguiente sigue la acción, no la repite: queda la acción posterior o una distinta
            ad["accion"] = ad.pop("accion_en", None) or ACCION_SIGUE.get(ad.get("accion", "idle"), ad.get("accion", "idle"))
        else:
            ad.pop("expresion_en", None)
            ad.pop("accion_en", None)
        nuevos_act.append(ad)
    if "actores" in out:
        out["actores"] = nuevos_act
    elif "personajes" in out:
        out["personajes"] = nuevos_act
    # Sincronización estricta de props en mesa: NUNCA mostrar un objeto con aparece_en_tm antes de decir su palabra,
    # ni volver a dejarlo caer una segunda vez en tomas posteriores.
    for key_p in ("mesa", "props"):
        if key_p in out and isinstance(out[key_p], list):
            filtrados = []
            for pr in out[key_p]:
                if isinstance(pr, dict) and pr.get("aparece_en_tm"):
                    if es_antes:
                        continue  # todavía no se ha dicho la palabra: no existe en escena
                    pr_clean = dict(pr)
                    pr_clean.pop("aparece_en_tm", None)
                    filtrados.append(pr_clean)
                else:
                    filtrados.append(pr)
            out[key_p] = filtrados
    return out


def _plano_alterno(cam: dict, n: int) -> dict:
    """Continuación de una escena de historia: otro tamaño de plano y lado, con el mismo empujón lento."""
    # Alterna medio <-> primer (un general como continuación deja a los personajes diminutos)
    actual = cam.get("plano", "medio")
    nuevo = {"medio": "primer", "primer": "medio", "general": "medio"}.get(actual, "medio")
    if n % 2 == 0 and actual != "general":
        nuevo = actual
    if isinstance(cam.get("foco"), (list, tuple)) and nuevo == "primer":
        nuevo = "general"  # sin personaje en foco, un primer plano mira a la nada
    return dict(cam, plano=nuevo, az=float(cam.get("az", 0)) + (14 if n % 2 else -14), dutch=0, entrada="rafaga")


def _escenario(tipo, fondo):
    return ("cocina" if tipo in ("cocina", "corta") else
            "lab" if tipo == "anatomia" or (tipo == "rayos_x" and fondo == "estudio") else
            "espacio" if tipo in ("planeta", "orbita") and fondo != "cocina" else
            "estudio" if tipo in ("compara", "lluvia") and fondo == "espacio" else fondo)


def plan_shots(lines, words, spans, starts, ends, total, fps, emoji_fn, fondo="estudio", emph_times=()):
    """Devuelve (tomas para Blender, eventos de sonido [(nombre, t, db)], cortes [t0 de cada toma])."""
    shots, sfx = [], []
    ultima_escena = None  # historias: la última escena con personajes (para continuar una cifra larga)
    for i, (ln, s, e) in enumerate(zip(lines, starts, ends)):
        tomas = [dict(t) for t in (ln.get("tomas") or [_auto_toma(ln)])]
        s0, s1 = spans[i]
        # momento de cada toma = cuando se dice su palabra "en" (o la de su primer objeto)
        anchors, cursor = [], s0
        for tk in tomas:
            a = _match(words, tk.get("en"), cursor, s1 + 0.1)
            if a is None:
                for o in tk.get("objetos", []):
                    a = _match(words, _obj(o)[1], cursor, s1 + 0.1)
                    if a is not None:
                        break
            anchors.append(a)
            if a is not None:
                cursor = a + 0.1
        n = len(tomas)
        bounds = [s]
        for k in range(1, n):
            even = s + (e - s) * k / n
            a = anchors[k]
            b = a - 0.4 if a is not None else even
            b = min(max(b, bounds[-1] + MIN_TOMA), e - MIN_TOMA * (n - k))
            bounds.append(b)
        bounds.append(e)
        for k, tk in enumerate(tomas):
            t0, t1 = bounds[k], bounds[k + 1]
            if tk.get("tipo") == "escena" and tk.get("personajes"):
                ultima_escena = tk
            if t1 - t0 < 0.25:
                continue
            pieces = max(1, math.ceil((t1 - t0) / MAX_TOMA))
            step = (t1 - t0) / pieces
            anchor = anchors[k]
            action_piece = min(pieces - 1, max(0, int((anchor - t0) / step))) if anchor is not None else 0
            for p in range(pieces):
                a0, a1 = t0 + step * p, t0 + step * (p + 1)
                action = p == action_piece
                # Numerar solo las continuaciones, sin reiniciar tras la acción:
                # si hay antes y después, ambos deben tener composición distinta.
                ordinal = p + 1 if p < action_piece else p
                base_esc = tk if tk.get("tipo") == "escena" else (
                    ultima_escena if tk.get("modo") == "historia" and tk.get("tipo") in ("cifra", "texto") else None)
                if not action and tk.get("tipo") == "actores":
                    visual = _plano_alterno_actores(tk, ordinal, p < action_piece)
                elif not action and base_esc:  # historia: mismo lugar, otro plano (sin repetir el evento ni rellenar
                    # con texto 3D: una cifra larga continúa en la última escena con personajes)
                    visual = dict(base_esc, fase="antes" if p < action_piece else "despues",
                                  camara=_plano_alterno(base_esc.get("camara") or {}, ordinal))
                    visual.pop("evento", None) if base_esc is not tk else None
                else:
                    visual = tk if action else _continuacion(tk, words, a0, a1, ordinal)
                if not action and "fondo" not in visual:
                    visual["fondo"] = _escenario(tk.get("tipo", "presenta"), fondo)
                # La acción original permanece en el segmento que contiene su palabra.
                # Los demás son planos distintos, sin el mismo golpe ni sonido.
                spec = _spec(visual, ln, i, k, 0, a0, a1, anchor if action else None,
                             words, s0, s1, emoji_fn, fondo, emph_times)
                if not action:
                    spec["seed"] += p + 1
                    var = {} if tk.get("tipo") in ("escena", "actores") else VARIANTES[(i + k + p + 1) % len(VARIANTES)]
                    if spec["tipo"] in ("cifra", "texto"):  # el texto 3D entero dentro del cuadro: sin acercar
                        var = dict(var, dist=max(1.05, float(var.get("dist", 1))))
                    spec["variante"] = var
                spec["_t0"], spec["_t1"] = a0, a1
                spec["_linea"], spec["_k"] = i, (k, 0 if action else ordinal)
                shots.append(spec)
    _diversificar(shots)
    # frames exactos (sin huecos)
    nf_total = int(round(total * fps))
    for j, sp in enumerate(shots):
        f0 = int(round(sp["_t0"] * fps)) if j else 0
        f1 = int(round(shots[j + 1]["_t0"] * fps)) if j + 1 < len(shots) else nf_total
        sp["frames"] = max(2, f1 - f0)
        sp["tm"] = round(sp["tm"] + sp["_t0"] - f0 / fps, 3)  # tiempos relativos al cuadro real de inicio
        for o in sp.get("objetos", []):
            if o.get("t") is not None:
                o["t"] = round(o["t"] + sp["_t0"] - f0 / fps, 3)
        sp["_t0"], sp["_fps"] = f0 / fps, fps
    # barridos entre frases + variedad de ángulos (el frame 1 ya entra en movimiento)
    if shots:
        shots[0]["entrada"] = "zoom"
    for j, sp in enumerate(shots):
        nueva = j and shots[j - 1]["_linea"] != sp["_linea"]
        sp["dir"] = 1 if sp["_linea"] % 2 == 0 else -1
        if j and sp.get("modo") == "historia" and sp.get("transicion") != "whip":
            # historias: casi sin cortes duros; fundido corto entre planos (más largo al cambiar de frase)
            sp["xfade"] = 8 if nueva else 6
            if sp.get("variante") is None:
                sp["variante"] = {}
            continue
        if j and sp.get("transicion") != "corte":  # sin cortes duros: fundido con acercamiento entre tomas
            sp["xfade"] = 14 if nueva else 10
        if nueva:
            sfx.append(("whoosh", max(0.0, sp["_t0"] - 0.2), -12))
        if sp.get("variante") is None and j:
            sp["variante"] = {} if sp.get("tipo") == "actores" else VARIANTES[(j + sp["_linea"]) % len(VARIANTES)]
        sp.setdefault("mov", MOVS[(j * 4 + len(shots)) % len(MOVS)])  # paso 4 (coprimo con 9): nunca seguidos iguales
    for sp in shots:
        sfx += _sfx_for(sp)
    sfx += _keyword_sfx(words, sfx)
    return shots, sfx, [sp["_t0"] for sp in shots]


SIMPLES = {"presenta": 2, "proceso": 1, "crece": 2, "orbita": 2, "vs": 1}  # máximo de veces por video
ALTERNAS = {1: ("reaccion", "rayos_x", "crece"), 2: ("orbita", "vs", "rayos_x", "reaccion")}  # mismos objetos, sin
# cambiar el sentido (nada de explotar ni chocar lo que no explota)


def _diversificar(shots: list[dict]) -> None:
    """Los guiones repiten presenta/proceso (objetos flotando y flechas): pasa el exceso a plantillas más vivas."""
    usos: dict[str, int] = {}
    prev = None
    for sp in shots:
        tipo, n = sp["tipo"], len(sp.get("objetos") or [])
        if tipo in SIMPLES and n and (tipo == prev or usos.get(tipo, 0) >= SIMPLES[tipo]):
            ops = [t for t in ALTERNAS[min(n, 2)] if t != prev and usos.get(t, 0) < SIMPLES.get(t, 3)]
            if ops:
                tipo = min(ops, key=lambda t: usos.get(t, 0))  # la menos usada hasta ahora
                sp["tipo"] = tipo
                if tipo == "crece" and n < 2:
                    sp["_ref"] = "modelo:persona"
        usos[tipo] = usos.get(tipo, 0) + 1
        prev = tipo


def _spec(tk, ln, i, k, p, a0, a1, anchor, words, s0, s1, emoji_fn, fondo, emph_times):
    tipo = tk.get("tipo", "presenta")
    if tipo not in TIPOS and tipo != "texto":
        tipo = "presenta"
    objs = []
    for j, o in enumerate(tk.get("objetos", [])[:4]):
        en = _obj(o)[1]
        png = objeto_ref(o, emoji_fn)
        if not png:
            continue
        t = _match(words, en, a0 - 0.6, s1 + 0.1) if en else None
        if t is None and j == 0 and anchor is not None and tk.get("en") and tipo in ("presenta", "cae", "cocina", "proceso", "lluvia"):
            t = anchor
        objs.append({"png": str(png), "t": None if t is None else round(t - a0, 3)})
    if not objs and tipo not in ("cifra", "texto", "planeta", "escena", "actores", "anatomia"):  # sin emoji disponible: palabra clave en 3D
        tipo = "texto"
        tk = {"texto": tk.get("texto") or _auto_toma(dict(ln, emoji=None))["texto"], "fondo": tk.get("fondo")}
    dur = a1 - a0
    if p == 0 and objs and tipo in ("presenta", "proceso", "compara", "orbita") and (objs[0]["t"] or 0) > 0.45:
        objs[0]["t"] = 0.3  # nunca una toma vacía: el primer objeto entra enseguida
    tm = (anchor - a0) if anchor is not None else dur * (0.45 if p == 0 else -0.4)
    if p == 0:
        tm = max(tm, 0.25)  # que se vea el antes de la acción
    if p == 0 and anchor is None and tipo in ("explota", "choque", "crece", "corta", "interior", "planeta",
                                              "rayos_x", "vs", "reaccion"):
        tm = min(max(0.55, dur * 0.5), dur - 0.4)
    spec = {k_: v for k_, v in tk.items() if k_ not in ("objetos", "en", "tipo")}
    spec.update({"tipo": tipo, "objetos": objs, "tm": round(tm, 3), "seed": i * 10 + k + p, "paleta": i})
    spec.setdefault("fondo", tk.get("fondo") or _escenario(tipo, fondo))
    if tipo == "corta":
        spec["_cuchillo"] = "modelo:cuchillo"
    if tipo == "crece" and len(objs) < 2:
        spec["_ref"] = "modelo:persona"
    if p > 0:  # continuación: el mismo momento desde otro ángulo
        spec["variante"] = {} if tipo == "escena" else VARIANTES[(i + k + p) % len(VARIANTES)]
        for o in objs:
            if o["t"] is None:
                o["t"] = -1.0  # ya están en escena
    if p > 0 and tipo in ("cifra", "texto"):  # continuación de una cifra: vuelve a golpear, no se queda quieta
        spec.update(tm=0.18, contar=False)
    spec["punch"] = [round(t - a0, 3) for t in emph_times if a0 + 0.1 <= t <= a1 - 0.1]
    if tipo == "actores":
        spec["_word_spans"] = [
            [round(max(0.0, float(w.start) - a0), 3),
             round(min(dur, float(getattr(w, "end", w.start + 0.22)) - a0), 3)]
            for w in words if a0 - 0.05 <= w.start < a1
        ]
    return spec


def _sfx_for(sp) -> list:
    t0, D, tm, tipo = sp["_t0"], sp["frames"] / float(sp.get("_fps", 30)), sp.get("tm", 0), sp["tipo"]
    if sp["_k"][1] > 0:
        return []  # el plano alternativo no repite los golpes
    ev = []
    objs = sp.get("objetos", [])

    def T(x):
        return t0 + x

    if tipo == "presenta":
        for i, o in enumerate(objs):
            ev.append(("pop", T(o["t"] if o["t"] is not None else 0.12 + 0.28 * i), -4))
    elif tipo == "cae":
        liquid = sp.get("recipiente", "olla") in ("olla", "bol", "vaso", "sarten")
        for i, o in enumerate(objs):
            tl = o["t"] if o["t"] is not None else 0.45 + 0.45 * i
            ev += [("whoosh", T(tl - 0.4), -12), ("splash" if liquid else "plop", T(tl), -3)]
    elif tipo == "corta":
        ev += [("whoosh", T(tm - 0.25), -10), ("chop", T(tm), -1)]
    elif tipo == "crece":
        ev += [("riser", T(tm - 0.1), -6), ("impact", T(tm + 0.85), -2)]
    elif tipo in ("explota", "choque") or (tipo == "planeta" and objs and sp.get("impacto", True)):
        if tm > 0.9:
            ev.append(("riser", T(tm - 1.0), -8))
        if tipo == "choque":
            ev.append(("whoosh", T(tm - 0.45), -5))
        ev.append(("boom", T(tm), 0))
    elif tipo == "proceso":
        n = len(objs)
        for i, o in enumerate(objs):
            ti = o["t"] if o["t"] is not None else 0.15 + i * (D - 0.5) / max(1, n)
            ev.append(("pop", T(ti), -4))
            if i:
                ev.append(("whoosh", T(ti - 0.4), -14))
    elif tipo == "interior":
        ev += [("whoosh", T(tm - 0.1), -7), ("sparkle", T(tm + 0.1), -5)]
        for i in range(max(0, len(objs) - 1)):
            ev.append(("pop", T(tm + 0.2 + 0.2 * i), -7))
    elif tipo in ("cifra", "texto"):
        if re.match(r"^[^\d]*\d", str(sp.get("texto", ""))) and sp.get("contar", True):
            x = 0.05
            while x < tm - 0.05:
                ev.append(("tick", T(x), -12))
                x += 0.09 + 0.12 * (x / max(0.3, tm)) ** 2
        ev.append(("impact", T(tm + 0.1), -2))
    elif tipo == "compara":
        for i, o in enumerate(objs):
            ti = o["t"] if o["t"] is not None else 0.2 + 0.5 * i
            ev += [("riser", T(ti - 0.15), -14), ("pop", T(ti + 0.75), -6)]
        ev.append(("ding", T(min(D - 0.2, max([o["t"] or 0 for o in objs] + [0.7]) + 0.8)), -6))
    elif tipo == "lluvia":
        for x in range(8):
            ev.append(("pop", T(max(0.05, tm - 0.2) + x * (D * 0.8 - tm) / 8), -9))
    elif tipo == "orbita":
        ev.append(("whoosh", T(0.15), -8))
    elif tipo == "escena":
        evento = sp.get("evento", "")
        if sp.get("fase") in ("antes", "despues"):
            return []
        if evento == "revienta":
            ev += [("riser", T(max(0.0, tm - 0.9)), -8), ("boom", T(tm), 0)]
        elif evento == "ola":
            ev += [("whoosh", T(tm - 0.2), -3), ("splash", T(tm + 0.3), -2)]
        elif evento == "gruñe":
            ev.append(("riser", T(max(0.0, tm - 0.3)), -10))
        elif evento in ("fuga", "pinta"):
            ev.append(("splash", T(tm), -12))
        for pj in sp.get("personajes", []):
            if isinstance(pj, dict) and pj.get("accion") in ("salta", "huye"):
                ev.append(("whoosh", T(tm), -10))
                break
    elif tipo == "cocina":
        times = [o["t"] if o["t"] is not None else 0.4 + 0.45 * i for i, o in enumerate(objs)]
        for x in times:
            ev.append(("plop", T(x), -4))
        if times:
            ev.append(("sizzle", T(min(times)), -4))
    elif tipo == "rayos_x":
        ev += [("scan", T(max(0.05, tm - 0.25)), -5), ("zap", T(tm + 0.12), -6)]
    elif tipo == "anatomia":
        foco = str(sp.get("foco") or "todo")
        ev += {"frio": [("splash", T(max(0.0, tm - 0.4)), -8), ("scan", T(tm), -6)],
               "nervio": [("zap", T(max(0.0, tm - 0.5)), -6), ("zap", T(tm + 0.15), -3)],
               "vasos": [("riser", T(max(0.0, tm - 0.6)), -9), ("boom", T(tm), -8)],
               "lengua": [("sizzle", T(tm), -9), ("sparkle", T(tm + 0.1), -7)],
               }.get(foco, [("scan", T(max(0.05, tm - 0.2)), -6)])
    elif tipo == "vs":
        ev += [("whoosh", T(max(0.0, tm - 0.35)), -6), ("slam", T(tm), -1), ("zap", T(tm + 0.08), -5)]
    elif tipo == "reaccion":
        ev += [("riser", T(max(0.0, tm - 0.55)), -7), ("zap", T(tm), -2), ("sparkle", T(tm + 0.18), -6)]
    elif tipo == "actores":
        evento = str(sp.get("evento") or "").lower()
        if evento == "chispas":
            ev += [("zap", T(tm), -2), ("sparkle", T(tm + 0.12), -6)]
        elif evento in ("explota", "humo"):
            ev += [("riser", T(max(0.0, tm - 0.65)), -8), ("boom", T(tm), -1)]
        elif evento == "congela":
            ev += [("scan", T(max(0.0, tm - 0.2)), -6), ("sparkle", T(tm + 0.1), -5)]
        elif evento in ("vapor", "cocina"):
            ev.append(("sizzle", T(max(0.05, tm - 0.1)), -6))
        elif evento == "escaneo":
            ev.append(("scan", T(max(0.05, tm - 0.15)), -5))
        elif evento in ("brilla", "idea"):
            ev += [("ding", T(tm), -5), ("sparkle", T(tm + 0.08), -6)]
        for ac in (sp.get("actores") or sp.get("personajes") or []):
            if not isinstance(ac, dict):
                continue
            if ac.get("de"):
                for step_t in (0.12, 0.42, 0.72, 1.02):
                    if step_t < D - 0.15:
                        ev.append(("plop", T(step_t), -15))
            a_en = ac.get("accion_en") or ac.get("accion")
            if a_en == "corta":
                ev.append(("chop", T(tm), -3))
            elif a_en in ("mezcla", "cocina"):
                ev.append(("bubble", T(tm), -6))
            elif a_en in ("salta", "retrocede", "lanza"):
                ev.append(("whoosh", T(tm), -8))
    return [(n, max(0.0, t), db) for n, t, db in ev]


def _keyword_sfx(words, existing) -> list:
    out = []
    for w in words:
        tok = _norm(w.text)
        for pat, name in KEY_SFX:
            if re.match(pat, tok):
                if not any(n == name and abs(t - w.start) < 0.6 for n, t, _ in existing + out):
                    out.append((name, float(w.start), -5 if name != "boom" else -1))
                break
    return out


# ------------------------------------------------------------------ render


def render_escenas3d(shots, total, out: Path, work: Path, fps=30, w=1080, h=1920, cfg=None, fuente=None,
                     logger=None) -> Path:
    cfg = cfg or {}
    say = logger.info if logger else print
    frames_dir = work / "escenas3d"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    if any(sp.get("tipo") == "actores" for sp in shots):
        from .rig_assets import ensure_human_rigs

        ensure_human_rigs(Path(__file__).resolve().parents[3])
    clean = [{k: v for k, v in sp.items() if not k.startswith("_") or k in ("_cuchillo", "_ref", "_word_spans")} for sp in shots]
    estilo_render = cfg.get("estilo_render") or next((s.get("estilo_render") for s in clean if s.get("estilo_render")), None)
    job = {"fps": fps, "w": w, "h": h, "percent": int(cfg.get("resolucion", 100)), "samples": int(cfg.get("muestras", 10)),
           "estilo_render": estilo_render, "out_dir": str(frames_dir), "shots": clean,
           "fuente": str(fuente) if fuente else None}
    job_f = work / "escenas3d_job.json"
    cmd = find_blender(cfg.get("blender"))
    if not cmd:
        raise RuntimeError("No encontré Blender (blender.org). Es necesario para el estilo escenas3d.")
    n_total = sum(sp["frames"] for sp in shots)
    say(f"Escenas 3D: {len(shots)} tomas, {n_total} cuadros en Blender…")

    def _run(solo=None):
        job_f.write_text(json.dumps(dict(job, solo=solo or []), ensure_ascii=False), encoding="utf-8")
        tail = deque(maxlen=60)
        hilos = int(cfg.get("hilos_blender", 0))  # 0 = todos los núcleos (antes limitado a 2)
        blender_cmd = (cmd[:2] + ["-t", str(hilos)] + cmd[2:]) if ("-b" in cmd and hilos > 0) else cmd
        p = subprocess.Popen(blender_cmd + [str(SHOTS_PY), "--", str(job_f)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
        th = threading.Thread(target=lambda: [tail.append(x) for x in p.stdout], daemon=True)
        th.start()
        t0, last = time.time(), 0
        while p.poll() is None:
            time.sleep(5)
            done = len(list(frames_dir.glob("shot_*/f_*.png")))
            if done - last >= 60:
                rate = (time.time() - t0) / max(1, done)
                say(f"  3D: {done}/{n_total} cuadros · faltan ~{rate * (n_total - done) / 60:.1f} min")
                last = done
        th.join(timeout=5)
        return "".join(tail)

    def _missing():
        return [i for i, sp in enumerate(shots)
                if len(list((frames_dir / f"shot_{i:03d}").glob("f_*.png"))) < sp["frames"]]

    log = _run()
    miss = _missing()
    if miss:
        say(f"  Reintento {len(miss)} toma(s) que faltaron…")
        log = _run(miss)
        miss = _missing()
    if len(miss) == len(shots):
        raise RuntimeError(f"Blender no produjo ninguna toma: {log[-1500:]}")
    # unir todos los cuadros en orden (una toma que falló repite el último cuadro bueno)
    seq = work / "escenas3d_seq"
    if seq.exists():
        shutil.rmtree(seq)
    seq.mkdir()
    n, last_good = 0, None
    for i, sp in enumerate(shots):
        files = sorted((frames_dir / f"shot_{i:03d}").glob("f_*.png"))
        for f in range(sp["frames"]):
            src = files[f] if f < len(files) else (files[-1] if files else last_good)
            if src is None:
                continue
            n += 1
            dst = seq / f"f_{n:05d}.png"
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        if files:
            last_good = files[-1]
    _fundidos(shots, seq)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-i", str(seq / "f_%05d.png"),
                    "-vf", f"scale={w}:{h}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
                    "-crf", "16", str(out)], check=True)
    return out


def _zoom(im, z: float):
    """Acercamiento centrado (recorta y reescala al mismo tamaño)."""
    if z <= 1.001:
        return im
    W, H = im.size
    w, h = int(W / z), int(H / z)
    x, y = (W - w) // 2, (H - h) // 2
    return im.crop((x, y, x + w, y + h)).resize((W, H))


def _fundidos(shots, seq: Path) -> None:
    """Fundido de N cuadros en cada cambio de plano marcado con "xfade" (sin cortes duros): el plano A se acerca
    mientras se desvanece y el B entra desde un poco más cerca y se abre (zoom continuo). No cambia la duración."""
    if not any(sp.get("xfade") for sp in shots):
        return
    from PIL import Image

    files = sorted(seq.glob("f_*.png"))
    starts, f0 = [], 0
    for sp in shots:
        starts.append(f0)
        f0 += sp["frames"]
    for j, sp in enumerate(shots):
        n = int(sp.get("xfade") or 0)
        F = starts[j]
        if not n or not j or F >= len(files):
            continue
        half = n // 2
        a_last, b_first = F - 1, F
        frames = {}
        for k in range(-half, n - half):
            idx = F + k
            if idx < 0 or idx >= len(files):
                continue
            a = files[min(a_last, idx)]
            b = files[max(b_first, idx)]
            alpha = (k + half + 0.5) / n
            ease = alpha * alpha * (3 - 2 * alpha)
            frames[idx] = Image.blend(_zoom(Image.open(a).convert("RGB"), 1 + 0.10 * ease),
                                      _zoom(Image.open(b).convert("RGB"), 1 + 0.10 * (1 - ease)), ease)
        for idx, im in frames.items():
            dst = files[idx]
            try:
                dst.unlink()  # es un enlace duro al cuadro original: escribir uno nuevo
            except OSError:
                pass
            im.save(dst)