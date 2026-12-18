import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from studio_core.montage.thumbnails import generate_cover
from studio_core.viral_engine.packaging import build_packaging, cover_text_from_hook


class TestPackagingAndThumbnails(unittest.TestCase):
    def test_packaging_ab_titles_and_hashtags(self):
        sc = {
            "id": "how_it_works_fridge_test",
            "formato": "how_it_works",
            "tema": "Why Your Fridge Door Locks Shut",
            "hook": {"pantalla": "WHY YOUR FRIDGE LOCKS SHUT?!"},
            "fuentes": ["Ideal Gas Law"],
        }
        pkg = build_packaging(sc, ["Music CC BY"], ["science", "fridge"], "Save this!", "Ever fought your fridge?")
        self.assertIn("#shorts", pkg["youtube"]["titulo"].lower())
        self.assertEqual(pkg["youtube"]["titulo"].lower().count("#shorts"), 1)
        self.assertLessEqual(len(pkg["youtube"]["titulo"]), 100)
        self.assertEqual(len(pkg["titulos_ab"]), 3)
        self.assertTrue(all(h.startswith("#") for h in pkg["hashtags"]))
        self.assertTrue(2 <= len(pkg["texto_portada"].split()) <= 4)

    def test_cover_text_short_and_clean(self):
        self.assertLessEqual(len(cover_text_from_hook("BANANAS ARE RADIOACTIVE?! 🤯")), 26)

    def test_generate_cover_creates_9x16_jpg(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp4 = Path(tmp) / "clip.mp4"
            out = Path(tmp) / "portada.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=10:duration=2",
                 "-pix_fmt", "yuv420p", str(mp4)],
                check=True,
            )
            res = generate_cover(mp4, out, title_text="WHY FRIDGE LOCKS?!")
            self.assertTrue(res.exists())
            with Image.open(res) as im:
                self.assertEqual(im.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
