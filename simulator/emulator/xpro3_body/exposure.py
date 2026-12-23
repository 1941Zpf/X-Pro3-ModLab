"""Dial state and EV100 exposure calculations for a virtual camera.

Shutter speeds are reciprocal seconds. Increasing a dial's command value
raises the speed, ISO, f-number or compensation. Positive program shifts
select a faster shutter. The caller supplies scene brightness and bulb time.
"""

from bisect import bisect_right
from math import isfinite, log2, sqrt

from ..xpro3_sim.config import ISO, STOPS


_ISO = ISO[1:]
_COMMAND_ISO = (80, 100, 125) + _ISO + (25600, 51200)
_F = (1.4, 1.6, 1.8, 2, 2.2, 2.5, 2.8, 3.2, 3.6, 4, 4.5, 5, 5.6, 6.4,
      7.1, 8, 9, 10, 11, 13, 14, 16)


def _shutter_steps():
    """Build a nominal third-stop scale from the simulator's full stops."""
    short = []
    for base in STOPS[1:]:
        if base >= 125:
            break
        short.append(base)
        # Round fractional stops to readable dial marks.
        for step in (1, 2):
            value = base * 2 ** (step / 3)
            if base < 4:
                short.append(round(value, 1))
            else:
                unit = 1 if base < 15 else 5 if base < 60 else 10
                short.append(unit * round(value / unit))

    # Mirror the first minute in seconds. Use whole stops for long exposures.
    seconds = [n for n in short if 1 < n <= 60]
    seconds.extend((120, 240, 480, 900))
    # Fast shutter denominators and ISO use the same nominal third stops.
    fast = (125, *_ISO, *(2 * n for n in _ISO if n >= 8000), 32000)
    return tuple(1 / n for n in reversed(seconds)) + tuple(short) + fast


_STOPS = _shutter_steps()
_MOVIE_STOPS = tuple(sorted(set(_STOPS).union((24, 48, 96, 120, 240))))
_PLUS = ("+1/3", "+2/3", "+1", "+1 1/3", "+1 2/3", "+2", "+2 1/3", "+2 2/3", "+3")
DIALS = dict(
    speed=("A", *map(str, reversed(STOPS[1:])), "T", "B"),
    iso=("A", *map(str, _ISO), "C"),
    ev_dial=(*("-" + s[1:] for s in reversed(_PLUS)), "0", *_PLUS, "C"),
    aperture=("A", *map(str, reversed(_F))),
)


def initial():
    """Return independent, JSON-safe dial positions and command memories."""
    return dict(speed="A", iso="A", ev_dial="0", aperture="A",
                fine=0, t_speed=125, command_iso=160, command_aperture=5.6,
                ev=0, shift=0)


def _clip(x, low, high):
    return min(high, max(low, x))


def _step(stops, value, steps):
    return stops[_clip(stops.index(value) + steps, 0, len(stops) - 1)]


def _steps(steps):
    if type(steps) is not int:
        raise ValueError("拨盘步数必须是整数")


def turn(state, dial, steps, *, unlock=False, lifted=False):
    """Move one physical control. An engaged lock leaves the copy unchanged."""
    _steps(steps)
    if dial not in DIALS:
        raise ValueError("未知的机身拨盘")
    out = state.copy()
    if dial == "iso" and not lifted:
        return out
    if dial == "speed" and state[dial] == "A" and not unlock:
        return out
    stops = DIALS[dial]
    if dial == "ev_dial":
        # The compensation dial wraps from C to the lowest setting.
        out[dial] = stops[(stops.index(state[dial]) + steps) % len(stops)]
    else:
        out[dial] = _step(stops, state[dial], steps)
    if out[dial] != state[dial]:
        if dial == "speed":
            out["fine"] = 0
        if dial in ("speed", "aperture"):
            out["shift"] = 0
    return out


def _drive(settings):
    if settings.get("film_mode") is True:
        return "still"
    drive = settings.get("drive", "still")
    if drive == "still" and settings.get("drv_sports") == "ON":
        return "sports"
    return drive


def _shutter(settings):
    if settings.get("film_mode") is True or _drive(settings) == "sports":
        return "MS"
    if _drive(settings) in ("es_burst", "es_crop"):
        return "ES"
    return settings.get("shutter", "MS")


def _speed_range(settings):
    if _drive(settings) == "movie":
        # One frame is the longest integration in this model. Match config's
        # effective 4K frame rate even when handed unprojected menu settings.
        fps = settings.get("fps", 30)
        capture = settings.get("mv_hfr", "OFF").partition("_")[0]
        if capture in ("100", "120"):
            fps = int(capture)
        elif "4K" in settings.get("video", "4K"):
            fps = {50: 25, 59.94: 29.97}.get(fps, min(fps, 30))
        return max(1, fps), 8000
    fast = 32000 if "ES" in _shutter(settings).split("+") else 8000
    return 1 / 900, fast


def _iso_range(settings, speed):
    drive = _drive(settings)
    if drive == "movie":
        if settings.get("f_log", settings.get("mv_flog")) in (True, "ON"):
            return 640, 12800
        return 160, 25600
    if drive == "dr_bkt":
        return 640, 12800
    if drive == "hdr" or _shutter(settings) == "ES" or (speed != "AUTO" and speed > 8000):
        return 160, 12800
    return 80, 51200


def _aperture(state, settings):
    if state["aperture"] != "A":
        return float(state["aperture"])
    if settings.get("aperture_a", settings.get("su_aperture_a")) == "COMMAND":
        return state["command_aperture"]
    return "AUTO"


def _ttl(settings):
    if _shutter(settings) == "ES" or _drive(settings) == "hdr":
        return False
    if settings.get("flash_mode") == "TTL" or settings.get("flash_ttl") in (True, "ON"):
        return True
    if settings.get("fl_external") != "ON" or settings.get("fl_type") == "X":
        return False
    if settings.get("fl_type") == "MASTER":
        modes = {settings.get(f"fl_{g}_mode", "TTL" if g == "a" else "OFF") for g in "abc"}
        # Any group set to repeating flash overrides the other two groups.
        return "MULTI" not in modes and bool(modes & {"TTL", "TTL%"})
    return settings.get("fl_mode", "TTL") == "TTL"


def _can_shift(state, settings):
    return (state["speed"] == "A" and _aperture(state, settings) == "AUTO"
            and _drive(settings) != "movie" and settings.get("dynamic", "AUTO") != "AUTO"
            and not _ttl(settings))


def _time_value(state, settings):
    value = state["t_speed"]
    scale = _MOVIE_STOPS if _drive(settings) == "movie" else _STOPS
    if value in scale:
        return value
    # Recall a frame-rate-specific setting at the nearest available EV.
    if not isfinite(value) or value <= 0:
        raise ValueError("T 档速度必须为有限正数")
    return min(scale, key=lambda stop: abs(log2(stop) - log2(value)))


def _speed(state, settings, aperture):
    mark = state["speed"]
    if mark == "A":
        return "AUTO"
    slow, fast = _speed_range(settings)
    if mark == "B":
        if _drive(settings) == "movie":
            return slow
        if _shutter(settings) == "ES":
            return 1
        seconds = 30 if aperture == "AUTO" else settings.get("bulb_seconds", 1)
        if not isfinite(seconds) or seconds <= 0:
            raise ValueError("B 门时长必须为正数")
        # Bulb in a hybrid mode still uses the mechanical shutter.
        return 1 / _clip(seconds, 1 / 8000, 3600)
    value = _time_value(state, settings) if mark == "T" else _step(_STOPS, int(mark), state["fine"])
    return _clip(value, slow, fast)


def _command_ev(state, settings):
    return settings.get("film_mode") is True or state["ev_dial"] == "C"


def adjust(state, role, steps, settings):
    """Operate an assigned command dial. Inactive assignments are harmless."""
    _steps(steps)
    out = state.copy()
    if role not in ("speed", "shift", "aperture", "iso", "ev"):
        raise ValueError("未知的指令拨盘功能")
    if not steps or (_drive(settings) == "movie" and settings.get("mv_silent") == "ON"):
        return out
    if role == "ev":
        # Fixed ISO in M rejects compensation writes. Keep the C memory
        # available for the next auto-ISO or automatic exposure mode.
        if state["iso"] != "A" and state["speed"] != "A" and _aperture(state, settings) != "AUTO":
            return out
        if _command_ev(state, settings):
            bound = 6 if _drive(settings) == "movie" else 15
            current = _clip(state["ev"], -bound, bound)
            selected = _clip(current + steps, -bound, bound)
            if selected != current:
                out["ev"] = selected
    elif role == "iso":
        if state["iso"] == "C":
            speed = _speed(state, settings, _aperture(state, settings))
            low, high = _iso_range(settings, speed)
            current = _clip(state["command_iso"], low, high)
            selected = _clip(_step(_COMMAND_ISO, current, steps), low, high)
            if selected != current:
                out["command_iso"] = selected
    elif role == "aperture":
        if state["aperture"] == "A" and _aperture(state, settings) != "AUTO":
            out["command_aperture"] = _step(_F, state["command_aperture"], steps)
    elif role == "shift" or state["speed"] == "A":
        if _can_shift(state, settings):
            out["shift"] = _clip(state["shift"] + steps, 1 - len(_F), len(_F) - 1)
    elif state["speed"] != "B":
        slow, fast = _speed_range(settings)
        if state["speed"] == "T":
            # The last nominal time at or below a fractional frame rate
            # represents the exact one-frame endpoint when projected.
            scale = _MOVIE_STOPS if _drive(settings) == "movie" else _STOPS
            first = bisect_right(scale, slow) - 1
            stops = scale[first:bisect_right(scale, fast)]
            current = _clip(_time_value(state, settings), stops[0], stops[-1])
            selected = _step(stops, current, steps)
            if selected != current:
                out["t_speed"] = selected
        else:
            # Allow two intermediate clicks on either side. At 8000 the
            # electronic shutter opens six additional clicks up to 32000.
            base = _STOPS.index(int(state["speed"]))
            last = _STOPS.index(fast) - base
            upper = last if state["speed"] == "8000" else min(2, last)
            lower = min(upper, max(-2, bisect_right(_STOPS, slow) - 1 - base))
            current = _clip(state["fine"], lower, upper)
            selected = _clip(current + steps, lower, upper)
            if selected != current:
                out["fine"] = selected
    return out


def project(state, settings):
    """Return the five exposure settings consumed by the simulator."""
    aperture = _aperture(state, settings)
    speed = _speed(state, settings, aperture)
    iso = state["iso"]
    if iso == "A":
        iso = "AUTO"
    else:
        iso = state["command_iso"] if iso == "C" else int(iso)
        iso = _clip(iso, *_iso_range(settings, speed))
    command = _command_ev(state, settings)
    thirds = state["ev"] if command else DIALS["ev_dial"].index(state["ev_dial"]) - len(_PLUS)
    if _drive(settings) == "movie":
        thirds = _clip(thirds, -6, 6)
    dial = str(thirds / 3 if thirds % 3 else thirds // 3)
    if thirds > 0:
        dial = "+" + dial
    if command:
        dial = "C"
    return dict(speed=speed, iso=iso, aperture=aperture, ev=thirds, ev_dial=dial)


def _auto_limits(settings, focal):
    slot = settings.get("iso_auto", 1)
    if type(slot) is not int or slot not in (1, 2, 3):
        raise ValueError("自动感光度组应为 1、2 或 3")
    low = settings.get(f"auto_min{slot}", 160)
    high = settings.get(f"auto_max{slot}", (800, 1600, 3200)[slot - 1])
    slow = settings.get(f"auto_speed{slot}", 60)
    if low not in _ISO or high not in _ISO or high < 400:
        raise ValueError("自动感光度上下限超出范围")
    if slow == "AUTO":
        slow = focal
    elif not 4 <= slow <= 500:
        raise ValueError("最低快门速度应在 1/4 至 1/500 秒之间")
    floor, _ = _iso_range(settings, "AUTO")
    high = max(floor, high)
    # Match the quality and movie menus. With fixed ISO the image pipeline
    # can lower DR instead. In auto the required gain can be supplied here.
    drive = _drive(settings)
    if drive not in ("hdr", "dr_bkt"):
        dr = settings.get("dynamic")
        if drive == "movie":
            dr = settings.get("mv_dynamic", dr)
        elif settings.get("iq_d_priority", "OFF") != "OFF":
            dr = {"WEAK": "DR200", "STRONG": "DR400"}.get(settings["iq_d_priority"])
        floor = max(floor, {"DR200": 320, "DR400": 640}.get(dr, 160))
        if drive == "movie":
            # Reserve the gain required by the chosen dynamic range.
            high = max(high, floor)
    return _clip(low, floor, high), high, slow


def _select_iso(required, low, high, manual):
    """Keep a controllable exposure within the threshold until ISO runs out."""
    if required <= low:
        return low
    if required >= high:
        return high
    choices = (i for i in _ISO if low <= i <= high)
    if manual:
        # Neither shutter nor aperture can take up a fractional stop in M.
        return min(choices, key=lambda i: abs(log2(i / required)))
    return next(i for i in choices if i >= required * (1 - 1e-12))


def meter(state, settings, scene_ev, bias=0.):
    """Resolve EV100 into exposure fields, with speed always in 1/s.

    Pass the scene reading after metering-pattern weighting. As in config,
    bias is an additive rendering/bracket offset after solving the exposure.
    Program line, continuous AE and movie frame limits are host estimates.
    """
    if not isfinite(scene_ev) or not isfinite(bias):
        raise ValueError("场景亮度和曝光偏移必须为有限数")
    p = project(state, settings)
    reading = _ambient(state, settings, p, scene_ev, bias)
    if (p["speed"] != "AUTO" or settings.get("fl_external") != "ON"
            or _drive(settings) == "movie" or _shutter(settings) == "ES"):
        return reading

    # Probe the flash model for the sync limit. The caller adds flash EV
    # once, after ambient metering has settled on the final aperture.
    from .movie import flash
    frame = dict(settings, drive=_drive(settings), shutter=_shutter(settings), speed="AUTO")
    frame["scene_ev"] = scene_ev
    probe = flash(frame, dict(reading, speed=min(8000, reading["speed"])))
    if not probe["fired"]:
        return reading
    limit = 8000 if probe["hss"] else probe["sync_limit"]
    if reading["speed"] <= limit:
        return reading
    return _ambient(state, settings, p, scene_ev, bias, limit)


def _ambient(state, settings, p, scene_ev, bias, sync_limit=None):
    """Solve ambient light under the applicable shutter and ISO limits."""
    t, f, iso = p["speed"], p["aperture"], p["iso"]
    auto_t, auto_f, auto_iso = t == "AUTO", f == "AUTO", iso == "AUTO"
    mode = ("P" if auto_t else "S") if auto_f else ("A" if auto_t else "M")
    ev = 0. if mode == "M" and not auto_iso else p["ev"] / 3
    focal = settings.get("focal", 23)
    if not isfinite(focal) or focal <= 0:
        raise ValueError("焦距必须为正数")

    # At the requested exposure N² * (1 / seconds) = K * ISO.
    # Beyond these scene limits every available control is already saturated.
    k = 2 ** _clip(scene_ev - ev, -64, 64) / 100
    slow, fast = _speed_range(settings)
    if sync_limit is not None:
        fast = min(fast, sync_limit)
    if auto_t:
        slow = max(slow, 1 / 4 if mode == "P" else 1 / 30)
        if not auto_iso and iso not in _ISO and _drive(settings) != "movie":
            fast = min(fast, 8000)  # Keep the mechanical path for expanded ISO.
    if auto_iso:
        low, high, threshold = _auto_limits(settings, focal)
        threshold = _clip(threshold, slow, fast)
        # P and S can open the lens before raising ISO. In A and M the
        # selected f-number is binding. The soft speed limit only applies
        # to an automatic shutter, never to a user-selected time.
        required = (_F[0] if auto_f else f) ** 2 * (threshold if auto_t else t) / k
        iso = _select_iso(required, low, high, mode == "M")
    else:
        threshold = max(slow, focal)

    target = k * iso
    if mode == "P":
        # Start near f/5.6. Open in low light, stop down at the fastest
        # shutter. Shift along a constant-exposure line after selecting ISO.
        f = _clip(min(5.6, sqrt(target / threshold)), _F[0], _F[-1])
        f = _clip(max(f, sqrt(target / fast)), _F[0], _F[-1])
        t = _clip(target / (f * f), slow, fast)
        if state["shift"] and _can_shift(state, settings):
            product = f * f * t
            t = _clip(t * 2 ** (state["shift"] / 3),
                      max(slow, product / _F[-1] ** 2), min(fast, product / _F[0] ** 2))
            f = sqrt(product / t)
    elif mode == "A":
        t = _clip(target / (f * f), slow, fast)
    elif mode == "S":
        f = _clip(sqrt(target / t), _F[0], _F[-1])

    actual = scene_ev + log2(iso / 100) - log2(f * f * t)
    return dict(mode=mode, ev=round(ev, 3), bias=round(actual + bias, 3),
                iso=iso, aperture=round(f, 2), speed=t, focal=focal,
                meter=settings.get("meter", "multi"), source="host-optics")
