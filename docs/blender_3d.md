# Estilo diorama en 3D real (Blender + tu tarjeta gráfica)

El estilo **diorama** (tipo @bru3D) se puede renderizar en 3D real con **Blender** (gratis, blender.org).
Usa el mismo guion: escena (`mundo`), recorrido de cámara, etiquetas, reglas y objetos que se mueven.

## Activar

1. El instalador ya intenta instalar Blender. Si no, bájalo de **blender.org** (versión 4.2 o más nueva).
2. En `config/marca.yaml`, sección `motor_3d`:
   ```yaml
   motor_3d:
     activo: true
     blender: ""        # vacío = lo busca solo (o pon la ruta a blender.exe)
     motor: auto        # auto = EEVEE con tu tarjeta gráfica (rápido)
     muestras: 16
     resolucion: 100
   ```
3. Prueba: `python main.py video facts fridge_iso`

## Velocidad aproximada (video de 35 s, 1080x1920)

| Equipo | Tiempo |
|---|---|
| Tarjeta NVIDIA RTX (EEVEE) | 2-6 min |
| Tarjeta integrada (Intel/AMD) | 15-40 min |
| Solo procesador (Cycles) | varias horas — no recomendado |

Para pruebas rápidas baja `resolucion` a 50 y `muestras` a 8.
Si Blender no está, el sistema usa automáticamente el diorama 2.5D (sin tarjeta gráfica).
