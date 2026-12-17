"""Se ejecuta DENTRO de Blender:  blender -b -P blender_shots.py -- job.json

Renderiza una lista de TOMAS 3D cortas (1-3 s). Cada toma es una escena nueva con:
- objetos: modelos 3D procedurales reales (modelos3d.py); sin planos ni billboards,
- una plantilla de acción (aparecer, caer en la olla, cortar, crecer, explotar, chocar, proceso, abrir por dentro,
  comparar, cifra 3D, lluvia, órbita, planeta, cocina),
- cámara viva (órbita, travelling, grúa, barrido de entrada/salida con desenfoque de movimiento, temblor en impactos).
Los tiempos de cada acción llegan desde fuera (el momento exacto en que la voz dice la palabra).
Salida: <out_dir>/shot_XX/f_0001.png ...
"""
import json
import math
import os
import random
import re
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _opcional(nombre):
    """Cada módulo por separado: si falta uno (p. ej. 'historia'), los demás siguen activos."""
    try:
        return __import__(nombre)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return None


# modelos 3D procedurales + actores 3D con esqueleto, sets cinematográficos y shader NPR toon
catalogo, historia, modelos3d, sets3d, anatomia3d, toon_fx = (_opcional(n) for n in (
    "catalogo", "historia", "modelos3d", "sets3d", "anatomia3d", "toon_fx"))

# ------------------------------------------------------------------ utilidades


def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgba(h, a=1.0):
    h = h.lstrip("#")
    return (_lin(int(h[0:2], 16) / 255), _lin(int(h[2:4], 16) / 255), _lin(int(h[4:6], 16) / 255), a)


def c01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def e_out(x):
    x = c01(x)
    return 1 - (1 - x) ** 3


def e_in(x):
    x = c01(x)
    return x ** 3


def e_io(x):
    x = c01(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def e_back(x, s=1.9):
    x = c01(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def e_bounce(x):
    x = c01(x)
    n, d = 7.5625, 2.75
    if x < 1 / d:
        return n * x * x
    if x < 2 / d:
        x -= 1.5 / d
        return n * x * x + 0.75
    if x < 2.5 / d:
        x -= 2.25 / d
        return n * x * x + 0.9375
    x -= 2.625 / d
    return n * x * x + 0.984375


def lerp(a, b, k):
    return a + (b - a) * k


def vlerp(a, b, k):
    return Vector(a).lerp(Vector(b), k)


def spread(n, gap):
    return [(i - (n - 1) / 2) * gap for i in range(n)]


PALETAS = [("#FFD9A8", "#FF6B35"), ("#BDE0FE", "#3A86FF"), ("#CDEAC0", "#2D6A4F"), ("#FFC8DD", "#C9184A"),
           ("#E0C3FC", "#7B2CBF"), ("#FFF3B0", "#E09F3E"), ("#B8F2E6", "#0F7173"), ("#FFD6A5", "#D62828")]

_MATS = {}
LUZ = [1.0, 1.0]  # multiplicador de luces / cielo (según la transformación de color)


def pmat(color, rough=0.55, metal=0.0, emit=0.0, alpha=1.0, name=None):
    key = (color, rough, metal, emit, alpha)
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new(name or f"m{len(_MATS)}")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = rgba(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = rgba(color)
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "DITHERED"
    m.diffuse_color = rgba(color)
    _MATS[key] = m
    return m


def img_mat(path, emit=0.45):
    key = ("img", path, emit)
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new("img")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    tex.interpolation = "Cubic"
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = emit
    b.inputs["Roughness"].default_value = 0.55
    m.surface_render_method = "DITHERED"
    try:
        m.use_transparent_shadow = True
    except Exception:  # noqa: BLE001
        pass
    _MATS[key] = m
    return m


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def empty(name, loc=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None))
    e.location = loc
    return e


_MESHES = {}


def ico_mesh(r=1.0, sub=2):
    key = ("ico", r, sub)
    if key not in _MESHES:
        me = bpy.data.meshes.new("ico")
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        _MESHES[key] = me
    return _MESHES[key]


def ball(name, mat, r=1.0, loc=(0, 0, 0), sub=2):
    me = ico_mesh(1.0, sub)
    if len(me.materials) == 0:
        me.materials.append(None)
    ob = link(bpy.data.objects.new(name, me))
    ob.location = loc
    ob.scale = (r, r, r)
    ob.material_slots[0].link = "OBJECT"  # material por objeto (la malla se comparte)
    ob.material_slots[0].material = mat
    return ob


def cone_mesh(name, r1, r2, depth, seg=48, open_top=False, cap=True):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=depth)
    if open_top:
        top = [f for f in bm.faces if f.normal.z > 0.9 and f.calc_center_median().z > 0]
        bmesh.ops.delete(bm, geom=top, context="FACES")
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, depth / 2))  # base en z=0
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def mesh_obj(name, me, mat, loc=(0, 0, 0)):
    ob = link(bpy.data.objects.new(name, me))
    ob.location = loc
    if mat:
        ob.data.materials.append(mat)
    return ob


def box(name, size, loc, mat, bevel=0.03):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = mesh_obj(name, me, mat, loc)
    ob.scale = size
    if bevel:
        md = ob.modifiers.new("bev", "BEVEL")
        md.width = bevel
        md.segments = 3
        md.affect = "EDGES"
    return ob


def solidify(ob, t):
    md = ob.modifiers.new("sol", "SOLIDIFY")
    md.thickness = t
    md.offset = 1
    return ob


# ------------------------------------------------------------------ la toma


# (az0, az1, el0, el1, dist0, dist1[, lateral0, lateral1]) sumados al plano de la plantilla
MOVS_CAM = {
    "orbita_izq": (22, -22, 0, 4, 1.0, 0.95),
    "orbita_der": (-22, 22, 4, 0, 0.95, 1.0),
    "grua_sube": (-6, 6, -10, 22, 1.05, 0.95),
    "grua_baja": (6, -6, 26, -2, 1.0, 0.92),
    "travelling": (-8, 8, 2, 2, 0.95, 0.95, -0.22, 0.22),
    "empuje": (-4, 4, 6, 2, 1.18, 0.8),
    "aleja": (4, -4, 0, 8, 0.82, 1.12),
    "espiral": (-30, 28, 18, 2, 1.12, 0.82),
    "vertigo": (0, 6, 4, 4, 1.25, 0.8),
}


class Shot:
    def __init__(self, spec, job):
        self.spec, self.job = spec, job
        self.fps = int(job.get("fps", 30))
        self.nf = int(spec["frames"])
        self.D = self.nf / self.fps
        self.tm = float(spec.get("tm", self.D * 0.4))
        self.rng = random.Random(int(spec.get("seed", 7)))
        self.track, self.ups = [], []
        self.shakes, self.punches = [], [float(p) for p in spec.get("punch", [])]
        pal = PALETAS[int(spec.get("paleta", spec.get("seed", 0))) % len(PALETAS)]
        self.bg, self.acc = spec.get("color_fondo") or pal[0], spec.get("color") or pal[1]
        self.floor = True
        self.dark = False  # fondo oscuro (lab/espacio): textos claros
        self.cam_fn = None
        self.post_cam = None  # modo historia: giro (dutch) tras colocar la cámara
        self.font = job.get("fuente")
        sc = bpy.context.scene
        cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
        sc.camera = cam
        cam.data.lens = 35
        cam.data.clip_start, cam.data.clip_end = 0.05, 800
        self.tgt = empty("tgt")
        c = cam.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = self.tgt, "TRACK_NEGATIVE_Z", "UP_Y"
        cam.data.dof.use_dof = True
        cam.data.dof.focus_object = self.tgt
        cam.data.dof.aperture_fstop = float(job.get("fstop", 4.0))
        self.cam = cam
        self.anim(cam, "location")
        self.anim(self.tgt, "location")
        self.track.append((cam.data, "lens"))

    # registro de animación ------------------------------------------------
    def anim(self, ob, *paths):
        for p in paths or ("location", "rotation_euler", "scale"):
            self.track.append((ob, p))
        return ob

    def up(self, fn):
        self.ups.append(fn)

    def objs(self):
        return list(self.spec.get("objetos", []))

    def t_of(self, i, default):
        o = self.objs()
        return float(o[i]["t"]) if i < len(o) and o[i].get("t") is not None else default

    # stickers -------------------------------------------------------------
    def sticker(self, png, size, loc=(0, 0, 0), uv=(0, 0, 1, 1), billboard=True, piece=False, emit=0.45):
        """Compatibilidad con las plantillas: siempre devuelve una malla volumétrica."""
        name = catalogo.modelo_de(png) if catalogo else None
        return self.modelo(name or "interrogacion", size, loc, uv, piece)

    def modelo(self, name, size, loc=(0, 0, 0), uv=(0, 0, 1, 1), piece=False):
        """Objeto 3D real (malla procedural). Mismo contrato que sticker(): raíz animable con base en loc."""
        u0, v0, u1, v1 = uv
        if piece and (u0, u1) not in ((0, 0.5), (0.5, 1)):  # trozo de explosión
            cx, cz = -size / 2 + (u0 + u1) / 2 * size, (v0 + v1) / 2 * size
            pc = modelos3d.trozo(name, size * 0.13, seed=int(u0 * 7 + v0 * 13 + self.rng.random() * 100))
            pc.location = (loc[0] + cx, loc[1], loc[2] + cz)
            self.anim(pc)
            return pc
        half = None
        if piece:
            half = "L" if u0 == 0 else "R"
        root = empty("st", loc)
        piv = modelos3d.construir(name, size, half=half)
        piv.parent = root
        self.anim(root)
        if not piece:  # vida: los objetos giran/se balancean suavemente, nunca quedan tiesos
            self.anim(piv, "rotation_euler")
            ph = self.rng.uniform(0, 6.28)
            spin = name in ("tierra", "luna", "sol", "molecula_agua", "onda", "copo_nieve", "estrella")
            amp = float(self.spec.get("balanceo", 0.22))

            def u(t, piv=piv, ph=ph, spin=spin, amp=amp):
                piv.rotation_euler = (0, 0, (t * 0.45 + ph * 0.05) if spin else amp * math.sin(t * 1.4 + ph))
            self.up(u)
        return root

    # cámara ----------------------------------------------------------------
    def apply_cam(self, t):
        tgt, dist, az, el, lens = self.cam_fn(t)
        var = self.spec.get("variante") or {}
        az += float(var.get("az", 0))
        el += float(var.get("el", 0))
        dist *= float(var.get("dist", 1))
        lens *= float(var.get("lens", 1))
        mv = MOVS_CAM.get(str(self.spec.get("mov") or ""))
        if mv:  # movimiento propio de la toma sobre el de la plantilla
            k = e_io(c01(t / max(self.D, 0.1)))
            g = 0.5 if self.spec.get("tipo") == "actores" else 1.0  # con actores, giro suave: nadie sale del cuadro
            az += lerp(mv[0], mv[1], k) * g
            el += lerp(mv[2], mv[3], k) * g
            f = lerp(mv[4], mv[5], k)
            dist *= f
            if self.spec.get("mov") == "vertigo":  # vértigo: la lente compensa la distancia (fondo que se estira)
                lens *= f
            if len(mv) > 6:  # travelling lateral
                tgt = Vector(tgt) + Vector((lerp(mv[6], mv[7], k) * dist * g, 0, 0))
        if self.spec.get("entrada") == "zoom" and t < 0.4:  # arranque con empujón de cámara (frame 1 en movimiento)
            dist *= 1 + 0.35 * (1 - e_out(t / 0.4))  # conservar sujeto visible desde el primer cuadro
            az += 12 * (1 - e_out(t / 0.4))
        tgt = Vector(tgt) + Vector(var.get("mover", (0, 0, 0)))
        a, e = math.radians(az), math.radians(max(-30, min(85, el)))
        pos = Vector(tgt) + Vector((dist * math.cos(e) * math.sin(a), -dist * math.cos(e) * math.cos(a), dist * math.sin(e)))
        if self.floor:
            pos.z = max(pos.z, 0.25)
        fwd = (Vector(tgt) - pos).normalized()
        right = fwd.cross(Vector((0, 0, 1))).normalized()
        W, sgn = dist * 0.9, float(self.spec.get("dir", 1))
        off = Vector((0, 0, 0))
        if self.spec.get("entrada") == "whip" and t < 0.2:
            off -= right * W * sgn * (1 - e_out(t / 0.2))
        if self.spec.get("salida") == "whip" and t > self.D - 0.13:
            off += right * W * sgn * e_in((t - (self.D - 0.13)) / 0.13)
        sh = Vector((0, 0, 0))
        for ts in self.shakes:
            if t >= ts:
                amp = 0.22 * math.exp(-(t - ts) * 5.5) * dist / 8
                sh += Vector((math.sin(t * 61) * amp, math.sin(t * 47 + 1) * amp * 0.5, math.sin(t * 73 + 2) * amp))
        hh = Vector((math.sin(t * 1.7) * 0.025, 0, math.sin(t * 2.3 + 1) * 0.02)) * dist / 6  # cámara en mano
        for tp in self.punches:  # golpe de zoom en la palabra clave
            if tp - 0.05 <= t <= tp + 0.45:
                lens *= 1 + 0.11 * math.sin(math.pi * c01((t - tp + 0.05) / 0.5))
        self.cam.location = pos + sh + hh
        self.tgt.location = Vector(tgt) + off + sh * 0.6
        self.cam.data.lens = lens
        self.cam.data.shift_y = float(self.spec.get("shift_y", -0.09))  # sujeto arriba: abajo van los subtítulos

    def fit(self, width, height=0.0, lens=35):
        res = bpy.context.scene.render
        aspect = res.resolution_x / res.resolution_y
        half_v = math.atan(18 / lens)  # sensor 36 mm en el lado largo (vertical)
        half_h = math.atan(18 * aspect / lens)
        return max(width / 2 / math.tan(half_h), height / 2 / math.tan(half_v)) * 0.92

    # horneado + render -------------------------------------------------------
    def bake(self):
        sc = bpy.context.scene
        for f in range(0, self.nf + 2):
            t = (f - 1) / self.fps
            for fn in self.ups:
                fn(t)
            if self.cam_fn:
                self.apply_cam(t)
            if self.post_cam:
                self.post_cam(t)
            for ob, p in self.track:
                ob.keyframe_insert(p, frame=f)
        sc.frame_set(1)


# ------------------------------------------------------------------ escenarios y luces


def cyclorama(color, rough=0.85):
    prof = [(-60, 0), (5, 0)] + [(5 + 5 * math.cos(a), 5 + 5 * math.sin(a))
                                  for a in [math.radians(-90 + 90 * k / 10) for k in range(1, 11)]] + [(10, 60)]
    me = bpy.data.meshes.new("cyc")
    verts, faces = [], []
    for x in (-60, 60):
        for (y, z) in prof:
            verts.append((x, y, z))
    n = len(prof)
    for i in range(n - 1):
        faces.append((i, i + 1, n + i + 1, n + i))
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    return mesh_obj("cyc", me, pmat(color, rough))


def world(color, strength=0.6):
    w = bpy.data.worlds.new("w")
    try:
        w.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = rgba(color)
    bg.inputs[1].default_value = strength * LUZ[1]
    bpy.context.scene.world = w
    return w


def area(name, loc, energy, size, color="#FFFFFF", target=(0, 0, 0.8)):
    li = bpy.data.lights.new(name, "AREA")
    li.energy, li.size, li.color = energy * LUZ[0], size, rgba(color)[:3]
    ob = link(bpy.data.objects.new(name, li))
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def lights(warm="#FFF1DE", rim="#9AD0FF", k=1.0):
    area("key", (-4.5, -6, 7), 1500 * k, 6, warm)
    area("rim", (5, 5, 5), 1350 * k, 4, rim)
    area("fill", (6, -6, 2), 260 * k, 6, "#FFFFFF")


def ambient_motes(S, color="#FFFFFF", n=14, z_min=0.4, z_max=4.2):
    """Partículas flotantes suaves (polvo/bokeh) para dar profundidad viva a cualquier fondo."""
    mat_m = pmat(color, 0.2, emit=1.6, alpha=0.45)
    for k in range(n):
        x0 = S.rng.uniform(-4.5, 4.5)
        y0 = S.rng.uniform(0.8, 3.6)
        z0 = S.rng.uniform(z_min, z_max)
        r = S.rng.uniform(0.025, 0.065)
        ph = S.rng.uniform(0, 6.28)
        spd = S.rng.uniform(0.6, 1.4)
        b = ball(f"mote_{k}", mat_m, r, (x0, y0, z0), sub=1)
        S.anim(b, "location")

        def u(t, b=b, x0=x0, y0=y0, z0=z0, ph=ph, spd=spd):
            b.location = (x0 + 0.22 * math.sin(t * spd + ph), y0, z0 + 0.25 * math.cos(t * spd * 0.8 + ph))
        S.up(u)


def env_estudio(S):
    world(S.bg, 0.7)
    cyclorama(S.bg)
    lights(rim=S.acc)
    ambient_motes(S, S.acc, n=12)


def env_lab(S):
    S.dark = True
    world("#0B1A33", 0.4)
    cyclorama("#13284D", 0.5)
    m = bpy.data.materials.new("grid")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    br = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(nt.nodes.new("ShaderNodeTexCoord").outputs["UV"], br.inputs["Vector"])
    br.offset = 0.0
    br.inputs["Brick Width"].default_value = br.inputs["Row Height"].default_value = 0.5
    br.inputs["Scale"].default_value = 0.5
    br.inputs["Mortar Size"].default_value = 0.02
    br.inputs["Color1"].default_value = br.inputs["Color2"].default_value = rgba("#000000")
    br.inputs["Mortar"].default_value = rgba("#38BDF8")
    b.inputs["Base Color"].default_value = rgba("#13284D")
    nt.links.new(br.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 1.4
    me = bpy.data.meshes.new("gridp")
    me.from_pydata([(-40, -40, 0.002), (40, -40, 0.002), (40, 5, 0.002), (-40, 5, 0.002)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate([(0, 0), (80, 0), (80, 45), (0, 45)]):
        uv.data[i].uv = c
    mesh_obj("grid", me, m)
    lights("#E0F2FE", "#38BDF8", 0.95)
    ambient_motes(S, "#38BDF8", n=16)


def env_cocina(S):
    world("#F3E9DC", 0.55)
    # encimera de mármol
    m = bpy.data.materials.new("marmol")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.5
    nz.inputs["Detail"].default_value = 10
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgba("#F7F4EF")
    ramp.color_ramp.elements[1].color = rgba("#CFC8BE")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.45, 0.75
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.25
    box("encimera", (40, 8, 1), (0, 0, -0.5), m, 0.05)
    # pared de azulejos
    t = bpy.data.materials.new("azulejo")
    try:
        t.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = t.node_tree
    b = nt.nodes.get("Principled BSDF")
    br = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(nt.nodes.new("ShaderNodeTexCoord").outputs["UV"], br.inputs["Vector"])
    br.offset = 0.0
    br.inputs["Brick Width"].default_value = br.inputs["Row Height"].default_value = 0.5
    br.offset = 0.0
    br.inputs["Scale"].default_value = 3.0
    br.inputs["Mortar Size"].default_value = 0.015
    br.inputs["Color1"].default_value = rgba(S.spec.get("azulejo", "#9FD8CB"))
    br.inputs["Color2"].default_value = rgba(S.spec.get("azulejo", "#9FD8CB"))
    br.inputs["Mortar"].default_value = rgba("#F5F5F5")
    nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.2
    me = bpy.data.meshes.new("pared")
    me.from_pydata([(-40, 4, -1), (40, 4, -1), (40, 4, 20), (-40, 4, 20)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate([(0, 0), (16, 0), (16, 4.2), (0, 4.2)]):
        uv.data[i].uv = c
    mesh_obj("pared", me, t)
    lights("#FFE8C7", "#FFFFFF", 1.0)
    area("ventana", (-7, 2, 5), 700, 4, "#FFF4D6")


def env_cielo(S):
    w = world("#8ECAE6", 0.9)
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgba("#E0F4FF")
    ramp.color_ramp.elements[1].color = rgba("#3A8DDE")
    ramp.color_ramp.elements[1].position = 0.55
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs[0])
    g = bpy.data.materials.new("pasto")
    try:
        g.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = g.node_tree
    b = nt.nodes.get("Principled BSDF")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.6
    r2 = nt.nodes.new("ShaderNodeValToRGB")
    r2.color_ramp.elements[0].color = rgba("#7BC67B")
    r2.color_ramp.elements[1].color = rgba("#4E9A51")
    nt.links.new(nz.outputs["Fac"], r2.inputs["Fac"])
    nt.links.new(r2.outputs["Color"], b.inputs["Base Color"])
    me = bpy.data.meshes.new("suelo")
    me.from_pydata([(-200, -200, 0), (200, -200, 0), (200, 200, 0), (-200, 200, 0)], [], [(0, 1, 2, 3)])
    mesh_obj("suelo", me, g)
    rng = random.Random(3)
    nube = pmat("#FFFFFF", 0.9, emit=0.4)
    for k in range(7):  # nubes lejanas
        cx, cy, cz = rng.uniform(-30, 30), rng.uniform(40, 70), rng.uniform(10, 22)
        for j in range(4):
            ball("nube", nube, rng.uniform(2.0, 3.6), (cx + j * 2.2 - 3, cy + rng.uniform(-1, 1), cz + rng.uniform(-0.6, 0.8)))
    sun = link(bpy.data.objects.new("sol", bpy.data.lights.new("sol", "SUN")))
    sun.data.energy, sun.data.angle = 3.5 * LUZ[0], math.radians(8)
    sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    area("fill", (0, -8, 4), 400, 8)


def env_espacio(S):
    S.floor = False
    S.dark = True
    w = world("#000000", 1.0)
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 320
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.0, 0.06
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 3.0, 0.0
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.2
    neb = nt.nodes.new("ShaderNodeValToRGB")
    neb.color_ramp.elements[0].color = rgba("#05040F")
    neb.color_ramp.elements[1].color = rgba("#2A1B5C")
    neb.color_ramp.elements[0].position = 0.5
    add = nt.nodes.new("ShaderNodeMix")
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    add.inputs[0].default_value = 1.0
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    nt.links.new(tc.outputs["Generated"], nz.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], mr.inputs["Value"])
    nt.links.new(nz.outputs["Fac"], neb.inputs["Fac"])
    nt.links.new(neb.outputs["Color"], add.inputs[6])
    nt.links.new(mr.outputs["Result"], add.inputs[7])
    nt.links.new(add.outputs[2], bg.inputs[0])
    sun = link(bpy.data.objects.new("sol", bpy.data.lights.new("sol", "SUN")))
    sun.data.energy = 4.5 * LUZ[0]
    sun.rotation_euler = (math.radians(70), 0, math.radians(70))
    area("rim", (-6, 6, 3), 600, 5, "#7FB2FF")
    area("fill", (0, -9, 2), 120, 8)


# ------------------------------------------------------------------ fondos vivos (capas de detalle)


def prop(name, size, loc, rot=(0, 0, 0)):
    """Modelo 3D de utilería para decorar el fondo."""
    if not modelos3d:
        return None
    p = modelos3d.construir(name, size)
    p.location, p.rotation_euler = loc, rot
    return p


def polvo(S, n=36, zona=((-7, 7), (0.5, 4.5), (0.3, 5.5)), color="#FFF4D6", r=0.03, emit=4.0, sube=0.12, seed=5):
    """Partículas flotando (polvo en la luz, burbujas, polen, polvo estelar): el aire nunca queda muerto."""
    rng = random.Random(seed)
    m = pmat(color, 0.5, emit=emit)
    for _ in range(n):
        p0 = Vector((rng.uniform(*zona[0]), rng.uniform(*zona[1]), rng.uniform(*zona[2])))
        ob = ball("polvo", m, r * rng.uniform(0.5, 1.5), p0, sub=1)
        S.anim(ob, "location")
        ph, v = rng.uniform(0, 6.28), rng.uniform(0.5, 1.5)

        def u(t, ob=ob, p0=p0, ph=ph, v=v):
            ob.location = p0 + Vector((0.25 * math.sin(t * 0.6 * v + ph), 0.15 * math.cos(t * 0.5 * v + ph),
                                       sube * t * v + 0.1 * math.sin(t * 0.9 + ph)))
        S.up(u)


def flotar(S, ob, amp=0.15, giro=0.4, seed=0):
    rng = random.Random(seed)
    p0, ph, r0 = Vector(ob.location), rng.uniform(0, 6.28), Vector(ob.rotation_euler)
    S.anim(ob, "location", "rotation_euler")

    def u(t):
        ob.location = p0 + Vector((0, 0, amp * math.sin(t * 1.1 + ph)))
        ob.rotation_euler = (r0.x + giro * 0.4 * t, r0.y + giro * t, r0.z + giro * 0.7 * t)
    S.up(u)


def mat_pantalla(color):
    m = bpy.data.materials.new("pantalla")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.inputs["Scale"].default_value = 6
    wv.inputs["Distortion"].default_value = 3
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = rgba("#050A18"), rgba(color)
    nt.links.new(wv.outputs["Fac"], rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(rp.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 2.5
    return m


def planta(loc, s=1.0, seed=1):
    rng = random.Random(seed)
    x, y, z = loc
    mesh_obj("maceta", cone_mesh("maceta", 0.32 * s, 0.42 * s, 0.6 * s), pmat("#C8693F", 0.7), (x, y, z))
    hoja = pmat("#3E8E4E", 0.55)
    for k in range(9):
        a = k * 2.4 + rng.uniform(-0.3, 0.3)
        ob = ball("hoja", hoja, 1.0, (x + 0.25 * s * math.cos(a), y + 0.25 * s * math.sin(a), z + (0.8 + 0.25 * (k % 3)) * s))
        ob.scale = (0.12 * s, 0.32 * s, 0.05 * s)
        ob.rotation_euler = (rng.uniform(0.4, 0.9), 0, a + math.pi / 2)


def extra_cocina(S):
    madera = pmat("#E9DCC6", 0.5)
    puerta = pmat("#D8C7A8", 0.45)
    metal = pmat("#C9CED3", 0.2, 1.0)
    # el encuadre es vertical: la decoración va cerca del centro (x en ±4) y a la altura que ve la cámara
    for x in (-3.4, -1.15, 1.15, 3.4):  # muebles altos con puertas y tiradores
        box("mueble", (2.15, 0.9, 1.6), (x, 3.5, 3.35), madera, 0.04)
        box("puerta", (1.8, 0.06, 1.3), (x, 3.03, 3.35), puerta, 0.03)
        box("tirador", (0.06, 0.08, 0.4), (x + (0.7 if x < 0 else -0.7), 2.97, 2.95), metal, 0.02)
    # ventana luminosa con luz de sol entrando (entre la encimera y los muebles)
    marco = pmat("#FFFFFF", 0.4)
    wx, wz = -2.2, 1.45
    for (sx, sz, px, pz) in ((2.4, 0.1, wx, wz + 0.8), (2.4, 0.1, wx, wz - 0.8), (0.1, 1.7, wx - 1.15, wz),
                             (0.1, 1.7, wx + 1.15, wz), (0.07, 1.6, wx, wz), (2.3, 0.07, wx, wz)):
        box("marco", (sx, 0.14, sz), (px, 3.93, pz), marco, 0.01)
    vid = bpy.data.materials.new("cielo_ventana")
    try:
        vid.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    vb = vid.node_tree.nodes.get("Principled BSDF")
    vb.inputs["Base Color"].default_value = rgba("#CFEAFF")
    vb.inputs["Emission Color"].default_value = rgba("#DDF1FF")
    vb.inputs["Emission Strength"].default_value = 3.0
    box("vidrio", (2.3, 0.02, 1.6), (wx, 3.98, wz), vid, 0)
    sun = link(bpy.data.objects.new("sol_ventana", bpy.data.lights.new("sol_ventana", "SUN")))
    sun.data.energy, sun.data.color = 3.0 * LUZ[0], rgba("#FFE2B0")[:3]
    sun.rotation_euler = (math.radians(55), math.radians(-20), math.radians(-150))
    # repisa con frascos, aceite y miel
    box("repisa", (2.6, 0.55, 0.08), (1.9, 3.7, 1.75), pmat("#8B5E3C", 0.6), 0.02)
    prop("aceite", 0.85, (0.95, 3.7, 1.8))
    prop("miel", 0.55, (1.7, 3.7, 1.8))
    for k, c in enumerate(("#F2C14E", "#B5651D", "#E76F51")):
        mesh_obj("frasco", cone_mesh("frasco", 0.17, 0.17, 0.5), pmat(c, 0.4), (2.35 + 0.42 * k, 3.7, 1.8))
        mesh_obj("tapa", cone_mesh("tapa", 0.19, 0.19, 0.07), pmat("#2B2D42", 0.4), (2.35 + 0.42 * k, 3.7, 2.3))
    planta((-3.6, 3.0, 0.0), 1.0, 2)
    planta((-0.9, 3.4, 0.0), 0.7, 5)
    # bote de utensilios y tabla apoyada en la pared
    mesh_obj("bote", cone_mesh("bote", 0.28, 0.32, 0.6), pmat("#2A9D8F", 0.35), (3.4, 3.2, 0))
    for k in range(4):
        ob = mesh_obj("palo", cone_mesh("palo", 0.035, 0.035, 1.1), pmat("#C68B59", 0.6), (3.4 + 0.07 * (k - 1.5), 3.2, 0.2))
        ob.rotation_euler = (0.12 * (k % 2), 0.18 * (k - 1.5), 0)
    tb = box("tabla", (1.1, 0.08, 1.4), (2.2, 3.85, 0.7), pmat("#B07D4F", 0.6), 0.04)
    tb.rotation_euler = (-0.12, 0, 0)
    # lámparas colgantes encendidas
    for x in (-1.6, 1.6):
        mesh_obj("pantalla", cone_mesh("pant", 0.42, 0.1, 0.4, open_top=False), pmat("#264653", 0.4), (x, 2.2, 4.6))
        ball("bombilla", pmat("#FFF3C4", 0.2, emit=12), 0.12, (x, 2.2, 4.62))
        mesh_obj("cable", cone_mesh("cable", 0.012, 0.012, 6.0), pmat("#111111", 0.5), (x, 2.2, 5.0))
        li = link(bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "POINT")))
        li.data.energy, li.data.color = 150 * LUZ[0], rgba("#FFD9A0")[:3]
        li.location = (x, 2.2, 4.4)
    polvo(S, 34, ((-4.5, 1.5), (0.5, 3.6), (0.5, 3.5)), "#FFF1CF", 0.022, 3.0, 0.08)


def extra_lab(S):
    banco = pmat("#1E293B", 0.35, 0.6)
    box("mesa", (14, 1.2, 0.1), (0, 4.2, 0.9), banco, 0.02)
    box("mesa_base", (14, 1.1, 0.9), (0, 4.25, 0.45), pmat("#0F172A", 0.5), 0.02)
    colores = ("#22D3EE", "#F472B6", "#4ADE80", "#FACC15", "#A78BFA")
    for k, x in enumerate((-6, -4.6, -3.4, 3.4, 4.7, 6.1)):
        c = colores[k % len(colores)]
        if modelos3d:
            vid = modelos3d.lathe([(0, 0), (0.42, 0), (0.42, 0.08), (0.14, 0.75), (0.14, 1.05), (0.17, 1.1), (0, 1.1)],
                                  32, "matraz")
            mesh_obj("matraz", vid, pmat("#E0F2FE", 0.05, alpha=0.3), (x, 4.2, 0.95))
            liq = modelos3d.lathe([(0, 0), (0.38, 0), (0.38, 0.06), (0.2, 0.45), (0, 0.45)], 32, "liquido")
            mesh_obj("liquido", liq, pmat(c, 0.2, emit=3.0), (x, 4.2, 0.97))
        li = link(bpy.data.objects.new("glow", bpy.data.lights.new("glow", "POINT")))
        li.data.energy, li.data.color = 60 * LUZ[0], rgba(c)[:3]
        li.location = (x, 3.8, 1.4)
    for x, z, c in ((-4.2, 3.2, "#22D3EE"), (4.2, 3.4, "#F472B6"), (0, 5.4, "#4ADE80")):
        box("monitor", (2.7, 0.12, 1.6), (x, 5.2, z), pmat("#0B1120", 0.3), 0.04)
        box("pantalla", (2.45, 0.02, 1.38), (x, 5.13, z), mat_pantalla(c), 0)
    if modelos3d:
        for k, (x, z) in enumerate(((-2.8, 2.4), (2.9, 2.9))):
            ring = mesh_obj("holo", modelos3d.torus(0.7, 0.03, 64, 8), pmat("#67E8F9", 0.2, emit=5.0), (x, 3.0, z))
            ring.rotation_euler = (1.2, 0.3 * k, 0)
            flotar(S, ring, 0.1, 0.8, seed=k)
    polvo(S, 30, ((-7, 7), (1.0, 4.5), (0.2, 2.0)), "#7DD3FC", 0.035, 5.0, 0.6, seed=8)
    area("rim_magenta", (6, 3, 4), 500, 4, "#F472B6")
    area("rim_cian", (-6, 3, 4), 500, 4, "#22D3EE")


def extra_espacio(S):
    w = bpy.context.scene.world
    try:  # nebulosa de varios colores
        ramp = next(n for n in w.node_tree.nodes if n.type == "VALTORGB")
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = 0.38, rgba("#03020C")
        els[1].position, els[1].color = 0.92, rgba("#F0A6CA")
        for p, c in ((0.52, "#1B0F3D"), (0.64, "#5A1E7A"), (0.76, "#0F5E78"), (0.85, "#C2417B")):
            e = els.new(p)
            e.color = rgba(c)
        nz = next(n for n in w.node_tree.nodes if n.type == "TEX_NOISE")
        nz.inputs["Scale"].default_value = 1.6
        nz.inputs["Detail"].default_value = 10
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    rng = random.Random(11)
    # planeta con anillos lejano
    pm = bpy.data.materials.new("gigante")
    try:
        pm.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = pm.node_tree
    b = nt.nodes.get("Principled BSDF")
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.wave_type, wv.bands_direction = "BANDS", "Z"
    wv.inputs["Scale"].default_value = 2.0
    wv.inputs["Distortion"].default_value = 5
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = rgba("#B5838D"), rgba("#FFCDB2")
    nt.links.new(wv.outputs["Fac"], rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    gp = ball("gigante", pm, 5.0, (-12, 38, 9), sub=4)
    if modelos3d:
        anillo = modelos3d.lathe([(6.5, 0), (9.5, 0), (9.5, 0.05), (6.5, 0.05)], 96, "anillo")
        an = mesh_obj("anillo", anillo, pmat("#E5C3A6", 0.6, alpha=0.75), (-12, 38, 9))
        an.rotation_euler = (1.25, 0.25, 0)
    del gp
    roca = pmat("#6B6570", 0.85)
    for k in range(12):  # asteroides girando
        loc = (rng.choice((-1, 1)) * rng.uniform(4, 11), rng.uniform(8, 22), rng.uniform(-5, 6))
        ast = ball("asteroide", roca, rng.uniform(0.3, 1.0), loc, sub=2)
        dm = ast.modifiers.new("disp", "DISPLACE")
        tx = bpy.data.textures.new("roca", "CLOUDS")
        tx.noise_scale = 0.4
        dm.texture, dm.strength = tx, 0.35
        flotar(S, ast, 0.08, rng.uniform(0.15, 0.5), seed=k)
    for k in range(8):  # estrellas brillantes cercanas
        ball("estrella", pmat("#FFFFFF", 0.2, emit=20), 0.05,
             (rng.uniform(-10, 10), rng.uniform(12, 30), rng.uniform(-6, 9)), sub=1)
    polvo(S, 30, ((-8, 8), (1, 10), (-5, 6)), "#C7D2FE", 0.02, 3.0, 0.05, seed=4)


def extra_estudio(S):
    if modelos3d:
        aro = mesh_obj("aro", modelos3d.torus(1.9, 0.045, 96, 10), pmat(S.acc, 0.2, emit=4.0), (0, 0, 0.03))
        del aro
    mesh_obj("disco", cone_mesh("disco", 1.85, 1.85, 0.02), pmat(S.acc, 0.3), (0, 0, 0.0))
    rng = random.Random(int(S.spec.get("seed", 3)))
    tonos = [S.acc, "#FFFFFF", PALETAS[(int(S.spec.get("paleta", 0)) + 3) % len(PALETAS)][1]]
    for k in range(12):  # figuras de colores flotando al fondo (desenfocadas por la profundidad de campo)
        x = rng.choice((-1, 1)) * rng.uniform(1.4, 4.2)
        loc = (x, rng.uniform(2.5, 6.5), rng.uniform(0.6, 4.8))
        m = pmat(tonos[k % 3], 0.25)
        kind = k % 3
        if kind == 0:
            ob = ball("forma", m, rng.uniform(0.3, 0.7), loc, sub=3)
        elif kind == 1 and modelos3d:
            ob = mesh_obj("forma", modelos3d.torus(0.45, 0.15, 48, 16), m, loc)
        else:
            ob = box("forma", (0.7, 0.7, 0.7), loc, m, 0.08)
        flotar(S, ob, 0.2, rng.uniform(0.2, 0.6), seed=k)
    area("acento", (0, 6, 6), 700, 6, S.acc, target=(0, 9, 2))
    polvo(S, 26, ((-6, 6), (0.5, 6), (0.3, 5)), "#FFFFFF", 0.025, 2.5, 0.06, seed=6)


def extra_cielo(S):
    rng = random.Random(9)
    loma = pmat("#5DA34A", 0.8)
    for x, y, r in ((-14, 45, 14), (10, 50, 16), (28, 40, 12), (-30, 38, 11)):
        ob = ball("loma", loma, 1.0, (x, y, -r * 0.55), sub=3)
        ob.scale = (r * 1.4, r, r)
    for k in range(9):
        x = rng.choice((-1, 1)) * rng.uniform(3.5, 16)
        prop("arbol", rng.uniform(2.2, 4.0), (x, rng.uniform(7, 26), 0), (0, 0, rng.uniform(0, 6.28)))
    ball("sol_cielo", pmat("#FFF3B0", 0.2, emit=12), 3.0, (18, 90, 30), sub=3)
    flor = [pmat(c, 0.4) for c in ("#FF6B6B", "#FFD93D", "#F8F9FA", "#C77DFF")]
    for k in range(40):
        ball("flor", flor[k % 4], 0.07, (rng.uniform(-6, 6), rng.uniform(1.5, 7), 0.06), sub=1)
    polvo(S, 22, ((-6, 6), (0.5, 5), (0.4, 4)), "#FFF8DC", 0.03, 2.0, 0.1, seed=7)


def _capas(base, extra):
    def env(S):
        base(S)
        try:
            extra(S)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    return env


ENVS = {"estudio": _capas(env_estudio, extra_estudio), "lab": _capas(env_lab, extra_lab),
        "cocina": _capas(env_cocina, extra_cocina), "cielo": _capas(env_cielo, extra_cielo),
        "espacio": _capas(env_espacio, extra_espacio)}

# ------------------------------------------------------------------ efectos (gotas, humo, chispas, explosión)


def splash(S, center, t0, color, n=12, speed=3.2, up=4.0, r=0.07, life=1.0):
    m = pmat(color, 0.15, emit=0.25)
    rng = random.Random(int(t0 * 100) + n)
    for k in range(n):
        a = rng.uniform(0, 2 * math.pi)
        v = Vector((math.cos(a) * speed * rng.uniform(0.4, 1), math.sin(a) * speed * rng.uniform(0.4, 1) * 0.6,
                    up * rng.uniform(0.6, 1.1)))
        d = ball("gota", m, r * rng.uniform(0.6, 1.3), center)
        S.anim(d, "location", "scale")
        rr = d.scale[0]

        def u(t, d=d, v=v, rr=rr):
            dt = t - t0
            if dt < 0 or dt > life:
                d.scale = (0, 0, 0)
                d.location = center
                return
            p = Vector(center) + v * dt + Vector((0, 0, -9.8 * dt * dt / 2))
            d.location = p
            s = rr * (1 - c01((dt - life * 0.6) / (life * 0.4)))
            d.scale = (s, s, s * 1.3)
        S.up(u)


def puffs(S, center, t0, n=7, color="#D9D9D9", spread_=1.6, rise=1.2, size=0.6, life=1.6, alpha=1.0):
    m = pmat(color, 0.95, alpha=alpha)
    rng = random.Random(int(t0 * 37) + n)
    for k in range(n):
        a = rng.uniform(0, 2 * math.pi)
        dirv = Vector((math.cos(a), math.sin(a) * 0.5, rng.uniform(0.2, 1.0) * rise))
        d = ball("humo", m, size, center, sub=2)
        S.anim(d, "location", "scale")
        delay = rng.uniform(0, 0.12)
        sz = size * rng.uniform(0.7, 1.3)

        def u(t, d=d, dirv=dirv, delay=delay, sz=sz):
            dt = t - t0 - delay
            if dt < 0 or dt > life:
                d.scale = (0, 0, 0)
                return
            k = dt / life
            d.location = Vector(center) + dirv * spread_ * e_out(k)
            s = sz * (0.4 + 0.8 * e_out(k * 2)) * (1 - e_in(c01((k - 0.55) / 0.45)))
            d.scale = (s, s, s)
        S.up(u)


def sparkles(S, center, t0, n=10, radius=1.6, color="#FFE066"):
    m = pmat(color, 0.3, emit=6.0)
    rng = random.Random(int(t0 * 53) + n)
    for k in range(n):
        a, b_ = rng.uniform(0, 2 * math.pi), rng.uniform(-0.6, 1.0)
        dirv = Vector((math.cos(a), math.sin(a) * 0.4, b_)).normalized() * radius * rng.uniform(0.6, 1.1)
        d = ball("chispa", m, 0.06, center, sub=1)
        S.anim(d, "location", "scale")
        delay = rng.uniform(0, 0.15)

        def u(t, d=d, dirv=dirv, delay=delay):
            dt = t - t0 - delay
            if dt < 0 or dt > 0.7:
                d.scale = (0, 0, 0)
                return
            d.location = Vector(center) + dirv * e_out(dt / 0.5)
            s = 0.09 * math.sin(math.pi * c01(dt / 0.7))
            d.scale = (s, s, s)
        S.up(u)


def particulas(S, kind, t0=0.0, t1=None, n=70):
    """Partículas vivas en el encuadre: "frio" = escarcha/vaho que flota y cae girando; "calor" = brasas que suben
    parpadeando. Se reparten en una caja alrededor del objetivo de la cámara y se reciclan (flujo continuo)."""
    if S.cam_fn is None:
        return
    t1 = S.D + 0.5 if t1 is None else t1
    tgt, dist = Vector(S.cam_fn(S.D * 0.5)[0]), float(S.cam_fn(S.D * 0.5)[1])
    R = dist * 0.3  # medio ancho visible a la distancia del objetivo (vertical 9:16, lente ~35)
    frio = kind == "frio"
    cols = ("#E0F7FF", "#BAE6FD", "#FFFFFF") if frio else ("#FFB347", "#FF7A1A", "#FFD27A")
    mats = [pmat(c, 0.2, emit=5.0 if frio else 9.0) for c in cols]
    rng = random.Random(int(t0 * 31) + n + (0 if frio else 7))
    for k in range(n):
        p0 = Vector((rng.uniform(-R, R), rng.uniform(-R * 0.8, R * 0.3), rng.uniform(-R * 1.7, R * 1.7)))
        vz = (-rng.uniform(0.08, 0.22) if frio else rng.uniform(0.35, 0.7)) * R
        r = dist * rng.uniform(0.0025, 0.006) * (1.3 if frio else 1.0)
        ph, sw = rng.uniform(0, 6.28), rng.uniform(0.6, 1.6)
        d = ball("particula", mats[k % 3], r, tgt + p0, sub=1 if not frio else 2)
        S.anim(d, "location", "scale")

        def u(t, d=d, p0=p0, vz=vz, r=r, ph=ph, sw=sw):
            if not t0 <= t <= t1:
                d.scale = (0, 0, 0)
                return
            z = (p0.z + vz * t + R * 1.7) % (R * 3.4) - R * 1.7  # se recicla: flujo sin fin
            x = p0.x + R * 0.12 * math.sin(t * sw + ph) + (R * 0.05 * t if frio else 0)
            d.location = tgt + Vector((x, p0.y, z))
            fade = c01((t - t0) / 0.3) * c01((t1 - t) / 0.3)
            flick = (0.75 + 0.25 * math.sin(t * 9 * sw + ph)) if frio else (0.5 + 0.5 * abs(math.sin(t * 13 * sw + ph)))
            s_ = r * fade * flick
            d.scale = (s_, s_, s_)
        S.up(u)


def flash_light(S, loc, t0, energy=6000, color="#FFC46B"):
    li = bpy.data.lights.new("flash", "POINT")
    li.color, li.shadow_soft_size = rgba(color)[:3], 1.0
    ob = link(bpy.data.objects.new("flash", li))
    ob.location = loc
    S.track.append((li, "energy"))

    def u(t):
        dt = t - t0
        li.energy = 0 if dt < 0 else energy * LUZ[0] * math.exp(-dt * 6)
    S.up(u)


def ring(S, center, t0, color="#FFFFFF", rmax=4.0, life=0.6, flat=True):
    cu = bpy.data.curves.new("aroc", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    pts = [(math.cos(a), math.sin(a), 0, 1) for a in [2 * math.pi * k / 24 for k in range(24)]]
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = c
    sp.use_cyclic_u = True
    cu.bevel_depth = 0.04
    ob = link(bpy.data.objects.new("aro", cu))
    ob.data.materials.append(pmat(color, 0.3, emit=5.0))
    ob.location = center
    if not flat:
        ob.rotation_euler = (math.radians(90), 0, 0)
    S.anim(ob, "scale")

    def u(t):
        dt = t - t0
        if dt < 0 or dt > life:
            ob.scale = (0, 0, 0)
            return
        s = 0.2 + rmax * e_out(dt / life)
        th = 1 - c01(dt / life)
        ob.scale = (s, s, max(0.05, th))
    S.up(u)


def explosion(S, center, t0, size=1.0, pngs=(), color="#F3470C"):
    """Bola de fuego de caricatura + humo + pedazos del objeto + destello + temblor."""
    S.shakes.append(t0)
    core = ball("fuego", pmat("#FFD60A", 0.4, emit=3.0), 1.0, center, sub=3)
    shell = ball("fuego2", pmat(color, 0.5, emit=2.2), 1.0, center, sub=3)
    for b_ in (core, shell):
        dm = b_.modifiers.new("disp", "DISPLACE")
        tx = bpy.data.textures.new("nz", "CLOUDS")
        tx.noise_scale = 0.45
        dm.texture, dm.strength = tx, 0.35
        S.anim(b_, "scale", "rotation_euler")

    def u(t):
        dt = t - t0
        if dt < 0:
            core.scale = shell.scale = (0, 0, 0)
            return
        g = 1.7 * size * e_out(dt / 0.25) * (1 - e_in(c01((dt - 0.35) / 0.55)))
        shell.scale = (g, g, g * 0.9)
        core.scale = (g * 0.7, g * 0.7, g * 0.65)
        shell.rotation_euler = (dt * 2, dt * 1.3, dt)
        core.rotation_euler = (-dt * 2.5, dt, 0)
    S.up(u)
    puffs(S, Vector(center) + Vector((0, 0.3, 0.2)), t0 + 0.15, n=9, color="#6B6B6B", spread_=2.2 * size,
          size=0.7 * size, life=1.8)
    flash_light(S, Vector(center) + Vector((0, -1.5, 1.0)), t0, 9000 * size)
    ring(S, Vector((center[0], center[1], 0.05)) if S.floor else Vector(center), t0, "#FFD166", 4.5 * size, 0.55)
    sparkles(S, center, t0, 14, 2.6 * size, "#FFB703")
    rng = random.Random(int(t0 * 11))
    for png in pngs:  # pedazos del objeto (3x3) que salen volando y caen
        for gx in range(3):
            for gz in range(3):
                uv = (gx / 3, gz / 3, (gx + 1) / 3, (gz + 1) / 3)
                pc = S.sticker(png, 1.6 * size, (0, 0, 0), uv=uv, billboard=False, piece=True)
                p0 = Vector(pc.location) + Vector(center) - Vector((0, 0, 0.8 * size))
                v = Vector(((gx - 1) * 3.2 + rng.uniform(-1, 1), rng.uniform(-2.5, 0.5), 3.5 + gz * 1.2 + rng.uniform(0, 1.5)))
                spin = rng.uniform(-9, 9)

                def u2(t, pc=pc, p0=p0, v=v, spin=spin):
                    dt = t - t0
                    if dt < 0:
                        pc.scale = (0, 0, 0)
                        return
                    p = p0 + v * dt + Vector((0, 0, -9.8 * dt * dt / 2))
                    if S.floor and p.z < 0.15:
                        # tiempo de aterrizaje: congelar en el suelo
                        a_, b_, c_ = -4.9, v.z, p0.z - 0.15
                        tl = (-b_ - math.sqrt(max(0, b_ * b_ - 4 * a_ * c_))) / (2 * a_)
                        p = p0 + v * tl + Vector((0, 0, -9.8 * tl * tl / 2))
                        p.z = 0.15
                        pc.rotation_euler = (0, spin * tl, 0)
                    else:
                        pc.rotation_euler = (0, spin * dt, 0)
                    pc.location = p
                    pc.scale = (1, 1, 1)
                S.up(u2)


# ------------------------------------------------------------------ recipientes y planetas


def recipiente(kind, loc=(0, 0, 0), liquid=None):
    """Devuelve (altura del borde, centro del líquido). Tipos: olla, bol, sarten, vaso, plato, tabla."""
    x, y, z = loc
    if kind == "olla":
        ob = mesh_obj("olla", cone_mesh("olla", 1.35, 1.35, 1.25, open_top=True), pmat("#C1121F", 0.35, 0.2), loc)
        solidify(ob, 0.07)
        for sx in (-1, 1):
            box("asa", (0.45, 0.25, 0.12), (x + sx * 1.5, y, z + 1.05), pmat("#222222", 0.4))
        lq = mesh_obj("liquido", cone_mesh("lq", 1.3, 1.3, 0.02), pmat(liquid or "#E9A23B", 0.15, emit=0.15),
                      (x, y, z + 0.95))
        return 1.25, Vector((x, y, z + 0.97)), lq
    if kind == "bol":
        me = bpy.data.meshes.new("bol")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.3)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > 0.001], context="VERTS")
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 1.3))
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        ob = mesh_obj("bol", me, pmat("#F1FAEE", 0.3), loc)
        ob.scale = (1, 1, 0.75)
        solidify(ob, 0.06)
        lq = mesh_obj("liquido", cone_mesh("lq", 1.05, 1.05, 0.02), pmat(liquid or "#F4D35E", 0.2, emit=0.1),
                      (x, y, z + 0.6))
        return 0.98, Vector((x, y, z + 0.62)), lq
    if kind == "sarten":
        ob = mesh_obj("sarten", cone_mesh("sart", 1.2, 1.4, 0.3, open_top=True), pmat("#2B2D42", 0.35, 0.6), loc)
        solidify(ob, 0.05)
        box("mango", (2.0, 0.22, 0.12), (x + 2.3, y - 0.6, z + 0.3), pmat("#14151F", 0.5))
        lq = mesh_obj("aceite", cone_mesh("lq", 1.18, 1.18, 0.02), pmat(liquid or "#E9C46A", 0.05, emit=0.1),
                      (x, y, z + 0.06))
        return 0.3, Vector((x, y, z + 0.1)), lq
    if kind == "vaso":
        ob = mesh_obj("vaso", cone_mesh("vaso", 0.7, 0.85, 2.0, open_top=True), pmat("#CDEFFF", 0.05, alpha=0.3), loc)
        solidify(ob, 0.04)
        lq = mesh_obj("liquido", cone_mesh("lq", 0.66, 0.78, 1.4), pmat(liquid or "#FF9F1C", 0.1, alpha=0.85, emit=0.2),
                      (x, y, z + 0.05))
        return 2.0, Vector((x, y, z + 1.45)), lq
    if kind == "plato":
        mesh_obj("plato", cone_mesh("pl", 1.3, 1.7, 0.16), pmat("#FFFFFF", 0.25), loc)
        return 0.16, Vector((x, y, z + 0.16)), None
    if kind == "tabla":
        box("tabla", (3.4, 2.2, 0.16), (x, y, z + 0.08), pmat("#C68B59", 0.6), 0.05)
        return 0.16, Vector((x, y, z + 0.16)), None
    return 0.0, Vector((x, y, z)), None


PLANETAS = {
    "tierra": [(0.0, "#123E7C"), (0.46, "#2F7FD0"), (0.5, "#E2C98F"), (0.53, "#4C9A3F"), (0.68, "#2E6B2F"), (0.8, "#8C7853")],
    "marte": [(0.0, "#7A2E12"), (0.45, "#B5451B"), (0.6, "#D9733B"), (0.8, "#F2B880")],
    "luna": [(0.0, "#6E6E6E"), (0.5, "#9C9C9C"), (0.8, "#C9C9C9")],
    "jupiter": [(0.0, "#8D5A3B"), (0.3, "#D9B48F"), (0.5, "#F2E3C6"), (0.7, "#B9734A"), (0.9, "#EFD9B4")],
    "venus": [(0.0, "#B8860B"), (0.5, "#E8C37A"), (0.9, "#F7E2B0")],
    "sol": [(0.0, "#FF5400"), (0.5, "#FF8C00"), (0.9, "#FFD000")],
}


def planeta(kind, R, loc=(0, 0, 0)):
    m = bpy.data.materials.new("planeta")
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    if kind == "jupiter":
        tex = nt.nodes.new("ShaderNodeTexWave")
        tex.wave_type, tex.bands_direction = "BANDS", "Z"
        tex.inputs["Scale"].default_value = 2.5
        tex.inputs["Distortion"].default_value = 6
        fac = tex.outputs["Fac"]
    else:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 2.2 if kind == "tierra" else 4
        tex.inputs["Detail"].default_value = 10
        fac = tex.outputs["Fac"]
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    stops = PLANETAS.get(kind, PLANETAS["tierra"])
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = stops[0][0], rgba(stops[0][1])
    els[1].position, els[1].color = stops[1][0], rgba(stops[1][1])
    for p, c in stops[2:]:
        e = els.new(p)
        e.color = rgba(c)
    if kind == "tierra":
        ramp.color_ramp.interpolation = "CONSTANT"
    nt.links.new(fac, ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.7
    if kind == "sol":
        nt.links.new(ramp.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 6
    me = bpy.data.meshes.new("pl")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=R)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = mesh_obj("planeta", me, m, loc)
    if kind == "tierra":  # nubes + atmósfera
        cm = bpy.data.materials.new("nubes")
        try:
            cm.use_nodes = True
        except Exception:  # noqa: BLE001
            pass
        nt = cm.node_tree
        b = nt.nodes.get("Principled BSDF")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 4.5
        nz.inputs["Detail"].default_value = 8
        rp = nt.nodes.new("ShaderNodeValToRGB")
        rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = 0.55, 0.7
        nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
        nt.links.new(rp.outputs["Color"], b.inputs["Alpha"])
        b.inputs["Base Color"].default_value = rgba("#FFFFFF")
        cm.surface_render_method = "DITHERED"
        cl = mesh_obj("nubes", me.copy(), cm, loc)
        cl.scale = (1.02, 1.02, 1.02)
        cl.parent = ob
        cl.location = (0, 0, 0)
    if kind != "sol":
        am = bpy.data.materials.new("atm")
        try:
            am.use_nodes = True
        except Exception:  # noqa: BLE001
            pass
        nt = am.node_tree
        b = nt.nodes.get("Principled BSDF")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        b.inputs["Base Color"].default_value = (0, 0, 0, 1)
        b.inputs["Emission Color"].default_value = rgba("#6FB7FF" if kind == "tierra" else "#F4A261")
        b.inputs["Emission Strength"].default_value = 1.4
        nt.links.new(lw.outputs["Facing"], b.inputs["Alpha"])
        am.surface_render_method = "BLENDED"
        am.use_backface_culling = True
        at = mesh_obj("atm", me.copy(), am, loc)
        at.scale = (1.06, 1.06, 1.06)
    return ob


def text3d(S, body, size=1.0, color="#FFFFFF", emit=0.35):
    cu = bpy.data.curves.new("txt", "FONT")
    cu.body = body
    if S.font and os.path.exists(S.font):
        cu.font = bpy.data.fonts.load(S.font, check_existing=True)
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    cu.size, cu.extrude, cu.bevel_depth, cu.bevel_resolution = size, 0.12 * size, 0.025 * size, 2
    ob = link(bpy.data.objects.new("txt", cu))
    ob.rotation_euler = (math.radians(90), 0, 0)
    ob.data.materials.append(pmat(color, 0.35, emit=emit))
    return ob


def arrow(S, p0, p1, color, t0, t1):
    """Flecha 3D que crece de p0 a p1 entre t0 y t1; luego corren puntitos de luz por ella."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    L = d.length
    root = empty("flecha", p0)
    root.rotation_euler = d.to_track_quat("X", "Z").to_euler()
    shaft = mesh_obj("eje", cone_mesh("eje", 0.07, 0.07, 1.0, seg=16), pmat(color, 0.4, emit=0.6))
    shaft.rotation_euler = (0, math.radians(90), 0)
    shaft.parent = root
    head = mesh_obj("punta", cone_mesh("punta", 0.22, 0.0, 0.45, seg=24), pmat(color, 0.4, emit=0.6))
    head.rotation_euler = (0, math.radians(90), 0)
    head.parent = root
    S.anim(shaft, "scale")
    S.anim(head, "location", "scale")
    dots = [ball("flujo", pmat("#FFFFFF", 0.2, emit=8), 0.09, p0, sub=1) for _ in range(3)]
    for dd in dots:
        S.anim(dd, "location", "scale")

    def u(t):
        k = e_out((t - t0) / max(0.05, t1 - t0))
        ln = max(0.001, (L - 0.45) * k)
        shaft.scale = (1, 1, ln) if k > 0 else (0, 0, 0)
        head.location = (ln, 0, 0)
        head.scale = (1, 1, 1) if k > 0 else (0, 0, 0)
        for j, dd in enumerate(dots):
            if t < t1:
                dd.scale = (0, 0, 0)
                continue
            q = ((t - t1) * 0.9 + j / 3) % 1.0
            dd.location = p0 + d * (q * (L - 0.3) / L)
            s = 0.09 * math.sin(math.pi * q)
            dd.scale = (s, s, s)
    S.up(u)


def appear(t, t0, mode="cae", dur=0.34):
    """(dz, escala xy, escala z) para un objeto que entra en t0 (cae rebotando o salta de la nada)."""
    if t < t0 - (dur if mode == "cae" else 0):
        return 0, 0, 0
    if mode == "cae":
        k = c01((t - (t0 - dur)) / dur)
        dz = 3.2 * (1 - e_in(k))
        dt = t - t0
        sq = 0.28 * math.exp(-dt * 9) * math.sin(dt * 28) if dt > 0 else 0
        return dz, 1 + sq * 0.6, 1 - sq
    s = e_back((t - t0) / 0.32, 2.4)
    return 0, s, s


def bob(t, ph=0.0, a=0.05):
    return a * math.sin(2 * math.pi * 0.7 * t + ph)


# ------------------------------------------------------------------ interacciones entre mallas


def _modelo_ref(o):
    return catalogo.modelo_de(o.get("png")) if catalogo else None


def _huevo_bol(S):
    """El huevo golpea el borde, se separa en dos cascarones y la yema cae al bol."""
    H, top, liquid = recipiente("bol", liquid="#F6D365")
    tm = S.t_of(0, S.tm)
    halves = [S.modelo("huevo", 0.85, (0, 0, 0), uv=uv, piece=True)
              for uv in ((0, 0, 0.5, 1), (0.5, 0, 1, 1))]
    yolk = ball("yema", pmat("#FFAE18", 0.18, emit=0.15), 0.28)
    white = ball("clara", pmat("#F8F6E9", 0.12, alpha=0.75), 0.4)
    S.anim(yolk, "location", "scale")
    S.anim(white, "location", "scale")
    for h in halves:
        S.anim(h, "location", "rotation_euler", "scale")
    S.anim(liquid, "scale")
    for j, h in enumerate(halves):
        side = -1 if j == 0 else 1

        def shell(t, h=h, side=side):
            k = e_in((t - tm + 0.5) / 0.5)
            split = e_out((t - tm) / 0.34)
            h.location = (side * (0.17 + 0.42 * split), -0.06 - 0.13 * split,
                          top.z + 0.37 + 1.45 * (1 - k) + 0.28 * split)
            h.rotation_euler = (0, side * 0.8 * split, side * 0.3 * split)
            h.scale = (1, 1, 1)
        S.up(shell)

    def contents(t):
        k = e_in((t - tm) / 0.48)
        visible = 1 if t >= tm else 0.001
        yolk.location = (0, -0.12, top.z + 0.38 * (1 - k) - 0.05 * k)
        yolk.scale = (0.25 * visible, 0.25 * visible, 0.25 * visible * (1 - 0.55 * k))
        white.location = (0, -0.12, top.z + 0.18 * (1 - k) - 0.04 * k)
        white.scale = (0.36 * visible, 0.36 * visible, 0.035 * visible * (1 + k))
        liquid.scale = (1 + 0.035 * k, 1 + 0.035 * k, 1)
    S.up(contents)
    splash(S, top, tm + 0.48, "#F6D365", n=8, speed=1.2, up=1.4, r=0.035)
    S.cam_fn = lambda t: ((0, 0, H + 0.65), S.fit(3.2, 3.4), -18, 25, 35)


def _microondas(S):
    """Puerta con bisagra: al cerrarse las ondas penetran la comida y esta gira/vibra."""
    tm = S.tm
    root = S.modelo("microondas", 3.8, (0, 0, 0))
    geo = root.children[0].children[0]
    art = {ob.name.rsplit("_", 1)[-1]: ob for ob in geo.children if ob.name.startswith("art_microondas_")}
    door, plate = art["puerta"], art["plato"]
    S.anim(door, "rotation_euler")
    S.anim(plate, "rotation_euler", "scale")
    # Centro de la cavidad: ondas tangibles que progresan desde el lateral hasta la taza.
    waves = [S.modelo("onda", 0.30, (0, 0, 0)) for _ in range(3)]
    for wave in waves:
        S.anim(wave, "location", "scale", "rotation_euler")

    def action(t):
        # Abre al principio, cierra para calentar, reabre al final.
        opening = e_io(t / 0.35)
        shut = e_io((t - tm) / 0.36)
        reopen = e_io((t - (S.D - 0.48)) / 0.38)
        door.rotation_euler.z = -1.35 * (opening * (1 - shut) + reopen)
        heat = c01((t - tm - 0.32) / 0.2) * (1 - reopen)
        plate.rotation_euler.z = heat * (t - tm) * 3.5
        plate.scale = (1 + 0.025 * heat * math.sin(t * 28),) * 3
        for i, wave in enumerate(waves):
            k = ((t - tm - 0.35) * 2.6 - i * 0.31) % 1.0
            wave.location = (-0.34 + 0.35 * k, -0.42 + 0.18 * k, 0.93 + 0.12 * i)
            wave.rotation_euler = (math.pi / 2, 0, 0)
            wave.scale = (0.17 * heat * (1 - k * 0.65),) * 3
    S.up(action)
    S.cam_fn = lambda t: ((0, 0, 1.4), S.fit(4.7, 4.0) * 1.12, -15, 15, 35)


def _machacar_platano(S):
    """Plátano entra al bol y el batidor lo presiona hasta formar puré visible."""
    H, top, liquid = recipiente("bol", liquid="#F2CD62")
    tm = S.t_of(0, S.tm)
    banana = S.modelo("platano", 1.1, (0, 0, 0))
    whisk = S.modelo("batidor", 1.5, (0.1, -0.1, 1.2))
    S.anim(banana, "location", "rotation_euler", "scale")
    S.anim(whisk, "location", "rotation_euler")
    S.anim(liquid, "scale")

    def mash(t):
        fall = e_in((t - tm + 0.48) / 0.48)
        m = e_out((t - tm - 0.14) / 0.75)
        press = max(0, math.sin((t - tm - 0.12) * 22)) * m
        banana.location = (0, -0.25, top.z + 2.2 * (1 - fall) - 0.06 - 0.04 * m)
        banana.rotation_euler = (0, 0.18 * fall, 0.15 * fall)
        banana.scale = (1 + 0.22 * m, 1 + 0.28 * m, 1 - 0.52 * m)
        whisk.location = (0.12 * math.sin(t * 11) * m, -0.15, top.z + 1.28 - 0.65 * m - 0.2 * press)
        whisk.rotation_euler = (0, -0.2, 0.3 * math.sin(t * 11) * m)
        liquid.scale = (1 + 0.1 * m, 1 + 0.1 * m, 1)
    S.up(mash)
    S.cam_fn = lambda t: ((0, 0, H + 0.7), S.fit(3.5, 3.7), -20, 24, 35)


def _batir_bol(S):
    H, top, liquid = recipiente("bol", liquid="#F6D365")
    whisk = S.modelo("batidor", 1.65, (0.25, -0.05, top.z - 0.18))
    S.anim(whisk, "rotation_euler", "location")
    S.anim(liquid, "scale", "rotation_euler")
    tm = S.tm

    def mix(t):
        k = e_io((t - tm) / 0.3)
        whisk.location = (0.3 * math.cos(t * 13) * k, 0.22 * math.sin(t * 13) * k, top.z - 0.18 + 0.12 * math.sin(t * 22) * k)
        whisk.rotation_euler = (0.22 * k, -0.25 * k, t * 13 * k)
        liquid.scale = (1 + 0.08 * k * math.sin(t * 12), 1 - 0.08 * k * math.sin(t * 12), 1)
        liquid.rotation_euler.z = t * 4 * k
    S.up(mix)
    S.cam_fn = lambda t: ((0, 0, H + 0.6), S.fit(3.2, 3.2), -15, 28, 35)


# ------------------------------------------------------------------ plantillas


def t_presenta(S):
    if S.spec.get("condensacion"):
        spoon = S.modelo("cuchara", 3.6, (1.17, 0, 1.1))
        spoon.rotation_euler.x = math.radians(53)
        surface = spoon.children[0].children[0]
        water = pmat("#67DFFF", 0.08, emit=0.18)
        for j, (x, y, radius) in enumerate(((0, 0, .067), (.19, .09, .042), (-.2, -.08, .051),
                                            (.08, -.15, .036), (-.11, .14, .039), (.27, -.06, .032))):
            z = .08 + .1 * math.sqrt(1 - (x / .42)**2 - (y / .28)**2)
            drop = ball("condensacion", water, radius, (-.7 + x, y, z))
            drop.parent = surface
            S.anim(drop, "scale")
            def grow(t, drop=drop, delay=j * .07, radius=radius):
                k = radius * max(.001, min(1., (t / S.D - delay) * 1.8))
                drop.scale = (k, k, .8 * k)
            S.up(grow)
        S.cam_fn = lambda t: ((0, 0, 1.25), lerp(4.2, 2.65, e_io(t / S.D)), 6, 14, 35)
        return
    obs = S.objs() or []
    n = max(1, len(obs))
    size = float(S.spec.get("tam", {1: 2.2, 2: 1.7, 3: 1.35}.get(n, 1.1)))
    xs = spread(n, size * 0.98)
    mode = "cae" if S.floor else "pop"
    zc = 0 if S.floor else -size / 2
    for i, o in enumerate(obs):
        r = S.sticker(o["png"], size, (xs[i], 0, zc))
        t0 = S.t_of(i, 0.12 + 0.28 * i)
        if i == 0 and S.spec.get("entrada") == "zoom":
            t0 = -0.2  # primera toma: sujeto grande visible antes de que empiece la narración

        def u(t, r=r, t0=t0, x=xs[i], i=i):
            dz, sx, sz = appear(t, t0, mode)
            r.location = (x, 0, zc + dz + (bob(t, i) if t > t0 + 0.4 else 0))
            r.scale = (sx, sx, sz)
            r.rotation_euler = (0, 0.06 * math.sin(t * 2.2 + i), 0)
        S.up(u)
    w = n * size * 1.1
    dist = S.fit(w, size * 1.6)
    S.cam_fn = lambda t: ((0, 0, size * 0.5 + zc), dist * lerp(1.12, 0.92, e_io(t / S.D)), lerp(-16, 14, e_io(t / S.D)),
                          10, 35)


def t_cae(S):
    obs = S.objs()
    if obs and S.spec.get("recipiente") == "bol" and _modelo_ref(obs[0]) == "huevo":
        _huevo_bol(S)
        return
    if obs and S.spec.get("recipiente") == "bol" and _modelo_ref(obs[0]) == "platano":
        _machacar_platano(S)
        return
    kind = S.spec.get("recipiente", "olla")
    H, top, lq = recipiente(kind, (0, 0, 0), S.spec.get("liquido"))
    obs = S.objs()
    liquid = lq is not None and kind in ("olla", "bol", "vaso", "sarten")
    size = 1.15 if kind != "vaso" else 0.8
    for i, o in enumerate(obs):
        t0 = S.t_of(i, 0.45 + 0.45 * i)
        x0 = (i % 3 - 1) * 0.35
        r = S.sticker(o["png"], size, (x0, 0, 0))

        def u(t, r=r, t0=t0, x0=x0, i=i):
            if t < t0 - 0.5:
                r.scale = (0, 0, 0)
                return
            if t < t0:
                k = e_in((t - (t0 - 0.5)) / 0.5)
                r.location = (x0, 0, lerp(7.5, top.z - size * 0.3, k))
                r.scale = (0.9, 0.9, 1.15)
                r.rotation_euler = (0, (1 - k) * 0.8 * (1 if i % 2 else -1), 0)
                return
            dt = t - t0
            sink = e_out(dt / 0.45) * (size * 0.45 if liquid else 0)
            if liquid and S.spec.get("flota"):
                sink = size * (.26 + .23 * math.exp(-dt * 3) * math.sin(dt * 10))
            bz = 0 if liquid else 0.4 * abs(math.sin(dt * 9)) * math.exp(-dt * 6)
            r.location = (x0, 0, top.z - size * 0.3 - sink + bz + (bob(t, i, 0.04) if liquid else 0))
            sq = 0.25 * math.exp(-dt * 8) * math.sin(dt * 30)
            r.scale = (1 + sq * 0.5, 1 + sq * 0.5, 1 - sq)
            r.rotation_euler = (0, 0.12 * math.sin(t * 3 + i) * (1 if liquid else 0), 0)
        S.up(u)
        if liquid:
            splash(S, top + Vector((x0, 0, 0)), t0, S.spec.get("liquido", "#E9A23B"), n=14, speed=2.6, up=4.2)
        else:
            puffs(S, top + Vector((x0, 0, 0)), t0, n=4, color="#FFFFFF", spread_=0.9, size=0.25, life=0.6)
    if lq is not None and liquid:  # el líquido sube un poco con cada ingrediente
        S.anim(lq, "location")
        z0 = lq.location.z
        ts = [S.t_of(i, 0.45 + 0.45 * i) for i in range(len(obs))]

        def ul(t):
            lq.location.z = z0 + 0.04 * sum(1 for x in ts if t > x) + 0.015 * math.sin(t * 7)
        S.up(ul)
    dist = S.fit(3.4, 3.6)
    S.cam_fn = lambda t: ((0, 0, lerp(H + 0.9, H * 0.6 + 0.2, e_io(t / S.D))), dist, lerp(24, 6, e_io(t / S.D)),
                          lerp(30, 20, e_io(t / S.D)), 35)


def t_corta(S):
    H, top, _ = recipiente("tabla", (0, 0, 0))
    obs = S.objs()
    png = obs[0]["png"]
    size = 1.9
    tm = S.tm
    halves = [S.sticker(png, size, (0, 0, H), uv=(0, 0, 0.5, 1), billboard=False, piece=True),
              S.sticker(png, size, (0, 0, H), uv=(0.5, 0, 1, 1), billboard=False, piece=True)]
    base = [Vector(h.location) for h in halves]
    for j, h in enumerate(halves):
        sgn = -1 if j == 0 else 1

        def u(t, h=h, b0=base[j], sgn=sgn):
            dt = t - tm
            k = e_out(dt / 0.35) if dt > 0 else 0
            h.location = b0 + Vector((sgn * 0.55 * k, 0, 0))
            h.rotation_euler = (0, -sgn * 0.42 * e_back(dt / 0.45) if dt > 0 else 0, 0)
            s = e_back((t - 0.05) / 0.3)
            h.scale = (s, s, s)
        S.up(u)
    knife_png = S.spec.get("_cuchillo")
    if knife_png or _modelo_ref(obs[0]) == "platano":
        kn = S.modelo("cuchillo", 1.9, (0, -0.4, 0))

        def uk(t):
            dt = t - tm
            if dt < -0.45:
                z, x = 3.4, 0.9
            elif dt < 0:
                k = e_in((dt + 0.45) / 0.45)
                z, x = lerp(3.4, H + 0.05, k), lerp(0.9, 0.0, k)
            else:
                k = e_out(dt / 0.5)
                z, x = lerp(H + 0.05, 3.8, k), lerp(0.0, -1.5, k)
            kn.location = (x, -0.4, z)
            kn.rotation_euler = (0, 0.5 if dt < 0 else 0.5 - 0.6 * e_out(dt / 0.3), 0)
        S.up(uk)
    splash(S, top + Vector((0, -0.2, size * 0.45)), tm, S.spec.get("liquido", "#F4A261"), n=10, speed=2.0, up=2.6,
           r=0.05, life=0.8)
    S.punches.append(tm)
    dist = S.fit(3.2, 3.4)
    S.cam_fn = lambda t: ((0, 0, H + size * 0.5), dist * lerp(1.15, 0.85, e_io(t / S.D)), lerp(-12, 10, e_io(t / S.D)),
                          lerp(18, 12, e_io(t / S.D)), 35)


def t_crece(S):
    obs = S.objs()
    tm = S.tm
    big = float(S.spec.get("escala", 6.0))
    ref_png = obs[1]["png"] if len(obs) > 1 else S.spec.get("_ref")
    main = S.sticker(obs[0]["png"], 1.0, (-0.7, 0, 0))
    if ref_png:
        ref = S.sticker(ref_png, 0.9, (0.75, -0.2, 0))

        def ur(t):
            ref.scale = (e_back((t - 0.05) / 0.3),) * 3
            ref.location = (0.75 + 0.3 * e_out((t - tm) / 0.9), -0.2, 0)
        S.up(ur)

    def u(t):
        g = lerp(0.75, big, e_back((t - tm) / 0.9, 1.3)) if t > tm else 0.75 * e_back((t - 0.05) / 0.3)
        wob = 0.04 * math.sin(t * 18) * math.exp(-max(0, t - tm - 0.9) * 4) if t > tm else 0
        main.scale = (g * (1 + wob), g * (1 + wob), g * (1 - wob))
        main.location = (-0.7 - 0.35 * (g - 0.75), 0, 0)
    S.up(u)
    if tm + 0.85 < S.D:
        S.shakes.append(tm + 0.85)
        puffs(S, Vector((-0.7, 0, 0.1)), tm + 0.8, n=8, color="#E9E3D5", spread_=3.0, size=0.6, life=1.2)

    def cam(t):
        k = e_io((t - tm + 0.1) / 1.1)
        g = lerp(0.75, big, k)
        return ((lerp(0.0, -0.9 - 0.35 * (g - 0.75), k), 0, lerp(0.6, g * 0.5, k)), lerp(5.0, S.fit(g * 1.3, g * 1.4), k),
                lerp(10, -8, k), lerp(8, 4, k), 35)
    S.cam_fn = cam


def t_explota(S):
    obs = S.objs()
    tm = S.tm
    size = 2.0
    zc = 0 if S.floor else -1.0
    png = obs[0]["png"]
    r = S.sticker(png, size, (0, 0, zc))
    t_in = -0.3 if S.spec.get("entrada") == "zoom" else 0.03  # primera toma: el objeto ya está en el frame 1

    def u(t):
        if t >= tm:
            r.scale = (0, 0, 0)
            return
        k = c01(t / max(0.1, tm))
        j = 0.07 * k * k
        s = e_back((t - t_in) / 0.3) * (1 + 0.12 * k * k)
        r.location = (math.sin(t * 77) * j, 0, zc + abs(math.sin(t * 59)) * j)
        r.scale = (s, s, s)
    S.up(u)
    explosion(S, Vector((0, 0, zc + 1.0)), tm, 1.0, [png])
    S.punches.append(tm)
    dist = S.fit(4.8, 5.0)
    S.cam_fn = lambda t: ((0, 0, zc + 1.2), dist * lerp(1.0, 1.12, e_io((t - tm) / 1.2)), lerp(-14, 10, e_io(t / S.D)),
                          9, 35)


def t_choque(S):
    obs = S.objs()
    tm = S.tm
    a_png, b_png = obs[0]["png"], (obs[1]["png"] if len(obs) > 1 else obs[0]["png"])
    zc = 1.0 if S.floor else 0.0
    A = S.sticker(a_png, 1.7, (0, 0, 0))
    B = S.sticker(b_png, 1.7, (0, 0, 0))
    t_start = max(0.0, tm - 1.1)
    for ob, sgn in ((A, -1), (B, 1)):
        def u(t, ob=ob, sgn=sgn):
            if t >= tm:
                ob.scale = (0, 0, 0)
                return
            k = c01((t - t_start) / max(0.2, tm - t_start)) ** 1.6
            ob.location = (sgn * lerp(5.0, 0.85, k), 0, lerp(zc + 1.6, zc - 0.85, k))
            ob.rotation_euler = (0, sgn * t * 4, 0)
            ob.scale = (1, 1, 1)
        S.up(u)
    explosion(S, Vector((0, 0, zc)), tm, 1.1, [a_png, b_png])
    dist = S.fit(6.5, 4)
    S.cam_fn = lambda t: ((0, 0, zc + 0.3), dist * lerp(1.05, 0.95, e_io(t / S.D)), lerp(8, -6, e_io(t / S.D)), 8, 35)


def t_proceso(S):
    obs = S.objs()[:4]
    names = {_modelo_ref(o) for o in obs}
    if "microondas" in names or ("magnetron" in names and "onda" in names):
        _microondas(S)
        return
    n = len(obs)
    gap = 3.3
    xs = [i * gap for i in range(n)]
    size = 1.5
    zc = 0 if S.floor else -0.75
    times = [S.t_of(i, 0.15 + i * (S.D - 0.5) / max(1, n)) for i in range(n)]
    for i, o in enumerate(obs):
        r = S.sticker(o["png"], size, (xs[i], 0, zc))

        def u(t, r=r, t0=times[i], x=xs[i], i=i):
            dz, sx, sz = appear(t, t0, "pop")
            r.location = (x, 0, zc + dz + (bob(t, i, 0.04) if t > t0 + 0.3 else 0))
            r.scale = (sx, sx, sz)
        S.up(u)
        if i:
            arrow(S, (xs[i - 1] + size * 0.55, 0, zc + size * 0.45), (xs[i] - size * 0.55, 0, zc + size * 0.45),
                  S.acc, times[i] - 0.4, times[i] - 0.05)
    dist = S.fit(gap * 1.25 + size, 3)

    def cam(t):
        fx = xs[0]
        for i in range(1, n):  # el foco viaja al paso que se está diciendo
            fx = lerp(fx, xs[i] - gap * 0.45, e_io((t - (times[i] - 0.55)) / 0.6))
        if n <= 2:
            fx = lerp(xs[0], xs[-1], 0.5) if n == 2 else xs[0]
            fx -= 0.0
        return ((fx, 0, zc + size * 0.55), dist, lerp(14, 4, e_io(t / S.D)), 14, 35)
    S.cam_fn = cam


def t_interior(S):
    obs = S.objs()
    if obs and _modelo_ref(obs[0]) == "microondas":
        _microondas(S)
        return
    tm = S.tm
    size = 2.8
    zc = 0 if S.floor else -1.3
    png = obs[0]["png"]
    halves = [S.sticker(png, size, (0, 0, zc), uv=(0, 0, 0.5, 1), billboard=False, piece=True),
              S.sticker(png, size, (0, 0, zc), uv=(0.5, 0, 1, 1), billboard=False, piece=True)]
    for j, h in enumerate(halves):
        sgn = -1 if j == 0 else 1
        b0 = Vector(h.location)

        def u(t, h=h, b0=b0, sgn=sgn):
            dt = t - tm
            k = e_back(dt / 0.55, 1.2) if dt > 0 else 0
            h.location = b0 + Vector((sgn * 1.75 * k, 0.25 * k, bob(t, sgn, 0.04)))
            h.rotation_euler = (0, -sgn * 0.3 * k, sgn * 0.5 * k)
            s = e_back((t - 0.03) / 0.3)
            h.scale = (s, s, s)
        S.up(u)
    inner = obs[1:4] or obs[:1]
    xs = spread(len(inner), 1.05)
    for i, o in enumerate(inner):
        r = S.sticker(o["png"], 1.0, (xs[i], 0.1, zc + size * 0.3))
        t0 = max(tm + 0.2 + 0.2 * i, S.t_of(i + 1, 0))

        def ui(t, r=r, t0=t0, x=xs[i], i=i):
            _, sx, sz = appear(t, t0, "pop")
            r.scale = (sx, sx, sz)
            r.location = (x, 0.1, zc + size * 0.3 + bob(t, i, 0.06))
        S.up(ui)
    sparkles(S, Vector((0, 0, zc + size * 0.5)), tm + 0.1, 16, 2.2)
    flash_light(S, Vector((0, -0.6, zc + size * 0.5)), tm + 0.1, 1500, "#FFF3B0")
    S.punches.append(tm)
    dist = S.fit(4.6, 4.4)
    S.cam_fn = lambda t: ((0, 0, zc + size * 0.5), dist * lerp(1.35, 0.95, e_io(t / S.D)), lerp(-10, 8, e_io(t / S.D)),
                          8, 35)


def _fmt_num(val, tpl):
    """Formatea val como el número de muestra (comas y decimales iguales)."""
    dec = len(tpl.split(".")[1]) if "." in tpl else 0
    s = f"{val:,.{dec}f}" if "," in tpl else f"{val:.{dec}f}"
    return s


def t_cifra(S):
    body = str(S.spec.get("texto") or "?")
    tm = S.tm
    zc = 1.6 if S.floor else 0.0
    ob = text3d(S, body, 1.0, S.spec.get("color_texto", "#FFD60A" if S.dark else S.acc), 0.6 if S.dark else 0.15)
    bpy.context.view_layer.update()
    width = max(0.1, ob.dimensions.x)
    sz = min(3.3 / width, 2.4)
    ob.data.size = sz
    ob.data.extrude = 0.12 * sz
    ob.location = (0, 0, zc)
    S.anim(ob, "scale", "location")
    m = re.match(r"^([^\d]*)([\d][\d.,]*)(.*)$", body)
    contar = bool(m) and S.spec.get("contar", True)
    if contar:
        pre, num, suf = m.groups()
        try:
            val = float(num.replace(",", ""))
        except ValueError:
            contar = False
    if contar:
        def h(scene, *a):
            t = (scene.frame_current - 1 + scene.frame_subframe) / S.fps
            k = e_out(t / max(0.2, tm))
            ob.data.body = pre + _fmt_num(val * k, num) + suf if k < 1 else body
        bpy.app.handlers.frame_change_pre.append(h)
    base = Vector((0, 0, zc))

    def u(t):
        dt = t - tm
        if dt < 0:
            s = e_back((t - 0.02) / 0.3) * (0.85 if contar else 0.55)
            ob.scale = (s, s, s)
        else:
            s = lerp(2.2, 1.0, e_out(dt / 0.18)) if dt < 0.18 else 1 + 0.05 * math.exp(-(dt - 0.18) * 7) * math.sin(dt * 40)
            ob.scale = (s, s, s)
        ob.location = base + Vector((0, 0, bob(t, 0, 0.04)))
    S.up(u)
    S.shakes.append(tm + 0.12)
    ring(S, Vector((0, 0.3, zc)), tm + 0.1, S.acc, 3.5, 0.5, flat=False)
    sparkles(S, Vector((0, 0, zc)), tm + 0.1, 12, 2.4)
    obs = S.objs()
    for i, o in enumerate(obs[:2]):  # objeto decorativo arriba / abajo
        r = S.sticker(o["png"], 1.3, (0, 0.6, 0))
        pos = Vector((1.3 * (1 if i else -1), 0.6, zc + (1.25 if i == 0 else -1.6)))

        def ud(t, r=r, pos=pos, i=i):
            _, sx, _sz = appear(t, max(0.1, tm - 0.4) + 0.15 * i, "pop")
            r.scale = (sx, sx, sx)
            r.location = pos + Vector((0, 0, bob(t, i, 0.08)))
            r.rotation_euler = (0, 0.15 * math.sin(t * 2.5 + i), 0)
        S.up(ud)
    dist = S.fit(4.6, 4.8)
    S.cam_fn = lambda t: ((0, 0, zc), dist * lerp(1.1, 0.95, e_io(t / S.D)), lerp(-18, 16, e_io(t / S.D)), 5, 35)


def t_compara(S):
    obs = S.objs()[:3]
    n = max(2, len(obs))
    vals = [float(v) for v in (S.spec.get("valores") or [1, 2])][:n]
    while len(vals) < n:
        vals.append(vals[-1])
    labels = list(S.spec.get("etiquetas") or [])
    mx = max(vals) or 1
    xs = spread(n, 1.9)
    cols = [S.acc, "#3A86FF", "#06D6A0"]
    heights = [max(0.3, 3.6 * v / mx) for v in vals]
    times = [S.t_of(i, 0.2 + 0.5 * i) for i in range(n)]
    top_h = max(heights)
    for i in range(n):
        bar = box("barra", (1.2, 1.2, 1.0), (xs[i], 0, 0), pmat(cols[i % 3], 0.4, emit=0.15), 0.04)
        bar.location.z = 0
        S.anim(bar, "location", "scale")
        r = S.sticker(obs[i]["png"], 1.1, (xs[i], 0, 0)) if i < len(obs) else None
        lab = None
        if i < len(labels) and labels[i]:
            lab = text3d(S, str(labels[i]), 0.46, "#FFFFFF", 0.6)
            S.anim(lab, "location", "scale")

        def u(t, bar=bar, r=r, lab=lab, x=xs[i], h=heights[i], t0=times[i]):
            k = e_out((t - t0) / 0.8)
            hh = max(0.001, h * k)
            bar.scale = (1.2, 1.2, hh)
            bar.location = (x, 0, hh / 2)
            if r:
                _, sx, sz = appear(t, t0 - 0.1, "pop")
                r.location = (x, 0, hh)
                r.scale = (sx, sx, sz)
            if lab:
                s = e_back((t - t0 - 0.75) / 0.3)
                lab.location = (x, -0.66, max(0.35, hh * 0.5))
                lab.scale = (s, s, s)
        S.up(u)
    dist = S.fit(n * 1.9 + 0.6, top_h + 2.6)
    S.cam_fn = lambda t: ((0, 0, lerp(0.8, (top_h + 1.4) / 2, e_io(t / S.D))), dist, lerp(-14, 12, e_io(t / S.D)),
                          lerp(3, 12, e_io(t / S.D)), 35)


def t_lluvia(S):
    obs = S.objs() or []
    tm = S.tm
    rng = S.rng
    n = int(S.spec.get("cantidad", 26))
    for k in range(n):
        o = obs[k % len(obs)]
        x, y = rng.uniform(-2.6, 2.6), rng.uniform(-1.4, 1.8)
        zl = rng.uniform(0, 0.5) if S.floor else rng.uniform(-2.5, 2.5)
        t0 = rng.uniform(max(0.05, tm - 0.3), max(tm + 0.2, S.D * 0.85))
        r = S.sticker(o["png"], rng.uniform(0.7, 1.0), (x, y, zl))
        spin = rng.uniform(-1, 1)

        def u(t, r=r, x=x, y=y, zl=zl, t0=t0, spin=spin):
            if t < t0 - 0.5:
                r.scale = (0, 0, 0)
                return
            if t < t0:
                k = e_in((t - (t0 - 0.5)) / 0.5)
                r.location = (x, y, lerp(zl + 7, zl, k))
                r.rotation_euler = (0, spin * (1 - k) * 2, 0)
            else:
                dt = t - t0
                r.location = (x, y, zl + 0.35 * abs(math.sin(dt * 9)) * math.exp(-dt * 7))
                r.rotation_euler = (0, spin * 0.3, 0)
            r.scale = (1, 1, 1)
        S.up(u)
    dist = S.fit(5.4, 4)
    S.cam_fn = lambda t: ((0, 0, lerp(2.2, 0.8, e_io(t / S.D))), dist, lerp(-20, 15, e_io(t / S.D)),
                          lerp(32, 12, e_io(t / S.D)), 35)


def t_orbita(S):
    obs = S.objs()
    names = [_modelo_ref(o) for o in obs]
    if "microondas" in names and "onda" in names:
        _microondas(S)
        return
    if "tierra" in names and "luna" in names:
        earth = S.modelo("tierra", 2.6, (0, 0, -1.3))
        moon = S.modelo("luna", 0.85, (2.5, 0, -0.4))
        S.anim(earth, "rotation_euler", "scale")
        S.anim(moon, "location", "rotation_euler", "scale")
        tide = [S.modelo("ola", 0.38, (0, 0, 0)) for _ in range(2)]
        for w in tide:
            S.anim(w, "location", "scale", "rotation_euler")

        def orbital(t):
            a = 1.5 * t - 0.9
            pos = Vector((2.55 * math.cos(a), -2.55 * math.sin(a) * 0.55, -0.25 + 0.42 * math.sin(a)))
            moon.location = pos
            moon.rotation_euler.z = a  # rotación síncrona: siempre muestra la misma cara.
            earth.rotation_euler.z = 0.42 * t
            pull = 0.09 * math.sin(a * 2)
            earth.scale = (1 + pull * math.cos(a), 1 + pull * math.sin(a), 1)
            for j, w in enumerate(tide):
                side = 1 if j == 0 else -1
                w.location = side * Vector((1.16 * math.cos(a), 1.16 * math.sin(a) * 0.55, 0.6))
                w.location.z = -0.6 + 0.1 * math.sin(a * 2)
                w.rotation_euler.z = a + (0 if side > 0 else math.pi)
                w.scale = (0.75 + abs(pull),) * 3
        S.up(orbital)
        S.cam_fn = lambda t: ((0, 0, 0), S.fit(6.6, 4.7) * 1.15, -18, 20, 35)
        return
    zc = 1.4 if S.floor else 0.0
    c = S.sticker(obs[0]["png"], 2.4, (0, 0, zc - 1.2))

    def uc(t):
        _, sx, sz = appear(t, -0.2 if S.spec.get("entrada") == "zoom" else 0.05, "pop")
        c.scale = (sx, sx, sz)
        c.location = (0, 0, zc - 1.2 + bob(t, 0, 0.05))
    S.up(uc)
    sats = obs[1:5] or obs[:1]
    for i, o in enumerate(sats):
        R = 2.2 + 0.3 * i
        inc = math.radians(15 + 18 * i)
        ph = 2 * math.pi * i / len(sats)
        r = S.sticker(o["png"], 1.1, (R, 0, zc))
        t0 = S.t_of(i + 1, 0.2 + 0.3 * i)
        if S.spec.get("entrada") == "zoom":
            t0 = min(t0, -0.2 + 0.08 * i)  # primera toma: la acción ya está en el frame 1 (apertura en plena acción)

        def u(t, r=r, R=R, inc=inc, ph=ph, t0=t0):
            a = ph + t * 1.5
            _, sx, sz = appear(t, t0, "pop")
            r.location = (R * math.cos(a), R * math.sin(a) * math.cos(inc), zc - 0.4 + R * math.sin(a) * math.sin(inc))
            r.scale = (sx, sx, sz)
        S.up(u)
    dist = S.fit(5.6, 5.0)
    S.cam_fn = lambda t: ((0, 0, zc), dist, lerp(-25, 15, e_io(t / S.D)), lerp(24, 14, e_io(t / S.D)), 35)


def t_planeta(S):
    kind = S.spec.get("planeta", "tierra")
    R = 2.4
    pl = planeta(kind, R, (0, 0, 0))
    S.anim(pl, "rotation_euler")
    S.up(lambda t: setattr(pl, "rotation_euler", (math.radians(18), 0, 0.35 * t)))
    obs = S.objs()
    tm = S.tm
    if obs:
        imp = bool(S.spec.get("impacto", True))
        hit = Vector((-0.55, -0.7, 0.45)).normalized() * R
        st = S.sticker(obs[0]["png"], float(S.spec.get("tam", 1.2)), (0, 0, 0))
        start = Vector((7.5, -6, 5))
        t_start = max(0.0, tm - 1.4)

        def u(t):
            if imp:
                if t >= tm:
                    st.scale = (0, 0, 0)
                    return
                k = e_in((t - t_start) / max(0.2, tm - t_start))
                st.location = start.lerp(hit, k) - Vector((0, 0, 0.6))
                st.scale = (1, 1, 1)
                st.rotation_euler = (0, t * 3, 0)
            else:
                a = 0.8 * t + 0.6
                st.location = (3.6 * math.cos(a), -3.6 * math.sin(a) * 0.6, 0.8 * math.sin(a))
                s = e_back((t - 0.1) / 0.3)
                st.scale = (s, s, s)
        S.up(u)
        if imp:
            explosion(S, hit * 1.02, tm, 0.75, [])
            S.punches.append(tm)
    dist = S.fit(R * 2.6, R * 2.6)
    S.cam_fn = lambda t: ((0, 0, 0), dist * lerp(1.12, 0.95, e_io(t / S.D)), lerp(-22, 6, e_io(t / S.D)), 8, 40)


def t_cocina(S):
    obs = S.objs()
    names = {_modelo_ref(o) for o in obs}
    if "microondas" in names:
        _microondas(S)
        return
    if "batidor" in names or ("huevo" in names and S.spec.get("recipiente") == "bol"):
        if "huevo" in names:
            _huevo_bol(S)
        else:
            _batir_bol(S)
        return
    kind = S.spec.get("recipiente", "sarten")
    if kind not in ("sarten", "olla"):
        kind = "sarten"
    # fogón
    box("fogon", (3.6, 3.2, 0.12), (0, 0, 0.06), pmat("#1B1B1F", 0.3, 0.3), 0.04)
    cu = bpy.data.curves.new("llamac", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    pts = [(math.cos(a), math.sin(a), 0, 1) for a in [2 * math.pi * k / 20 for k in range(20)]]
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = c
    sp.use_cyclic_u = True
    cu.bevel_depth = 0.05
    fl = link(bpy.data.objects.new("llama", cu))
    fl.data.materials.append(pmat("#FF6B00", 0.3, emit=6))
    fl.location = (0, 0, 0.13)
    H, top, lq = recipiente(kind, (0, 0, 0.14), S.spec.get("liquido"))
    obs = S.objs()
    times = [S.t_of(i, 0.4 + 0.45 * i) for i in range(len(obs))]
    for i, o in enumerate(obs):
        x0 = (i % 3 - 1) * 0.55
        r = S.sticker(o["png"], 0.95, (x0, 0, 0))

        def u(t, r=r, t0=times[i], x0=x0, i=i):
            if t < t0 - 0.45:
                r.scale = (0, 0, 0)
                return
            if t < t0:
                k = e_in((t - (t0 - 0.45)) / 0.45)
                r.location = (x0, 0, lerp(6.5, top.z, k))
            else:
                dt = t - t0
                r.location = (x0, 0, top.z + 0.25 * abs(math.sin(dt * 10)) * math.exp(-dt * 6) + 0.02 * math.sin(t * 50 + i))
            r.scale = (1, 1, 1)
            r.rotation_euler = (0, 0.05 * math.sin(t * 9 + i), 0)
        S.up(u)
    t_heat = min(times) if times else 0.2
    for k in range(int((S.D - t_heat) / 0.22) + 1):  # vapor que sube
        puffs(S, top + Vector((S.rng.uniform(-0.7, 0.7), 0, 0.2)), t_heat + 0.1 + k * 0.22, n=2, color="#FFFFFF",
              spread_=1.0, rise=3.0, size=0.28, life=1.4, alpha=0.55)
    for t0 in times:
        splash(S, top + Vector((0, 0, 0.05)), t0, "#F6D365", n=8, speed=1.6, up=2.2, r=0.04, life=0.6)
    dist = S.fit(3.8, 3.6)
    S.cam_fn = lambda t: ((0, 0, top.z + 0.4), dist, lerp(-28, 6, e_io(t / S.D)), lerp(42, 34, e_io(t / S.D)), 35)


def _xray_mat(color="#38BDF8", alpha=0.22):
    m = bpy.data.materials.new("xray_shell")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = rgba(color)
    b.inputs["Emission Color"].default_value = rgba(color)
    b.inputs["Emission Strength"].default_value = 1.6
    b.inputs["Roughness"].default_value = 0.15
    b.inputs["Alpha"].default_value = alpha
    m.surface_render_method = "DITHERED"
    return m


def t_rayos_x(S):
    """Corte holográfico estilo Zack D Films: objeto exterior translúcido, anillo láser escaneando y núcleo brillante."""
    obs = S.objs()
    tm = S.tm
    zc = 0.0 if S.floor else -1.1
    size = 2.65
    outer = S.sticker(obs[0]["png"], size, (0, 0, zc)) if obs else S.modelo("bateria", size, (0, 0, zc))
    # Convertir mallas del objeto exterior en carcasa holográfica azul translúcida
    xmat = _xray_mat(S.spec.get("color_scan", "#38BDF8"), 0.24)
    def _recolor(ob):
        if ob.type == "MESH" and ob.data:
            ob.data.materials.clear()
            ob.data.materials.append(xmat)
        for ch in ob.children:
            _recolor(ch)
    _recolor(outer)
    # Anillo láser que barre de arriba a abajo
    cu = bpy.data.curves.new("scanring", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    pts = [(1.45 * math.cos(a), 1.45 * math.sin(a), 0, 1) for a in [2 * math.pi * k / 28 for k in range(28)]]
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = c
    sp.use_cyclic_u = True
    cu.bevel_depth = 0.045
    ring = link(bpy.data.objects.new("scanring", cu))
    ring.data.materials.append(pmat("#00F5D4", 0.1, emit=8.0))
    S.anim(ring, "location", "scale")
    # Objeto interno que brilla y aparece al pasar el escáner
    inner_spec = obs[1] if len(obs) > 1 else (obs[0] if obs else None)
    inner = S.sticker(inner_spec["png"], 1.25, (0, -0.05, zc + size * 0.26)) if inner_spec else S.modelo("rayo", 1.25, (0, -0.05, zc + size * 0.26))

    def u(t):
        _, sx, sz = appear(t, -0.15 if S.spec.get("entrada") == "zoom" else 0.05, "pop")
        outer.scale = (sx, sx, sz)
        outer.location = (0, 0, zc + bob(t, 0, 0.04))
        # Barrido vertical suave del láser
        scan_z = zc + 0.15 + (size * 0.92) * (0.5 + 0.5 * math.sin(t * 3.4 - 0.8))
        ring.location = (0, 0, scan_z)
        pulse = 1.0 + 0.06 * math.sin(t * 14)
        ring.scale = (pulse, pulse, 1.0)
        # El núcleo aparece/pulsa en tm
        s_in = e_back((t - max(0.05, tm - 0.12)) / 0.35, 1.8)
        boost = 1.0 + (0.14 * math.sin((t - tm) * 10) * math.exp(-max(0.0, t - tm) * 2.5) if t >= tm else 0.0)
        inner.scale = (s_in * boost, s_in * boost, s_in * boost)
        inner.location = (0, -0.05, zc + size * 0.26 + bob(t, 1.5, 0.06))
    S.up(u)
    sparkles(S, Vector((0, 0, zc + size * 0.5)), tm, 18, 2.0)
    flash_light(S, Vector((0, -0.8, zc + size * 0.5)), tm, 1800, "#38BDF8")
    S.punches.append(tm)
    dist = S.fit(3.8, 4.4)
    S.cam_fn = lambda t: ((0, 0, zc + size * 0.48), dist * lerp(1.18, 0.86, e_io(t / S.D)),
                          lerp(-22, 18, e_io(t / S.D)), lerp(14, 6, e_io(t / S.D)), 38)


def t_vs(S):
    """Enfrentamiento dinámico: dos objetos 3D chocan en pantalla dividida con rayo divisor y insignia VS."""
    obs = S.objs()
    tm = S.tm
    zc = 0.0 if S.floor else -1.0
    left_o = S.sticker(obs[0]["png"], 1.9, (-1.65, 0, zc)) if obs else S.modelo("fuego", 1.9, (-1.65, 0, zc))
    right_o = S.sticker(obs[1]["png"], 1.9, (1.65, 0, zc)) if len(obs) > 1 else S.modelo("hielo", 1.9, (1.65, 0, zc))
    # Divisor brillante vertical + insignia VS en coral contrastante
    div = box("vs_div", (0.09, 0.09, 4.6), (0, 0.1, zc + 1.4), pmat("#FFD60A", 0.15, emit=7.0), bevel=0.02)
    S.anim(div, "scale", "rotation_euler")
    badge = text3d(S, str(S.spec.get("texto") or "VS"), 1.05, "#FF5A5F", 1.8)
    S.anim(badge, "location", "scale")

    def u(t):
        k_l = e_back((t - 0.05) / 0.38, 1.6)
        k_r = e_back((t - max(0.12, tm - 0.2)) / 0.38, 1.6)
        left_o.location = (lerp(-5.2, -1.55, k_l), 0, zc + bob(t, 0, 0.05))
        left_o.scale = (k_l, k_l, k_l)
        right_o.location = (lerp(5.2, 1.55, k_r), 0, zc + bob(t, 2.0, 0.05))
        right_o.scale = (k_r, k_r, k_r)
        # Divisor y badge VS golpean en tm
        kb = e_back((t - tm) / 0.28, 2.2)
        div.scale = (0.09, 0.09, max(0.001, 4.6 * kb))
        div.rotation_euler = (0, 0.12, 0)
        badge.location = (0, -0.35, zc + 1.35 + bob(t, 1.0, 0.04))
        badge.scale = (kb, kb, kb)
    S.up(u)
    sparkles(S, Vector((0, -0.2, zc + 1.35)), tm, 20, 2.4)
    flash_light(S, Vector((0, -1.0, zc + 1.35)), tm, 2000, "#FFD60A")
    S.shakes.append(tm)
    S.punches.append(tm)
    dist = S.fit(5.6, 4.2)
    S.cam_fn = lambda t: ((0, 0, zc + 1.25), dist * lerp(1.12, 0.92, e_io(t / S.D)),
                          lerp(-10, 10, e_io(t / S.D)), lerp(10, 4, e_io(t / S.D)), 36)


def t_reaccion(S):
    """Reacción en cadena / onda de energía o calor que recorre los objetos 3D en tm."""
    obs = S.objs()[:4]
    tm = S.tm
    zc = 0.0 if S.floor else -0.9
    n = max(1, len(obs))
    xs = spread(n, 1.75) if n > 1 else [0.0]
    size = 2.2 if n == 1 else (1.55 if n == 2 else 1.25)
    roots = [S.sticker(o["png"], size, (xs[i], 0, zc)) for i, o in enumerate(obs)] if obs else [S.modelo("bateria", 2.2, (0, 0, zc))]
    # Onda expansiva luminosa
    cu = bpy.data.curves.new("wave_react", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    pts = [(math.cos(a), math.sin(a), 0, 1) for a in [2 * math.pi * k / 28 for k in range(28)]]
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = c
    sp.use_cyclic_u = True
    cu.bevel_depth = 0.07
    wave = link(bpy.data.objects.new("wave_react", cu))
    wave_col = S.spec.get("color_onda") or "#FF5A5F"
    wave.data.materials.append(pmat(wave_col, 0.1, emit=7.5))
    wave.location = (0, 0, zc + size * 0.45)
    S.anim(wave, "scale")

    for i, r in enumerate(roots):
        ti = tm + i * 0.14
        x0 = xs[i]

        def u(t, r=r, ti=ti, x0=x0, i=i):
            _, sx, sz = appear(t, -0.15 if (i == 0 and S.spec.get("entrada") == "zoom") else 0.06 + i * 0.1, "pop")
            dt = t - ti
            kick = 1.0 + (0.28 * math.sin(dt * 12) * math.exp(-dt * 4.5) if dt > 0 else 0.0)
            jump = 0.32 * math.sin(min(math.pi, dt * 8)) * math.exp(-dt * 3.0) if dt > 0 else 0.0
            r.scale = (sx * kick, sx * kick, sz * kick)
            r.location = (x0, 0, zc + jump + bob(t, i, 0.05))
        S.up(u)

    def uw(t):
        dt = t - tm
        if dt < 0 or dt > 0.9:
            wave.scale = (0.001, 0.001, 0.001)
            return
        k = e_out(dt / 0.85)
        r = 0.4 + 4.4 * k
        th = max(0.05, 1.0 - k)
        wave.scale = (r, r, th)
    S.up(uw)
    sparkles(S, Vector((0, 0, zc + size * 0.5)), tm, 22, 2.8)
    puffs(S, Vector((0, 0, zc + size * 0.3)), tm, n=10, color=wave_col, spread_=1.6, rise=2.4, size=0.22, life=1.0, alpha=0.65)
    flash_light(S, Vector((0, -0.8, zc + size * 0.6)), tm, 2200, wave_col)
    S.shakes.append(tm)
    S.punches.append(tm)
    dist = S.fit(max(3.6, n * 1.9 + 0.8), 4.0)
    S.cam_fn = lambda t: ((0, 0, zc + size * 0.48), dist * lerp(1.1, 0.88, e_io(t / S.D)),
                          lerp(-16, 14, e_io(t / S.D)), lerp(18, 10, e_io(t / S.D)), 36)


TEMPLATES = {"presenta": t_presenta, "cae": t_cae, "corta": t_corta, "crece": t_crece, "explota": t_explota,
             "choque": t_choque, "proceso": t_proceso, "interior": t_interior, "cifra": t_cifra, "texto": t_cifra,
             "compara": t_compara, "lluvia": t_lluvia, "orbita": t_orbita, "planeta": t_planeta, "cocina": t_cocina,
             "rayos_x": t_rayos_x, "vs": t_vs, "reaccion": t_reaccion}
DEFAULT_ENV = {"cocina": "cocina", "corta": "cocina", "planeta": "espacio", "orbita": "espacio", "rayos_x": "lab", "anatomia": "lab"}


# ------------------------------------------------------------------ render


def setup_render(job, nf):
    sc = bpy.context.scene
    sc.render.fps = int(job.get("fps", 30))
    sc.frame_start, sc.frame_end = 1, nf
    sc.render.resolution_x, sc.render.resolution_y = int(job.get("w", 1080)), int(job.get("h", 1920))
    sc.render.resolution_percentage = int(job.get("percent", 100))
    sc.render.engine = "BLENDER_EEVEE"
    is_toon = (job.get("estilo_render") == "cartoon_toon")
    try:
        sc.eevee.taa_render_samples = int(job.get("samples", 10))
        sc.eevee.use_shadows = True
        sc.eevee.use_raytracing = False
    except Exception:  # noqa: BLE001
        pass
    # En modo cartoon_toon desactivamos motion blur para contornos nítidos y ~40% más velocidad
    sc.render.use_motion_blur = (not is_toon) and bool(job.get("motion_blur", True))
    sc.render.motion_blur_shutter = 0.45
    look = job.get("look", "agx" if is_toon else "standard")
    LUZ[:] = [0.38, 0.42] if look == "standard" else [1.0, 1.0]
    try:
        if look == "standard":
            sc.view_settings.view_transform = "Standard"
            for lk in ("Medium High Contrast", "High Contrast", "None"):
                try:
                    sc.view_settings.look = lk
                    break
                except Exception:  # noqa: BLE001
                    continue
        else:
            sc.view_settings.view_transform = "AgX"
            sc.view_settings.look = "AgX - Punchy"
    except Exception:  # noqa: BLE001
        sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.compression = 0  # sin compresión zlib en disco: ahorra minutos por video
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:  # noqa: BLE001
        pass


def render_shot(spec, job, idx):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.app.handlers.frame_change_pre.clear()
    _MATS.clear()
    _MESHES.clear()
    if modelos3d:
        modelos3d.clear()
    nf = int(spec["frames"])
    setup_render(job, nf)
    S = Shot(spec, job)
    tipo = spec.get("tipo", "presenta")
    env = spec.get("fondo") or DEFAULT_ENV.get(tipo, "estudio")
    modo_historia = spec.get("modo") == "historia" and historia is not None
    try:
        if tipo not in ("escena", "actores"):
            ENVS.get(env, env_estudio)(S)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        if tipo == "escena" and historia is not None:  # personajes 2D en un mundo 3D toon (historias)
            historia.t_escena(S, sys.modules[__name__])
        elif tipo == "actores" and sets3d is not None:  # actores 3D con esqueleto, rostro expresivo y sets nuevos
            sets3d.t_actores(S, sys.modules[__name__])
        elif tipo == "anatomia" and anatomia3d is not None:  # corte de cabeza: nervios, vasos, lengua, articulaciones
            anatomia3d.t_anatomia(S, sys.modules[__name__])
        else:
            TEMPLATES.get(tipo, t_presenta)(S)
    except Exception:  # noqa: BLE001
        print(f"Plantilla {tipo} falló en la toma {idx}; uso 'presenta'.")
        traceback.print_exc()
        S.ups.clear()
        for o in [o for o in bpy.data.objects if o.name.startswith(("st", "txt"))]:
            o.scale = (0, 0, 0)
        if S.objs():
            t_presenta(S)
        else:
            S.cam_fn = lambda t: ((0, 0, 1), 8, 0, 10, 35)
    if S.cam_fn is None:
        S.cam_fn = lambda t: ((0, 0, 1), 8, 0, 10, 35)
    kind = spec.get("particulas") or {"frost": "frio", "glow": "calor"}.get(str(spec.get("fx") or ""))
    if kind in ("frio", "calor") and tipo != "anatomia":  # la anatomía las pone ella misma en su momento
        try:
            particulas(S, kind)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    if modo_historia:  # tinta Freestyle + materiales toon + luz del beat
        try:
            historia.post(S, sys.modules[__name__])
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    elif (spec.get("estilo_render") or job.get("estilo_render")) == "cartoon_toon" and toon_fx is not None:
        try:
            toon_fx.apply_cartoon_toon(S, sys.modules[__name__],
                                       outline_thickness=float(spec.get("grosor_tinta") or job.get("grosor_tinta") or 0.0085))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    S.bake()
    out = os.path.join(job["out_dir"], f"shot_{idx:03d}")
    os.makedirs(out, exist_ok=True)
    bpy.context.scene.render.filepath = out.replace("\\", "/") + "/f_"
    bpy.ops.render.render(animation=True)
    print(f"TOMA_OK {idx} {tipo} {nf}", flush=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    job = json.load(open(args[0], encoding="utf-8"))
    solo = [int(x) for x in job.get("solo", [])]
    for i, spec in enumerate(job["shots"]):
        if solo and i not in solo:
            continue
        out = os.path.join(job["out_dir"], f"shot_{i:03d}")
        if os.path.isdir(out) and len([f for f in os.listdir(out) if f.endswith(".png")]) >= int(spec["frames"]):
            continue  # ya renderizada (reintento)
        try:
            render_shot(spec, job, i)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            print(f"TOMA_FALLO {i}", flush=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
