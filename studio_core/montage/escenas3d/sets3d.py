"""Escenarios 3D habitados, eventos físicos en mesa y dirección multicámara de cine
para escenas con actores 3D articulados (`"tipo": "actores"`).

Escenarios nuevos diseñados a escala humana real (1 unidad = 1 metro):
- `cocina_isla`: cocina cálida de chef con isla central en primer término, estufa, ventana con haz de sol y alacenas.
- `laboratorio`: laboratorio moderno tipo Mythbusters con mesa de acero, monitores de ondas, matraces y luz cian.
- `sala`: sala de estar acogedora con sofá, alfombra, mesa de centro, lámpara cálida, librero y ventanal.
- `calle_cafe`: esquina urbana con cafetería de ladrillo, toldo a rayas, mesa exterior, farolas y árboles.
- `plaza_historica`: patio/salón histórico de piedra y arcos con faroles cálidos, barriles y mesa de roble.

Planos cinematográficos (`camara.plano`):
- `dos`: plano medio-doble de ambos personajes interactuando tras la isla/mesa.
- `primer_0` / `primer_1`: primer plano expresivo (58 mm, f/2.0 bokeh) al rostro del personaje 0 o 1.
- `ots_0` / `ots_1`: plano sobre el hombro (over-the-shoulder) viendo al personaje 0 o 1 desde el hombro del otro.
- `seguimiento`: travelling lateral que acompaña al personaje que entra caminando.
- `detalle` / `mesa`: plano cerrado de acción sobre el objeto/experimento en la mesa con los personajes detrás.
- `general`: plano general cinematográfico ligeramente contrapicado.
"""
from __future__ import annotations

import math

import bpy
from mathutils import Quaternion, Vector

import actores3d


def _point_light(B, name, loc, energy, color="#FFF0D6", radius=0.45):
    li = bpy.data.lights.new(name, "POINT")
    li.energy = energy * B.LUZ[0]
    li.color = B.rgba(color)[:3]
    li.shadow_soft_size = radius
    ob = B.link(bpy.data.objects.new(name, li))
    ob.location = loc
    return ob


def _cinema_three_point(B, key_col="#FFF1DC", rim_col="#60A5FA", fill_col="#E2E8F0", k=1.0):
    B.area("cine_key", (-3.4, -4.2, 4.2), 1450 * k, 3.8, key_col, target=(0, 0, 1.35))
    B.area("cine_rim", (3.6, 3.4, 3.8), 1300 * k, 3.2, rim_col, target=(0, 0, 1.4))
    B.area("cine_fill", (3.8, -4.4, 2.0), 360 * k, 4.5, fill_col, target=(0, 0, 1.2))


# ------------------------------------------------------------------ 5 sets nuevos a escala humana


def set_cocina_isla(S, B):
    """Cocina cálida con isla central entre los actores y la cámara."""
    B.world("#F6E7D2", 0.45)
    # Suelo de madera cálida y paredes
    B.box("suelo_madera", (14, 12, 0.16), (0, 1.5, -0.08), B.pmat("#8B5E3C", 0.55), 0)
    B.box("pared_fondo", (14, 0.25, 6.0), (0, 3.2, 3.0), B.pmat("#D8E6DF", 0.78), 0)
    B.box("pared_izq", (0.25, 10, 6.0), (-4.6, 1.0, 3.0), B.pmat("#EFE5D8", 0.82), 0)
    B.box("zocalo", (14, 0.28, 0.18), (0, 3.08, 0.09), B.pmat("#F8FAFC", 0.5), 0.01)

    # Muebles traseros + encimera de fondo
    B.box("mueble_fondo", (5.6, 0.9, 0.9), (0.3, 2.65, 0.45), B.pmat("#334155", 0.55), 0.02)
    B.box("tope_fondo", (5.8, 0.98, 0.07), (0.3, 2.65, 0.93), B.pmat("#F8FAFC", 0.25), 0.015)
    # Alacenas altas y repisa con frascos y planta
    for k in range(3):
        xx = -1.5 + k * 1.35
        B.box(f"alacena_{k}", (1.18, 0.44, 0.88), (xx, 2.86, 2.42), B.pmat("#C89D7C", 0.55), 0.02)
    B.box("repisa", (1.8, 0.32, 0.05), (2.5, 2.92, 1.95), B.pmat("#8B5E3C", 0.55), 0.01)
    for k, col in enumerate(("#F59E0B", "#EF4444", "#10B981")):
        B.box(f"frasco_{k}", (0.14, 0.14, 0.22), (2.05 + k * 0.28, 2.90, 2.09), B.pmat(col, 0.25), 0.03)

    # Nevera moderna a la izquierda
    S.modelo("nevera", 1.95, (-3.1, 2.35, 0.0))

    # Ventana soleada a la derecha
    B.box("ventana_sol", (1.7, 0.08, 1.55), (3.4, 3.06, 2.05), B.pmat("#FFF5D6", 0.2, emit=2.4), 0)
    B.box("marco_sol", (1.85, 0.12, 0.09), (3.4, 3.04, 2.82), B.pmat("#F8FAFC", 0.5), 0.01)

    # Campana y lámparas colgantes cálidas sobre la isla
    for lx in (-0.75, 0.75):
        B.box(f"cable_l_{lx}", (0.02, 0.02, 1.1), (lx, -0.48, 2.95), B.pmat("#1E293B", 0.4), 0)
        B.mesh_obj(f"pantalla_{lx}", B.cone_mesh(f"pl_{lx}", 0.22, 0.06, 0.22, 24), B.pmat("#D97706", 0.35, 0.4), (lx, -0.48, 2.32))
        B.ball(f"bombillo_{lx}", B.pmat("#FFE4B5", 0.2, emit=3.5), 0.07, (lx, -0.48, 2.30), sub=1)
    _point_light(B, "luz_isla", (0, -0.45, 2.15), 220, "#FFE0B2", 0.7)

    # Isla central en primer término (más baja para despejar manos, torsos y bocas)
    B.box("isla_base", (2.55, 0.76, 0.71), (0, -0.54, 0.355), B.pmat("#1E3A5F", 0.52), 0.025)
    B.box("isla_tope", (2.72, 0.88, 0.06), (0, -0.54, 0.74), B.pmat("#E7D6C1", 0.30), 0.02)
    _cinema_three_point(B, "#FFF1D6", "#93C5FD", "#FDE68A", 1.05)
    B.ambient_motes(S, "#FDE68A", n=10, z_min=0.9, z_max=2.8)
    return 0.77  # altura z de la superficie de la mesa/isla


def set_laboratorio(S, B):
    """Laboratorio moderno con banco central de acero, pantallas de ondas y matraces luminosos."""
    S.dark = True
    B.world("#091326", 0.42)
    B.box("suelo_lab", (14, 12, 0.16), (0, 1.5, -0.08), B.pmat("#162033", 0.35, 0.2), 0)
    B.box("pared_lab", (14, 0.25, 6.0), (0, 3.2, 3.0), B.pmat("#0F1B33", 0.5), 0)
    # Franja de seguridad amarilla en el suelo
    B.box("franja_seg", (8.0, 0.14, 0.01), (0, 1.3, 0.005), B.pmat("#FACC15", 0.4, emit=0.4), 0)

    # Paneles luminosos y pantallas científicas de fondo
    for k, (xx, col) in enumerate([(-2.2, "#38BDF8"), (0.0, "#10B981"), (2.2, "#818CF8")]):
        B.box(f"mon_marco_{k}", (1.55, 0.10, 0.98), (xx, 3.02, 2.15), B.pmat("#1E293B", 0.3, 0.6), 0.02)
        B.box(f"mon_scr_{k}", (1.42, 0.04, 0.84), (xx, 2.97, 2.15), B.pmat(col, 0.2, emit=1.6), 0.01)
        # Barras/gráficas 3D sobre la pantalla
        for b_i in range(5):
            bh = 0.18 + 0.11 * ((b_i * 3 + k) % 4)
            B.box(f"bar_{k}_{b_i}", (0.14, 0.03, bh), (xx - 0.44 + b_i * 0.22, 2.94, 1.82 + bh / 2),
                  B.pmat("#FFFFFF", 0.1, emit=2.6), 0.005)

    # Estantería lateral con tubos luminosos
    B.box("rack_lab", (1.6, 0.5, 2.5), (-3.4, 2.6, 1.25), B.pmat("#334155", 0.4, 0.5), 0.02)
    for k, col in enumerate(("#22D3EE", "#34D399", "#F472B6", "#FBBF24")):
        B.ball(f"matraz_{k}", B.pmat(col, 0.15, emit=2.2), 0.12, (-3.85 + k * 0.30, 2.5, 1.62), sub=2)

    # Mesa central de acero inoxidable en primer término
    B.box("mesa_lab", (2.65, 0.80, 0.06), (0, -0.54, 0.74), B.pmat("#CBD5E1", 0.22, 0.82), 0.018)
    B.box("mesa_frente", (2.52, 0.70, 0.71), (0, -0.54, 0.355), B.pmat("#1E293B", 0.45, 0.4), 0.02)
    B.box("tira_neon", (2.48, 0.04, 0.035), (0, -0.16, 0.70), B.pmat("#38BDF8", 0.1, emit=4.0), 0.008)

    _point_light(B, "luz_lab", (0, -0.4, 2.2), 200, "#BAE6FD", 0.6)
    _cinema_three_point(B, "#E0F2FE", "#38BDF8", "#818CF8", 1.1)
    B.ambient_motes(S, "#38BDF8", n=16, z_min=0.5, z_max=2.9)
    return 0.77


def set_sala(S, B):
    """Sala de estar moderna y acogedora con sofá, mesa baja, lámpara cálida, librero y ventanal."""
    B.world("#EAE0D5", 0.48)
    B.box("suelo_sala", (14, 12, 0.16), (0, 1.5, -0.08), B.pmat("#6D4C3D", 0.52), 0)
    B.box("alfombra", (4.2, 2.8, 0.025), (0, 0.3, 0.012), B.pmat("#E7DED0", 0.88), 0.01)
    B.box("pared_sala", (14, 0.25, 6.0), (0, 3.3, 3.0), B.pmat("#F3ECE2", 0.82), 0)

    # Sofá detrás de los personajes (a un costado/fondo para dar profundidad sin estorbar su caminata)
    B.box("sofa_asiento", (2.6, 0.9, 0.44), (-0.4, 2.15, 0.26), B.pmat("#3B5998", 0.72), 0.05)
    B.box("sofa_respaldo", (2.6, 0.26, 0.85), (-0.4, 2.50, 0.52), B.pmat("#324B81", 0.72), 0.05)
    for sx in (-1.22, 0.42):
        B.box(f"cojin_{sx}", (0.38, 0.18, 0.38), (sx, 2.30, 0.62), B.pmat("#F59E0B", 0.65), 0.05)

    # Librero lleno de libros y cuadros
    B.box("librero", (1.5, 0.42, 2.45), (2.45, 2.92, 1.22), B.pmat("#5C3A21", 0.6), 0.02)
    for row in range(3):
        for k in range(6):
            col = ("#EF4444", "#3B82F6", "#10B981", "#F59E0B", "#8B5CF6")[(row + k) % 5]
            B.box(f"lib_{row}_{k}", (0.14, 0.28, 0.44), (1.92 + k * 0.20, 2.84, 0.65 + row * 0.68), B.pmat(col, 0.6), 0.01)
    B.box("cuadro_marco", (1.25, 0.06, 0.88), (-0.5, 3.14, 2.15), B.pmat("#4A3525", 0.5), 0.015)
    B.box("cuadro_arte", (1.10, 0.04, 0.74), (-0.5, 3.11, 2.15), B.pmat("#60A5FA", 0.5, emit=0.25), 0.01)

    # Lámpara de pie cálida
    B.box("lamp_pie", (0.05, 0.05, 1.9), (-2.35, 2.2, 0.95), B.pmat("#1E293B", 0.4), 0)
    B.mesh_obj("lamp_pant", B.cone_mesh("lp_s", 0.28, 0.18, 0.36, 24), B.pmat("#FEF3C7", 0.5, emit=1.6), (-2.35, 2.2, 1.85))
    _point_light(B, "luz_lamp", (-2.2, 2.0, 1.85), 180, "#FFD59A", 0.65)

    # Mesa de centro delante
    B.box("mesa_sala", (1.95, 0.72, 0.06), (0, -0.52, 0.68), B.pmat("#8B5A2B", 0.38), 0.02)
    for sx in (-0.82, 0.82):
        B.box(f"pata_sala_{sx}", (0.08, 0.58, 0.65), (sx, -0.52, 0.325), B.pmat("#1E293B", 0.4), 0.01)
    _cinema_three_point(B, "#FFF1D6", "#93C5FD", "#FDE68A", 1.0)
    B.ambient_motes(S, "#FDE68A", n=10, z_min=0.6, z_max=2.6)
    return 0.71


def set_calle_cafe(S, B):
    """Esquina urbana viva con fachada de cafetería, toldo a rayas, mesa exterior, farola y árboles."""
    B.world("#A7D8FF", 0.58)
    B.box("asfalto", (22, 18, 0.16), (0, 2.0, -0.20), B.pmat("#334155", 0.8), 0)
    B.box("acera_cafe", (16, 6.5, 0.16), (0, 1.6, -0.08), B.pmat("#CBD5E1", 0.75), 0.02)
    # Fachada cálida de ladrillo y vitrina de cafetería
    B.box("fachada_cafe", (8.5, 0.4, 5.8), (-0.4, 3.6, 2.9), B.pmat("#B4533C", 0.78), 0.02)
    B.box("fachada_vecino", (6.0, 0.4, 6.6), (6.4, 3.8, 3.3), B.pmat("#E2C799", 0.8), 0.02)
    B.box("vitrina_cafe", (2.8, 0.1, 2.0), (-0.4, 3.38, 1.45), B.pmat("#FFE4B5", 0.25, emit=1.5), 0)
    B.box("puerta_cafe", (1.1, 0.12, 2.2), (-2.6, 3.38, 1.1), B.pmat("#1E3A5F", 0.5), 0.02)
    # Toldo a rayas rojas y crema
    for k in range(8):
        col = "#DC2626" if k % 2 == 0 else "#FFFBEB"
        B.box(f"toldo_{k}", (0.48, 1.15, 0.10), (-2.1 + k * 0.48, 2.90, 2.55), B.pmat(col, 0.6), 0.015)

    # Árboles 3D y farola urbana
    S.modelo("arbol", 2.9, (3.2, 2.5, 0.0))
    B.box("poste_farol", (0.10, 0.10, 3.2), (-3.5, 1.8, 1.6), B.pmat("#1E293B", 0.4, 0.6), 0)
    B.ball("globo_farol", B.pmat("#FEF08A", 0.2, emit=2.8), 0.20, (-3.5, 1.8, 3.3), sub=2)

    # Mesa bistró en primer término
    B.mesh_obj("mesa_bistro", B.cone_mesh("mb_top", 0.68, 0.68, 0.06, 32), B.pmat("#F8FAFC", 0.3), (0, -0.50, 0.78))
    B.mesh_obj("pata_bistro", B.cone_mesh("mb_leg", 0.08, 0.06, 0.78, 16), B.pmat("#1E293B", 0.4), (0, -0.50, 0.0))
    _cinema_three_point(B, "#FFF3D1", "#60A5FA", "#E0F2FE", 1.1)
    return 0.84


def set_plaza_historica(S, B):
    """Patio/salón histórico de piedra con columnas, arcos, antorchas cálidas y mesa de roble."""
    B.world("#D8C3A5", 0.42)
    B.box("adoquines", (16, 14, 0.16), (0, 1.5, -0.08), B.pmat("#6B6257", 0.82), 0)
    B.box("muro_piedra", (15, 0.4, 6.2), (0, 3.5, 3.1), B.pmat("#A68F72", 0.85), 0.02)
    for sx in (-3.0, 0.0, 3.0):
        B.box(f"pilar_h_{sx}", (0.62, 0.62, 4.4), (sx, 3.15, 2.2), B.pmat("#8C765A", 0.8), 0.03)
        B.box(f"capitel_{sx}", (0.82, 0.78, 0.24), (sx, 3.15, 4.42), B.pmat("#B8A284", 0.8), 0.02)
    for lx in (-1.5, 1.5):
        B.ball(f"farol_h_{lx}", B.pmat("#FFB74D", 0.2, emit=3.8), 0.16, (lx, 2.95, 2.45), sub=2)
        _point_light(B, f"luz_h_{lx}", (lx, 2.5, 2.45), 180, "#FFB74D", 0.6)

    # Mesa rústica de roble en primer término
    B.box("mesa_roble", (2.25, 0.78, 0.08), (0, -0.52, 0.82), B.pmat("#5C3A21", 0.55), 0.02)
    for sx in (-0.92, 0.92):
        B.box(f"pata_roble_{sx}", (0.14, 0.65, 0.78), (sx, -0.52, 0.39), B.pmat("#3E2716", 0.6), 0.015)
    _cinema_three_point(B, "#FFE0B2", "#818CF8", "#FDE68A", 1.05)
    B.ambient_motes(S, "#FFD59A", n=12, z_min=0.6, z_max=2.8)
    return 0.86


SETS = {
    "cocina_isla": set_cocina_isla,
    "cocina": set_cocina_isla,
    "laboratorio": set_laboratorio,
    "lab": set_laboratorio,
    "sala": set_sala,
    "calle_cafe": set_calle_cafe,
    "calle": set_calle_cafe,
    "plaza_historica": set_plaza_historica,
    "historia": set_plaza_historica,
}


# ------------------------------------------------------------------ eventos físicos sobre la mesa


def _ejecutar_evento(S, B, evento: str, prop_roots: list, table_z: float):
    if not evento:
        return
    tm = S.tm
    center = Vector((0.0, -0.50, table_z + 0.22))
    if prop_roots:
        center = Vector(prop_roots[0].location) + Vector((0, 0, 0.22))

    if evento == "chispas":
        B.sparkles(S, center, tm, 24, 1.9, "#38BDF8")
        B.sparkles(S, center, tm + 0.08, 16, 1.5, "#FACC15")
        B.flash_light(S, center + Vector((0, -0.5, 0.3)), tm, 2600, "#38BDF8")
        S.shakes.append(tm)
        S.punches.append(tm)
    elif evento in ("explota", "humo"):
        B.puffs(S, center, tm, n=12, color="#F97316", spread_=1.4, rise=2.2, size=0.24, life=1.0, alpha=0.75)
        B.puffs(S, center, tm + 0.06, n=10, color="#64748B", spread_=1.6, rise=2.6, size=0.28, life=1.2, alpha=0.6)
        B.sparkles(S, center, tm, 22, 2.2, "#FACC15")
        B.flash_light(S, center + Vector((0, -0.5, 0.3)), tm, 3200, "#FF6B35")
        S.shakes.append(tm)
        S.punches.append(tm)
    elif evento == "congela":
        B.puffs(S, center, tm, n=12, color="#BAE6FD", spread_=1.5, rise=1.4, size=0.22, life=1.1, alpha=0.65)
        B.sparkles(S, center, tm, 18, 1.8, "#7DD3FC")
        B.flash_light(S, center + Vector((0, -0.5, 0.3)), tm, 2200, "#38BDF8")
        S.punches.append(tm)
    elif evento in ("vapor", "cocina"):
        for k in range(5):
            B.puffs(S, center + Vector((0, 0, 0.1)), tm + k * 0.18, n=3, color="#FFFFFF",
                    spread_=0.8, rise=2.0, size=0.20, life=1.1, alpha=0.5)
    elif evento in ("brilla", "idea"):
        B.sparkles(S, center + Vector((0, 0, 0.35)), tm, 20, 1.7, "#FDE047")
        B.flash_light(S, center + Vector((0, -0.5, 0.4)), tm, 1800, "#FDE047")
        S.punches.append(tm)
    elif evento == "escaneo":
        cu = bpy.data.curves.new("mesa_scan", "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("NURBS")
        pts = [(0.55 * math.cos(a), 0.55 * math.sin(a), 0, 1) for a in [2 * math.pi * k / 24 for k in range(24)]]
        sp.points.add(len(pts) - 1)
        for p, c in zip(sp.points, pts):
            p.co = c
        sp.use_cyclic_u = True
        cu.bevel_depth = 0.026
        ring = B.link(bpy.data.objects.new("mesa_scan", cu))
        ring.data.materials.append(B.pmat("#00F5D4", 0.1, emit=8.0))
        S.anim(ring, "location", "scale")

        def us(t):
            z_s = table_z + 0.05 + 0.55 * (0.5 + 0.5 * math.sin(t * 4.5))
            ring.location = (center.x, center.y, z_s)
            s_r = B.e_out(B.c01((t - max(0.0, tm - 0.3)) / 0.25))
            ring.scale = (s_r, s_r, 1.0)
        S.up(us)
        B.flash_light(S, center + Vector((0, -0.4, 0.2)), tm, 1600, "#00F5D4")


# ------------------------------------------------------------------ director multicámara de cine


def _setup_cinema_camera(S, B, spec: dict, actors: list[dict], table_z: float):
    cam_cfg = spec.get("camara") or {}
    plano = str(cam_cfg.get("plano", "dos")).lower()
    az_extra = float(cam_cfg.get("az", 0.0))
    el_extra = float(cam_cfg.get("el", 0.0))
    dutch_deg = float(cam_cfg.get("dutch", 0.0))
    push = float(cam_cfg.get("push", 0.08))

    # Ajustar profundidad de campo cinematográfica según el tipo de plano
    fstop_map = {
        "primer_0": 2.0, "primer_1": 2.0,
        "ots_0": 2.5, "ots_1": 2.5,
        "detalle": 2.4, "mesa": 2.4,
        "dos": 4.2, "seguimiento": 3.8, "general": 7.0,
    }
    S.cam.data.dof.aperture_fstop = float(cam_cfg.get("fstop", fstop_map.get(plano, 4.0)))
    S.spec["shift_y"] = float(cam_cfg.get("shift_y", -0.06))

    def cam_fn(t: float):
        k = B.e_io(B.c01(t / max(0.15, S.D)))
        a0 = actors[0] if actors else None
        a1 = actors[1] if len(actors) > 1 else a0

        if plano in ("primer_0", "primer_1"):
            act = a1 if (plano == "primer_1" and a1) else a0
            tgt = act["head_at"](t) - Vector((0, 0, 0.10)) if act else Vector((0, 0, 1.32))
            side = -10.0 if plano == "primer_0" else 10.0
            dist = B.lerp(2.9, 2.9 * (1.0 - push), k)  # 2.55 cortaba brazos y objetos en la mano
            return (tgt, dist, side + az_extra, 4.0 + el_extra, 44)

        if plano in ("ots_0", "ots_1"):
            # Cámara detrás del hombro del interlocutor mirando al rostro del que habla/reacciona
            subj = a0 if plano == "ots_0" else (a1 or a0)
            other = a1 if plano == "ots_0" else a0
            if subj and other and subj is not other:
                h_sub = subj["head_at"](t) - Vector((0, 0, 0.12))
                ox, _, _, _ = other["pos_at"](t)
                sx, _, _, _ = subj["pos_at"](t)
                tgt = h_sub.lerp(other["head_at"](t) - Vector((0, 0, 0.14)), 0.18)
                az = (22.0 if ox > sx else -22.0) + az_extra
                dist = B.lerp(3.25, 3.25 * (1.0 - push * 0.8), k)
                return (tgt, dist, az, 6.0 + el_extra, 40)
            tgt = subj["head_at"](t) if subj else Vector((0, 0, 1.3))
            return (tgt, 2.9, 16.0 + az_extra, 5.0 + el_extra, 40)

        if plano in ("detalle", "mesa"):
            tgt = Vector((float(cam_cfg.get("x", 0.0)), -0.46, table_z + 0.18))
            dist = B.lerp(2.45, 2.15, k)
            az = B.lerp(-12.0, 10.0, k) + az_extra
            return (tgt, dist, az, 15.0 + el_extra, 42)

        if plano == "seguimiento" and a0:
            px, py, pz, _ = a0["pos_at"](t)
            tgt = Vector((px, py, pz + a0["alto"] * 0.65))
            dist = B.lerp(3.9, 3.45, k)
            az = B.lerp(-16.0, 8.0, k) + az_extra
            return (tgt, dist, az, 7.0 + el_extra, 36)

        if plano == "general":
            tgt = Vector((0.0, 0.0, 1.15))
            dist = B.lerp(5.4, 4.9, k)
            az = B.lerp(-14.0, 12.0, k) + az_extra
            return (tgt, dist, az, 6.0 + el_extra, 32)

        # Por defecto: `dos` (Two-Shot dinámico con ambos actores y la isla/mesa en primer término)
        if a0 and a1 and a0 is not a1:
            mid = (a0["head_at"](t) + a1["head_at"](t)) * 0.5 - Vector((0, 0.12, 0.22))
        elif a0:
            mid = a0["head_at"](t) - Vector((0, 0.1, 0.20))
        else:
            mid = Vector((0, -0.1, 1.2))
        dist = B.lerp(4.45, 4.45 * (1.0 - push), k)
        az = B.lerp(-7.0, 7.0, k) + az_extra
        return (mid, dist, az, 7.0 + el_extra, 36)

    S.cam_fn = cam_fn
    if abs(dutch_deg) > 0.1:
        roll = math.radians(dutch_deg)
        S.cam.constraints[0].mute = True
        S.anim(S.cam, "rotation_euler")

        def post_cam(t):
            fwd = S.tgt.location - S.cam.location
            q = fwd.to_track_quat("-Z", "Y")
            q = q @ Quaternion((0, 0, 1), roll * B.e_out(B.c01(t / 0.4)))
            S.cam.rotation_euler = q.to_euler()
        S.post_cam = post_cam


# ------------------------------------------------------------------ punto de entrada de plantilla


def t_actores(S, B):
    """Plantilla principal de escena cinematográfica con actores 3D articulados."""
    actores3d.clear_cache()
    spec = S.spec
    S.floor = True
    esc = str(spec.get("escenario") or spec.get("lugar") or spec.get("fondo") or "cocina_isla").lower()
    table_z = SETS.get(esc, set_cocina_isla)(S, B)

    # Poblar actores humanos 3D con rostro expresivo, vestuario y caminata
    pjs_spec = list(spec.get("actores") or spec.get("personajes") or [{"id": "leo", "habla": True}])
    word_spans = spec.get("_word_spans") or []
    actors = []
    for idx, p_sp in enumerate(pjs_spec):
        p_dict = p_sp if isinstance(p_sp, dict) else {"id": str(p_sp)}
        act = actores3d.spawn_actor(S, B, p_dict, idx, [p if isinstance(p, dict) else {"id": str(p)} for p in pjs_spec],
                                    word_spans=word_spans)
        if act is not None:
            actors.append(act)

    # Poblar objetos sobre la mesa/isla o en el escenario
    prop_roots = []
    for i, pr in enumerate(spec.get("mesa") or spec.get("props") or []):
        pr = pr if isinstance(pr, dict) else {"modelo": str(pr)}
        mod_name = pr.get("modelo")
        if not mod_name:
            continue
        px = float(pr.get("x", (i - 0.5 * (len(spec.get("mesa") or spec.get("props") or [1]) - 1)) * 0.52))
        py = float(pr.get("y", -0.50))
        pz = float(pr.get("z", table_z))
        ptam = float(pr.get("tam", 0.55))
        ob = S.modelo(mod_name, ptam, (px, py, pz))
        if pr.get("aparece_en_tm"):
            base_s = Vector(ob.scale)
            S.anim(ob, "location", "scale")
            ob.scale = (0.0, 0.0, 0.0)

            def u_pr(t, ob=ob, px=px, py=py, pz=pz, bs=base_s):
                if t < S.tm - 0.02:
                    ob.location = (px, py, pz + 0.6)
                    ob.scale = (0.0, 0.0, 0.0)
                    return
                dz, sx, sz = B.appear(t, S.tm, "drop")
                ob.location = (px, py, pz + dz)
                ob.scale = (bs.x * sx, bs.y * sx, bs.z * sz)
            S.up(u_pr)
        prop_roots.append(ob)

    _ejecutar_evento(S, B, str(spec.get("evento") or "").lower(), prop_roots, table_z)
    _setup_cinema_camera(S, B, spec, actors, table_z)
