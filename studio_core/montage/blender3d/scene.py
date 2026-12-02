"""Escena 3D con Blender (trazo de caricatura) a partir del mismo "mundo" del estilo iso.

Se ejecuta DENTRO de Blender:
    blender -b -P studio_core/montage/blender3d/scene.py -- job.json
(o con el módulo bpy de Python). job.json:
    {"mundo": [...], "beats": [{"t0","t1","camara": {"ver","zoom"}, ...}], "total": 35.3, "fps": 30,
     "w": 1080, "h": 1920, "out_dir": "...", "engine": "auto"|"EEVEE"|"CYCLES", "samples": 16,
     "anchors_out": ".../proj.json", "puntos": {"id": [x,y,z], ...}}
Salida: frames PNG (out_dir/f_0001.png ...) y proj.json con la posición en pantalla de cada punto por frame.
Coordenadas del mundo = las del estilo iso (x, y, z en "unidades"; 1 unidad = 0.5 m).
"""
import json
import math
import sys

import bpy
from mathutils import Vector

U = 0.5  # metros por unidad
OUTLINE = (0.14, 0.12, 0.17, 1)


def hexcol(h, a=1.0):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return (lin(r), lin(g), lin(b), a)


_mats = {}


def toon(color, rough=0.9):
    """Material de caricatura: difuso mate con colores planos (el contorno lo pone Freestyle)."""
    key = (color, rough)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(f"toon_{color}")
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hexcol(color)
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.05
    _mats[key] = m
    return m


def hull_outlines(thick=0.035):
    """Contorno de caricatura en la tarjeta gráfica ("inverted hull"): una cáscara un poco más grande, con las
    normales invertidas y color oscuro, que solo se ve por los bordes. Funciona en EEVEE y Cycles, y es mucho
    más rápido que Freestyle (que se dibuja con el procesador)."""
    m = bpy.data.materials.new("contorno")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = OUTLINE
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nt.links.new(geo.outputs["Backfacing"], mix.inputs["Fac"])
    nt.links.new(em.outputs["Emission"], mix.inputs[1])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    if hasattr(m, "use_backface_culling"):
        m.use_backface_culling = True
    if hasattr(m, "shadow_method"):  # EEVEE (4.x)
        m.shadow_method = "NONE"
    import bmesh
    from mathutils import Matrix

    for o in list(bpy.data.objects):
        if o.type != "MESH" or o.name.startswith(("floor", "wall_", "window", "skirting", "corte", "tunel")):
            continue
        # copia solo para el contorno: hija del original (sigue su animación), caras invertidas, color oscuro
        c = o.copy()
        c.data = o.data.copy()
        c.animation_data_clear()
        bm = bmesh.new()
        bm.from_mesh(c.data)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(c.data)
        bm.free()
        c.data.materials.clear()
        c.data.materials.append(m)
        bpy.context.scene.collection.objects.link(c)
        c.parent = o
        c.matrix_parent_inverse = Matrix.Identity(4)
        c.location, c.rotation_euler, c.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
        for attr in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission",
                     "visible_volume_scatter"):  # que la cáscara no oscurezca al objeto (solo se ve de frente)
            if hasattr(c, attr):
                setattr(c, attr, False)
        d = c.modifiers.new("engrosar", "DISPLACE")
        d.direction = "NORMAL"
        d.mid_level = 0.0
        d.strength = -thick * U / max(min(o.scale), 0.05)  # normales invertidas: negativo = hacia afuera


def cube(name, x, y, z, w, d, h, color, bevel=0.04):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object
    o.name = name
    o.scale = (w * U, d * U, h * U)
    o.location = ((x + w / 2) * U, (y + d / 2) * U, (z + h / 2) * U)
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("bev", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    o.data.materials.append(toon(color))
    return o


def cylinder(name, x, y, z, r, h, color, verts=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r * U, depth=h * U, location=(x * U, y * U, (z + h / 2) * U))
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(toon(color))
    return o


def planks(name, x, y, z, w, d, h, color, axis="x", n=None):
    """Pared de tablas de madera (varias tablas con pequeñas separaciones = líneas de caricatura)."""
    n = n or max(3, int(h * 3))
    hh = h / n
    for i in range(n):
        shade = color if i % 2 else _darken(color, 0.93)
        cube(f"{name}_{i}", x, y, z + i * hh, w, d, hh * 0.94, shade, bevel=0.01)


def _darken(hx, f):
    h = hx.lstrip("#")
    return "#%02X%02X%02X" % tuple(int(int(h[i:i + 2], 16) * f) for i in (0, 2, 4))


# ------------------------------------------------------------------ objetos del mundo
def build(mundo):
    for o in mundo:
        t = o.get("tipo")
        x, y, z = o.get("x", 0), o.get("y", 0), o.get("z", 0)
        if t == "cuarto":
            W, D, H = o.get("ancho", 14), o.get("fondo", 14), o.get("alto", 7)
            cube("floor", 0, 0, -0.2, W, D, 0.2, o.get("piso", "#E6E1D8"), bevel=0)
            cube("wall_back", 0, -0.2, 0, W, 0.2, H, o.get("pared", "#D6E6F0"), bevel=0)
            cube("wall_left", -0.2, -0.2, 0, 0.2, D + 0.2, H, _darken(o.get("pared", "#D6E6F0"), 0.95), bevel=0)
            cube("skirting", 0, 0, 0, W, 0.08, 0.25, "#FFFFFF", bevel=0.01)
        elif t == "caja":
            w, d, h = o["w"], o["d"], o["h"]
            col = o.get("color", "#E2B77E")
            if o.get("abierta"):
                th = 0.18
                if o.get("alfombra"):
                    cube("box_floor", x, y, z, w, d, 0.06, o["alfombra"], bevel=0)
                for nm, args in (("bw_back", (x, y, z, w, th, h)), ("bw_front", (x, y + d - th, z, w, th, h)),
                                 ("bw_left", (x, y, z, th, d, h)), ("bw_right", (x + w - th, y, z, th, d, h))):
                    if o.get("madera"):
                        planks(nm, *args, col)
                    else:
                        cube(nm, *args, col)
            else:
                if o.get("madera"):
                    planks("box", x, y, z, w, d, h, col)
                else:
                    cube(o.get("nombre", "box"), x, y, z, w, d, h, col)
        elif t == "refri":
            cube("fridge", x, y, z, 2.0, 2.0, 5.0, "#EEF2F6", bevel=0.08)
            cube("fridge_split", x + 1.98, y + 0.1, z + 3.15, 0.04, 1.8, 0.06, "#9AA5B4", bevel=0)
            for zz in (3.5, 2.0):
                cube("handle", x + 2.0, y + 1.55, z + zz, 0.12, 0.12, 1.0, "#B8C2CF", bevel=0.03)
        elif t == "lavadora":
            cube("washer", x, y, z, 2.2, 2.2, 2.6, "#F4F6F8", bevel=0.08)
            c = cylinder("door", x + 2.25, y + 1.1, z + 0.6, 0.7, 0.12, "#7FA7D6")
            c.rotation_euler = (0, math.radians(90), 0)
            c.location = ((x + 2.25) * U, (y + 1.1) * U, (z + 1.25) * U)
        elif t == "mesa":
            col = o.get("color", "#C98B55")
            for lx, ly in ((x + 0.2, y + 0.2), (x + 2.55, y + 0.2), (x + 0.2, y + 1.55), (x + 2.55, y + 1.55)):
                cube("leg", lx, ly, z, 0.25, 0.25, 2.2, _darken(col, 0.85), bevel=0.02)
            cube("tabletop", x, y, z + 2.2, 3.0, 2.0, 0.25, col, bevel=0.04)
        elif t == "sofa":
            c = o.get("color", "#2EC4B6")
            cube("sofa_base", x, y, z, 3.6, 1.6, 0.9, c, bevel=0.06)
            cube("sofa_back", x, y, z + 0.9, 3.6, 0.45, 1.1, _darken(c, 0.9), bevel=0.06)
            cube("sofa_arm_l", x, y + 0.45, z + 0.9, 0.4, 1.15, 0.55, _darken(c, 0.95), bevel=0.06)
            cube("sofa_arm_r", x + 3.2, y + 0.45, z + 0.9, 0.4, 1.15, 0.55, _darken(c, 0.95), bevel=0.06)
            cube("cushion1", x + 0.45, y + 0.5, z + 0.9, 1.3, 1.0, 0.25, c, bevel=0.08)
            cube("cushion2", x + 1.85, y + 0.5, z + 0.9, 1.3, 1.0, 0.25, c, bevel=0.08)
        elif t == "cama":
            cube("headboard", x, y, z, 2.6, 0.25, 1.9, "#8B5E3C", bevel=0.04)
            cube("bed_base", x, y + 0.25, z, 2.6, 3.95, 0.6, "#A67C52", bevel=0.04)
            cube("mattress", x, y + 0.25, z + 0.6, 2.6, 3.95, 0.45, "#FFFFFF", bevel=0.08)
            cube("blanket", x + 0.15, y + 1.3, z + 1.05, 2.3, 2.9, 0.18, o.get("color", "#FF8FA3"), bevel=0.06)
            cube("pillow", x + 0.35, y + 0.35, z + 1.05, 1.9, 0.8, 0.3, "#F3F6FA", bevel=0.12)
        elif t == "librero":
            c = o.get("color", "#A67C52")
            cube("shelf_back", x, y, z, 2.8, 0.2, 4.2, c, bevel=0.02)
            for k, zz in enumerate((0, 1.3, 2.6, 3.9)):
                cube(f"shelf_{k}", x, y, z + zz, 2.8, 1.0, 0.15, c, bevel=0.02)
            for sx in (x, x + 2.65):
                cube("shelf_side", sx, y, z, 0.15, 1.0, 4.2, _darken(c, 0.9), bevel=0.02)
            import random as _r

            rnd = _r.Random(int(x * 10 + y))
            for zz in (0.15, 1.45, 2.75):
                bx = x + 0.2
                while bx < x + 2.5:
                    bw = rnd.uniform(0.14, 0.28)
                    cube("book", bx, y + 0.3, z + zz, bw, 0.6, rnd.uniform(0.7, 1.0),
                         rnd.choice(["#FF5A5F", "#2EC4B6", "#FFD60A", "#7C6CF2", "#4CB86A", "#F4F6F8"]), bevel=0.01)
                    bx += bw + 0.02
        elif t == "tv":
            cube("tv_stand", x, y, z, 3.4, 1.2, 1.1, "#5C4033", bevel=0.04)
            cube("tv_screen", x + 0.4, y + 0.4, z + 1.1, 2.6, 0.18, 1.7, "#22252F", bevel=0.03)
            cube("tv_glass", x + 0.5, y + 0.58, z + 1.2, 2.4, 0.01, 1.5, "#4670AA", bevel=0)
        elif t == "tina":
            th = 0.2
            cube("tub_floor", x, y, z, 2.2, 4.0, 0.3, "#F4F6F8", bevel=0.05)
            cube("tub_water", x + th, y + th, z + 0.3, 2.2 - 2 * th, 4.0 - 2 * th, 0.8, "#9ED8FF", bevel=0)
            for nm, a in (("tw1", (x, y, z, 2.2, th, 1.4)), ("tw2", (x, y + 4.0 - th, z, 2.2, th, 1.4)),
                          ("tw3", (x, y, z, th, 4.0, 1.4)), ("tw4", (x + 2.2 - th, y, z, th, 4.0, 1.4))):
                cube(nm, *a, "#F4F6F8", bevel=0.05)
        elif t == "estufa":
            cube("stove", x, y, z, 2.2, 2.2, 2.4, "#E8ECF1", bevel=0.06)
            for bx, by in ((0.55, 0.55), (1.55, 0.55), (0.55, 1.55), (1.55, 1.55)):
                cylinder("burner", x + bx, y + by, z + 2.4, 0.32, 0.05, "#32343C")
            cube("oven_door", x + 2.2, y + 0.3, z + 0.4, 0.04, 1.6, 1.2, "#282C38", bevel=0)
        elif t == "escalera":
            for k in range(6):
                cube(f"step{k}", x + k * 0.6, y, z, 0.6, 2.0, 0.5 * (k + 1), o.get("color", "#C98B55"), bevel=0.02)
        elif t == "puerta":
            if o.get("pared") == "izquierda":
                cube("door", 0, o.get("y", 2), 0, 0.08, 2.2, 4.4, "#A06A3C", bevel=0.02)
            else:
                cube("door", o.get("x", 2), 0, 0, 2.2, 0.08, 4.4, "#A06A3C", bevel=0.02)
        elif t == "ventana":
            zz = o.get("z", 2.4)
            sky = "#28326E" if o.get("noche") else "#9ED8FF"
            if o.get("pared") == "izquierda":
                cube("window", 0, o.get("y", 2), zz, 0.06, 2.6, 2.2, sky, bevel=0)
            else:
                cube("window", o.get("x", 2), 0, zz, 2.6, 0.06, 2.2, sky, bevel=0)
        elif t == "animal" and o.get("modelo"):  # animal profesional con esqueleto (Quaternius)
            build_rigged(o, bpy.context.scene.render.fps, o["modelo"])
        elif t == "animal":
            build_animal(o, bpy.context.scene.render.fps)
        elif t == "escenario":
            libres = []  # sin árboles ni rocas: alrededor de cada escena y en el camino de la cámara hacia ella
            for q in mundo:
                if q is o or "x" not in q or q.get("tipo") == "escenario":
                    continue
                qx, qy = float(q["x"]), float(q["y"])
                libres.append((qx, qy, 7.0))
                if q.get("tipo") == "corte_nieve":  # la cámara lo ve de frente desde -Y
                    for k in range(1, 6):
                        libres.append((qx, qy - 5 * k, 7.0))
            build_escenario(dict(o, _libres=libres))
        elif t == "corte_nieve":
            build_corte_nieve(o, bpy.context.scene.render.fps)
        elif t == "rosa":
            build_rosa(o, bpy.context.scene.render.fps)
        elif t == "lampara":
            zz = o.get("z", 4)
            cylinder("cord", x, y, zz, 0.03, 7 - zz, "#2A2438", verts=8)
            bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.9 * U, radius2=0.25 * U, depth=0.7 * U,
                                            location=(x * U, y * U, (zz + 0.1) * U))
            lp = bpy.context.active_object
            lp.data.materials.append(toon("#E6E9EE"))
            bulb = bpy.data.lights.new("bulb", "POINT")
            bulb.energy = 12
            bulb.color = (1.0, 0.85, 0.7)
            bo = bpy.data.objects.new("bulb", bulb)
            bo.location = (x * U, y * U, (zz - 0.3) * U)
            bpy.context.scene.collection.objects.link(bo)


# ------------------------------------------------------------------ animales low-poly (polígonos de verdad)
ANIMALS = {  # proporciones en unidades del mundo
    "gato": {"body": (1.6, 0.85, 0.8), "head": 0.72, "leg": 0.45, "ear": "punta", "tail": 1.2, "snout": 0.0,
             "color": "#F2A65A", "belly": "#FBE3C4"},
    "perro": {"body": (1.9, 0.95, 0.9), "head": 0.75, "leg": 0.6, "ear": "caida", "tail": 0.8, "snout": 0.35,
              "color": "#B5835A", "belly": "#EED9C0"},
    "conejo": {"body": (1.1, 0.8, 0.85), "head": 0.6, "leg": 0.45, "ear": "larga", "tail": 0.25, "snout": 0.0,
               "color": "#F4F1EC", "belly": "#FFFFFF"},
    "raton": {"body": (0.95, 0.55, 0.5), "head": 0.4, "leg": 0.15, "ear": "redonda", "tail": 1.3, "snout": 0.16,
              "color": "#A39184", "belly": "#EADFD5"},
}


def _ico(name, r, loc, color, scale=(1, 1, 1), subdiv=1):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=r * U, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    o.data.materials.append(toon(color))
    return o


def _part(name, verts, r, depth, color, loc, parent):
    """Cilindro/cono facetado con el pivote ARRIBA (para que la pata gire desde la cadera)."""
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r * U, radius2=r * U * 0.85, depth=depth * U)
    o = bpy.context.active_object
    o.name = name
    for v in o.data.vertices:  # mover la geometría para que el origen quede en la parte superior
        v.co.z -= depth * U / 2
    o.data.materials.append(toon(color))
    o.parent = parent
    o.location = loc
    return o


def build_animal(spec, fps):
    sp = ANIMALS.get(spec.get("especie", "gato"), ANIMALS["gato"])
    col = spec.get("color", sp["color"])
    bl, bw, bh = sp["body"]
    leg = sp["leg"]
    root = bpy.data.objects.new("animal_root", None)
    bpy.context.scene.collection.objects.link(root)
    hop = bpy.data.objects.new("animal_hop", None)  # capa para saltar/sentarse/acostarse sin tocar la ruta
    bpy.context.scene.collection.objects.link(hop)
    hop.parent = root
    body = _ico("body", 0.5, (0, 0, 0), col, scale=(bl, bw, bh))
    body.parent = hop
    body.location = (0, 0, (leg + bh * 0.4) * U)
    belly = _ico("belly", 0.42, (0, 0, 0), sp["belly"], scale=(bl * 0.8, bw * 0.75, bh * 0.6))
    belly.parent = body
    belly.location = (0, 0, -0.08 * U)
    hr = sp["head"]
    head = _ico("head", hr, (0, 0, 0), col, subdiv=1)
    head.parent = hop
    head.location = ((bl * 0.5 + hr * 0.45) * U, 0, (leg + bh * 0.9) * U)
    if sp["snout"]:
        sn = _ico("snout", sp["snout"], (0, 0, 0), sp["belly"], scale=(1.3, 1, 0.8))
        sn.parent = head
        sn.location = (hr * 0.85 * U, 0, -hr * 0.2 * U)
    eyes = []
    for side in (-1, 1):  # ojos grandes con brillo (lectura de caricatura)
        e = _ico("eye", 0.14 * min(1.0, hr / 0.6), (0, 0, 0), "#1E1B2E", subdiv=2)
        e.parent = head
        e.location = (hr * 0.8 * U, side * hr * 0.4 * U, hr * 0.15 * U)
        eyes.append(e)
        hl = _ico("eye_hl", 0.05 * min(1.0, hr / 0.6), (0, 0, 0), "#FFFFFF", subdiv=1)
        hl.parent = e
        hl.location = (0.1 * U, 0.03 * U, 0.06 * U)
        if sp["ear"] == "redonda":  # orejas de ratón: discos grandes
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=hr * 0.55 * U, depth=0.04 * U)
            ear = bpy.context.active_object
            ear.data.materials.append(toon("#E8A7A7"))
            ear.parent = head
            ear.location = (-hr * 0.1 * U, side * hr * 0.55 * U, hr * 0.75 * U)
            ear.rotation_euler = (1.35 * side, 0, 0.3 * side)
            continue
        bpy.ops.mesh.primitive_cone_add(vertices=4 if sp["ear"] == "punta" else 6, radius1=hr * 0.42 * U,
                                        radius2=0.02 * U, depth=(hr * (1.6 if sp["ear"] == "larga" else 0.8)) * U)
        ear = bpy.context.active_object
        ear.data.materials.append(toon(col))
        ear.parent = head
        ear.location = (0, side * hr * 0.5 * U, hr * (1.3 if sp["ear"] == "larga" else 0.85) * U)
        ear.rotation_euler = (side * -0.4, 0, 0)  # orejas abiertas hacia los lados
        if sp["ear"] == "caida":
            ear.rotation_euler = (side * 2.3, 0, 0)
            ear.location = (0, side * hr * 0.8 * U, hr * 0.3 * U)
    nose = _ico("nose", 0.07, (0, 0, 0), "#E85D75", subdiv=1)
    nose.parent = head
    nose.location = ((hr * 0.98 + sp["snout"] * 1.2) * U, 0, 0)
    legs = []
    for i, (lx, ly) in enumerate(((bl * 0.32, bw * 0.28), (bl * 0.32, -bw * 0.28), (-bl * 0.32, bw * 0.28),
                                  (-bl * 0.32, -bw * 0.28))):
        lg = _part(f"leg{i}", 6, 0.18, leg + 0.1, col, (lx * U, ly * U, (leg + 0.05) * U), hop)
        legs.append(lg)
    tail = _part("tail", 6, 0.11, sp["tail"] * 0.55, col, (-bl * 0.48 * U, 0, (leg + bh * 0.55) * U), hop)
    tail.rotation_euler = (0, -2.1, 0)  # cola hacia atrás y arriba, en 2 segmentos (curva)
    tip = _part("tail_tip", 6, 0.1, sp["tail"] * 0.5, col, (0, 0, -sp["tail"] * 0.55 * U), tail)
    tip.rotation_euler = (0, 0.7, 0)

    # Ruta: [[t, x, y, (z)], ...] -> camina por tramos; al parar se voltea en 3/4 hacia la cámara
    ruta = spec.get("ruta") or [[0, spec.get("x", 7), spec.get("y", 7)]]
    import math as _m

    face = _m.pi / 4 + 0.45  # mirando a la cámara (3/4)
    yaw = face if spec.get("mirar_camara", True) else 0.0

    def near(a, ref):
        while a - ref > _m.pi:
            a -= 2 * _m.pi
        while ref - a > _m.pi:
            a += 2 * _m.pi
        return a

    def key_rot(f, a):
        root.rotation_euler = (0, 0, a)
        root.keyframe_insert("rotation_euler", frame=f)

    key_rot(1, yaw)
    for k, pt in enumerate(ruta):
        t, x, y = pt[:3]
        f = int(t * fps) + 1
        root.location = (x * U, y * U, (pt[3] if len(pt) > 3 else spec.get("z", 0)) * U)
        root.keyframe_insert("location", frame=f)
        if k + 1 < len(ruta):
            nt, nx, ny = ruta[k + 1][:3]
            if _m.hypot(nx - x, ny - y) > 0.05:  # tramo con desplazamiento: girar hacia donde va
                key_rot(f, yaw)
                yaw = near(_m.atan2(ny - y, nx - x), yaw)
                key_rot(f + max(1, int(0.25 * fps)), yaw)
                key_rot(int(nt * fps) + 1, yaw)
                if spec.get("mirar_camara", True):
                    yaw = near(face, yaw)
                    key_rot(int((nt + 0.4) * fps) + 1, yaw)

    def moving_at(t):
        for p0, p1 in zip(ruta, ruta[1:]):
            if p0[0] <= t <= p1[0] and _m.hypot(p1[1] - p0[1], p1[2] - p0[2]) > 0.05:
                return True
        return False
    acciones = spec.get("acciones") or []
    t_end = max([ruta[-1][0]] + [a.get("t", 0) + a.get("dur", 1.5) for a in acciones]) + 30

    def accion_en(t):
        for a in acciones:
            t0, d = a.get("t", 0), a.get("dur", 0.7 if a.get("tipo") == "saltar" else 2.0)
            if t0 <= t <= t0 + d:
                u = (t - t0) / d
                ease = min(1.0, min(u, 1 - u) * 6) if a.get("tipo") != "saltar" else u  # entra y sale suave
                return a.get("tipo"), u, ease
        return None, 0, 0

    step = max(1, int(fps * 0.1))
    walking = len(ruta) > 1
    head_z = (leg + bh * 0.9) * U
    for f in range(1, int(t_end * fps), step):
        t = (f - 1) / fps
        tipo, u, e = accion_en(t)
        moving = moving_at(t) and tipo not in ("sentarse", "dormir")
        a = 0.55 * _m.sin(t * 13) if moving else 0.0
        hz, pitch, roll, eye_s, fold_f, fold_b = 0.0, 0.0, 0.0, 1.0, 0.0, 0.0
        if tipo == "saltar":
            hz = _m.sin(_m.pi * u) * 1.1 * U
            pitch = 0.35 * _m.cos(_m.pi * u)  # despega mirando arriba, aterriza mirando abajo
            fold_f = fold_b = 0.5 * _m.sin(_m.pi * u)
        elif tipo == "sentarse":
            pitch, fold_b, hz = 0.5 * e, 1.3 * e, -leg * 0.35 * U * e
        elif tipo == "dormir":
            hz, fold_f, fold_b = -leg * 0.85 * U * e, 1.45 * e, 1.45 * e
            roll, eye_s = 0.12 * e, 1 - 0.85 * e
        hop.location = (0, 0, hz)
        hop.rotation_euler = (roll, -pitch, 0)
        hop.keyframe_insert("location", frame=f)
        hop.keyframe_insert("rotation_euler", frame=f)
        for i, lg in enumerate(legs):
            fold = fold_f if i < 2 else -fold_b
            lg.rotation_euler = (0, (a if i in (0, 3) else -a) + fold, 0)
            lg.keyframe_insert("rotation_euler", frame=f)
        wag = 0.35 * _m.sin(t * (2 if tipo == "dormir" else 4)) * (0.3 if tipo == "dormir" else 1)
        tail.rotation_euler = (wag, -2.1 + (0.8 if tipo == "dormir" else 0) * e, 0)
        tail.keyframe_insert("rotation_euler", frame=f)
        head.location.z = head_z + (0.03 * U * _m.sin(t * 13) if moving else 0) - (0.25 * U * e if tipo == "dormir" else 0)
        head.keyframe_insert("location", frame=f)
        blink = 0.1 if (t % 3.1) < 0.12 and tipo != "dormir" else 1.0  # parpadeo
        for ey in eyes:
            ey.scale = (1, 1, eye_s * blink)
            ey.keyframe_insert("scale", frame=f)
    return root


def yaw_at(ruta, t, face=math.pi / 4 + 0.5):
    """Hacia dónde mira el animal en t: dirección de marcha si camina; si no, de 3/4 a la cámara."""
    for p0, p1 in zip(ruta, ruta[1:]):
        if p0[0] <= t <= p1[0] and math.hypot(p1[1] - p0[1], p1[2] - p0[2]) > 0.05:
            return math.atan2(p1[2] - p0[2], p1[1] - p0[1])
    return face


def ruta_pos(ruta, t):
    """Posición (x, y) del animal en el tiempo t (interpolación lineal de la ruta)."""
    P = [(p[0], p[1], p[2], p[3] if len(p) > 3 else 0) for p in ruta]
    if t <= P[0][0]:
        return P[0][1:]
    for (t0, x0, y0, z0), (t1, x1, y1, z1) in zip(P, P[1:]):
        if t0 <= t <= t1:
            k = (t - t0) / max(t1 - t0, 1e-6)
            return x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, z0 + (z1 - z0) * k
    return P[-1][1:]


# ------------------------------------------------------------------ cámara
def cam_target(ref, anchors):
    if isinstance(ref, str):
        return anchors.get(ref, (7, 7, 0))
    if isinstance(ref, list) and len(ref) >= 2:
        return (ref[0], ref[1], ref[2] if len(ref) > 2 else 0)
    return (7, 7, 0)


def _fcurves(obj):
    """Curvas de animación de un objeto en Blender 4.x (action.fcurves) y 5.x (acciones por capas/slots)."""
    ad = obj.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):
        try:
            return list(act.fcurves)
        except Exception:  # noqa: BLE001
            pass
    out = []
    try:
        for layer in act.layers:
            for strip in layer.strips:
                cb = strip.channelbag(ad.action_slot) if ad.action_slot else None
                if cb:
                    out += list(cb.fcurves)
    except Exception:  # noqa: BLE001
        pass
    return out


def setup_camera(scene, beats, anchors, fps, rutas=None):
    rutas = rutas or {}
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"  # vista isométrica (como el estilo diorama)
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = bpy.data.objects.new("target", None)
    scene.collection.objects.link(target)
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    direction = Vector((1, 1, 0.9)).normalized()  # mirar desde el frente-derecha, desde arriba
    prev = None
    for b in beats:
        tx, ty, tz = cam_target((b.get("camara") or {}).get("ver"), anchors)
        zoom = float((b.get("camara") or {}).get("zoom", 0.8))
        pos = Vector((tx * U, ty * U, tz * U))
        scale = 6.0 / max(zoom, 0.2)  # ortho: más zoom = encuadre más chico (calibrado con el 2.5D)
        for f, (p, s) in ((int(b["t0"] * fps) + 1, (prev or (pos, scale * 1.15))),
                          (int(b["t0"] * fps) + int(0.9 * fps) + 1, (pos, scale)),
                          (int(b["t1"] * fps), (pos, scale * 0.97))):
            target.location = p[0] if isinstance(p, tuple) else p
            target.keyframe_insert("location", frame=f)
            cam.location = target.location + direction * 30
            cam.keyframe_insert("location", frame=f)
            cam_data.ortho_scale = p[1] if isinstance(p, tuple) else s
            cam_data.keyframe_insert("ortho_scale", frame=f)
        ver = (b.get("camara") or {}).get("ver")
        if isinstance(ver, str) and ver in rutas:  # seguir al animal mientras camina
            t = b["t0"] + 0.9
            while t <= b["t1"]:
                x, y, zz = ruta_pos(rutas[ver], t)
                target.location = Vector((x * U, y * U, (zz + 0.8) * U))
                target.keyframe_insert("location", frame=int(t * fps) + 1)
                cam.location = target.location + direction * 30
                cam.keyframe_insert("location", frame=int(t * fps) + 1)
                t += 0.4
            pos = target.location.copy()
        prev = (pos, scale * 0.97)
    for fc in _fcurves(cam):
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
    return cam


# ------------------------------------------------------------------ animales profesionales (con esqueleto)
# Acciones del guion -> animaciones del modelo (Quaternius). Se buscan por prefijo, sin importar mayúsculas.
ACCIONES = {
    "idle": ["Idle_A", "Idle_"], "idle2": ["Idle_2_A", "Idle_2"], "quieto": ["Idle_"], "caminar": ["Walk"], "correr": ["Gallop_"], "galopar": ["Gallop_"],
    "saltar": ["Gallop_Jump", "Jump_ToIdle", "Jump_toIdle"], "comer": ["Eating"], "atacar": ["Attack"],
    "sorpresa": ["Idle_HitReact1"], "asustarse": ["Idle_HitReact2", "Idle_HitReact1"],
    "mirar": ["Idle_2_HeadLow", "Idle_Headlow"], "olfatear": ["Idle_2_HeadLow", "Idle_Headlow"],
    "escuchar": ["Idle_2_"], "sentarse": ["Idle_2_"], "dormir": ["Death"], "echarse": ["Death"], "morir": ["Death"],
    "golpe": ["Attack_Kick", "Attack"], "temblar": ["Idle_HitReact2", "Idle_"],
}
HOLD_END = {"dormir", "echarse", "morir"}  # se quedan en la última pose


def _find_action(actions, key):
    for pref in ACCIONES.get(key, [key]):
        for a in actions:
            if a.name.lower().startswith(pref.lower()):
                return a
    return None


def build_rigged(spec, fps, glb):
    """Importa un animal .glb con esqueleto, lo escala, lo mueve por su ruta y encadena sus animaciones (NLA)."""
    import math as _m

    before = set(bpy.data.objects)
    acts_before = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=glb)
    new = [o for o in bpy.data.objects if o not in before]
    actions = [a for a in bpy.data.actions if a not in acts_before]
    arm = next((o for o in new if o.type == "ARMATURE"), None)
    sueltas = [o for o in new if o is not arm and o.parent is None and o.type == "MESH"]
    new = [o for o in new if o not in sueltas]
    for o in sueltas:  # quitar piezas sueltas que no son del animal
        bpy.data.objects.remove(o, do_unlink=True)
    if arm is None:
        return None
    for o in new:
        if o.type == "MESH":
            o.name = f"rig_{spec.get('nombre', 'animal')}_{o.name}"
            for s in o.material_slots:  # colores más saturados (más llamativos en video corto)
                if s.material and s.material.use_nodes:
                    b = s.material.node_tree.nodes.get("Principled BSDF")
                    if b and "Roughness" in b.inputs:
                        b.inputs["Roughness"].default_value = 0.85
    length = max(arm.dimensions) or 5.0
    root = bpy.data.objects.new(f"animal_{spec.get('nombre', 'x')}", None)
    bpy.context.scene.collection.objects.link(root)
    hop = bpy.data.objects.new(f"hop_{spec.get('nombre', 'x')}", None)  # capa para saltos en arco
    bpy.context.scene.collection.objects.link(hop)
    hop.parent = root
    arm.parent = hop
    arm.rotation_mode = "XYZ"  # el importador usa cuaterniones; sin esto el giro no se aplica
    arm.rotation_euler = (0, 0, _m.pi / 2)  # el modelo mira a -Y; la ruta usa +X como "adelante"
    k = float(spec.get("tam", 3.0)) * U / length
    arm.scale = (k, k, k)

    ruta = spec.get("ruta") or [[0, spec.get("x", 0), spec.get("y", 0)]]
    face = _m.radians(float(spec["rumbo"])) if "rumbo" in spec else float(spec.get("mirar", _m.pi / 4 + 0.5))

    def near(a, ref):
        while a - ref > _m.pi:
            a -= 2 * _m.pi
        while ref - a > _m.pi:
            a += 2 * _m.pi
        return a

    def key_rot(f, a):
        root.rotation_euler = (0, 0, a)
        root.keyframe_insert("rotation_euler", frame=f)

    yaw = face
    key_rot(1, yaw)
    moves = []  # (t0, t1, velocidad)
    for i, pt in enumerate(ruta):
        t, x, y = pt[:3]
        f = int(t * fps) + 1
        root.location = (x * U, y * U, (pt[3] if len(pt) > 3 else spec.get("z", 0)) * U)
        root.keyframe_insert("location", frame=f)
        if i + 1 < len(ruta):
            nt, nx, ny = ruta[i + 1][:3]
            d = _m.hypot(nx - x, ny - y)
            if d > 0.05:
                key_rot(f, yaw)
                yaw = near(_m.atan2(ny - y, nx - x), yaw)
                key_rot(f + max(1, int(0.2 * fps)), yaw)
                key_rot(int(nt * fps) + 1, yaw)
                yaw = near(face, yaw)
                key_rot(int((nt + 0.45) * fps) + 1, yaw)
                moves.append((t, nt, d / max(0.1, nt - t)))
    for fc in _fcurves(root):  # avanzar a velocidad constante (sin patinar al frenar/arrancar)
        if fc.data_path == "location":
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

    # Línea de tiempo de animaciones: movimientos + acciones del guion; lo demás, "idle"
    total = bpy.context.scene.frame_end / fps
    segs = [(t0, t1, "correr" if v > 4.5 else "caminar") for t0, t1, v in moves]
    for a in spec.get("acciones", []):
        segs.append((a["t"], a["t"] + a.get("dur", 1.0), a["tipo"]))
    segs.sort()
    timeline, cur = [], 0.0
    for t0, t1, key in segs:
        if t0 > cur + 0.05:
            timeline.append((cur, t0, "idle"))
        t0 = max(t0, cur)
        if t1 > t0:
            timeline.append((t0, t1, key))
            cur = t1
    if cur < total:
        last = timeline[-1][2] if timeline and timeline[-1][2] in HOLD_END else "idle"
        timeline.append((cur, total + 1, last))
    vari = ["idle", "olfatear", "idle2", "escuchar"]  # quieto mucho rato = aburrido: alternar gestos
    nt, k = [], 0
    for t0, t1, key in timeline:
        if key == "idle" and t1 - t0 > 2.4:
            tt = t0
            while tt < t1 - 0.3:
                te = min(t1, tt + 1.8 + (k % 2) * 0.7)
                nt.append((tt, te, vari[k % len(vari)]))
                tt, k = te, k + 1
        else:
            nt.append((t0, t1, key))
    timeline = nt

    tam = float(spec.get("tam", 3.0))
    for a in spec.get("acciones", []):  # salto de verdad: arco hacia arriba y hacia adelante
        if a["tipo"] != "saltar":
            continue
        t0, d = a["t"], max(0.5, min(1.0, a.get("dur", 0.8)))
        x_prev = hop.location.x
        for k, (u, zz, xx) in enumerate(((0, 0, 0), (0.15, -0.06, 0.05), (0.5, 0.55, 0.5), (0.85, 0.05, 0.95), (1, 0, 1))):
            hop.location = (x_prev + xx * 0.9 * tam * U, 0, zz * tam * U)
            hop.keyframe_insert("location", frame=int((t0 + u * d) * fps) + 1)
    for a in spec.get("acciones", []):  # temblar de frío: sacudidas rápidas del cuerpo
        if a["tipo"] != "temblar":
            continue
        t0, d = a["t"], max(0.6, a.get("dur", 1.5))
        step = max(1, int(fps / 15))
        f0, f1 = int(t0 * fps) + 1, int((t0 + d) * fps) + 1
        hop.rotation_euler = (0, 0, 0)
        hop.keyframe_insert("rotation_euler", frame=f0 - 1)
        for k, f in enumerate(range(f0, f1, step)):
            amp = 0.05 * min(1.0, (f - f0) / (0.2 * fps) + 0.2) * min(1.0, (f1 - f) / (0.25 * fps))
            hop.rotation_euler = (amp * (1 if k % 2 else -1), 0, amp * 0.6 * (1 if k % 3 else -1))
            hop.keyframe_insert("rotation_euler", frame=f)
        hop.rotation_euler = (0, 0, 0)
        hop.keyframe_insert("rotation_euler", frame=f1)
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    track = ad.nla_tracks.new()
    track.name = "guion"
    blend = max(1, int(0.12 * fps))
    for i, (t0, t1, key) in enumerate(timeline):
        act = _find_action(actions, key) or _find_action(actions, "idle")
        if act is None:
            continue
        f0, f1 = int(t0 * fps) + 1, max(int(t0 * fps) + 2, int(t1 * fps) + 1)
        st = track.strips.new(f"{key}_{i}", f0, act)
        if hasattr(st, "action_slot") and getattr(act, "slots", None):
            try:
                st.action_slot = act.slots[0]
            except Exception:  # noqa: BLE001
                pass
        alen = max(1.0, act.frame_range[1] - act.frame_range[0])
        if key in HOLD_END:  # una vez y se queda en la pose final
            st.frame_end = f1
            st.scale = max(1.0, (f1 - f0) / alen) if (f1 - f0) < alen * 1.1 else 1.0
            st.frame_end = f1
        elif key in ("saltar", "atacar", "sorpresa", "asustarse", "golpe"):
            st.scale = max(0.6, min(1.6, (f1 - f0) / alen))
            st.frame_end = f1
        else:
            st.repeat = max(0.1, (f1 - f0) / alen)
            st.frame_end = f1
        st.blend_in = st.blend_out = min(blend, (f1 - f0) // 3)
        st.extrapolation = "HOLD_FORWARD" if i == len(timeline) - 1 else "NOTHING"
    _personalidad(arm, spec, fps, timeline)
    for a in spec.get("acciones", []):  # salto de caricatura: se agacha, se estira en el aire y se aplasta al caer
        if a["tipo"] != "saltar":
            continue
        t0, d = a["t"], max(0.5, min(1.0, a.get("dur", 0.8)))
        for u, (xy, z) in ((-0.05, (1, 1)), (0.12, (1.12, 0.8)), (0.32, (0.9, 1.2)), (0.7, (1, 1)),
                           (0.97, (1.16, 0.78)), (1.2, (0.96, 1.06)), (1.35, (1, 1))):
            hop.scale = (xy, xy, z)
            hop.keyframe_insert("scale", frame=max(1, int((t0 + u * d) * fps) + 1))
    return root


def _personalidad(arm, spec, fps, timeline):
    """Capa de actuación encima de las animaciones: cola que se menea, orejas que se mueven,
    cabeza que se inclina al escuchar y que mira alrededor. Se suma (modo COMBINE) a la animación base."""
    import math as _m
    import random as _r

    from mathutils import Quaternion

    pbs = arm.pose.bones
    if "Head" not in pbs:
        return
    R = _r.Random(hash(spec.get("nombre", "x")) % 1000)
    total = bpy.context.scene.frame_end
    act = bpy.data.actions.new(f"personalidad_{spec.get('nombre', 'x')}")
    ad = arm.animation_data
    ad.action = act

    def seg_at(t):
        for t0, t1, key in timeline:
            if t0 <= t < t1:
                return key, t0, t1
        return "idle", 0, 0

    ears = [n for n in ("Ear1.L", "Ear1.R") if n in pbs]
    tails = [n for n in ("Tail1", "Tail2", "Tail3", "Tail4") if n in pbs]
    twitch = []  # momentos en que una oreja se mueve de golpe
    tt = 0.8
    while tt < total / fps:
        twitch.append((tt, R.choice(ears) if ears else None))
        tt += 1.8 + R.random() * 2.2
    step = 2
    for f in range(1, total + 1, step):
        t = (f - 1) / fps
        key, s0, s1 = seg_at(t)
        happy = key in ("comer",)
        moving = key in ("caminar", "correr")
        # cola: meneo continuo (más rápido y amplio si está contento)
        for i, n in enumerate(tails):
            amp = (0.42 if happy else 0.26) * (1 + i * 0.25)
            ang = amp * _m.sin(t * (9.0 if happy else 4.2) - i * 0.6)
            pbs[n].rotation_quaternion = Quaternion((0, 0, 1), ang)
            pbs[n].keyframe_insert("rotation_quaternion", frame=f, group="personalidad")
        # cabeza: inclinarse al escuchar; mirar alrededor cuando está quieto
        tilt, yaw = 0.0, 0.0
        if key == "escuchar" and s1 > s0:
            k = min(1.0, (t - s0) / 0.35, (s1 - t) / 0.35)
            tilt = 0.65 * max(0.0, k) * (1 if R.random() > -1 else -1)
        elif key == "idle":
            yaw = 0.42 * _m.sin(t * 0.9 + 1.3) * (0.5 + 0.5 * _m.sin(t * 0.37))
        pbs["Head"].rotation_quaternion = Quaternion((0, 1, 0), tilt) @ Quaternion((0, 0, 1), yaw)
        pbs["Head"].keyframe_insert("rotation_quaternion", frame=f, group="personalidad")
        # orejas: tirón rápido de vez en cuando (y ambas atentas al escuchar)
        for n in ears:
            a = 0.0
            for tw, en in twitch:
                if en == n and 0 <= t - tw < 0.3:
                    a = 0.55 * _m.sin(_m.pi * (t - tw) / 0.3)
            if key == "escuchar":
                a += 0.3
            pbs[n].rotation_quaternion = Quaternion((1, 0, 0), a)
            pbs[n].keyframe_insert("rotation_quaternion", frame=f, group="personalidad")
    ad.action = None
    tr = ad.nla_tracks.new()
    tr.name = "personalidad"
    st = tr.strips.new("personalidad", 1, act)
    if hasattr(st, "action_slot") and getattr(act, "slots", None):
        try:
            st.action_slot = act.slots[0]
        except Exception:  # noqa: BLE001
            pass
    st.blend_type = "COMBINE"
    st.extrapolation = "HOLD"


# ------------------------------------------------------------------ escenarios exteriores low-poly
ESCENARIOS = {
    "nieve": {"suelo": "#EEF4FB", "suelo2": "#CFDDEE", "cielo": "#5E9FE0", "horizonte": "#E8F2FF", "arbol": "#2F6B5A", "tronco": "#6B4A35",
              "roca": "#9AA6B8", "copa_nieve": True, "sol": "#FFF3E0", "energia": 3.2},
    "bosque": {"suelo": "#7FB069", "suelo2": "#5E8F4C", "cielo": "#8FD3FF", "arbol": "#2E7D4F", "tronco": "#6B4A35",
               "roca": "#8E8E9A", "sol": "#FFF1D6", "energia": 3.4},
    "pradera": {"suelo": "#A6D36B", "suelo2": "#86B652", "cielo": "#7EC8FF", "arbol": "#3D8B4F", "tronco": "#7A5236",
                "roca": "#A0A0AA", "sol": "#FFF4DA", "energia": 3.6, "pocos_arboles": True},
    "atardecer": {"suelo": "#D9A066", "suelo2": "#B97C45", "cielo": "#FF9E6B", "arbol": "#3B5A40", "tronco": "#5A3A28",
                  "roca": "#8A6F66", "sol": "#FFB37A", "energia": 3.0},
    "noche": {"suelo": "#3B4A6B", "suelo2": "#2C3858", "cielo": "#141C3A", "arbol": "#1F3A3A", "tronco": "#3A2A22",
              "roca": "#4A5570", "sol": "#AFC6FF", "energia": 1.6, "copa_nieve": False},
}


def _vida(o, E, R, size):
    """Lo que hace que el mundo se sienta vivo: pájaros que cruzan el cielo y nubes que se mueven."""
    sc = bpy.context.scene
    fps, fend = sc.render.fps, sc.frame_end
    for g in range(int(o.get("parvadas", 2))):  # parvadas de pájaros en V, aleteando
        lead = bpy.data.objects.new(f"parvada{g}", None)
        sc.collection.objects.link(lead)
        z = (7 + R.random() * 4) * U  # bajitos: que se vean en los planos
        ang0 = R.random() * 6.28
        rad = size * (0.12 + R.random() * 0.1)
        speed = 0.05 + R.random() * 0.03
        for f in range(1, fend + 2, max(1, fps // 2)):
            a = ang0 + speed * f / fps * (1 if g % 2 == 0 else -1)
            lead.location = (math.cos(a) * rad * U, math.sin(a) * rad * U, z + math.sin(f / fps) * 0.4 * U)
            lead.rotation_euler = (0, 0, a + (math.pi / 2 if g % 2 == 0 else -math.pi / 2))
            lead.keyframe_insert("location", frame=f)
            lead.keyframe_insert("rotation_euler", frame=f)
        for k in range(int(o.get("pajaros", 5))):
            side = 1 if k % 2 else -1
            row = (k + 1) // 2
            bird = bpy.data.objects.new(f"pajaro{g}_{k}", None)
            sc.collection.objects.link(bird)
            bird.parent = lead
            bird.location = (-row * 1.1 * U, side * row * 1.0 * U, 0)
            _ico(f"pajaro_cuerpo{g}_{k}", 0.16, (0, 0, 0), "#2B2B35", scale=(2.2, 0.8, 0.8)).parent = bird
            for w_side in (-1, 1):
                bpy.ops.mesh.primitive_cone_add(vertices=3, radius1=0.35 * U, radius2=0, depth=0.9 * U)
                wing = bpy.context.active_object
                wing.name = f"ala{g}_{k}_{w_side}"
                wing.data.materials.append(toon("#3A3A48"))
                wing.parent = bird
                wing.location = (0, w_side * 0.45 * U, 0)
                wing.rotation_euler = (w_side * math.pi / 2, 0, 0)
                wing.scale = (1, 0.25, 1)
                fc = wing.driver_add("rotation_euler", 0)
                fc.driver.type = "SCRIPTED"
                fc.driver.expression = f"{w_side}*(1.5708+sin(frame/2.2+{k:.1f})*0.7)"
    for i in range(int(o.get("nubes", 6))):  # nubes low-poly que se desplazan
        x, y = (R.random() - 0.5) * size * 0.9, (R.random() - 0.5) * size * 0.9
        cl = bpy.data.objects.new(f"nube{i}", None)
        sc.collection.objects.link(cl)
        for j in range(3):
            _ico(f"nube{i}_{j}", 1.4 + R.random(), ((j - 1) * 1.6 * U, 0, R.random() * 0.4 * U), "#FFFFFF",
                 scale=(1.4, 1.0, 0.6), subdiv=1).parent = cl
        cl.location = (x * U, y * U, (24 + R.random() * 6) * U)
        cl.keyframe_insert("location", frame=1)
        cl.location.x += 6 * U * fend / fps / 30
        cl.keyframe_insert("location", frame=fend)


TERRAIN = {"size": None}


def terrain_h(x, y):
    """Altura aproximada del terreno en (x, y) (unidades del mundo): colinas en las orillas."""
    size = TERRAIN["size"]
    if not size:
        return 0.0
    d = math.hypot(x, y) / (size / 2)
    return 0.2 + max(0, d - 0.45) ** 2 * 6


def build_escenario(o):
    """Terreno ondulado low-poly con árboles, rocas y colores con contraste. Centro libre para la acción."""
    import random

    import bmesh

    E = dict(ESCENARIOS.get(o.get("estilo", "bosque"), ESCENARIOS["bosque"]))
    E.update({k: v for k, v in o.items() if k in E})
    R = random.Random(int(o.get("semilla", 7)))
    size = float(o.get("tam", 60))
    TERRAIN["size"] = size
    # suelo: rejilla con ondulaciones suaves (facetado)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=28, y_segments=28, size=size * U / 2)
    for v in bm.verts:
        d = math.hypot(v.co.x, v.co.y) / (size * U / 2)
        v.co.z = (R.random() - 0.5) * 0.35 * U + max(0, d - 0.45) ** 2 * 6 * U  # bordes suben = colinas
    me = bpy.data.meshes.new("terreno")
    bm.to_mesh(me)
    bm.free()
    ground = bpy.data.objects.new("floor_terreno", me)
    bpy.context.scene.collection.objects.link(ground)
    ground.data.materials.append(toon(E["suelo"]))
    ground.data.materials.append(toon(E["suelo2"]))
    for i, p in enumerate(ground.data.polygons):
        p.material_index = 1 if R.random() < 0.25 else 0
    # árboles (pinos de 3 conos) y rocas, fuera del claro central
    n_trees = int(o.get("arboles", 10 if E.get("pocos_arboles") else min(120, 34 * (size / 60) ** 2)))  # densidad pareja
    clear = float(o.get("claro", 20))  # claro grande: la cámara nunca queda detrás de un árbol
    placed = 0
    while placed < n_trees:
        x, y = (R.random() - 0.5) * size * 0.85, (R.random() - 0.5) * size * 0.85
        if math.hypot(x, y) < clear or any(math.hypot(x - lx, y - ly) < lr for lx, ly, lr in o.get("_libres", [])):
            continue
        s = 0.8 + R.random() * 0.9
        base = bpy.data.objects.new(f"arbol{placed}", None)  # pivote en la base: el árbol se mece con el viento
        bpy.context.scene.collection.objects.link(base)
        base.location = (x * U, y * U, 0)
        cylinder(f"tronco{placed}", x, y, 0, 0.25 * s, 1.0 * s, E["tronco"], verts=6)
        tr = bpy.context.active_object
        parts = [tr] if tr and tr.name.startswith("tronco") else []
        for j in range(3):
            bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=(1.6 - j * 0.4) * s * U, radius2=0,
                                            depth=1.7 * s * U, location=(x * U, y * U, (1.4 + j * 0.85) * s * U))
            c = bpy.context.active_object
            c.name = f"pino{placed}_{j}"
            c.rotation_euler = (0, 0, R.random() * 6.28)
            c.data.materials.append(toon("#F4F8FF" if (E.get("copa_nieve") and j == 2) else E["arbol"]))
            parts.append(c)
        from mathutils import Matrix

        for c in parts:  # misma posición, ahora relativa a la base del árbol
            loc = c.location.copy()
            c.parent = base
            c.matrix_parent_inverse = Matrix.Identity(4)
            c.location = loc - base.location
        ph = R.random() * 6.28
        for axis, amp, sp in ((0, 0.06, 19.0), (1, 0.035, 27.0)):  # vaivén suave (expresión simple: sin Python)
            fc = base.driver_add("rotation_euler", axis)
            fc.driver.type = "SCRIPTED"
            fc.driver.expression = f"sin(frame/{sp + R.random() * 6:.1f}+{ph:.2f})*{amp}"
        placed += 1
    for i in range(int(o.get("rocas", 14))):
        x, y = (R.random() - 0.5) * size * 0.8, (R.random() - 0.5) * size * 0.8
        if math.hypot(x, y) < clear * 0.7 or any(math.hypot(x - lx, y - ly) < lr for lx, ly, lr in o.get("_libres", [])):
            continue
        r = 0.4 + R.random() * 0.9
        _ico(f"roca{i}", r, (x * U, y * U, r * 0.25 * U), E["roca"], scale=(1.3, 1.0, 0.65), subdiv=1)
    _vida(o, E, R, size)
    # cielo y luz del escenario
    sc = bpy.context.scene
    world = bpy.data.worlds.new("cielo")
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes["Background"]
    bg.inputs[1].default_value = 1.0
    try:  # degradado: horizonte claro -> cielo intenso arriba
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = hexcol(E.get("horizonte", "#F4F8FF"))
        ramp.color_ramp.elements[1].position = 0.45
        ramp.color_ramp.elements[1].color = hexcol(E["cielo"])
        nt.links.new(ramp.outputs["Color"], bg.inputs[0])
    except Exception:  # noqa: BLE001
        bg.inputs[0].default_value = hexcol(E["cielo"])
    sc.world = world
    for attr, val in (("use_gtao", True), ("gtao_distance", 1.2), ("use_soft_shadows", True)):  # EEVEE 4.x
        try:
            setattr(sc.eevee, attr, val)
        except Exception:  # noqa: BLE001
            pass
    sun = bpy.data.objects.new("sol", bpy.data.lights.new("sol", "SUN"))
    sun.data.energy = E["energia"]
    sun.data.color = hexcol(E["sol"])[:3]
    sun.data.angle = math.radians(8)  # sombras más definidas = más volumen
    sun.rotation_euler = (math.radians(58), 0, math.radians(-40))  # sol más bajo: sombras largas, más volumen
    sc.collection.objects.link(sun)
    rim = bpy.data.objects.new("contraluz", bpy.data.lights.new("contraluz", "SUN"))  # luz de borde (recorta la silueta)
    rim.data.energy = E["energia"] * 0.45
    rim.data.color = (0.75, 0.85, 1.0)
    rim.rotation_euler = (math.radians(70), 0, math.radians(150))
    sc.collection.objects.link(rim)
    return E


# ------------------------------------------------------------------ cámara de cine (perspectiva, cortes por frase)
PLANOS = {  # distancia (en "largos de animal"), altura en grados, lente mm, f-stop
    "general": (2.3, 20, 35, 11.0), "medio": (2.0, 12, 50, 5.6), "primer": (1.7, 7, 85, 4.0),
    "contrapicado": (1.6, -4, 28, 5.6), "picado": (2.6, 40, 40, 8.0), "detalle": (1.2, 5, 100, 3.2),
}
AUTO_PLANOS = ["general", "primer", "medio", "contrapicado", "primer", "medio", "picado"]


def setup_camera_cine(scene, beats, anchors, fps, rutas, tams, face_of=None):
    import math as _m

    face_of = face_of or {}

    cam_data = bpy.data.cameras.new("cam")
    cam_data.dof.use_dof = True
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = bpy.data.objects.new("target", None)
    scene.collection.objects.link(target)
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis, con.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
    cam_data.dof.focus_object = target

    def tpos(ref, t, plano="medio"):
        hop = bpy.data.objects.get(f"hop_{ref}") if isinstance(ref, str) else None
        if hop is not None:  # posición REAL del animal (incluye saltos), evaluada en ese cuadro
            scene.frame_set(int(t * fps) + 1)
            w = hop.matrix_world
            alto = 0.42 if plano in ("primer", "detalle") else 0.3
            fwd = 0.25 * tams.get(ref, 3) if plano in ("primer", "detalle") else 0
            return w.translation + w.to_3x3() @ Vector((fwd * U, 0, alto * tams.get(ref, 3) * U))
        if isinstance(ref, str) and ref in rutas:
            x, y, z = ruta_pos(rutas[ref], t)
            alto = 0.42 if plano in ("primer", "detalle") else 0.3  # primer plano: a la cabeza
            fwd = 0.25 * tams.get(ref, 3) if plano in ("primer", "detalle") else 0
            a = yaw_at(rutas[ref], t)
            return Vector(((x + _m.cos(a) * fwd) * U, (y + _m.sin(a) * fwd) * U, (z + alto * tams.get(ref, 3)) * U))
        x, y, z = cam_target(ref, anchors)
        return Vector((x * U, y * U, z * U))

    # Cada frase puede venir partida en sub-tomas (≤3 s) con otra cámara: "tomas": [{"t0", "t1", "plano", "angulo", "zoom"}]
    takes = [(i, dict(b, t0=tk["t0"], t1=tk["t1"]), tk) for i, b in enumerate(beats)
             for tk in (b.get("tomas") or [{"t0": b["t0"], "t1": b["t1"]}])]
    for i, b, tk in takes:
        cm = dict(b.get("camara") or {}, **{k: tk[k] for k in ("plano", "angulo", "zoom", "dist") if k in tk})
        plano = cm.get("plano") or AUTO_PLANOS[i % len(AUTO_PLANOS)]
        dist, elev, lens, fstop = PLANOS.get(plano, PLANOS["medio"])
        ref = cm.get("ver") or (next(iter(rutas)) if rutas else None)
        size = tams.get(ref, 3.0) if isinstance(ref, str) else 3.0
        rel = _m.radians(cm.get("angulo", [40, -35, 60, -50, 20, -60, 35][i % 7]))  # lado distinto en cada corte
        mid = (b["t0"] + b["t1"]) / 2
        az = (yaw_at(rutas[ref], mid, face_of.get(ref, math.pi / 4 + 0.5)) if isinstance(ref, str) and ref in rutas
              else _m.radians(45)) + rel
        if "azimut" in cm:  # ángulo fijo (p.ej. -90 = de frente a un corte de nieve)
            az = _m.radians(float(cm["azimut"]))
        d = dist * size * U * (1.6 if plano == "general" else 1.0) * (1 + (1 - float(cm.get("zoom", 1))) * 0.6)
        if "dist" in cm:
            d = float(cm["dist"]) * U
        f0, f1 = int(b["t0"] * fps) + 1, int(b["t1"] * fps)
        n = max(2, int((b["t1"] - b["t0"]) / 0.25))
        for k in range(n + 1):  # sigue al objetivo y hace un "dolly in" lento (8%)
            t = b["t0"] + (b["t1"] - b["t0"]) * k / n
            f = min(f1, int(t * fps) + 1)
            p = tpos(ref, t, plano)
            dd = d * (1 - 0.08 * k / n)
            off = Vector((_m.cos(az) * _m.cos(_m.radians(elev)), _m.sin(az) * _m.cos(_m.radians(elev)),
                          _m.sin(_m.radians(elev)))) * dd
            # la cámara se pone del lado hacia donde mira el animal (se le ve la cara)
            target.location = p
            cam.location = p + off + Vector((0, 0, 0.6 * U if elev < 0 else 0))
            gz = terrain_h(cam.location.x / U, cam.location.y / U) * U + 0.7 * U  # nunca bajo el suelo
            if cam.location.z < gz:
                cam.location.z = gz
            target.keyframe_insert("location", frame=f)
            cam.keyframe_insert("location", frame=f)
        cam_data.lens = lens
        cam_data.keyframe_insert("lens", frame=f0)
        cam_data.dof.aperture_fstop = fstop
        cam_data.dof.keyframe_insert("aperture_fstop", frame=f0)
    for o in (cam, target):  # dentro de cada frase: movimiento continuo
        for fc in _fcurves(o):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    for fc in _fcurves_data(cam_data):  # lente y desenfoque cambian de golpe en el corte
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
    return cam


def _fcurves_data(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    if hasattr(ad.action, "fcurves"):
        try:
            return list(ad.action.fcurves)
        except Exception:  # noqa: BLE001
            pass
    out = []
    try:
        for layer in ad.action.layers:
            for strip in layer.strips:
                cb = strip.channelbag(ad.action_slot) if ad.action_slot else None
                if cb:
                    out += list(cb.fcurves)
    except Exception:  # noqa: BLE001
        pass
    return out


def _cut_jumps(cam, target, beats, fps):
    """Corte seco: el último cuadro de cada frase conserva su encuadre y el siguiente salta al nuevo."""
    for b in beats[1:]:
        f = int(b["t0"] * fps)
        for o in (cam, target):
            for fc in _fcurves(o):
                if fc.data_path != "location":
                    continue
                for kp in fc.keyframe_points:
                    if int(kp.co[0]) == f + 1:
                        kp.interpolation = "LINEAR"
                # insertar clave "constante" justo antes del corte
                v = fc.evaluate(f)
                kp = fc.keyframe_points.insert(f, v)
                kp.interpolation = "CONSTANT"


# ------------------------------------------------------------------ sets para ilustrar lo que dice la voz
def build_corte_nieve(o, fps):
    """Corte transversal de la nieve: se ven los túneles y los ratones corriendo por dentro.
    La cámara lo mira de frente (desde -Y). {"tipo": "corte_nieve", "x", "y", "ancho": 12, "alto": 4, "ratones": 2}"""
    x0, y0 = float(o.get("x", 40)), float(o.get("y", 0))
    W, H, D = float(o.get("ancho", 12)), float(o.get("alto", 4)), float(o.get("fondo", 5))
    cube("corte_tierra", x0 - W / 2, y0, -1.6, W, D, 1.6, "#6B4A35", bevel=0)
    cube("corte_nieve", x0 - W / 2, y0, 0, W, D, H, "#F2F7FC", bevel=0)
    cube("corte_cara", x0 - W / 2, y0 - 0.03, 0, W, 0.04, H, "#CFE2F4", bevel=0)  # cara cortada (azulita)
    for i in range(5):  # capas de nieve (líneas)
        cube(f"corte_capa{i}", x0 - W / 2, y0 - 0.05, 0.4 + i * 0.7, W, 0.03, 0.05, "#B9D1EA", bevel=0)
    tz = float(o.get("tunel_z", 1.1))
    # túnel: franja oscura con extremos redondeados (como una cueva alargada vista de lado)
    cube("tunel", x0 - W * 0.42, y0 - 0.07, tz - 0.62, W * 0.84, 0.03, 1.24, "#7E9DBF", bevel=0)
    total = bpy.context.scene.frame_end / fps
    for k in range(int(o.get("ratones", 2))):  # ratones que corren de un lado al otro del túnel
        ruta, t, side = [], 0.0, 1 if k % 2 == 0 else -1
        xa, xb = x0 - W * 0.38, x0 + W * 0.38
        pos = xa + (xb - xa) * (0.25 + 0.5 * k)
        while t < total + 2:
            ruta.append([t, pos, y0 - 0.45, tz - 0.55])
            tgt = xb if side > 0 else xa
            dt = abs(tgt - pos) / (3.2 + k * 0.8)
            t += dt
            pos, side = tgt, -side
            ruta.append([t, pos, y0 - 0.45, tz - 0.55])
            t += 0.5 + 0.3 * k  # se detiene, olfatea
        build_animal({"especie": "raton", "ruta": ruta, "mirar_camara": False}, fps)


def build_rosa(o, fps):
    """Rosa de los vientos 3D sobre el suelo: N/E/S/O y la dirección resaltada (p.ej. "NE") brillando.
    N = +Y del mundo. {"tipo": "rosa", "x", "y", "r": 3, "resaltar": "NE", "aparece": seg}"""
    x0, y0, r = float(o.get("x", 0)), float(o.get("y", 0)), float(o.get("r", 3))
    root = bpy.data.objects.new("rosa", None)
    bpy.context.scene.collection.objects.link(root)
    root.location = (x0 * U, y0 * U, 0.05 * U)

    def child(obj):
        obj.parent = root
        return obj

    bpy.ops.mesh.primitive_torus_add(major_radius=r * U, minor_radius=0.06 * U, major_segments=48,
                                     location=(0, 0, 0))
    ring = child(bpy.context.active_object)
    ring.data.materials.append(toon("#1E2A44"))
    ang = {"N": 90, "NE": 45, "E": 0, "SE": -45, "S": -90, "SW": -135, "SO": -135, "W": 180, "O": 180,
           "NW": 135, "NO": 135}
    hi = str(o.get("resaltar", "")).upper()
    for name, deg in (("N", 90), ("E", 0), ("S", -90), ("W", 180), ("NE", 45), ("SE", -45), ("SW", -135), ("NW", 135)):
        main = len(name) == 1
        L = r * (1.0 if main else 0.65)
        glow = hi and ang.get(hi) == deg
        col = "#FFD60A" if glow else ("#C0392B" if name == "N" else "#2C3E66")
        bpy.ops.mesh.primitive_cone_add(vertices=3, radius1=(0.35 if main else 0.22) * r / 3 * U, radius2=0,
                                        depth=L * U, location=(0, 0, 0))
        arr = child(bpy.context.active_object)
        arr.rotation_euler = (0, math.pi / 2, math.radians(deg))
        arr.scale = (0.25, 1, 1)
        arr.location = (math.cos(math.radians(deg)) * L / 2 * U, math.sin(math.radians(deg)) * L / 2 * U, 0)
        m = toon(col)
        if glow:  # brillo propio (se ve aunque haya sombra)
            m = bpy.data.materials.new("brillo_rosa")
            m.use_nodes = True
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            bsdf.inputs["Base Color"].default_value = hexcol(col)
            for key in ("Emission Color", "Emission"):
                if key in bsdf.inputs:
                    bsdf.inputs[key].default_value = hexcol(col)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 2.5
        arr.data.materials.append(m)
        if main or glow:  # letras grandes acostadas en el suelo
            txt = bpy.data.curves.new(f"letra_{name}", "FONT")
            txt.body = {"W": "W"}.get(name, name)
            txt.size = (0.9 if main else 0.6) * r / 3 * U * 1.6
            txt.align_x, txt.align_y = "CENTER", "CENTER"
            txt.extrude = 0.04 * U
            to = bpy.data.objects.new(f"letra_{name}", txt)
            bpy.context.scene.collection.objects.link(to)
            child(to)
            rr = (L + 0.7 * r / 3) * U
            to.location = (math.cos(math.radians(deg)) * rr, math.sin(math.radians(deg)) * rr, 0.02 * U)
            to.data.materials.append(toon("#FFD60A" if glow else ("#C0392B" if name == "N" else "#1E2A44")))
    t_on = o.get("aparece")
    if t_on is not None:  # aparece con rebote cuando la voz lo menciona
        f = int(float(t_on) * fps) + 1
        for ff, sc in ((1, 0.001), (f, 0.001), (f + int(0.25 * fps), 1.15), (f + int(0.4 * fps), 1.0)):
            root.scale = (sc, sc, sc)
            root.keyframe_insert("scale", frame=max(1, ff))
        root.rotation_euler = (0, 0, -0.6)
        root.keyframe_insert("rotation_euler", frame=max(1, f))
        root.rotation_euler = (0, 0, 0)
        root.keyframe_insert("rotation_euler", frame=f + int(0.5 * fps))
    t_off = o.get("desaparece")
    if t_off is not None:  # se va al terminar su frase (si no, estorba en los planos siguientes)
        f = int(float(t_off) * fps) + 1
        for ff, sc in ((f, 1.0), (f + int(0.3 * fps), 0.001)):
            root.scale = (sc, sc, sc)
            root.keyframe_insert("scale", frame=ff)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    job = json.load(open(args[0], encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    fps = int(job.get("fps", 30))
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = int(round(job["total"] * fps))
    scene.render.resolution_x, scene.render.resolution_y = int(job.get("w", 1080)), int(job.get("h", 1920))
    scene.render.resolution_percentage = int(job.get("percent", 100))

    anchors = {}
    for o in job["mundo"]:
        if o.get("tipo") == "animal" and o.get("ruta") and "x" not in o:
            r = o["ruta"]
            o = dict(o, x=r[-1][1] - 1, y=r[-1][2] - 1, w=2, d=2, h=1)
        if o.get("nombre"):
            anchors[o["nombre"]] = (o.get("x", 0) + o.get("w", 2) / 2, o.get("y", 0) + o.get("d", 2) / 2,
                                    o.get("z", 0) + o.get("h", 1))
    build(job["mundo"])
    exterior = any(o.get("tipo") == "escenario" for o in job["mundo"])
    if exterior:
        _post_look(scene, job)
    else:
        _room_light(scene)

    # Contorno de caricatura: "hull" (tarjeta gráfica, rápido; por defecto) o "freestyle" (procesador, lento)
    if job.get("contorno", "hull") == "freestyle":
        try:
            _freestyle(scene, job)
        except Exception as e:  # noqa: BLE001
            print("Aviso: sin contorno Freestyle:", e)
    else:
        hull_outlines(float(job.get("grosor", 0.035)))

    rutas = {o["nombre"]: o["ruta"] for o in job["mundo"] if o.get("tipo") == "animal" and o.get("nombre") and o.get("ruta")}
    if exterior or job.get("cine"):
        tams = {o["nombre"]: float(o.get("tam", 3.0)) for o in job["mundo"] if o.get("tipo") == "animal" and o.get("nombre")}
        face_of = {o["nombre"]: math.radians(float(o["rumbo"])) for o in job["mundo"]
                   if o.get("tipo") == "animal" and o.get("nombre") and "rumbo" in o}
        setup_camera_cine(scene, job["beats"], anchors, fps, rutas, tams, face_of)
    else:
        setup_camera(scene, job["beats"], anchors, fps, rutas)
    _render_setup(scene, job)


def _room_light(scene):
    """Luz del cuarto (estilo diorama): sol suave + cielo claro."""
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.data.angle = math.radians(25)
    sun.rotation_euler = (math.radians(50), 0, math.radians(35))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = hexcol("#EEF3F8")
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.85
    scene.world = world
    _post_look(scene, {})


def _post_look(scene, job):
    scene.view_settings.view_transform = "Standard"  # colores planos, sin "filmic"
    looks = [i.identifier for i in scene.view_settings.bl_rna.properties["look"].enum_items]
    want = "High Contrast" if job.get("contraste", True) and "High Contrast" in looks else "Medium High Contrast"
    scene.view_settings.look = want if want in looks else "None"
    try:  # brillo suave en EEVEE 4.x (bloom); en 5.x se ignora si no existe
        scene.eevee.use_bloom = True
    except Exception:  # noqa: BLE001
        pass


def _freestyle(scene, job):
    scene.render.use_freestyle = True
    scene.render.line_thickness_mode = "ABSOLUTE"
    scene.render.line_thickness = float(job.get("linea", 2.2))
    ls = scene.view_layers[0].freestyle_settings.linesets[0] if scene.view_layers[0].freestyle_settings.linesets \
        else scene.view_layers[0].freestyle_settings.linesets.new("lines")
    ls.select_by_visibility = True
    ls.select_silhouette = ls.select_border = ls.select_crease = True
    if ls.linestyle is None:
        ls.linestyle = bpy.data.linestyles.new("caricatura")
    ls.linestyle.color = OUTLINE[:3]
    ls.linestyle.thickness = float(job.get("linea", 2.2))


def _render_setup(scene, job):
    eng = job.get("engine", "auto")
    if eng in ("auto", "EEVEE"):
        try:
            names = [i.identifier for i in scene.render.bl_rna.properties["engine"].enum_items]
            scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in names else "BLENDER_EEVEE"
            scene.eevee.taa_render_samples = int(job.get("samples", 16))
        except Exception:  # noqa: BLE001
            eng = "CYCLES"
    if eng == "CYCLES":
        scene.render.engine = "CYCLES"
        scene.render.use_persistent_data = True  # no reconstruir la escena en cada cuadro (mucho más rápido)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.samples = int(job.get("samples", 16))
        scene.cycles.use_denoising = True
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dev in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = dev
                prefs.get_devices()
                if any(d.type == dev for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = d.type == dev  # solo la tarjeta gráfica (la CPU la frena)
                    scene.cycles.device = "GPU"
                    print("Cycles usando GPU:", dev, [d.name for d in prefs.devices if d.use])
                    break
            except Exception:  # noqa: BLE001
                continue

    # Proyección de puntos (etiquetas, reglas, emojis) a la pantalla, frame a frame
    from bpy_extras.object_utils import world_to_camera_view

    pts = job.get("puntos", {})
    proj = {}
    heads = [o for o in bpy.data.objects if o.name.startswith("hop_") and any(c.type == "ARMATURE" for c in o.children)]
    tams_px = {f"hop_{o['nombre']}": float(o.get("tam", 3)) for o in job["mundo"] if o.get("tipo") == "animal" and o.get("nombre")}
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        row = {}
        for pid, (x, y, z) in pts.items():
            co = world_to_camera_view(scene, scene.camera, Vector((x * U, y * U, z * U)))
            row[pid] = (co.x, 1 - co.y)
        proj[f] = row
        for hop in heads:  # cabeza y cuerpo del animal en pantalla (para íconos, ondas, reflector)
            tam = tams_px.get(hop.name, 3)
            m3 = hop.matrix_world.to_3x3()  # +X local = hacia donde mira el animal
            hw = hop.matrix_world.translation + m3 @ Vector((0.38 * tam * U, 0, 0.5 * tam * U))
            bw = hop.matrix_world.translation + Vector((0, 0, 0.3 * tam * U))
            nm = hop.name[4:]
            gw = Vector((hop.matrix_world.translation.x, hop.matrix_world.translation.y, 0))
            for key, co3 in ((f"an_{nm}", hw), (f"ab_{nm}", bw), (f"ap_{nm}", gw)):
                co = world_to_camera_view(scene, scene.camera, co3)
                row[key] = (co.x, 1 - co.y)
        if scene.camera.data.type == "ORTHO":
            scale = scene.camera.data.ortho_scale
            proj[f]["_unit_px"] = (U / scale) * scene.render.resolution_x
        else:  # perspectiva: píxeles por unidad a la distancia del objetivo
            tgt = bpy.data.objects.get("target")
            dist = (scene.camera.matrix_world.translation - tgt.matrix_world.translation).length if tgt else 10
            fov_w = 2 * dist * math.tan(scene.camera.data.angle_x / 2) if scene.camera.data.sensor_fit != "VERTICAL" \
                else 2 * dist * math.tan(scene.camera.data.angle / 2) * scene.render.resolution_x / scene.render.resolution_y
            proj[f]["_unit_px"] = U / max(fov_w, 1e-3) * scene.render.resolution_x
    json.dump(proj, open(job["anchors_out"], "w", encoding="utf-8"))

    scene.render.filepath = job["out_dir"].rstrip("/") + "/f_"
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(animation=True)
    import os as _os

    sys.stdout.flush()
    _os._exit(0)  # salir sin la limpieza de Blender (a veces se cae al liberar memoria)


if __name__ == "__main__":
    main()
