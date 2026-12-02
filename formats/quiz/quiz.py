"""Formato QUIZ: 3 preguntas de dificultad creciente, cuenta regresiva, revelación.

Estructura del video (playbook):
  gancho (frame 1, reto al ego) -> P1 fácil -> P2 media -> P3 difícil -> cierre con CTA
  que enlaza con la primera frase (loop): "...bet you can't" -> "Bet you can't get all three right".
"""
from __future__ import annotations

import itertools
import json
import random
import re
from datetime import datetime
from pathlib import Path

from studio_core.assets import ensure_sfx_pack, log_asset
from studio_core.assets.emoji import emoji_png
from studio_core.assets.stock import StockLibrary, credit_line
from studio_core.config import Project
from studio_core.montage import AudioMix, Sfx, compose, mix_audio
from studio_core.montage.motion import MotionScene, render_motion
from studio_core.pipeline import _ai_fallback
from studio_core.subtitles.ass import _esc, hex_to_ass
from studio_core.subtitles.brand_layers import _rows, add_brand_layers, add_headline, brand_builder
from studio_core.voice import change_tempo, insert_pauses, synthesize_lines

HERE = Path(__file__).resolve().parent
NUM = ["one", "two", "three", "four", "five"]
EMPH = re.compile(r"\*([^*]+)\*")

# Variantes de gancho (tipos distintos, sin inventar estadísticas).
HOOKS = [
    {"tipo": "reto_ego", "pantalla": "Bet you can't get all 3 right",
     "voz": "Bet you can't get all three right. Three seconds each. Go!"},
    {"tipo": "brecha_curiosidad", "pantalla": "Question 3 is the tricky one",
     "voz": "Question three is the tricky one. Bet you can't get all three right. Go!"},
    {"tipo": "numero_especifico", "pantalla": "3 questions. 3 seconds. Go!",
     "voz": "Three questions, three seconds each. Pause if you need to. Go!"},
]
OUTRO = ("So, how many did you get? *Comment your score*. "
         "And send this to the friend who thinks they know everything. Next time... bet you can't")


# ------------------------------------------------------------------ planificación
def load_bank() -> list[dict]:
    return json.loads((HERE / "banco.json").read_text(encoding="utf-8"))["preguntas"]


def pick_questions(project: Project, n: int = 3, categoria: str | None = None, seed: int | None = None) -> list[dict]:
    """Elige n preguntas no usadas, en dificultad creciente (fácil -> difícil)."""
    used_f = project.root / "data" / "quiz_used.json"
    used = set(json.loads(used_f.read_text(encoding="utf-8"))) if used_f.exists() else set()
    rnd = random.Random(seed)
    bank = [q for q in load_bank() if q["id"] not in used and (not categoria or q["categoria"] == categoria)]
    if len(bank) < n:  # banco agotado: se permite repetir lo más antiguo
        bank = [q for q in load_bank() if not categoria or q["categoria"] == categoria]
    rnd.shuffle(bank)
    picked = []
    for target in ([1, 2, 3] if n == 3 else list(range(1, n + 1))):
        cand = [q for q in bank if q not in picked and q["dificultad"] == min(target, 3)] or \
               [q for q in bank if q not in picked]
        picked.append(cand[0])
    return sorted(picked, key=lambda q: q["dificultad"])


def mark_used(project: Project, questions: list[dict]) -> None:
    used_f = project.root / "data" / "quiz_used.json"
    used = json.loads(used_f.read_text(encoding="utf-8")) if used_f.exists() else []
    used_f.write_text(json.dumps(sorted(set(used) | {q["id"] for q in questions}), indent=1), encoding="utf-8")


def build_quiz(questions: list[dict], hook_index: int = 0, vid_id: str | None = None) -> dict:
    hook = HOOKS[hook_index % len(HOOKS)]
    lines = [{"text": hook["voz"], "kind": "hook", "energia": 0.85, "pausa": 0.15}]
    for i, q in enumerate(questions):
        pre = "Last one, the tricky one. " if i == len(questions) - 1 and i > 0 else ""
        lines.append({"text": f"{pre}Question {NUM[i]}. {q['pregunta']}", "kind": "q", "qi": i, "energia": 0.55,
                      "pausa": 3.2})
        lines.append({"text": f"{q['revelacion']} {q['dato']}", "kind": "rev", "qi": i, "energia": 0.8,
                      "pausa": 0.35})
    lines.append({"text": OUTRO, "kind": "outro", "energia": 0.75, "pausa": 0.0})
    return {"id": vid_id or f"quiz_{datetime.now():%Y%m%d_%H%M%S}", "hook": hook, "lines": lines,
            "questions": questions}


# ------------------------------------------------------------------ dibujo ASS
def _rrect(w: int, h: int, r: int = 26) -> str:
    return (f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
            f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")


def _option_boxes(layout: str, W: int, H: int):
    if layout == "cuadricula":
        bw, bh = 470, 250
        xs, ys = [W // 2 - bw - 15, W // 2 + 15], [int(H * 0.40), int(H * 0.40) + bh + 30]
        return [(xs[j % 2], ys[j // 2], bw, bh) for j in range(4)]
    bw, bh = 880, 128
    y0 = int(H * 0.395)
    return [((W - bw) // 2, y0 + j * (bh + 26), bw, bh) for j in range(4)]


def _add_question_layers(builder, project: Project, tpl: dict, q: dict, qi: int, n: int,
                         t_q: float, t_rev: float, t_end: float, countdown: float) -> list[float]:
    """Badge, pregunta, opciones, cuenta regresiva y revelación. Devuelve tiempos de 'tick'."""
    W, H = builder.w, builder.h
    col = project.color
    ev = builder.events

    builder.add_text(f"QUESTION {qi + 1}/{n}", t_q, t_end, "Badge", 0.5, 0.145, layer=16)  # dentro de la zona segura (250 px)
    rows = _rows(q["pregunta"], 17)
    y_c = 0.245 - (len(rows) - 1) * 0.03
    for k, row in enumerate(rows):
        builder.add_text(row, t_q + k * 0.08, t_rev + 0.25, "Q", 0.5, y_c + k * 0.06,
                         fx="\\fscx40\\fscy40\\t(0,120,\\fscx108\\fscy108)\\t(120,200,\\fscx100\\fscy100)\\fad(0,200)",
                         layer=16)

    boxes = _option_boxes(tpl["disposicion"], W, H)
    colors = tpl.get("colores_opciones") or [tpl.get("color_opcion", "fondo_2")] * 4
    txt_col = hex_to_ass(col(tpl.get("color_texto_opcion", "texto")))
    let_col = hex_to_ass(col(tpl.get("color_letra", "acento")))
    good = hex_to_ass(col("positivo"))
    tilt = "\\frz1.5" if tpl.get("inclinado") else ""
    for j, (x, y, bw, bh) in enumerate(boxes):
        t_in = t_q + 0.45 + j * 0.13
        box_col = hex_to_ass(col(colors[j]))
        org = f"\\org({x + bw // 2},{y + bh // 2})"
        # Caja antes de la revelación (entra deslizándose)
        ev.append((12, t_in, t_rev, "Box",
                   f"{{\\an7\\move({x + 160},{y},{x},{y},0,180){org}{tilt}\\p1\\bord0\\shad0\\1c{box_col}\\fad(120,0)}}"
                   f"{_rrect(bw, bh)}{{\\p0}}"))
        is_ok = j == q["answer"]
        if is_ok:  # correcta: verde y rebota
            ev.append((12, t_rev, t_end, "Box",
                       f"{{\\an7\\pos({x},{y}){org}{tilt}\\p1\\bord0\\shad0\\1c{good}"
                       f"\\t(0,120,\\fscx104\\fscy110)\\t(120,240,\\fscx100\\fscy100)}}{_rrect(bw, bh)}{{\\p0}}"))
        else:      # incorrectas: se apagan
            ev.append((12, t_rev, t_end, "Box",
                       f"{{\\an7\\pos({x},{y}){org}{tilt}\\p1\\bord0\\shad0\\1c{box_col}\\1a&HB0&}}"
                       f"{_rrect(bw, bh)}{{\\p0}}"))
        letter = "ABCD"[j]
        label = _esc(q["opciones"][j].upper())
        if tpl["disposicion"] == "cuadricula":
            lx, ly, tx, ty, an = x + bw // 2, y + 62, x + bw // 2, y + bh // 2 + 30, 5
        else:
            lx, ly, tx, ty, an = x + 62, y + bh // 2, x + 130, y + bh // 2, 4
        for t0, t1, faded, color in ((t_in, t_rev, False, txt_col), (t_rev, t_end, not is_ok,
                                                                     hex_to_ass(col("fondo")) if is_ok else txt_col)):
            alpha = "\\alpha&H90&" if faded else ""
            move = f"\\move({lx + 160},{ly},{lx},{ly},0,180)" if t0 == t_in else f"\\pos({lx},{ly})"
            lc = hex_to_ass(col("fondo")) if (t0 == t_rev and is_ok) else let_col
            ev.append((13, t0, t1, "OptL", f"{{\\an5{move}{org}{tilt}\\1c{lc}{alpha}}}{letter}"))
            move = f"\\move({tx + 160},{ty},{tx},{ty},0,180)" if t0 == t_in else f"\\pos({tx},{ty})"
            ev.append((13, t0, t1, "Opt", f"{{\\an{an}{move}{org}{tilt}\\1c{color}{alpha}}}{label}"))

    # Cuenta regresiva entre el final de la pregunta y la revelación
    t_cd = t_rev - countdown
    ticks = []
    if tpl.get("cuenta_regresiva") == "barra":
        bw = 760
        ev.append((14, t_cd, t_rev, "Box",
                   f"{{\\an7\\pos({(W - bw) // 2},{int(H * 0.338)})\\p1\\bord0\\shad0\\1c{hex_to_ass(col('acento'))}"
                   f"\\t(0,{int(countdown * 1000)},\\fscx0)}}{_rrect(bw, 26, 13)}{{\\p0}}"))
    n_sec = int(round(countdown))
    bar = tpl.get("cuenta_regresiva") == "barra"
    y = 0.300 if bar else 0.345
    big, final = (75, 50) if bar else (160, 100)
    for k in range(n_sec):
        t0 = t_cd + k * countdown / n_sec
        ticks.append(t0)
        if bar:
            continue  # en modo barra, la barra que se vacía es la cuenta
        ev.append((17, t0, t0 + countdown / n_sec, "Count",
                   f"{{\\an5\\pos({W // 2},{int(H * y)})\\fscx{big}\\fscy{big}"
                   f"\\t(0,140,\\fscx{final}\\fscy{final})\\fad(0,120)}}{n_sec - k}"))
    return ticks


# ------------------------------------------------------------------ render
def render_quiz(project: Project, quiz: dict, plantilla: str = "classic", logger=None) -> dict:
    b = project.brand
    v, voz, aud = b["video"], b["voz"], b["audio"]
    tpl = project.template("quiz")[plantilla]
    vid_id = quiz["id"]
    work = project.output_dir / vid_id
    tmp = work / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    say = logger.info if logger else print

    def _rel(p):
        p = Path(p).resolve()
        return str(p.relative_to(project.root)) if p.is_relative_to(project.root) else str(p)

    def _log(path, tipo, fuente, licencia):
        log_asset(project.assets_log, _rel(path), tipo, fuente, licencia, usado_en=vid_id)

    def _log_stock(item, used_in):
        log_asset(project.assets_log, _rel(item.path), item.kind, item.source, item.license,
                  url=item.url, autor=item.author, usado_en=used_in)

    sfx = ensure_sfx_pack(project.sfx_dir, project.music_dir, log=_log)
    from studio_core.assets.music_lib import pick_music

    music, music_credit = pick_music(project, "quiz", _log, logger)

    # 1) Voz con pausas para la cuenta regresiva
    lines = quiz["lines"]
    say(f"Quiz {vid_id}: voz {voz['motor']} / {voz['narrador']}")
    clean = [EMPH.sub(r"\1", ln["text"]) for ln in lines]
    raw = synthesize_lines(clean, tmp / "voice_raw.wav", engine=voz["motor"], voice=voz["narrador"],
                           speed=float(voz.get("velocidad", 1.0)), gap=0.0, fallback=voz.get("respaldo"),
                           logger=logger,
                           opts={"cfg": voz.get("cfg", 0.35), "energias": [ln["energia"] for ln in lines],
                                 "ref_dir": project.root / "assets" / "voz"})
    if voz.get("motor") == "chatterbox":
        raw = change_tempo(raw, float(voz.get("tempo", 1.12)), tmp / "voice_fast.wav")
    nar = insert_pauses(raw, [ln["pausa"] for ln in lines], tmp / "voice.wav")
    total = nar.duration + float(b.get("cierre_loop", {}).get("destello_logo_seg", 0.3)) + 0.15
    countdown = float(tpl.get("segundos_cuenta", 3))

    # 2) Escenas: fondo real por pregunta (clip en la pregunta, otra toma en la cuenta, foto en la revelación)
    lib = StockLibrary(project.root / "assets" / "stock", project.root / "data" / "stock_used.json",
                       log_fn=_log_stock, logger=logger)
    emoji_dir = project.root / "assets" / "emoji"
    trans = itertools.cycle(tpl.get("transiciones", ["whip", "flash"]))
    dim = float(tpl.get("oscurecer_fondo", 0.35))
    scenes, credits, sfx_events, ticks = [], [], [], []
    span = dict(enumerate(nar.spans))
    ends = [nar.spans[i + 1][0] if i + 1 < len(lines) else total for i in range(len(lines))]
    last_good = None
    for i, ln in enumerate(lines):
        s, e = (0.0 if i == 0 else span[i][0]), ends[i]
        if ln["kind"] == "q":
            q = quiz["questions"][ln["qi"]]
            item = lib.get_any(q.get("broll", q["categoria"]), "video", used_in=vid_id) or last_good
            if item and item is not last_good:
                credits.append(credit_line(item))
            last_good = item or last_good
            t_cd = e - countdown
            for (a, z, tr) in ((s, t_cd, next(trans)), (t_cd, e, "zoom")):
                scenes.append(MotionScene(a, z, item.path if item else None, item.kind if item else None,
                                          transition=tr, dim=dim))
        elif ln["kind"] == "rev":
            q = quiz["questions"][ln["qi"]]
            topic = q.get("broll", q["categoria"])
            photo = lib.get(topic, "photo", used_in=vid_id) or _ai_fallback(project, topic, 500 + ln["qi"] * 10, _log)
            if photo:
                credits.append(credit_line(photo))
            item = photo or last_good
            sticker = emoji_png(q["emoji"], emoji_dir, _log) if q.get("emoji") else None
            mid = s + (e - s) * 0.5 if e - s > 3.6 else e
            scenes.append(MotionScene(s, mid, item.path if item else None, item.kind if item else None,
                                      str(sticker) if sticker else None, "center", "flash", sticker_y=0.205,
                                      sticker_at=0.25, sticker_size=260, dim=dim))
            if mid < e:  # segunda toma de la revelación: otro encuadre (nunca la misma imagen)
                alt = _ai_fallback(project, topic, 501 + ln["qi"] * 10, _log, variant=2) or last_good
                scenes.append(MotionScene(mid, e, alt.path if alt else None, alt.kind if alt else None,
                                          transition="whip", dim=dim))
            sfx_events.append(Sfx(sfx["ding"], s, aud["sfx_db"] + 2))
        else:  # gancho / cierre
            item = None
            if ln["kind"] == "outro":
                item = lib.get_any("celebration confetti", "video", used_in=vid_id) or \
                    _ai_fallback(project, "golden trophy with confetti celebration", 900, _log)
            if ln["kind"] == "hook":
                q0 = quiz["questions"][0]
                item = lib.get_any(q0.get("broll", q0["categoria"]), "video", used_in=vid_id)
                if item:
                    credits.append(credit_line(item))
                    last_good = item
            sticker = emoji_png("🏆" if ln["kind"] == "outro" else "🧠", emoji_dir, _log)
            scenes.append(MotionScene(s, e, item.path if item else None, item.kind if item else None,
                                      str(sticker) if sticker else None, "center",
                                      "cut" if i == 0 else next(trans), sticker_y=0.47, sticker_size=320,
                                      dim=dim * 0.6))
    for sc in scenes[1:]:
        if sc.transition == "whip":
            sfx_events.append(Sfx(sfx["whoosh"], max(0.0, sc.start - 0.12), aud["sfx_db"] - 6))

    say("Animando escenas del quiz…")
    video = render_motion(scenes, tmp / "video.mp4", total, b["colores"], v["ancho"], v["alto"], v["fps"], logger)
    from studio_core.pipeline import punch_in, rango_cortes

    video, cortes = punch_in(video, [sc.start for sc in scenes], total, rango_cortes(project), tmp / "video_cortes.mp4")

    # 3) Textos
    builder, cfg = brand_builder(project, tpl.get("subtitulos", "bold_pop"))
    _, hook_fam = project.font("gancho")
    _, sub_fam = project.font("subtitulos")
    builder.add_style("Q", hook_fam, 112, project.color("texto"), outline=7, shadow=4)
    builder.add_style("Box", "Arial", 20, "#FFFFFF", outline=0, shadow=0)
    builder.add_style("Opt", sub_fam, 64, project.color("texto"), outline=0, shadow=0)
    builder.add_style("OptL", hook_fam, 74, project.color("acento"), outline=0, shadow=0)
    builder.add_style("Count", hook_fam, 250, project.color("acento"), outline=10, shadow=5)

    narrated = [w for w in nar.words]  # subtítulos solo fuera de las preguntas (la pregunta ya está en pantalla)
    q_spans = [nar.spans[i] for i, ln in enumerate(lines) if ln["kind"] == "q"]
    sub_words = [w for w in narrated if not any(a - 0.01 <= w.start <= z for a, z in q_spans)]
    # quiz: las opciones ocupan el tercio medio; subtítulos debajo de ellas y dentro de la zona segura (250 px)
    cfg = dict(cfg, posicion_y=0.80)
    emph = set()
    for i, ln in enumerate(lines):
        targets = [re.sub(r"[^a-z0-9%]", "", t.lower()) for ph in EMPH.findall(ln["text"]) for t in ph.split()]
        a, z = nar.spans[i]
        for gi, w in enumerate(sub_words):
            if a - 0.01 <= w.start <= z and re.sub(r"[^a-z0-9%]", "", w.text.lower()) in targets:
                emph.add(gi)
    builder.add_karaoke(sub_words, "Sub", cfg, cfg["_activo"], emph, project.color("secundario"))

    n = len(quiz["questions"])
    for i, ln in enumerate(lines):
        if ln["kind"] == "q":
            qi = ln["qi"]
            t_rev = ends[i]
            t_end = ends[i + 1]
            ticks += _add_question_layers(builder, project, tpl, quiz["questions"][qi], qi, n,
                                          span[i][0], t_rev, t_end, countdown)
        if ln["kind"] == "outro":
            add_headline(builder, "Comment your score", span[i][0] + 0.1, total, 1)
    add_brand_layers(builder, project, total, quiz["hook"]["pantalla"], ends[0])
    sfx_events += [Sfx(sfx["tick"], t, aud["sfx_db"] + 1) for t in ticks]
    ass = builder.write(tmp / "subs.ass")

    # 4) Audio + render final
    audio = mix_audio(AudioMix(nar.wav, total, music, aud["musica_db"], aud["voz_db"], sfx_events), tmp / "mix.wav")
    say("Render final…")
    final = compose(video, audio, ass, project.fonts_dir, work / f"{vid_id}.mp4", total, v["fps"])
    mark_used(project, quiz["questions"])

    meta = {
        "id": vid_id, "formato": "quiz", "archivo": str(final), "duracion": round(total, 2),
        "plantilla": plantilla, "estilo": "quiz", "gancho_tipo": quiz["hook"]["tipo"], "gancho": quiz["hook"]["pantalla"],
        "disparador": "participacion", "cta": "comment_score + share",
        "voz": f"{nar.engine}:{nar.voice}", "musica": Path(music).name,
        "preguntas": [q["id"] for q in quiz["questions"]],
        "hook": quiz["hook"]["pantalla"], "cortes": [round(c, 3) for c in cortes],
        "gancho_reescrito": quiz.get("gancho_reescrito"),
        "creditos": sorted(set(credits)) + ([music_credit] if music_credit else []),
        "plataformas": platform_metadata(quiz, sorted(set(credits)) + ([music_credit] if music_credit else [])),
    }
    from studio_core.verificar import verificar

    # Cada pregunta y su revelación llevan la fuente del banco; "verificado": true en el banco cuando la revises
    afs = [{"frase": i + 1, "afirmacion": quiz["questions"][ln["qi"]]["pregunta"],
            "fuente": quiz["questions"][ln["qi"]].get("fuente", ""),
            "estado": "verificado" if quiz["questions"][ln["qi"]].get("verificado") else "pendiente"}
           for i, ln in enumerate(quiz["lines"]) if "qi" in ln]
    meta["afirmaciones"] = afs
    meta["verificacion"] = verificar(project, meta, {"hook": quiz["hook"], "lines": quiz["lines"],
                                                     "afirmaciones": afs}, "quiz")
    (work / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def platform_metadata(quiz: dict, credits: list[str]) -> dict:
    cats = sorted({q["categoria"] for q in quiz["questions"]})
    cat_tag = " & ".join(c.title() for c in cats)
    sources = "\n".join(f"• Q{i + 1}: {q['fuente']}" for i, q in enumerate(quiz["questions"]))
    tags = ["#quiz", "#trivia", "#shorts", "#generalknowledge", *[f"#{c}" for c in cats]]
    return {
        "youtube": {
            "titulo": f"{cat_tag} Quiz: Can You Get All 3 Right? 🧠",
            "descripcion": (f"3 questions, 3 seconds each. Comment your score!\n\nSources:\n{sources}\n\n"
                            "Footage/photos:\n" + "\n".join(credits) + "\nEmoji: Microsoft Fluent Emoji (MIT) / Google Noto.\n\n"
                            "Made with AI-assisted narration.\n" + " ".join(tags)),
            "contenido_sintetico": True,
        },
        "tiktok": {"caption": f"How many did you get? 👇 {' '.join(tags[:4])}"},
        "instagram": {"caption": ("Send this to the friend who thinks they know everything 😏\n"
                                  "Comment your score 👇\n\n" + " ".join(tags))},
        "comentario_fijado": "Be honest: 0/3, 1/3, 2/3 or 3/3? 👇",
        "hashtags": tags,
    }


# ------------------------------------------------------------------ motor de viralidad
def engine_view(quiz: dict) -> dict:
    """Traduce el quiz al formato genérico que puntúa el viral_engine."""
    n = len(quiz["questions"])
    words = sum(len(ln["text"].split()) for ln in quiz["lines"])
    dur = words / 2.6 + sum(ln.get("pausa", 0) for ln in quiz["lines"])
    # Cambios visuales: escenas + opciones que entran + números de la cuenta + revelaciones
    cambios = (2 + 4 * n) + 4 * n + 3 * n + n
    return {
        "formato": "quiz", "hooks": HOOKS, "hook": quiz["hook"],
        "lines": [{"text": ln["text"]} for ln in quiz["lines"]],
        "duracion_estimada": dur, "escenas": cambios,
        "fuentes": [q["fuente"] for q in quiz["questions"]],
        "disparadores": ["participacion", "prueba_social" if quiz["hook"]["tipo"] == "reto_ego" else "curiosidad"],
    }


def plan_quiz(project: Project, categoria: str | None = None, seed: int | None = None,
              vid_id: str | None = None, logger=None) -> tuple[dict, dict]:
    """Elige preguntas, prueba las 3 variantes de gancho con el viral_engine y se queda con la mejor.
    Si nada llega al mínimo y Claude está disponible, reescribe la narración."""
    from studio_core.viral_engine import improve, load_playbook, score_script, similar_to_history

    pb = load_playbook(project.root)
    hist_f = project.root / "data" / "guiones_hist.json"
    questions = None
    for attempt in range(5):  # evita sets de preguntas demasiado parecidos a los anteriores
        qs = pick_questions(project, 3, categoria, seed=None if seed is None else seed + attempt)
        rep_txt = " ".join(q["pregunta"] for q in qs)
        repetido, sim, pid = similar_to_history(rep_txt, hist_f)
        if not repetido:
            questions = qs
            break
        if logger:
            logger.info("Preguntas muy parecidas a %s (%.0f%%), elijo otras.", pid, sim)
    questions = questions or qs

    scored = []
    for hi in range(len(HOOKS)):
        qz = build_quiz(questions, hi, vid_id)
        scored.append((score_script(engine_view(qz), pb), hi, qz))
    best = max(s[0].total for s in scored)
    # Entre los mejores, rotar el tipo de gancho para no repetir siempre el mismo
    tops = [s for s in scored if s[0].total >= best - 0.01]
    rep, hi, quiz = tops[(seed or len(list((project.output_dir).glob("quiz_*")))) % len(tops)]
    if not rep.aprobado:
        view, rep, _ = improve(engine_view(quiz), project.root, logger=logger)
        new_lines = view.get("lines", [])
        if len(new_lines) == len(quiz["lines"]):
            for ln, nl in zip(quiz["lines"], new_lines):
                ln["text"] = nl["text"]
        if isinstance(view.get("hook"), dict) and view["hook"].get("pantalla") != quiz["hook"].get("pantalla"):
            # el frame 1 lleva el gancho original; el reescrito solo queda registrado
            quiz["gancho_reescrito"] = {"original": quiz["hook"], "reescrito": view["hook"], "usado": "original"}
    report = {"puntaje": rep.total, "aprobado": rep.aprobado, "partes": rep.partes, "problemas": rep.problemas,
              "variantes": [{"gancho": HOOKS[s[1]]["tipo"], "puntaje": s[0].total} for s in scored]}
    if logger:
        logger.info("Viral engine: %s", rep.resumen())
    return quiz, report
