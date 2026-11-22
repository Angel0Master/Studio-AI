# Instagram: publicar Reels automático (Graph API)

## Requisitos

- Cuenta de Instagram **Profesional** (Creador o Empresa): en la app → Configuración → Tipo de cuenta.
- Una **Página de Facebook** conectada a esa cuenta de Instagram.

## 1. Crear la app en Meta for Developers

1. Entra a **developers.facebook.com** → **Mis apps → Crear app** → tipo **Empresa** (Business).
2. Agrega el producto **Instagram** (API de Instagram con inicio de sesión de Facebook).
3. Permisos necesarios: **instagram_basic**, **instagram_content_publish**, **pages_show_list**,
   **pages_read_engagement**.

## 2. Obtener tu token y tu ID de Instagram

1. Abre **Herramientas → Explorador de la API Graph**.
2. Elige tu app, pulsa **Generar token** y marca los permisos de arriba. Autoriza tu página e Instagram.
3. En el explorador consulta `me/accounts?fields=instagram_business_account` → copia el número
   `instagram_business_account.id` (tu **ig_user_id**).
4. Convierte el token en uno de **larga duración (60 días)**: Herramientas → **Depurador de tokens** → *Extender token*.
5. Crea el archivo `Studio-AI\secrets\instagram.json` con el Bloc de notas:
   ```json
   {"ig_user_id": "1784...", "access_token": "EAAG...", "app_id": "TU_APP_ID", "app_secret": "TU_APP_SECRET",
    "expires_at": 0}
   ```
   (El sistema renueva el token solo antes de que venza.)

## 3. Revisión de la app (App Review)

Para publicar en tu propia cuenta como administrador de la app, normalmente basta con el **modo desarrollo**.
Si Meta lo pide, solicita **instagram_content_publish** en *App Review* explicando:
*"Publishing my own original Reels to my own professional account."*

## 4. Activar

En `config/marca.yaml` cambia `instagram: false` a **`instagram: true`** (en `publicacion → apis`).

### ¿Y la URL pública del video?
El sistema usa la **subida directa (resumable)** de Instagram, así que **no necesitas** subir el video a ninguna web.
Plan B (si tu app no tuviera esa opción): un enlace público temporal (Cloudflare R2 gratis hasta 10 GB) y
publicar con `video_url`.
