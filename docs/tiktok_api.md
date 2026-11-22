# TikTok: publicar automático (Content Posting API)

Mientras tu app no esté aprobada, el bot te manda el video y el caption a la hora indicada para que lo subas
en 30 segundos desde el celular. Cuando TikTok apruebe tu app, se activa la publicación automática.

## 1. Crear la app

1. Entra a **developers.tiktok.com** e inicia sesión con tu cuenta de TikTok.
2. **Manage apps → Connect an app** → nombre `MastaMind Studio`, categoría *Entertainment* o *Education*.
3. Completa: ícono, descripción ("Publishes my own original short videos to my own account"),
   **Terms of Service URL** y **Privacy Policy URL** (pueden ser páginas simples en Notion o Google Sites).
4. En **Products** agrega **Login Kit** y **Content Posting API**.
5. En Content Posting API activa **Direct Post**.
6. Scopes: **user.info.basic** y **video.publish**.
7. En Login Kit agrega una **Redirect URI** (por ejemplo la URL de tu página de privacidad).

## 2. Solicitar la revisión (audit)

1. **Submit for review**. Explica: *"Personal tool to publish my own original AI-assisted shorts to my own account.
   Content is labeled as AI-generated (is_aigc)."* Adjunta un video corto de la pantalla mostrando el flujo.
2. Sin la auditoría, la API **solo publica en privado** (SELF_ONLY). El sistema te avisa si es así.

## 3. Conectar

1. En tu app copia **Client key** y **Client secret**.
2. En la carpeta `Studio-AI` ejecuta: `python main.py tiktok-login`
   - Pega el client key, el client secret (no se ve al escribir) y la redirect URI.
   - Se abre el navegador: autoriza. Te lleva a tu redirect URI con `?code=...` en la dirección:
     copia solo el valor de `code` y pégalo en la ventana negra.
3. Se crea `secrets/tiktok.json` (se renueva solo).
4. En `config/marca.yaml` cambia `tiktok: false` a **`tiktok: true`** (dentro de `publicacion → apis`).

Cada video se publica con la etiqueta **contenido generado por IA** (`is_aigc`).
