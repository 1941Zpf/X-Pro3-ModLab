# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""No sample photos or firmware required. Fixtures below are miniature marker streams."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import aspect
import unittest

from aspect import QUALITY, audit, crop, profile, registry, select, step, trace
from capture import estimate, main_image, surface


def fragment(w, h, thumbnail=False):
    def mark(tag, payload):
        return bytes((255, tag)) + (len(payload) + 2).to_bytes(2, "big") + payload
    app = mark(225, fragment(80, 60)) if thumbnail else b""
    frame = bytes([8]) + h.to_bytes(2, "big") + w.to_bytes(2, "big") + bytes((1, 1, 17, 0))
    return (b"\xff\xd8" + app + mark(192, frame) + mark(218, bytes((1, 1, 0, 0, 63, 0)))
            + b"\x01\xff\xd9")


class PhotoTests(unittest.TestCase):
    def setUp(self):
        self.p = profile()

    def test_all_menu_paths_and_commit_keys(self):
        menus = registry(self.p)
        self.assertEqual([len(menus[x]) for x in ("still", "sports")], [21, 7])
        self.assertEqual([i["code"] for i in menus["still"] if i["ratio"] == "65:24"], [4, 11, 18])
        self.assertEqual({r["tier"] for r in menus["sports"]}, {"M"})
        for mode, rows in menus.items():
            for r in rows:
                with self.subTest(mode=mode, value=r["code"]):
                    after = step(self.p, mode, r["code"], 1)
                    self.assertEqual(after["tier"], r["tier"])
                    self.assertEqual(step(self.p, mode, after["code"], -1), r)
                    for q in QUALITY[:-1]:
                        request = dict(mode=mode, tier=r["tier"], ratio=r["ratio"], quality=q, target="body")
                        observed = trace(self.p, request, True)
                        self.assertEqual(audit(self.p, observed)["status"], "match")
                        self.assertEqual(observed["observed"]["stored_code"], r["code"])
        with self.assertRaises(ValueError):
            select(self.p, "sports", "L", "65:24")

    def test_expected_dimensions_independent_of_formula(self):
        for mode, tier, expected in (
            ("still", "L", ((6240,2304), (5200,4160), (4816,4128), (5504,4128))),
            ("still", "M", ((4160,1536), (3680,2944), (3360,2880), (3904,2928))),
            ("still", "S", ((3120,1152), (2560,2048), (2352,2016), (2752,2064))),
            ("sports", "M", ((4160,1536), (4160,3328), (3808,3264), (4416,3312))),
        ):
            for aspect, size in zip(self.p["added"], expected):
                self.assertEqual(select(self.p, mode, tier, aspect)["size"], list(size))
        self.assertEqual(select(self.p, "still", "L", "16:9")["size"], [6240,3512])
        self.assertEqual(select(self.p, "still", "M", "65:24")["xy"], [128,704])
        self.assertEqual(crop([800,600],"4:3",[32,8]), ([800,600],[0,0]))
        self.assertEqual(crop([101,64],"6:4",[8,4]), ([96,64],[2,0]))

    def test_mismatch_or_missing_never_promoted(self):
        req = dict(mode="still", tier="M", ratio="65:24", quality="NORMAL+RAW", target="session")
        data = trace(self.p, req, False)
        self.assertEqual(audit(self.p, data)["status"], "incomplete")
        data = trace(self.p, req, True)
        self.assertEqual(data["observed"]["stored_code"], 8)
        data["observed"]["confirmed_code"] = 8
        data["observed"]["return_play_key"] = None
        data["observed"]["raf_files"] = True
        self.assertEqual(set(audit(self.p, data)["conflicts"]), {"confirmed_code", "raf_files"})
        self.assertEqual(audit(self.p, data)["missing"], ["return_play_key"])
        data["request"]["quality"] = "RAW"
        with self.assertRaises(ValueError):
            audit(self.p, data)

    def test_custom_target_and_conflicts(self):
        p = dict(modes={"photo":{"Z":{"3:2":[6000,4000]}}}, codes={"Z":[91,0]},
                 native=["3:2"], added=["2:1"], alignment=[8,4])
        self.assertEqual(select(p,"photo","Z","2:1")["size"], [6000,3000])
        self.assertEqual(step(p,"photo",0,1)["code"], 91)
        p["codes"]["Z"][1] = 91
        with self.assertRaises(ValueError):
            registry(p)
        with self.assertRaises(ValueError):
            crop([8,4], "65:24", [16,16])

    def test_jpeg_scope(self):
        header = fragment(6240,2304,True)
        self.assertEqual(main_image(BytesIO(header))["size"], [6240,2304])
        self.assertFalse(main_image(BytesIO(header[:-2]+b"xy"))["ends_in_eoi"])
        for raw in (b"no", header[:10], header[:-4], fragment(0, 10), b"\xff\xd8\xff\xe0\x00\x01"):
            with self.assertRaises(ValueError):
                main_image(BytesIO(raw))

    def test_first_scan_component_identity(self):
        # A legal subset in a progressive first scan is sufficient.
        def stream(frame, scan):
            def mark(code, value):
                return bytes((255, code)) + (len(value)+2).to_bytes(2, "big") + bytes(value)
            h = [8, 0, 8, 0, 16, len(frame)] + [v for c in frame for v in (c, 17, 0)]
            s = [len(scan)] + [v for c in scan for v in (c, 0)] + [0, 0, 0]
            return BytesIO(b"\xff\xd8" + mark(194, h) + mark(218, s) + b"\x01\xff\xd9")
        self.assertEqual(main_image(stream([1,2,3],[2]))["components"], 3)
        for frame, scan in [([1],[2]), ([1,2,2],[1]), ([1,2],[1,1])]:
            with self.assertRaisesRegex(ValueError, "component"):
                main_image(stream(frame, scan))

    def test_per_file_cluster_rounding_and_policy(self):
        c = [(8192, 1024, 50)]
        # A small second file still occupies a full allocation unit.
        self.assertEqual(estimate("FINE+RAW", 1, 1025, c, "single")["estimated_groups"], 2)
        pair = c + [(4096, 1024, 40)]
        self.assertEqual(estimate("FINE+RAW", 1, 1025, pair, "backup")["estimated_groups"], 1)
        self.assertEqual(estimate("FINE+RAW", 1, 1025, pair, "split")["estimated_groups"], 4)
        self.assertEqual(estimate("NORMAL+RAW", 1, 1, [(4096, 1, 1)], "single")["estimated_groups"], 0)
        self.assertEqual(estimate("RAW", 0, 2048, c, "single")["estimated_groups"], 4)
        with self.assertRaises(ValueError):
            estimate("RAW", 300, 2000, c, "single")

    def test_demo_keeps_positive_and_negative_independent(self):
        report = StringIO()
        with redirect_stdout(report):
            self.assertEqual(aspect.main(["demo"]), 0)
        data = json.loads(report.getvalue())
        self.assertEqual(data["expected"]["return_half_press"], 11)
        self.assertEqual(data["positive"]["status"], "match")
        self.assertEqual(list(data["negative"]["conflicts"]), ["return_half_press"])

    def test_three_peak_thresholds(self):
        for n in range(1, 6):
            threshold = min(3, n) * 4096 + max(n-3, 0) * 2048
            for gap in (0, 1, 1024):
                result = estimate("FINE", 1800, 0, [(threshold-gap,1024,100)], "single", 3600)
                self.assertEqual(result["estimated_groups"], n - int(gap != 0))
        for data in [("FINE", 1800, 0, 1799), ("FINE+RAW", 1800, 1000, 3600)]:
            with self.assertRaises(ValueError):
                estimate(*data[:3], [(12000,1024,100)], "single", data[-1])

    def test_wrong_stride_within_bounds(self):
        result = surface(8192, 64, 2, 0, 32, 64, 128)
        self.assertTrue(result["within_bounds"])
        self.assertEqual(result["issues"], ["different_source_stride"])
        self.assertFalse(result["stride_matches_source"])

    def test_preview_rows_and_stride_units(self):
        self.assertTrue(surface(8192, 128, 2, 0, 64, 64)["within_bounds"])
        self.assertIn("before_buffer", surface(8192,128,2,-2,32,32)["issues"])
        self.assertIn("row_crossing", surface(8192,128,2,4,64,32)["issues"])
        self.assertIn("past_end", surface(8192,128,2,128,64,64)["issues"])
        self.assertIn("partial_pixel", surface(8192,128,2,1,32,32)["issues"])


if __name__ == "__main__":
    unittest.main()
