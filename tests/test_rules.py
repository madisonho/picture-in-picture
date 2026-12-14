"""Rule checks for pip_recap.py: corner order, layout geometry and output location.

    python3 -m unittest discover -s tests -v
"""
import importlib.util
import random
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("pip_recap", ROOT / "pip-photo-recap" / "scripts" / "pip_recap.py")
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)


def bounces(c, loop):
    n = len(c)
    starts = range(n) if loop and n >= 4 else range(max(0, n - 3))
    return any(c[j % n] == c[(j + 2) % n] and c[(j + 1) % n] == c[(j + 3) % n] for j in starts)


class CornerOrder(unittest.TestCase):
    def test_random_orders_follow_every_rule(self):
        for seed in range(3000):
            for count, loop in ((10, True), (9, True), (9, False), (4, True), (15, True), (2, True)):
                c = pr.pick_corners(random.Random(seed), count, loop)
                self.assertEqual(c[0], "tr")
                for i in range(1, count):
                    self.assertNotEqual(c[i][1], c[i - 1][1], "sides must alternate")
                if loop and count > 1:
                    self.assertNotEqual(c[-1], c[0], "loop wrap repeats a corner")
                self.assertFalse(bounces(c, loop), f"back-and-forth in {c}")
                self.assertIsNone(pr.order_problem(c, loop))

    def test_hand_set_orders_are_checked(self):
        self.assertIn("tr", pr.order_problem(["tl", "br", "bl"], False))
        self.assertIn("same side", pr.order_problem(["tr", "br", "bl"], False))
        self.assertIn("back and forth", pr.order_problem(["tr", "bl", "br", "bl", "br"], True))
        self.assertIsNone(pr.order_problem(["tr", "bl", "br", "bl", "tr", "tl"], True))


class Geometry(unittest.TestCase):
    def test_views_stay_inside_and_move_toward_the_corner(self):
        for seed in range(400):
            rng = random.Random(seed)
            ww, hw = [(3240, 2160), (2160, 3840), (2160, 2700)][seed % 3]
            for spot in pr.SPOTS:
                box = pr.inset_box(ww, hw, 0.25, rng.uniform(0.05, 0.10), rng.uniform(0.05, 0.10), spot)
                x, y, iw, ih = box
                self.assertTrue(0 <= x and x + iw <= ww and 0 <= y and y + ih <= hw)
                zmax = ww / iw
                path = pr.zoom_path(rng, 10, 0.35)
                self.assertEqual(path["progress"][-1], 1.0)
                prev = None
                for t in path["progress"]:
                    z = zmax ** (1 - t)
                    ox, oy = pr.view_origin(t, z, box, ww, hw, True, path)
                    self.assertTrue(-1e-9 <= ox <= 1 - 1 / z + 1e-9 and -1e-9 <= oy <= 1 - 1 / z + 1e-9)
                    cx = ((x + iw / 2) / ww - ox) * z
                    if prev is not None:
                        if spot[1] == "l":
                            self.assertLessEqual(cx, prev + 1e-9)
                        else:
                            self.assertGreaterEqual(cx, prev - 1e-9)
                    prev = cx


class OutputLocation(unittest.TestCase):
    def test_outputs_go_in_the_photo_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "overlay"
            folder.mkdir()
            photos = [folder / "a.jpg", folder / "b.jpg"]
            args = types.SimpleNamespace(dir=str(folder), output=None)
            self.assertEqual(pr.output_path(args, photos), folder.resolve() / "outputs" / "overlay_recap.mp4")
            args = types.SimpleNamespace(dir=None, output="trip.mp4")
            self.assertEqual(pr.output_path(args, photos), folder.resolve() / "outputs" / "trip.mp4")
            args = types.SimpleNamespace(dir=None, output=str(Path(tmp) / "else" / "x.mp4"))
            self.assertEqual(pr.output_path(args, photos), (Path(tmp) / "else" / "x.mp4").resolve())


if __name__ == "__main__":
    unittest.main()
