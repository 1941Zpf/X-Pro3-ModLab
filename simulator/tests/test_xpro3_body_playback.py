"""Standalone tests. Only synthetic Pillow images and virtual slot IDs."""

import json
import unittest

from PIL import Image, ImageChops

from emulator.xpro3_body import playback as pb
from emulator.xpro3_body.catalog import defaults, walk


def sample(width=120, height=80):
    image = Image.new("RGB", (width, height))
    image.putdata([(x % 256, (3 * y) % 256, (x + y * 7) % 256)
                   for y in range(height) for x in range(width)])
    return image


class Menus(unittest.TestCase):
    def setUp(self):
        self.tree = pb.fields() + pb.storage_fields()
        self.items = {f.key: f for f in walk(self.tree)}
        self.settings = defaults(self.tree)

    def test_catalog(self):
        self.assertEqual([t.title for t in self.tree], ["播放菜单", "保存数据设置", "连接设置"])
        self.assertEqual([len(t.children) for t in self.tree], [19, 9, 8])
        self.assertEqual(len(self.items), len(list(walk(self.tree))))
        self.assertEqual(json.loads(json.dumps(self.settings)), self.settings)
        self.assertEqual(self.items["policy"].values, ("single", "sequential", "backup", "split"))
        self.assertEqual(self.items["pb_rating"].values, tuple(range(6)))
        self.assertEqual(self.items["pb_print_count"].values, tuple(range(100)))
        for key, field in self.items.items():
            self.assertTrue(key == "policy" or key.startswith("pb_"), key)
            self.assertNotIn("format", key)
            self.assertIn(field.effect, {"group", "model", "action", "setting", "external"})
            if field.values:
                self.assertEqual(field.check(self.settings[key]), field.default)
                self.assertEqual(len(set(map(field.label, field.values))), len(field.values), key)
            for label in (field.title, field.note, *field.labels):
                self.assertNotRegex(label, "[:：;；]")
        self.assertTrue(all(s.startswith("https://fujifilm-dsc.com/zhs/manual/x-pro3/")
                            for s in pb.SOURCES))

    def test_connection_is_virtual_and_reset_is_scoped(self):
        for key in ("pb_pair", "pb_instax_print", "pb_pc_save", "pb_wireless",
                    "pb_connection_info", "pb_printer_pair", "pb_pc_info"):
            self.assertEqual(self.items[key].effect, "external")
            self.assertIsNone(pb.setup_patch(key))
        self.assertEqual(pb.setup_patch("pb_clear_credit"), dict(pb_author="", pb_owner=""))
        self.assertEqual(pb.setup_patch("pb_pc_forget"), {"pb_pc_target": "none"})
        self.assertEqual(pb.setup_patch("pb_unpair"), {"pb_target": "none"})
        patch = pb.setup_patch("pb_reset_wireless")
        self.assertEqual(patch["pb_bluetooth"], "OFF")
        self.assertEqual(patch["pb_target"], "none")
        self.assertFalse(patch.keys() & {"policy", "pb_usb_power", "pb_pc_mode", "pb_author"})
        self.assertTrue(all(self.settings[k] == v for k, v in patch.items()))
        self.assertTrue(pb.disabled("pb_ip", {}))
        self.assertFalse(pb.disabled("pb_ip", {"pb_ip_mode": "manual"}))
        self.assertEqual(pb.disabled("film", {}), "")

    def test_card_destinations(self):
        s = dict(self.settings, quality="NORMAL+RAW", pb_still_slot=2)
        self.assertEqual(pb.record_plan(s), ("J2", "R2"))
        self.assertEqual(pb.record_plan(s, first_full=True), ("J1", "R1"))
        self.assertEqual(pb.record_plan(dict(s, policy="single")), ("J1", "R1"))
        self.assertEqual(pb.record_plan(dict(s, policy="backup")), ("J1", "R1", "J2", "R2"))
        s["policy"] = "split"
        self.assertTrue(pb.disabled("pb_still_slot", s))
        self.assertEqual(pb.record_plan(s), ("R1", "J2"))
        self.assertEqual(pb.record_plan(dict(s, quality="FINE")), ("J1",))
        self.assertEqual(pb.record_plan(dict(s, quality="RAW"), first_full=True), ("R2",))
        self.assertEqual(pb.record_plan(dict(s, drive="movie", pb_movie_slot=2)), ("V2",))
        self.assertRaises(ValueError, pb.record_plan, {"policy": "other"})
        self.assertRaises(ValueError, pb.record_plan, {"quality": "unknown"})


class Editing(unittest.TestCase):
    def test_copy_ownership_and_input_modes(self):
        source = sample().convert("RGBA")
        source.info["comment"] = b"sample"
        before = source.tobytes()
        settings = defaults(pb.fields())
        initial = settings.copy()
        for op in ("pb_copy", "pb_rotate", "pb_zoom", "pb_crop", "pb_resize",
                   "pb_redeye", "pb_raw_preview", "pb_raw_save"):
            with self.subTest(op=op):
                result = pb.edit(source, op, settings)
                self.assertIsNot(result, source)
                self.assertEqual(result.mode, "RGB")
                self.assertNotIn("comment", result.info)
                result.putpixel((0, 0), (255, 255, 255))
                self.assertEqual(source.tobytes(), before)
                self.assertEqual(source.info["comment"], b"sample")
                self.assertEqual(settings, initial)
        for mode in ("RGB", "L", "P"):
            source = Image.new(mode, (3, 2))
            out = pb.edit(source, "copy", {})
            out.putpixel((0, 0), (255, 255, 255))
            self.assertNotEqual(out.tobytes(), source.convert("RGB").tobytes())

    def test_rotation_sign_and_roundtrip(self):
        source = sample(13, 8)
        right = pb.edit(source, "rotate", {})
        self.assertEqual(right.size, (8, 13))
        self.assertEqual(right.getpixel((7, 0)), source.getpixel((0, 0)))
        left = pb.edit(right, "pb_rotate", {"pb_angle": -90})
        self.assertEqual(left.tobytes(), source.tobytes())
        half = pb.edit(source, "rotate", {"pb_angle": 180})
        self.assertEqual(half.tobytes(), pb.edit(right, "rotate", {}).tobytes())

    def test_crop_and_zoom_are_distinct(self):
        source = sample(160, 80)
        self.assertEqual(pb.viewport(source.size, {}, crop=True), (50, 20, 110, 60))
        self.assertEqual(pb.edit(source, "zoom", {}).size, (80, 40))
        self.assertEqual(pb.edit(source, "crop", {}).size, (60, 40))
        self.assertEqual(pb.edit(source, "resize", {}).size, (80, 40))
        self.assertEqual(pb.edit(source, "pb_resize", {"pb_resize_percent": 25}).size, (40, 20))
        self.assertEqual(pb.edit(source, "pb_zoom", {"pb_crop_zoom": 1}).tobytes(), source.tobytes())
        self.assertEqual(pb.edit(source, "crop", {"pb_crop_x": -100, "pb_crop_y": -100}).tobytes(),
                         source.crop((0, 0, 60, 40)).tobytes())
        self.assertEqual(pb.edit(source, "crop", {"pb_crop_x": 100, "pb_crop_y": 100}).tobytes(),
                         source.crop((100, 40, 160, 80)).tobytes())
        for w, h in ((3, 2), (15, 250), (113, 13), (500, 500), (6240, 4160)):
            for z in pb.ZOOM_STEPS:
                for pan in (-100, -10, 0, 50, 100):
                    s = dict(pb_crop_zoom=z, pb_crop_x=pan, pb_crop_y=-pan)
                    x, y, a, b = pb.viewport((w, h), s, crop=True)
                    self.assertTrue(0 <= x < a <= w and 0 <= y < b <= h)
                    self.assertEqual((a - x) * 2, (b - y) * 3)

    def test_redeye_locality(self):
        source = Image.new("RGB", (96, 80), (130, 120, 100))
        source.paste((240, 12, 14), (20, 30, 23, 33))
        source.paste((245, 20, 20), (50, 20, 86, 55))
        out = pb.edit(source, "pb_redeye", {})
        self.assertEqual(out.getpixel((21, 31)), (13, 12, 14))
        self.assertEqual(ImageChops.difference(source, out).getbbox(), (20, 30, 23, 33))
        plain = Image.new("RGB", (30, 20), "gray")
        self.assertEqual(pb.edit(plain, "redeye", {}).tobytes(), plain.tobytes())

    def test_thumbnail_pages_selection_and_letterboxing(self):
        # The first page need not be loaded while showing the last page.
        last = Image.new("L", (40, 10), 123)
        album = [None] * 9 + [last, Image.new("RGB", (1, 90), "red")]
        page = pb.thumbnails(album, 9, count=9, size=(90, 90))
        self.assertEqual(page.mode, "RGB")
        self.assertEqual(page.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(page.getpixel((15, 3)), (0, 0, 0))
        self.assertEqual(page.getpixel((15, 15)), (123, 123, 123))
        self.assertEqual(page.getpixel((44, 15)), (255, 0, 0))
        self.assertEqual(page.getpixel((75, 75)), (0, 0, 0))
        many = pb.thumbnails([last] * 100, 99, count=100, size=(201, 201))
        self.assertEqual(many.getpixel((200, 200)), (255, 255, 255))
        self.assertEqual(last.size, (40, 10))
        self.assertRaises(ValueError, pb.thumbnails, [last], 0, count=4)
        self.assertRaises(ValueError, pb.thumbnails, [last], 1)
        self.assertRaises(ValueError, pb.thumbnails, [last], 0, size=(5, 5))

    def test_reject_bad_inputs(self):
        for op, s in (("delete", {}), ("rotate", {"pb_angle": 45}),
                      ("crop", {"pb_crop_zoom": True}), ("zoom", {"pb_crop_x": 200}),
                      ("resize", {"pb_resize_percent": 500}), ("raw", {"pb_raw_ev": 100})):
            self.assertRaises(ValueError, pb.edit, sample(), op, s)
        self.assertRaises(ValueError, pb.edit, object(), "copy", {})
        self.assertRaises(ValueError, pb.edit, Image.new("L", (1, 1)), "resize", {})
        self.assertRaises(ValueError, pb.edit, Image.new("L", (2, 5)), "crop", {})


class Development(unittest.TestCase):
    def setUp(self):
        self.image = sample()
        self.settings = defaults(pb.fields())

    def test_reflect_snapshot_preserves_live_settings(self):
        shot = dict(size="M 1:1", quality="NORMAL+RAW", film="ACROS+R", ev=5, wb="K",
                    kelvin=5170, wb_r=-6, wb_b=2, iq_warm=-17, iq_green=14, grain="WEAK",
                    iq_grain_size="LARGE", iq_space="Adobe RGB", drive="hdr", drv_hdr=400)
        snapshot = shot.copy()
        patch = pb.raw_from_shot(shot)
        self.assertEqual(shot, snapshot)
        self.assertTrue(all(k.startswith("pb_raw_") for k in patch))
        self.assertEqual(patch["pb_raw_ev"], 0)
        self.assertEqual(patch["pb_raw_quality"], "NORMAL")
        self.assertEqual(patch["pb_raw_type"], "JPEG")
        live = dict(self.settings, film="Velvia", ev=-2)
        recipe = pb.raw_recipe({**live, **patch})
        self.assertEqual((live["film"], live["ev"]), ("Velvia", -2))
        self.assertEqual((recipe["tier"], recipe["ratio"]), ("M", "1:1"))
        for k in shot.keys() - {"quality", "ev", "drive"}:
            self.assertEqual(recipe[k], shot[k], k)
        fallback = pb.raw_from_shot({"tier": "S", "ratio": "16:9", "quality": "RAW", "drv_hdr": 200})
        self.assertEqual(fallback["pb_raw_size"], "S 16:9")
        self.assertEqual(fallback["pb_raw_hdr"], "OFF")
        self.assertEqual(fallback["pb_raw_quality"], "FINE")

    def test_unchanged_baseline_and_thumbnail_sizes(self):
        self.assertEqual(pb.edit(self.image, "raw", {}).tobytes(), self.image.tobytes())
        for size, expected in (("S 3:2", (60, 40)), ("L 1:1", (80, 80)),
                               ("S 16:9", (60, 34)), ("M 3:2", (85, 57))):
            out = pb.edit(self.image, "pb_raw_preview", {"pb_raw_size": size})
            self.assertEqual(out.size, expected)
        s = dict(pb_raw_type="TIFF", pb_raw_quality="NORMAL", pb_raw_size="S 1:1")
        self.assertTrue(pb.disabled("pb_raw_quality", s))
        self.assertTrue(pb.disabled("pb_raw_size", s))
        self.assertEqual(pb.edit(self.image, "pb_raw_save", s).size, self.image.size)

    def test_all_film_choices_and_tint(self):
        film = next(f for f in walk(pb.fields()) if f.key == "pb_raw_film")
        self.assertEqual(len(film.values), 17)
        outputs = set()
        for name in film.values:
            s = {"pb_raw_film": name}
            out = pb.edit(self.image, "raw", s)
            outputs.add(out.tobytes())
            mono = name.startswith(("MONOCHROME", "ACROS"))
            self.assertEqual(bool(pb.disabled("pb_raw_warm", s)), not mono)
            self.assertEqual(bool(pb.disabled("pb_raw_blue", s)), mono or name == "SEPIA")
            if mono:
                r, g, b = out.split()
                self.assertEqual(r.tobytes(), g.tobytes())
                self.assertEqual(g.tobytes(), b.tobytes())
        self.assertEqual(len(outputs), len(film.values))
        neutral = Image.new("RGB", (6, 4), (128, 128, 128))
        r, g, b = pb.edit(neutral, "raw", dict(pb_raw_film="ACROS", pb_raw_warm=10)).getpixel((0, 0))
        self.assertTrue(r > g > b)

    def test_push_pull_white_balance_and_priority(self):
        source = Image.new("RGB", (12, 8), (96, 96, 96))
        for step in (-6, -3, 0, 3, 6, 9):
            out = pb.edit(source, "raw", {"pb_raw_ev": step})
            gain = ((out.getpixel((0, 0))[0] / 255 + 0.055) / (96 / 255 + 0.055)) ** 2.4
            self.assertAlmostEqual(gain / 2 ** (step / 3), 1, delta=0.03)
        for wb in ("AUTO", "K"):
            s = {"pb_raw_wb": wb, "pb_raw_kelvin": 2500}
            self.assertEqual(bool(pb.disabled("pb_raw_kelvin", s)), wb != "K")
            red, _, blue = pb.edit(source, "raw", s).getpixel((0, 0))
            self.assertEqual(red < blue, wb == "K")
        s = dict(pb_raw_priority="WEAK", pb_raw_dynamic="DR400", pb_raw_shadow=-1, pb_raw_highlight=2)
        self.assertTrue(pb.disabled("pb_raw_dynamic", s))
        self.assertTrue(pb.disabled("pb_raw_shadow", s))
        self.assertEqual(pb.edit(self.image, "raw", s).tobytes(),
                         pb.edit(self.image, "raw", {"pb_raw_priority": "WEAK"}).tobytes())
        self.assertEqual(s["pb_raw_shadow"], -1)

    def test_preview_matches_save_and_each_effect_changes_pixels(self):
        before = self.image.tobytes()
        for name, value in (("grain", "WEAK"), ("sharp", -4), ("sharp", 4),
                            ("chrome", "STRONG"), ("blue", "WEAK"), ("colour", 3),
                            ("clarity", 5), ("clarity", -5), ("noise", -4), ("noise", 4),
                            ("lmo", "ON"), ("dynamic", "DR400"), ("shadow", 2),
                            ("highlight", -2), ("hdr", "PLUS"), ("wb_r", -4), ("wb_b", 4)):
            with self.subTest(effect=name, value=value):
                s = {"pb_raw_" + name: value}
                preview = pb.edit(self.image, "pb_raw_preview", s)
                saved = pb.edit(self.image, "pb_raw_save", s)
                self.assertTrue(preview.tobytes() != before)
                self.assertIsNot(preview, saved)
                self.assertEqual(preview.tobytes(), saved.tobytes())
        s = dict(pb_raw_grain="STRONG", pb_raw_grain_size="LARGE")
        grain = pb.edit(self.image, "raw", s)
        self.assertEqual(grain.tobytes(), pb.edit(self.image, "raw", s).tobytes())
        self.assertTrue(grain.tobytes() != pb.edit(self.image, "raw", {"pb_raw_grain": "STRONG"}).tobytes())
        self.assertEqual(self.image.tobytes(), before)


if __name__ == "__main__":
    unittest.main()
