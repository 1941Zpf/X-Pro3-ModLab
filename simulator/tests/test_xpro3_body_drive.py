"""Only the local shooting menu, virtual scheduler and in-memory RGB arithmetic."""
import json
import unittest
from itertools import islice, product

from PIL import Image

from emulator.xpro3_body import drive
from emulator.xpro3_body.catalog import Field, branch, defaults, walk
from emulator.xpro3_sim.config import DRIVES, FILMS, ISO, STOPS, VALUES


MENU = drive.fields()
ALL = (drive.drive_field(), *MENU)
FIELDS = {node.key: node for node in walk(ALL)}
DEFAULTS = defaults(ALL)


def frames(mode="still", **settings):
    return drive.plan(dict(drive=mode, **settings))


def offsets(rows):
    return [row["bias"] for row in rows]


def times(rows):
    return [row["delay_ms"] for row in rows]


class DriveMenuTest(unittest.TestCase):
    def test_catalogue(self):
        self.assertIsInstance(MENU, tuple)
        self.assertEqual(len(MENU), 17)
        self.assertNotIn("drive", defaults(MENU))
        self.assertEqual(len(FIELDS), len(tuple(walk(ALL))))
        self.assertEqual(FIELDS["drive"].default, "still")
        self.assertLessEqual(set(DRIVES), set(FIELDS["drive"].values))
        for name in ("shutter", "timer", "meter", "filter", "burst", "bkt"):
            self.assertLessEqual(set(VALUES[name]), set(FIELDS[name].values))
        self.assertEqual(len(FIELDS["shutter"].values), 6)
        self.assertEqual(len(FIELDS["filter"].values), 13)
        for slot in (1, 2, 3):
            self.assertEqual(FIELDS[f"drv_film{slot}"].values, FILMS)
        self.assertTrue(all(f.kind in ("group", "choice") for f in FIELDS.values()))
        for f in FIELDS.values():
            self.assertFalse(set("：；:;") & set(f.title + f.note + "".join(f.labels)), f.key)
            if f.values:
                self.assertEqual(f.check(f.default), f.default)
                self.assertTrue(f.label(f.default))

    def test_menu_validation(self):
        for values in ((1, 1.0), (True, 2), (0, float("nan")), (1, float("inf"))):
            with self.assertRaises(ValueError):
                Field("count", "张数", values)
        with self.assertRaises(ValueError):
            Field("count", "张数", (1, 2), 3)
        with self.assertRaises(ValueError):
            Field("count", "张数", (1, 2), labels=("单张",))
        with self.assertRaises(ValueError):
            branch("empty", "空菜单", ())
        for invalid in (False, "2", -1):
            with self.assertRaises(ValueError):
                FIELDS["timer"].check(invalid)

    def test_each_drive_is_pure_and_serializable(self):
        for name in FIELDS["drive"].values:
            with self.subTest(name=name):
                s = dict(DEFAULTS, drive=name)
                before = s.copy()
                rows = drive.plan(s)
                self.assertEqual(s, before)
                self.assertEqual(rows, list(drive.iter_plan(s)))
                self.assertEqual(rows, json.loads(json.dumps(rows, allow_nan=False)))
                self.assertEqual(bool(rows), name != "movie")
                self.assertEqual(times(rows), sorted(times(rows)))
                self.assertEqual(len({id(r["changes"]) for r in rows}), len(rows))
                for row in rows:
                    self.assertIsInstance(row["changes"], dict)
                    self.assertIsInstance(row["bias"], float)
                    self.assertIsInstance(row["delay_ms"], int)
                    self.assertGreaterEqual(row["delay_ms"], 0)
                    self.assertIn(row["changes"].get("drive", name), FIELDS["drive"].values)
        with self.assertRaises(ValueError):
            frames("bogus")

    def test_combined_controls(self):
        keys = ("drive", "shutter", "timer", "drv_interval", "drv_pre", "drv_sports")
        for combo in product(*(FIELDS[k].values for k in keys)):
            settings = dict(DEFAULTS, **dict(zip(keys, combo)))
            rows = drive.plan(settings)
            self.assertEqual(bool(rows), settings["drive"] != "movie", combo)
            self.assertEqual(times(rows), sorted(times(rows)), combo)
            for row in rows:
                p = {**settings, **row["changes"]}
                if row.get("pre"):
                    self.assertEqual(drive.effective_shutter(p), "ES", combo)
                    self.assertLess(row["sample_ms"], 0, combo)
                    self.assertNotIn("interval", row, combo)
                if p["drive"] == "sports":
                    self.assertEqual(p["tier"], "M", combo)
                    self.assertNotEqual(drive.effective_shutter(p), "ES", combo)
                if "interval" in row:
                    self.assertNotIn(settings["drive"], ("multiple", "movie"), combo)
                    self.assertEqual(p["timer"], 0, combo)

    def test_auto_iso_slots_and_limits(self):
        self.assertEqual(FIELDS["iso_auto"].values, (1, 2, 3))
        for slot, high in enumerate((800, 1600, 3200), 1):
            self.assertEqual(drive.iso_limits(dict(DEFAULTS, iso_auto=slot)), (160, high, 60))
            self.assertEqual(FIELDS[f"auto_max{slot}"].values, tuple(n for n in ISO[1:] if n >= 400))
            self.assertEqual(FIELDS[f"auto_min{slot}"].values[-1], 12800)
            speeds = FIELDS[f"auto_speed{slot}"].values
            self.assertEqual((speeds[0], min(speeds[1:]), max(speeds[1:])), ("AUTO", 4, 500))
            self.assertEqual(speeds[1:], tuple(n for n in STOPS[1:] if 4 <= n <= 500))
        s = dict(DEFAULTS, auto_min2=6400, auto_speed2="AUTO", focal=35, iso_auto=2)
        self.assertEqual(drive.iso_limits(s), (1600, 1600, 35))
        self.assertEqual(s["auto_min2"], 6400)
        with self.assertRaises(ValueError):
            drive.iso_limits(dict(iso_auto=0))

    def test_shutter_and_restrictions(self):
        for kind, answers in (
                ("MS", ("MS", "MS", "MS")), ("ES", ("ES", "ES", "ES")),
                ("EFCS+MS+ES", ("EFCS", "MS", "ES")), ("MS+ES", ("MS", "MS", "ES"))):
            self.assertEqual(tuple(drive.effective_shutter({"shutter": kind}, speed)
                                   for speed in (2000, 8000, 10000)), answers)
        self.assertEqual(frames("es_burst", iso=80)[0]["changes"]["iso"], 160)
        self.assertEqual(frames("hdr", iso=51200)[0]["changes"]["iso"], 12800)
        self.assertTrue(drive.disabled("meter", {"af_face": "ON"}))
        self.assertEqual(frames(af_face="ON", meter="spot")[0]["changes"]["meter"], "multi")
        self.assertFalse(drive.disabled("meter", {}))
        self.assertTrue(drive.disabled("drv_flicker", {"drive": "movie"}))
        self.assertTrue(drive.disabled("drv_flicker", {"drive": "es_crop"}))
        self.assertTrue(drive.disabled("drv_focus_a", {}))
        self.assertTrue(drive.disabled("drv_focus_step", {"drv_focus_mode": "AUTO"}))

    def test_sports_and_adapter(self):
        self.assertEqual(frames(drv_sports="ON")[0]["changes"], {"drive": "sports", "tier": "M"})
        self.assertEqual(frames("sports", shutter="ES")[0]["changes"]["shutter"], "MS")
        for shutter in ("ES", "MS+ES", "EFCS+MS+ES"):
            self.assertTrue(drive.disabled("drv_sports", {"shutter": shutter}))
            self.assertNotIn("tier", frames(drv_sports="ON", shutter=shutter)[0]["changes"])
        s = dict(DEFAULTS, drv_lens=2, drv_lens2_focal=58, drv_lens4_focal=19)
        self.assertEqual(drive.plan(s)[0]["changes"]["focal"], 58)
        self.assertEqual(drive.plan(dict(s, drv_lens=4))[0]["changes"]["focal"], 19)


class DriveTimingTest(unittest.TestCase):
    def test_timer_and_lifecycle(self):
        s = dict(timer=10)
        self.assertEqual(times(drive.plan(s)), [10000])
        self.assertEqual(drive.plan(s)[0]["changes"]["timer"], 0)
        self.assertEqual(drive.after_capture(s), {"timer": 0})
        self.assertNotIn("timer", drive.after_capture(dict(s, drv_save_timer="ON"), power_off=True))
        self.assertEqual(drive.after_capture(s, power_off=True)["timer"], 0)
        self.assertEqual(times(frames("burst", burst=3, timer=2)), [2000, 2091, 2182])
        self.assertEqual(frames("movie", timer=2), [])

    def test_burst_rate_coverage_and_flicker(self):
        rates = set()
        for name in ("burst", "es_burst", "es_crop", "cl"):
            key = f"drv_{name}_fps"
            for fps in FIELDS[key].values:
                rows = frames(name, burst=30, **{key: fps})
                rates.add(fps)
                self.assertEqual(times(rows), [round(k * 1000 / fps) for k in range(30)])
        self.assertEqual(rates, set(range(1, 31)))
        self.assertEqual(times(frames("cl", drv_cl_fps=2.5)), [0, 400, 800])
        self.assertEqual(times(frames("burst", shutter="ES")), [0, 100, 200])
        self.assertEqual(times(frames("burst", speed=2)), [0, 500, 1000])
        self.assertEqual(times(frames("burst", drv_flicker="all")), [10, 111, 212])
        self.assertEqual(times(frames("burst", drv_flicker="first")), [10, 101, 192])
        self.assertEqual(times(frames("es_crop", drv_flicker="all")), [0, 50, 100])

    def test_pre_shot_keeps_the_cached_sample_order(self):
        rows = frames("es_crop", drv_pre="ON", drv_half_ms=125, burst=2)
        self.assertEqual(times(rows), [0, 0, 0, 50])
        self.assertEqual([r["sample_ms"] for r in rows if r["pre"]], [-100, -50])
        self.assertTrue(all(row["changes"] == dict(tier="M", shutter="ES") for row in rows))
        self.assertEqual(len(frames("es_burst", drv_pre="ON", drv_half_ms=0)), 3)
        self.assertEqual(len(frames("es_crop", drv_pre="ON", drv_half_ms=5000)), 13)
        for name in ("cl", "still", "burst"):
            self.assertTrue(drive.disabled("drv_pre", {"drive": name}))
        self.assertFalse(drive.disabled("drv_pre", {"drive": "burst", "shutter": "ES"}))

    def test_interval_one_frame_per_release(self):
        s = dict(drv_interval="ON", drive="es_crop", drv_pre="ON", burst=8, timer=10,
                 drv_interval_count=4, drv_start_m=2, drv_interval_m=1, drv_interval_s=3)
        rows = drive.plan(s)
        self.assertEqual(times(rows), [120000, 183000, 246000, 309000])
        self.assertEqual([r["exposure_id"] for r in rows], [1, 2, 3, 4])
        self.assertFalse(any(r["pre"] for r in rows))
        self.assertEqual(drive.after_capture(s)["drv_interval"], "OFF")
        self.assertTrue(drive.disabled("drv_interval", dict(s, speed_dial="B")))
        self.assertEqual(times(frames(drv_interval="ON", speed="B")), [0])
        self.assertEqual(times(frames(drv_interval="ON", speed=0.1, dials={"speed": "B"})), [0])
        self.assertEqual(len(drive.plan(dict(s, drive="multiple"))), 1)
        self.assertEqual(times(frames(drv_interval="ON", drv_interval_s=0)), [0, 1000, 2000])
        self.assertEqual(times(frames(drv_interval="ON", speed=0.25)), [0, 4000, 8000])

    def test_daily_interval_uses_elapsed_hours(self):
        day = FIELDS["drv_interval_h"].check(24)
        rows = frames(drv_interval="ON", drv_interval_h=day, drv_interval_s=0,
                      drv_interval_count=3, drv_start_m=1)
        self.assertEqual(times(rows), [60_000, 86_460_000, 172_860_000])

    def test_interval_capacity_and_smoothing(self):
        s = dict(drv_interval="ON", drv_interval_count="∞", drv_smooth="ON")
        self.assertTrue(drive.plan(s)[0]["until_full"])
        self.assertEqual(len(drive.plan(dict(s, drv_remaining=6))), 6)
        self.assertEqual(drive.plan(dict(s, drv_remaining=0)), [])
        self.assertEqual(drive.interval_ev(s, None, 12), 12)
        self.assertEqual(drive.interval_ev(s, 8, 12), 10)
        manual = dict(s, aperture=2, speed=250, iso=160)
        self.assertEqual(drive.interval_ev(manual, 8, 12), 12)
        self.assertFalse(drive.plan(manual)[0]["smooth"])
        self.assertTrue(drive.plan(dict(manual, iso="AUTO"))[0]["smooth"])
        rows = drive.iter_plan(dict(s, drv_remaining=1000000))
        self.assertEqual(times(list(islice(rows, 4))), [0, 1000, 2000, 3000])

    def test_interval_capacity_counts_pictures(self):
        s = dict(drv_interval="ON", drv_interval_count="∞", drv_remaining=4)
        for mode, physical in (("film_bkt", 2), ("hdr", 12), ("ae_bkt", 4), ("still", 4)):
            rows = frames(mode, **s)
            self.assertEqual(sum(r["save"] for r in rows), 4)
            self.assertEqual(len(set(r["exposure_id"] for r in rows)), physical)
            self.assertTrue(rows[-1]["save"])

    def test_interval_smoothing_preserves_deliberate_offsets(self):
        for mode in ("hdr", "ae_bkt", "iso_bkt"):
            s = dict(drive=mode, drv_interval="ON", drv_smooth="ON", drv_interval_count=2)
            rows = drive.plan(s)
            value = None
            for i, row in enumerate(rows):
                actual = row["bias"] + (0.0 if i < 3 else 1.0)
                value = drive.interval_ev({**s, **row["changes"]}, value, actual)
                change = 0.0 if i < 3 else 1 - 0.5 ** (i - 2)
                self.assertAlmostEqual(value, row["bias"] + change)

    def test_integration_time_matters_for_slow_brackets(self):
        rows = frames("ae_bkt", speed=1, drv_ae_order="0+-", bkt=6)
        self.assertEqual(times(rows), [0, 1000, 5000])
        self.assertEqual(times(frames("hdr", speed=1)), [0, 1000, 1250])
        self.assertEqual(times(frames("iso_bkt", speed=1)), [0, 0, 0])
        one = frames("ae_bkt", speed=1, drv_ae_order="0+-", drv_ae_release="single",
                     bkt=6, drv_interval="ON", drv_interval_count=4)
        self.assertEqual(times(one), [0, 1000, 5000, 6000])


class BracketTest(unittest.TestCase):
    def test_ae_exposure_order_and_step(self):
        self.assertEqual(offsets(frames("ae_bkt", bkt=2)), [0, -2/3, 2/3])
        for order, expected in (
            ("0-+", [0, -1, 1, -2, 2]), ("0+-", [0, 1, -1, 2, -2]),
            ("-0+", [-2, -1, 0, 1, 2]), ("+0-", [2, 1, 0, -1, -2]),
        ):
            rows = frames("ae_bkt", drv_ae_frames=5, drv_ae_order=order)
            self.assertEqual(offsets(rows), expected)
        self.assertEqual(offsets(frames("ae_bkt", drv_ae_frames="+2", drv_ae_order="+0-")), [1, 0])
        for count in FIELDS["drv_ae_frames"].values:
            self.assertEqual(len(frames("ae_bkt", drv_ae_frames=count, bkt=9)), abs(int(count)))

    def test_one_sided_two_and_three_shot_ae(self):
        for key, biases in (("-2", [0, -1]), ("+2", [0, 1]), ("-3", [0, -1, -2]), ("+3", [0, 1, 2])):
            s = dict(drive="ae_bkt", drv_ae_frames=key)
            self.assertEqual(offsets(drive.plan(s)), biases)
            self.assertEqual(offsets(drive.plan(dict(s, drv_ae_order="-0+"))), sorted(biases))
            s["drv_ae_release"] = "single"
            for bias in biases:
                self.assertEqual(offsets(drive.plan(s)), [bias])
                s.update(drive.after_capture(s))
            self.assertEqual(s["drv_ae_index"], 0)

    def test_ae_single_and_interval_advance(self):
        s = dict(drive="ae_bkt", drv_ae_release="single", bkt=6)
        history = []
        for _ in range(4):
            history.extend(offsets(drive.plan(s)))
            s.update(drive.after_capture(s))
        self.assertEqual(history, [0, -2, 2, 0])
        s.update(drv_interval="ON", drv_interval_count=4)
        self.assertEqual(offsets(drive.plan(s)), [-2, 2, 0, -2])
        self.assertEqual(drive.after_capture(s)["drv_ae_index"], 2)

    def test_iso_wb_film_are_copies(self):
        for mode in ("iso_bkt", "wb_bkt", "film_bkt"):
            rows = frames(mode, timer=2)
            self.assertEqual(times(rows), [2000] * 3)
            self.assertEqual([r["copy"] for r in rows], [1, 2, 3])
            self.assertEqual({r["exposure_id"] for r in rows}, {1})
        self.assertEqual(offsets(frames("iso_bkt", bkt=1)), [0, -1/3, 1/3])
        self.assertEqual(offsets(frames("iso_bkt", drv_iso_step=2)), [0, -2/3, 2/3])
        rows = frames("wb_bkt", wb_r=8, drv_wb_step=3)
        self.assertEqual([r["changes"]["wb_r"] for r in rows], [8, 5, 9])
        rows = frames("film_bkt", drv_film1=FILMS[-1], drv_film3=FILMS[0])
        self.assertEqual([r["changes"]["film"] for r in rows], [FILMS[-1], FILMS[1], FILMS[0]])
        rows = frames("film_bkt", drv_interval="ON", drv_interval_count=2)
        self.assertEqual([r["exposure_id"] for r in rows], [1, 1, 1, 2, 2, 2])

    def test_dynamic_range_bracket(self):
        rows = frames("dr_bkt", iso=160)
        self.assertEqual([r["changes"]["dynamic"] for r in rows], ["DR100", "DR200", "DR400"])
        self.assertTrue(all("drive" not in row["changes"] for row in rows))
        self.assertEqual([r["exposure_id"] for r in rows], [1, 2, 3])
        self.assertTrue(all(r["changes"]["iso"] == 640 for r in rows))
        row = frames("dr_bkt", iso="AUTO", iso_auto=2, auto_max2=400)[0]
        self.assertEqual((row["changes"]["auto_min2"], row["changes"]["auto_max2"]), (640, 640))
        self.assertEqual(frames("dr_bkt", iso=3200)[0]["changes"]["iso"], 3200)

    def test_focus_manual_stop_and_automatic_endpoints(self):
        rows = frames("focus_bkt", distance=1, drv_focus_frames=999, drv_focus_interval=2)
        distances = [r["changes"]["distance"] for r in rows]
        self.assertTrue(all(r["changes"]["af"] == "MF" for r in rows))
        self.assertEqual((distances[0], distances[-1]), (1, 1000))
        self.assertEqual(distances, sorted(set(distances)))
        self.assertLess(len(rows), 999)
        self.assertEqual(times(rows), [2000 * k for k in range(len(rows))])
        self.assertEqual(len(frames("focus_bkt", distance=1000)), 1)
        auto = dict(drv_focus_mode="AUTO", drv_focus_a=2, drv_focus_b=0.5)
        seq = frames("focus_bkt", **auto)
        self.assertEqual(seq[0]["changes"]["distance"], 0.5)
        self.assertEqual(seq[-1]["changes"]["distance"], 2)
        self.assertLess(len(seq), len(frames("focus_bkt", aperture=1.4, **auto)))
        self.assertEqual(len(frames("focus_bkt", **dict(auto, drv_focus_a=0.5))), 1)


class RenderingTest(unittest.TestCase):
    def test_mount_shading_corners_and_neutral_center(self):
        original = Image.new("RGB", (155, 155), (96, 96, 96))
        self.assertIs(drive.apply_mount(original, {}), original)
        settings = dict(drv_lens=2, drv_lens2_tl_r=9, drv_lens2_br_b=-9, drv_lens4_vignette=5)
        out = drive.apply_mount(original, settings)
        self.assertGreater(out.getpixel((0, 0))[0], 96)
        self.assertLess(out.getpixel((154, 154))[2], 96)
        self.assertEqual(out.getpixel((77, 77)), (96, 96, 96))
        bright = drive.apply_mount(original, dict(settings, drv_lens=4))
        self.assertGreater(bright.getpixel((0, 0))[1], 180)
        self.assertEqual(original.getpixel((0, 0)), (96, 96, 96))

    def test_mount_distortion_corrects_straight_lines(self):
        ramp = Image.linear_gradient("L").convert("RGB")
        outputs = [drive.apply_mount(ramp, dict(drv_lens=1, drv_lens1_distortion=d))
                   for d in (-3, 0, 3)]
        self.assertTrue(all(img.size == ramp.size for img in outputs))
        self.assertEqual(len({img.tobytes() for img in outputs}), 3)

    def test_hdr_exposures_yield_one_result(self):
        for strength, step in (("AUTO", 2), (200, 1), (400, 2), (800, 3), ("PLUS", 4)):
            rows = frames("hdr", drv_hdr=strength)
            self.assertEqual(offsets(rows), [0, -step, step])
            self.assertEqual([r["save"] for r in rows], [False, False, True])
            self.assertEqual({r["merge"] for r in rows}, {"hdr"})
        base = Image.new("L", (3, 1))
        base.putdata([0, 128, 255])
        rgb = drive.compose([base, Image.new("L", base.size, 80), Image.new("L", base.size, 160)], "hdr")
        self.assertGreater(rgb.getpixel((0, 0))[0], 0)
        self.assertEqual(rgb.getpixel((1, 0))[0], 128)
        self.assertLess(rgb.getpixel((2, 0))[0], 255)

    def test_multi_one_exposure_per_release(self):
        s = dict(drive="multiple", drv_multi_frames=9, drv_multi="dark")
        for i in range(1, 10):
            row, = drive.plan(s)
            self.assertEqual((row["layer"], row["merge"], row["save"]), (i, "dark", i == 9))
            s.update(drive.after_capture(s))
        self.assertEqual(s["drv_multi_index"], 0)

    def test_multi_modes_and_limits(self):
        images = [Image.new("RGB", (3, 135), color) for color in ((220, 20, 50), (60, 230, 10))]
        for mode, color in (("add", (255, 250, 60)), ("average", (140, 125, 30)),
                            ("bright", (220, 230, 50)), ("dark", (60, 20, 10))):
            self.assertEqual(drive.compose(images, mode).getpixel((2, 134)), color)
        self.assertEqual(images[0].getpixel((0, 0)), (220, 20, 50))
        for bad, mode in ((images * 5, "average"), (images, "hdr"), ([], "add"),
                          (images, "bad"), ([*images, Image.new("RGB", (1, 1))], "bright")):
            with self.assertRaises(ValueError):
                drive.compose(bad, mode)

    def test_all_filters_and_partial_colors(self):
        colors = {"red": (255, 0, 0), "orange": (255, 128, 0), "yellow": (255, 255, 0),
                  "green": (0, 255, 0), "blue": (0, 0, 255), "purple": (255, 0, 255)}
        strip = Image.new("RGB", (6, 1))
        strip.putdata(list(colors.values()))
        scene = strip.resize((60, 60), Image.Resampling.NEAREST)
        before = scene.tobytes()
        rendered = set()
        for effect in FIELDS["filter"].values:
            row, = frames("filter", filter=effect)
            result = drive.apply_filter(scene, row["filter"])
            self.assertEqual(result.size, scene.size)
            self.assertEqual(result.mode, "RGB")
            rendered.add(result.tobytes())
            if effect in colors:
                for i, (name, color) in enumerate(colors.items()):
                    pixel = result.getpixel((10 * i + 5, 20))
                    if name == effect:
                        self.assertEqual(pixel, color)
                    else:
                        self.assertEqual(len(set(pixel)), 1)
        self.assertEqual(scene.tobytes(), before)
        self.assertEqual(len(rendered), 13)


if __name__ == "__main__":
    unittest.main()
