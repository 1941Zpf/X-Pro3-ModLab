"""Standalone tests for the local X-Pro3 controls and exposure math."""

import json
from math import isfinite, log2
import unittest

from emulator.xpro3_body.exposure import DIALS, adjust, initial, meter, project, turn


def at(**marks):
    """Reach every requested mark using only the public mechanical API."""
    state = initial()
    for dial, mark in marks.items():
        stops = DIALS[dial]
        steps = stops.index(mark) - stops.index(state[dial])
        state = turn(state, dial, steps, unlock=dial == "speed", lifted=dial == "iso")
    return state


class BodyControls(unittest.TestCase):
    def test_initial_contract_and_copy(self):
        s = initial()
        self.assertEqual({k: s[k] for k in DIALS},
                         dict(speed="A", iso="A", aperture="A", ev_dial="0"))
        self.assertEqual(project(s, {}), dict(speed="AUTO", iso="AUTO", aperture="AUTO",
                                              ev=0, ev_dial="0"))
        self.assertEqual(json.loads(json.dumps(s)), s)
        self.assertIsNot(s, initial())
        self.assertEqual(len(DIALS["aperture"]), 23)
        self.assertEqual(len(DIALS["ev_dial"]), 20)
        for dial, stops in DIALS.items():
            self.assertIsInstance(stops, tuple)
            self.assertEqual(len(stops), len(set(stops)))
            for mark in stops:
                self.assertIsInstance(mark, str)
                state = at(**{dial: mark})
                self.assertEqual(state[dial], mark)
                json.dumps(meter(state, {}, 13), allow_nan=False)
        self.assertEqual(initial(), s)

    def test_a_lock_and_pull_up_are_independent(self):
        s = initial()
        for dial in ("speed", "iso"):
            result = turn(s, dial, 1)
            self.assertEqual(result, s)
            self.assertIsNot(result, s)
        iso = turn(s, "iso", 1, lifted=True)
        self.assertEqual((iso["iso"], iso["speed"]), ("160", "A"))
        self.assertEqual(turn(iso, "iso", 2, unlock=True), iso)
        fast = turn(iso, "speed", 1, unlock=True)
        self.assertEqual(fast["speed"], "8000")
        self.assertEqual(turn(fast, "speed", -1), iso)
        self.assertEqual(turn(fast, "speed", 1)["speed"], "4000")
        self.assertEqual(turn(iso, "iso", -1, lifted=True), s)

    def test_ev_stops_and_separate_command_memory(self):
        for third in range(-9, 10):
            state = turn(initial(), "ev_dial", third)
            p = project(state, {})
            self.assertEqual(p["ev"], third)
            self.assertAlmostEqual(float(p["ev_dial"]), third / 3)
            if third % 3 == 0:
                self.assertEqual(p["ev_dial"], state["ev_dial"])
            self.assertEqual(adjust(state, "ev", -1, {}), state)
            self.assertEqual(meter(state, {}, 13)["ev"], round(third / 3, 3))
        self.assertEqual(turn(initial(), "ev_dial", 1)["ev_dial"], "+1/3")
        c = turn(initial(), "ev_dial", 10)
        self.assertEqual(c["ev_dial"], "C")
        hi = adjust(c, "ev", 100, {})
        lo = adjust(hi, "ev", -100, {})
        self.assertEqual(project(hi, {})["ev"], 15)
        self.assertEqual(project(lo, {})["ev"], -15)
        self.assertEqual(meter(hi, {}, 13)["ev"], 5)
        physical = turn(hi, "ev_dial", -1)
        self.assertEqual(project(physical, {})["ev"], 9)
        self.assertEqual(turn(physical, "ev_dial", 1), hi)

    def test_film_forces_c_and_still_without_moving_dials(self):
        s = at(ev_dial="-3", speed="B")
        cfg = dict(film_mode=True, drive="movie", shutter="ES")
        updated = adjust(s, "ev", 15, cfg)
        self.assertEqual(updated["ev_dial"], "-3")
        p = project(updated, cfg)
        self.assertEqual((p["ev_dial"], p["ev"], p["speed"]), ("C", 15, 1 / 30))
        self.assertEqual(meter(updated, cfg, 0)["ev"], 5)
        self.assertEqual(project(updated, {})["ev"], -9)
        self.assertEqual(project(updated, dict(film_mode="OFF"))["ev"], -9)
        self.assertEqual(s["ev"], 0)

    def test_iso_c_and_extensions(self):
        for mark in ("A", "160", "12800"):
            state = at(iso=mark)
            self.assertEqual(adjust(state, "iso", 1, {}), state)
        c = at(iso="C")
        self.assertEqual([project(adjust(c, "iso", i, {}), {})["iso"]
                          for i in range(-3, 2)], [80, 100, 125, 160, 200])
        hi = adjust(c, "iso", 100, {})
        self.assertEqual(project(hi, {})["iso"], 51200)
        self.assertEqual(project(adjust(hi, "iso", -1, {}), {})["iso"], 25600)
        self.assertEqual(project(hi, dict(shutter="ES"))["iso"], 12800)
        self.assertEqual(project(hi, dict(drive="es_crop"))["iso"], 12800)
        self.assertEqual(project(hi, dict(drive="sports", shutter="ES"))["iso"], 51200)
        low = adjust(c, "iso", -100, {})
        self.assertEqual(project(low, dict(shutter="ES"))["iso"], 160)
        self.assertEqual(project(low, {})["iso"], 80)

    def test_aperture_ring_priority_and_command(self):
        s = initial()
        cfg = dict(aperture_a="COMMAND")
        self.assertEqual(adjust(s, "aperture", 1, {}), s)
        self.assertEqual(meter(s, cfg, 12)["mode"], "A")
        open_lens = adjust(s, "aperture", -30, cfg)
        self.assertEqual(project(open_lens, cfg)["aperture"], 1.4)
        self.assertEqual(project(adjust(open_lens, "aperture", 1, cfg), cfg)["aperture"], 1.6)
        self.assertEqual(project(adjust(s, "aperture", 30, cfg), cfg)["aperture"], 16)
        on_ring = turn(open_lens, "aperture", 1)
        self.assertEqual(project(on_ring, cfg)["aperture"], 16)
        self.assertEqual(adjust(on_ring, "aperture", -3, cfg), on_ring)
        self.assertEqual(project(open_lens, {})["aperture"], "AUTO")

    def test_sync_mark_and_fine_speed_reset(self):
        s = at(speed="250")
        for offset, value in zip((-20, -1, 0, 1, 20), (160, 200, 250, 320, 400)):
            self.assertEqual(project(adjust(s, "speed", offset, {}), {})["speed"], value)
        fine = adjust(s, "speed", 2, {})
        self.assertEqual(project(turn(fine, "speed", 1), {})["speed"], 125)
        self.assertEqual(project(turn(fine, "speed", -1), {})["speed"], 500)

    def test_shutter_variants_and_switch_back(self):
        s = at(speed="8000", iso="C")
        s = adjust(s, "iso", 100, {})
        for kind in ("MS", "EFCS", "EFCS+MS", "ES", "MS+ES", "EFCS+MS+ES"):
            cfg = dict(shutter=kind)
            fast = adjust(s, "speed", 100, cfg)
            p = project(fast, cfg)
            electronic = "ES" in kind.split("+")
            self.assertEqual(p["speed"], 32000 if electronic else 8000)
            self.assertEqual(p["iso"], 12800 if electronic else 51200)
            self.assertEqual(project(fast, {})["speed"], 8000)
            self.assertEqual(project(adjust(fast, "speed", -1, {}), {})["speed"], 6400)

    def test_t_all_speeds_and_memory(self):
        cfg = dict(shutter="MS+ES")
        t = adjust(at(speed="T"), "speed", -1000, cfg)
        self.assertEqual(project(t, cfg)["speed"], 1 / 900)
        self.assertEqual(meter(t, cfg, 1)["speed"], 1 / 900)
        values = []
        for _ in range(100):
            values.append(project(t, cfg)["speed"])
            faster = adjust(t, "speed", 1, cfg)
            if faster == t:
                break
            self.assertEqual(adjust(faster, "speed", -1, cfg), t)
            t = faster
        self.assertEqual(values, sorted(set(values)))
        self.assertTrue({1 / 30, 1, 125, 250, 8000, 32000}.issubset(values))
        self.assertEqual(values[-1], 32000)
        self.assertEqual(project(t, {})["speed"], 8000)
        self.assertEqual(turn(turn(t, "speed", 1), "speed", -1), t)

    def test_cinema_speed_recall_uses_nearest_still_stop(self):
        movie = dict(drive="movie", fps=24, video="FHD")
        for rate, still in ((24, 25), (48, 50), (96, 100), (120, 125), (240, 250)):
            state = dict(at(speed="T"), t_speed=rate)
            self.assertEqual(project(state, movie)["speed"], rate)
            self.assertEqual(project(state, {})["speed"], still)
            self.assertGreater(project(adjust(state, "speed", 1, {}), {})["speed"], still)
            self.assertEqual(state["t_speed"], rate)
        for value in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                project(dict(at(speed="T"), t_speed=value), {})

    def test_bulb(self):
        auto = at(speed="B")
        manual = at(speed="B", aperture="4")
        self.assertEqual(project(auto, dict(bulb_seconds=99))["speed"], 1 / 30)
        self.assertEqual(project(manual, dict(bulb_seconds=2.5))["speed"], 0.4)
        self.assertEqual(meter(manual, dict(bulb_seconds=4000), 0)["speed"], 1 / 3600)
        self.assertEqual(meter(manual, dict(bulb_seconds=0.00001), 12)["speed"], 8000)
        for s in (auto, manual):
            self.assertEqual(project(s, dict(shutter="ES", bulb_seconds=42))["speed"], 1)
            self.assertEqual(adjust(s, "speed", 1, {}), s)
        with self.assertRaises(ValueError):
            project(manual, dict(bulb_seconds=0))


class ExposureMath(unittest.TestCase):
    def test_modes_and_ev100(self):
        # EV100 10 at ISO 200 has the exact solution f/4 and 1/128 s.
        cfg = dict(focal=23, meter="spot", scene_ev=-8)
        for mode, speed, aperture in (("P", "A", "A"), ("A", "A", "4"),
                                      ("S", "125", "A"), ("M", "125", "4")):
            s = at(speed=speed, aperture=aperture, iso="200")
            result = meter(s, cfg, 10)
            self.assertEqual(set(result), {"mode", "ev", "bias", "iso", "aperture",
                                           "speed", "meter", "focal", "source"})
            self.assertEqual(result["mode"], mode)
            self.assertEqual(result["focal"], 23)
            self.assertEqual(result["meter"], "spot")
            self.assertEqual(result["source"], "host-optics")
            self.assertEqual(result["iso"], 200)
            if mode in ("S", "M"):
                self.assertEqual(result["speed"], 125)
            if mode in ("A", "M"):
                self.assertEqual(result["aperture"], 4)
            if mode == "A":
                self.assertEqual(result["speed"], 128)
            expected = log2(128 / 125) if mode == "M" else 0
            self.assertEqual(result["bias"], round(expected, 3))
            self.assertEqual(meter(s, cfg, 10, -1.25)["bias"], round(expected - 1.25, 3))

    def test_compensation_sign_and_manual_iso(self):
        a = at(aperture="4", iso="200", ev_dial="+1")
        self.assertEqual(meter(a, {}, 10)["speed"], 64)
        self.assertEqual(meter(a, {}, 10)["bias"], 1)
        s = at(speed="125", aperture="4", ev_dial="+1")
        scene = log2(125 * 4 ** 2 / 2)
        auto = meter(s, {}, scene)
        self.assertEqual((auto["iso"], auto["ev"], auto["bias"]), (400, 1, 1))
        fixed = meter(at(speed="125", aperture="4", ev_dial="+1", iso="200"), {}, scene)
        self.assertEqual((fixed["iso"], fixed["ev"], fixed["bias"]), (200, 0, 0))

    def test_auto_presets_and_soft_limit(self):
        s = at(aperture="4")
        for slot, high in enumerate((800, 1600, 3200), 1):
            cfg = dict(iso_auto=slot)
            self.assertEqual(meter(s, cfg, 16)["iso"], 160)
            middle = meter(s, cfg, log2(60 * 4 ** 2 / 4))
            self.assertEqual(middle["iso"], 400)
            self.assertAlmostEqual(middle["speed"], 60)
            dark = meter(s, cfg, 2)
            self.assertEqual(dark["iso"], high)
            self.assertLess(dark["speed"], 60)
            self.assertEqual(dark["bias"], 0)
            for other in {1, 2, 3} - {slot}:
                cfg[f"auto_max{other}"] = 12800
            self.assertEqual(meter(s, cfg, 2), dark)
            cfg.update({f"auto_min{slot}": 6400, f"auto_max{slot}": 1250})
            self.assertEqual(meter(s, cfg, 13)["iso"], 1250)
            self.assertEqual(cfg[f"auto_min{slot}"], 6400)

    def test_auto_threshold_by_focal_and_per_slot(self):
        a = at(aperture="4")
        for slot in (1, 2, 3):
            cfg = dict(iso_auto=slot, focal=50)
            cfg[f"auto_min{slot}"] = 200
            cfg[f"auto_max{slot}"] = 12800
            for mark, expected in (("AUTO", 50), (4, 4), (500, 500)):
                cfg[f"auto_speed{slot}"] = mark
                ev = log2(expected * 4 ** 2 / 8)
                result = meter(a, cfg, ev)
                self.assertEqual(result["iso"], 800)
                self.assertAlmostEqual(result["speed"], expected)
                self.assertEqual(meter(a, cfg, ev + 4)["iso"], 200)
        s = at(speed="125")
        self.assertEqual(meter(s, dict(auto_speed1=4), 5), meter(s, dict(auto_speed1=500), 5))
        self.assertEqual(meter(s, {}, 3)["iso"], 800)
        self.assertEqual(meter(s, {}, 3)["aperture"], 1.4)

    def test_program_shift_and_inhibitors(self):
        s = initial()
        cfg = dict(dynamic="DR100")
        before = meter(s, cfg, 13)
        shifted = adjust(s, "shift", 3, cfg)
        self.assertEqual(shifted, adjust(s, "speed", 3, cfg))
        after = meter(shifted, cfg, 13)
        self.assertEqual(after["mode"], "P")
        self.assertEqual(after["iso"], before["iso"])
        self.assertAlmostEqual(after["speed"], before["speed"] * 2)
        self.assertLess(after["aperture"], before["aperture"])
        self.assertEqual(after["bias"], before["bias"])
        self.assertEqual(adjust(shifted, "speed", -3, cfg), s)
        self.assertEqual(turn(shifted, "aperture", 1)["shift"], 0)
        self.assertEqual(turn(shifted, "speed", 1, unlock=True)["shift"], 0)
        for block in (dict(dynamic="AUTO"), dict(flash_mode="TTL"), dict(flash_ttl=True),
                      dict(fl_external="ON", fl_mode="TTL"), dict(drive="movie"),
                      dict(fl_external="ON", fl_type="MASTER", fl_a_mode="TTL%")):
            disabled = {**cfg, **block}
            self.assertEqual(adjust(s, "shift", 1, disabled), s)
            self.assertEqual(meter(shifted, disabled, 13), meter(s, disabled, 13))
        self.assertEqual(adjust(s, "speed", 1, {}), s)
        for allowed in (dict(fl_external="OFF", fl_mode="TTL"),
                        dict(fl_external="ON", fl_type="X"), dict(fl_external="ON", fl_mode="M")):
            self.assertEqual(adjust(s, "speed", 3, {**cfg, **allowed}), shifted)
        for manual in (at(aperture="4"), at(speed="125"), at(speed="125", aperture="4")):
            self.assertEqual(adjust(manual, "shift", 1, cfg), manual)

    def test_flash_sync_recomputes_ambient_exposure(self):
        state = at(aperture="4", iso="200")
        light = dict(fl_external="ON")
        ambient = meter(state, {}, 14)
        self.assertEqual(ambient["speed"], 2048)
        synced = meter(state, light, 14)
        self.assertEqual(synced["speed"], 250)
        self.assertEqual(synced["bias"], round(log2(2048 / 250), 3))
        for options in (dict(fl_ready="OFF"), dict(fl_mode="OFF"), dict(fl_sync="FP"),
                        dict(shutter="ES"), dict(drive="burst"), dict(drive="hdr"),
                        dict(fl_ttl_mode="AUTO", scene_ev=3)):
            self.assertEqual(meter(state, dict(light, **options), 14), ambient)
        fast = dict(light, shutter="MS+ES", fl_sync="FP")
        self.assertEqual(meter(state, fast, 18)["speed"], 8000)
        self.assertEqual(meter(at(speed="500", aperture="4"), light, 14)["speed"], 500)
        self.assertEqual(light, {"fl_external": "ON"})

    def test_limits_and_clipped_bias(self):
        for cfg, ceiling in (({}, 8000), (dict(shutter="ES"), 32000)):
            for s, floor in ((initial(), 1 / 4), (at(aperture="4"), 1 / 30)):
                dark = meter(s, cfg, -22)
                bright = meter(s, cfg, 32)
                self.assertEqual(dark["speed"], floor)
                self.assertLess(dark["bias"], 0)
                self.assertEqual(bright["speed"], ceiling)
                self.assertGreater(bright["bias"], 0)
        self.assertEqual(meter(at(speed="125"), {}, 30)["aperture"], 16)

    def test_program_shift_holds_exposure_at_both_rails(self):
        for shutter, high in (("MS", 8000), ("MS+ES", 32000)):
            cfg = dict(shutter=shutter, dynamic="DR100")
            for scene in (-35, -4, 0, 3, 5, 7.5, 11, 13, 17, 22, 35):
                s = initial()
                baseline = meter(s, cfg, scene)
                last = 0
                for step in range(-22, 23):
                    result = meter(adjust(s, "shift", step, cfg), cfg, scene)
                    self.assertEqual(result["iso"], baseline["iso"])
                    self.assertEqual(result["bias"], baseline["bias"])
                    self.assertTrue(1.4 <= result["aperture"] <= 16)
                    self.assertTrue(1 / 4 <= result["speed"] <= high)
                    self.assertGreaterEqual(result["speed"], last)
                    last = result["speed"]

    def test_movie_clips_without_changing_still_memory(self):
        movie = dict(drive="movie", fps=60, video="FHD", shutter="ES")
        s = at(speed="T", iso="C", ev_dial="C")
        s = adjust(adjust(adjust(s, "speed", -100, {}), "iso", 100, {}), "ev", 15, {})
        original = s.copy()
        p = project(s, movie)
        self.assertEqual((p["iso"], p["speed"], p["ev"]), (25600, 60, 6))
        self.assertEqual(project(s, dict(movie, video="DCI 4K"))["speed"], 30)
        self.assertEqual(project(s, dict(movie, f_log="ON"))["iso"], 12800)
        self.assertEqual(project(adjust(s, "ev", -1, movie), movie)["ev"], 5)
        self.assertEqual(meter(at(ev_dial="-3"), movie, 8)["ev"], -2)
        self.assertEqual(meter(at(ev_dial="+3"), movie, 8)["ev"], 2)
        self.assertEqual(meter(initial(), movie, -20)["speed"], 60)
        self.assertEqual(meter(initial(), movie, 32)["speed"], 8000)
        self.assertEqual(meter(initial(), dict(movie, f_log=True), 15)["iso"], 640)
        self.assertEqual(project(s, {})["speed"], 1 / 900)
        self.assertEqual(project(s, {})["iso"], 51200)
        self.assertEqual(project(s, {})["ev"], 15)
        self.assertEqual(s, original)

    def test_capture_rate_and_movie_menu(self):
        t = at(speed="T")
        for opts, fps in ((dict(fps=23.98), 23.98), (dict(fps=59.94), 59.94),
                          (dict(mv_hfr="120_24"), 120), (dict(mv_hfr="100_50"), 100)):
            cfg = dict(opts, drive="movie", video="FHD", mv_flog="ON")
            short = adjust(t, "speed", -100, cfg)
            p = project(short, cfg)
            self.assertEqual(p["speed"], fps)
            self.assertEqual(meter(short, cfg, 14)["iso"], 640)
            self.assertEqual(adjust(short, "speed", -1, cfg), short)
            faster = adjust(short, "speed", 1, cfg)
            self.assertGreater(project(faster, cfg)["speed"], fps)
            self.assertEqual(adjust(faster, "speed", -1, cfg), short)
            self.assertEqual(project(at(speed="B"), cfg)["speed"], fps)

    def test_auto_iso_gain_and_bracket_limits(self):
        for settings, expected in ((dict(dynamic="DR200"), 320), (dict(dynamic="DR400"), 640),
                                   (dict(iq_d_priority="STRONG"), 640),
                                   (dict(dynamic="DR400", auto_max1=400), 400),
                                   (dict(drive="movie", mv_dynamic="DR200"), 320),
                                   (dict(drive="dr_bkt"), 640)):
            self.assertEqual(meter(initial(), settings, 13)["iso"], expected)
        low = adjust(at(iso="C"), "iso", -3, {})
        self.assertEqual(project(low, dict(drive="hdr"))["iso"], 160)
        self.assertEqual(project(low, dict(drive="dr_bkt"))["iso"], 640)
        self.assertEqual(project(low, {})["iso"], 80)

    def test_numeric_sweep_and_purity(self):
        for cfg in (dict(dynamic="DR100"), dict(shutter="ES", drive="movie", fps=24),
                    dict(shutter="MS+ES", iso_auto=3, auto_speed3="AUTO")):
            snapshot = cfg.copy()
            for speed in DIALS["speed"]:
                for aperture in ("A", "1.4", "16"):
                    for iso in ("A", "C", "12800"):
                        s = at(speed=speed, aperture=aperture, iso=iso)
                        original = s.copy()
                        for scene in (-20, 0, 9, 15, 38):
                            reading = meter(s, cfg, scene)
                            self.assertGreater(reading["speed"], 0)
                            self.assertTrue(isfinite(reading["bias"]))
                            self.assertTrue(1.4 <= reading["aperture"] <= 16)
                            self.assertEqual(reading, meter(s, cfg, scene))
                        self.assertEqual(s, original)
            self.assertEqual(cfg, snapshot)

    def test_invalid_inputs(self):
        s = initial()
        with self.assertRaises(ValueError):
            turn(s, "speed", True)
        with self.assertRaises(ValueError):
            turn(s, "unknown", 1)
        with self.assertRaises(ValueError):
            adjust(s, "unknown", -1, {})
        with self.assertRaises(ValueError):
            meter(s, {}, float("nan"))
        with self.assertRaises(ValueError):
            meter(s, dict(iso_auto=4), 12)


if __name__ == "__main__":
    unittest.main()
