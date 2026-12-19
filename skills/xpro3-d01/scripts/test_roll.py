# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""仅用合成事件。文件输入测试用内存替身，无需样本目录。"""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import permutations, product
import json
import os
import stat
import unittest
from unittest.mock import mock_open, patch

import roll


ENTER = [["reply", stage, "ok"] for stage in ("DRIVE", "OVF", "SYNC", "VERIFY")]
PRESS = ["shot", ["J1"]]
RESTORE = ["reply", "RESTORE", "ok"]


def play(machine, *events):
    for event in events:
        machine.step(event)
    return machine.state()


def film(**start):
    machine = roll.Roll(start)
    play(machine, ["on"], ["key", "down"], ["key", "ok"], *ENTER,
         ["check", {"phase": "FILM", "view": "OVF"}])
    return machine


class Selection(unittest.TestCase):
    def test_all_valid_starts_and_reopen(self):
        for mode, count, locked in product(("NORMAL", "FILM"), range(36), (False, True)):
            if not count and locked:
                continue
            start = dict(mode=mode, count=count, locked=locked)
            with self.subTest(**start):
                steps = ENTER if mode == "FILM" else []
                play(roll.Roll(start), ["on"], ["ready"], ["wait", 3000], *steps,
                     ["check", dict(start, phase=mode)], ["off"], ["on"],
                     ["check", dict(start, panel=mode)])

    def test_picker_first_command_and_blocked_view(self):
        for mode in ("NORMAL", "FILM"):
            for first in [["key", k] for k in ("play","menu","q","drive","fn2","fn3")] + [PRESS]:
                r = roll.Roll({"mode":mode})
                play(r, ["on"], ["key","view"], ["key","window"],
                     ["check",{"phase":"PICK","result":"blocked"}], first,
                     ["check",{"phase":"NORMAL" if mode == "NORMAL" else "DRIVE",
                               "result":"native" if mode == "NORMAL" else "busy","pending":None}])

    def test_ready_motion_restart_and_fallback(self):
        r = roll.Roll({})
        play(r, ["on"], ["wait", 4000], ["ready"], ["wait", 2999], ["ready"],
             ["check", {"left": 1, "panel": "NORMAL"}], ["front", 1],
             ["wait", 2999], ["check", {"panel": "FILM", "left": 1, "mode": "NORMAL"}],
             ["off"], ["on"], ["wait", 11999], ["check", {"phase": "PICK"}],
             ["wait", 1], ["check", {"phase": "NORMAL", "result": "timeout"}],
             ["off"], ["on"], ["rear", 1], ["rear", -1], ["key", "down"],
             ["key", "back"], ["check", {"phase": "NORMAL"}])

    def test_busy_stale_and_retry_before_live(self):
        r = roll.Roll({"mode": "FILM"})
        play(r, ["on"], ["ready"], ["wait", 3000],
             ["reply", "OVF", "ok"], ["check", {"result": "stale", "phase": "DRIVE"}],
             ["reply", "DRIVE", "busy"], ["wait", 5000], ["check", {"rejects": 0}],
             ENTER[0], ["reply", "OVF", "reject"], ENTER[1],
             ["reply", "SYNC", "timeout"], ENTER[2],
             ["check", {"phase": "VERIFY", "rejects": 2}])
        for command in (PRESS, ["front", 1], ["key", "fn2"]):
            self.assertEqual(r.step(command)["result"], "busy")
        play(r, ENTER[3], ["check", {"phase": "FILM", "pending": None, "rejects": 0,
                                   "profile": "single-mechanical", "review": "blocked"}])

    def test_fallback_keeps_progress_and_requires_restore(self):
        for failures in ([["reply", "DRIVE", "reject"]] * 3,
                         [*ENTER[:3], ["reply", "VERIFY", "veto"]]):
            r = roll.Roll({"mode": "FILM", "count": 19, "locked": True})
            play(r, ["on"], ["key", "half"], *failures,
                 ["check", {"phase": "RESTORE", "result": "fallback", "mode": "NORMAL"}],
                 ["reply", "RESTORE", "reject"], PRESS, ["check", {"result": "busy"}],
                 RESTORE, ["check", {"phase": "NORMAL", "view": "native"}],
                 ["off"], ["on"], ["key", "down"], ["key", "ok"], *ENTER,
                 ["check", {"count": 19, "locked": True}])


class Controls(unittest.TestCase):
    def test_ovf_window_and_shortcuts(self):
        r = film(count=8, locked=True)
        play(r, ["key", "window"], ["check", {"view": "OVF+window"}],
             ["eligible", False], ["check", {"view": "OVF"}],
             ["eligible", True], ["check", {"view": "OVF+window"}])
        for key in ("play", "menu", "q", "drive", "view"):
            self.assertEqual(r.step(["key", key])["result"], "blocked")
        for key, field, other in (("fn2", "wb", "fn3"), ("fn3", "look", "fn2")):
            play(r, ["key", key], ["key", "down"], ["key", other],
                 ["check", {"result": "blocked", "menu": field, "preview": 1, field: 0}],
                 ["key", "back"], ["check", {"menu": None, field: 0}],
                 ["key", key], ["key", "up"], ["key", "ok" if key == "fn2" else key],
                 ["check", {field: 2, "count": 8, "locked": True}])

    def test_wheels_do_not_change_size_or_wind(self):
        for size in ("S", "M", "L"):
            r = film(size=size, count=3, locked=True)
            play(r, ["dial", "+3"], ["front", 1], *(16 * [["rear", -1]]),
                 ["check", {"size": size, "aspect": 1, "ev": -15, "result": "limit",
                            "effective": "C", "dial": "+3", "locked": True}])

    def test_switch_normal_and_back(self):
        r = film()
        play(r, PRESS, ["file", 1, "J1", "ok"], ["end", 1, "ok"], PRESS,
             ["off"], ["on"], ["key", "up"], ["key", "ok"], RESTORE,
             ["dial", "+3"], ["dial", "C"], PRESS,
             ["check", {"result": "native", "count": 1, "locked": True, "hint": False}],
             ["off"], ["on"], ["key", "down"], ["wait", 3000], *ENTER,
             ["dial", "C"], ["check", {"mode": "FILM", "locked": True, "hint": False}],
             ["dial", "+3"], ["dial", "C"], ["off"], ["on"], ["wait", 12000], *ENTER,
             ["check", {"count": 1, "locked": False, "phase": "FILM"}])

    def test_first_sample_after_boot_or_entry_only_establishes_position(self):
        for current in ("C", "-3"):
            for before in ([["dial", "+3"], ["off"], ["on"]], [["dial", "+3"]]):
                r = roll.Roll({"mode": "FILM", "count": 35, "locked": True})
                play(r, ["on"], *before, ["wait",12000], *ENTER,
                     ["dial",current], PRESS,
                     ["check",{"result":"locked", "locked":True, "count":35, "pending":None}],
                     ["dial","+3"], ["dial",current], ["check", {"locked":False}])

    def test_unsampled_gap_and_completion_boundary(self):
        r = film()
        play(r, PRESS, ["file", 1, "J1", "ok"], ["dial", "+3"], ["end",1,"ok"],
             ["dial", "C"], ["check", {"locked": True}],
             ["dial", "+3"], ["wait", 5000], ["dial", "-3"], ["check", {"locked": True}],
             ["dial", "+3"], ["dial", "C"], ["check", {"locked": False}])

    def test_all_model_dial_pairs(self):
        for a, b in product(("+3", "-3", "C", "0"), repeat=2):
            with self.subTest(previous=a, current=b):
                r = film(count=1, locked=True)
                state = play(r, ["dial", a], ["dial", "virtual"], ["dial", b])
                self.assertEqual(not state["locked"], (a, b) in {("+3", "C"), ("+3", "-3")})
                self.assertEqual(state["dial"], b)

    def test_hint_has_its_own_lifetime(self):
        r = film(count=2, locked=True)
        play(r, ["key", "half"], ["check", {"hint": False}], PRESS, ["wait", 999],
             PRESS, ["check", {"hint": True}], ["wait", 1],
             ["check", {"hint": False, "locked": True}], PRESS,
             ["check", {"hint": True}], ["dial", "+3"], ["dial", "C"],
             ["check", {"hint": False, "locked": False}])


class Storage(unittest.TestCase):
    def test_all_plans_and_terminal_outcomes(self):
        # 穷举四个合成目的项的非空排列，含缺项、写失败和结束后补发成功。
        for n in range(1, 5):
            for plan in permutations(("J1", "R1", "J2", "R2"), n):
                for values in product(("ok", "fail", None), repeat=n):
                    files = [["file", 1, k, v] for k, v in zip(plan, values) if v]
                    for end in ("ok", "fail", "cancel"):
                        with self.subTest(plan=plan, values=values, end=end):
                            success = end == "ok" and values == ("ok",) * n
                            play(film(), ["shot", list(plan)], *files, ["end", 1, end],
                                 ["end", 1, "ok"], ["check", {"count": int(success),
                                  "locked": success, "pending": None, "result": "stale"}])

    def test_pending_no_early_wind_or_forced_timeout(self):
        r = film()
        play(r, PRESS, ["dial", "+3"], ["dial", "C"], ["file", 1, "J1", "ok"],
             ["wait", 60000], PRESS, ["off"],
             ["check", {"result": "busy", "pending": 1, "count": 0, "hint": False}],
             ["end", 1, "ok"], ["dial", "C"], ["check", {"count": 1, "locked": True}])

    def test_files_and_old_replies(self):
        r = film()
        play(r, ["shot", ["R1", "J2"]], ["file", 1, "J2", "ok"], ["file", 1, "J2", "ok"],
             ["check", {"result": "duplicate", "files": {"R1": None, "J2": "ok"}}],
             ["end", 1, "ok"],
             ["check", {"result": "incomplete", "count": 0, "pending": None}],
             ["off"], ["on"], ["key", "ok"], *ENTER,
             ["shot", ["J1", "R1", "J2", "R2"]], ["file", 1, "R1", "ok"], ["end", 1, "ok"],
             ["check", {"result": "stale", "pending": 2}], ["file", 2, "J1", "fail"],
             *[["file", 2, name, "ok"] for name in ("R2", "J2", "R1", "J1")],
             ["check", {"count": 0}], ["end", 2, "ok"], ["end", 2, "ok"], ["end", 2, "fail"],
             ["check", {"count": 1, "locked": True, "pending": None}])

    def test_bad_file_unplanned_cancel_and_error(self):
        for extra, reason in (([["file", 1, "J1", "fail"]], "ok"),
                              ([["file", 1, "R1", "ok"]], "ok"), ([], "cancel"), ([], "fail")):
            r = film(count=35)
            play(r, PRESS, ["file", 1, "J1", "ok"], *extra, ["end", 1, reason],
                 ["check", {"count": 35, "locked": False, "pending": None, "phase": "FILM"}],
                 ["end", 1, "ok"], PRESS, ["check", {"pending": 2}])

    def test_full_roll_and_new_roll(self):
        r = film()
        for n in range(1, 37):
            play(r, PRESS, ["file", n, "J1", "ok"], ["end", n, "ok"], ["end", n, "ok"],
                 ["check", {"count": n % 36, "panel": f"{n}/36", "locked": n < 36}])
            if n < 36:
                play(r, ["dial", "+3"], ["dial", "C" if n % 2 else "-3"])
        play(r, PRESS, ["check", {"phase": "FINISH", "result": "busy", "hint": False}],
             ["wait", 1200], ["check", {"panel": None, "phase": "FINISH", "mode": "NORMAL"}],
             ["idle"], RESTORE, ["key", "play"], ["check", {"result": "native"}],
             ["off"], ["on"], ["check", {"panel": "NORMAL"}],
             ["key", "down"], ["key", "ok"], *ENTER, ["check", {"panel": "0/36"}])

    def test_finish_overlay_does_not_survive_restart(self):
        r = film(count=35)
        play(r, PRESS, ["file", 1, "J1", "ok"], ["end", 1, "ok"], ["idle"], RESTORE,
             ["wait", 1199], ["check", {"panel": "36/36", "phase": "NORMAL"}],
             ["off"], ["on"], ["check", {"panel": "NORMAL", "count": 0}])


class Input(unittest.TestCase):
    @staticmethod
    def cli(*args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = roll.main(args)
        return status, out.getvalue(), err.getvalue()

    def fixture(self, data, inode=1, size=None):
        name = os.path.join("alias", "输入.json")
        info = os.stat_result((stat.S_IFREG, 1, 1, 1, 0, 0,
                               len(data) if size is None else size, 0, 0, 0))
        actual = os.stat_result((stat.S_IFREG, inode, 1, 1, 0, 0, len(data), 0, 0, 0))
        with patch.object(roll.Path, "lstat", autospec=True, return_value=info) as inspect, \
                patch.object(os, "fstat", return_value=actual), \
                patch("builtins.open", mock_open(read_data=data)):
            result = self.cli("replay", name)
            inspect.assert_called_once_with(roll.Path(name))
            return result

    def test_cli_roundtrip_and_failed_check(self):
        status, text, err = self.cli("demo", "--json")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(text), roll.demo())
        expected = self.cli("demo")
        self.assertEqual(expected[0], 0)
        self.assertIn("断言通过", expected[1])
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                self.assertEqual(self.fixture(text.encode(encoding)), expected)
        status, _, err = self.fixture(b'{"events":[["on"],["check",{"count":false}]]}')
        self.assertEqual(status, 2)
        self.assertIn("第 2 步", err)
        self.assertIn("count", err)

    def test_format_and_state_errors(self):
        for event in ([], ["unknown"], ["on", 1], ["wait", 0], ["wait", True],
                      ["rear", False], ["dial", "c"], ["reply", "OVF", "timeout"],
                      ["file", 0, "J1", "ok"], ["shot", []], ["shot", ["J1", "J1"]],
                      ["shot", ["path"]], ["check", {}], ["check", {"wrong": None}]):
            with self.subTest(event=event), self.assertRaises(ValueError):
                roll.replay({"events": [["on"], event]})
        for start in ({"count": 36}, {"count": True}, {"locked": True}, {"mode": "manual"}):
            with self.assertRaises(ValueError):
                roll.replay({"start": start, "events": [["on"]]})
        for data in ({}, {"events": []}, {"events": [["on"]] * 1025}, {"events": [["off"]]}):
            with self.assertRaises(ValueError):
                roll.replay(data)

    def test_invalid_json_and_non_regular_paths(self):
        for raw in (b"", b"\xff", b"{", b" " * (roll.LIMIT + 1),
                    b'{"events":[],"events":[["on"]]}', b"NaN", b"1.0"):
            self.assertEqual(self.fixture(raw)[0], 2)
        raw = b'{"events":[["on"]]}'
        self.assertEqual(self.fixture(raw, inode=2)[0], 2)
        self.assertEqual(self.fixture(raw, size=len(raw) - 1)[0], 2)
        with patch("builtins.open") as opened, patch.object(roll.Path, "lstat") as inspect:
            for path in ("-", "input.txt", "//share/input.json", r"\\share\input.json",
                         "file:input.json"):
                self.assertEqual(self.cli("replay", path)[0], 2)
            inspect.assert_not_called()
            for kind in (stat.S_IFDIR, stat.S_IFIFO, stat.S_IFLNK):
                inspect.return_value = os.stat_result((kind, 1, 1, 1, 0, 0, 1, 0, 0, 0))
                self.assertEqual(self.cli("replay", "输入.json")[0], 2)
            opened.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
