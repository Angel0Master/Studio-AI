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
        elif t == "animal":
            build_animal(o, bpy.context.scene.render.fps)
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
    body = _ico("body", 0.5, (0, 0, 0), col, scale=(bl, bw, bh))
    body.parent = root
    body.location = (0, 0, (leg + bh * 0.4) * U)
    belly = _ico("belly", 0.42, (0, 0, 0), sp["belly"], scale=(bl * 0.8, bw * 0.75, bh * 0.6))
    belly.parent = body
    belly.location = (0, 0, -0.08 * U)
    hr = sp["head"]
    head = _ico("head", hr, (0, 0, 0), col, subdiv=1)
    head.parent = root
    head.location = ((bl * 0.5 + hr * 0.45) * U, 0, (leg + bh * 0.9) * U)
    if sp["snout"]:
        sn = _ico("snout", sp["snout"], (0, 0, 0), sp["belly"], scale=(1.3, 1, 0.8))
        sn.parent = head
        sn.location = (hr * 0.85 * U, 0, -hr * 0.2 * U)
    for side in (-1, 1):  # ojos grandes con brillo (lectura de caricatura)
        e = _ico("eye", 0.14, (0, 0, 0), "#1E1B2E", subdiv=2)
        e.parent = head
        e.location = (hr * 0.8 * U, side * hr * 0.4 * U, hr * 0.15 * U)
        hl = _ico("eye_hl", 0.05, (0, 0, 0), "#FFFFFF", subdiv=1)
        hl.parent = e
        hl.location = (0.1 * U, 0.03 * U, 0.06 * U)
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
        lg = _part(f"leg{i}", 6, 0.18, leg + 0.1, col, (lx * U, ly * U, (leg + 0.05) * U), root)
        legs.append(lg)
    tail = _part("tail", 6, 0.11, sp["tail"] * 0.55, col, (-bl * 0.48 * U, 0, (leg + bh * 0.55) * U), root)
    tail.rotation_euler = (0, -2.1, 0)  # cola hacia atrás y arriba, en 2 segmentos (curva)
    tip = _part("tail_tip", 6, 0.1, sp["tail"] * 0.5, col, (0, 0, -sp["tail"] * 0.55 * U), tail)
    tip.rotation_euler = (0, 0.7, 0)

    # Ruta: [[t, x, y], ...] -> camina entre puntos (patas, cola y cabeza animadas)
    ruta = spec.get("ruta") or [[0, spec.get("x", 7), spec.get("y", 7)]]
    import math as _m

    for k, (t, x, y) in enumerate(ruta):
        f = int(t * fps) + 1
        root.location = (x * U, y * U, spec.get("z", 0) * U)
        if k + 1 < len(ruta):
            nx, ny = ruta[k + 1][1], ruta[k + 1][2]
            root.rotation_euler = (0, 0, _m.atan2(ny - y, nx - x))
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
    t_end = ruta[-1][0] + 30
    step = max(1, int(fps * 0.14))
    walking = len(ruta) > 1
    for f in range(1, int(t_end * fps), step):
        t = (f - 1) / fps
        moving = walking and ruta[0][0] <= t <= ruta[-1][0]
        a = 0.55 * _m.sin(t * 13) if moving else 0.0
        for i, lg in enumerate(legs):
            lg.rotation_euler = (0, a if i in (0, 3) else -a, 0)
            lg.keyframe_insert("rotation_euler", frame=f)
        tail.rotation_euler = (0.35 * _m.sin(t * 4), -2.3, 0)
        tail.keyframe_insert("rotation_euler", frame=f)
        head.location.z = (leg + bh * 0.9) * U + (0.03 * U * _m.sin(t * 13) if moving else 0)
        head.keyframe_insert("location", frame=f)
    return root


# ------------------------------------------------------------------ cámara
def cam_target(ref, anchors):
    if isinstance(ref, str):
        return anchors.get(ref, (7, 7, 0))
    if isinstance(ref, list) and len(ref) >= 2:
        return (ref[0], ref[1], ref[2] if len(ref) > 2 else 0)
    return (7, 7, 0)


def setup_camera(scene, beats, anchors, fps):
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
        prev = (pos, scale * 0.97)
    for fc in (cam.animation_data.action.fcurves if cam.animation_data else []):
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
    return cam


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
            o = dict(o, x=(r[0][1] + r[-1][1]) / 2 - 1, y=(r[0][2] + r[-1][2]) / 2 - 1, w=2, d=2, h=1)
        if o.get("nombre"):
            anchors[o["nombre"]] = (o.get("x", 0) + o.get("w", 2) / 2, o.get("y", 0) + o.get("d", 2) / 2,
                                    o.get("z", 0) + o.get("h", 1))
    build(job["mundo"])

    # Luz: sol suave + cielo claro (sombras suaves, look de caricatura)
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
    scene.view_settings.view_transform = "Standard"  # colores planos, sin "filmic"
    scene.view_settings.look = "Medium High Contrast" if "Medium High Contrast" in [
        i.identifier for i in scene.view_settings.bl_rna.properties["look"].enum_items] else "None"

    # Contorno de caricatura (Freestyle)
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

    setup_camera(scene, job["beats"], anchors, fps)

    eng = job.get("engine", "auto")
    if eng in ("auto", "EEVEE"):
        try:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
            scene.eevee.taa_render_samples = int(job.get("samples", 16))
        except Exception:  # noqa: BLE001
            eng = "CYCLES"
    if eng == "CYCLES":
        scene.render.engine = "CYCLES"
        scene.cycles.samples = int(job.get("samples", 16))
        scene.cycles.use_denoising = True
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dev in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = dev
                prefs.get_devices()
                if any(d.type == dev for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = True
                    scene.cycles.device = "GPU"
                    break
            except Exception:  # noqa: BLE001
                continue

    # Proyección de puntos (etiquetas, reglas, emojis) a la pantalla, frame a frame
    from bpy_extras.object_utils import world_to_camera_view

    pts = job.get("puntos", {})
    proj = {}
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        row = {}
        for pid, (x, y, z) in pts.items():
            co = world_to_camera_view(scene, scene.camera, Vector((x * U, y * U, z * U)))
            row[pid] = (co.x, 1 - co.y)
        proj[f] = row
        scale = scene.camera.data.ortho_scale
        proj[f]["_unit_px"] = (U / scale) * scene.render.resolution_x
    json.dump(proj, open(job["anchors_out"], "w"))

    scene.render.filepath = job["out_dir"].rstrip("/") + "/f_"
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
