"""Actores humanos 3D con esqueleto completo, cabeza humana estilizada suave (estilo Pixar /
Zack D Films, sin tornillos de maniquí), vestuario modular, rostro 3D articulado (ojos con
pupilas que miran al interlocutor, parpadeo, cejas expresivas, boca con lip-sync, dientes y
gota de sudor), caminata real e interacción entre personajes.

Se ejecuta DENTRO de Blender (importado por blender_shots.py / sets3d.py).
Esqueleto y clips de animación base: Kay Lousberg / KayKit Rig_Medium (CC0 1.0),
almacenados localmente en assets/modelos/humanos/.
"""
from __future__ import annotations

import math
import os

import bpy
from mathutils import Quaternion, Vector

AQUI = os.path.dirname(os.path.abspath(__file__))
HUMANOS_DIR = os.path.normpath(os.path.join(AQUI, "..", "..", "..", "assets", "modelos", "humanos"))

# Geometría de nuestra cabeza humana estilizada (en coordenadas de reposo del rig, z cuello=1.22, centro=1.52):
# Radio X=0.25, Y=0.27, Z=0.30 -> frente del rostro en Y ≈ -0.27, tope cráneo en Z ≈ 1.82
HZ = 1.53
RX, RY, RZ = 0.255, 0.275, 0.305

PRESETS = {
    "leo": {
        "piel": "#E8B48A", "pelo": "#231815", "peinado": "spiky",
        "camisa": "#2563EB", "detalle": "#FACC15", "ropa": "hoodie",
        "pantalon": "#1E293B", "zapatos": "#F8FAFC", "iris": "#2563EB",
    },
    "maya": {
        "piel": "#F3C6A5", "pelo": "#5B341E", "peinado": "ponytail",
        "camisa": "#F8FAFC", "detalle": "#0D9488", "ropa": "bata_lab",
        "pantalon": "#1E293B", "zapatos": "#334155", "iris": "#059669",
        "gafas": True,
    },
    "chef": {
        "piel": "#DDA47B", "pelo": "#2A1E1A", "peinado": "gorro_chef",
        "camisa": "#DC2626", "detalle": "#FEF3C7", "ropa": "delantal",
        "pantalon": "#1F2937", "zapatos": "#111827", "iris": "#78350F",
    },
    "sam": {
        "piel": "#9E6340", "pelo": "#181311", "peinado": "curly",
        "camisa": "#F97316", "detalle": "#FFF7ED", "ropa": "camiseta",
        "pantalon": "#3F4E3A", "zapatos": "#F1F5F9", "iris": "#3B1806",
    },
    "prof": {
        "piel": "#F0C4A6", "pelo": "#64748B", "peinado": "raya",
        "camisa": "#7F1D1D", "detalle": "#D97706", "ropa": "traje",
        "pantalon": "#1E293B", "zapatos": "#271811", "iris": "#334155",
        "barba": True, "gafas": True,
    },
    "kid": {
        "piel": "#F4C29F", "pelo": "#6B3E26", "peinado": "gorra",
        "camisa": "#FACC15", "detalle": "#EF4444", "ropa": "camiseta",
        "pantalon": "#2563EB", "zapatos": "#EF4444", "iris": "#1D4ED8",
        "escala": 0.80,
    },
}

CLIPS = {
    "idle": ["Idle_A", "Idle_B"],
    "escucha": ["Idle_B", "Idle_A"],
    "camina": ["Walking_A", "Walking_B"],
    "corre": ["Running_A", "Running_B"],
    "habla": ["Interact", "Waving", "Idle_B"],
    "explica": ["Interact", "Use_Item"],
    "saluda": ["Waving"],
    "celebra": ["Cheering"],
    "salta": ["Jump_Full_Short", "Jump_Full_Long"],
    "usa": ["Use_Item", "Interact"],
    "señala": ["Interact", "Throw"],
    "recoge": ["PickUp"],
    "lanza": ["Throw"],
    "sostiene": ["Holding_B", "Holding_A", "Idle_A"],
    "corta": ["Chopping", "Chop"],
    "mezcla": ["Stirring", "Working_B"],
    "cocina": ["Stirring", "Working_B"],
    "trabaja": ["Working_A", "Working_C"],
    "retrocede": ["Hit_B", "Hit_A"],
    "impacto": ["Hit_A", "Hit_B"],
    "desmaya": ["Death_A"],
    "sentado": ["Sit_Chair_Idle"],
    "busca": ["Rummage", "Working_C"],
    # gestos con la mano en la cara (IK sobre el clip): ilustran lo que se dice
    "dolor": ["Idle_B"],
    "bebe": ["Holding_B", "Idle_A"],
    "piensa": ["Idle_A"],
    "tiembla": ["Idle_B"],
    "sienta": ["Sit_Floor_Idle"],
}
# gesto -> (manos, objetivo en coords del rostro): la muñeca va ahí con IK de 2 huesos
GESTOS = {
    "dolor": (("r", "l"), {"r": (-0.07, -0.43, 0.13), "l": (0.07, -0.43, 0.13)}),  # ambas manos a la frente
    "bebe": (("r",), {"r": (-0.02, -0.45, -0.05)}),                                 # vaso a la boca
    "piensa": (("r",), {"r": (-0.02, -0.40, -0.17)}),                               # mano en la barbilla
}

# (eye_sx, eye_sz, lid_drop, brow_z, brow_rot_L, brow_rot_R, mouth_sx, mouth_sz, mouth_x, mouth_rot, pupil_s, sudor)
EXPRESIONES = {
    "neutral":   (1.00, 1.00,  0.00,  0.000,  0.00,  0.00, 1.00, 0.34, 0.00, 0.00, 1.00, False),
    "explica":   (1.05, 1.08, -0.05,  0.016,  0.06, -0.06, 1.06, 0.50, 0.00, 0.00, 1.00, False),
    "feliz":     (1.06, 0.90,  0.10,  0.022,  0.10, -0.10, 1.38, 0.90, 0.00, 0.00, 1.06, False),
    "rie":       (1.08, 0.78,  0.20,  0.028,  0.14, -0.14, 1.48, 1.30, 0.00, 0.00, 1.08, False),
    "sorpresa":  (1.24, 1.30, -0.28,  0.044,  0.16, -0.16, 0.74, 1.65, 0.00, 0.00, 0.72, False),
    "shock":     (1.32, 1.38, -0.35,  0.054,  0.22, -0.22, 0.84, 1.95, 0.00, 0.00, 0.62, True),
    "panico":    (1.28, 1.35, -0.32,  0.048,  0.32, -0.32, 1.18, 1.72, 0.00, 0.00, 0.66, True),
    "duda":      (1.02, 0.92,  0.12,  0.012, -0.26,  0.22, 0.92, 0.32, 0.025, 0.14, 0.95, False),
    "esceptico": (1.00, 0.84,  0.22,  0.008, -0.30,  0.25, 0.88, 0.28, 0.030, 0.16, 0.95, False),
    "enojo":     (1.04, 0.82,  0.28, -0.018, -0.38,  0.38, 1.06, 0.44, 0.00, 0.00, 0.86, False),
    "orgulloso": (1.04, 0.86,  0.18,  0.020, -0.12,  0.18, 1.30, 0.64, 0.02, 0.10, 1.04, False),
    "dolor":     (1.00, 0.62,  0.48, -0.010,  0.34, -0.34, 1.30, 0.60, 0.00, 0.00, 0.88, True),
    "lengua":    (1.10, 1.00, -0.05,  0.030,  0.12, -0.12, 1.05, 1.25, 0.00, 0.00, 1.00, False),
    "frio":      (1.08, 0.80,  0.25,  0.010,  0.25, -0.25, 1.20, 0.40, 0.00, 0.00, 0.90, False),
}

_ACTIONS_LOADED = False


def clear_cache():
    global _ACTIONS_LOADED
    _ACTIONS_LOADED = False


def _ensure_actions():
    global _ACTIONS_LOADED
    if _ACTIONS_LOADED and len(bpy.data.actions) > 15:
        return
    for fn in ("Rig_Medium_General.glb", "Rig_Medium_MovementBasic.glb",
               "Rig_Medium_Simulation.glb", "Rig_Medium_Tools.glb", "Rig_Medium_Special.glb"):
        p = os.path.join(HUMANOS_DIR, fn)
        if not os.path.exists(p):
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=p)
        for o in [o for o in bpy.data.objects if o not in before]:
            bpy.data.objects.remove(o, do_unlink=True)
    for a in bpy.data.actions:
        a.use_fake_user = True
    _ACTIONS_LOADED = True


def _find_clip(key: str):
    prefs = CLIPS.get(key, [key, "Idle_A"])
    for p in prefs:
        for a in bpy.data.actions:
            if a.name.lower() == p.lower() or a.name.lower().startswith(p.lower()):
                return a
    for a in bpy.data.actions:
        if "idle" in a.name.lower():
            return a
    return None


def _skin_mat(B, color, sss=0.25, rough=0.42):
    m = B.pmat(color, rough=rough)
    b = m.node_tree.nodes.get("Principled BSDF")
    if b and "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = sss
    return m


def _darken(hex_c: str, factor: float = 0.84) -> str:
    h = hex_c.lstrip("#")
    r, g, b = (max(0, min(255, int(int(h[i:i + 2], 16) * factor))) for i in (0, 2, 4))
    return f"#{r:02X}{g:02X}{b:02X}"


def _split_limb_materials(mesh_obj, slot0_mat, slot1_mat, pred_fn):
    me = mesh_obj.data
    me.materials.clear()
    me.materials.append(slot0_mat)
    me.materials.append(slot1_mat)
    for poly in me.polygons:
        c = mesh_obj.matrix_world @ poly.center
        poly.material_index = 1 if pred_fn(c) else 0


def _bone_anchor(arm, bone_name: str, name: str):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent = arm
    e.parent_type = "BONE"
    e.parent_bone = bone_name
    bpy.context.view_layer.update()
    e.matrix_parent_inverse = e.matrix_world.inverted()
    bpy.context.view_layer.update()
    return e


def _sphere_part(B, parent, name, mat, loc, scale, sub=3):
    ob = B.ball(name, mat, 1.0, loc, sub=sub)
    ob.parent = parent
    ob.scale = scale
    return ob


def _box_part(B, parent, name, mat, loc, size, rot=(0, 0, 0), bevel=0.02):
    ob = B.box(name, size, loc, mat, bevel=bevel)
    ob.parent = parent
    ob.rotation_euler = rot
    return ob


def _build_smooth_human_head(B, head_anchor, cfg, tag):
    """Cabeza humana orgánica suave (estilo Pixar/caricatura 3D moderna) con cuello y orejas, sin tornillos."""
    piel = _skin_mat(B, cfg["piel"], sss=0.28, rough=0.40)
    piel_sombra = _skin_mat(B, _darken(cfg["piel"], 0.90), sss=0.24, rough=0.44)
    # Cuello suave
    neck = B.mesh_obj(f"{tag}_neck", B.cone_mesh(f"{tag}_nk", 0.11, 0.10, 0.22, 24), piel, (0, 0.02, 1.18))
    neck.parent = head_anchor
    # Cráneo orgánico de una sola pieza suave (subdivisión 4 = cero costuras en mejillas)
    _sphere_part(B, head_anchor, f"{tag}_head_main", piel, (0, -0.01, HZ - 0.015), (RX, RY, RZ * 1.03), sub=4)
    # Orejas redondeadas con hueco interior suave
    for s in (-1, 1):
        _sphere_part(B, head_anchor, f"{tag}_ear_{s}", piel, (s * (RX + 0.015), 0.02, HZ - 0.02), (0.045, 0.032, 0.068), sub=2)
        _sphere_part(B, head_anchor, f"{tag}_ear_in_{s}", piel_sombra, (s * (RX + 0.028), 0.005, HZ - 0.02), (0.026, 0.018, 0.042), sub=2)


def _build_hair_and_accessories(B, head_anchor, cfg, tag):
    pelo_mat = B.pmat(cfg["pelo"], rough=0.52)
    estilo = cfg.get("peinado", "spiky")

    if estilo == "spiky":
        _sphere_part(B, head_anchor, f"{tag}_hair_base", pelo_mat, (0, 0.03, HZ + 0.15), (RX * 1.06, RY * 1.05, 0.20), sub=3)
        _sphere_part(B, head_anchor, f"{tag}_hair_back", pelo_mat, (0, 0.13, HZ + 0.01), (RX * 1.02, 0.18, 0.22), sub=3)
        for i, (x, y, z, rx, rz, s) in enumerate([
            (-0.11, -0.24, HZ + 0.25, 0.45,  0.25, (0.085, 0.14, 0.08)),
            (0.0,   -0.27, HZ + 0.28, 0.50,  0.00, (0.095, 0.16, 0.09)),
            (0.11,  -0.24, HZ + 0.24, 0.45, -0.25, (0.085, 0.14, 0.08)),
            (-0.19, -0.17, HZ + 0.20, 0.30,  0.40, (0.075, 0.11, 0.075)),
            (0.19,  -0.17, HZ + 0.20, 0.30, -0.40, (0.075, 0.11, 0.075)),
        ]):
            sp = _sphere_part(B, head_anchor, f"{tag}_spike_{i}", pelo_mat, (x, y, z), s, sub=2)
            sp.rotation_euler = (rx, 0, rz)

    elif estilo == "ponytail":
        _sphere_part(B, head_anchor, f"{tag}_hair_top", pelo_mat, (0, 0.02, HZ + 0.16), (RX * 1.07, RY * 1.06, 0.19), sub=3)
        _sphere_part(B, head_anchor, f"{tag}_hair_bangL", pelo_mat, (0.13, -0.24, HZ + 0.17), (0.13, 0.08, 0.08), sub=2)
        _sphere_part(B, head_anchor, f"{tag}_hair_bangR", pelo_mat, (-0.11, -0.25, HZ + 0.18), (0.14, 0.08, 0.075), sub=2)
        _sphere_part(B, head_anchor, f"{tag}_hair_back", pelo_mat, (0, 0.14, HZ + 0.01), (RX * 1.02, 0.18, 0.22), sub=3)
        _sphere_part(B, head_anchor, f"{tag}_tie", B.pmat(cfg["detalle"], 0.35), (0, 0.29, HZ + 0.08), (0.06, 0.05, 0.06), sub=2)
        pt = _sphere_part(B, head_anchor, f"{tag}_pony", pelo_mat, (0, 0.39, HZ - 0.06), (0.10, 0.12, 0.22), sub=2)
        pt.rotation_euler = (0.36, 0, 0)

    elif estilo == "curly":
        _sphere_part(B, head_anchor, f"{tag}_hair_core", pelo_mat, (0, 0.03, HZ + 0.16), (RX * 1.08, RY * 1.06, 0.20), sub=3)
        for i, (x, y, z, r) in enumerate([
            (-0.17, -0.20, HZ + 0.21, 0.105), (-0.06, -0.26, HZ + 0.24, 0.11), (0.07, -0.26, HZ + 0.24, 0.11),
            (0.17, -0.20, HZ + 0.21, 0.105), (-0.23, -0.03, HZ + 0.16, 0.11), (0.23, -0.03, HZ + 0.16, 0.11),
            (0.0, -0.08, HZ + 0.31, 0.125), (-0.14, 0.14, HZ + 0.22, 0.12), (0.14, 0.14, HZ + 0.22, 0.12),
            (0.0, 0.21, HZ + 0.06, 0.14),
        ]):
            _sphere_part(B, head_anchor, f"{tag}_curl_{i}", pelo_mat, (x, y, z), (r, r, r), sub=2)

    elif estilo == "gorro_chef":
        _sphere_part(B, head_anchor, f"{tag}_hair_side", pelo_mat, (0, 0.09, HZ + 0.08), (RX * 1.03, RY * 0.92, 0.15), sub=2)
        blanco = B.pmat("#FFFFFF", rough=0.42)
        band = B.mesh_obj(f"{tag}_chef_band", B.cone_mesh(f"{tag}_cb", RX * 1.05, RX * 1.08, 0.16, 36), blanco, (0, -0.01, HZ + 0.16))
        band.parent = head_anchor
        _sphere_part(B, head_anchor, f"{tag}_chef_top", blanco, (0, -0.02, HZ + 0.42), (0.33, 0.33, 0.19), sub=3)

    elif estilo == "gorra":
        _sphere_part(B, head_anchor, f"{tag}_hair_cap", pelo_mat, (0, 0.08, HZ + 0.08), (RX * 1.03, RY * 0.94, 0.15), sub=2)
        cap_mat = B.pmat(cfg["detalle"], rough=0.45)
        _sphere_part(B, head_anchor, f"{tag}_cap_dome", cap_mat, (0, 0.0, HZ + 0.16), (RX * 1.08, RY * 1.06, 0.18), sub=3)
        _box_part(B, head_anchor, f"{tag}_cap_visor", cap_mat, (0, -0.32, HZ + 0.15), (0.32, 0.20, 0.03), rot=(0.12, 0, 0), bevel=0.012)

    else:  # "raya" / profesor
        _sphere_part(B, head_anchor, f"{tag}_hair_cl", pelo_mat, (0, 0.03, HZ + 0.16), (RX * 1.06, RY * 1.05, 0.18), sub=3)
        _sphere_part(B, head_anchor, f"{tag}_hair_cl_b", pelo_mat, (0, 0.14, HZ + 0.01), (RX * 1.02, 0.18, 0.21), sub=3)
        _sphere_part(B, head_anchor, f"{tag}_hair_part", pelo_mat, (-0.08, -0.24, HZ + 0.21), (0.16, 0.09, 0.07), sub=2)

    if cfg.get("barba"):
        _sphere_part(B, head_anchor, f"{tag}_beard", pelo_mat, (0, -0.19, HZ - 0.17), (0.21, 0.14, 0.13), sub=2)
        _box_part(B, head_anchor, f"{tag}_mustache", pelo_mat, (0, -0.275, HZ - 0.045), (0.14, 0.035, 0.028), bevel=0.01)

    if cfg.get("gafas"):
        frame_mat = B.pmat("#111827", rough=0.22, metal=0.4)
        for s in (-1, 1):
            x0 = s * 0.098
            _box_part(B, head_anchor, f"{tag}_gl_t_{s}", frame_mat, (x0, -0.292, HZ + 0.092), (0.115, 0.018, 0.015), bevel=0.004)
            _box_part(B, head_anchor, f"{tag}_gl_b_{s}", frame_mat, (x0, -0.292, HZ - 0.012), (0.115, 0.018, 0.015), bevel=0.004)
            _box_part(B, head_anchor, f"{tag}_gl_i_{s}", frame_mat, (x0 - s * 0.054, -0.292, HZ + 0.040), (0.015, 0.018, 0.11), bevel=0.004)
            _box_part(B, head_anchor, f"{tag}_gl_o_{s}", frame_mat, (x0 + s * 0.054, -0.292, HZ + 0.040), (0.015, 0.018, 0.11), bevel=0.004)
        _box_part(B, head_anchor, f"{tag}_gl_bridge", frame_mat, (0, -0.292, HZ + 0.052), (0.09, 0.018, 0.015), bevel=0.004)


def _build_outfit_details(B, chest_anchor, cfg, tag):
    ropa = cfg.get("ropa", "camiseta")
    det_mat = B.pmat(cfg["detalle"], rough=0.45)
    cam_mat = B.pmat(cfg["camisa"], rough=0.5)

    if ropa == "bata_lab":
        _box_part(B, chest_anchor, f"{tag}_shirt_in", det_mat, (0, -0.268, 0.96), (0.24, 0.04, 0.48), bevel=0.01)
        for s in (-1, 1):
            _box_part(B, chest_anchor, f"{tag}_lapel_{s}", cam_mat, (s * 0.15, -0.28, 1.02), (0.10, 0.04, 0.38),
                      rot=(0, s * 0.22, 0), bevel=0.01)
        _box_part(B, chest_anchor, f"{tag}_pocket", B.pmat("#E2E8F0", 0.5), (-0.18, -0.282, 0.94), (0.12, 0.03, 0.13), bevel=0.008)
        _box_part(B, chest_anchor, f"{tag}_pen", B.pmat("#2563EB", 0.2), (-0.18, -0.295, 1.02), (0.022, 0.022, 0.08), bevel=0.004)
    elif ropa == "delantal":
        _box_part(B, chest_anchor, f"{tag}_apron_top", det_mat, (0, -0.278, 0.84), (0.48, 0.04, 0.62), bevel=0.015)
        _box_part(B, chest_anchor, f"{tag}_apron_pkt", B.pmat(_darken(cfg["detalle"], 0.9), 0.5),
                  (0, -0.295, 0.72), (0.28, 0.03, 0.18), bevel=0.01)
    elif ropa == "hoodie":
        _box_part(B, chest_anchor, f"{tag}_zip", det_mat, (0, -0.278, 0.86), (0.045, 0.03, 0.62), bevel=0.008)
        _sphere_part(B, chest_anchor, f"{tag}_hood_back", cam_mat, (0, 0.22, 1.16), (0.25, 0.15, 0.12), sub=2)
    elif ropa == "traje":
        _box_part(B, chest_anchor, f"{tag}_shirt_v", B.pmat("#F8FAFC", 0.4), (0, -0.268, 1.04), (0.20, 0.035, 0.30), bevel=0.01)
        _box_part(B, chest_anchor, f"{tag}_tie", det_mat, (0, -0.284, 0.96), (0.075, 0.03, 0.34), bevel=0.008)


def _build_face_rig(S, B, head_anchor, cfg, tag):
    """Ojos 3D expresivos, iris, pupila con brillo, párpados, nariz, cejas, boca con dientes y gota de sudor."""
    piel_oscura = _skin_mat(B, _darken(cfg["piel"], 0.86), sss=0.22, rough=0.42)
    piel_parpado = _skin_mat(B, _darken(cfg["piel"], 0.92), sss=0.22, rough=0.42)
    blanco_ojo = B.pmat("#FFFFFF", rough=0.10)
    iris_mat = B.pmat(cfg.get("iris", "#2563EB"), rough=0.14)
    pupila_mat = B.pmat("#090D16", rough=0.06)
    brillo_mat = B.pmat("#FFFFFF", rough=0.04, emit=1.8)
    ceja_mat = B.pmat(_darken(cfg["pelo"], 0.85), rough=0.48)
    boca_int = B.pmat("#4A101D", rough=0.55)
    dientes_mat = B.pmat("#FFFFFF", rough=0.18)
    lengua_mat = B.pmat("#F43F5E", rough=0.38)
    sudor_mat = B.pmat("#38BDF8", rough=0.08, emit=0.8, alpha=0.88)

    # Nariz redondeada 3D
    _sphere_part(B, head_anchor, f"{tag}_nose", piel_oscura, (0.0, -0.282, HZ - 0.015), (0.034, 0.032, 0.028), sub=2)

    eyes, pupils, lids, brows = [], [], [], []
    for s in (-1, 1):
        ex = s * 0.096
        ey = -0.258
        ez = HZ + 0.042
        eye_root = B.empty(f"{tag}_eyeR_{s}", (ex, ey, ez))
        eye_root.parent = head_anchor
        S.anim(eye_root, "scale")

        _sphere_part(B, eye_root, f"{tag}_sclera_{s}", blanco_ojo, (0, 0, 0), (0.048, 0.026, 0.054), sub=3)
        pup_root = B.empty(f"{tag}_pupR_{s}", (0, -0.021, 0))
        pup_root.parent = eye_root
        S.anim(pup_root, "location", "scale")
        _sphere_part(B, pup_root, f"{tag}_iris_{s}", iris_mat, (0, 0, 0), (0.029, 0.008, 0.032), sub=2)
        _sphere_part(B, pup_root, f"{tag}_pupil_{s}", pupila_mat, (0, -0.004, 0), (0.017, 0.007, 0.019), sub=2)
        _sphere_part(B, pup_root, f"{tag}_shine_{s}", brillo_mat, (0.009, -0.008, 0.010), (0.0075, 0.004, 0.0075), sub=1)

        lid = _sphere_part(B, eye_root, f"{tag}_lid_{s}", piel_parpado, (0, -0.003, 0.056), (0.051, 0.030, 0.025), sub=2)
        S.anim(lid, "location", "scale")

        brow = _box_part(B, head_anchor, f"{tag}_brow_{s}", ceja_mat, (ex, -0.272, HZ + 0.128), (0.092, 0.024, 0.022), bevel=0.01)
        S.anim(brow, "location", "rotation_euler")

        eyes.append(eye_root)
        pupils.append(pup_root)
        lids.append(lid)
        brows.append((s, brow))

    mouth_root = B.empty(f"{tag}_mouthR", (0.0, -0.260, HZ - 0.105))
    mouth_root.parent = head_anchor
    S.anim(mouth_root, "location", "rotation_euler", "scale")
    _sphere_part(B, mouth_root, f"{tag}_mouth_cav", boca_int, (0, 0, 0), (0.072, 0.022, 0.044), sub=3)
    _box_part(B, mouth_root, f"{tag}_teeth", dientes_mat, (0, -0.012, 0.022), (0.085, 0.014, 0.016), bevel=0.004)
    tongue = _sphere_part(B, mouth_root, f"{tag}_tongue", lengua_mat, (0, -0.008, -0.020), (0.044, 0.012, 0.018), sub=2)
    S.anim(tongue, "location", "scale")

    sweat = _sphere_part(B, head_anchor, f"{tag}_sweat", sudor_mat, (0.21, -0.21, HZ + 0.16), (0.022, 0.019, 0.036), sub=2)
    S.anim(sweat, "location", "scale")

    return {"eyes": eyes, "pupils": pupils, "lids": lids, "brows": brows, "mouth": mouth_root, "sweat": sweat,
            "tongue": tongue}


def _lerp_tuple(a, b, k):
    return tuple((vb if k > 0.5 else va) if isinstance(va, bool) else (va + (vb - va) * k) for va, vb in zip(a, b))


def spawn_actor(S, B, spec: dict, idx: int, all_specs: list[dict], word_spans: list[tuple[float, float]] | None = None):
    _ensure_actions()
    pid = str(spec.get("id", "leo")).lower()
    base_cfg = dict(PRESETS.get(pid, PRESETS["leo"]))
    for k in ("piel", "pelo", "peinado", "camisa", "detalle", "ropa", "pantalon", "zapatos", "iris", "gafas", "barba", "escala"):
        if k in spec:
            base_cfg[k] = spec[k]

    glb_path = os.path.join(HUMANOS_DIR, "Mannequin_Medium.glb")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    added = [o for o in bpy.data.objects if o not in before]
    arm = next((o for o in added if o.type == "ARMATURE"), None)
    for o in list(added):
        if o.name.startswith("Icosphere") and o.type == "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
            added.remove(o)
    if arm is None:
        return None

    tag = f"act{idx}_{pid}"
    arm.name = f"{tag}_arm"
    meshes = {o.name.split(".")[0]: o for o in added if o.type == "MESH"}

    piel_m = _skin_mat(B, base_cfg["piel"])
    cam_m = B.pmat(base_cfg["camisa"], rough=0.50)
    pant_m = B.pmat(base_cfg["pantalon"], rough=0.58)
    zap_m = B.pmat(base_cfg["zapatos"], rough=0.38)

    # Ocultar el casco mecánico original con tornillos: usamos nuestra cabeza humana orgánica suave
    if "Mannequin_Medium_Head" in meshes:
        bpy.data.objects.remove(meshes["Mannequin_Medium_Head"], do_unlink=True)
    if "Mannequin_Medium_Body" in meshes:
        b_ob = meshes["Mannequin_Medium_Body"]
        b_ob.data.materials.clear()
        b_ob.data.materials.append(cam_m)
    for aname in ("Mannequin_Medium_ArmLeft", "Mannequin_Medium_ArmRight"):
        if aname in meshes:
            _split_limb_materials(meshes[aname], cam_m, piel_m, lambda c: abs(c.x) > 0.68)
    for lname in ("Mannequin_Medium_LegLeft", "Mannequin_Medium_LegRight"):
        if lname in meshes:
            _split_limb_materials(meshes[lname], pant_m, zap_m, lambda c: c.z < 0.14)

    bpy.context.view_layer.update()
    head_anchor = _bone_anchor(arm, "head", f"{tag}_headA")
    chest_anchor = _bone_anchor(arm, "chest", f"{tag}_chestA")
    hand_r_anchor = _bone_anchor(arm, "hand.r", f"{tag}_handRA")
    hand_l_anchor = _bone_anchor(arm, "hand.l", f"{tag}_handLA")

    _build_smooth_human_head(B, head_anchor, base_cfg, tag)
    _build_hair_and_accessories(B, head_anchor, base_cfg, tag)
    _build_outfit_details(B, chest_anchor, base_cfg, tag)
    face = _build_face_rig(S, B, head_anchor, base_cfg, tag)

    acc0, acc1 = spec.get("accion", ""), spec.get("accion_en")
    gesto = acc1 if acc1 in GESTOS else (acc0 if acc0 in GESTOS else None)
    gesto_t0 = (S.tm - 0.15) if gesto and gesto == acc1 else 0.1
    iks = []
    if gesto:
        manos, objetivos = GESTOS[gesto]
        for lado in manos:
            bn = f"lowerarm.{lado}"
            if bn not in arm.pose.bones:
                continue
            tg = B.empty(f"{tag}_ik_{lado}", (objetivos[lado][0], objetivos[lado][1], HZ + objetivos[lado][2]))
            tg.parent = head_anchor
            con = arm.pose.bones[bn].constraints.new("IK")
            con.target, con.chain_count, con.influence = tg, 2, 0.0
            S.anim(con, "influence")
            iks.append(con)
    mano_prop = spec.get("objeto_mano")
    if mano_prop:
        use_left = spec.get("mano") == "izquierda"
        h_anc = hand_l_anchor if use_left else hand_r_anchor
        sx = 0.86 if use_left else -0.86
        prop_tam = float(spec.get("tam_objeto", 0.22 if gesto == "bebe" else 0.36))  # junto a la boca no tapa la cara
        prop_ob = S.modelo(mano_prop, prop_tam, (sx, -0.08, 1.06))
        prop_ob.parent = h_anc

    # Con nuestra cabeza proporcionada (tope Z ≈ 1.85 m en reposo), scale_k = alto / 1.85
    alto_deseado = float(spec.get("alto", 1.72)) * float(base_cfg.get("escala", 1.0))
    scale_k = alto_deseado / 1.85
    root = B.empty(f"{tag}_root", (0, 0, 0))
    arm.parent = root
    arm.scale = (scale_k, scale_k, scale_k)
    S.anim(root, "location", "rotation_euler")

    x1 = float(spec.get("x", -0.62 if idx == 0 else 0.62))
    y1 = float(spec.get("y", 0.18))
    z1 = float(spec.get("z", 0.0))
    de = spec.get("de")
    walking = de is not None and (math.hypot(float(de[0]) - x1, float(de[1]) - y1) > 0.08)
    x0, y0 = (float(de[0]), float(de[1])) if walking else (x1, y1)
    walk_t0 = float(spec.get("camina_t0", 0.0))
    walk_dur = float(spec.get("camina_dur", min(S.D * 0.65, max(0.55, math.hypot(x1 - x0, y1 - y0) / 1.85)))) if walking else 0.0
    walk_t1 = walk_t0 + walk_dur

    other_pos = None
    if len(all_specs) > 1:
        oi = 1 - idx if idx < 2 else 0
        osp = all_specs[oi]
        other_pos = (float(osp.get("x", 0.62 if oi == 1 else -0.62)), float(osp.get("y", 0.18)))

    def _yaw_towards(px, py, tx, ty):
        # En Blender, rotar +Z por `yaw` lleva el vector frontal (0, -1) a (sin(yaw), -cos(yaw)).
        return math.atan2(tx - px, -(ty - py))

    mirar = spec.get("mirar", "interlocutor" if other_pos else "camara")
    if isinstance(mirar, (list, tuple)) and len(mirar) >= 2:
        idle_yaw = _yaw_towards(x1, y1, float(mirar[0]), float(mirar[1]))
    elif mirar == "interlocutor" and other_pos:
        # Ángulo cinematográfico 3/4 (~26°): se miran entre sí sin darle el perfil cerrado al espectador
        raw_yaw = _yaw_towards(x1, y1, other_pos[0], other_pos[1])
        idle_yaw = max(-0.46, min(0.46, raw_yaw * 0.32))
    elif mirar == "mesa":
        idle_yaw = max(-0.32, min(0.32, _yaw_towards(x1, y1, 0.0, -0.45) * 0.35))
    elif isinstance(mirar, (int, float)):
        idle_yaw = math.radians(float(mirar))
    else:
        idle_yaw = 0.0

    walk_yaw = _yaw_towards(x0, y0, x1, y1) if walking else idle_yaw

    def pos_at(t: float) -> tuple[float, float, float, float]:
        if not walking or t <= walk_t0:
            return x0, y0, z1, (walk_yaw if walking else idle_yaw)
        if t < walk_t1:
            k = B.e_io(B.c01((t - walk_t0) / max(0.05, walk_dur)))
            px = B.lerp(x0, x1, k)
            py = B.lerp(y0, y1, k)
            turn_k = B.e_io(B.c01((t - (walk_t1 - 0.25)) / 0.30))
            diff = (idle_yaw - walk_yaw + math.pi) % (2 * math.pi) - math.pi
            return px, py, z1, walk_yaw + diff * turn_k
        return x1, y1, z1, idle_yaw

    tm = S.tm
    acc_base = spec.get("accion", "habla" if spec.get("habla") else "idle")
    acc_tm = spec.get("accion_en")
    fps = S.fps
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    track = ad.nla_tracks.new()
    track.name = f"{tag}_nla"

    segs = []
    cur_t = 0.0
    if walking and walk_t1 > 0.05:
        segs.append((0.0, walk_t1, "corre" if spec.get("corre") else "camina"))
        cur_t = walk_t1
    if acc_tm and tm > cur_t + 0.15:
        segs.append((cur_t, tm, acc_base))
        segs.append((tm, S.D + 0.2, acc_tm))
    else:
        segs.append((cur_t, S.D + 0.2, acc_tm or acc_base))

    blend_f = max(1, int(0.14 * fps))
    for si, (st0, st1, akey) in enumerate(segs):
        clip = _find_clip(akey)
        if clip is None:
            continue
        f0 = max(1, int(round(st0 * fps)) + 1)
        f1 = max(f0 + 2, int(round(st1 * fps)) + 1)
        strip = track.strips.new(f"{akey}_{si}", f0, clip)
        if hasattr(strip, "action_slot") and getattr(clip, "slots", None):
            try:
                strip.action_slot = clip.slots[0]
            except Exception:  # noqa: BLE001
                pass
        alen = max(1.0, clip.frame_range[1] - clip.frame_range[0])
        if akey in ("retrocede", "impacto", "salta", "desmaya", "lanza", "recoge"):
            strip.repeat = 1.0
            strip.scale = max(0.75, min(1.45, (f1 - f0) / alen))
            strip.frame_end = f1
        else:
            strip.repeat = max(0.2, (f1 - f0) / alen)
            strip.frame_end = f1
        strip.blend_in = strip.blend_out = min(blend_f, max(1, (f1 - f0) // 3))
        strip.extrapolation = "HOLD_FORWARD" if si == len(segs) - 1 else "NOTHING"

    if "head" in arm.pose.bones:
        act_h = bpy.data.actions.new(f"{tag}_head_act")
        ad.action = act_h
        pb_h = arm.pose.bones["head"]
        habla = bool(spec.get("habla", False))
        for f in range(1, S.nf + 2, 2):
            t = (f - 1) / fps
            nod = (0.055 * math.sin(t * 9.5 + idx) if habla else 0.02 * math.sin(t * 2.4 + idx))
            tilt = 0.045 * math.sin(t * 3.1 + idx * 1.7)
            yaw_look = 0.0
            if other_pos and mirar == "interlocutor":
                px, py, _, _ = pos_at(t)
                yaw_look = 0.16 * (1 if other_pos[0] > px else -1)
            pb_h.rotation_quaternion = Quaternion((1, 0, 0), nod) @ Quaternion((0, 0, 1), tilt) @ Quaternion((0, 1, 0), yaw_look)
            pb_h.keyframe_insert("rotation_quaternion", frame=f, group="head_act")
        ad.action = None
        tr_h = ad.nla_tracks.new()
        tr_h.name = f"{tag}_head_tr"
        st_h = tr_h.strips.new("head_act", 1, act_h)
        if hasattr(st_h, "action_slot") and getattr(act_h, "slots", None):
            try:
                st_h.action_slot = act_h.slots[0]
            except Exception:  # noqa: BLE001
                pass
        st_h.blend_type = "COMBINE"
        st_h.extrapolation = "HOLD"

    exp0_name = spec.get("expresion", "explica" if spec.get("habla") else "neutral")
    exp1_name = spec.get("expresion_en", exp0_name)
    exp0 = EXPRESIONES.get(exp0_name, EXPRESIONES["neutral"])
    exp1 = EXPRESIONES.get(exp1_name, exp0)
    habla = bool(spec.get("habla", False))
    habla_t0 = float(spec.get("habla_t0", 0.0))
    habla_t1 = float(spec.get("habla_t1", S.D))
    blink_offset = 0.7 + idx * 1.15
    spans = word_spans or []

    def _is_speaking_word(t: float) -> float:
        if not habla or not (habla_t0 <= t <= habla_t1):
            return 0.0
        if spans:
            for ws0, ws1 in spans:
                if ws0 - 0.03 <= t <= ws1 + 0.02:
                    mid = (ws0 + ws1) * 0.5
                    half = max(0.04, (ws1 - ws0) * 0.5 + 0.02)
                    env = max(0.0, 1.0 - ((t - mid) / half) ** 2)
                    return env * (0.65 + 0.35 * abs(math.sin(t * 22.0 + idx)))
            return 0.06
        return 0.5 + 0.5 * math.sin(t * 17.5 + idx) * math.cos(t * 7.3)

    def update_actor(t: float):
        px, py, pz, yaw = pos_at(t)
        hop_z = 0.0
        if (acc_tm in ("salta", "retrocede") or exp1_name in ("shock", "panico")) and tm <= t <= tm + 0.42:
            hop_z = 0.16 * math.sin(math.pi * (t - tm) / 0.42)
        if "tiembla" in (acc_base, acc_tm) and t >= (tm if acc_tm == "tiembla" else 0.0):
            px += 0.012 * math.sin(t * 61 + idx)
            py += 0.008 * math.sin(t * 47)
        for con in iks:
            con.influence = B.e_io(B.c01((t - gesto_t0) / 0.35))
        root.location = (px, py, pz + hop_z)
        root.rotation_euler = (0, 0, yaw)

        k_exp = B.e_out(B.c01((t - (tm - 0.05)) / 0.22)) if exp1_name != exp0_name else 0.0
        (esx, esz, lid_drop, bz, brot_l, brot_r,
         msx, msz, mx, mrot, pups, has_sweat) = _lerp_tuple(exp0, exp1, k_exp)

        bt = (t + blink_offset) % 2.65
        blink = math.sin(math.pi * bt / 0.15) if bt < 0.15 else 0.0

        look_x = 0.008 * math.sin(t * 1.3 + idx)
        look_z = -0.008 if mirar == "mesa" else 0.004 * math.cos(t * 1.7 + idx)
        if other_pos and mirar == "interlocutor":
            look_x = 0.011 * (1 if other_pos[0] > px else -1)

        for e_ob in face["eyes"]:
            e_ob.scale = (esx, 1.0, esz * (1.0 - 0.82 * blink))
        for p_ob in face["pupils"]:
            p_ob.location = (look_x, -0.021, look_z)
            p_ob.scale = (pups, 1.0, pups)
        for l_ob in face["lids"]:
            drop = max(-0.014, min(0.044, lid_drop * 0.05 + blink * 0.044))
            l_ob.location = (0, -0.004, 0.056 - drop)
            l_ob.scale = (0.051, 0.030, 0.025 * max(0.15, 1.0 + lid_drop * 0.7 + blink * 1.0))

        talk_amp = _is_speaking_word(t)
        brow_talk = 0.012 * talk_amp
        for s_side, br_ob in face["brows"]:
            rot_y = brot_l if s_side > 0 else brot_r
            br_ob.location = (s_side * 0.096, -0.272, HZ + 0.128 + bz + brow_talk)
            br_ob.rotation_euler = (0, rot_y, 0)

        open_z = msz
        width_x = msx
        if talk_amp > 0.05:
            open_z = max(msz * 0.45, 0.35 + 1.30 * talk_amp)
            width_x = msx * (1.08 - 0.22 * talk_amp)
        quiver = 0.005 * math.sin(t * 55) if (k_exp > 0.3 and exp1_name == "panico") else 0.0
        face["mouth"].location = (mx + quiver, -0.260, HZ - 0.105 - 0.008 * (open_z - 0.4))
        face["mouth"].rotation_euler = (0, mrot, 0)
        face["mouth"].scale = (width_x, 1.0, max(0.18, open_z))

        lengua_k = (1.0 - k_exp) * (exp0_name == "lengua") + k_exp * (exp1_name == "lengua") if exp1_name != exp0_name \
            else float(exp0_name == "lengua")
        lengua_k *= 0.85 + 0.15 * math.sin(t * 9)
        face["tongue"].location = (0, -0.008 - 0.085 * lengua_k, -0.020 - 0.02 * lengua_k)
        face["tongue"].scale = (0.044 + 0.012 * lengua_k, 0.012 + 0.085 * lengua_k, 0.018)
        if has_sweat:
            dt_s = max(0.0, t - (tm if exp1_name in ("shock", "panico") and exp0_name != exp1_name else 0.0))
            slide = (dt_s * 0.22) % 0.16
            s_in = min(1.0, dt_s * 5.0 + 0.25)
            face["sweat"].scale = (0.022 * s_in, 0.019 * s_in, 0.036 * s_in)
            face["sweat"].location = (0.21, -0.21, HZ + 0.16 - slide)
        else:
            face["sweat"].scale = (0.0001, 0.0001, 0.0001)

    S.up(update_actor)

    def head_world_at(t: float) -> Vector:
        px, py, pz, _ = pos_at(t)
        return Vector((px, py, pz + HZ * scale_k))

    return {"id": pid, "root": root, "arm": arm, "pos_at": pos_at, "head_at": head_world_at, "alto": alto_deseado}
