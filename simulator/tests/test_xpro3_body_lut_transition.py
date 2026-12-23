from dataclasses import FrozenInstanceError
from unittest import TestCase

from emulator.xpro3_body import lut_transition as lut

_SLOTS = lut.TEMP_SLOTS


class Transition(TestCase):
    def test_separate_preview_and_commit(self):
        for route in ("main", "fn", "q"):
            initial = lut.Session(8, _SLOTS, active="U1")
            args = dict(generation=8, route=route)
            opened = lut.transition(initial, "open", **args)
            for code in (*_SLOTS, None):
                preview = lut.transition(opened, "select", slot=code, **args)
                self.assertEqual((preview.active, preview.visible), ("U1", code))
                self.assertEqual(lut.transition(preview, "cancel", **args), initial)
                accepted = lut.transition(preview, "confirm", **args)
                self.assertEqual((accepted.visible, accepted.active), (code, code))
                self.assertIsNone(accepted.route)
                with self.assertRaises(ValueError):
                    lut.transition(accepted, "confirm", **args)
        with self.assertRaises(FrozenInstanceError):
            initial.active = "U3"

    def test_q_dial_and_invalidation(self):
        state = lut.Session(5, ("U1", "U3"))
        moved = lut.transition(state, "turn", route="q", generation=5, slot="U3")
        self.assertEqual(moved.active, "U3")
        for code in ("U2", "U4", "C1", "film", 0, 29, True, b"U1"):
            with self.assertRaises(ValueError):
                lut.transition(moved, "turn", route="q", generation=5, slot=code)
        for event in ("raw_once", "storage"):
            self.assertIs(lut.transition(moved, event, generation=5), moved)
        page = lut.transition(moved, "open", route="fn", generation=5)
        for event in ("native", "recall", "failed"):
            self.assertEqual(lut.transition(page, event, generation=5), state)
        for event in ("raw", "mode"):
            blocked = lut.transition(page, event, generation=5)
            self.assertIsNone(blocked.visible)
            with self.assertRaises(ValueError):
                lut.transition(blocked, "turn", generation=5, route="q", slot="U1")
            self.assertEqual(lut.transition(blocked, "available", generation=5), state)
        for event in ("off", "switch", "eject"):
            closed = lut.transition(page, event, generation=5)
            self.assertEqual(closed, lut.Session(5, ()))
            for other in (closed, lut.Session(6, _SLOTS)):
                with self.assertRaises(ValueError):
                    lut.transition(other, "turn", generation=5, route="q", slot="U1")
        for action, route in (("select", "main"), ("turn", "fn"), ("confirm", "q"), ("save", "fn")):
            with self.assertRaises(ValueError):
                lut.transition(page, action, route=route, generation=5)
