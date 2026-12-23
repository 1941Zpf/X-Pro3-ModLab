"""Numerical tests for the virtual flash and its local settings."""

import json
from math import log2
import unittest

from emulator.xpro3_body import movie
from emulator.xpro3_body.catalog import defaults, walk


class FlashTests(unittest.TestCase):
    def setUp(self):
        self.s = dict(fl_external="ON", distance=4, scene_ev=6, fl_gn=32, fl_zoom=35)
        self.e = dict(mode="M", speed=250, aperture=4, iso=100, bias=0., focal=35)

    def test_shooting_inhibits_and_no_side_effects(self):
        for changes in (dict(fl_external="OFF"), dict(fl_ready="OFF"), dict(fl_mode="OFF"),
                        dict(drive="movie"), dict(drive="hdr"), dict(drive="burst"),
                        dict(drive="es_crop"), dict(drive="cl"), dict(drive="focus_bkt"),
                        dict(shutter="ES"), dict(fl_type="X", fl_x_mode="OFF")):
            s = dict(self.s, **changes)
            before = s.copy()
            r = movie.flash(s, self.e)
            self.assertEqual((r["fired"], r["ev"]), (False, 0))
            self.assertTrue(r["reason"])
            self.assertEqual(s, before)
        self.assertTrue(movie.flash(dict(self.s, shutter="EFCS"), self.e)["fired"])
        self.assertTrue(movie.flash(dict(self.s, shutter="MS+ES"), self.e)["fired"])
        self.assertFalse(movie.flash(dict(self.s, shutter="MS+ES", fl_sync="FP"),
                                     dict(self.e, speed=10000))["fired"])
        self.assertTrue(movie.disabled("fl_mode", {}))
        self.assertFalse(movie.disabled("fl_external", {}))
        self.assertFalse(movie.disabled("fl_function", {}))

    def test_manual_output_adds_in_linear_light(self):
        s = dict(self.s, fl_mode="M", fl_power=6)
        r = movie.flash(s, self.e)
        self.assertTrue(r["fired"])
        self.assertAlmostEqual(r["power"], .25)
        self.assertAlmostEqual(r["ev"], 1.)
        self.assertAlmostEqual(movie.flash(dict(s, distance=8), self.e)["ev"], log2(1.25))
        self.assertAlmostEqual(movie.flash(s, dict(self.e, iso=200))["ev"], log2(3))
        self.assertAlmostEqual(movie.flash(s, dict(self.e, bias=-1))["ev"], log2(3))
        self.assertAlmostEqual(movie.flash(dict(s, fl_power=27), self.e)["power"], 1 / 512)
        self.assertAlmostEqual(movie.flash(dict(s, fl_power=1), self.e)["power"], 2 ** (-1/3))
        self.assertGreater(movie.flash(dict(s, fl_pattern="POWER"), self.e)["ev"], r["ev"])
        self.assertLess(movie.flash(dict(s, fl_pattern="EVEN"), self.e)["ev"], r["ev"])
        far = movie.flash(s, dict(self.e, subject_m=8, focus_m=4))
        self.assertAlmostEqual(far["ev"], log2(1.25))

    def test_slow_sync_recovers_background_only_in_auto_exposure(self):
        e = dict(self.e, mode="A", speed=60, bias=-2)
        s = dict(self.s, fl_ttl_mode="SLOW")
        self.assertEqual(movie.flash(s, e)["speed"], 15)
        self.assertEqual(movie.flash(self.s, e)["speed"], 60)
        self.assertEqual(movie.flash(s, dict(e, mode="M"))["speed"], 60)

    def test_rear_curtain_sync_limit_and_fp(self):
        s = dict(self.s, fl_mode="M", fl_sync="SECOND")
        r = movie.flash(s, self.e)
        self.assertEqual((r["sync"], r["first_pulse_s"]), ("SECOND", .004))
        fast = dict(self.e, speed=500)
        self.assertFalse(movie.flash(s, fast)["fired"])
        auto = movie.flash(s, dict(fast, mode="P"))
        self.assertEqual(auto["speed"], 250)
        self.assertAlmostEqual(auto["ev"], auto["flash_ev"] + 1)
        fp = dict(s, fl_sync="FP")
        r = movie.flash(fp, fast)
        self.assertTrue(r["hss"])
        self.assertEqual(r["sync"], "FIRST")
        self.assertLess(r["ev"], movie.flash(fp, self.e)["ev"])
        for case in (dict(fp, fl_type="X"), dict(fp, fl_mode="MULTI")):
            self.assertFalse(movie.flash(case, fast)["fired"])
            self.assertEqual(movie.flash(case, self.e)["sync"], "FIRST")

    def test_multi_fits_shutter_and_caps_each_pulse(self):
        s = dict(self.s, fl_mode="MULTI", fl_power=0, fl_hz=10, fl_count=4)
        for speed, expected in ((250, 1), (10, 1), (4, 3), (1, 4)):
            r = movie.flash(s, dict(self.e, speed=speed))
            self.assertEqual((r["pulses"], r["frequency_hz"], r["power"]), (expected, 10, .25))
            self.assertAlmostEqual(r["ev"], log2(1 + expected))
        self.assertFalse(movie.disabled("fl_hz", s))
        self.assertTrue(movie.disabled("fl_hz", self.s))

    def test_meter_and_lock_state_passed_explicitly(self):
        s = dict(self.s, fl_ttl_mode="AUTO")
        self.assertFalse(movie.flash(dict(s, scene_ev=15), self.e)["fired"])
        first = movie.flash(s, self.e)
        lock = dict(s, fl_lock="ON", fl_lock_mode="LAST", distance=2)
        self.assertTrue(movie.flash(lock, self.e)["lock_error"])
        locked = movie.flash(dict(lock, **first["ttl_state"]), self.e)
        self.assertFalse(locked["lock_error"])
        self.assertEqual(first["power"], locked["power"])
        self.assertGreater(locked["ev"], first["ev"])
        adjusted = movie.flash(dict(lock, **locked["ttl_state"], fl_comp=3), self.e)
        self.assertAlmostEqual(adjusted["power"], locked["power"] * 2)
        metered = movie.flash(dict(lock, fl_lock_mode="METER"), self.e)
        self.assertAlmostEqual(metered["power"], first["power"] / 4)
        self.assertEqual(first, movie.flash(s, self.e))

    def test_red_eye_flags(self):
        s = dict(self.s, af_face="ON", fl_red_eye="BOTH")
        detected = dict(self.e, face_detected=True)
        for quality, digital in (("RAW", False), ("FINE", True), ("FINE+RAW", True)):
            r = movie.flash(dict(s, quality=quality), detected)
            self.assertTrue(r["preflash"])
            self.assertEqual(r["digital_red_eye"], digital)
        self.assertFalse(movie.flash(dict(s, fl_mode="M"), detected)["preflash"])
        self.assertFalse(movie.flash(s, self.e)["digital_red_eye"])
        self.assertTrue(movie.flash(dict(s, subject="portrait"), self.e)["digital_red_eye"])
        self.assertFalse(movie.flash(dict(s, af_face="OFF"), detected)["digital_red_eye"])
        r = movie.flash(s, dict(self.e, face_detected=False))
        self.assertFalse(r["preflash"] or r["digital_red_eye"])

    def test_group_matching_ratios_and_multi_override(self):
        s = dict(self.s, fl_type="MASTER", fl_master="OFF", fl_channel=2,
                 fl_a_mode="TTL%", fl_b_remote="ON", fl_ratio=1)
        self.assertFalse(movie.flash(s, self.e)["fired"])
        master = movie.flash(dict(s, fl_master="A"), self.e)
        self.assertEqual(set(master["groups"]), {"A"})
        s["fl_remote_channel"] = 2
        r = movie.flash(s, self.e)
        self.assertEqual(set(r["groups"]), {"A", "B"})
        self.assertAlmostEqual(r["groups"]["A"]["power"], 2 * r["groups"]["B"]["power"])
        self.assertFalse(movie.disabled("fl_ratio", s))
        self.assertTrue(movie.disabled("fl_b_comp", s))
        r = movie.flash(dict(s, fl_c_mode="MULTI", fl_c_remote="ON"), self.e)
        self.assertEqual(set(r["groups"]), {"A", "B", "C"})
        self.assertTrue(all(group["mode"] == "MULTI" for group in r["groups"].values()))
        self.assertFalse(r["ttl"])
        self.assertEqual(s["fl_a_mode"], "TTL%")

    def test_flash_menu(self):
        menu = movie.flash_fields()
        nodes = list(walk(menu))
        self.assertEqual(len(nodes), len({node.key for node in nodes}))
        for node in nodes:
            self.assertTrue(node.key.startswith("fl_"))
            if node.values:
                self.assertEqual(node.check(node.default), node.default)
                self.assertTrue(all(node.label(value) for value in node.values))
        state = defaults(menu)
        self.assertFalse(movie.flash(state, self.e)["fired"])
        self.assertEqual(movie.disabled("iso", state), "")

    def test_json_serializable_menu_boundaries(self):
        menu = movie.flash_fields()
        state = {**defaults(menu), **self.s}
        for field in walk(menu):
            if field.values:
                for value in (field.values[0], field.values[-1]):
                    with self.subTest(key=field.key, value=value):
                        settings = dict(state, **{field.key: value})
                        result = movie.flash(settings, self.e)
                        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
                        self.assertEqual(movie.flash(settings, self.e), result)


if __name__ == "__main__":
    unittest.main()
