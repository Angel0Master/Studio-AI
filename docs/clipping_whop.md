# Campañas de clipping (Whop Content Rewards)

Los creadores pagan por cada 1,000 vistas que consigan los clips de SU contenido. Es legal porque **ellos te
autorizan**. El sistema solo recorta videos que estén en una campaña que tú registraste.

## 1. Entrar a una campaña

1. Crea una cuenta en **whop.com** y busca **Content Rewards** (o entra a *whop.com/discover* → Content Rewards).
2. Elige campañas en inglés que encajen con MastaMind (educación, curiosidades, finanzas, podcasts).
3. Lee las **reglas**: duración, plataformas permitidas, hashtags o menciones obligatorias, qué cuenta como vista.
4. Pulsa **Join**. Copia los enlaces de los videos fuente que la campaña permite recortar.

## 2. Registrarla en el sistema

Abre `config/campañas.yaml` y copia el bloque de ejemplo:
- `activa: true`, `fecha_limite`, `tarifa_por_1000_vistas`
- `fuentes`: los enlaces exactos permitidos
- `reglas`, `hashtags_obligatorios` y `mencion` tal como los pide la campaña

Cada día el ciclo diario produce los clips (mejores momentos, vertical siguiendo la cara, subtítulos y gancho)
y te los manda a Telegram para aprobar. También puedes hacerlo a mano: `python main.py clips <enlace>`.
Si el enlace no está en una campaña activa y vigente, el sistema **lo rechaza**.

## 3. Publicar y reportar vistas

1. Publica los clips en las plataformas que permite la campaña (con los hashtags y la mención obligatorios).
2. En Whop, dentro de la campaña → **Submit** → pega el enlace de tu publicación.
3. Whop cuenta las vistas y te paga según la tarifa. Anota lo cobrado con `/numeros` o en `data/metricas.csv`
   (columna `ingreso_campana`) para que salga en tu reporte semanal.
