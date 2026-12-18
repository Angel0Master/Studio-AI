# Esquema Maestro de Studio-AI (v13) — Fábrica 100% Animada, Títulos y Portadas Automáticas (\$0)

> Arquitectura completa del pipeline actualizado tras v10–v13: **100% animación 3D (\$0)**, reglas empíricas de **3,098 AI Shorts**, motor automático de **títulos A/B**, generador automático de **portadas 9:16 de alto CTR** y entrega lista para publicar por Telegram.

---

## 1. Esquema de flujo completo (de la idea a la publicación)

```mermaid
flowchart TD
    A["1. Idea y Formato (Regla 77%)<br/>Objeto cotidiano en 15-34 s<br/>Cero historias cliché"] --> B["2. Guion y Motor Viral<br/>config/playbook.yaml<br/>Puntaje >= 8/10 + Frame 1 mudo"]
    B --> C["3. Voz y Ritmo<br/>Kokoro am_echo (1.07x-1.09x)<br/>Alineación por palabra (Whisper)"]
    C --> D["4. Dirección 3D (Blender 5.3 · $0)<br/>escenas3d/run.py + sets3d + actores3d + toon_fx<br/>Actores solo en gancho/remate; centro gráfico<br/>(rayos_x, lluvia, compara, vs, cifra, reaccion)"]
    D --> E["5. Montaje, SFX y Subtítulos<br/>cine_ia / render.py · viral_pop<br/>Barra de retención + -14 LUFS"]
    E --> F["6. Packaging Viral Automático (v13)<br/>viral_engine/packaging.py<br/>3 títulos A/B + ganador con #shorts (+5%)<br/>Descripción SEO + comentario fijado"]
    E --> G["7. Portada Automática 9:16 (v13)<br/>montage/thumbnails.py -> portada.jpg<br/>Mejor frame nítido + color pop +<br/>titular 2-4 palabras en zona segura"]
    F --> H["8. Revisión en Telegram<br/>bot.py + api.py<br/>Video + portada.jpg + títulos A/B + botones"]
    G --> H
    H -->|"✅ Aprobar"| I["9. Publicación<br/>YouTube (API + thumbnail o kit manual)<br/>TikTok + Instagram (kit + portada.jpg)"]
    I --> J["10. Regla de Rachas (Hits x3)<br/>Si un Short hace >= 3x mediana:<br/>producir 5 variaciones seguidas"]
    J --> A
```

---

## 2. Mapa de módulos clave (dónde vive cada responsabilidad)

| Fase | Módulo | Qué hace automáticamente |
| :--- | :--- | :--- |
| **Reglas virales** | `config/playbook.yaml` | Duración `15–34 s`, Frame 1 mudo explosivo, regla 77% (cotidiano), rachas x3, alerta YPP feb 2027. |
| **Planificador 3D** | `studio_core/montage/escenas3d/run.py` | Sincroniza cada prop (`aparece_en_tm` nunca antes de la palabra), evita repetición en `anatomia`, usa todos los núcleos CPU. |
| **Actores y Sets 3D** | `escenas3d/actores3d.py`, `sets3d.py` | 6 personajes expresivos (lip-sync, ojos, cejas, caminata) en 5 sets a escala humana + eventos físicos. |
| **Estilo NPR / Toon** | `escenas3d/toon_fx.py`, `blender_shots.py` | Look 3D suave (`AgX`) o `cartoon_toon` (cel-shading 3 bandas + contornos de tinta en tiempo real), PNG sin compresión. |
| **Títulos y Packaging** | `studio_core/viral_engine/packaging.py` | 3 variantes A/B de título puntuadas, ganador con `#shorts` (+5%), texto corto de portada (2–4 palabras), captions TikTok/IG y comentario fijado. |
| **Portadas 9:16** | `studio_core/montage/thumbnails.py` | Analiza hasta 10 frames del MP4 por nitidez/contraste/saturación, aplica degradado en zona segura y titular gigante con palabra clave en `#FFE600`. |
| **Revisión y Entrega** | `telegram_bot/api.py`, `publishing/manual.py`, `publishing/youtube.py` | Envía video + `portada.jpg` + variantes A/B en revisión y en publicación (manual o API YouTube con `thumbnails().set`). |

---

## 3. Reglas de oro operativas para cualquier IA que continúe el proyecto

1. **Presupuesto \$0:** todo corre local (Blender 5.3 + Kokoro + FFmpeg + PIL). No activar APIs de pago.
2. **100% Animado, cero repetición:** nunca encadenar >1 escena seguida de `actores` detrás de una mesa; ilustrar literalmente cada dato con `rayos_x`, `lluvia`, `compara`, `vs`, `cifra`, `reaccion`.
3. **Frame 1 mudo + 15–34 s:** el primer cuadro sin sonido debe intrigar de inmediato; cortar todo relleno.
4. **Packaging y portada 100% automáticos:** `formats/common.py::produce` siempre genera `portada.jpg` y `plataformas` vía `packaging.py` — Ángel solo revisa y aprueba en Telegram.
5. **Regla de Rachas (3x mediana):** al detectar un hit ≥3x la mediana del canal, generar **5 Shorts seguidos** con la misma receta y un objeto cotidiano distinto.
