# Conectar YouTube (subida automática)

Gratis. Se hace una sola vez (unos 20 minutos).

## 1. Crear el proyecto en Google Cloud

1. Entra a **console.cloud.google.com** con la cuenta de Google de tu canal.
2. Arriba, en el selector de proyectos → **Nuevo proyecto** → nombre `MastaMind` → **Crear**.
3. Menú ☰ → **APIs y servicios** → **Biblioteca**. Busca y **habilita**:
   - **YouTube Data API v3**
   - **YouTube Analytics API** (para leer estadísticas)

## 2. Pantalla de consentimiento

1. **APIs y servicios** → **Pantalla de consentimiento de OAuth** (o "Google Auth Platform").
2. Tipo de usuario: **Externo** → Crear.
3. Nombre de la app: `MastaMind Studio`, tu correo como soporte y contacto → Guardar.
4. En **Usuarios de prueba** (Audience), agrega **tu propio correo** (el del canal).

## 3. Descargar `client_secret.json`

1. **APIs y servicios** → **Credenciales** → **Crear credenciales** → **ID de cliente de OAuth**.
2. Tipo de aplicación: **App de escritorio** → nombre `MastaMind` → Crear.
3. Pulsa **Descargar JSON**. Renombra el archivo a **`client_secret.json`**.
4. Muévelo a la carpeta **`Studio-AI\secrets\`**. (Esa carpeta nunca se sube a GitHub.)

## 4. Primera conexión

Doble clic en **`conectar_youtube.bat`** (o `python main.py youtube-login`).
Se abre el navegador: elige tu cuenta del canal → "Google no verificó esta app" → **Continuar** → permite.
Listo: se crea `secrets/youtube_token.json` y a partir de ahí **se renueva solo**.

## 5. ⚠️ La auditoría (para que los videos no queden privados)

Mientras tu proyecto de Google **no pase la auditoría**, YouTube deja **privado** todo lo que se sube por API.
Para quitar esa limitación:

1. Entra a **support.google.com/youtube/contact/yt_api_form** (formulario "YouTube API Services - Audit and
   Quota Extension").
2. Llénalo explicando el uso real:
   - *"Uploading my own original Shorts to my own channel, scheduled with publishAt. Single user, no third-party
     data. Videos are AI-assisted and declared as synthetic media."*
   - Número de proyecto: lo ves en el panel de Google Cloud.
3. Suele tardar de unos días a unas semanas. Mientras tanto, el sistema sube los videos como privados y
   te avisa por Telegram: puedes cambiarlos a público desde la app de YouTube Studio con 2 toques.

## Límites

- Subir un video gasta ~1,600 de 10,000 unidades diarias → **máximo 6 videos al día** por API.
  El sistema lleva la cuenta y, si se acaba, sube el resto al día siguiente.
- Cada video se marca como **contenido sintético** y **no "Made for Kids"** (público general).
- El **comentario fijado** no se puede fijar por API: el bot te manda el texto para que lo pegues y fijes.
