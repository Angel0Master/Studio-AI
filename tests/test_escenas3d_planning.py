"""Regresiones del planificador; no se invoca Blender ni se renderiza."""
import unittest
from types import SimpleNamespace

from studio_core.montage.escenas3d.run import MAX_TOMA, MIN_TOMA, plan_shots


class PlanificacionEscenas3D(unittest.TestCase):
    @staticmethod
    def plan(tomas, texto="Cut apple then notice the fresh result", total=6, fondo="estudio"):
        tokens = texto.split()
        words = [SimpleNamespace(text=w, start=j * total / len(tokens)) for j, w in enumerate(tokens)]
        return plan_shots([{"text": texto, "tomas": tomas}], words, [(0, total)], [0], [total],
                          total, 30, lambda _: None, fondo=fondo)

    def test_corte_largo_no_repite_accion_y_respeta_cuadros(self):
        shots, sfx, cuts = self.plan([{"tipo": "corta", "objetos": [{"modelo": "platano", "en": "apple"}],
                                      "en": "Cut"}], total=7)
        self.assertEqual(len(shots), 3)
        self.assertEqual(shots[0]["tipo"], "corta")
        self.assertEqual([s["tipo"] for s in shots[1:]], ["presenta", "crece"])
        self.assertEqual(sum(s["frames"] for s in shots), 210)
        self.assertEqual(cuts, [s["_t0"] for s in shots])
        self.assertTrue(all(MIN_TOMA <= s["frames"] / 30 <= MAX_TOMA for s in shots))
        self.assertEqual(len([ev for ev in sfx if ev[0] == "chop" and ev[1] < 1]), 1)
        self.assertEqual(shots[0]["tm"], 0.25)
        self.assertTrue(all(s["objetos"][0]["t"] is None for s in shots[1:]))

    def test_anclaje_tardio_mantiene_accion_en_palabra_correcta(self):
        words = [SimpleNamespace(text="intro", start=0), SimpleNamespace(text="cut", start=4.2)]
        shots, sfx, _ = plan_shots([{"tomas": [{"tipo": "corta", "objetos": ["platano"],
                                                  "en": "cut"}]}], words, [(0, 6)], [0], [6], 6, 30,
                                   lambda _: None)
        self.assertEqual([s["tipo"] for s in shots], ["presenta", "crece", "corta"])
        self.assertEqual(shots[2]["tm"], 0.25)  # límite original: anticipación visible antes del corte
        self.assertEqual(sum(s["frames"] for s in shots), 180)
        self.assertTrue(all(MIN_TOMA <= s["frames"] / 30 <= MAX_TOMA for s in shots))
        self.assertEqual(len([ev for ev in sfx if ev[0] == "chop"]), 1)

    def test_escenario_automatico_no_cambia_en_continuacion(self):
        shots, _, _ = self.plan([{"tipo": "corta", "objetos": ["platano"]}], total=6)
        self.assertEqual([s["fondo"] for s in shots], ["cocina"] * 3)

    def test_cifra_larga_no_repite_texto_ni_numero(self):
        shots, _, _ = self.plan([{"tipo": "cifra", "texto": "100"}],
                                texto="One hundred ways to show a different outcome now", total=8)
        self.assertEqual(len(shots), 4)
        self.assertEqual(shots[0]["texto"], "100")
        self.assertTrue(all(s["tipo"] == "texto" for s in shots[1:]))
        self.assertEqual(len({s["texto"] for s in shots}), len(shots))
        self.assertEqual(sum(s["frames"] for s in shots), 240)
        self.assertTrue(all(MIN_TOMA <= s["frames"] / 30 <= MAX_TOMA for s in shots))

    def test_cambio_de_escenario_y_anclaje_en_dos_lineas(self):
        words = [SimpleNamespace(text="Apple", start=0.8), SimpleNamespace(text="Banana", start=3.8)]
        lines = [{"tomas": [{"tipo": "presenta", "objetos": [{"modelo": "platano", "en": "Apple"}],
                             "fondo": "cocina"}]},
                 {"tomas": [{"tipo": "corta", "objetos": [{"modelo": "huevo", "en": "Banana"}],
                             "fondo": "lab"}]}]
        shots, sfx, cuts = plan_shots(lines, words, [(0, 3), (3, 6)], [0, 3], [3, 6], 6, 30,
                                       lambda _: None)
        self.assertEqual([s["fondo"] for s in shots], ["cocina", "cocina", "lab", "lab"])
        self.assertEqual(shots[0]["objetos"][0]["t"], 0.3)
        self.assertEqual(shots[2]["tm"], 0.8)
        self.assertEqual(shots[2]["xfade"], 14)  # cambio de frase: fundido con zoom largo, sin barrido
        self.assertEqual(shots[1]["xfade"], 10)  # misma frase: fundido corto
        self.assertNotIn("salida", shots[1])
        self.assertEqual(len([event for event in sfx if event[0] == "whoosh" and 2.8 <= event[1] <= 3]), 1)
        self.assertEqual(sum(s["frames"] for s in shots), 180)
        self.assertEqual(cuts, [s["_t0"] for s in shots])

    def test_nuevas_plantillas_v5_y_sfx(self):
        words = [SimpleNamespace(text="Scan", start=0.3), SimpleNamespace(text="inside", start=0.8),
                 SimpleNamespace(text="versus", start=2.3), SimpleNamespace(text="react", start=4.2)]
        lines = [
            {"text": "Scan inside the battery", "tomas": [{"tipo": "rayos_x", "objetos": [{"modelo": "bateria"}, {"modelo": "rayo"}], "en": "Scan"}]},
            {"text": "Cold versus warm power", "tomas": [{"tipo": "vs", "objetos": [{"modelo": "hielo"}, {"modelo": "bateria"}], "en": "versus"}]},
            {"text": "Watch the chain react", "tomas": [{"tipo": "reaccion", "objetos": [{"modelo": "bateria"}, {"modelo": "nevera"}], "en": "react"}]},
        ]
        shots, sfx, _ = plan_shots(lines, words, [(0, 1.8), (1.8, 3.6), (3.6, 5.4)], [0, 1.8, 3.6], [1.8, 3.6, 5.4],
                                   5.4, 30, lambda _: None)
        self.assertEqual([s["tipo"] for s in shots], ["rayos_x", "vs", "reaccion"])
        self.assertEqual(shots[0]["fondo"], "lab")
        names = {name for name, _, _ in sfx}
        self.assertTrue({"scan", "zap", "slam", "riser"}.issubset(names))

    def test_actores_3d_multicamara_lipsync_y_eventos(self):
        words = [SimpleNamespace(text=w, start=j * 0.65, end=j * 0.65 + 0.45)
                 for j, w in enumerate("Leo walks in and sparks shock Maya right now".split())]
        toma = {
            "tipo": "actores",
            "escenario": "laboratorio",
            "en": "sparks",
            "evento": "chispas",
            "actores": [
                {"id": "leo", "de": [-2.2, 0.3], "x": -0.8, "y": 0.15, "habla": True, "expresion": "explica", "expresion_en": "shock"},
                {"id": "maya", "x": 0.8, "y": 0.15, "habla": False, "accion": "escucha", "accion_en": "retrocede", "expresion": "duda", "expresion_en": "panico"},
            ],
            "mesa": [{"modelo": "microondas", "x": 0.0}],
            "camara": {"plano": "dos"},
        }
        shots, sfx, _ = plan_shots([{"text": "Leo walks in and sparks shock Maya right now", "tomas": [toma]}],
                                   words, [(0, 6.0)], [0], [6.0], 6.0, 30, lambda _: None)
        self.assertEqual(len(shots), 3)
        self.assertTrue(all(s["tipo"] == "actores" for s in shots))
        planos = [s["camara"]["plano"] for s in shots]
        self.assertEqual(len(set(planos)), 3)  # cambia de plano de cine en cada sub-toma, nunca texto flotante
        self.assertTrue(all(len(s.get("_word_spans", [])) >= 1 for s in shots))
        self.assertIn("zap", {n for n, _, _ in sfx})

    def test_cine_ia_planificacion_y_sfx(self):
        from pathlib import Path
        from studio_core.montage.cine_ia import plan_cine_shots

        words = [SimpleNamespace(text=w, start=j * 0.5, end=j * 0.5 + 0.35)
                 for j, w in enumerate("Chop fresh tomatoes then let cheddar sizzle".split())]
        lines = [
            {"text": "Chop fresh tomatoes", "escenas_ia": [{"imagen": "a.png", "fx": "chop", "en": "Chop"}]},
            {"text": "then let cheddar sizzle", "escenas_ia": [{"imagen": "b.png", "fx": "sizzle", "en": "sizzle"}]},
        ]
        shots, sfx, cuts = plan_cine_shots(lines, words, [(0, 1.8), (1.8, 3.6)], [0, 1.8], [1.8, 3.6], 3.6,
                                           lambda tk, i, k: Path(tk["imagen"]))
        self.assertEqual(len(shots), 2)
        self.assertEqual(cuts, [0, 1.8])
        names = {n for n, _, _ in sfx}
        self.assertTrue({"chop", "sizzle"}.issubset(names))


if __name__ == "__main__":
    unittest.main()


class TestMezclaV8(unittest.TestCase):
    def test_fx_sobre_3d(self):
        import json
        import subprocess
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace as W

        from studio_core.montage.cine_ia import fx_sobre_video

        d = json.loads(Path("formats/what_if/guiones/brain_freeze_mix_v8.json").read_text(encoding="utf-8"))
        lines, words, spans, starts, ends, t = d["lines"], [], [], [], [], 0.0
        for ln in lines:
            s = t
            for tok in ln["text"].replace("*", "").split():
                words.append(W(text=tok.strip(".,:?"), start=t, end=t + 0.3))
                t += 0.3
            spans.append((s, t)), starts.append(s), ends.append(t)
        shots, _, _ = plan_shots(lines, words, spans, starts, ends, t, 30, lambda em: None)
        con_fx = [sp for sp in shots if sp.get("fx") and sp["_k"][1] == 0]
        self.assertGreaterEqual(len(con_fx), 8)
        self.assertIn("rayos_x", [sp["tipo"] for sp in con_fx])
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp, "a.mp4"), Path(tmp, "b.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=108x192:r=10:d=1",
                            "-pix_fmt", "yuv420p", str(src)], check=True)
            fx_sobre_video(src, out, [(0.0, 1.0, "frost", 0.1, 1), (0.2, 0.8, "xray_scan", 0.1, 2)], 108, 192, 10)
            self.assertGreater(out.stat().st_size, 0)

    def test_anatomia_continuacion_cambia_angulo(self):
        from studio_core.montage.escenas3d.run import _continuacion

        tk = {"tipo": "anatomia", "foco": "vasos", "en": "vessels", "az": 0}
        c1 = _continuacion(tk, [], 2.0, 4.0, 1)
        c2 = _continuacion(tk, [], 4.0, 6.0, 2)
        self.assertNotIn("en", c1)
        self.assertNotEqual(c1["az"], tk["az"])
        self.assertNotEqual(c1["az"], c2["az"])
        self.assertNotEqual(c1["dist"], c2["dist"])

    def test_prop_aparece_en_tm_no_sale_antes_de_su_palabra(self):
        from studio_core.montage.escenas3d.run import _plano_alterno_actores

        tk = {
            "tipo": "actores",
            "actores": [{"id": "leo"}, {"id": "maya"}],
            "mesa": [
                {"modelo": "platano", "x": -0.3},
                {"modelo": "avion", "x": 0.3, "aparece_en_tm": True},
            ],
            "camara": {"plano": "dos"},
        }
        antes = _plano_alterno_actores(tk, 1, es_antes=True)
        despues = _plano_alterno_actores(tk, 1, es_antes=False)
        self.assertEqual([p["modelo"] for p in antes["mesa"]], ["platano"])
        self.assertEqual([p["modelo"] for p in despues["mesa"]], ["platano", "avion"])
        self.assertNotIn("aparece_en_tm", despues["mesa"][1])
