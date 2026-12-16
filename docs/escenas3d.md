# Escenas 3D (Blender): videos con muchas tomas donde pasa lo que dice la voz

Estilo `"estilo": "escenas3d"`. En vez de una foto con zoom, cada frase se parte en **tomas 3D de 0,7-2,6 s**.
En cada toma pasa algo **en el momento exacto en que la voz dice la palabra**: el ingrediente cae en la olla al
decir "tomatoes", el objeto explota al decir "explodes", la cifra golpea al decir "kilometers"…

- Cámara viva: órbita, travelling, grúa, empujón inicial, barrido con desenfoque de movimiento entre frases,
  temblor en los impactos y golpe de zoom en las palabras con *asteriscos*.
- Sonido sincronizado: pop al aparecer, splash al caer en líquido, chop al cortar, sizzle en la sartén, boom en
  explosiones, ticks mientras cuenta una cifra, whoosh en cada barrido. Además, si la voz dice "boom", "splash",
  "fry", "chop", "pop"… suena ese efecto (`KEY_SFX` en `studio_core/montage/escenas3d/run.py`).
- Objetos: **modelos 3D reales creados en Blender** (mallas procedurales con volumen, materiales con textura y
  relieve), no emojis. Catálogo en `studio_core/montage/escenas3d/catalogo.py` (37 modelos: platano, huevo,
  pancakes, aceite, bol, cuchillo, microondas, magnetron, molecula_agua, tierra, luna, sol, ola, fuego…) y
  construcción en `modelos3d.py`. Los cortes parten la malla de verdad (tapa interior) y las explosiones lanzan
  trozos sólidos. Los emojis antiguos se traducen a su modelo; si alguno no tiene modelo, la verificación falla.
- Fondos vivos (capas sobre la base): `cocina` (muebles, ventana con sol, repisa con frascos, planta, utensilios,
  lámparas, polvo en la luz), `lab` (mesa con matraces brillantes, pantallas de datos, anillos holográficos,
  burbujas), `espacio` (nebulosa multicolor, planeta con anillos, asteroides, polvo estelar), `estudio` (aro de
  luz, figuras flotando, partículas), `cielo` (colinas, árboles 3D, nubes, sol, flores).

## Formatos nuevos

| Formato | Ejemplo | Comando |
|---|---|---|
| `what_if` | ¿Y si la Luna desapareciera? | `python main.py video what_if moon_disappeared` |
| `how_it_works` | Cómo calienta un microondas | `python main.py video how_it_works microwave` |
| `recetas` | Pancakes de plátano (3 ingredientes esenciales: plátano, huevo y aceite) | `python main.py video recetas banana_pancakes` |

Están en `config/rotacion.yaml` (0,5 por día cada uno) y el escritor (`claude -p`) ya sabe escribir sus `tomas`.
En formato `auto`, facts/explainer también pueden elegir `escenas3d`.

## Guion

```json
{"text": "Crack in two *eggs* and whisk until smooth.",
 "tomas": [{"tipo": "cae", "recipiente": "bol", "liquido": "#F6D365",
            "objetos": [{"modelo": "huevo", "en": "Crack"}, {"modelo": "huevo", "en": "eggs"}]},
           {"tipo": "presenta", "objetos": [{"modelo": "bol", "en": "whisk"}], "fondo": "cocina"}]}
```

Para añadir un modelo: nombre y descripción en `MODELOS` (catalogo.py), su función `_b_<nombre>` en `modelos3d.py`
y registrarla en `BUILDERS`. Probar todos en miniatura: `blender -b -P <script de prueba>` (ver bitácora).

- `en` = la palabra exacta de esa frase cuando ocurre la acción (o aparece ese objeto). Tipos de toma:
  `presenta, cae, corta, crece, explota, choque, proceso, interior, cifra/texto, compara, lluvia, orbita, planeta,
  cocina, rayos_x, vs, reaccion` (descripción y campos en `TIPOS`, `run.py`). Sin `tomas`, la frase usa su `emoji` o su palabra clave en 3D.
- **Mejoras v6 — Cine 3D con Actores Articulados (2026-12-15)**: nueva plantilla `"tipo": "actores"` (`actores3d.py` + `sets3d.py` + `rig_assets.py`, esqueleto y 85+ clips KayKit CC0 1.0) con personajes humanos 3D de cabeza orgánica suave (`leo`, `maya`, `chef`, `sam`, `prof`, `kid`), rostro 3D articulado (ojos con seguimiento de mirada y parpadeo, cejas expresivas, boca con *lip-sync* por palabra, dientes y gota de sudor), caminata real (`"de": [x0, y0]`), objetos sostenidos en la mano (`"objeto_mano"`), 5 sets nuevos a escala humana (`cocina_isla`, `laboratorio`, `sala`, `calle_cafe`, `plaza_historica`) y dirección multicámara de cine (`dos`, `primer_0`, `primer_1`, `ots_0`, `ots_1`, `seguimiento`, `detalle`, `general`).
- **Mejoras v5 (2026-12-15)**: 3 nuevas plantillas virales (`rayos_x` estilo escáner holográfico Zack D Films, `vs` enfrentamiento con rayo divisor y badge 3D, `reaccion` onda expansiva en cadena), 6 modelos 3D nuevos (`nevera`, `avion`, `bateria`, `hielo`, `moneda`, `cerebro` → 43 modelos), motas bokeh vivas en fondos, luz de borde reforzada, subtítulos `viral_pop` con inclinación cinética, barra de progreso de retención en zona segura, 5 SFX nuevos (`zap`, `scan`, `slam`, `bubble`, `rewind`) y acabado cinematográfico en `compose()`.

## Reglas para Shorts (fase actual)

- Video vertical 1080×1920, 9:16, 20–60 s; tomas breves de 0,7–2,6 s. El primer cuadro debe mostrar un sujeto
  identificable, con movimiento o contraste: no iniciar en un fondo vacío u oscuro.
- `tomas[].en` debe aparecer literalmente en **esa misma frase**, y la acción y SFX deben coincidir con la palabra.
  Nunca representar desaparición como explosión si el texto no describe una explosión.
- Cada afirmación cuantitativa debe tener una URL comprobable en `afirmaciones` (frase 1-based, estado verificado).
  En recetas, contar también aceite, mantequilla y toppings si no son opcionales: no prometer tiempos no respaldados.
- El motor viral puede evaluar y proponer mejoras, pero no reemplaza frases, cifras ni fuentes de estos guiones 3D
  sincronizados antes del render; una revisión posterior de la narración exige regenerar el video.
- Para renderizar **solo localmente**, invocar `render_narrated(...)` desde Python sin `_to_review`: `main.py video`
  registra en cola y puede enviarlo a Telegram. Revisar `verificacion.md` y los primeros cuadros antes de cualquier
  entrega. No publicar sin aprobación expresa en Telegram.

## Velocidad (RTX 3070, EEVEE)

~0,3 s por cuadro a 50 % → un video de 25 s tarda ~5 min en 3D (más la voz). Para pruebas:
`$env:STUDIO_MOTOR3D='{"resolucion": 50, "muestras": 8}'`. Sin Blender, el estilo pasa a stock.

Probar solo las plantillas (sin voz): crea un `job.json` con `shots` y corre
`blender -b -P studio_core/montage/escenas3d/blender_shots.py -- job.json` (cuadros en `out_dir/shot_XXX/`).

## Modo HISTORIA (formato `historia`): personajes 2D en un mundo 3D toon

Cortos de historias reales (45-60 s) en el estilo "cartoon story short": personajes planos con contorno dentro de
escenarios 3D con tinta. Fórmula del guion y reglas visuales en `config/playbook.yaml` → `historias`
(referencia técnica: github.com/mromidev/claude-animated-shorts, `references/STYLE_BIBLE.md`).

- Código: `formats/historia/historia.py` (marca las tomas con `"modo": "historia"`, narrador rápido `tempo 1.42`,
  música/SFX a ~9 dB bajo la voz, y el motor viral solo puntúa: no reescribe la narración verificada) y
  `studio_core/montage/escenas3d/historia.py` (dentro de Blender).
- Tipo de toma nuevo `escena`: `lugar` (calle con edificios/farolas/vía elevada, oficina, cocina), `luz`
  (`dia | dorado | noche`, se hereda de la frase), `personajes` (`{"id", "x", "y", "alto", "accion":
  idle|salta|tiembla|huye|corre|entra}`), `props` (modelos del catálogo), `tanque` (gris|pintado|roto),
  `evento` en la palabra `en` (`fuga, pinta, gruñe, revienta, ola, espesa`), `fx` (polvo|chispas) y `camara`
  (`plano` general|medio|primer, `foco` índice de personaje o [x,y,z], `az`, `el`, `bajo`, `dutch`, `push`, `dist`).
- Estilo global en modo historia: materiales toon (rampa sombra azul/morada → luz cálida), tinta Freestyle
  (siluetas, bordes, pliegues; los personajes van en la colección `NOINK`), sol + cielo en degradado por `luz`,
  sin desenfoque de movimiento (Freestyle no lo admite), DOF según plano.
- Cámara: entrada en ráfaga con ease-out (~0,35 s) y empujón lento; dutch con giro real de cámara (`post_cam`).
  Las continuaciones de una frase larga son la misma escena desde otro plano (`fase` antes/después del evento).
  Entre planos no hay cortes duros: fundido de 8 cuadros al cambiar de frase y 6 dentro de la frase
  (`_fundidos` en `run.py`); `"transicion": "whip"` fuerza un barrido.
- Personajes: PNG transparentes en `assets/personajes/` (generados con image_generate como hoja de personaje
  sobre fondo blanco y recortados con relleno desde los bordes). Mantener los mismos PNG en todas las tomas.
- Producir: `main.py` aún no lista `historia` en `FORMAT_MODULES`; mientras tanto:
  `venv\Scripts\python.exe -c` con `formats.historia.historia.produce(...)` y luego `main._to_review` (mismo envío a
  Telegram). Pruebas rápidas: `$env:STUDIO_MOTOR3D='{"resolucion": 70, "muestras": 8}'`.
- Piloto: `formats/historia/guiones/molasses_flood.json` (Gran Inundación de Melaza de Boston, 1919).
- v2 (2026-12-10): `lugar: cocina` es ahora una cocina cálida a escala de personaje (encimera a 0,98 m, nevera,
  ventana, lámpara práctica); `evento: pegajoso` (la cuchara sale del frasco de miel y el frasco se levanta: no suelta);
  `torre: true` añade una torre de celosía tipo Eiffel al final de la calle; `lugar: oficina` admite `pared` (color) y
  `lujo: true` (salón de hotel con candelabro y cortinas). Narrador a tempo 1,55 (~3,6 palabras/s). Una versión nueva
  de un episodio lleva `"reemplaza": "<id anterior>"` para no chocar con el control de guiones repetidos.
- Gancho en pantalla (todos los formatos, `subtitles/brand_layers.py:hook_layout`): elige 1-3 filas y la letra más
  grande que quepa en ~80 % del ancho y en la banda superior segura (antes eran 13 letras fijas por fila y un gancho
  largo salía en 5 filas encogidas).
