# ai_studio_en — MastaMind

Fábrica automática de videos verticales en inglés para YouTube Shorts, TikTok e Instagram Reels.
Usa solo herramientas gratuitas o de código abierto. Tú solo apruebas desde el celular.

**Estado:** Fase 1 (marca + herramientas) y Fase 2 (quiz) listas.

## Instalación

### Qué instalar

| Programa | Para qué |
|---|---|
| Python **3.11 o 3.12** (no 3.13) | Todo el sistema |
| ffmpeg | Cortar, mezclar y renderizar video |
| espeak-ng | Pronunciación de Kokoro |
| Git | Descargar el proyecto |

### Windows

1. Instala Python 3.12 desde python.org. En el instalador, marca **"Add python.exe to PATH"**.
2. Abre **PowerShell** y ejecuta:
   ```powershell
   winget install Gyan.FFmpeg
   winget install Git.Git
   ```
3. Instala espeak-ng: descarga el `.msi` de github.com/espeak-ng/espeak-ng/releases y ejecútalo.
4. Cierra y abre PowerShell. Luego:
   ```powershell
   git clone https://github.com/Angel0Master/Studio-AI.git
   cd Studio-AI
   py -3.12 -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env
   ```

### Mac

1. Instala Homebrew (brew.sh). Luego, en la Terminal:
   ```bash
   brew install python@3.12 ffmpeg espeak-ng git
   git clone https://github.com/Angel0Master/Studio-AI.git
   cd Studio-AI
   python3.12 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   ```

### Probar

```bash
python main.py demo
```

La primera vez descarga los modelos de voz (unos 330 MB) y tarda un poco más.
El video queda en `output/demo_fase1_bold_pop/`. Otros estilos de subtítulos:
`python main.py demo --estilo clean_line` y `--estilo neon_single`.

## Generar videos

| Qué | Comando (o doble clic en Windows) |
|---|---|
| Video narrado de prueba | `python main.py demo` · `probar_demo.bat` |
| Quiz de 3 preguntas | `python main.py quiz --plantilla classic` · `probar_quiz.bat` |

Plantillas de quiz: `classic` (lista), `neon` (cuadrícula de colores con barra de tiempo), `bold` (barras
inclinadas). Categorías: `--categoria geography|science|history|animals|food|culture`.
Cada video deja en su carpeta un `meta.json` con título, descripción (con fuentes y créditos), captions
de TikTok e Instagram, hashtags y comentario fijado.

## Voz

`config/marca.yaml` → `voz`. Por defecto **Chatterbox**: clona la voz *echo* y cambia la energía según la
frase (gancho y revelaciones enérgicos, explicaciones más tranquilas). Un guion puede fijar
`"energia": 0.3-0.9` en una línea. Si quieres velocidad en vez de expresividad: `motor: kokoro`.

## Material de stock (video real)

El sistema busca clips reales para cada escena, en este orden:

1. **Pixabay** (recomendado): crea una cuenta gratis en pixabay.com, entra a pixabay.com/api/docs
   y copia tu clave en `.env` como `PIXABAY_API_KEY=...`. Tiene la mejor variedad de clips verticales.
2. **Pexels**: `PEXELS_API_KEY=...`. Por ahora Pexels no está dando claves nuevas.
3. **Wikimedia Commons**: no necesita clave. Solo usa dominio público, CC0 y CC BY (sin SA ni NC).
   Los créditos quedan en `meta.json` → `creditos`, para pegarlos en la descripción.

Si no encuentra nada, la escena usa un fondo animado con los colores de la marca.
Los emojis vienen de Google Noto Emoji: agrega "Emoji by Google Noto" en la descripción.

## Estructura

```
config/          marca.yaml, plantillas/ (estilos de subtítulos), y luego playbook, rotación, universo, campañas
studio_core/     herramientas REUTILIZABLES (sirven para el canal en español)
  voice/         Kokoro (principal) + edge-tts (respaldo), con tiempos por palabra
  subtitles/     ASS karaoke con palabra activa, capas de marca, alineado con Whisper
  montage/       tarjetas visuales (Pillow), Ken Burns, mezcla de audio con ducking, render final
  assets/        registro legal (assets_log.csv) y efectos de sonido generados
  pipeline.py    guion narrado -> MP4 completo
formats/         quiz, explainer, story, facts, kids_friendly, clips (fases 2-9)
assets/          fuentes (OFL), musica, sfx, logo
data/            assets_log.csv, bancos de preguntas, historial
output/ logs/ secrets/   (fuera de Git)
```

## Reutilizar en otro canal

`studio_core` no conoce la marca: todo lo lee de `config/marca.yaml`. Para el canal en español,
copia el proyecto, cambia `marca.yaml` (nombre, colores, `idioma: es`) y usa una voz en español.
Kokoro tiene voces en español (`ef_dora`, `em_alex`), y edge-tts tiene `es-MX-JorgeNeural`.
