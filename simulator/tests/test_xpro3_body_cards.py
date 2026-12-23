"""Exercise only the in-memory dual-slot model, with explicit storage defaults."""
from itertools import product
from types import SimpleNamespace
import unittest

from emulator.xpro3_body import playback
from emulator.xpro3_body.cards import Cards
from emulator.xpro3_sim.timeline import Storage


MIB = 1 << 20
UNIT = 32768
PAIR = {"J": 200000, "R": 800000}  # Seven and twenty-five allocation units.
POLICIES = ("single", "sequential", "backup", "split")


class SlotTest(unittest.TestCase):
    def setUp(self):
        self.cam = SimpleNamespace(settings=dict(policy="sequential", pb_still_slot=1, pb_movie_slot=1,
                                                 quality="FINE", drive="still"))
        self.media = Cards(self.cam)
        self.first, self.second = self.media.cards

    def load(self, a=1, b=1):
        for card, value in zip(self.media.cards, (a, b)):
            card.configure({"inserted": value is not None, "protected": False,
                            "capacity_mib": value if value is not None else 1})

    def finish(self, token):
        for key in reversed(self.media.active[token]):
            self.assertEqual(self.media.complete(token, key), "ok")
        self.assertTrue(self.media.ready(token))
        self.assertTrue(self.media.end(token))

    def clean(self):
        self.assertEqual(self.media.active, {})
        for card in self.media.cards:
            self.assertEqual(card.reserved, {})

    def test_explicit_defaults_and_original_card_api(self):
        self.assertIsInstance(self.media, Storage)
        self.assertEqual(self.cam.settings["policy"], "sequential")
        self.assertEqual((self.cam.settings["pb_still_slot"], self.cam.settings["pb_movie_slot"]), (1, 1))
        self.assertEqual([c.inserted for c in self.media.cards], [True, False])
        self.assertEqual(self.first.unit, UNIT)
        self.assertEqual(self.media.remaining(PAIR, "sequential"), 32768)
        self.assertEqual(self.media.begin(1, PAIR, "sequential"), ["J1", "R1"])
        self.assertEqual(self.first.state()["reserved"], MIB)
        self.assertEqual(self.media.remaining(PAIR), 32767)
        self.finish(1)
        self.assertTrue(self.media.has(1, "J"))
        self.assertEqual(self.first.state()["written"], 2)
        self.assertEqual(self.media.remaining(PAIR), 32767)
        self.media.delete(1)
        self.assertEqual(self.media.remaining(PAIR), 32768)
        self.clean()

    def test_both_slots_empty(self):
        self.load(None, None)
        for policy, sizes in product(POLICIES, (PAIR, {"R": 7}, {"J": 8}, {"V": 9})):
            with self.subTest(policy=policy, sizes=sizes):
                self.assertEqual(self.media.remaining(sizes, policy), 0)
                with self.assertRaisesRegex(ValueError, "无卡"):
                    self.media.begin(1, sizes, policy)
                self.clean()

    def test_preferred_slot_fills_then_switches_in_both_directions(self):
        for preferred in (1, 2):
            with self.subTest(preferred=preferred):
                self.load()
                self.cam.settings["pb_still_slot"] = preferred
                other = 3 - preferred
                self.assertEqual(self.media.remaining(PAIR), 2)
                self.assertEqual(self.media.begin(10, PAIR), [f"J{preferred}", f"R{preferred}"])
                self.assertEqual(self.media.remaining(PAIR), 1)
                self.finish(10)
                self.assertEqual(self.media.cards[preferred - 1].free, 0)
                self.assertEqual(self.media.begin(11, PAIR), [f"J{other}", f"R{other}"])
                self.finish(11)
                self.assertEqual(self.media.remaining(PAIR), 0)
                with self.assertRaisesRegex(ValueError, "空间不足"):
                    self.media.begin(12, PAIR)
                self.assertEqual(self.cam.settings["pb_still_slot"], preferred)
                self.media.delete(10)
                self.media.delete(11)
                self.clean()

    def test_absent_locked_full_and_single(self):
        self.load(None, 1)
        self.assertEqual(self.media.split(PAIR, "sequential"), [{}, PAIR])
        self.assertEqual(self.media.remaining(PAIR, "sequential"), 1)
        self.assertEqual(self.media.remaining(PAIR, "single"), 0)
        with self.assertRaisesRegex(ValueError, "卡槽 1 无卡"):
            self.media.begin(1, PAIR, "single")
        self.load()
        self.first.configure({"protected": True})
        self.assertEqual(self.media.begin(1, PAIR), ["J2", "R2"])
        self.assertFalse(self.media.end(1, commit=False))
        self.second.configure({"inserted": False})
        with self.assertRaisesRegex(ValueError, "卡槽 1 已写保护"):
            self.media.begin(2, PAIR)
        self.load(0, None)
        with self.assertRaisesRegex(ValueError, "卡槽 1 空间不足"):
            self.media.begin(3, PAIR)
        self.clean()

    def test_stale_quality_and_explicit_snapshot_policy(self):
        self.load()
        self.cam.settings = dict(self.cam.settings, drive="movie", quality="RAW",
                                 policy="backup", pb_still_slot=2)
        self.assertEqual(self.media.split({"J": 1}), [{"J": 1}, {"J": 1}])
        self.assertEqual(self.media.begin(1, {"J": 1}, "sequential"), ["J2"])
        self.cam.settings.update(pb_still_slot=1, policy="single")
        self.finish(1)
        self.assertEqual(self.second.files, {(1, "J2"): 1})
        self.assertEqual(self.first.files, {})
        self.assertEqual(self.media.split({"R": 5}), [{"R": 5}, {}])

    def test_backup_reserves_both_and_rolls_back_both(self):
        self.load(2, 1)
        self.cam.settings["policy"] = "backup"
        keys = self.media.begin(3, PAIR)
        self.assertEqual(keys, ["J1", "R1", "J2", "R2"])
        self.assertEqual([c.free for c in self.media.cards], [MIB, 0])
        self.assertEqual(self.media.remaining(PAIR), 0)
        self.assertEqual(self.media.complete(3, "R1"), "ok")
        self.assertEqual(self.media.complete(3, "R1"), "duplicate")
        self.assertEqual(self.media.complete(3, "R2", False), "fail")
        self.assertFalse(self.media.end(3))
        self.assertEqual(self.media.complete(3, "J1"), "stale")
        self.assertFalse(self.media.has(3))
        self.assertEqual(self.media.remaining(PAIR), 1)
        self.media.begin(4, PAIR)
        self.finish(4)
        self.assertEqual(self.media.remaining(PAIR), 0)
        self.assertEqual(self.first.files[(4, "R1")], self.second.files[(4, "R2")])
        self.clean()

    def test_split_only_pairs_and_respects_each_allocation_unit(self):
        self.load(1, 1)
        self.cam.settings.update(policy="split", pb_still_slot=2)
        self.second.unit = 2 * UNIT
        sizes = {"J": 1, "R": UNIT + 1}
        self.assertEqual(self.media.remaining(sizes), 16)
        self.assertEqual(self.media.begin(4, sizes), ["R1", "J2"])
        self.assertEqual([c.free for c in self.media.cards], [MIB - 2 * UNIT] * 2)
        self.finish(4)
        self.assertEqual(self.media.remaining(sizes), 15)
        self.assertEqual(self.media.remaining({"J": 1}), 30 + 15)
        self.assertEqual(self.media.split({"J": 1}), [{"J": 1}, {}])
        self.assertEqual(self.media.split({"R": 1}), [{"R": 1}, {}])
        self.first.configure({"inserted": False})
        self.assertEqual(self.media.split({"R": 1}), [{}, {"R": 1}])
        self.assertEqual(self.media.remaining(sizes), 0)
        with self.assertRaises(ValueError):
            self.media.begin(5, sizes)
        self.assertFalse(self.media.has(4, "R"))
        self.assertTrue(self.media.has(4, "J"))
        self.clean()

    def test_required_second_slot_never_partially_commits(self):
        for policy in ("backup", "split"):
            self.load(2, None)
            self.assertEqual(self.media.remaining(PAIR, policy), 0)
            with self.assertRaisesRegex(ValueError, "卡槽 2 无卡"):
                self.media.begin(7, PAIR, policy)
            self.clean()
            self.second.configure({"inserted": True, "protected": True})
            with self.assertRaisesRegex(ValueError, "卡槽 2 已写保护"):
                self.media.begin(7, PAIR, policy)
            self.clean()
            self.second.configure({"protected": False})
            keys = self.media.begin(7, PAIR, policy)
            for key in keys:
                self.media.complete(7, key)
            self.assertTrue(self.media.ready(7))
            self.second.configure({"inserted": False})
            self.second.configure({"inserted": True})
            self.assertFalse(self.media.ready(7))
            self.assertFalse(self.media.end(7))
            self.assertEqual([c.files for c in self.media.cards], [{}, {}])
            self.clean()

    def test_movie_uses_only_the_selected_slot_for_every_still_policy(self):
        self.load(1, 2)
        for policy, selected in product(POLICIES, (1, 2)):
            with self.subTest(policy=policy, selected=selected):
                self.cam.settings.update(policy=policy, pb_still_slot=3 - selected,
                                         pb_movie_slot=selected, drive="still")
                rate = UNIT + 1
                seconds = self.media.remaining({"V": rate}, policy)
                self.assertEqual(seconds, selected * MIB // rate)
                self.assertEqual(self.media.begin(1, {"V": rate * seconds}, policy), [f"V{selected}"])
                self.assertEqual(self.media.remaining({"V": rate}, policy), 0)
                self.finish(1)
                self.assertEqual(self.media.cards[selected - 1].files, {(1, f"V{selected}"): rate * seconds})
                self.assertFalse(self.media.cards[2 - selected].files)
                self.media.delete(1)
                with self.assertRaisesRegex(ValueError, "空间不足"):
                    self.media.begin(2, {"V": rate * (seconds + 1)}, policy)
                self.clean()

    def test_movie_does_not_overflow_to_another_card(self):
        self.cam.settings["pb_movie_slot"] = 2
        for capacity in (None, 0, 1):
            self.load(4, capacity)
            if capacity == 1:
                self.second.configure({"protected": True})
            self.assertEqual(self.media.remaining({"V": UNIT}), 0)
            with self.assertRaisesRegex(ValueError, "卡槽 2"):
                self.media.begin(5, {"V": UNIT})
            self.clean()

    def test_movie_capacity_is_seconds_not_individual_files(self):
        self.load(32768, None)
        for bitrate in (50, 100, 200):
            rate = bitrate * 125000
            self.assertEqual(self.media.remaining({"V": rate}), 32768 * MIB // rate)
        self.assertEqual(self.media.remaining({"V": 1}), 32768 * MIB)
        self.assertEqual(self.media.remaining({"J": 1}), 999999)
        self.assertEqual(self.media.remaining({"J": 1, "R": 1}), 499999)
        self.first.capacity = 3 * UNIT - 1
        self.assertEqual(self.media.remaining({"V": 1}), 2 * UNIT)

    def test_pending_reservations_reduce_capacity_before_commit(self):
        self.load()
        self.assertEqual(self.media.begin(1, PAIR), ["J1", "R1"])
        self.assertEqual(self.media.begin(2, PAIR), ["J2", "R2"])
        self.assertEqual(self.media.remaining(PAIR), 0)
        self.assertEqual(self.media.remaining({"V": UNIT}), 0)
        self.assertFalse(self.media.end(1, False))
        self.assertEqual(self.media.remaining(PAIR), 1)
        self.assertEqual(self.media.remaining({"V": UNIT}), 32)
        self.finish(2)
        self.assertEqual(self.media.remaining(PAIR), 1)
        self.clean()

    def test_sequential_never_pools_two_partial_cards(self):
        self.load()
        # The total free space would be enough for a pair, but neither
        # card can store it alone. Only split can use the complementary space.
        self.first.capacity = 25 * UNIT
        self.second.capacity = 7 * UNIT
        for preferred in (1, 2):
            self.cam.settings["pb_still_slot"] = preferred
            self.assertEqual(self.media.remaining(PAIR, "sequential"), 0)
            with self.assertRaisesRegex(ValueError, "空间不足"):
                self.media.begin(1, PAIR, "sequential")
            self.clean()
        self.assertEqual(self.media.remaining(PAIR, "split"), 1)
        self.assertEqual(self.media.begin(1, PAIR, "split"), ["R1", "J2"])
        self.finish(1)
        self.assertEqual(self.media.remaining(PAIR, "split"), 0)
        self.assertEqual([c.free for c in self.media.cards], [0, 0])

    def test_per_file_rounding_and_read_only_probes(self):
        self.load(1, 1)
        self.cam.settings.update(policy="sequential", pb_still_slot=2)
        # Two tiny files cannot share one allocation unit.
        self.first.capacity = UNIT
        self.second.capacity = 2 * UNIT
        sizes = {"J": 1, "R": 2}
        snapshot = self.cam.settings.copy()
        states = [card.state() for card in self.media.cards]
        self.assertEqual(self.media.remaining(sizes), 1)
        self.assertEqual(self.media.remaining(sizes, "split"), 1)
        self.assertEqual(self.media.remaining(sizes, "backup"), 0)
        self.assertEqual(self.media.split(sizes), [{}, sizes])
        self.assertEqual(self.cam.settings, snapshot)
        self.assertEqual([card.state() for card in self.media.cards], states)
        self.clean()

    def test_match_playback_and_count_complete_writes_until_full(self):
        # Small, unequal cards let us check all routing modes to exhaustion.
        plans = {"FINE": {"J": PAIR["J"]}, "RAW": {"R": PAIR["R"]}, "NORMAL+RAW": PAIR}
        for policy, preferred, quality in product(POLICIES, (1, 2), plans):
            with self.subTest(policy=policy, preferred=preferred, quality=quality):
                self.load(2, 1)
                s = self.cam.settings
                s.update(policy=policy, pb_still_slot=preferred, quality=quality)
                sizes = plans[quality]
                before = self.media.remaining(sizes, policy)
                written = 0
                while written < 64:
                    token = written + 1
                    try:
                        keys = self.media.begin(token, sizes, policy)
                    except ValueError:
                        break
                    self.assertIn(tuple(keys), (playback.record_plan(s), playback.record_plan(s, first_full=True)))
                    self.finish(token)
                    written += 1
                    self.assertEqual(self.media.remaining(sizes, policy), before - written)
                self.assertEqual(written, before)
                self.assertEqual(self.media.remaining(sizes), 0)
                self.clean()
                for token in range(1, written + 1):
                    self.media.delete(token)

    def test_legacy_combined_budgets_keep_the_movie_on_its_own_slot(self):
        self.load(1, 2)
        self.cam.settings.update(pb_still_slot=1, pb_movie_slot=2)
        sizes = {"J": MIB // 2, "V": MIB // 2}
        self.assertEqual(self.media.remaining(sizes), 3)
        for token, expected in enumerate((["J1", "V2"], ["J1", "V2"], ["J2", "V2"]), 1):
            self.assertEqual(self.media.begin(token, sizes), expected)
            self.finish(token)
        self.assertEqual(self.media.remaining(sizes), 0)

    def test_validation_precedes_any_reservation(self):
        for bad in ({}, None, {"T": 1}, {"J": 0}, {"V": -1}, {"R": True}, {"R": 1.5}):
            with self.assertRaises(ValueError):
                self.media.remaining(bad, "sequential")
            with self.assertRaises(ValueError):
                self.media.begin(1, bad, "sequential")
        for bad in ("automatic", None):
            with self.assertRaises(ValueError):
                self.media.remaining({"V": 1}, bad)
        self.cam.settings.update(pb_still_slot=3, pb_movie_slot=0)
        for sizes in (PAIR, {"V": 1}):
            with self.assertRaises(ValueError):
                self.media.begin(1, sizes)
        self.clean()
        self.cam.settings.update(pb_still_slot=1, pb_movie_slot=1)
        self.media.begin(1, PAIR)
        with self.assertRaises(ValueError):
            self.media.begin(1, PAIR)
        self.finish(1)
        with self.assertRaises(ValueError):
            self.media.begin(1, PAIR)
        self.clean()


if __name__ == "__main__":
    unittest.main()
