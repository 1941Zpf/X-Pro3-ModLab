# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""只对内存中的数学样本做回归。运行 python -B scripts/test_colour.py。"""

from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
import io
import json
import unittest

import colour


class GridTests(unittest.TestCase):
    def test_multiaffine_function_on_different_domains(self):
        # 每个变量最高一次，三线性插值应精确重现。按独立三层循环给出真值。
        def f(x, y, z):
            return x + 3*y + 5*z, 5*x*y + 3*y*z + z*x, x*y*z

        axis = (3, 7, 13)
        nodes = tuple(f(x-3, y-3, z-3) for z in axis for y in axis for x in axis)
        source = colour.Cube(axis, 1000, nodes)
        target = (-9, -7, -6, -1, 2)
        mapped = [Fraction(10 * (u + 9), 11) for u in target]
        expected = [tuple(3*v for v in f(x, y, z))
                    for z in mapped for y in mapped for x in mapped]
        self.assertEqual(list(colour.samples(source, target, 3000)), expected)

    def test_only_round_at_the_end(self):
        # 唯一非零角权重为 1/8。逐轴取整会错误地把第一分量变成 1。
        src = colour.Cube((0, 2), 7, ((0, 0, 0),) * 7 + ((1, 4, 7),))
        dst = colour.resample(src, (10, 11, 12), 7)
        self.assertEqual(dst.nodes[13], (0, 1, 1))
        self.assertEqual(dst.nodes[0], (0, 0, 0))
        self.assertEqual(dst.nodes[-1], (1, 4, 7))

    def test_last_short_interval_and_extrapolation(self):
        axis = (0, 4, 8, 11)
        self.assertEqual(colour.bracket(axis, 10), ((2, 1), (3, 2)))
        self.assertEqual(colour.bracket(axis, 11), ((2, 0), (3, 1)))
        for q in (-1, 12):
            with self.assertRaises(ValueError):
                colour.bracket(axis, q)

    def test_padding_by_position_and_reserved_component(self):
        rows = [(0, 0, 0, 0)] * 27
        rows[1] = (3, 1, 4, 0)
        rows[13] = (7, 5, 9, 0)
        cube = colour.unpad((0, 1), 9, rows)
        self.assertEqual(cube.nodes, ((0, 0, 0), (3, 1, 4)) + ((0, 0, 0),)*5 + ((7, 5, 9),))
        for i in (2, 6, 18, 26):
            bad = rows.copy()
            bad[i] = (0, 1, 0, 0)
            with self.assertRaisesRegex(ValueError, "填充"):
                colour.unpad((0, 1), 9, bad)
        with self.assertRaises(ValueError):
            colour.unpad((0, 1), 9, rows[:-1])
        rows[0] = (0, 0, 0, 1)
        with self.assertRaisesRegex(ValueError, "第四"):
            colour.unpad((0, 1), 9, rows)

    def test_invalid_grid(self):
        for axis in ((), (0,), (1, 1), (0, -1), (0, True), (0, 2**31), tuple(range(34))):
            with self.assertRaises(ValueError):
                colour.synthetic("NN", axis, 11)
        for row in ((0, 0), (0, -1, 2), (1, 12, 2), (0, 1.5, 2)):
            with self.assertRaises(ValueError):
                colour.Cube((0, 1), 11, (row,)*8)
        with self.assertRaises(ValueError):
            colour.Cube((0, 1), 11, ((1, 2, 3),)*7)

    def test_identity_and_control_that_cannot_discriminate(self):
        for name in ("NN", "RA"):
            cube = colour.synthetic(name, (1, 3, 8), 101)
            self.assertEqual(colour.resample(cube, cube.axis, cube.peak), cube)
            _, metrics = colour.experiment(name, (0, 5, 10), (2, 6, 10), 101, 101)
            self.assertEqual(metrics["uniform_source"]["changed"], 0)
            self.assertEqual(metrics["back"]["maximum"], 0)
            self.assertGreater(metrics["swap_xz"]["changed"], 0)

    def test_ambiguous_corners_and_wrong_order(self):
        constant = colour.Cube((0, 1), 7, ((0, 0, 0),)*8)
        self.assertEqual(colour.corner_matches(constant, constant), 288)
        identity = colour.Cube((0, 1), 1, tuple(colour.xyz((0, 1))))
        self.assertEqual(colour.corner_matches(identity, identity), 6)
        source = colour.synthetic("RA", (0, 4, 7), 123)
        target = colour.resample(source, (-2, 1), 45)
        self.assertEqual(colour.corner_matches(source, target), 1)
        wrong = colour.Cube(target.axis, target.peak, target.nodes[::-1])
        with self.assertRaisesRegex(ValueError, "八角"):
            colour.corner_matches(source, wrong)

    def test_metrics_and_no_truncated_comparisons(self):
        zero = colour.Cube((1, 5), 9, ((0, 0, 0),)*8)
        rows = zero.nodes[:-1] + ((0, 3, 4),)
        e = colour.errors(zero, rows)
        self.assertEqual((e["count"], e["changed"], e["p95"], e["maximum"]), (24, 2, 3, 4))
        self.assertAlmostEqual(e["mae"], 7/24, places=6)
        self.assertAlmostEqual(e["rms"], (25/24)**.5, places=6)
        self.assertEqual(e["worst_xyz_channel"], (5, 5, 5, 2))
        for bad in (rows[:-1], rows[:-1] + ((1, 2),)):
            with self.assertRaises(ValueError):
                colour.errors(zero, bad)
        barely_over = rows[:-1] + ((0, 0, Fraction(50000001, 100000000)),)
        with self.assertRaises(ValueError):
            colour.errors(zero, barely_over, limit=Fraction(1, 2))


class ProfileTests(unittest.TestCase):
    def test_sign_extension_and_matrix_probe(self):
        for bits in (13, 16):
            pivot = 1 << (bits - 1)
            self.assertEqual(colour.signed(pivot - 1, bits), pivot - 1)
            self.assertEqual(colour.signed(pivot, bits), -pivot)
            self.assertEqual(colour.signed(2*pivot - 1, bits), -1)
            with self.assertRaises(ValueError):
                colour.signed(2*pivot, bits)
        m = colour.matrix_demo()
        self.assertEqual((m["unsigned_mismatches"], m["signed_mismatches"]), (3, 0))
        self.assertEqual(m["row_sums"], [256]*3)
        self.assertTrue(m["swapped_detected"])

    def test_signed_curve_bias_before_truncation(self):
        a = (250,)*40
        for b, w, expected in ((249, 65, 250), (248, 96, 249), (251, 64, 251), (0, 0, 250)):
            self.assertEqual(colour.blend(a, (b,)*40, w), (expected,)*40)
        for b, w in (((1,)*39, 30), ((-1,)*40, 30), (a, -1), (a, 129)):
            with self.assertRaises(ValueError):
                colour.blend(a, b, w)

    def test_splice_including_cut_and_endpoints(self):
        s, h = tuple(range(40)), tuple(range(40, 80))
        self.assertEqual(colour.splice(s, h, 0), h)
        self.assertEqual(colour.splice(s, h, 40), s)
        self.assertEqual(colour.splice(s, h, 11)[10:12], (10, 51))
        with self.assertRaises(ValueError):
            colour.splice(s, h, 41)

    def test_local_first_distinct_from_empty_and_error(self):
        a, b = (8,)*40, (9,)*40
        self.assertEqual(colour.resolve({"base": a}, None), (a, "empty"))
        self.assertEqual(colour.resolve({"base": a}, "key", ("key",)), (a, "local_first"))
        self.assertEqual(colour.resolve({"base": a, "key": b}, "key"), (b, "hit"))
        for bank in ({}, {"key": b, "base": a}, {"base": a}):
            with self.assertRaises(ValueError):
                colour.resolve(bank, "unknown")
        demo = colour.curve_demo()
        self.assertEqual(demo["special"], dict(route="local_first", pairs=49, distinct=1))
        self.assertEqual(demo["control"], dict(route="hit", pairs=49, distinct=49))

    def test_frame_binding_and_terminal_failure(self):
        tables = {name: colour.synthetic(name, (0, 3), 27) for name in ("NN", "RA")}
        ok = (7, tables["NN"])
        other = (7, tables["RA"])
        self.assertEqual(colour.capture((7, "NN"), tables, [None, ok, None]), (7, "NN"))
        for events in ([], [None], [(8, tables["NN"])], [ok, other, None], [other, ok]):
            self.assertEqual(colour.capture((7, "NN"), tables, events), (7, None))
        for published in (None, (6, "RA"), (7, None), (7, "unknown")):
            self.assertIsNone(colour.playback(7, published))


class CommandTests(unittest.TestCase):
    def test_default_experiment(self):
        output = io.StringIO()
        with redirect_stdout(output):
            colour.main(["demo", "--json"])
        report = json.loads(output.getvalue())
        self.assertTrue(report["synthetic"])
        for name, changes in (("NN", 11632), ("RA", 11557)):
            p = report["profiles"][name]
            self.assertEqual(p["corner_matches"], 1)
            self.assertEqual(p["quantization"]["count"], 3 * 16**3)
            self.assertLessEqual(p["quantization"]["maximum"], .5)
            self.assertEqual(p["back"]["count"], 3 * 17**3)
            self.assertGreater(p["back"]["maximum"], 3)
            self.assertEqual(p["back_rounded"]["maximum"], 4)
            self.assertEqual(p["uniform_source"]["changed"], changes)
            self.assertGreater(p["swap_xz"]["changed"], 10000)
        for f in report["frames"]:
            self.assertEqual(f["preview"], f["at_shutter"])
            self.assertEqual(f["cancelled"], f["later_menu"])
            self.assertNotEqual(f["later_menu"], f["playback"])
            self.assertEqual(f["playback"], f["at_shutter"])
            self.assertIsNone(f["wrong_lut"])
            self.assertIsNone(f["after_switch"])

    def test_custom_domains_and_summary(self):
        out = io.StringIO()
        with redirect_stdout(out):
            colour.main(["demo", "--src-axis=-1,3,7,10", "--dst-axis=12,15,20",
                         "--src-max", "1023", "--dst-max", "255"])
        self.assertIn("4³", out.getvalue())
        self.assertIn("3³", out.getvalue())
        self.assertIn("39.3106", out.getvalue())

    def test_coarse_output_hides_axis_information(self):
        out = io.StringIO()
        with redirect_stdout(out):
            colour.main(["demo", "--src-axis=0,4,8,11", "--dst-axis=12,15,20",
                         "--src-max=1023", "--dst-max=1"])
        self.assertIn("NN 八角匹配 2/288", out.getvalue())
        self.assertIn("RA 八角匹配 6/288", out.getvalue())
        self.assertEqual(out.getvalue().count("无法唯一确定轴序"), 2)

    def test_cli_rejects_malformed_inputs(self):
        for flag in ("--src-axis=1,1", "--dst-axis=1,,2", "--src-max=0",
                     "--dst-max=65536", "--dst-axis=4,2", "--src-ax=0,1"):
            err, out = io.StringIO(), io.StringIO()
            with redirect_stderr(err), redirect_stdout(out), self.assertRaises(SystemExit) as stop:
                colour.main(["demo", flag])
            self.assertEqual(stop.exception.code, 2)
            self.assertTrue(err.getvalue())
            self.assertFalse(out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
