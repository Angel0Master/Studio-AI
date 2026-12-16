# CLAUDE.md — Studio-AI (MastaMind)

Memoria completa: `C:\Users\angel\segundo-cerebro-sops\proyectos\studio-ai.md` (léela solo si este resumen no basta).
Reglas generales de ahorro: `C:\Users\angel\segundo-cerebro-sops\CLAUDE.md`.

## Resumen
Fábrica de videos verticales en inglés (Shorts/TikTok/Reels); aprobación por Telegram. 11 fases construidas.

## Mapa
- Comandos: `main.py` · Piloto automático: `piloto.py`
- Núcleo reutilizable: `studio_core/{voice,subtitles,montage,assets,viral_engine,llm,telegram_bot,publishing,metrics}`
- Formatos: `formats/{quiz,explainer,facts,kids_friendly,story,clips}`
- Config: `config/{marca,playbook,rotacion,universo,campañas}.yaml` · Guías: `docs/`

## Comandos
`python main.py bot` · `python main.py quiz --plantilla neon` · `python main.py video <formato> <tema>` · `python main.py ciclo [--diario]`

## Ahorro de tokens
- No leer: `venv/`, `output/`, `logs/`, `assets/` (binarios), `data/assets_log.csv` completo.
- **Nunca leer** `.env` ni `secrets/`.
- Reutiliza `studio_core` antes de escribir código nuevo.

## Al cerrar la sesión
Actualiza en `segundo-cerebro-sops\proyectos\studio-ai.md`: "Estado actual", "Decisiones" y 1 línea en "Bitácora". Añade entrada a `segundo-cerebro-sops\log.md`.
(En sesiones en la nube, donde no existe esa ruta, escribe el resumen de cierre al final de tu respuesta para copiarlo.)
