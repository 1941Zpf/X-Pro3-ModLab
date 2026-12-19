# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Synthetic records only."""
from io import BytesIO
import unittest

from probe import demo, fields, rows


class ProbeTests(unittest.TestCase):
    def test_packed_bits(self):
        result = demo()
        self.assertEqual(result["first_series"]["candidate_bytes"], 2)
        self.assertEqual(result["first_series"]["examples"][0]["stable_change_mask"], 34)
        self.assertEqual(result["fields"]["examples"], [{"offset": 1, "stable_change_mask": 32}])
        self.assertEqual(result["dimensions"]["first_field_offsets"], [4])
        self.assertEqual(result["wrong_order"]["candidate_rows"], 0)

    def test_noise_and_misses(self):
        with self.assertRaises(ValueError):
            fields("ABA", [BytesIO(b"a")] * 3)
        files = [BytesIO(b"a") for i in range(4)] + [BytesIO(b"ab")]
        with self.assertRaises(ValueError):
            fields("AABBA", files)
        files = [BytesIO(bytes([x])) for x in (1,0,1,1,0)]
        self.assertEqual(fields("AABBA", files)["candidate_bytes"], 0)
        files = [BytesIO(b"x"*65535 + bytes([v])*5) for v in (0,0,1,1,0)]
        report = fields("AABBA", files, limit=3)
        self.assertEqual(report["candidate_bytes"], 5)
        self.assertTrue(report["truncated"])

    def test_cross_boundary_and_duplicate_pattern(self):
        dims = [(88,14),(79,13),(70,12)]
        block = b"".join(b.to_bytes(4,"big") + a.to_bytes(4,"big") for a, b in dims)
        start = 1024*1024 - 2
        f = BytesIO(bytes(start) + block + block)
        report = rows(f,dims,8,bits=32,order="big",reverse=True)
        self.assertEqual(report["first_field_offsets"], [start, start+24])
        self.assertEqual(rows(f,dims,8,bits=32,order="big")["candidate_rows"], 0)
        with self.assertRaises(ValueError):
            rows(f,dims,7,bits=32)
        with self.assertRaises(ValueError):
            rows(f,dims[:2],8)


if __name__ == "__main__":
    unittest.main()
