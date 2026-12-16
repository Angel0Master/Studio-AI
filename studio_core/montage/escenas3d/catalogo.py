"""Catálogo de MODELOS 3D procedurales (se construyen en Blender, ver modelos3d.py).

Se usa fuera y dentro de Blender (Python puro, sin bpy):
- MODELOS: nombre -> descripción (el escritor de guiones elige de aquí con {"modelo": "<nombre>"}).
- POR_EMOJI: código de emoji (como en assets/emoji.emoji_code) -> modelo equivalente, para que los guiones
  antiguos que piden emojis reciban un objeto 3D real en lugar de un sticker plano.
"""
from __future__ import annotations

import re

MODELOS = {
    # cocina / comida
    "platano": "ripe banana (curved, yellow with brown tips)",
    "huevo": "chicken egg",
    "pancakes": "stack of golden pancakes with butter and syrup",
    "pancake": "single golden pancake",
    "aceite": "olive oil glass bottle with cork",
    "bol": "ceramic mixing bowl with a whisk",
    "batidor": "metal whisk",
    "cuchara": "metal spoon",
    "cuchillo": "chef knife",
    "olla_sopa": "cooking pot full of soup with vegetables",
    "pizza": "slice of pepperoni pizza",
    "espagueti": "plate of spaghetti with meatballs",
    "plato": "white dinner plate",
    "mantequilla": "block of butter",
    "miel": "honey jar with dipper",
    # ciencia / aparatos
    "microondas": "microwave oven with glowing window, turntable and keypad",
    "nevera": "glossy refrigerator with freezer door, metallic handles and cold light",
    "avion": "stylized commercial airplane with swept wings, engines and tailfin",
    "bateria": "energy battery cell with glowing charge ring and brass terminal",
    "hielo": "translucent icy-blue faceted ice cube",
    "magnetron": "magnetron tube (metal body with cooling fins and antenna)",
    "molecula_agua": "water molecule H2O (red oxygen, two white hydrogens)",
    "gota": "water droplet",
    "enchufe": "electric plug with cable",
    "rayo": "glowing lightning bolt",
    "fuego": "flame",
    "onda": "glowing wave ring (microwaves / radio waves)",
    "antena": "satellite dish antenna",
    "copo_nieve": "ice snowflake",
    "termometro": "thermometer",
    # espacio / naturaleza
    "tierra": "planet Earth with clouds",
    "luna": "the Moon with craters",
    "sol": "the Sun, glowing",
    "ola": "ocean wave",
    "ciudad_noche": "night city skyline with lit windows",
    "estrella": "glowing star",
    "arbol": "tree",
    # varios
    "corazon": "glossy red heart",
    "cerebro": "stylized pink 3D brain with folded hemispheres",
    "moneda": "shiny ridged gold coin with embossed rim",
    "persona": "simple human figure (for scale)",
    "reloj": "alarm clock",
    "tapa": "metal pot / pan lid with knob (to smother a fire)",
    "interrogacion": "question mark",
}

POR_EMOJI = {
    "1f34c": "platano", "1f95a": "huevo", "1f95e": "pancakes", "1fad2": "aceite", "1f963": "bol",
    "1f944": "cuchara", "1f52a": "cuchillo", "1f372": "olla_sopa", "1f355": "pizza", "1f35d": "espagueti",
    "1f37d": "plato", "1f9c8": "mantequilla", "1f36f": "miel", "1f4a7": "gota", "1f50c": "enchufe",
    "26a1": "rayo", "1f525": "fuego", "1f4e1": "antena", "2744": "copo_nieve", "1f321": "termometro",
    "1f50b": "bateria", "1f9ca": "hielo", "2708": "avion", "1f9e0": "cerebro", "1fa99": "moneda",
    "1f30d": "tierra", "1f30e": "tierra", "1f30f": "tierra", "1f315": "luna", "1f311": "luna", "1f319": "luna",
    "2600": "sol", "1f31e": "sol", "1f30a": "ola", "1f303": "ciudad_noche", "1f306": "ciudad_noche",
    "2b50": "estrella", "1f31f": "estrella", "1f333": "arbol", "1f332": "arbol", "2764": "corazon",
    "1f9cd": "persona", "1f9cd_2642": "persona", "23f0": "reloj", "2753": "interrogacion",
}


def modelo_de(ref: str | None) -> str | None:
    """'modelo:platano' -> 'platano'; ruta de un PNG de emoji -> su modelo equivalente (o None)."""
    if not ref:
        return None
    ref = str(ref)
    if ref.startswith("modelo:"):
        name = ref.split(":", 1)[1]
        return name if name in MODELOS else None
    m = re.search(r"_u([0-9a-f_]+)\.png$", ref.replace("\\", "/").lower())
    return POR_EMOJI.get(m.group(1)) if m else None


def modelo_para_emoji(char: str | None) -> str | None:
    if not char:
        return None
    code = "_".join(f"{ord(c):x}" for c in char if ord(c) not in (0xFE0F, 0x200D))
    return POR_EMOJI.get(code)
