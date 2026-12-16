"""Escritor de guiones con `claude -p` (Claude Pro, sin API de pago).

Le pasa a Claude, en archivos: el playbook, la marca, un guion de ejemplo del formato (esquema),
el universo (story), y los temas ya usados (para no repetir). Pide VARIOS guiones por llamada.
"""
from __future__ import annotations

import json
import re
import tempfile
from datetime import date
from pathlib import Path

from . import claude_cli

PROMPT = """You are the head writer of "{brand}", an English-language YouTube Shorts / TikTok / Reels channel.
Write {n} NEW scripts for the format "{fmt}". Return ONLY a JSON array with {n} objects that follow EXACTLY the
same schema as the example script file (same keys; ids must be unique and start with "{fmt}_{today}_").

Rules (also read the playbook file):
- Topics to rotate: {topics}. Do NOT repeat any topic or question from the "already used" file.
- 3 hook variants of DIFFERENT types in "hooks"; pick the best as "hook". On-screen hook max 10 words, no intros.
- Open loop early (a question), re-hooks every 5-8 seconds ("but here's the crazy part", "wait for it"...),
  escalation (best at the end), zero filler, and a last line that connects back to the first line (loop).
- Mark 3-6 key words per script with *asterisks* for on-screen emphasis.
- NEVER invent data. Every number/fact must be real and verifiable; put direct source URLs in "fuentes" and
  "afirmaciones" entries with 1-based "frase", "fuente", "estado": "verificado" for each number/claim.
  If unsure, omit the claim rather than marking it verified. Money topics: education only, no promises.
- Stock search terms ("broll") must be short, concrete and filmable (e.g. "coins money", "octopus underwater").
- Viral pacing: ~3 words per second, one NEW visual per sentence (each line gets its own concrete "broll"),
  value within the first 7 seconds, never say the same phrase twice in a row (e.g. "number five" twice).
- Prefer topics with a strong mental image: "what happens if...", "why does...", impossible scales, the human
  body, space, survival, everyday things nobody explains.
- Duration 25-55 seconds of narration ({max_s} s max). {extra}
"""

EXTRA = {
    "kids_friendly": "Kids-friendly fable with a clear moral, gentle tone, NO ego challenges, NO pressure, NO urgency, "
                     "soft CTA only (e.g. 'share this with someone you love'). Use 'imagen_ia' prompts per line (animal "
                     "characters must say '<animal> animal, not a human'), "
                     "consistent character descriptions, and a fixed 'semilla'.",
    "story": "Next episodes of the series in the universe file. Keep characters consistent, continue from the episodes "
             "log, end with a cliffhanger. Only say 'follow for part X' if 'tiene_parte_siguiente' is true. In each "
             "'imagen_ia' show ONE character (two only in wide shots) so the AI keeps faces consistent. Image prompts "
             "must be CONCRETE and drawable (objects, places, light, camera angle); never abstract words like "
             "'mysterious shape' or 'eerie presence'. Use "
             "{mia}/{bolt}/{theo}/{tejado} placeholders in 'imagen_ia'. Up to 90 seconds.",
    "explainer": "Use 'anim' blocks (counter, bars, growth, compare, stat) for numbers. Include 1-2 verifiable facts "
                 "with sources. Leave 'afiliado' empty.",
    "facts": "Top 5 / did you know / size comparisons. Best fact last. Each fact with a source.",
    "what_if": "WHAT IF hypotheticals ('What if the Moon disappeared?', 'What if you fell into Jupiter?'). Answer with "
               "REAL physics/biology step by step, escalate to the most extreme consequence at the end. Every number "
               "sourced; speculative parts phrased with 'could'/'scientists think'.",
    "how_it_works": "HOW IT WORKS: explain how one everyday thing works inside (microwave, fridge, heart, airplane "
                    "wing, Wi-Fi...). One step per line, cause -> effect, a surprising detail as re-hook, sources.",
    "recetas": "RECIPES: one fast, real, tested recipe (2-6 ingredients, under 15 min). Hook with the result or the "
               "ingredient count; one step per line with exact quantities and times; last line = save/share. "
               "No health claims. Cite a real recipe and its timing; count butter/oil and toppings as ingredients "
               "unless clearly optional. Never promise a fixed total time if cooking multiple batches.",
}

ESCENAS3D_EXTRA = (" VISUAL STYLE = CINEMATIC 3D CHARACTERS & SHOTS (set \"estilo\": \"escenas3d\" and a script-level "
                   "\"fondo\"). Do NOT just float isolated 3D objects on generic backgrounds: stage ~75% of shots as "
                   "\"tipo\": \"actores\" with 2 expressive rigged 3D humans (e.g. leo + maya, chef + sam, prof + leo) "
                   "who WALK in (\"de\": [-2.2, 0.3]), TALK with lip-sync (\"habla\": true), REACT with facial expressions "
                   "(shock, panico, duda, esceptico, feliz, rie), HOLD real 3D props (\"objeto_mano\"), and interact "
                   "across custom sets (cocina_isla, laboratorio, sala, calle_cafe, plaza_historica) with real cinema "
                   "camera cuts (dos, ots_0, ots_1, primer_0, primer_1, seguimiento, detalle), mixing in macro cutaways "
                   "like rayos_x, interior, corta or cocina ONLY to zoom inside the physical mechanism! Give EVERY line "
                   "\"tomas\": 1-3 shots (one shot per ~1.5-2.5 s of speech, never the same camera angle twice in a row). "
                   "VARIETY IS MANDATORY: never the same \"tipo\" twice in a row, at most 2 \"presenta\" and 1 "
                   "\"proceso\" (arrows look cheap) per video, never the same set of objects in two consecutive shots, "
                   "and use at least 5 different tipos. Even for space/abstract topics keep the actores (e.g. prof + kid "
                   "in the laboratorio holding a planet model) and cut to planeta/orbita/rayos_x only for the mechanism. "
                   "SHOW EXACTLY WHAT IS SAID: if the line names a body part (nerve, vein, tongue, brain, joint...) cut "
                   "to tipo anatomia with the matching \"foco\", and make the actors ACT the words (accion bebe when "
                   "drinking, dolor when it hurts, expresion lengua for the tongue trick, tiembla when cold, piensa when "
                   "wondering); never give two consecutive actor shots the same accion. "
                   "Each shot uses \"tipo\" in {tipos} and 3D models from {modelos} (NEVER emojis). \"en\" = exact word "
                   "of THIS line when the main action/reaction/event happens. Shot types: {desc}. Add \"hooks\": 3 "
                   "variants of different types and end with 2 CTAs (save + share or comment). Frame 1 must open in full "
                   "action with characters/subject clearly visible. Do NOT use broll, card, anim, doodle or web.")


DOODLE_EXTRA = (" VISUAL STYLE = DOODLE / WHITEBOARD: set \"estilo\": \"doodle\" and give EVERY line a \"doodle\" "
                "list of 1-2 drawings (2 for lines longer than ~2.5 s), each {{\"figura\": pose or omit, \"iconos\": "
                "[0-2 icon names], \"texto\": 1-3 handwritten words}}. Poses: {poses}. Icon names MUST be exact names "
                "from the icons list file (simple concrete objects work best). Do not use broll/emoji/card in this style.")
AUTO_EXTRA = (" CHOOSE THE VISUAL STYLE PER SCRIPT based on its topic and set \"estilo\": "
              "\"neon\" for the human body, space, science, energy, anything 'inside' something; "
              "\"doodle\" for why/how explanations, habits, psychology, history stories, everyday life; "
              "\"graficas\" for money, numbers and comparisons (use 'anim' blocks; broll for other lines); "
              "\"stock\" for places, nature, top-5 lists of real things (use broll on every line); \"iso\" with the "
              "CINEMATIC 3D ANIMAL rules for animal facts when the species has a 3D model; "
              "\"cartoon\" for everyday 'why' questions, what-if stories and life situations told with the channel "
              "mascot Masta (see CARTOON rules); \"iso\" for home, measurements, safety and how-things-work topics "
              "shown in one room (see ISO rules); \"dashboard\" for money, salaries, investing, statistics; "
              "\"espacio\" for planets, stars, the universe; \"mapa\" for history, countries, geography, trade routes; "
              "\"noche\" for cars, roads, travel, speed, retro/80s topics; \"lapiz\" for psychology, body quirks and "
              "simple 'why do we...' questions (see WEB rules); \"escenas3d\" for anything that can be ACTED OUT with "
              "objects (what-ifs, how things work, cause and effect, size, food) — prefer it over \"stock\" (see 3D "
              "SHOTS rules). "
              "Mix styles across the batch. Performance weights from real results (higher = performed better, "
              "use it more often when the topic allows): {pesos}.")
CARTOON_EXTRA = (" CARTOON rules (estilo \"cartoon\"): every line has \"escena\": one of kitchen, bathroom, bedroom, "
                 "living_room, park, city, cave, space, classroom, lab, office; \"momento\": dia/noche; and "
                 "\"objetos\": up to 4 emojis placed on tables/shelves (e.g. [\"🧅\", \"🔪\"]). Reuse the same scene "
                 "while the story stays there. "
                 "\"mascota\" = {{\"expresion\": one of neutral/happy/surprised/thinking/worried/smug/scared/crying, "
                 "\"pose\": one of idle/point/wave/shrug/think/hands_up/explain, \"lado\": left/right/center, "
                 "optional \"objeto\": one emoji the mascot holds}} or a LIST of up to 3 such characters "
                 "(friends use \"paleta\": rojo/verde/azul/morado) with \"habla\": index of who talks, "
                 "optional \"palabra\": 1-2 word giant keyword, optional \"lupa\": {{\"emoji\": one emoji}} "
                 "to zoom on a detail. Make characters DO what the narration says with \"accion\": cortar (chops "
                 "something on a little table; \"corta\": emoji, default onion), llorar (cartoon tears), pensar "
                 "(thought bubble; \"burbuja\": emoji), saltar (jumps happily), temblar (shakes, scared), dormir "
                 "(Zzz). A character can arrive mid-line with \"entrada\": \"walk\" and \"aparece\": seconds. "
                 "Change expression/pose/action every line to keep it alive.")
CINE3D_EXTRA = (" CINEMATIC 3D ANIMAL rules (estilo \"iso\" with an outdoor scene; best for animal facts): script-level "
                "\"mundo\": [{{\"tipo\": \"escenario\", \"estilo\": nieve|bosque|pradera|atardecer|noche}}, {{\"tipo\": "
                "\"animal\", \"especie\": zorro|lobo|husky|perro|vaca|caballo|venado|ciervo|alpaca|toro|burro, \"nombre\": "
                "\"a\", \"x\": -6, \"y\": -4, \"tam\": 3}}] (the action happens near 0,0; keep x,y within -8..8). Every line has "
                "\"iso\": {{\"camara\": {{\"ver\": \"a\", \"plano\": general|medio|primer|contrapicado|picado|detalle}} "
                "(change the shot EVERY line, start with general or primer), \"animal\": [{{\"nombre\": \"a\", \"ir_a\": "
                "[x, y], \"correr\": true/false, \"accion\": idle|caminar|correr|saltar|comer|atacar|sorpresa|asustarse|mirar|"
                "olfatear|escuchar|echarse}}], optional \"etiquetas\" (en: \"a\"), optional \"flash\": true for a big "
                "moment}}. The animal must ACT out every line (never just stand still two lines in a row).")

ISO_EXTRA = (" ISO rules (estilo \"iso\", an isometric diorama like a cel-shaded 3D explainer): add a script-level "
             "\"mundo\" list with ONE scene: {{\"tipo\": \"cuarto\", \"ancho\": 14, \"fondo\": 14, \"alto\": 7}} plus "
             "objects with x,y in 0-14 (walls are at x=0 and y=0; keep the area you want to show visible, nothing in "
             "front of it): \"caja\" (x,y,w,d,h,color,\"madera\": true,\"abierta\": true,\"alfombra\": color), "
             "\"refri\", \"lavadora\", \"mesa\", \"sofa\", \"cama\", \"librero\", \"tv\", \"tina\", \"estufa\", "
             "\"escalera\", \"lampara\" (z), wall items \"puerta\"/\"ventana\" (\"pared\": fondo|izquierda, "
             "\"noche\": true), \"sprite\" (emoji, tam), \"animal\" (a real low-poly 3D animal: "
             "\"especie\": gato|perro|conejo, \"nombre\", start \"x\",\"y\"; prefer it over animal emojis and make it ACT "
             "what the line says via the line's iso \"animal\": [{{\"nombre\", \"ir_a\": [x,y] or [x,y,z] to jump onto "
             "furniture (sofa top z 1.15, bed 1.05), \"accion\": saltar|sentarse|dormir}}]; the camera follows it when "
             "\"ver\" is its name). Give objects a "
             "\"nombre\". Every line has \"iso\": {{\"camara\": {{\"ver\": name or [x,y,z], \"zoom\": 0.4 wide - 1.4 close}}, "
             "optional \"etiquetas\": [{{\"texto\": \"85 °F\", \"sub\": \"29 °C\", \"en\": name or [x,y,z], \"alto\": 1}}], "
             "optional \"regla\": {{\"de\": [x,y,z], \"a\": [x,y,z]}}, optional \"mover\": [{{\"emoji\", \"de\", \"a\", "
             "\"tam\"}}], optional \"efectos\": [{{\"tipo\": calor|frio|chispas, \"en\": point}}], optional "
             "\"circulo\": {{\"en\": point}} (red hand-drawn circle), optional \"dividir\": before/after split "
             "{{\"izq\": {{\"mundo\": \"alt\"|\"base\", \"ver\", \"zoom\"}}, \"der\": {{...}}, \"textos\": "
             "[\"❌ ...\", \"✅ ...\"]}} using a script-level \"mundo_alt\" (the wrong version of the scene)}}. "
             "Start wide, glide close to each detail, end wide. Best for measurements, home, safety, "
             "how-things-work topics.")
WEB_EXTRA = (" WEB rules (estilos dashboard, espacio, mapa, noche, lapiz: animated scenes; every line has a \"web\" "
             "object; fields that don't change can be omitted, a new \"titulo\" starts a new topic/card). "
             "dashboard: titulo, chip, kpi {{label, valor (number), prefijo, sufijo, decimales, cambio \"+12%\"}}, "
             "serie [numbers for a line chart], serie_sufijo, serie_x [\"2000\",\"2024\"], barras [{{label, valor, "
             "prefijo, sufijo, max}}], resaltar kpi|serie|barras. "
             "espacio: titulo, sub, planeta {{nombre, color hex, color2 hex, bandas bool, anillos bool, lunas n, tam 0.3-1}}, "
             "comparar [{{nombre, color, color2, radio (relative, Earth=1)}}], cifra {{valor, prefijo, sufijo, label}}. "
             "mapa: titulo, ver \"Country name in English\" or {{lon, lat, zoom 1-8}}, pintar [country names], "
             "ruta [[lon, lat], ...], pines [{{lon, lat, texto}}] (the camera frames them automatically). "
             "noche: titulo, letrero {{texto, sub}} (highway sign), cifra {{valor, sufijo, label}} (speedometer), "
             "velocidad 0.5-3, paleta noche|amanecer. "
             "lapiz: titulo, iconos [Tabler icon names from the icon list, or {{nombre, label}}] (max 3), "
             "numero {{valor, prefijo, sufijo, label}}, nota (short handwritten note). "
             "Every number shown must be a real, sourced number.")

NEON_EXTRA = (" VISUAL STYLE = NEON: same as doodle but set \"estilo\": \"neon\" (glowing lines on a starry dark "
              "background, like anatomy/space explainers). The FIRST icon of a drawing can be a dict "
              "{{\"n\": name, \"color\": \"#RRGGBB\"}} to glow in color (heart red, lungs blue, sun yellow). Add "
              "\"flujo\": true when something travels between the two icons (blood, energy, money, signals).")


def write_scripts(root: Path, fmt: str, n: int, example: Path, topics: list[str], used: list[str],
                  universe: Path | None = None, episodes: Path | None = None, logger=None,
                  estilo: str | None = None) -> list[dict]:
    root = Path(root)
    (root / "data").mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix="_used.json", delete=False, encoding="utf-8",
                                     dir=root / "data") as f:  # dentro del proyecto: claude -p puede leerlo
        json.dump(used[-300:], f, ensure_ascii=False)
        used_f = f.name
    files = [root / "config" / "playbook.yaml", root / "config" / "marca.yaml", example, Path(used_f)]
    if universe:
        files.append(universe)
    if episodes and Path(episodes).exists():
        files.append(episodes)
    extra = EXTRA.get(fmt, "")
    if fmt in ("what_if", "how_it_works", "recetas") or estilo == "escenas3d":
        from ..montage.escenas3d.run import MODELOS, TIPOS

        extra += ESCENAS3D_EXTRA.format(tipos="|".join(TIPOS), modelos=", ".join(MODELOS), desc="; ".join(f"{k} = {v}" for k, v in TIPOS.items()))
    if estilo == "doodle":
        from ..montage.doodle import POSES, icon_names

        icons_f = root / "data" / "doodle_icons.txt"
        icons_f.write_text("\n".join(icon_names()), encoding="utf-8")
        files.append(icons_f)
        extra += DOODLE_EXTRA.format(poses=", ".join(list(POSES) + ["sleep"]))
    if estilo == "auto":
        from ..config import load_yaml
        from ..montage.doodle import POSES, icon_names

        icons_f = root / "data" / "doodle_icons.txt"
        icons_f.write_text("\n".join(icon_names()), encoding="utf-8")
        files.append(icons_f)
        pesos = load_yaml(root / "config" / "rotacion.yaml").get("pesos_estilo", {})
        extra += AUTO_EXTRA.format(pesos=", ".join(f"{k}={v}" for k, v in pesos.items()) or "all equal")
        extra += DOODLE_EXTRA.format(poses=", ".join(list(POSES) + ["sleep"])).replace(
            "VISUAL STYLE = DOODLE / WHITEBOARD: set \"estilo\": \"doodle\" and", "For doodle or neon scripts,")
        extra += NEON_EXTRA.format() + CARTOON_EXTRA.format() + ISO_EXTRA.format() + CINE3D_EXTRA.format() + WEB_EXTRA.format()
        from ..montage.escenas3d.run import MODELOS, TIPOS

        extra += ESCENAS3D_EXTRA.format(tipos="|".join(TIPOS), modelos=", ".join(MODELOS), desc="; ".join(f"{k} = {v}" for k, v in TIPOS.items())
                                        ).replace("VISUAL STYLE = 3D SHOTS (set", "3D SHOTS rules (for")
    if estilo in ("dashboard", "espacio", "mapa", "noche", "lapiz"):
        if estilo == "lapiz":
            from ..montage.doodle import icon_names

            icons_f = root / "data" / "doodle_icons.txt"
            icons_f.write_text("\n".join(icon_names()), encoding="utf-8")
            files.append(icons_f)
        extra += f" VISUAL STYLE: set \"estilo\": \"{estilo}\"." + WEB_EXTRA.format()
    if estilo == "cartoon":
        extra += CARTOON_EXTRA.format().replace("CARTOON rules (estilo", "VISUAL STYLE = CARTOON: set \"estilo\": \"cartoon\". Rules (")
    if estilo == "neon":
        from ..montage.doodle import POSES, icon_names

        icons_f = root / "data" / "doodle_icons.txt"
        icons_f.write_text("\n".join(icon_names()), encoding="utf-8")
        files.append(icons_f)
        extra += DOODLE_EXTRA.format(poses=", ".join(list(POSES) + ["sleep"])) + NEON_EXTRA.format()
    prompt = PROMPT.format(brand="MastaMind", n=n, fmt=fmt, today=date.today().strftime("%Y%m%d"),
                           topics=", ".join(topics), max_s=90 if fmt == "story" else 55, extra=extra)
    try:
        data = claude_cli.ask_json(prompt, input_files=files, logger=logger, cwd=root)
    finally:
        Path(used_f).unlink(missing_ok=True)
    if isinstance(data, dict):
        data = [data]
    out = []
    for i, sc in enumerate(data):
        if not isinstance(sc, dict) or "lines" not in sc:
            continue
        sc["id"] = re.sub(r"[^a-z0-9_]+", "_", str(sc.get("id") or f"{fmt}_{date.today():%Y%m%d}_{i}").lower())
        out.append(sc)
    return out


def write_quiz_questions(root: Path, n: int, bank: Path, logger=None) -> list[dict]:
    """Rellena el banco de preguntas del quiz cuando quedan pocas sin usar."""
    prompt = (f"Write {n} NEW multiple-choice trivia questions in English, in the exact same JSON schema as the "
              "'preguntas' items of the bank file. Mix difficulties 1-3 and categories. Do not repeat any existing "
              "question. Every answer must be a verifiable fact with a real source in 'fuente'. 'revelacion' marks the "
              "answer with *asterisks*. Return ONLY a JSON array.")
    data = claude_cli.ask_json(prompt, input_files=[bank], logger=logger, cwd=root)
    return [q for q in (data if isinstance(data, list) else []) if {"pregunta", "opciones", "answer"} <= set(q)]
