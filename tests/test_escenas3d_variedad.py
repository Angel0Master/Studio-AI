"""Variedad de plantillas: el caso real del eclipse (presenta/proceso repetidos) queda repartido."""
import unittest
from collections import Counter

from studio_core.montage.escenas3d.run import SIMPLES, _diversificar

ECLIPSE = ["presenta:2", "proceso:3", "proceso:3", "presenta:1", "presenta:2", "proceso:3", "presenta:1",
           "planeta:0", "presenta:2", "proceso:3", "crece:1", "presenta:2", "proceso:3", "presenta:2", "crece:1"]


class Variedad(unittest.TestCase):
    def test_eclipse(self):
        shots = [{"tipo": t, "objetos": [{}] * int(n)} for t, n in (x.split(":") for x in ECLIPSE)]
        _diversificar(shots)
        tipos = [s["tipo"] for s in shots]
        c = Counter(tipos)
        for t, mx in SIMPLES.items():
            self.assertLessEqual(c[t], mx, tipos)
        self.assertTrue(all(a != b for a, b in zip(tipos, tipos[1:])), tipos)
        self.assertGreaterEqual(len(c), 5, tipos)
        print(tipos)

    def test_no_toca_actores(self):
        shots = [{"tipo": "actores", "objetos": []} for _ in range(4)]
        _diversificar(shots)
        self.assertEqual({s["tipo"] for s in shots}, {"actores"})


if __name__ == "__main__":
    unittest.main()


class ContinuacionActores(unittest.TestCase):
    def test_la_continuacion_no_repite_la_accion(self):
        from studio_core.montage.escenas3d.run import _plano_alterno_actores
        tk = {"tipo": "actores", "camara": {"plano": "dos"},
              "actores": [{"id": "leo", "accion": "bebe", "accion_en": "dolor"}, {"id": "maya", "accion": "explica"}]}
        out = _plano_alterno_actores(tk, 1, es_antes=False)
        self.assertEqual([a["accion"] for a in out["actores"]], ["dolor", "señala"])
        self.assertNotEqual(out["camara"]["plano"], "dos")
