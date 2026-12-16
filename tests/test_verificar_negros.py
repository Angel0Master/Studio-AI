"""La regla de cuadros negros separa un video vacío de uno con imagen (usa ffmpeg)."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_core.verificar import frac_negros


def _video(path: Path, color: str) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=108x192:d=3",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


class CuadrosNegros(unittest.TestCase):
    def test_negro_vs_imagen(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertGreater(frac_negros(_video(Path(d) / "n.mp4", "black")), 0.9)
            self.assertEqual(frac_negros(_video(Path(d) / "c.mp4", "steelblue")), 0.0)


if __name__ == "__main__":
    unittest.main()
