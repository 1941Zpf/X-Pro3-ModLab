# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Exercise the invented format independently of any camera storage driver."""
import struct
import unittest

from journal import (State, TAG, MASK, blank, cycle, decode, encode, experiment, load_or_hold,
                     power_cycle, publish, save_if_allowed, sweep)


class JournalTests(unittest.TestCase):
    def test_fresh_controllers_only_share_committed_fields(self):
        for fill in (0, 255):
            cycles = cycle(fill)["cycles"]
            self.assertEqual([tuple(item["on_next_load"].values()) for item in cycles],
                             [("FILM",35,True), ("NORMAL",35,True), ("NORMAL",35,True),
                              ("FILM",35,False), ("NORMAL",0,False), ("NORMAL",0,False)])
            self.assertNotEqual(cycles[2]["requested"], cycles[2]["on_next_load"])

    def test_unfinished_cycle_not_committed(self):
        with self.assertRaisesRegex(ValueError, "power-off"):
            power_cycle(blank(0), [["on"], ["ready"]], True)
        with self.assertRaises(ValueError):
            power_cycle(b"x"*32, [["on"], ["off"]], True)

    def test_every_legal_record(self):
        result = sweep()
        self.assertEqual(result["round_trips"], 284)
        self.assertEqual(result["single_bit_faults_rejected"], 284 * 256)

    def test_no_overwrite_of_unknown_data(self):
        for area in (b"arbitrary" + bytes(23), b"", bytes(31), blank(0)[:9] + b"x" + bytes(22)):
            with self.assertRaises(ValueError):
                encode(area, State())
            self.assertEqual(load_or_hold(area), (State(), False))
            self.assertEqual(save_if_allowed(area, State("FILM"), False), area)
        self.assertEqual(save_if_allowed(blank(0), State("FILM"), False), blank(0))

    def test_invalid_counters_rejected_even_with_correct_inverse(self):
        for value in (36, 63, 64, 128 + 64):
            word = TAG | value
            with self.assertRaises(ValueError):
                decode(struct.pack("<II", word, word ^ MASK) + bytes(24))

    def test_retained_pending_across_mode_changes(self):
        for fill in (0,255):
            original = State("FILM", 12, True)
            held = State("NORMAL", 12, True)
            restored = encode(encode(encode(blank(fill), original), held), original)
            self.assertEqual(decode(restored), original)
            self.assertEqual(experiment(original,held,fill)["after_external_commit"]["count"],12)
            self.assertFalse(experiment(held,held,fill)["append_needed"])

    def test_publish_requires_whole_record(self):
        old = State("FILM", 35, False)
        for i in (0,255):
            result = experiment(old, State(), i)
            self.assertTrue(all(case["kept_previous"] for case in result["during_write"]))
            self.assertEqual(result["after_external_commit"], dict(mode="NORMAL",count=0,locked=False))
            self.assertEqual(publish(encode(blank(i),old), b"broken", True), old)

    def test_pair_integrity_is_not_authority(self):
        # Coordinated edits to both copies pass the toy local check. The outer decision matters.
        one = State("FILM",1)
        original = encode(blank(0),one)
        changed = bytearray(original)
        for index in (0,4):
            changed[index] ^= 2
        self.assertEqual(decode(bytes(changed)), State("FILM",3))
        self.assertEqual(publish(original,bytes(changed),False), one)


if __name__ == "__main__":
    unittest.main()
