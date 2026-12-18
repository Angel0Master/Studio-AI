"""Motor de estilización NPR Cartoon / Toon (v10) para Blender 5.x EEVEE:
- Cel-shading de 3 bandas (Shader to RGB + ColorRamp + Fresnel rim light) que elimina el
  aspecto de "plástico 3D" y produce un look vibrante estilo animación moderna / Spider-Verse /
  @RicksClips3000, manteniendo 100% movimiento 3D real.
- Contornos de tinta en tiempo real (Inverted-Hull Solidify con backface culling) solo sobre
  personajes y props protagonistas (nunca paredes, suelos ni ojos/pupilas).
- 100% nativo en Blender EEVEE ($0, sin add-ons externos ni lentitud de Freestyle).
"""
from __future__ import annotations

import bpy

# Nombres que NO deben recibir contorno grueso (fondos, partículas, detalles faciales finos)
_SKIP_OUTLINE_PREFIXES = (
    "suelo", "pared", "techo", "zocalo", "ventana", "marco", "cielo", "fondo",
    "mote", "puff", "spark", "impulso", "cable", "bombillo", "pantalla",
    "eye", "ojo", "pupil", "pupila", "lid", "parpado", "brow", "ceja",
    "mouth", "boca", "tooth", "diente", "sweat", "sudor", "tongue", "lengua",
    "mesa_scan", "isla_base", "mueble_", "alacena_", "estante", "alfombra",
)

_SKIP_TOON_MAT_PREFIXES = ("_toon_ink", "img")


def _get_ink_material() -> bpy.types.Material:
    mat = bpy.data.materials.get("_toon_ink")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("_toon_ink")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    # Azul-tinta oscuro profundo (más vivo y cinematográfico que negro puro #000)
    em.inputs["Color"].default_value = (0.018, 0.020, 0.038, 1.0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    mat.use_backface_culling = True
    try:
        mat.use_backface_culling_shadow = True
    except Exception:  # noqa: BLE001
        pass
    mat.diffuse_color = (0.04, 0.04, 0.08, 1.0)
    return mat


def _toonify_material(mat: bpy.types.Material) -> None:
    if not mat or not mat.use_nodes or not mat.node_tree:
        return
    if mat.name.startswith(_SKIP_TOON_MAT_PREFIXES):
        return
    nt = mat.node_tree
    # Evitar procesar dos veces
    if any(n.type == "SHADERTORGB" for n in nt.nodes):
        return
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if bsdf is None or out is None:
        return

    # Respetar materiales emisivos, transparentes o con textura de imagen
    emit_str = float(bsdf.inputs["Emission Strength"].default_value)
    alpha_val = float(bsdf.inputs["Alpha"].default_value)
    if emit_str > 0.25 or alpha_val < 0.98 or bsdf.inputs["Base Color"].is_linked:
        return

    r, g, b, _ = bsdf.inputs["Base Color"].default_value
    # Sombra rica (ligeramente fría/saturada), tono medio fiel y brillo cálido
    shad = (max(0.0, r * 0.44), max(0.0, g * 0.43), max(0.0, b * 0.52), 1.0)
    mid = (min(1.0, r * 1.02), min(1.0, g * 1.02), min(1.0, b * 1.02), 1.0)
    high = (min(1.0, r * 1.18 + 0.04), min(1.0, g * 1.17 + 0.03), min(1.0, b * 1.12 + 0.02), 1.0)

    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "EASE"
    cr.elements[0].position = 0.22
    cr.elements[0].color = shad
    cr.elements[1].position = 0.42
    cr.elements[1].color = mid
    e_hi = cr.elements.new(0.84)
    e_hi.color = high

    # Rim light sutil por Fresnel (separa al personaje del fondo como en animación 2D/3D)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.22
    rim_ramp = nt.nodes.new("ShaderNodeValToRGB")
    rim_ramp.color_ramp.interpolation = "CONSTANT"
    rim_ramp.color_ramp.elements[0].position = 0.0
    rim_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    rim_ramp.color_ramp.elements[1].position = 0.72
    rim_ramp.color_ramp.elements[1].color = (0.28, 0.28, 0.28, 1.0)

    mix_rim = nt.nodes.new("ShaderNodeMix")
    mix_rim.data_type = "RGBA"
    mix_rim.blend_type = "ADD"
    mix_rim.inputs["Factor"].default_value = 0.35

    toon_em = nt.nodes.new("ShaderNodeEmission")
    toon_em.inputs["Strength"].default_value = 1.05

    # Mezcla 62% Toon cel-shaded + 38% Principled (conserva profundidad, sombras suaves y brillo 3D)
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.inputs["Fac"].default_value = 0.62

    nt.links.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])
    nt.links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], rim_ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix_rim.inputs["A"])
    nt.links.new(rim_ramp.outputs["Color"], mix_rim.inputs["B"])
    nt.links.new(mix_rim.outputs["Result"], toon_em.inputs["Color"])
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(toon_em.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])


def _should_outline(ob: bpy.types.Object) -> bool:
    if ob.type != "MESH" or not ob.data or len(ob.data.polygons) < 8:
        return False
    low = ob.name.lower()
    if any(low.startswith(p) or p in low for p in _SKIP_OUTLINE_PREFIXES):
        return False
    # Omitir geometría gigante de arquitectura/fondos (> 2.4 m en cualquier eje)
    dims = ob.dimensions
    if max(dims.x, dims.y, dims.z) > 2.4 or max(dims.x, dims.y, dims.z) < 0.04:
        return False
    return True


def apply_cartoon_toon(S, B, outline_thickness: float = 0.0085) -> None:
    """Convierte la escena actual de Blender EEVEE en animación Cartoon/Toon NPR con tinta."""
    ink = _get_ink_material()

    for mat in list(bpy.data.materials):
        try:
            _toonify_material(mat)
        except Exception:  # noqa: BLE001
            continue

    for ob in list(bpy.data.objects):
        if not _should_outline(ob):
            continue
        if any(m.name == "_ToonOutline" for m in ob.modifiers):
            continue
        try:
            if len(ob.data.materials) == 0:
                continue
            mat_idx = len(ob.data.materials)
            ob.data.materials.append(ink)
            mod = ob.modifiers.new("_ToonOutline", "SOLIDIFY")
            mod.thickness = outline_thickness
            mod.offset = 1.0
            mod.use_flip_normals = True
            mod.use_rim = False
            mod.material_offset = mat_idx
            mod.material_offset_rim = mat_idx
        except Exception:  # noqa: BLE001
            continue
