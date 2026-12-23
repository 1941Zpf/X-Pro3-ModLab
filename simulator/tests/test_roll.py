"""Cross-module regressions, synthetic inputs only."""

import unittest
from itertools import product

import numpy as np

from emulator.xpro3_body import cube, lut_transition as lut
from emulator.xpro3_sim import config
from emulator.xpro3_sim.colour_metrics import compare_rgb
from examples.roll import Workbench


def make_cube():
    rows = ["LUT_3D_SIZE 2"]
    rows += [f"{b} {g} {r}" for b, g, r in product((0, 1), repeat=3)]
    return ("\n".join(rows) + "\n").encode("ascii")


class RollTests(unittest.TestCase):
    def setUp(self):
        self.cam = c = Workbench()
        c.settings.update(shutter="ES", ratio="65:24")
        c.start()
        c.select("FILM")

    def shoot(self):
        self.assertTrue(self.cam.press())
        self.cam.tick(50)

    def test_roll_retirement(self):
        c = self.cam
        for i in range(36):
            if i:
                self.assertTrue(c.locked)
                self.assertFalse(c.press())
                self.assertTrue(c.hint)
                c.wind("+3")
                self.assertTrue(c.wind("C"))
                self.assertFalse(c.hint)
            self.assertEqual(c.effective()["shutter"], "MS")
            self.shoot()
            self.assertEqual(len(c.frames), i + 1)
            self.assertEqual(c.frames[-1].files, ("J1", "R1"))
        self.assertEqual(c.phase, "FINISH")
        c.tick(1200)
        self.assertEqual((c.phase, c.count, c.locked), ("NORMAL", 0, False))
        self.assertEqual(c.effective()["shutter"], "ES")
        self.shoot()
        self.assertEqual((c.frames[-1].mode, c.count), ("NORMAL", 0))

    def test_selector_expiry_and_pending_write(self):
        c = self.cam
        c.press()
        with self.assertRaises(ValueError):
            c.off()
        c.tick(10)
        self.assertFalse(c.frames)
        self.assertEqual(c.count, 0)
        c.tick(10)
        self.assertEqual(c.count, 1)
        c.off()
        c.start()
        c.tick(3000)
        with self.assertRaises(ValueError):
            c.select("NORMAL")
        self.assertEqual(c.phase, "FILM")
        self.assertFalse(c.press())
        c.tick(1000)
        self.assertTrue(c.locked)
        self.assertFalse(c.hint)
        for pos in ("-3", "C", "+3"):
            self.assertFalse(c.wind(pos))
        self.assertTrue(c.wind("-3"))

    def test_swap_and_protect_between_callbacks(self):
        c = self.cam
        c.slot(2, inserted=True)
        c.settings.update(policy="split")
        for action in ("swap", "protect", "fault"):
            c.press(fail="J2" if action == "fault" else None)
            c.tick(10)
            if action == "swap":
                c.slot(1, inserted=False)
                c.slot(1, inserted=True)
            if action == "protect":
                c.slot(2, protected=True)
            c.tick(10)
            self.assertEqual((c.frames, c.count, c.locked), ([], 0, False))
            for card in c.media.cards:
                self.assertFalse(card.reserved or card.files)
            c.slot(2, protected=False)
        with self.assertRaises(ValueError):
            c.press(fail="J1")
        self.assertFalse(c.media.active)
        self.shoot()
        self.assertEqual(set(c.frames[-1].files), {"R1", "J2"})

    def test_preview_selection_and_retirement(self):
        c = self.cam
        c.mount_table(make_cube())
        opts = dict(generation=c.session.generation, route="fn")
        c.session = lut.transition(c.session, "open", **opts)
        c.session = lut.transition(c.session, "select", slot="U1", **opts)
        self.assertEqual((c.session.visible, c.session.active), ("U1", None))
        with self.assertRaises(ValueError):
            c.press()
        c.session = lut.transition(c.session, "confirm", **opts)
        self.shoot()
        self.assertEqual(c.frames[0].table, c.table.digest)
        c.slot(1, inserted=False)
        self.assertIsNone(c.session.active)
        c.slot(1, inserted=True)
        c.mount_table(make_cube())
        with self.assertRaises(ValueError):
            lut.transition(c.session, "open", **opts)
        self.assertFalse(c.session.active)
        with self.assertRaises(ValueError):
            c.mount_table(b"invalid")
        self.assertIsNone(c.table)

    def test_synthetic_channel_swap_and_metrics(self):
        src = np.array([[8, 63, 192], [10, 10, 10], [250, 95, 11]], dtype=np.uint8)
        mapped = cube.preview_rgb8(make_cube(), src)
        ref = src[:, ::-1]
        np.testing.assert_array_equal(mapped, ref)
        self.assertEqual(compare_rgb(mapped / 255, ref / 255)["delta_e2000"]["mean"], 0)
        self.assertGreater(compare_rgb(mapped / 255, src / 255)["delta_e2000"]["mean"], 0)

    def test_host_geometry_and_movie_boundary(self):
        c = self.cam
        for tier, dimensions in zip("LMS", ((6240, 2304), (4160, 1536), (3120, 1152))):
            c.settings.update(tier=tier)
            p = config.geometry(c.effective())
            self.assertEqual((p["width"], p["height"]), dimensions)
            self.assertEqual(p["source"], "model")
        c.off()
        c.start()
        c.select("NORMAL")
        c.settings.update(drive="movie", video="4K")
        self.assertEqual(c.effective()["ratio"], "16:9")
        with self.assertRaises(ValueError):
            c.press()
