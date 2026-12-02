# Mejoras de producción — qué hacer en tu PC

Todo está en la rama `mejoras-produccion`. Abre PowerShell en la carpeta de Studio-AI.

## 1. Bajar la rama

```
git fetch origin mejoras-produccion
git checkout mejoras-produccion
```

No hay dependencias nuevas. Si alguna vez falla la voz con "No module named kokoro", corre
`.\venv\Scripts\python.exe -m pip install -r requirements.txt` (Chatterbox usa Kokoro para medir cada palabra).

## 2. Tu voz de referencia (una sola vez)

Copia tu audio (el `.m4a` del celular) a la carpeta y conviértelo a WAV bajándolo 4 dB:

```
ffmpeg -i "C:\ruta\a\AUDIO-2026-12-01-23-36-32.m4a" -af volume=-4dB -ac 1 -ar 48000 -c:a pcm_s16le assets\voz\narrador.wav
```

`config/marca.yaml` ya apunta a `assets/voz/narrador.wav`. Si el archivo no está, sale
`AVISO: no encontré la voz de referencia…` y se usa la voz de antes (am_echo).

## 3. Confirmar las cifras del zorro

Desde la nube no se pudo abrir el paper. Ábrelo tú:

- Paper: https://royalsocietypublishing.org/doi/10.1098/rsbl.2010.1145 (texto completo gratis en
  https://pmc.ncbi.nlm.nih.gov/articles/PMC3097881/)
- National Geographic (zorro rojo): https://www.nationalgeographic.com/animals/mammals/facts/red-fox

Confirma: 73 % de acierto al nordeste, 60 % al suroeste y 18 % en el resto de direcciones. Si coinciden, en
`formats/facts/guiones/fox_snow_3d.json` cambia en `afirmaciones` el `"estado": "pendiente"` por `"verificado"`
en cada frase que hayas comprobado. Si una cifra no coincide, corrígela en la frase y en la etiqueta, o bórrala.

Para el quiz: en `formats/quiz/banco.json` añade `"verificado": true` a cada pregunta cuya fuente revisaste.

## 4. Producir el video del zorro (3D con tu tarjeta)

```
.\venv\Scripts\python.exe main.py video facts fox_snow_3d
```

Tarda lo que tarde Blender con la RTX 3070 (calidad completa). Al terminar te llega a Telegram para aprobar,
como siempre: **no se publica nada sin tu aprobación**.

## 5. Revisar la verificación

Abre `output\facts_fox_snow_3d\verificacion.md`. Cada regla sale con ✅ o ❌:
duración, tomas ≤3 s, planos distintos, gancho igual al guion, movimiento en el frame 1, loop, CTA,
fuentes, -14 LUFS / -1 dBTP y MP4 válido. Abajo va la tabla de fuentes.

Para repetir solo la verificación de un video ya hecho:

```
.\venv\Scripts\python.exe -m studio_core.verificar output\facts_fox_snow_3d
```

## Qué cambió en la producción (todos los formatos)

- Cada frase de más de 3 s se parte en sub-tomas: en 3D con otro plano/lado/distancia; en los demás con
  un acercamiento de cámara. Nunca dos tomas seguidas iguales.
- El frame 1 lleva exactamente `hook.pantalla`. Si el motor viral propone otro gancho, se guarda en
  `meta.json` (`gancho_reescrito`) pero se usa el original.
- El motor viral ya no puede cambiar cifras ni el número de frases (las fuentes van por número de frase).
- Subtítulos de 1-2 palabras en el tercio medio; nada en los 250 px de arriba/abajo ni en los 120 px de los lados.
- Llamada a la acción suave en los últimos 3 s según `cta` del guion.
- Audio a -14 LUFS con pico verdadero ≤ -1 dBTP.

## Voz y música más limpias (todos los formatos)

- **Tu voz de referencia se limpia antes de clonarla** (le sobraban graves por grabar con el celular muy cerca):
  menos "boca pegada", más presencia y menos ruido. Se crea sola como `assets\voz\ref2_narrador.wav`. Graba
  a un palmo del celular, en un cuarto sin eco, y queda todavía mejor.
- **Música 20 LU por debajo de la voz**: se mide cada canción y se ajusta sola (`audio.musica_bajo_voz` en
  `config/marca.yaml`; súbelo a 22-24 si aún la oyes alta). Se le hace un hueco en las frecuencias de la voz
  y se agacha cuando hablas.
- **Se acabó la música sintetizada** (era la que sonaba fea). Orden: tus canciones en
  `assets\musica\<ambiente>\` (suspenso, epica, alegre, calma, misterio) → canción libre de Openverse →
  una libre ya bajada → sin música (con aviso). **Recomendado:** pon 3-5 canciones instrumentales que te
  gusten en cada carpeta de ambiente (YouTube Audio Library las tiene gratis y sin crédito).
- Quiz: preguntas más grandes, fondos menos oscuros y sin emoji tapando la foto del gancho y del cierre.
