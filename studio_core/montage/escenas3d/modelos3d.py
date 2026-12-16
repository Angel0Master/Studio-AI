"""Se ejecuta DENTRO de Blender (lo importa blender_shots.py).

Modelos 3D PROCEDURALES (mallas reales con volumen, materiales con textura y relieve) que sustituyen a los
emojis planos. Cada modelo se construye en su propio espacio, se normaliza para que su lado mayor mida `size`
(base en z=0, centrado en x/y) y queda dentro de un "pivote" que las plantillas pueden girar.

    piv = construir("platano", 2.0)              # objeto completo
    piv = construir("platano", 2.0, half="L")    # mitad izquierda (corte real con tapa interior)
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from catalogo import MODELOS

COLORES = {}   # modelo -> colores principales (para los trozos de las explosiones)
_M = {}


def clear():
    _M.clear()


# ------------------------------------------------------------------ materiales


def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgba(h, a=1.0):
    h = h.lstrip("#")
    return (_lin(int(h[0:2], 16) / 255), _lin(int(h[2:4], 16) / 255), _lin(int(h[4:6], 16) / 255), a)


def _set(b, key, val):
    s = b.inputs.get(key)
    if s is not None:
        try:
            s.default_value = val
        except Exception:  # noqa: BLE001
            pass


def _new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    return m, m.node_tree, m.node_tree.nodes.get("Principled BSDF")


def mat(color, rough=0.5, metal=0.0, emit=0.0, alpha=1.0, coat=0.0, sss=0.0, name="mdl"):
    key = ("m", color, rough, metal, emit, alpha, coat, sss)
    if key in _M:
        return _M[key]
    m, nt, b = _new_mat(name)
    _set(b, "Base Color", rgba(color))
    _set(b, "Roughness", rough)
    _set(b, "Metallic", metal)
    _set(b, "Coat Weight", coat)
    _set(b, "Subsurface Weight", sss)
    if emit:
        _set(b, "Emission Color", rgba(color))
        _set(b, "Emission Strength", emit)
    if alpha < 1:
        _set(b, "Alpha", alpha)
        try:
            m.surface_render_method = "DITHERED"
        except Exception:  # noqa: BLE001
            pass
    m.diffuse_color = rgba(color)
    _M[key] = m
    return m


def mat_tex(c1, c2, scale=4.0, rough=0.5, metal=0.0, bump=0.2, spots=None, emit=0.0, coat=0.0, detail=6.0,
            pos=(0.35, 0.75), sss=0.0, alpha=1.0, name="tex"):
    """Material con variación de color (ruido), relieve y, opcional, manchas (spots=(color, escala, umbral))."""
    key = ("t", c1, c2, scale, rough, metal, bump, spots, emit, coat, detail, pos, sss, alpha)
    if key in _M:
        return _M[key]
    m, nt, b = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = rgba(c1), rgba(c2)
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = pos
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
    col = rp.outputs["Color"]
    if spots:
        sc, ss, th = spots
        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.inputs["Scale"].default_value = ss
        n2.inputs["Detail"].default_value = 2
        nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])
        r2 = nt.nodes.new("ShaderNodeValToRGB")
        r2.color_ramp.interpolation = "EASE"
        r2.color_ramp.elements[0].position, r2.color_ramp.elements[1].position = th, th + 0.06
        r2.color_ramp.elements[0].color, r2.color_ramp.elements[1].color = (0, 0, 0, 1), (1, 1, 1, 1)
        nt.links.new(n2.outputs["Fac"], r2.inputs["Fac"])
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        nt.links.new(r2.outputs["Color"], mx.inputs[0])
        nt.links.new(col, mx.inputs[6])
        mx.inputs[7].default_value = rgba(sc)
        col = mx.outputs[2]
    nt.links.new(col, b.inputs["Base Color"])
    if emit:
        nt.links.new(col, b.inputs["Emission Color"])
        _set(b, "Emission Strength", emit)
    _set(b, "Roughness", rough)
    _set(b, "Metallic", metal)
    _set(b, "Coat Weight", coat)
    _set(b, "Subsurface Weight", sss)
    if alpha < 1:
        _set(b, "Alpha", alpha)
        try:
            m.surface_render_method = "DITHERED"
        except Exception:  # noqa: BLE001
            pass
    if bump:
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    m.diffuse_color = rgba(c1)
    _M[key] = m
    return m


def mat_ventanas(lit="#FFD27A", dark="#1B2A4A", scale=6.0):
    """Edificio de noche: ventanas encendidas/apagadas al azar (ladrillos) que brillan."""
    key = ("win", lit, dark, scale)
    if key in _M:
        return _M[key]
    m, nt, b = _new_mat("ventanas")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.08
    br.inputs["Brick Width"].default_value = 0.5
    br.inputs["Row Height"].default_value = 0.45
    br.inputs["Bias"].default_value = -0.3
    br.inputs["Color1"].default_value = rgba(lit)
    br.inputs["Color2"].default_value = rgba(dark)
    br.inputs["Mortar"].default_value = rgba("#0B1020")
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(br.outputs["Color"], b.inputs["Emission Color"])
    _set(b, "Emission Strength", 1.6)
    _set(b, "Roughness", 0.6)
    _M[key] = m
    return m


def mat_planeta(kind):
    key = ("pl", kind)
    if key in _M:
        return _M[key]
    m, nt, b = _new_mat("planeta")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = {"tierra": 2.0, "luna": 3.5, "sol": 5.0}.get(kind, 3)
    nz.inputs["Detail"].default_value = 12
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB")
    stops = {"tierra": [(0.0, "#0B3D91"), (0.47, "#1E6FD9"), (0.5, "#E8D7A0"), (0.53, "#4C9A3F"),
                        (0.66, "#2E6B2F"), (0.78, "#8C7853"), (0.86, "#F4F4F4")],
             "luna": [(0.0, "#5E5E62"), (0.5, "#9A9A9E"), (0.85, "#D4D4D8")],
             "sol": [(0.0, "#FF3D00"), (0.45, "#FF8F00"), (0.8, "#FFD54F")]}[kind]
    els = rp.color_ramp.elements
    els[0].position, els[0].color = stops[0][0], rgba(stops[0][1])
    els[1].position, els[1].color = stops[1][0], rgba(stops[1][1])
    for p, c in stops[2:]:
        e = els.new(p)
        e.color = rgba(c)
    if kind == "tierra":
        rp.color_ramp.interpolation = "CONSTANT"
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    _set(b, "Roughness", 0.75 if kind != "tierra" else 0.45)
    bp = nt.nodes.new("ShaderNodeBump")
    if kind == "luna":  # cráteres
        vo = nt.nodes.new("ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = 6
        nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.0, 0.35
        nt.links.new(vo.outputs["Distance"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bp.inputs["Height"])
        bp.inputs["Strength"].default_value = 0.6
    else:
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        bp.inputs["Strength"].default_value = 0.25
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    if kind == "sol":
        nt.links.new(rp.outputs["Color"], b.inputs["Emission Color"])
        _set(b, "Emission Strength", 7.0)
    _M[key] = m
    return m


def mat_fresnel(color, strength=1.5):
    """Halo/atmósfera: brilla en los bordes."""
    key = ("fr", color, strength)
    if key in _M:
        return _M[key]
    m, nt, b = _new_mat("halo")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    _set(b, "Base Color", (0, 0, 0, 1))
    _set(b, "Emission Color", rgba(color))
    _set(b, "Emission Strength", strength)
    nt.links.new(lw.outputs["Facing"], b.inputs["Alpha"])
    try:
        m.surface_render_method = "BLENDED"
        m.use_backface_culling = True
    except Exception:  # noqa: BLE001
        pass
    _M[key] = m
    return m


# ------------------------------------------------------------------ mallas


def _smooth(me, on=True):
    for p in me.polygons:
        p.use_smooth = on
    return me


def _to_mesh(bm, name, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return _smooth(me, smooth)


def lathe(prof, seg=48, name="torno"):
    """Superficie de revolución alrededor de Z. prof = [(radio, z), ...] de abajo arriba."""
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        if r <= 1e-5:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z))
                          for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        for k in range(seg):
            k2 = (k + 1) % seg
            try:
                if len(a) == 1:
                    bm.faces.new((a[0], b[k2], b[k]))
                elif len(b) == 1:
                    bm.faces.new((a[k], a[k2], b[0]))
                else:
                    bm.faces.new((a[k], a[k2], b[k2], b[k]))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return _to_mesh(bm, name)


def sweep(pts, radii, seg=16, closed=False, ridge=0.0, ridges=5, flat=1.0, caps=True, name="tubo"):
    """Tubo a lo largo de una polilínea con radio variable (flat<1 aplana la sección)."""
    bm = bmesh.new()
    pts = [Vector(p) for p in pts]
    n = len(pts)
    radii = radii if isinstance(radii, (list, tuple)) else [radii] * n
    rings = []
    for i, p in enumerate(pts):
        if closed:
            tan = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
        else:
            tan = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = Vector((0, 1, 0)) if abs(tan.dot(Vector((0, 1, 0)))) < 0.9 else Vector((1, 0, 0))
        nrm = tan.cross(ref).normalized()
        bi = tan.cross(nrm).normalized()
        ring = []
        for k in range(seg):
            th = 2 * math.pi * k / seg
            rr = radii[i] * (1 + ridge * math.cos(ridges * th))
            ring.append(bm.verts.new(p + (nrm * math.cos(th) * flat + bi * math.sin(th)) * rr))
        rings.append(ring)
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    if caps and not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return _to_mesh(bm, name)


def torus(R, r, seg=48, rseg=16, name="toro"):
    pts = [(R * math.cos(2 * math.pi * k / seg), R * math.sin(2 * math.pi * k / seg), 0) for k in range(seg)]
    return sweep(pts, r, rseg, closed=True, name=name)


def cube(name="caja"):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    return _to_mesh(bm, name, smooth=False)


def sphere(sub=3, name="esfera"):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    return _to_mesh(bm, name)


def uvsphere(u=48, v=24, name="esfera"):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    return _to_mesh(bm, name)


def cyl(r1, r2, h, seg=48, name="cil"):
    return lathe([(0, 0), (r1, 0), (r2, h), (0, h)], seg, name)


def extrude(pts2d, depth, name="perfil"):
    """Polígono en el plano XZ extruido a lo largo de Y (centrado)."""
    bm = bmesh.new()
    d = depth / 2
    front = [bm.verts.new((x, -d, z)) for x, z in pts2d]
    back = [bm.verts.new((x, d, z)) for x, z in pts2d]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    n = len(pts2d)
    for k in range(n):
        bm.faces.new((front[k], back[k], back[(k + 1) % n], front[(k + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return _to_mesh(bm, name, smooth=False)


# ------------------------------------------------------------------ constructor


class B:
    def __init__(self, name):
        self.name = name
        self.geo = bpy.data.objects.new(f"geo_{name}", None)
        bpy.context.scene.collection.objects.link(self.geo)
        self.parts = []
        self.colors = []
        self.rng = random.Random(sum(map(ord, name)))

    def add(self, me, m, loc=(0, 0, 0), rot=(0, 0, 0), scl=(1, 1, 1), sub=0, bev=0.0, inner=None, disp=0.0,
            sol=0.0, bbox=True):
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        if m is not None:
            ob.data.materials.append(m)
        ob.parent = self.geo
        ob.location = loc
        ob.rotation_euler = rot
        ob.scale = scl if isinstance(scl, (tuple, list)) else (scl, scl, scl)
        if sol:
            md = ob.modifiers.new("sol", "SOLIDIFY")
            md.thickness = sol
            md.offset = 0
        if bev:
            md = ob.modifiers.new("bev", "BEVEL")
            md.width, md.segments = bev, 3
            md.limit_method = "ANGLE"
            try:
                md.harden_normals = True
            except Exception:  # noqa: BLE001
                pass
            _smooth(ob.data)
        if disp:
            md = ob.modifiers.new("disp", "DISPLACE")
            tx = bpy.data.textures.new("nz", "CLOUDS")
            tx.noise_scale = 0.35
            md.texture, md.strength = tx, disp
        if sub:
            md = ob.modifiers.new("sub", "SUBSURF")
            md.levels = md.render_levels = sub
        if inner:
            ob["inner"] = inner
        ob["bbox"] = 1 if bbox else 0
        self.parts.append(ob)
        if m is not None and hasattr(m, "diffuse_color"):
            c = m.diffuse_color
            self.colors.append(tuple(c))
        return ob

    def bounds(self):
        lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
        for ob in self.parts:
            if not ob.get("bbox", 1):
                continue
            mw = ob.matrix_basis
            for v in ob.data.vertices:
                p = mw @ v.co
                lo = Vector((min(lo.x, p.x), min(lo.y, p.y), min(lo.z, p.z)))
                hi = Vector((max(hi.x, p.x), max(hi.y, p.y), max(hi.z, p.z)))
        return lo, hi


def _cortar(b, half, cx):
    """Corte real en x=cx (espacio del modelo): deja una mitad y tapa el corte con el color interior."""
    for ob in b.parts:
        me = ob.data.copy()
        ob.data = me
        inner = ob.get("inner")
        if inner:
            me.materials.append(mat(inner, 0.6, sss=0.2))
        bm = bmesh.new()
        bm.from_mesh(me)
        inv = ob.matrix_basis.inverted()
        co = inv @ Vector((cx, 0, 0))
        no = (ob.matrix_basis.to_3x3().transposed() @ Vector((1, 0, 0))).normalized()
        res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=co,
                                     plane_no=no, clear_outer=(half == "L"), clear_inner=(half == "R"))
        edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            try:
                new = bmesh.ops.holes_fill(bm, edges=edges, sides=0)["faces"]
                for f in new:
                    f.material_index = len(me.materials) - 1 if inner else 0
                    f.smooth = False
            except Exception:  # noqa: BLE001
                pass
        bm.to_mesh(me)
        bm.free()


def construir(name, size=1.0, half=None):
    """Construye el modelo `name` y devuelve su pivote (base en z=0, lado mayor = size)."""
    b = B(name)
    BUILDERS.get(name, _b_interrogacion)(b)
    lo, hi = b.bounds()
    if hi.x < lo.x:  # nada construido
        lo, hi = Vector((-0.5, -0.5, 0)), Vector((0.5, 0.5, 1))
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    if half:
        _cortar(b, half, cx)
    ext = max(hi.x - lo.x, hi.z - lo.z, (hi.y - lo.y) * 0.85, 1e-3)
    s = size / ext
    b.geo.scale = (s, s, s)
    b.geo.location = (-cx * s, -cy * s, -lo.z * s)
    piv = bpy.data.objects.new(f"piv_{name}", None)
    bpy.context.scene.collection.objects.link(piv)
    b.geo.parent = piv
    if name == "microondas" and not half:
        # Bisagra izquierda real; el cristal, marco, rejilla y asa siguen el mismo pivote.
        for role, pivot_at in (("puerta", (-1.12, -0.78, 0.75)), ("plato", (-0.3, -0.2, 0.33))):
            hinge = bpy.data.objects.new(f"art_{name}_{role}", None)
            bpy.context.scene.collection.objects.link(hinge)
            hinge.parent = b.geo
            hinge.location = pivot_at
            for part in b.parts:
                if part.get("articulacion") == role:
                    at = part.location.copy()
                    part.parent = hinge
                    part.location = at - Vector(pivot_at)
    COLORES[name] = b.colors[:6] or [(0.8, 0.8, 0.8, 1)]
    return piv


def trozo(name, r, seed=0):
    """Fragmento sólido (para explosiones): roca facetada con un color del modelo."""
    rng = random.Random(seed)
    cols = COLORES.get(name) or [(0.8, 0.5, 0.2, 1)]
    c = cols[rng.randrange(len(cols))]
    hexc = "#%02X%02X%02X" % tuple(int(255 * (x ** (1 / 2.2))) for x in c[:3])
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    for v in bm.verts:
        v.co *= rng.uniform(0.7, 1.25)
    me = _to_mesh(bm, "trozo", smooth=False)
    ob = bpy.data.objects.new("trozo", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat(hexc, 0.5))
    return ob


# ------------------------------------------------------------------ modelos: cocina


def _b_platano(b):
    R, a0, a1, n = 1.7, -0.95, 0.95, 28
    pts, radii = [], []
    for i in range(n + 1):
        t = i / n
        a = a0 + (a1 - a0) * t
        pts.append((R * math.sin(a), 0, R * (1 - math.cos(a))))
        radii.append(max(0.05, 0.34 * math.sin(math.pi * t) ** 0.55))
    m = mat_tex("#F9D648", "#E9B526", 3.0, 0.45, bump=0.08, spots=("#6B4A1E", 18.0, 0.68), sss=0.15, name="platano")
    b.add(sweep(pts, radii, 14, ridge=0.07, ridges=5, name="platano"), m, sub=1, inner="#FFF4CF")
    # tallo y punta
    p, q = Vector(pts[-1]), Vector(pts[-2])
    d = (p - q).normalized()
    b.add(sweep([p - d * 0.05, p + d * 0.32], [0.09, 0.07], 10, name="tallo"), mat("#5B4A26", 0.7), inner="#8A7A4A")
    b.add(sphere(2), mat("#3B2A14", 0.8), loc=pts[0], scl=0.07)


def _b_huevo(b, loc=(0, 0, 0), s=1.0):
    prof = []
    for i in range(25):
        t = i / 24
        z = 1.35 * (1 - math.cos(math.pi * t)) / 2
        r = 0.5 * math.sin(math.pi * t) * (1 + 0.13 * math.cos(math.pi * t))
        prof.append((max(r, 0), z))
    m = mat_tex("#F4E4CF", "#E8CDAE", 6.0, 0.42, bump=0.05, spots=("#C79B71", 30.0, 0.74), sss=0.25, name="huevo")
    b.add(lathe(prof, 40, "huevo"), m, loc=loc, scl=(s, s, s), sub=1, inner="#FFC93C")


def _disco_pancake(r=1.0, h=0.2):
    prof = [(0, 0), (r * 0.9, 0), (r, h * 0.3), (r * 0.98, h * 0.75), (r * 0.9, h), (0, h * 1.02)]
    return lathe(prof, 56, "pancake")


def _mat_pancake():
    return mat_tex("#F2B866", "#B9672A", 5.0, 0.6, bump=0.25, spots=("#8A4B1F", 14.0, 0.7), sss=0.1, name="pancake")


def _b_pancake(b):
    b.add(_disco_pancake(), _mat_pancake(), sub=1, inner="#F7E1A8")


def _b_pancakes(b):
    m = _mat_pancake()
    z = 0
    for i in range(4):
        rr = 1.0 - 0.03 * (i % 2)
        b.add(_disco_pancake(rr, 0.2), m, loc=(0.03 * math.sin(i * 2.1), 0.03 * math.cos(i * 1.7), z),
              rot=(0, 0, i * 0.7), sub=1, inner="#F7E1A8")
        z += 0.19
    b.add(cube("mantequilla"), mat("#FFE8A3", 0.35, sss=0.3), loc=(0.05, -0.05, z + 0.09), rot=(0, 0, 0.4),
          scl=(0.32, 0.26, 0.16), bev=0.05)
    syr = mat("#B5651D", 0.08, alpha=0.88, coat=1.0)
    b.add(lathe([(0, 0), (0.82, 0), (0.86, 0.02), (0.6, 0.05), (0, 0.055)], 48, "jarabe"), syr, loc=(0, 0, z - 0.01))
    for k in range(6):  # gotas de jarabe por el borde
        a = k * 1.05 + 0.3
        b.add(sphere(2), syr, loc=(0.9 * math.cos(a), 0.9 * math.sin(a), z - 0.18 - 0.05 * (k % 3)),
              scl=(0.08, 0.08, 0.2 + 0.06 * (k % 2)))


def _b_aceite(b):
    prof = [(0, 0), (0.44, 0), (0.46, 0.05), (0.46, 1.35), (0.4, 1.55), (0.2, 1.8), (0.15, 1.95), (0.15, 2.25),
            (0.18, 2.28), (0.18, 2.33), (0, 2.33)]
    b.add(lathe(prof, 48, "botella"), mat("#7FA65A", 0.04, alpha=0.38, coat=1.0))
    b.add(lathe([(0, 0.06), (0.41, 0.06), (0.41, 1.25), (0.33, 1.42), (0, 1.42)], 48, "aceite"),
          mat("#D4A62A", 0.1, emit=0.25, alpha=0.9), inner="#D4A62A")
    b.add(cyl(0.165, 0.15, 0.32, 24, "corcho"), mat_tex("#B07D4F", "#8A5A33", 20, 0.8, bump=0.3, name="corcho"),
          loc=(0, 0, 2.24))
    b.add(lathe([(0.468, 0.45), (0.468, 1.0)], 48, "etiqueta"), mat("#F6EFD9", 0.55))
    b.add(lathe([(0.47, 0.62), (0.47, 0.82)], 48, "franja"), mat("#2F5D3A", 0.5))
    hoja = mat("#5C8A3A", 0.5)
    for k in range(3):  # ramita de olivo pintada en la etiqueta
        b.add(sphere(2), hoja, loc=(-0.3 + 0.18 * k, -0.43, 0.9 - 0.05 * k), scl=(0.09, 0.03, 0.04),
              rot=(0, 0.5, 0))


def _bowl_prof(R=1.2, H=0.8):
    return [(0, 0), (0.55 * R, 0.0), (0.85 * R, 0.2 * H), (R, 0.65 * H), (1.02 * R, H), (0.96 * R, H),
            (0.92 * R, 0.68 * H), (0.78 * R, 0.25 * H), (0.5 * R, 0.1 * H), (0, 0.1 * H)]


def _b_bol(b):
    b.add(lathe(_bowl_prof(), 64, "bol"), mat("#3E7CB1", 0.25, coat=1.0), sub=1, inner="#EDEDED")
    b.add(lathe([(0, 0.5), (0.95, 0.5), (0.98, 0.52), (0, 0.53)], 48, "masa"),
          mat_tex("#F6D365", "#E6B34A", 6, 0.35, bump=0.1, name="masa"))
    _batidor(b, (0.25, 0.0, 0.45), (0.0, -0.6, 0.0))


def _batidor(b, base=(0, 0, 0), rot=(0, 0, 0)):
    """Batidor: 6 lazos de alambre (en planos que giran alrededor de Z) + mango; todo gira junto."""
    metal = mat("#D7DCE1", 0.18, 1.0)
    for k in range(6):
        a = math.pi * k / 6
        pts = []
        for i in range(36):
            u = 2 * math.pi * i / 36
            s = 0.36 * math.sin(u) * (1 - (0.5 + 0.5 * math.cos(u)) ** 3)
            z = 0.6 + 0.6 * math.cos(u)
            pts.append((s * math.cos(a), s * math.sin(a), z))
        b.add(sweep(pts, 0.016, 8, closed=True, name="alambre"), metal, loc=base, rot=rot)
    b.add(lathe([(0, 1.12), (0.07, 1.12), (0.09, 2.05), (0.05, 2.12), (0, 2.12)], 24, "mango"),
          mat("#1F2933", 0.4), loc=base, rot=rot)


def _b_batidor(b):
    _batidor(b)


def _b_cuchara(b):
    metal = mat("#D9DEE3", 0.15, 1.0)
    b.add(sphere(3), metal, loc=(-0.7, 0, 0.08), scl=(0.42, 0.28, 0.1), sub=1)
    pts = [(-0.3 + 1.6 * t, 0, 0.12 + 0.18 * t * t) for t in [i / 10 for i in range(11)]]
    b.add(sweep(pts, [0.07 - 0.02 * math.sin(math.pi * i / 10) for i in range(11)], 10, flat=0.35, name="mango"),
          metal)


def _b_cuchillo(b):
    hoja = [(-0.2, 0.0), (1.9, 0.0), (2.25, 0.18), (2.2, 0.32), (1.3, 0.48), (-0.2, 0.5)]
    b.add(extrude(hoja, 0.035, "hoja"), mat("#E5E9EC", 0.12, 1.0), bev=0.012)
    b.add(cube("mango"), mat_tex("#3B2416", "#5A3720", 12, 0.5, bump=0.2, name="madera"), loc=(-0.85, 0, 0.27),
          scl=(1.3, 0.13, 0.34), bev=0.06)
    for x in (-1.2, -0.85, -0.5):
        b.add(cyl(0.04, 0.04, 0.16, 16, "remache"), mat("#C9CED3", 0.2, 1.0), loc=(x, 0.08, 0.27),
              rot=(math.pi / 2, 0, 0))


def _olla(b, metal_col="#B8BEC6"):
    prof = [(0, 0), (1.25, 0), (1.32, 0.08), (1.35, 1.15), (1.42, 1.22), (1.4, 1.26), (1.28, 1.2), (1.25, 0.1),
            (0, 0.08)]
    b.add(lathe(prof, 64, "olla"), mat(metal_col, 0.22, 0.9), sub=1, inner="#555B63")
    asa = mat("#1F2329", 0.45)
    for sx in (-1, 1):
        b.add(sweep([(sx * 1.32, 0, 1.0), (sx * 1.72, 0, 1.02), (sx * 1.72, 0, 0.82), (sx * 1.32, 0, 0.84)],
                    0.07, 10, name="asa"), asa)


def _b_olla_sopa(b):
    _olla(b)
    b.add(lathe([(0, 0.95), (1.27, 0.95), (0, 0.97)], 48, "sopa"),
          mat_tex("#E0662F", "#C2451D", 4, 0.15, bump=0.15, name="sopa"))
    rng = b.rng
    piezas = [("#F28C28", "cubo"), ("#58A33E", "bola"), ("#F2D16B", "cubo"), ("#B32D2E", "bola")]
    for k in range(16):
        c, kind = piezas[k % 4]
        a, r = rng.uniform(0, 6.28), rng.uniform(0.15, 1.0)
        loc = (r * math.cos(a), r * math.sin(a), 0.98)
        if kind == "cubo":
            b.add(cube(), mat(c, 0.4), loc=loc, rot=(rng.random(), rng.random(), rng.random()), scl=0.09, bev=0.02)
        else:
            b.add(sphere(2), mat(c, 0.35), loc=loc, scl=0.08)


def _b_pizza(b):
    ang, R = math.radians(42), 1.8
    arco = [(R * math.sin(-ang / 2 + ang * i / 12), R * math.cos(-ang / 2 + ang * i / 12)) for i in range(13)]
    base = [(0, 0)] + arco
    # la porción en el plano XY (punta en el origen), grosor en Z
    bm = bmesh.new()
    vb = [bm.verts.new((x, y, 0)) for x, y in base]
    vt = [bm.verts.new((x, y, 0.12)) for x, y in base]
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for k in range(len(base)):
        bm.faces.new((vb[k], vb[(k + 1) % len(base)], vt[(k + 1) % len(base)], vt[k]))
    me = _to_mesh(bm, "masa", smooth=False)
    b.add(me, mat_tex("#E9B872", "#C98B3E", 6, 0.6, bump=0.3, name="masa_pizza"), bev=0.02, inner="#F2D7A0")
    queso = [(x * 0.96, y * 0.96) for x, y in base]
    bm = bmesh.new()
    vq = [bm.verts.new((x, y, 0.12)) for x, y in queso]
    vq2 = [bm.verts.new((x, y, 0.17)) for x, y in queso]
    bm.faces.new(list(reversed(vq)))
    bm.faces.new(vq2)
    for k in range(len(queso)):
        bm.faces.new((vq[k], vq[(k + 1) % len(queso)], vq2[(k + 1) % len(queso)], vq2[k]))
    b.add(_to_mesh(bm, "queso", False), mat_tex("#FFD25A", "#F2A93B", 8, 0.35, bump=0.35, name="queso"), bev=0.02,
          inner="#FFE08A")
    b.add(sweep([(x * 1.0, y * 1.0, 0.13) for x, y in arco], 0.13, 12, name="borde"),
          mat_tex("#D9963F", "#A8642A", 7, 0.6, bump=0.3, name="borde"), inner="#F2D7A0")
    pep = mat_tex("#B3261E", "#8C1C16", 10, 0.4, bump=0.2, name="peperoni")
    for x, y in [(0, 0.7), (-0.25, 1.2), (0.25, 1.25), (0.05, 1.55)]:
        b.add(cyl(0.16, 0.16, 0.04, 24), pep, loc=(x, y, 0.17))
    b.add(sphere(2), mat("#3F7D3A", 0.5), loc=(-0.05, 1.0, 0.19), scl=(0.12, 0.07, 0.02))
    rm = Matrix.Rotation(math.radians(70), 4, "X")
    for p in b.parts:  # pasar de XY a XZ: la porción queda de pie mirando a la cámara (posición y giro)
        p.matrix_basis = rm @ p.matrix_basis


def _plato(b, R=1.6):
    b.add(lathe([(0, 0), (R * 0.55, 0), (R * 0.62, 0.05), (R, 0.16), (R * 1.02, 0.19), (R * 0.97, 0.19),
                 (R * 0.6, 0.09), (0, 0.08)], 64, "plato"), mat("#F7F7F5", 0.2, coat=0.8), sub=1, inner="#FFFFFF")


def _b_plato(b):
    _plato(b)


def _b_tapa(b):
    """Tapa de olla/sartén: cúpula metálica baja con borde y pomo oscuro."""
    b.add(lathe([(0, 0.42), (0.45, 0.4), (0.95, 0.27), (1.35, 0.08), (1.45, 0.0), (1.42, -0.03), (1.32, 0.04),
                 (0.92, 0.22), (0.44, 0.35), (0, 0.37)], 64, "tapa"), mat("#C3C9D1", 0.18, 0.95), sub=1,
          inner="#6B7178")
    b.add(cyl(0.1, 0.1, 0.14, 24, "cuello"), mat("#1F2329", 0.45), loc=(0, 0, 0.48))
    b.add(sphere(3), mat("#1F2329", 0.4), loc=(0, 0, 0.6), scl=(0.24, 0.24, 0.1))


def _b_espagueti(b):
    _plato(b)
    rng = b.rng
    pasta = mat("#F3D77E", 0.4, sss=0.2)
    for k in range(34):
        r0, a0 = rng.uniform(0, 0.8), rng.uniform(0, 6.28)
        pts = []
        for i in range(16):
            a = a0 + i * 0.5
            r = 0.2 + r0 * (0.5 + 0.5 * math.sin(i * 0.4 + k))
            pts.append((r * math.cos(a), r * math.sin(a), 0.12 + 0.3 * math.exp(-r) + 0.03 * math.sin(i + k)))
        b.add(sweep(pts, 0.022, 6, name="fideo"), pasta)
    b.add(sphere(3), mat_tex("#C0392B", "#8E1F16", 5, 0.25, bump=0.3, name="salsa"), loc=(0, 0, 0.4),
          scl=(0.6, 0.6, 0.18), disp=0.05)
    carne = mat_tex("#6B3A22", "#4A2615", 12, 0.6, bump=0.5, name="albondiga")
    for a in (0.3, 2.4, 4.4):
        b.add(sphere(3), carne, loc=(0.32 * math.cos(a), 0.32 * math.sin(a), 0.55), scl=0.2)
    for k in range(10):
        b.add(cube(), mat("#3E8E41", 0.5), loc=(rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 0.62),
              scl=0.025)


def _b_mantequilla(b):
    b.add(cube(), mat("#FFE8A3", 0.35, sss=0.3), scl=(1.4, 0.8, 0.6), bev=0.06)
    b.add(cube(), mat("#F2F2F2", 0.4), loc=(0.55, 0, 0), scl=(0.45, 0.82, 0.62), bev=0.02)


def _b_miel(b):
    b.add(lathe([(0, 0), (0.6, 0), (0.66, 0.1), (0.66, 1.0), (0.5, 1.15), (0.45, 1.25), (0, 1.25)], 48, "frasco"),
          mat("#E8A317", 0.08, alpha=0.8, emit=0.15, coat=1.0))
    b.add(cyl(0.5, 0.5, 0.18, 48, "tapa"), mat_tex("#E7D3B0", "#C9A86E", 20, 0.8, bump=0.2, name="tela"),
          loc=(0, 0, 1.22))
    b.add(cyl(0.05, 0.05, 1.4, 16, "palo"), mat("#B07D4F", 0.6), loc=(0.55, 0, 0.8), rot=(0, -0.5, 0))


# ------------------------------------------------------------------ modelos: ciencia y aparatos


def _b_microondas(b):
    cuerpo = mat("#D9DDE1", 0.3, 0.6)
    interior = mat("#484F57", 0.55, 0.4)
    # Cavidad auténtica: cinco paneles en lugar de un bloque que tape la comida.
    for nm, pos, dim in (("techo", (0, 0, 1.44), (2.4, 1.5, 0.12)),
                         ("suelo", (0, 0, 0.09), (2.4, 1.5, 0.18)),
                         ("pared_izq", (-1.14, 0, 0.75), (0.12, 1.5, 1.4)),
                         ("pared_der", (0.67, 0, 0.75), (0.12, 1.5, 1.4)),
                         ("fondo", (-0.25, 0.69, 0.75), (1.85, 0.12, 1.4))):
        b.add(cube(nm), cuerpo if nm != "fondo" else interior, loc=pos, scl=dim, bev=0.035)
    puerta = mat("#20252B", 0.25, 0.3)
    marco = [b.add(cube("puerta_marco"), puerta, loc=(-0.25, -0.78, z), scl=(1.82, 0.07, 0.14), bev=0.025)
             for z in (0.17, 1.33)]
    marco += [b.add(cube("puerta_marco"), puerta, loc=(x, -0.78, 0.75), scl=(0.14, 0.07, 1.28), bev=0.025)
              for x in (-1.09, 0.59)]
    vidrio = mat("#89B5C5", 0.1, alpha=0.24, coat=1.0)
    marco.append(b.add(cube("ventana"), vidrio, loc=(-0.25, -0.79, 0.75), scl=(1.55, 0.015, 1.02)))
    rej = mat("#14181D", 0.5)
    for i in range(6):
        marco.append(b.add(cube("rejilla"), rej, loc=(-0.25, -0.815, 0.29 + i * 0.18),
                            scl=(1.54, 0.008, 0.008)))
    marco.append(b.add(cube("asa"), mat("#AEB4BA", 0.2, 1.0), loc=(0.5, -0.86, 0.75),
                       scl=(0.07, 0.07, 0.88), bev=0.03))
    comida = [b.add(cyl(0.45, 0.45, 0.04, 48, "plato_giratorio"),
                    mat("#FFF4D6", 0.1, alpha=0.8), loc=(-0.3, -0.2, 0.33)),
              b.add(lathe(_bowl_prof(0.32, 0.25), 32, "taza"), mat("#E76F51", 0.3),
                    loc=(-0.3, -0.2, 0.37))]
    # Se articulan al final de construir(), tras calcular dimensiones originales.
    for ob in marco:
        ob["articulacion"] = "puerta"
    for ob in comida:
        ob["articulacion"] = "plato"
    panel = mat("#2B3036", 0.3)
    b.add(cube("panel"), panel, loc=(0.92, -0.76, 0.75), scl=(0.45, 0.05, 1.3), bev=0.03)
    b.add(cube("pantalla"), mat("#39FF88", 0.2, emit=3.0), loc=(0.92, -0.795, 1.22), scl=(0.32, 0.01, 0.14))
    boton = mat("#C9CED3", 0.3, 0.5)
    for r in range(3):
        for c in range(3):
            b.add(cube(), boton, loc=(0.82 + c * 0.1, -0.8, 0.98 - r * 0.13), scl=(0.07, 0.02, 0.08), bev=0.015)
    b.add(cyl(0.12, 0.12, 0.06, 32, "perilla"), boton, loc=(0.92, -0.78, 0.45), rot=(math.pi / 2, 0, 0))
    for x in (-1.05, 1.05):
        for y in (-0.6, 0.6):
            b.add(cyl(0.07, 0.06, 0.06, 16), mat("#111111", 0.6), loc=(x, y, -0.05), bbox=False)


def _b_magnetron(b):
    cobre = mat("#C9783B", 0.25, 1.0)
    acero = mat("#BFC5CC", 0.25, 1.0)
    b.add(cyl(0.45, 0.45, 1.6, 48, "cuerpo"), cobre, loc=(0, 0, 0.2), inner="#E8A06A")
    for i in range(9):  # aletas de enfriamiento
        b.add(cube(), acero, loc=(0, 0, 0.45 + i * 0.13), scl=(1.6, 1.6, 0.025), bev=0.01)
    iman = mat("#3A3F47", 0.4, 0.3)
    for z in (0.05, 1.65):
        b.add(cyl(0.68, 0.68, 0.25, 48, "iman"), iman, loc=(0, 0, z))
    b.add(cyl(0.12, 0.12, 0.45, 24, "antena"), acero, loc=(0, 0, 1.9))
    b.add(sphere(3), mat("#E9ECEF", 0.3, 0.5), loc=(0, 0, 2.35), scl=0.16)
    b.add(cube("brida"), acero, loc=(0, 0, 1.88), scl=(1.1, 1.1, 0.05), bev=0.02)
    b.add(sphere(3), mat("#7FDBFF", 0.1, emit=4.0), loc=(0, 0, 2.35), scl=0.1, bbox=False)


def _b_molecula_agua(b):
    oxi = mat("#E63946", 0.25, coat=1.0)
    hid = mat("#F1F5F9", 0.25, coat=1.0)
    enlace = mat("#9AA5B1", 0.3, 0.5)
    b.add(sphere(3), oxi, loc=(0, 0, 1.0), scl=0.62)
    for s in (-1, 1):
        a = math.radians(52.25)
        d = Vector((s * math.sin(a), 0, -math.cos(a)))
        p = Vector((0, 0, 1.0)) + d * 1.05
        b.add(sphere(3), hid, loc=tuple(p), scl=0.4)
        b.add(sweep([Vector((0, 0, 1.0)) + d * 0.4, p - d * 0.25], 0.1, 16, name="enlace"), enlace)


def _b_gota(b):
    prof = []
    for i in range(13):
        a = math.pi / 2 * i / 12
        prof.append((0.6 * math.sin(a), 0.6 - 0.6 * math.cos(a)))
    for i in range(1, 15):
        t = i / 14
        prof.append((0.6 * (1 - t) ** 1.6 * math.cos(t * 0.6), 0.6 + 1.1 * t))
    prof.append((0, 1.72))
    b.add(lathe(prof, 48, "gota"), mat("#38BDF8", 0.04, emit=0.35, alpha=0.75, coat=1.0), sub=1, inner="#7DD3FC")
    b.add(sphere(2), mat("#FFFFFF", 0.1, emit=3.0), loc=(-0.22, -0.45, 0.85), scl=(0.08, 0.04, 0.14), bbox=False)


def _b_enchufe(b):
    b.add(cube("cuerpo"), mat("#F1F1F1", 0.35), loc=(0, 0, 0.5), scl=(0.9, 0.6, 1.0), bev=0.12)
    metal = mat("#D4AF37", 0.2, 1.0)
    for x in (-0.18, 0.18):
        b.add(cube(), metal, loc=(x, 0, 1.25), scl=(0.07, 0.2, 0.55), bev=0.01)
    pts = [(0, 0, 0), (0, 0, -0.3), (0.3, 0, -0.6), (0.9, 0, -0.65), (1.3, 0, -0.4)]
    b.add(sweep(pts, 0.09, 12, name="cable"), mat("#2B2D42", 0.5), loc=(0, 0, 0.05))


def _b_rayo(b):
    pts = [(-0.15, 2.0), (0.75, 2.0), (0.25, 1.15), (0.7, 1.15), (-0.45, -0.2), (0.0, 0.85), (-0.5, 0.85)]
    b.add(extrude(pts, 0.28, "rayo"), mat("#FFD60A", 0.3, emit=4.0), bev=0.05)


def _llama(r, h, n=24):
    prof = [(0, 0)]
    for i in range(1, n):
        t = i / n
        prof.append((r * math.sin(math.pi * t ** 0.7) * (1 - t) ** 0.4, h * t))
    prof.append((0, h))
    return lathe(prof, 32, "llama")


def _b_fuego(b):
    b.add(_llama(0.75, 2.2), mat("#F3470C", 0.5, emit=4.0, alpha=0.85), disp=0.15, sub=1)
    b.add(_llama(0.55, 1.6), mat("#FF9F1C", 0.5, emit=6.0), loc=(0, -0.08, 0), disp=0.1, sub=1)
    b.add(_llama(0.32, 0.95), mat("#FFE66D", 0.5, emit=9.0), loc=(0, -0.15, 0), sub=1)
    for k in range(4):
        b.add(cube(), mat("#4A2C17", 0.7), loc=(0, 0, 0.05), rot=(0, 0, k * 0.8), scl=(1.4, 0.18, 0.18), bev=0.05,
              bbox=False)


def _b_onda(b):
    for k in range(3):
        b.add(torus(0.5 + 0.45 * k, 0.05, 64, 12), mat("#22D3EE", 0.2, emit=4.0 - k, alpha=1 - 0.2 * k),
              loc=(0, 0, 1.4), rot=(math.pi / 2, 0, 0))
    b.add(sphere(3), mat("#E0FBFF", 0.1, emit=6.0), loc=(0, 0, 1.4), scl=0.22)


def _b_antena(b):
    prof = [(0, 0)] + [(1.1 * t, 0.45 * t * t) for t in [i / 16 for i in range(1, 17)]]
    b.add(lathe(prof, 48, "plato"), mat("#EEF2F5", 0.3), loc=(0, 0, 1.2), rot=(math.radians(-60), 0, 0), sol=0.04)
    metal = mat("#9AA5B1", 0.3, 0.8)
    b.add(cyl(0.08, 0.08, 1.2, 16), metal)
    b.add(cyl(0.5, 0.45, 0.15, 32), metal)
    b.add(sweep([(0, -0.2, 1.25), (0, -0.85, 1.6)], 0.03, 8, name="brazo"), metal)
    b.add(sphere(2), mat("#F43F5E", 0.2, emit=3.0), loc=(0, -0.88, 1.62), scl=0.07)


def _b_copo_nieve(b):
    hielo = mat("#BFE9FF", 0.08, emit=0.8, alpha=0.85, coat=1.0)
    c = Vector((0, 0, 1.2))
    for k in range(6):
        a = math.pi / 3 * k
        d = Vector((math.cos(a), 0, math.sin(a)))
        b.add(cube(), hielo, loc=tuple(c + d * 0.6), rot=(0, -a, 0), scl=(1.2, 0.08, 0.1), bev=0.03)
        for f in (0.45, 0.8):
            for s in (-1, 1):
                a2 = a + s * math.radians(45)
                d2 = Vector((math.cos(a2), 0, math.sin(a2)))
                b.add(cube(), hielo, loc=tuple(c + d * f + d2 * 0.14), rot=(0, -a2, 0), scl=(0.32, 0.07, 0.08),
                      bev=0.02)
    b.add(cyl(0.22, 0.22, 0.12, 6), hielo, loc=tuple(c - Vector((0, 0.06, 0))), rot=(math.pi / 2, 0, 0))


def _b_termometro(b):
    b.add(lathe([(0, 0), (0.18, 0.02), (0.2, 0.2), (0.12, 0.4), (0.12, 2.0), (0, 2.08)], 32, "tubo"),
          mat("#E8F4FF", 0.05, alpha=0.4, coat=1.0))
    rojo = mat("#EF233C", 0.2, emit=1.0)
    b.add(sphere(3), rojo, loc=(0, 0, 0.2), scl=0.17)
    b.add(cyl(0.05, 0.05, 1.3, 16), rojo, loc=(0, 0, 0.3))


# ------------------------------------------------------------------ modelos: espacio y naturaleza


def _esfera_planeta(b, kind, R=1.0):
    me = uvsphere(96, 48, kind)
    b.add(me, mat_planeta(kind), loc=(0, 0, R), scl=R, inner="#B5452B")
    if kind == "tierra":
        nm, nt, nb = _new_mat("nubes")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 4.5
        nz.inputs["Detail"].default_value = 8
        rp = nt.nodes.new("ShaderNodeValToRGB")
        rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = 0.55, 0.72
        nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
        nt.links.new(rp.outputs["Color"], nb.inputs["Alpha"])
        _set(nb, "Base Color", rgba("#FFFFFF"))
        try:
            nm.surface_render_method = "DITHERED"
        except Exception:  # noqa: BLE001
            pass
        b.add(me, nm, loc=(0, 0, R), scl=R * 1.015, bbox=False)
    if kind != "sol":
        b.add(me, mat_fresnel("#6FB7FF" if kind == "tierra" else "#C9C9D6", 1.6 if kind == "tierra" else 0.5),
              loc=(0, 0, R), scl=R * 1.05, bbox=False)
    else:
        b.add(me, mat_fresnel("#FFB703", 4.0), loc=(0, 0, R), scl=R * 1.12, bbox=False)


def _b_tierra(b):
    _esfera_planeta(b, "tierra")


def _b_luna(b):
    _esfera_planeta(b, "luna")


def _b_sol(b):
    _esfera_planeta(b, "sol")


def _b_ola(b):
    perfil = [(-2.0, 0.0), (-1.2, 0.05), (-0.5, 0.35), (0.1, 1.0), (0.45, 1.6), (0.55, 1.95), (0.35, 2.1),
              (0.05, 2.0), (-0.15, 1.75), (-0.1, 1.55)]
    bm = bmesh.new()
    rows = []
    for j in range(9):
        y = -1.2 + 2.4 * j / 8
        k = 1 - 0.25 * abs(j - 4) / 4
        rows.append([bm.verts.new((x, y, z * k)) for x, z in perfil])
    for a, c in zip(rows, rows[1:]):
        for i in range(len(perfil) - 1):
            bm.faces.new((a[i], a[i + 1], c[i + 1], c[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = _to_mesh(bm, "ola")
    b.add(me, mat_tex("#0E7490", "#38BDF8", 3, 0.08, bump=0.2, coat=1.0, sss=0.2, name="agua"), sol=0.12, sub=2)
    espuma = mat("#F0FBFF", 0.6, emit=0.3)
    for j in range(10):
        y = -1.1 + 2.2 * j / 9
        b.add(sphere(2), espuma, loc=(0.35, y, 1.95 * (1 - 0.25 * abs(j - 4.5) / 4.5)), scl=0.16)
    b.add(cube(), mat_tex("#075985", "#0EA5E9", 2, 0.1, bump=0.15, name="mar"), loc=(-0.6, 0, -0.05),
          scl=(3.4, 2.6, 0.1))


def _b_ciudad_noche(b):
    rng = b.rng
    x = -2.0
    while x < 2.0:
        w = rng.uniform(0.35, 0.65)
        h = rng.uniform(0.8, 2.6)
        b.add(cube(), mat_ventanas(scale=rng.choice([5.0, 6.5, 8.0])), loc=(x + w / 2, rng.uniform(-0.3, 0.3), h / 2),
              scl=(w, 0.6, h), bev=0.01)
        if rng.random() < 0.3:
            b.add(cyl(0.02, 0.02, 0.5, 8), mat("#9AA5B1", 0.4), loc=(x + w / 2, 0, h))
            b.add(sphere(2), mat("#F43F5E", 0.2, emit=5.0), loc=(x + w / 2, 0, h + 0.52), scl=0.04)
        x += w + 0.06
    b.add(cube(), mat("#0F172A", 0.6), loc=(0, 0, -0.02), scl=(4.4, 1.4, 0.04))


def _b_estrella(b):
    pts = []
    for k in range(10):
        a = math.pi / 2 + math.pi * k / 5
        r = 1.0 if k % 2 == 0 else 0.42
        pts.append((r * math.cos(a), 1.0 + r * math.sin(a)))
    b.add(extrude(pts, 0.35, "estrella"), mat("#FFC300", 0.3, emit=2.5, coat=1.0), bev=0.12)


def _b_arbol(b):
    b.add(cyl(0.16, 0.11, 1.2, 16), mat_tex("#6B4226", "#4A2C17", 15, 0.8, bump=0.5, name="corteza"))
    hojas = mat_tex("#3A7D44", "#68B04D", 3, 0.6, bump=0.4, name="hojas")
    for (x, z, r) in [(0, 1.6, 0.75), (-0.45, 1.3, 0.5), (0.45, 1.35, 0.52), (0.1, 2.05, 0.5)]:
        b.add(sphere(3), hojas, loc=(x, 0, z), scl=r, disp=0.12)


# ------------------------------------------------------------------ modelos: varios


def _b_corazon(b):
    pts = []
    for i in range(64):
        t = 2 * math.pi * i / 64
        x = 16 * math.sin(t) ** 3
        z = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((x / 16, (z + 17) / 16))
    b.add(extrude(pts, 0.5, "corazon"), mat("#E11D48", 0.18, coat=1.0, sss=0.1), bev=0.2, sub=2, inner="#FB7185")


def _b_persona(b):
    piel = mat("#E0B48C", 0.5, sss=0.2)
    ropa = mat("#3A86FF", 0.55)
    pant = mat("#1F2937", 0.6)
    for x in (-0.13, 0.13):
        b.add(sweep([(x, 0, 0.05), (x, 0, 0.85)], 0.09, 12), pant)
        b.add(sphere(2), mat("#111827", 0.6), loc=(x, -0.05, 0.05), scl=(0.1, 0.16, 0.06))
    b.add(sweep([(0, 0, 0.85), (0, 0, 1.45)], [0.22, 0.24], 16), ropa)
    for s in (-1, 1):
        b.add(sweep([(s * 0.28, 0, 1.4), (s * 0.33, 0, 0.95)], 0.07, 10), ropa)
        b.add(sphere(2), piel, loc=(s * 0.33, 0, 0.9), scl=0.075)
    b.add(sphere(3), piel, loc=(0, 0, 1.68), scl=0.2)
    b.add(sphere(3), mat("#3B2416", 0.7), loc=(0, 0.03, 1.76), scl=(0.21, 0.2, 0.13))


def _b_reloj(b):
    rojo = mat("#E63946", 0.3, coat=1.0)
    b.add(cyl(0.8, 0.8, 0.4, 64), rojo, loc=(0, 0.2, 1.0), rot=(math.pi / 2, 0, 0))
    b.add(cyl(0.7, 0.7, 0.02, 64), mat("#FFFDF7", 0.3), loc=(0, -0.21, 1.0), rot=(math.pi / 2, 0, 0))
    neg = mat("#111827", 0.4)
    b.add(cube(), neg, loc=(0.1, -0.24, 1.15), rot=(0, -0.6, 0), scl=(0.05, 0.02, 0.4))
    b.add(cube(), neg, loc=(0.18, -0.24, 0.98), rot=(0, 1.2, 0), scl=(0.04, 0.02, 0.5))
    metal = mat("#D4AF37", 0.2, 1.0)
    for s in (-1, 1):
        b.add(sphere(3), metal, loc=(s * 0.5, 0, 1.85), scl=(0.3, 0.3, 0.22))
        b.add(cyl(0.05, 0.05, 0.3, 12), metal, loc=(s * 0.55, 0, 0.0), rot=(0, s * 0.3, 0))


def _b_interrogacion(b):
    pts = []
    for i in range(20):
        a = math.pi * 1.15 - math.pi * 1.45 * i / 19
        pts.append((0.55 * math.cos(a), 0, 1.75 + 0.5 * math.sin(a)))
    pts += [(0.05, 0, 1.0), (0.0, 0, 0.7)]
    m = mat("#A855F7", 0.25, emit=0.6, coat=1.0)
    b.add(sweep(pts, 0.14, 16, name="gancho"), m)
    b.add(sphere(3), m, loc=(0, 0, 0.25), scl=0.17)


def _b_nevera(b):
    cuerpo = mat("#E5EDF5", 0.22, metal=0.18, coat=1.0)
    puerta = mat("#F4F8FC", 0.18, metal=0.12, coat=1.0)
    acero = mat("#94A3B8", 0.22, metal=0.92)
    hielo = mat("#38BDF8", 0.15, emit=2.2)
    b.add(cube(), cuerpo, loc=(0, 0, 1.1), scl=(1.15, 0.92, 2.2), bev=0.08)
    # puerta congelador arriba + puerta principal abajo
    b.add(cube(), puerta, loc=(0, -0.47, 1.78), scl=(1.1, 0.08, 0.72), bev=0.04)
    b.add(cube(), puerta, loc=(0, -0.47, 0.7), scl=(1.1, 0.08, 1.32), bev=0.04)
    # manijas metálicas
    b.add(cyl(0.035, 0.035, 0.45, 16), acero, loc=(0.42, -0.55, 1.76))
    b.add(cyl(0.035, 0.035, 0.75, 16), acero, loc=(0.42, -0.55, 0.95))
    # dispensador de agua/hielo iluminado
    b.add(cube(), mat("#1E293B", 0.3), loc=(-0.22, -0.51, 1.05), scl=(0.28, 0.04, 0.36), bev=0.02)
    b.add(cube(), hielo, loc=(-0.22, -0.535, 1.18), scl=(0.2, 0.015, 0.05))


def _b_avion(b):
    blanco = mat("#F8FAFC", 0.22, coat=1.0)
    azul = mat("#2563EB", 0.28, coat=1.0)
    cristal = mat("#0F172A", 0.08, coat=1.0)
    metal = mat("#CBD5E1", 0.25, metal=0.85)
    # fuselaje aerodinámico
    b.add(sphere(3), blanco, loc=(0, 0, 0.9), scl=(0.32, 1.35, 0.34))
    # cabina
    b.add(sphere(3), cristal, loc=(0, -0.92, 1.02), scl=(0.24, 0.26, 0.14))
    # alas principales
    b.add(cube(), blanco, loc=(0, -0.05, 0.86), scl=(2.35, 0.44, 0.06), bev=0.03)
    # punta de alas (winglets)
    for s in (-1, 1):
        b.add(cube(), azul, loc=(s * 1.18, 0.02, 0.98), rot=(0, s * -0.25, 0), scl=(0.05, 0.24, 0.26), bev=0.015)
        b.add(cyl(0.11, 0.12, 0.42, 20), metal, loc=(s * 0.56, -0.18, 0.73), rot=(math.pi / 2, 0, 0))
    # cola vertical y estabilizadores
    b.add(cube(), azul, loc=(0, 1.08, 1.32), rot=(-0.25, 0, 0), scl=(0.07, 0.38, 0.62), bev=0.02)
    b.add(cube(), blanco, loc=(0, 1.05, 0.96), scl=(0.88, 0.24, 0.05), bev=0.02)


def _b_bateria(b):
    cuerpo = mat("#1E293B", 0.25, metal=0.55, coat=0.6)
    cobre = mat("#D97706", 0.2, metal=0.92)
    brillo = mat("#22C55E", 0.2, emit=3.2)
    plata = mat("#E2E8F0", 0.18, metal=0.95)
    # cilindro principal
    b.add(cyl(0.55, 0.55, 1.65, 48), cuerpo, loc=(0, 0, 0.0))
    # banda superior cobriza (estilo pila clásica)
    b.add(cyl(0.56, 0.56, 0.46, 48), cobre, loc=(0, 0, 1.18))
    # anillo indicador de carga neón
    b.add(cyl(0.57, 0.57, 0.12, 48), brillo, loc=(0, 0, 0.72))
    b.add(cyl(0.57, 0.57, 0.12, 48), brillo, loc=(0, 0, 0.48))
    # terminal positivo arriba y base abajo
    b.add(cyl(0.22, 0.2, 0.2, 32), plata, loc=(0, 0, 1.64))
    b.add(cyl(0.56, 0.56, 0.08, 48), plata, loc=(0, 0, 0.0))


def _b_hielo(b):
    cubo = mat("#BAE6FD", 0.08, alpha=0.72, coat=1.0)
    nucleo = mat("#38BDF8", 0.12, emit=0.9, alpha=0.85)
    b.add(cube(), cubo, loc=(0, 0, 0.85), scl=(1.45, 1.45, 1.45), bev=0.18, sub=1)
    # burbujas internas atrapadas en el hielo
    for (x, y, z, r) in [(-0.22, -0.1, 0.95, 0.14), (0.25, 0.12, 0.72, 0.11), (0.05, -0.2, 1.12, 0.09)]:
        b.add(sphere(2), nucleo, loc=(x, y, z), scl=r)


def _b_moneda(b):
    oro = mat("#F59E0B", 0.16, metal=0.96, coat=0.5)
    oro_brillo = mat("#FDE047", 0.18, metal=0.9, emit=0.35)
    b.add(cyl(0.95, 0.95, 0.2, 64), oro, loc=(0, 0.1, 1.0), rot=(math.pi / 2, 0, 0))
    b.add(cyl(0.78, 0.78, 0.23, 64), oro_brillo, loc=(0, 0.115, 1.0), rot=(math.pi / 2, 0, 0))
    b.add(cyl(0.68, 0.68, 0.21, 64), oro, loc=(0, 0.105, 1.0), rot=(math.pi / 2, 0, 0))
    # símbolo central en relieve
    b.add(cube(), oro_brillo, loc=(0, -0.02, 1.0), scl=(0.14, 0.05, 0.75), bev=0.02)
    b.add(cube(), oro_brillo, loc=(0, -0.02, 1.12), scl=(0.42, 0.05, 0.12), bev=0.02)
    b.add(cube(), oro_brillo, loc=(0, -0.02, 0.88), scl=(0.42, 0.05, 0.12), bev=0.02)


def mat_cerebro(c_gyro="#F4A6B8", c_surco="#7A1F3D", sss=0.35):
    """Circunvoluciones de verdad: bandas de onda muy distorsionadas = surcos oscuros serpenteantes con relieve."""
    key = ("cerebro", c_gyro, c_surco, sss)
    if key in _M:
        return _M[key]
    m, nt, b = _new_mat("cerebro")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # coordenadas retorcidas por ruido -> bordes de Voronoi = surcos serpenteantes entre circunvoluciones
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 2.2, 2.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (0.5, 0.5, 0.5)
    nt.links.new(nz.outputs["Color"], sub.inputs[0])
    sc = nt.nodes.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    sc.inputs["Scale"].default_value = 1.1
    nt.links.new(sub.outputs[0], sc.inputs[0])
    add = nt.nodes.new("ShaderNodeVectorMath")
    nt.links.new(tc.outputs["Object"], add.inputs[0])
    nt.links.new(sc.outputs[0], add.inputs[1])
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.feature = "DISTANCE_TO_EDGE"
    vo.inputs["Scale"].default_value = 3.8
    nt.links.new(add.outputs[0], vo.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB")  # borde de celda = surco fino y oscuro
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = 0.02, 0.11
    rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = rgba(c_surco), rgba(c_gyro)
    nt.links.new(vo.outputs["Distance"], rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.9
    bp.inputs["Distance"].default_value = 0.08
    nt.links.new(rp.outputs["Color"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    _set(b, "Roughness", 0.34)
    _set(b, "Subsurface Weight", sss)
    _set(b, "Coat Weight", 0.25)  # brillo húmedo
    m.diffuse_color = rgba(c_gyro)
    _M[key] = m
    return m


def _surcos(ob, fuerza=0.03, escala=0.16):
    """Relieve real (no solo pintado): mármol turbulento como desplazamiento = pliegues en la silueta."""
    tx = bpy.data.textures.new("surcos", "MARBLE")
    tx.marble_type, tx.noise_basis_2 = "SHARPER", "SIN"
    tx.turbulence, tx.noise_scale, tx.noise_depth = 9.0, escala, 3
    md = ob.modifiers.new("surcos", "DISPLACE")
    md.texture, md.strength, md.mid_level = tx, fuerza, 0.75


def _b_cerebro(b):
    """Cerebro anatómico: frente en -Y. Dos hemisferios con fisura central, lóbulo temporal, cerebelo rayado y tronco."""
    gyro = mat_cerebro()
    cereb = mat_cerebro("#E890A6", "#6B1834", 0.3)
    tallo = mat("#E8A0B4", 0.42, sss=0.3)
    for s in (-1, 1):
        h = b.add(sphere(5), gyro, loc=(s * 0.37, 0, 1.08), scl=(0.40, 0.80, 0.58))
        _surcos(h)
        t = b.add(sphere(4), gyro, loc=(s * 0.42, -0.18, 0.80), scl=(0.30, 0.46, 0.26))  # lóbulo temporal
        _surcos(t, 0.05)
        c = b.add(sphere(4), cereb, loc=(s * 0.22, 0.58, 0.66), scl=(0.26, 0.22, 0.18))  # cerebelo
        md = c.modifiers.new("hojas", "DISPLACE")  # láminas horizontales finas del cerebelo
        tx = bpy.data.textures.new("hojas", "WOOD")
        tx.wood_type, tx.noise_basis_2, tx.noise_scale = "BANDS", "SIN", 0.04
        md.texture, md.strength, md.direction = tx, 0.025, "NORMAL"
    b.add(cyl(0.13, 0.17, 0.62, 24), tallo, loc=(0, 0.34, 0.08), rot=(-0.35, 0, 0))

BUILDERS = {
    "platano": _b_platano, "huevo": _b_huevo, "pancakes": _b_pancakes, "pancake": _b_pancake, "aceite": _b_aceite,
    "bol": _b_bol, "batidor": _b_batidor, "cuchara": _b_cuchara, "cuchillo": _b_cuchillo, "olla_sopa": _b_olla_sopa,
    "pizza": _b_pizza, "espagueti": _b_espagueti, "plato": _b_plato, "mantequilla": _b_mantequilla,
    "miel": _b_miel, "microondas": _b_microondas, "nevera": _b_nevera, "avion": _b_avion, "bateria": _b_bateria,
    "hielo": _b_hielo, "magnetron": _b_magnetron, "molecula_agua": _b_molecula_agua,
    "gota": _b_gota, "enchufe": _b_enchufe, "rayo": _b_rayo, "fuego": _b_fuego, "onda": _b_onda,
    "antena": _b_antena, "copo_nieve": _b_copo_nieve, "termometro": _b_termometro, "tierra": _b_tierra,
    "luna": _b_luna, "sol": _b_sol, "ola": _b_ola, "ciudad_noche": _b_ciudad_noche, "estrella": _b_estrella,
    "arbol": _b_arbol, "corazon": _b_corazon, "cerebro": _b_cerebro, "moneda": _b_moneda,
    "persona": _b_persona, "reloj": _b_reloj, "tapa": _b_tapa,
    "interrogacion": _b_interrogacion,
}
assert set(BUILDERS) == set(MODELOS), set(MODELOS) ^ set(BUILDERS)
