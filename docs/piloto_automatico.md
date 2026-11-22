# Piloto automático: dejar la computadora lista

El sistema trabaja solo: **domingo** escribe y produce los videos de la semana, **cada día** revisa campañas de
clipping y tus pedidos `/nuevo`, y el **bot** publica a la hora programada. Tú solo apruebas desde Telegram.

## 1. Instalar Claude Code e iniciar sesión (una vez)

Los guiones los escribe Claude con tu plan **Claude Pro** (sin pagar API).

1. Abre **PowerShell** y ejecuta:
   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```
2. Cierra y abre PowerShell. Escribe `claude` y sigue los pasos para **iniciar sesión con tu cuenta de Claude Pro**.
3. Escribe `/exit` para salir. Listo: el piloto usará `claude -p` por su cuenta.

> Si Claude llega al límite de uso de tu plan, el sistema espera 30 minutos y reintenta solo.

## 2. Programar las tareas (Windows)

1. En la carpeta `Studio-AI`, clic derecho en **`programar_windows.ps1`** → **Ejecutar con PowerShell**.
2. Crea 3 tareas en el *Programador de tareas* de Windows:
   - **Ciclo semanal**: domingo 9:00
   - **Ciclo diario**: todos los días 8:30
   - **Bot**: al iniciar sesión (siempre escuchando tus botones)
3. Las tareas pueden **despertar la PC** y, si estaba apagada, corren en cuanto la prendes.

### Que la PC no se duerma a la hora programada

1. **Configuración → Sistema → Inicio/apagado y batería** (o "Energía").
2. "Cuando esté enchufado, poner el equipo en suspensión después de": **Nunca** (o al menos 3 horas).
3. Panel de control → Opciones de energía → *Cambiar la configuración del plan* → *Cambiar la configuración avanzada*
   → **Suspender → Permitir temporizadores de reactivación → Habilitar**.
4. Deja la laptop **enchufada** el domingo en la mañana.

### Mac (opcional)

```bash
crontab -e
```
Agrega (cambia la ruta por la tuya):
```
0 9 * * 0  cd ~/Studio-AI && ./venv/bin/python main.py ciclo
30 8 * * * cd ~/Studio-AI && ./venv/bin/python main.py ciclo --diario
@reboot    cd ~/Studio-AI && ./venv/bin/python main.py bot
```
Para que se despierte: `sudo pmset repeat wakeorpoweron U 08:25:00`.

## 3. Opción: que funcione con la PC apagada (servidor barato)

Un servidor con **4 núcleos y 8 GB de RAM** basta (la voz y los videos se generan con CPU).
Opciones económicas: **Hetzner CX32** (~7 USD/mes), **Contabo VPS** (~6–8 USD/mes) u **Oracle Cloud Free Tier**
(4 núcleos ARM gratis; Chatterbox es más lento en ARM, puedes usar `motor: kokoro`).

Pasos resumidos (Ubuntu 22.04/24.04):
```bash
sudo apt update && sudo apt install -y python3.11 python3.11-venv ffmpeg espeak-ng git libcairo2-dev libpango1.0-dev pkg-config
git clone https://github.com/Angel0Master/Studio-AI.git && cd Studio-AI
python3.11 -m venv venv && ./venv/bin/pip install -r requirements.txt
curl -fsSL https://claude.ai/install.sh | bash   # luego: claude  (iniciar sesión)
```
Copia tu `.env` y la carpeta `secrets/` (por SFTP, nunca por chat), y usa las líneas de `crontab` de arriba.
Para el primer inicio de sesión de YouTube, hazlo en tu PC y copia `secrets/youtube_token.json` al servidor.
