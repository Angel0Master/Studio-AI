# Tu voz para el canal

Graba de 10 a 20 segundos leyendo en inglés, con energía (como si contaras algo increíble a un amigo),
en un cuarto silencioso y con el celular a un palmo de la boca. Por ejemplo:

> "Nobody tells you this, but here's the crazy part. Most people get it wrong every single day,
> and the real answer is way more interesting than you think. Let me show you."

Conviértela a WAV y bájale unos 4 dB (si el pico llega a 0 dB, la referencia sale saturada) y guárdala como
`assets/voz/narrador.wav`, que es la que usa `config/marca.yaml`:

```
ffmpeg -i mi_grabacion.m4a -af volume=-4dB -ac 1 -ar 48000 -c:a pcm_s16le assets/voz/narrador.wav
```

Este archivo no se sube al repositorio (cada PC tiene el suyo). Si falta, se usa la voz de antes
(`voz_actual` en marca.yaml) y sale un AVISO en la consola.

Chatterbox clona el timbre y lo usa en todos los videos. Solo usa tu propia voz o la de alguien que te dé
permiso por escrito.
