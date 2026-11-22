# ai_studio_en — MastaMind

Fábrica automática de videos verticales en inglés para YouTube Shorts, TikTok e Instagram Reels.
Todo es gratis o de código abierto, más tu plan Claude Pro. Tú solo apruebas desde Telegram.

**Estado:** las 11 fases están construidas: marca, quiz, motor de viralidad, bot, publicación, explainer,
facts, kids_friendly, story, clips, piloto automático y APIs de TikTok/Instagram.

## Instalación (Windows)

1. Descarga **`instalar_windows.ps1`** → clic derecho → **Ejecutar con PowerShell**.
   Instala Python 3.12, Git, FFmpeg, eSpeak, Claude Code y todas las librerías, y descarga el proyecto en
   `C:\Users\TuUsuario\Studio-AI`. Al final abre el `.env` para tus claves.
2. Abre PowerShell, escribe `claude` y **inicia sesión con tu cuenta de Claude Pro** (una vez).
3. Sigue las guías de `docs/` en este orden:
   1. [`docs/telegram_bot.md`](docs/telegram_bot.md): crear el bot y obtener tu chat_id
   2. [`docs/youtube_api.md`](docs/youtube_api.md): `client_secret.json` y auditoría de la API
   3. [`docs/piloto_automatico.md`](docs/piloto_automatico.md): programar tareas y evitar la suspensión
   4. [`docs/tiktok_api.md`](docs/tiktok_api.md) y [`docs/instagram_api.md`](docs/instagram_api.md): cuando quieras automatizarlos
   5. [`docs/clipping_whop.md`](docs/clipping_whop.md): campañas de clipping

### Mac

```bash
brew install python@3.12 ffmpeg espeak-ng git cairo pango pkg-config
git clone -b claude/cool-planck-iv7i98 https://github.com/Angel0Master/Studio-AI.git && cd Studio-AI
python3.12 -m venv venv && ./venv/bin/pip install -r requirements.txt && cp .env.example .env
curl -fsSL https://claude.ai/install.sh | bash
```

### Claves (`.env`, nunca se sube a GitHub)

```
PIXABAY_API_KEY=      # stock de video y fotos (pixabay.com/api/docs)
PEXELS_API_KEY=       # opcional
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```
`client_secret.json` y los tokens van en `secrets/`, que también está fuera de Git.

## Uso diario

| Qué | Doble clic (Windows) | Comando |
|---|---|---|
| Bot de Telegram (aprobar y publicar) | `iniciar_bot.bat` | `python main.py bot` |
| Conectar YouTube (una vez) | `conectar_youtube.bat` | `python main.py youtube-login` |
| Programar el piloto automático (una vez) | `programar_windows.ps1` | — |
| Probar un quiz | `probar_quiz.bat` | `python main.py quiz --plantilla neon` |
| Video de un formato | — | `python main.py video facts animal_superpowers` |
| Clips de campañas | — | `python main.py clips <enlace>` |
| Ciclo semanal / diario a mano | — | `python main.py ciclo` · `python main.py ciclo --diario` |

En Telegram: botones ✅ ❌ 🔁 ✏️ en cada video, **súbelos**, `/pendientes`, `/reporte`, `/pausa`, `/reanudar`,
`/nuevo <formato> <tema>`, `/numeros`.

## Formatos

| Formato | Qué hace | Visual |
|---|---|---|
| **quiz** | 3 preguntas (fácil a difícil), cuenta regresiva y revelación. Banco en `formats/quiz/banco.json` | 3 plantillas: classic, neon, bold |
| **explainer** | dinero, ciencia, historia, "how X works" | animaciones Manim (contador, barras, curva, comparación, dato) + stock |
| **facts** | top 5, did you know, comparaciones | stock real + titulares cinéticos |
| **kids_friendly** | fábulas con moraleja (público general, no "Made for Kids") | ilustraciones IA (Pollinations) |
| **story** | serie original *Mia & Bolt* (`config/universo.yaml`), voces por personaje | ilustraciones IA con personajes fijos |
| **clips** | solo campañas autorizadas (`config/campañas.yaml`) | vertical siguiendo la cara + subtítulos |

## Motor de viralidad

`config/playbook.yaml` define las reglas: gancho, retención, loop, interacción, ritmo visual y límites.
Cada guion se puntúa del 1 al 10 antes de renderizar; si saca menos de 8, `claude -p` lo reescribe.
Los guiones demasiado parecidos a los anteriores se rechazan, y los guiones kids con presión o retos al ego
se bloquean. El reporte semanal ordena ganchos y disparadores por retención y compartidos, guarda
`data/hooks_ganadores.json` y propone cambios a `rotacion.yaml` que solo se aplican si los apruebas en Telegram.

## Voz

`config/marca.yaml` → `voz`. Por defecto usa **Chatterbox**, que clona la voz *echo* y ajusta la energía por
frase. Si quieres velocidad: `motor: kokoro`. Cada personaje de la serie tiene su voz en `universo.yaml`.

## Material de stock

Se busca en este orden: **Pixabay** (con `PIXABAY_API_KEY`) → Pexels → **Wikimedia Commons** (solo dominio
público, CC0 o CC BY). Cada escena prueba primero video, luego foto, luego búsquedas más simples.
Cada recurso queda en `data/assets_log.csv` con su licencia, y los créditos van en la descripción.

## Estructura

```
config/        marca, playbook, rotacion, universo, campañas, plantillas/
studio_core/   herramientas REUTILIZABLES (sirven para tu canal en español)
  voice/ subtitles/ montage/ assets/ viral_engine/ llm/ telegram_bot/ publishing/ metrics/
formats/       quiz, explainer, facts, kids_friendly, story, clips (+ guiones/)
piloto.py      ciclos semanal y diario
main.py        comandos
docs/          guías paso a paso
data/ output/ logs/ secrets/   (datos locales; output, logs y secrets fuera de Git)
```

## Reutilizar en tu canal en español

`studio_core` no conoce la marca: copia el proyecto, cambia `config/marca.yaml` (nombre, colores, `idioma: es`)
y la voz (Kokoro `em_alex`, o edge-tts `es-MX-JorgeNeural`). El resto se reutiliza igual.
