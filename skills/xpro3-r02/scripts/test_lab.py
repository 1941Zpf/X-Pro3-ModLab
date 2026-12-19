# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Run from either skill directory with python -B scripts/test_lab.py."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import check_phases, compare, example, read_json, reconcile


class LabTests(unittest.TestCase):
    def test_changed_bytes_and_length(self):
        a = b"X" * 64
        b = b"Y" + a[1:32] + b"Z" + a[33:] + b"X"
        got = compare(BytesIO(a), BytesIO(b), 16)
        self.assertEqual((got["different_bytes"], got["different_blocks"], got["dirty_runs"]), (3, 3, 3))
        self.assertFalse(got["same_length"])
        self.assertEqual(compare(BytesIO(a), BytesIO(a), 32)["different_bytes"], 0)

    def test_observation_is_not_ownership(self):
        files = [BytesIO(data) for data in (
            b"BASEA111B222", b"BASEA112B333", b"----BASEA111B222pref", b"--------BASEA112x333user")]
        data = example()["regions"]
        result = reconcile(data, files)
        self.assertEqual(result["counts"], dict(unchanged_consistent=1, new_consistent=1,
                                              observed_differs=1, excluded_settings=1))
        self.assertFalse(result["complete_device_image"])
        files[2].seek(8)
        files[2].write(b"edit")
        self.assertEqual(reconcile(data, files)["counts"]["baseline_mismatch"], 1)
        data[1]["offsets"][2] = None
        self.assertEqual(reconcile(data, files)["counts"]["unmapped"], 1)
        data[1]["offsets"][1] = 1
        with self.assertRaisesRegex(ValueError, "overlapping"):
            reconcile(data, files)
        data[1]["offsets"][1] = 12
        with self.assertRaisesRegex(ValueError, "outside"):
            reconcile(data, files)

    def test_placement_in_time(self):
        plan = example()
        self.assertEqual(check_phases(plan)["not_exercised"], [])
        plan["phases"][1]["loaded"].append("review")
        with self.assertRaisesRegex(ValueError, "overlap"):
            check_phases(plan)
        plan = example()
        plan["parts"]["counts"]["needs"] = ["preview"]
        with self.assertRaisesRegex(ValueError, "off_insert via panel -> counts -> preview"):
            check_phases(plan)
        plan = example()
        plan["parts"]["panel"]["start"] = 1
        with self.assertRaisesRegex(ValueError, "alignment"):
            check_phases(plan)
        plan = example()
        plan["parts"]["panel"]["bytes"] = True
        with self.assertRaises(ValueError):
            check_phases(plan)

    def test_nonlocal_and_nonstandard_inputs(self):
        for name in ["//host/remote.json", r"\\host\remote.json", "https://example.invalid/a",
                     "test.json:stream"]:
            with self.assertRaisesRegex(ValueError, "local files"):
                read_json(name)
        with TemporaryDirectory() as d:
            sample = Path(d)/"sample.json"
            sample.write_bytes(b'{"len": NaN}')
            with self.assertRaisesRegex(ValueError, "non-finite"):
                read_json(sample)

    def test_duplicate_and_bom(self):
        with TemporaryDirectory() as d:
            sample = Path(d)/"fixture.json"
            sample.write_text('{"x":1,"x":2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                read_json(sample)
            sample.write_bytes('{"ok":true}'.encode("utf-16"))
            self.assertEqual(read_json(sample), {"ok": True})
            with self.assertRaises(ValueError):
                read_json(d)


if __name__ == "__main__":
    unittest.main()
