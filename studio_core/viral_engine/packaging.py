"""Motor automático de Packaging Viral (v13): títulos de alto CTR, texto corto de portada
(2-4 palabras complementarias), descripciones SEO, comentarios fijados y variantes A/B
basado en el estudio empírico de 3,098 AI Shorts (mq-lTGn-ykM).
"""
from __future__ import annotations

import re

# Palabras de alto impacto para resaltar en la portada
POWER_WORDS = {
    "RADIOACTIVE", "LOCKS", "SHUT", "NEVER", "SECRET", "WRONG", "BRAIN", "FREEZE",
    "MINUTES", "MILLION", "WAR", "DEAD", "FIRE", "ICE", "VACUUM", "SHOCK", "TRAP",
    "EXPLODE", "POISON", "FAKE", "REAL", "FAST", "STOP", "WAIT", "WHY", "HOW",
}


def _clean_tags(tags: list[str]) -> list[str]:
    seen, out = set(), []
    for t in tags:
        s = re.sub(r"[^a-zA-Z0-9_]", "", str(t).lstrip("#")).lower()
        if s and s not in seen:
            seen.add(s)
            out.append(f"#{s}")
    if "shorts" not in seen:
        out.insert(0, "#shorts")
    return out


def cover_text_from_hook(hook: str, tema: str = "") -> str:
    """Extrae un titular ultra-corto (2-4 palabras, máx ~22 caracteres) para la portada 9:16.
    Regla de CTR: debe leerse en <0.4 s en la miniatura del celular sin tapar al sujeto."""
    raw = re.sub(r"[*\"'?!🤯🔥😱]+", "", (hook or tema or "")).strip()
    words = [w for w in raw.split() if w]
    if not words:
        return "WAIT FOR IT"
    # Quitar conectores flojos al inicio si hay más de 4 palabras
    if len(words) > 4 and words[0].lower() in ("the", "this", "that", "here", "why", "how"):
        # Conservar WHY/HOW si el texto total es corto, sino priorizar núcleo visual
        if words[0].lower() not in ("why", "how"):
            words = words[1:]
    chosen = words[:4]
    txt = " ".join(chosen).upper()
    if len(txt) > 24 and len(chosen) > 2:
        txt = " ".join(chosen[:3]).upper()
    return txt[:26]


def build_title_variants(gancho: str, tema: str, formato: str) -> list[dict]:
    """Genera 3 variantes de título optimizadas (≤65 chars visibles + emoción/curiosidad)."""
    base = re.sub(r"[*]+", "", (gancho or tema or "")).strip()
    base_clean = base.rstrip(".!?")
    t_clean = re.sub(r"[*]+", "", (tema or base_clean)).strip().rstrip(".!?")

    v1 = f"{base_clean}?! 🤯" if not base.endswith(("?", "!")) else f"{base} 🤯"
    if not base_clean.lower().startswith(("why ", "how ", "what ")):
        v2 = f"Why {t_clean[0].lower() + t_clean[1:] if len(t_clean) > 1 else t_clean}?!"
    else:
        v2 = f"The Hidden Reason {base_clean}"
    v3 = f"Nobody Notices This About {t_clean}" if len(t_clean) <= 32 else f"Wait Until You See This: {base_clean}"

    variants = [
        {"tipo": "shock_directo", "titulo": v1[:78]},
        {"tipo": "pregunta_buscable", "titulo": v2[:78]},
        {"tipo": "brecha_curiosidad", "titulo": v3[:78]},
    ]
    for v in variants:
        score = 8.0
        tl = v["titulo"]
        if 22 <= len(tl) <= 62:
            score += 1.0  # longitud ideal visible sin truncar en feed móvil
        if "?" in tl or "!" in tl:
            score += 0.5
        if any(w in tl.upper() for w in POWER_WORDS):
            score += 0.5
        v["puntaje"] = round(min(10.0, score), 1)
    variants.sort(key=lambda x: x["puntaje"], reverse=True)
    return variants


def build_packaging(script: dict, credits: list[str], tags: list[str], ig_cta: str, pregunta: str) -> dict:
    """Construye el paquete completo de publicación:
    - 3 variantes de título A/B + ganador con #shorts (+5% alcance empírico)
    - texto_portada (2-4 palabras para la miniatura automática)
    - descripción YouTube SEO + fuentes + créditos + declaración sintética
    - captions nativos de TikTok e Instagram + comentario fijado
    """
    htags = _clean_tags(tags)
    tema = script.get("tema") or script.get("title") or script["id"]
    gancho = (script.get("hook") or {}).get("pantalla") or tema
    formato = script.get("formato", "facts")

    variants = build_title_variants(gancho, tema, formato)
    best_title = variants[0]["titulo"]
    title_tags = " ".join(htags[:2])  # incluye #shorts + 1 tag de nicho (+5% en estudio 3,098 Shorts)
    yt_title = f"{best_title} {title_tags}"[:100]

    fuentes = "\n".join(f"• {f}" for f in script.get("fuentes", []))
    desc = (
        f"{gancho}\n{tema}.\n\n"
        + (f"Sources:\n{fuentes}\n\n" if fuentes else "")
        + ("Footage/photos:\n" + "\n".join(credits) + "\n" if credits else "")
        + "3D animation made in Blender. Made with AI-assisted narration.\n"
        + " ".join(htags)
    )

    cover_txt = (script.get("portada_texto") or cover_text_from_hook(gancho, tema)).upper()
    return {
        "youtube": {"titulo": yt_title, "descripcion": desc, "contenido_sintetico": True},
        "tiktok": {"caption": f"{gancho} {pregunta} {' '.join(htags[:4])}"[:150]},
        "instagram": {"caption": f"{gancho}\n\n{ig_cta}\n{pregunta}\n\n{' '.join(htags)}"},
        "comentario_fijado": pregunta,
        "hashtags": htags,
        "texto_portada": cover_txt,
        "titulos_ab": variants,
    }
