"""Corte anatómico 3D de una cabeza (estilo Zack D Films): cráneo abierto, cerebro con surcos, paladar, lengua
que se mueve, nervio trigémino con impulsos, arterias que se contraen/dilatan con el pulso, venas, mandíbula
articulada (ATM) y vértebras del cuello con sus discos.

"foco" decide qué se ilustra en la palabra clave (tm):
  frio      el hielo entra en la boca y congela el paladar
  vasos     los vasos se cierran con el frío y luego se hinchan latiendo
  nervio    impulsos viajan por el trigémino del paladar a la frente -> dolor en la frente
  cerebro   el cerebro se ilumina (no siente dolor) mientras los vasos laten alrededor
  lengua    la lengua sube, presiona el paladar y lo calienta (la escarcha se derrite)
  articulacion  la mandíbula abre/cierra sobre su articulación y se ven las vértebras
  todo      frío -> nervio -> dolor (por defecto)
Se ejecuta DENTRO de Blender (blender_shots.py la registra como plantilla "anatomia").
"""
from __future__ import annotations

import math

import bpy
from mathutils import Vector

Y_FRENTE = -0.88  # nervios y vasos por delante del corte (la cámara mira desde -Y)
TMJ = Vector((-0.28, 0.0, 1.86))  # articulación temporomandibular
PALADAR = Vector((0.45, 0.0, 1.62))
ETIQUETAS = {"frio": "ROOF OF MOUTH", "vasos": "BLOOD VESSELS", "nervio": "TRIGEMINAL NERVE",
             "cerebro": "BRAIN: NO PAIN SENSORS", "lengua": "TONGUE", "articulacion": "JAW JOINT", "todo": "FOREHEAD"}


def _catmull(pts, n=8):
    p = [Vector(x) for x in pts]
    p = [p[0]] + p + [p[-1]]
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-2])
    return out


def _tubo(S, B, pts, r, mat, name):
    """Tubo suave por los puntos; devuelve (curva, puntos remuestreados). bevel_depth queda animable."""
    pts = _catmull(pts)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = r, 4, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (c.x, c.y, c.z, 1)
    ob = B.link(bpy.data.objects.new(name, cu))
    cu.materials.append(mat)
    S.anim(cu, "bevel_depth")
    return cu, pts


def _en_ruta(pts, q):
    """Punto a la fracción q (0-1) de la longitud de la polilínea."""
    segs = [(a, b, (b - a).length) for a, b in zip(pts, pts[1:])]
    L = sum(s[2] for s in segs) or 1.0
    d = max(0.0, min(1.0, q)) * L
    for a, b, l in segs:
        if d <= l:
            return a.lerp(b, d / max(l, 1e-6))
        d -= l
    return pts[-1]


def _media(ob):
    """Quita la mitad del cráneo que mira a la cámara (y<0): corte sagital real."""
    import bmesh
    me = ob.data.copy()
    ob.data = me
    bm = bmesh.new()
    bm.from_mesh(me)
    inv = ob.matrix_basis.inverted()
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=inv @ Vector((0, 0, 0)),
                           plane_no=(ob.matrix_basis.to_3x3().transposed() @ Vector((0, 1, 0))).normalized(),
                           clear_inner=True)
    bm.to_mesh(me)
    bm.free()


def _impulsos(S, B, pts, t0, dur, color, n=4, r=0.055):
    """Bolitas de luz que recorren el nervio de t0 a t0+dur (en tren)."""
    for j in range(n):
        b = B.ball("impulso", B.pmat(color, 0.2, emit=14), r, pts[0], sub=1)
        S.anim(b, "location", "scale")

        def u(t, b=b, j=j):
            q = (t - t0 - j * dur * 0.18) / dur
            if not 0 <= q <= 1:
                b.scale = (0, 0, 0)
                return
            b.location = _en_ruta(pts, q)
            s = r * (1.0 + 0.35 * math.sin(t * 30 + j))
            b.scale = (s, s, s)
        S.up(u)


def _chispas(S, B, centro, t0, n, radio, color):
    """Chispitas finas (las de blender_shots son enormes en primer plano)."""
    m = B.pmat(color, 0.2, emit=9.0)
    for k in range(n):
        a, b_ = S.rng.uniform(0, 6.283), S.rng.uniform(-0.8, 1.0)
        dirv = Vector((math.cos(a), -0.3 * abs(math.sin(a)), b_)).normalized() * radio * S.rng.uniform(0.4, 1.1)
        d, dl = B.ball("chispa", m, 0.025, centro, sub=2), S.rng.uniform(0, 0.2)
        S.anim(d, "location", "scale")

        def u(t, d=d, dirv=dirv, dl=dl):
            dt = t - t0 - dl
            if not 0 <= dt <= 0.8:
                d.scale = (0, 0, 0)
                return
            d.location = centro + dirv * B.e_out(dt / 0.6)
            sc = 0.028 * math.sin(math.pi * dt / 0.8)
            d.scale = (sc, sc, sc)
        S.up(u)


def t_anatomia(S, B):
    tm, D = S.tm, S.D
    foco = str(S.spec.get("foco") or "todo").lower()
    # en los planos de la boca, nervios y vasos pasan detrás para no tapar lengua y paladar
    yf = Y_FRENTE if foco not in ("frio", "lengua", "articulacion") else 0.55
    GANGLIO, FRENTE = Vector((0.02, yf, 2.06)), Vector((1.02, yf, 2.98))
    md = B.modelos3d
    hueso = md.mat("#EDE3CF", 0.62, sss=0.08)
    piel = B._xray_mat(S.spec.get("color_scan", "#7DD3FC"), 0.10)
    piel.node_tree.nodes.get("Principled BSDF").inputs["Emission Strength"].default_value = 0.35
    piel.node_tree.nodes.get("Principled BSDF").inputs["Alpha"].default_value = 0.07
    piel.surface_render_method = "BLENDED"  # transparencia suave: con DITHERED todo se veía granulado
    piel.use_backface_culling = True
    nervio_m = B.pmat("#FACC15", 0.3, emit=1.6)
    arteria_m = md.mat("#D61F2C", 0.28, coat=0.6, sss=0.2)
    vena_m = md.mat("#2F5BD6", 0.3, coat=0.5, sss=0.2)
    disco_m = md.mat("#93C5FD", 0.35, sss=0.3)
    dientes_m = md.mat("#FFFFFF", 0.2, coat=0.4)

    # piel translúcida: cráneo + cara + nariz + mentón + cuello (silueta de perfil, mira a +X)
    for loc, scl in (((0, 0, 2.62), (1.2, 0.98, 1.16)), ((0.6, 0, 1.78), (0.66, 0.72, 0.78)),
                     ((1.2, 0, 2.08), (0.16, 0.12, 0.24)), ((0.88, 0, 1.22), (0.26, 0.34, 0.2))):
        sh = B.ball("piel", piel, 1.0, loc, sub=4)
        sh.scale = scl
    B.mesh_obj("cuello", B.cone_mesh("cuello", 0.5, 0.46, 1.5, 40), piel, (-0.18, 0, 0.0))
    # cráneo abierto (hueso con grosor) + órbita + maxilar
    cr = B.ball("craneo", hueso, 1.0, (0, 0, 2.64), sub=5)
    cr.scale = (1.07, 0.88, 1.02)
    _media(cr)
    sol = cr.modifiers.new("grosor", "SOLIDIFY")
    sol.thickness, sol.offset = 0.06, -1
    B.ball("maxilar", hueso, 1.0, (0.42, 0.02, 1.73), sub=4).scale = (0.5, 0.46, 0.09)
    B.ball("ojo", md.mat("#F8FAFC", 0.15, coat=1.0), 0.17, (0.86, -0.25, 2.34), sub=3)
    B.ball("iris", md.mat("#2563EB", 0.1, coat=1.0), 0.075, (1.0, -0.25, 2.34), sub=2).scale = (0.04, 0.075, 0.075)
    # cerebro con surcos (frente hacia +X)
    cer = md.construir("cerebro", 1.62)
    cer.rotation_euler = (0, 0, math.radians(90))
    cer.location = (-0.04, 0.05, 1.86)
    # paladar (mucosa que se congela) y dientes superiores
    mucosa = md.mat("#F08CA0", 0.35, sss=0.3, name="paladar")
    mucosa = mucosa.copy()  # material propio: su color se anima
    B.ball("paladar", mucosa, 1.0, (PALADAR.x, 0.02, PALADAR.z), sub=4).scale = (0.48, 0.42, 0.045)
    bsdf = mucosa.node_tree.nodes.get("Principled BSDF")
    col_in, emi_in = bsdf.inputs["Base Color"], bsdf.inputs["Emission Strength"]
    bsdf.inputs["Emission Color"].default_value = B.rgba("#7DD3FC")
    S.anim(col_in, "default_value")
    S.anim(emi_in, "default_value")
    for k in range(5):
        B.box("diente", (0.08, 0.14, 0.13), (0.72 + k * 0.045, -0.3 + k * 0.15, 1.55), dientes_m, bevel=0.02)
    # mandíbula articulada: todo lo de abajo cuelga de la bisagra (ATM)
    bis = B.empty("atm", TMJ)
    S.anim(bis, "rotation_euler")
    _tubo(S, B, [TMJ, (-0.24, 0, 1.3), (0.2, 0, 1.18), (0.85, 0, 1.2)], 0.09, hueso, "mandibula")
    mand = bpy.data.objects["mandibula"]
    mand.parent, mand.location = bis, -TMJ
    for k in range(5):
        d = B.box("diente_inf", (0.08, 0.14, 0.12), (0.72 + k * 0.045, -0.3 + k * 0.15, 1.33), dientes_m, bevel=0.02)
        d.parent, d.location = bis, d.location - TMJ
    condilo = B.ball("condilo", B.pmat("#FDE68A", 0.3, emit=0.0), 0.11, TMJ, sub=3)
    S.anim(condilo, "scale")
    # lengua: metaballs = músculo blando que se arquea hasta el paladar
    mb = bpy.data.metaballs.new("lengua")
    mb.resolution, mb.render_resolution = 0.05, 0.03
    reposo = [Vector((0.05 + 0.13 * i, 0, 1.36 + 0.02 * i)) for i in range(6)]
    arriba = [Vector((0.05 + 0.13 * i, 0, 1.36 + 0.22 * math.sin(math.pi * (i + 1) / 7) + 0.04 * i)) for i in range(6)]
    els = []
    for i, p in enumerate(reposo):
        el = mb.elements.new()
        el.type, el.radius = "ELLIPSOID", 0.3 - 0.02 * i  # size_* multiplica al radio
        el.size_x, el.size_y, el.size_z = 1.0, 2.0 - 0.12 * i, 0.8
        el.co = p - TMJ
        S.anim(el, "co")
        els.append(el)
    lengua = B.link(bpy.data.objects.new("lengua", mb))
    lengua_m = md.mat_tex("#E2556E", "#F2879A", 18.0, 0.4, bump=0.35, sss=0.35, name="lengua").copy()
    lb = lengua_m.node_tree.nodes.get("Principled BSDF")
    lb.inputs["Emission Color"].default_value = B.rgba("#FB923C")
    lengua_emi = lb.inputs["Emission Strength"]
    S.anim(lengua_emi, "default_value")
    mb.materials.append(lengua_m)
    lengua.parent, lengua.location = bis, (0, 0, 0)
    # vértebras cervicales con discos (articulaciones del cuello)
    for k in range(5):
        z = 0.12 + k * 0.27
        B.mesh_obj("vertebra", B.cone_mesh("vb", 0.2, 0.2, 0.17, 24), hueso, (-0.3 - 0.03 * k, 0, z))
        B.box("apofisis", (0.34, 0.1, 0.1), (-0.58 - 0.03 * k, 0, z + 0.08), hueso, bevel=0.03)
        B.mesh_obj("disco", B.cone_mesh("dc", 0.19, 0.19, 0.08, 24), disco_m, (-0.3 - 0.03 * k, 0, z + 0.18))
    # nervio trigémino: ganglio + 3 ramas (V1 frente, V2 paladar, V3 mandíbula)
    B.ball("ganglio", nervio_m, 0.11, GANGLIO, sub=3)
    _, v1 = _tubo(S, B, [GANGLIO, (0.42, yf, 2.3), (0.8, yf, 2.62), FRENTE], 0.028, nervio_m, "v1")
    _, v2 = _tubo(S, B, [GANGLIO, (0.35, yf, 1.92), (0.5, yf, 1.74), (PALADAR.x + 0.1, yf, PALADAR.z)], 0.026, nervio_m, "v2")
    _tubo(S, B, [GANGLIO, (-0.06, yf, 1.7), (0.3, yf, 1.34), (0.82, yf, 1.26)], 0.024, nervio_m, "v3")
    _tubo(S, B, [GANGLIO, (-0.2, yf, 2.12), (-0.32, yf * 0.6, 2.0)], 0.035, nervio_m, "raiz")
    for a, b in (((0.8, yf, 2.62), (0.98, yf, 2.75)), ((0.5, yf, 1.74), (0.72, yf, 1.66)), ((0.55, yf, 1.7), (0.25, yf, 1.63))):
        _tubo(S, B, [a, b], 0.014, nervio_m, "rama")
    # arterias (laten) y venas
    yv = yf + 0.06
    arterias = []
    for pts, r in (([(-0.05, yv, 0.05), (0.02, yv, 1.0), (0.05, yv, 1.58), (0.62, yv, 1.6)], 0.05),
                   ([(0.05, yv, 1.58), (0.2, yv, 2.0), (0.86, yv, 2.5), (0.74, yv, 3.22), (0.05, yv, 3.48)], 0.042),
                   ([(0.2, yv, 2.0), (-0.4, yv, 2.3), (-0.82, yv, 2.85)], 0.032),
                   ([(0.62, yv, 1.6), (0.92, yv, 1.66)], 0.026)):
        cu, p = _tubo(S, B, pts, r, arteria_m, "arteria")
        arterias.append((cu, p, r))
    for k in range(6):  # capilares sobre el cerebro
        a = math.radians(30 + 22 * k)
        c = Vector((0.0, yv, 2.64))
        p0 = c + Vector((math.cos(a) * 0.95, 0, math.sin(a) * 0.85))
        p1 = c + Vector((math.cos(a + 0.2) * 0.55, 0.05, math.sin(a + 0.2) * 0.5))
        cu, p = _tubo(S, B, [p0, (p0 + p1) / 2 + Vector((0.05, 0, 0.05)), p1], 0.016, arteria_m, "capilar")
        arterias.append((cu, p, 0.016))
    _tubo(S, B, [(-0.2, yv + 0.04, 0.05), (-0.22, yv + 0.04, 1.2), (-0.5, yv + 0.04, 2.2), (-0.62, yv + 0.04, 3.1),
                 (0.0, yv + 0.04, 3.6)], 0.036, vena_m, "vena")
    sangre = arterias[0][1] + arterias[1][1]
    for j in range(7):  # glóbulos rojos que suben por la carótida
        g = B.ball("globulo", md.mat("#FF4D5E", 0.3, emit=1.2), 0.045, sangre[0], sub=1)
        S.anim(g, "location")

        def ug(t, g=g, j=j):
            g.location = _en_ruta(sangre, ((t * (0.55 if foco != "vasos" or t < tm else 0.9)) + j / 7) % 1.0)
        S.up(ug)

    # ---- guion del foco
    frio_t = tm if foco == "frio" else (0.0 if foco in ("vasos", "nervio", "lengua", "cerebro") else tm * 0.45)
    frozen = foco != "articulacion"
    ice = None
    if foco in ("frio", "todo"):
        ice = S.modelo("hielo", 0.34, (2.2, -0.2, 1.5))
        for k in range(14):  # chorro helado que entra en la boca y golpea el paladar
            gb = B.ball("gota", B.pmat("#BAE6FD", 0.05, emit=3.0, alpha=0.85), 0.05, (2, 0, 1.5), sub=1)
            S.anim(gb, "location", "scale")

            def ugt(t, gb=gb, k=k):
                q = (t - (frio_t - 0.55) - k * 0.035) / 0.5
                if not 0 <= q <= 1:
                    gb.scale = (0, 0, 0)
                    return
                gb.location = Vector((1.7, -0.1 + 0.02 * (k % 3), 1.45)).lerp(Vector((0.55, 0, PALADAR.z - 0.06)), q)
                gb.scale = (0.05, 0.05, 0.05)
            S.up(ugt)
    t_imp = tm - 0.55 if foco in ("nervio", "todo") else None
    if foco == "todo":
        t_imp = min(D - 0.6, frio_t + 0.35)
    if t_imp is not None:
        _impulsos(S, B, v2[::-1], t_imp, 0.35, "#FFF7AE")
        _impulsos(S, B, v1, t_imp + 0.35, 0.3, "#FFF7AE")
        t_dolor = t_imp + 0.65
        B.ring(S, FRENTE + Vector((0.05, -0.1, 0)), t_dolor, "#EF4444", 1.1, 0.5, flat=False)
        _chispas(S, B, FRENTE, t_dolor, 18, 0.8, "#FF6B6B")
        B.flash_light(S, FRENTE + Vector((0.4, -1.0, 0)), t_dolor, 2500, "#FF3B3B")
        S.shakes.append(t_dolor)
        S.punches.append(t_dolor)
    if frozen:
        _chispas(S, B, Vector((PALADAR.x, -0.45, PALADAR.z)), frio_t, 18, 0.7, "#E0F2FE")
        B.puffs(S, Vector((0.9, -0.2, 1.5)), frio_t, n=5, color="#E0F2FE", spread_=0.6, rise=0.6, size=0.18,
                life=1.2, alpha=0.5)
    if foco == "lengua":
        _chispas(S, B, Vector((PALADAR.x, -0.45, PALADAR.z)), tm, 16, 0.6, "#FDBA74")
    lab = B.text3d(S, str(S.spec.get("etiqueta") or ETIQUETAS.get(foco, "")), 0.11, "#FFFFFF", 2.2)
    S.anim(lab, "location", "scale")
    # cámara: perfil 3/4 que se acerca a lo que se explica
    tgt, ancho = {"frio": ((0.55, 0, 1.8), 2.8), "lengua": ((0.4, 0, 1.75), 2.7), "nervio": ((0.4, 0, 2.35), 3.2),
                  "vasos": ((0.1, 0, 2.2), 3.5), "cerebro": ((0.0, 0, 2.6), 3.1), "articulacion": ((-0.2, 0, 1.5), 2.9),
                  "todo": ((0.3, 0, 2.2), 3.4)}.get(foco, ((0.2, 0, 2.2), 3.3))
    pal_frio, pal_tibio = B.rgba("#7DD3FC"), B.rgba("#F08CA0")

    def u(t):
        # mandíbula: abre para beber / mastica en articulación
        if foco == "articulacion":
            ab = 0.22 * max(0.0, math.sin(t * 5.0)) * B.c01(t / 0.3)
        elif foco in ("frio", "todo"):
            ab = 0.2 * B.e_out(B.c01(t / 0.35)) * (1 - B.e_io(B.c01((t - frio_t - 0.2) / 0.4)))
        else:
            ab = 0.03 * math.sin(t * 2)
        bis.rotation_euler = (0, ab, 0)
        ck = 0.11 * (1.0 + (0.35 * abs(math.sin(t * 5)) if foco == "articulacion" else 0.0))
        condilo.scale = (ck, ck, ck)
        # paladar: congelado (azul brillante) -> se calienta con la lengua
        k_frio = B.e_out(B.c01((t - frio_t) / 0.3)) if frozen else 0.0
        if foco == "lengua":
            k_frio *= 1 - B.e_io(B.c01((t - tm) / 0.8))
        col_in.default_value = tuple(a + (b - a) * k_frio for a, b in zip(pal_tibio, pal_frio))
        emi_in.default_value = 2.2 * k_frio * (0.85 + 0.15 * math.sin(t * 12))
        # lengua: sube y presiona el paladar; brilla cálida al tocar
        k_up = B.e_io(B.c01((t - (tm - 0.45)) / 0.45)) if foco == "lengua" else 0.0
        for i, el in enumerate(els):
            el.co = reposo[i].lerp(arriba[i], k_up) + Vector((0, 0, 0.01 * math.sin(t * 6 + i))) - TMJ
        lengua_emi.default_value = 1.4 * B.c01((t - tm) / 0.3) * (0.8 + 0.2 * math.sin(t * 9)) if foco == "lengua" else 0.0
        # arterias: el frío las cierra; luego se hinchan y laten
        latido = 0.5 + 0.5 * math.sin(t * 2 * math.pi * 1.6) ** 8
        for cu, _p, r0 in arterias:
            if foco == "vasos":
                fac = 0.45 if t < tm else 1.0 + 0.85 * B.e_back(B.c01((t - tm) / 0.25)) + 0.35 * latido
            elif foco in ("nervio", "cerebro", "todo"):
                fac = 1.25 + 0.4 * latido
            elif foco == "lengua":
                fac = B.lerp(1.5, 1.0, B.c01((t - tm) / 0.8)) + 0.15 * latido
            else:
                fac = 1.0 + 0.15 * latido
            cu.bevel_depth = r0 * fac
        if ice is not None:
            q = B.e_out(B.c01((t - (frio_t - 0.9)) / 0.5))
            ice.location = Vector((2.2, -0.2, 1.5)).lerp(Vector((1.45, -0.2, 1.48)), q)
            sc = 1.0 - B.e_io(B.c01((t - frio_t) / 0.6))
            ice.scale = (sc, sc, sc)
        kl = B.e_back(B.c01((t - (tm - 0.1)) / 0.3), 2.0)
        lab.location = Vector((tgt[0] - 0.1, -1.3, tgt[2] + ancho * 0.36)) + Vector((0, 0, 0.03 * math.sin(t * 3)))
        lab.scale = (kl, kl, kl)
    S.up(u)
    if foco == "cerebro":  # escaneo del cerebro: anillo que lo recorre
        _chispas(S, B, Vector((0, -0.9, 2.8)), tm, 20, 1.2, "#C4B5FD")
        B.flash_light(S, Vector((0, -1.6, 2.8)), tm, 1600, "#A78BFA")
    dist = S.fit(ancho, ancho * 1.3)
    S.cam_fn = lambda t: (tgt, dist * B.lerp(1.15, 0.92, B.e_io(t / D)), B.lerp(-24, 8, B.e_io(t / D)),
                          B.lerp(10, 4, B.e_io(t / D)), 38)
    # partículas: frío desde que el hielo toca el paladar; en "lengua" el frío da paso al calor
    if foco == "lengua":
        B.particulas(S, "frio", 0.0, tm + 0.2, 45)
        B.particulas(S, "calor", tm - 0.1, None, 60)
    elif frozen:
        B.particulas(S, "frio", max(0.0, frio_t - 0.15), None, 70 if foco in ("frio", "todo") else 40)
