"""以合成三维色表和 RGB 色块验证内存解析、插值与预览。"""

from codecs import BOM_UTF8
from hashlib import sha256
from itertools import permutations, product
import unittest

import numpy as np

from emulator.xpro3_body.cube import MAX_BYTES, parse, preview_rgb8


_METHODS = ("tetrahedral", "trilinear")


def _table(size=2, transform=lambda r, g, b: (r, g, b)):
    axis = [i / (size - 1) for i in range(size)]
    lines = [f"LUT_3D_SIZE {size}"]
    for b, g, r in product(axis, repeat=3):
        lines.append(" ".join(map(str, transform(r, g, b))))
    return ("\n".join(lines) + "\n").encode("ascii")


class CubeParserTests(unittest.TestCase):
    def test_utf8_title_comments_domain_and_digest(self):
        text = (
            '# 合成表\nTITLE\t"测试 #1"  # 注释\n'
            "DOMAIN_MIN 0 -0.0 +0e2\nDOMAIN_MAX 1.0 1e0 +1\n"
            "LUT_3D_SIZE 2  # 红通道最快\n"
            + ".25\t5e-1 1. # 采样\n" * 8
        )
        data = BOM_UTF8 + text.rstrip().replace("\n", "\r\n").encode("utf-8")
        table = parse(data)
        self.assertEqual((table.title, table.size), ("测试 #1", 2))
        self.assertEqual(table.digest, sha256(data).hexdigest())
        np.testing.assert_array_equal(table.values, [[0.25, 0.5, 1]] * 8)

    def test_red_changes_fastest_and_values_are_read_only(self):
        table = parse(_table())
        self.assertEqual(table.title, "")
        np.testing.assert_array_equal(table.values[[1, 2, 4]], np.eye(3))
        with self.assertRaises(ValueError):
            table.values.setflags(write=True)
        view = table.values
        view.shape = (2, 2, 2, 3)
        self.assertEqual(table.values.shape, (8, 3))

    def test_input_and_line_limits(self):
        for data in (None, "", b"", bytearray(_table()), b" " * (MAX_BYTES + 1)):
            with self.assertRaises(ValueError):
                parse(data)
        self.assertEqual(parse(b"#" + b"x" * 249 + b"\r\n" + _table()).size, 2)
        self.assertEqual(parse(b"\n" * 4095 + _table()).size, 2)
        for prefix in (b"#" + b"x" * 250 + b"\n", b"\n" * 4096,
                       b"#\0\n", "#字".encode("utf-8")[:-1] + b"\n"):
            with self.assertRaises(ValueError):
                parse(prefix + _table())

    def test_size_and_row_counts(self):
        self.assertEqual(parse(b"LUT_3D_SIZE 65\n" + b"0 0 0\n" * 65**3).size, 65)
        for size in ("1", "66", "2.0", "-2", "2 2", ""):
            with self.subTest(size=size), self.assertRaises(ValueError):
                parse(_table().replace(b"SIZE 2", b"SIZE " + size.encode("ascii")))
        for bad in (b"# empty\n", b"0 0 0\n", _table().split(b"\n", 1)[1],
                    _table().rsplit(b"\n", 2)[0], _table() + b"0 0 0\n",
                    _table().replace(b"0.0 0.0 0.0", b"0 0", 1),
                    _table().replace(b"0.0 0.0 0.0", b"0 0 0 0", 1)):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                parse(bad)

    def test_invalid_or_unsupported_headers(self):
        for header in (
            'TITLE missing-quotes', 'TITLE "one"\nTITLE "two"', "LUT_3D_SIZE 2",
            "lut_3d_size 2", "LUT_1D_SIZE 2", "LUT_3D_INPUT_RANGE 0 1",
            "DOMAIN_MIN 0 -1e-600 0", "DOMAIN_MAX 1 1.00000000000000001 1",
            "DOMAIN_MIN 0 0", "OUTPUT_COLOR_SPACE other", "UNKNOWN 1",
        ):
            with self.subTest(header=header), self.assertRaises(ValueError):
                parse(header.encode("ascii") + b"\n" + _table())
        with self.assertRaises(ValueError):
            parse(_table() + b"DOMAIN_MAX 1 1 1\n")

    def test_samples_must_be_finite_in_range_and_representable(self):
        for token in ("NaN", "Inf", "-Infinity", "1e400", "1e-600", "-1e-600",
                      "1.00000000000000001", "-0.1", "1_0", ".5#bad"):
            row = f"0 {token} 0\n".encode("ascii")
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, "第 2 行"):
                parse(b"LUT_3D_SIZE 2\n" + row + b"0 0 0\n" * 7)


class CubeInterpolationTests(unittest.TestCase):
    def test_affine_mapping_across_cells_and_boundaries(self):
        table = parse(_table(5, lambda r, g, b: (b, 1 - r, g)))
        rgb = np.array([[[0, 1, 0.25], [0.31, 0.77, 0.82]],
                        [[0.5, 0.5, 0.5], [1, 0, 1]]])[:, ::-1]
        expected = rgb[..., [2, 0, 1]].copy()
        expected[..., 1] = 1 - expected[..., 1]
        for method in _METHODS:
            with self.subTest(method=method):
                actual = table.evaluate(rgb, method)
                np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-15)

    def test_nonlinear_table_all_axis_orders_and_ties(self):
        # 在单位立方体顶点，两个通道的乘积等于它们的最小值。
        # 内部点的四面体插值给出最小值，三线性插值给出乘积。
        table = parse(_table(2, lambda r, g, b: (r * g, g * b, b * r)))
        rgb = np.array(list(permutations((0.125, 0.5, 0.75))) +
                       [(0.5, 0.5, 0.5), (1, 0.25, 0.25), (0, 0, 1)])
        other = rgb[:, [1, 2, 0]]
        np.testing.assert_array_equal(table.evaluate(rgb), np.minimum(rgb, other))
        np.testing.assert_array_equal(table.evaluate(rgb, "trilinear"), rgb * other)

    def test_constant_channels_and_exact_vertices(self):
        table = parse(_table(3, lambda r, g, b: (0.1, 0.5, b)))
        points = [[0.19, 0.31, 0.73], [0.92, 0.87, 0.13], [1, 1, 1]]
        for method in _METHODS:
            actual = table.evaluate(points, method)
            np.testing.assert_array_equal(actual[:, :2], [[0.1, 0.5]] * 3)
            np.testing.assert_array_equal(table.evaluate([1, 1, 1], method), table.values[-1])

    def test_reject_invalid_inputs_and_methods(self):
        table = parse(_table())
        for rgb in ([], 0, [0, 1], [0, 1, 0, 1], [True] * 3, ["0"] * 3,
                    [0, 0, np.inf], [np.nan, 0, 0], [0, -0.01, 0], [0, 0, 1.01]):
            with self.subTest(rgb=rgb), self.assertRaises(ValueError):
                table.evaluate(rgb)
        for method in ("nearest", None, []):
            with self.subTest(method=method), self.assertRaises(ValueError):
                table.evaluate([0, 0, 0], method)


class CubePreviewTests(unittest.TestCase):
    def test_preview_synthetic_swatches_from_bytes_or_parsed_table(self):
        data = _table(3, lambda r, g, b: (b, r, g))
        swatches = np.array([[[255, 0, 0], [0, 255, 0]],
                             [[0, 0, 255], [21, 58, 193]]], dtype=np.uint8)
        swatches.setflags(write=False)
        for source in (data, parse(data)):
            for method in _METHODS:
                result = preview_rgb8(source, swatches, method)
                self.assertEqual(result.dtype, np.uint8)
                self.assertFalse(np.shares_memory(result, swatches))
                np.testing.assert_array_equal(result, swatches[..., [2, 0, 1]])

    def test_single_pixel_rounding_and_method_selection(self):
        data = _table(2, lambda r, g, b: (r * g, 0.5, 1))
        np.testing.assert_array_equal(preview_rgb8(data, [128] * 3), [128, 128, 255])
        np.testing.assert_array_equal(
            preview_rgb8(data, [128] * 3, "trilinear"), [64, 128, 255]
        )

    def test_identity_across_block_boundary(self):
        table = parse(_table(5))
        pixels = np.arange(129 * 257 * 3).astype(np.uint8).reshape(129, 257, 3)[:, ::-1]
        for method in _METHODS:
            np.testing.assert_array_equal(preview_rgb8(table, pixels, method), pixels)

    def test_reject_bad_preview_arguments(self):
        table = parse(_table())
        for rgb in ([], [0, 1], [0, 0, 0, 0], [0, -1, 1], [256, 0, 0],
                    [True] * 3, [0.0, 0.5, 1.0]):
            with self.subTest(rgb=rgb), self.assertRaises(ValueError):
                preview_rgb8(table, rgb)
        for source in (None, "invalid", b"invalid"):
            with self.assertRaises(ValueError):
                preview_rgb8(source, [0, 0, 0])
