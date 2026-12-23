"""Focus tests with annotated coordinates and synthetic, in-memory images."""
import json
import unittest

from PIL import Image, ImageChops, ImageDraw

from emulator.xpro3_body import focus
from emulator.xpro3_body.catalog import defaults, walk


CENTER = [0.5, 0.5]


class TestFocusMenu(unittest.TestCase):
    def test_catalog(self):
        fields = focus.fields()
        self.assertEqual(len(fields), 19)
        nodes = list(walk(fields))
        keys = [x.key for x in nodes]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn("af", keys)
        self.assertEqual([x.key for x in nodes if x.kind == "action"], ["focus_pick"])
        settings = defaults(fields)
        self.assertEqual(json.loads(json.dumps(settings, allow_nan=False)), settings)
        self.assertEqual(settings["focus_area"], "single")
        self.assertEqual(defaults(focus.controls()), {"af_size": 3, "distance": 5})
        self.assertTrue(set(defaults(focus.controls())).isdisjoint(keys))
        for f in nodes:
            self.assertFalse(set("：；:;") & set("".join((f.title, f.note, *f.labels))))
            if f.kind == "choice":
                self.assertEqual(f.effect, "model")
                self.assertEqual(f.check(f.default), settings[f.key])
                self.assertTrue(all(f.label(v) for v in f.values))

    def test_dependent_options(self):
        for key, parent, value in (
            ("af_c_tracking", "af_c_set", 6), ("af_c_zone", "af_c_set", 6),
            ("af_eye", "af_face", "ON"), ("mf_split", "mf_assist", "split"),
            ("mf_peak_level", "mf_assist", "peak"), ("af_near", "af_range", "custom"),
        ):
            s = defaults(focus.fields())
            self.assertTrue(focus.disabled(key, s))
            s[parent] = value
            self.assertEqual(focus.disabled(key, s), "")
        self.assertTrue(focus.disabled("meter", dict(af_face="ON")))
        self.assertEqual(focus.disabled("other", {}), "")

    def test_presets(self):
        expected = [(2, 0, "AUTO"), (3, 0, "center"), (2, 2, "AUTO"),
                    (0, 1, "front"), (3, 2, "AUTO"), (4, 1, "center")]
        for number, (hold, speed, zone) in enumerate(expected, 1):
            s = dict(af_c_set=number, af_c_tracking=4, af_c_speed=1, af_c_zone="center")
            self.assertEqual(focus.tracking(s), dict(tracking=hold, speed=speed, zone=zone))
            self.assertEqual(s["af_c_tracking"], 4)


class TestArea(unittest.TestCase):
    def assert_box(self, box):
        for center, side in (("x", "w"), ("y", "h")):
            self.assertGreater(box[side], 0)
            self.assertGreaterEqual(box[center] - box[side]/2, -1e-9)
            self.assertLessEqual(box[center] + box[side]/2, 1+1e-9)

    def test_all_grid_points_and_boundaries(self):
        for count, cols, rows in ((117, 13, 9), (425, 25, 17)):
            s = dict(af_points=count, af_size=6)
            corner = focus.move(CENTER, -999, -999, s)
            self.assertEqual(focus.move(corner, -1, -1, s), corner)
            points = set()
            for j in range(rows):
                for i in range(cols):
                    point = focus.move(corner, i, j, s)
                    self.assertEqual(focus.move(point, -i, -j, s), corner)
                    box = focus.frame(s, point)
                    self.assert_box(box)
                    self.assertEqual(box["grid"], [cols, rows])
                    points.add((box["x"], box["y"]))
            self.assertEqual(len(points), count)
            self.assertIn(tuple(CENTER), points)
        self.assertEqual(focus.move(CENTER, 1, -1, {}),
                         focus.move(CENTER, 2, -2, {"af_points": 425}))
        self.assertEqual(focus.move((-1, 2), 0, 0, {}), focus.move(CENTER, -99, 99, {}))
        with self.assertRaises(ValueError):
            focus.move([float("nan"), 0], 1, 0, {})

    def test_zones_and_single_sizes(self):
        widths = [focus.frame(dict(af_size=size), CENTER)["w"] for size in range(1, 7)]
        self.assertEqual(widths, sorted(set(widths)))
        for size, span in enumerate((3, 3, 5, 5, 7, 7), 1):
            s = dict(af_points=425, af_size=size, focus_area="zone")
            for point in ((0, 0), (1, 1), (0.4, 0.9), CENTER):
                box = focus.frame(s, point)
                self.assert_box(box)
                self.assertEqual(box["grid"], [13, 9])
                self.assertEqual(box["zone"], span)
                self.assertEqual(len(box["zones"]), span*span)
                for cell in box["zones"]:
                    self.assert_box(cell)
                    self.assertLessEqual(abs(cell["x"]-box["x"]) + cell["w"]/2, box["w"]/2 + 1e-9)
                    self.assertLessEqual(abs(cell["y"]-box["y"]) + cell["h"]/2, box["h"]/2 + 1e-9)
            manual = focus.frame(dict(s, af="MF"), CENTER)
            self.assertEqual(manual["grid"], [25, 17])
            self.assertFalse(manual["zones"])
            self.assertFalse(focus.frame(dict(s, af_show_points="OFF"), CENTER)["show_points"])

    def test_rear_dial_and_orientation(self):
        s = dict(focus_area="all", af_size=1, af_orientation="ON")
        modes = []
        for _ in range(10):
            box = focus.frame(s, CENTER)
            modes.append((box["mode"], box["zone"]))
            s.update(focus.resize(s))
        self.assertEqual(modes, [("single", 1)]*6 + [("zone", i) for i in (3, 5, 7)] + [("wide", 1)])
        self.assertEqual(focus.resize(s, -1)["af_all_mode"], "wide")
        self.assertEqual(focus.resize(s, reset=True), {"af_size": 3})
        self.assertEqual(focus.resize(dict(focus_area="wide")), {})
        a = focus.move(CENTER, 1, 1, s)
        _, _, memory = focus.orient(s, a, "H", "V")
        portrait = dict(s, focus_area="zone", af_size=5)
        p, patch, _ = focus.orient(portrait, CENTER, "V", "H", memory)
        self.assertEqual(p, a)
        self.assertEqual(patch["focus_area"], "all")
        self.assertEqual(patch["af_size"], 1)
        self.assertNotIn("V", memory)
        _, patch, _ = focus.orient(dict(portrait, af_orientation="area"), CENTER, "V", "H", memory)
        self.assertEqual(patch, {"af_size": 1})

    def test_orientation_accepts_a_frame_and_preserves_coordinates(self):
        settings = dict(af_orientation="area", af_size=2)
        aim = focus.move(CENTER, 2, -1, settings)
        box = focus.frame(settings, aim)
        unchanged, _, _ = focus.orient({}, box, "H", "V")
        self.assertEqual(unchanged, aim)
        _, _, saved = focus.orient(settings, box, "H", "V")
        box["x"] = 0
        restored, patch, _ = focus.orient(settings, CENTER, "V", "H", saved)
        self.assertEqual(restored, aim)
        self.assertEqual(patch, {"af_size": 2})

    def test_faces_eyes_and_spot_metering(self):
        person = dict(x=0.75, y=0.42, w=0.19, h=0.25, face=True,
                      eyes=dict(right=[0.71, 0.39], left=[0.79, 0.39]))
        s = dict(af_face="ON", af_eye="left", meter="spot")
        box = focus.frame(s, CENTER, subject=person)
        self.assertEqual(box["target"], "left_eye")
        self.assertEqual(box["meter_point"], [0.79, 0.39])
        self.assertEqual(focus.frame(dict(s, af_eye="right"), CENTER, subject=person)["x"], 0.71)
        face = focus.frame(s, CENTER, subject=dict(person, eyes={}))
        self.assertEqual(face["target"], "face")
        people = dict(faces=[dict(person, x=0.1, distance=3.2), person])
        selected = focus.frame(dict(s, af_eye="OFF"), (0.15, 0.5), subject=people)
        self.assertEqual(selected["x"], 0.1)
        self.assertEqual(selected["dof"]["focus_m"], 3.2)
        self.assertEqual(focus.frame(s, CENTER)["target"], "single")
        aim = focus.move(CENTER, 2, 1, s)
        self.assertEqual(focus.frame(dict(meter="spot"), aim)["meter_point"], aim)
        for opts in (dict(af_spot="OFF"), dict(af="MF"), dict(af_face="ON")):
            self.assertEqual(focus.frame(dict(opts, meter="spot"), aim)["meter_point"], CENTER)
        wide = focus.frame(dict(focus_area="wide", af="AF-C"), CENTER, subject=[0.85, 0.68])
        self.assertEqual((wide["x"], wide["y"], wide["target"]), (0.85, 0.68, "tracking"))

    def test_optical_guide(self):
        s = dict(af="MF", finder="OVF", af_corrected="ON", distance=0.5)
        near = focus.frame(s, CENTER)
        self.assertEqual(near["guide"], near["corrected"])
        self.assertGreater(near["guide"]["x"], near["x"])
        self.assertIsNone(focus.frame(dict(s, distance=0.3), CENTER)["guide"])
        self.assertIsNone(focus.frame(dict(s, finder="EVF"), CENTER)["guide"])
        self.assertEqual(focus.frame(dict(s, distance=1000), CENTER)["corrected"]["x"], 0.5)


class TestOptics(unittest.TestCase):
    def test_depth_formula_and_infinity(self):
        settings = dict(focal=50, aperture=4, distance=2, af_dof="film")
        dof = focus.depth_of_field(settings)
        self.assertAlmostEqual(dof["hyperfocal_m"], 31.30)
        self.assertAlmostEqual(dof["near_m"], 2*31.25/(31.25+1.95))
        self.assertAlmostEqual(dof["far_m"], 2*31.25/(31.25-1.95))
        self.assertAlmostEqual(dof["focus_depth_mm"], 0.16/0.975)
        for key in ("near_m", "far_m"):
            edge = focus.depth_of_field(settings, subject=dof[key])
            self.assertAlmostEqual(edge["blur_mm"], dof["coc_mm"])
            self.assertTrue(edge["in_focus"])
        self.assertFalse(focus.depth_of_field(settings, subject=10)["in_focus"])
        self.assertIsNone(focus.depth_of_field(settings, distance=31.3)["far_m"])
        infinity = focus.depth_of_field(settings, distance=1000)
        self.assertAlmostEqual(infinity["near_m"], 31.25)
        self.assertIsNone(infinity["far_m"])
        json.dumps(infinity, allow_nan=False)
        pixel = focus.depth_of_field(dict(settings, af_dof="pixel"))
        self.assertGreater(pixel["near_m"], dof["near_m"])
        self.assertLess(pixel["far_m"], dof["far_m"])
        self.assertGreater(focus.depth_of_field(settings, aperture=8)["far_m"], dof["far_m"])
        self.assertEqual(focus.depth_of_field(dict(aperture="A"))["aperture"], 5.6)
        with self.assertRaises(ValueError):
            focus.depth_of_field(settings, distance=0.05)

    def setUp(self):
        self.image = Image.new("RGB", (161, 101), (22, 34, 47))
        draw = ImageDraw.Draw(self.image)
        for x in range(7, 161, 13):
            draw.rectangle((x, 0, x+4, 100), fill=(235, 120, 10))
        self.base = dict(af="MF", distance=2, subject_m=2, aperture=2, focal=50)

    def test_preview_effects_and_input_integrity(self):
        original = self.image.tobytes()
        for mode in ("standard", "split", "prism", "peak"):
            s = dict(self.base, mf_assist=mode, mf_split="color")
            sharp = focus.assist(self.image, s)
            missed = focus.assist(self.image, dict(s, distance=0.5))
            self.assertEqual(sharp.mode, "RGB")
            self.assertEqual(missed.size, self.image.size)
            self.assertEqual(sharp.tobytes() == original, mode != "peak")
            self.assertEqual(missed.tobytes() == original, mode == "standard")
            self.assertEqual(focus.assist(self.image, dict(s, af="AF-S")).tobytes(), original)
            self.assertEqual(focus.assist(self.image, dict(s, finder="OVF")).tobytes(), original)
            for size in ((1, 1), (5, 2), (17, 21)):
                self.assertEqual(focus.assist(self.image.resize(size), dict(s, distance=1)).size, size)
        self.assertEqual(self.image.tobytes(), original)
        mono = focus.assist(self.image, dict(self.base, mf_assist="split"))
        self.assertEqual(len(set(mono.getpixel((80, 50)))), 1)
        self.assertEqual(mono.getpixel((0, 0)), self.image.getpixel((0, 0)))

    def test_zoom_steps_and_fixed_assists(self):
        settings = dict(af="MF")
        self.assertEqual(focus.control_zoom(settings), 3)
        self.assertEqual(focus.turn_zoom(settings, 3, 1), 6)
        self.assertEqual(focus.turn_zoom(settings, 6, -1), 3)
        for mode in ("split", "prism"):
            fixed = dict(settings, mf_assist=mode)
            self.assertEqual(focus.control_zoom(fixed, 6), 3)
            self.assertEqual(focus.turn_zoom(fixed, 3, 1), 3)
        self.assertEqual(focus.control_zoom(dict(af="AF-C"), 6), 1)
        for scale, steps in ((1, 1), (3, 0), (6, True)):
            with self.assertRaises(ValueError):
                focus.turn_zoom(settings, scale, steps)

    def test_peaking_and_zoom(self):
        s = dict(self.base, mf_assist="peak")
        flat = Image.new("RGB", (64, 48), (40, 65, 90))
        self.assertIsNone(ImageChops.difference(focus.assist(flat, s), flat).getbbox())
        effects = set()
        for color in ("white", "red", "blue", "yellow"):
            for level in ("low", "high"):
                effects.add(focus.assist(self.image, dict(s, mf_peak_color=color,
                                                          mf_peak_level=level)).tobytes())
        self.assertEqual(len(effects), 8)
        original = self.image.tobytes()
        check = dict(self.base, af_check="ON", point=[1, 0])
        self.assertEqual(focus.assist(self.image, check).tobytes(), original)
        self.assertNotEqual(focus.assist(self.image, dict(check, ring_active=True)).tobytes(), original)
        for extra in (dict(af="AF-C"), dict(af="AF-S", af_pre="ON"), dict(af="AF-S", focus_area="zone")):
            self.assertEqual(focus.assist(self.image, dict(extra, af_zoom=3)).tobytes(), original)
        override = dict(af="AF-S", af_mf="ON", af_override=True, mf_assist="split")
        self.assertEqual(focus.assist(self.image, override).tobytes(), original)
        self.assertNotEqual(focus.assist(self.image, dict(override, mf_assist="peak")).tobytes(), original)


class TestFocusBehaviour(unittest.TestCase):
    def test_single_lock_prefocus_manual_override_and_instant(self):
        s = dict(af="AF-S", af_pre="ON", af_mf="ON", distance=3)
        pre = focus.evaluate(s, CENTER, half=False, subject=1)
        self.assertEqual((pre["status"], pre["focus_m"]), ("prefocus", 1))
        touch = focus.evaluate(s, CENTER, previous=pre, subject=2)
        locked = focus.evaluate(s, CENTER, previous=touch, subject=4)
        self.assertEqual((locked["status"], locked["focus_m"]), ("locked", 2))
        self.assertFalse(locked["focused"])
        self.assertTrue(locked["can_release"])
        manual = focus.evaluate(s, CENTER, previous=locked, ring=True, subject=4)
        self.assertEqual((manual["status"], manual["focus_m"]), ("manual", 3))
        self.assertTrue(manual["af_override"])
        self.assertTrue(manual["can_release"])
        released = focus.evaluate(s, CENTER, previous=manual, half=False, subject=4)
        self.assertFalse(released["af_override"])
        self.assertEqual(released["focus_m"], 4)
        mf = dict(s, af="MF", af_range="preset2")
        self.assertEqual(focus.evaluate(mf, CENTER, subject=2)["focus_m"], 3)
        self.assertEqual(focus.evaluate(mf, CENTER, subject=6, af_on=True)["status"], "locked")
        mf["af_instant"] = "AF-C"
        instant = focus.evaluate(mf, CENTER, subject=6, af_on=True)
        self.assertEqual((instant["status"], instant["focus_m"]), ("tracking", 6))
        retained = focus.evaluate(mf, CENTER, previous=instant, half=False, subject=5)
        self.assertEqual((retained["status"], retained["focus_m"]), ("manual", 6))
        restored = focus.evaluate(mf, CENTER, previous=retained, ring=True, subject=5)
        self.assertEqual(restored["focus_m"], 3)
        self.assertEqual(focus.evaluate({}, CENTER, half=False)["status"], "idle")

    def test_shutter_af_off_does_not_disable_af_on(self):
        for lever, key in (("AF-S", "su_af_s"), ("AF-C", "su_af_c")):
            s = {key: "OFF", "af": lever, "distance": 1}
            half = focus.evaluate(s, CENTER, subject=2)
            self.assertEqual((half["status"], half["focus_m"]), ("idle", 1))
            self.assertTrue(half["can_release"])
            self.assertEqual(focus.evaluate(s, CENTER, subject=2, af_on=True)["focus_m"], 2)

    def test_second_half_press_reacquires(self):
        first = focus.evaluate({}, CENTER, subject=2)
        held = focus.evaluate({}, CENTER, subject=8, previous=first)
        self.assertEqual(held["focus_m"], 2)
        released = focus.evaluate({}, CENTER, subject=8, previous=held, half=False)
        second = focus.evaluate({}, CENTER, subject=8, previous=released)
        self.assertEqual((second["status"], second["focus_m"]), ("locked", 8))
        self.assertEqual(second, focus.evaluate({}, CENTER, subject=8))

    def test_reticle_during_occlusion_and_reacquisition(self):
        s = dict(af="AF-C", focus_area="wide")
        a = dict(id="a", distance=3, x=0.7, y=0.3)
        b = dict(id="b", distance=1, x=0.2, y=0.5)
        current = focus.evaluate(s, CENTER, subject=a)
        blocked = focus.evaluate(s, CENTER, subject=b, previous=current)
        self.assertEqual(blocked["frame"]["x"], a["x"])
        self.assertEqual(blocked["frame"]["dof"]["subject_m"], b["distance"])
        resumed = focus.evaluate(s, CENTER, subject=a, previous=blocked)
        self.assertEqual((resumed["id"], resumed["wait"]), ("a", 0))
        for _ in range(3):
            resumed = focus.evaluate(s, CENTER, subject=b, previous=resumed)
        self.assertEqual((resumed["id"], resumed["frame"]["x"]), ("b", b["x"]))

    def test_scale_does_not_change_af_decision(self):
        s = dict(af="AF-C", af_priority_c="focus", focal=50, aperture=4)
        previous = focus.evaluate(s, CENTER, subject=2)
        pixel = focus.evaluate(s, CENTER, previous=previous, subject=2.2)
        film = focus.evaluate(dict(s, af_dof="film"), CENTER, previous=previous, subject=2.2)
        self.assertFalse(pixel["frame"]["dof"]["in_focus"])
        self.assertTrue(film["frame"]["dof"]["in_focus"])
        self.assertEqual(pixel["can_release"], film["can_release"])

    def test_limiter_low_light_and_priority(self):
        self.assertEqual(focus.focus_limits(dict(af_range="preset1")), (2, 1000))
        self.assertEqual(focus.focus_limits(dict(af_range="preset2")), (5, 1000))
        s = dict(af_near=4, af_far=1, af_range="custom")
        self.assertEqual(focus.focus_limits(s), (1, 4))
        self.assertEqual(focus.focus_limits(dict(s, min_focus_m=2)), (2, 1000))
        for distance in (1, 2, 4):
            self.assertTrue(focus.evaluate(s, CENTER, subject=distance)["can_release"])
        self.assertFalse(focus.evaluate(s, CENTER, subject=0.5)["can_release"])
        failed = focus.evaluate(s, CENTER, subject=5)
        self.assertEqual(failed["status"], "failed")
        self.assertFalse(failed["can_release"])
        self.assertTrue(focus.evaluate(dict(s, af_priority_s="release"), CENTER, subject=5)["can_release"])
        self.assertTrue(focus.evaluate(dict(s, af="AF-C"), CENTER, subject=5)["can_release"])
        self.assertFalse(focus.evaluate(dict(s, af="AF-C", af_priority_c="focus"),
                                        CENTER, subject=5)["can_release"])
        dark = dict(scene_ev=1)
        aided = focus.evaluate(dark, CENTER, subject=2)
        self.assertTrue(aided["lamp"] and aided["focused"])
        self.assertFalse(focus.evaluate(dict(dark, af_light="OFF"), CENTER, subject=2)["focused"])
        self.assertFalse(focus.evaluate(dark, CENTER, subject=8)["focused"])
        self.assertFalse(focus.evaluate(dark, CENTER, subject=dict(distance=1, contrast=0))["focused"])

    def test_af_c_zone_and_wide_selection(self):
        near = dict(id="near", x=0.63, y=0.54, distance=1, contrast=0.3)
        center = dict(id="center", x=0.5, y=0.5, distance=3, contrast=0.7)
        remote = dict(id="far", x=0.92, y=0.1, distance=9, contrast=0.9)
        scene = dict(candidates=[near, center, remote])
        s = dict(focus_area="zone", af="AF-C")
        self.assertEqual(focus.evaluate(s, CENTER, subject=scene)["id"], "center")
        front = focus.evaluate(dict(s, af_c_set=4), CENTER, subject=scene)
        self.assertEqual(front["id"], "near")
        active = [cell for cell in front["frame"]["zones"] if cell.get("active")]
        self.assertEqual(len(active), 1)
        self.assertAlmostEqual(active[0]["x"], 0.5 + 2/13)
        self.assertEqual(focus.evaluate(dict(s, af_c_set=2), CENTER, subject=scene)["id"], "center")
        wide = focus.evaluate(dict(focus_area="wide"), CENTER, subject=scene)
        self.assertEqual(wide["id"], "far")
        self.assertEqual(wide["frame"]["x"], remote["x"])
        self.assertEqual(focus.evaluate(dict(af_face="ON"), CENTER,
                                        subject=dict(remote, face=True))["id"], "far")
        self.assertEqual(focus.evaluate({}, CENTER, subject=remote)["status"], "failed")
        self.assertEqual(focus.evaluate({}, CENTER, subject=dict(candidates=[]))["status"], "failed")
        json.dumps(wide, allow_nan=False)

    def test_tracking_delay_and_speed(self):
        s = dict(af="AF-C", af_c_set=1)
        first = focus.evaluate(s, CENTER, subject=dict(id="a", distance=2))
        prev = first
        for wait in (1, 2, 0):
            prev = focus.evaluate(s, CENTER, subject=dict(id="b", distance=5), previous=prev)
            self.assertEqual(prev["wait"], wait)
            self.assertEqual(prev["focus_m"], 2 if wait else 5)
        self.assertEqual(first["wait"], 0)
        self.assertEqual(prev["status"], "tracking")
        positions = []
        for speed in range(3):
            custom = dict(s, af_c_set=6, af_c_speed=speed)
            prev = focus.evaluate(custom, CENTER, subject=dict(id="a", distance=5), previous=first)
            positions.append(prev["focus_m"])
        self.assertLess(positions[0], positions[1])
        self.assertLess(positions[1], positions[2])
        self.assertEqual(positions[2], 5)

    def test_touch_and_recording(self):
        def tap(mode, af="AF-S", drive="still", **kw):
            return focus.touch(dict(af_touch=mode, af=af, drive=drive), CENTER, **kw)
        self.assertEqual(tap("OFF"), dict(action="none"))
        self.assertEqual(focus.touch(dict(su_touch_screen="OFF", af_touch="shoot"), CENTER),
                         dict(action="none"))
        self.assertEqual(tap("area"), dict(action="area", point=CENTER))
        for af, operation in (("AF-S", "lock"), ("AF-C", "track"), ("MF", "instant")):
            self.assertEqual(tap("af", af)["focus"], operation)
        self.assertEqual(tap("af", cancel=True)["action"], "af_off")
        self.assertTrue(tap("shoot", drive="cl")["burst"])
        self.assertEqual(tap("shoot", drive="movie")["action"], "record_start")
        self.assertEqual(tap("shoot", drive="movie", recording=True)["action"], "af")
        self.assertEqual(tap("shoot", drive="movie", zoomed=True)["action"], "af")
        self.assertEqual(tap("area", "AF-C", "movie")["focus"], "track")
        self.assertEqual(tap("area", "MF", zoomed=True)["focus"], "instant")
        self.assertEqual(focus.touch(dict(af_touch="shoot"), [0.9, 0.1], zoomed=True)["action"], "pan")


if __name__ == "__main__":
    unittest.main()
