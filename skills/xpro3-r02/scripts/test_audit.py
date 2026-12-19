# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
from io import BytesIO
import unittest

from audit import demo, digest, example, validate, verify


class RevisionTests(unittest.TestCase):
    def test_positive_and_negative(self):
        cases = demo()
        self.assertEqual(cases["planned"]["status"], "match")
        self.assertEqual(cases["unexpected_tail"]["outside_changed_bytes"], 1)
        self.assertFalse(cases["wrong_inside"]["areas"][0]["expected_result"])
        for k in ("unexpected_tail", "wrong_inside", "missing"):
            self.assertEqual(cases[k]["status"], "mismatch")

    def test_manifest_is_not_registration(self):
        for key, bad in (("id", "left"), ("length", True), ("offset", 7),
                         ("offset", 19), ("result", "123"), ("offset", -1)):
            p = example()
            p["areas"][1][key] = bad
            with self.subTest(key=key, value=bad), self.assertRaises(ValueError):
                validate(p)
        for baseline in (b"?" * 20, b"x" * 19):
            with self.assertRaises(ValueError):
                verify(example(), BytesIO(baseline), BytesIO(b"?"*20))

    def test_unchanged_required_item_and_chunk_boundaries(self):
        old = bytes(150000)
        new = b"x" + old[1:65536] + b"z" + old[65537:-1] + b"y"
        p = {"length": len(old), "baseline": digest(old),
             "areas": [{"id":"end","offset":len(old)-1,"length":1, "result":digest(b"y")},
                       {"id":"first","offset":0,"length":65537, "result":digest(new[:65537])}]}
        self.assertEqual(verify(p, BytesIO(old), BytesIO(new))["status"], "match")
        p["areas"].append({"id":"noChange","offset":65537,"length":1,"result":digest(bytes(1))})
        self.assertEqual(verify(p, BytesIO(old), BytesIO(new))["status"], "mismatch")


if __name__ == "__main__":
    unittest.main()
