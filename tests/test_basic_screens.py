"""The 3G Basic status screens (issue #59): its screen shows only the top-left
400x240 of an 800x480 PNG, so core/lib/basic/ holds each picture at half size
there. They must match what builder/make_basic_screens.py makes from the
full-size ones, so a redesign of a screen cannot leave a stale Basic copy."""
import importlib.util
import os
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / 'builder' / 'make_basic_screens.py'


def load():
    spec = importlib.util.spec_from_file_location('mmi3g_make_basic_screens', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BasicScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load()

    def test_every_basic_screen_is_current(self):
        self.assertEqual(self.tool.main(['--check']), 0,
                         'run builder/make_basic_screens.py and commit core/lib/basic/')

    def test_the_picture_sits_in_the_top_left_400x240(self):
        width, height, colour, rows = self.tool.read_png(
            os.path.join(self.tool.BASIC, 'running.png'))
        self.assertEqual((width, height), (800, 480))
        bpp = self.tool.CHANNELS[colour]
        background = rows[-1][-bpp:]
        # right of x=400 and below y=240: only the background colour
        self.assertTrue(all(row[400 * bpp:] == background * 400 for row in rows))
        self.assertTrue(all(row == background * 800 for row in rows[240:]))
        # inside it: the picture (not just background)
        self.assertTrue(any(row[:400 * bpp] != background * 400 for row in rows[:240]))

    def test_the_half_size_is_the_2x2_average(self):
        _, _, colour, full = self.tool.read_png(os.path.join(self.tool.LIB, 'done.png'))
        _, _, _, half = self.tool.read_png(os.path.join(self.tool.BASIC, 'done.png'))
        bpp = self.tool.CHANNELS[colour]
        for y, x in ((60, 60), (120, 200), (230, 390)):
            for ch in range(bpp):
                total = sum(full[2 * y + dy][(2 * x + dx) * bpp + ch] for dy in (0, 1) for dx in (0, 1))
                self.assertEqual(half[y][x * bpp + ch], (total + 2) // 4)


if __name__ == '__main__':
    unittest.main()
