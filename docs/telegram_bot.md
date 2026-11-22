# Crear tu bot de Telegram (5 minutos)

El bot te manda cada video al celular con botones para aprobarlo. Solo te responde a ti.

## 1. Crear el bot con @BotFather

1. Abre Telegram y busca **@BotFather** (tiene una palomita azul).
2. Escríbele `/newbot`.
3. Te pide un **nombre**: escribe por ejemplo `MastaMind Studio`.
4. Te pide un **usuario** que termine en `bot`: por ejemplo `mastamind_studio_bot`.
5. BotFather te responde con un **token** parecido a `7123456789:AAH...xyz`. Cópialo.
   ⚠️ Es una contraseña: no la compartas con nadie ni la pegues en chats.

## 2. Saber tu chat_id

1. Busca tu bot nuevo en Telegram (por el usuario que elegiste) y escríbele `hola`.
2. En tu computadora, abre en el navegador esta dirección, cambiando `TU_TOKEN` por el token:
   `https://api.telegram.org/botTU_TOKEN/getUpdates`
3. Verás un texto con `"chat":{"id":123456789,...`. Ese número es tu **chat_id**.

## 3. Ponerlos en el `.env`

Abre el archivo `.env` de la carpeta `Studio-AI` con el Bloc de notas y completa:

```
TELEGRAM_BOT_TOKEN=7123456789:AAH...xyz
TELEGRAM_CHAT_ID=123456789
```

Guarda (Ctrl + S).

## 4. Encender el bot

Doble clic en **`iniciar_bot.bat`** (o `python main.py bot`). Deja esa ventana abierta.
Escríbele `/start` a tu bot: te responde con la lista de comandos.

## Qué puedes hacer desde el celular

| Acción | Cómo |
|---|---|
| Aprobar / rechazar / rehacer un video | Botones debajo de cada video |
| Cambiar el título | Botón ✏️ y luego escribes el título nuevo |
| Aprobar todo lo pendiente | Escribe **súbelos** o `/subir_todo` |
| Ver lo que falta revisar | `/pendientes` |
| Resumen de la semana | `/reporte` |
| Detener / seguir el piloto automático | `/pausa` · `/reanudar` |
| Pedir un video puntual | `/nuevo quiz animals` |

Los aprobados se programan en los horarios de más actividad de EE. UU. (hora del Este).
