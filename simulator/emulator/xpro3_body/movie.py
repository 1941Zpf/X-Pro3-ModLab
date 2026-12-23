"""Virtual flash for exposure simulation.

flash() returns a light contribution in EV plus an optional TTL memory.
Keep the memory in the caller and update it only after a simulated exposure.
The model works entirely on numbers and local settings dictionaries.
"""
from __future__ import annotations

from math import ceil, log2

from .catalog import Field, branch, defaults, toggle


def _field(key, title, values, default, labels=(), note=""):
    return Field(key, title, tuple(values), default, labels=tuple(labels),
                 effect="model", note=note)


def _toggle(key, title, default="OFF", note=""):
    return toggle(key, title, default, effect="model", note=note)


_MODES = {"TTL": "TTL 自动测光", "M": "手动", "MULTI": "重复闪光", "OFF": "关"}
_SYNC = {"FIRST": "第一幕", "SECOND": "第二幕", "FP": "自动高速同步"}
_GROUPS = ("a", "b", "c")
_COMP = tuple(range(-9, 10))
_POWER = tuple(range(28))


def _mode_field(key, title, modes, default):
    return _field(key, title, modes, default, modes.values())


def _comp(key):
    return _field(key, "闪光补偿", _COMP, 0, (f"{v/3:+.2f} EV" if v else "0 EV" for v in _COMP),
                  "每格为三分之一档，仅影响 TTL 测光。")


def _power(key):
    # Store attenuation in thirds of a stop, never rounded power fractions.
    return _field(key, "手动闪光输出", _POWER, 9,
                  (f"1/{2 ** (v // 3)}" + ("", " −⅓ EV", " −⅔ EV")[v % 3] for v in _POWER),
                  "从全光起每格减三分之一档。重复闪光单次最多四分之一全光。")


def _group_menu(group):
    modes = dict(_MODES)
    if group != "c":
        modes["TTL%"] = "TTL 比例联动"
    key = f"fl_{group}"
    return branch(key, f"{group.upper()} 组", (
        _toggle(key + "_remote", "启用虚拟从灯", "ON" if group == "a" else "OFF"),
        _mode_field(key + "_mode", "组控制模式", modes, "TTL" if group == "a" else "OFF"),
        _comp(key + "_comp"), _power(key + "_power"),
    ))


def flash_fields() -> tuple[Field, ...]:
    """设置单灯与多灯的虚拟曝光参数。"""
    return (
        branch("fl_function", "闪光灯功能设置", (
            _toggle("fl_external", "虚拟闪光灯",
                    note="开启后，模拟测光会考虑闪光同步速度。"),
            _field("fl_type", "虚拟闪灯类型", ("SHOE", "X", "MASTER"), "SHOE",
                   ("单灯", "仅手动同步", "多灯分组")),
            _toggle("fl_ready", "虚拟闪灯已回电", "ON"),
            _field("fl_gn", "虚拟闪光指数（米）", (8, 12, 16, 20, 24, 28, 32, 36, 42, 50, 60), 32,
                   note="按 ISO 100、标准配光估算直射闪光，忽略反射和遮挡。"),
            _mode_field("fl_mode", "闪光控制模式", _MODES, "TTL"),
            _mode_field("fl_x_mode", "手动同步", {"M": "手动触发", "OFF": "关"}, "M"),
            _comp("fl_comp"), _power("fl_power"),
            _field("fl_ttl_mode", "TTL 闪光灯模式", ("AUTO", "STANDARD", "SLOW"), "STANDARD",
                   ("自动闪光", "标准", "慢同步"), "自动档按场景亮度和环境光曝光模拟触发。"),
            _mode_field("fl_sync", "同步", _SYNC, "FIRST"),
            _field("fl_zoom", "闪光变焦（毫米）", ("AUTO", 16, 18, 23, 27, 33, 35, 50, 56, 90), "AUTO"),
            _field("fl_pattern", "配光", ("POWER", "STANDARD", "EVEN"), "STANDARD",
                   ("射程优先", "标准", "均匀覆盖优先")),
            _field("fl_count", "重复闪光次数", range(2, 101), 3, note="只计入快门开启期间的闪光。"),
            _field("fl_hz", "重复闪光频率（赫兹）", range(1, 101), 10),
            branch("fl_wireless", "模拟灯组", (
                *(_group_menu(g) for g in _GROUPS),
                _field("fl_ratio", "A 组与 B 组光量比", range(-3, 4), 0,
                       ("1 比 8", "1 比 4", "1 比 2", "相同", "2 比 1", "4 比 1", "8 比 1")),
                _field("fl_remote_channel", "从灯组编号", (1, 2, 3, 4), 1),
            ), note="每组可接一盏同距离的模拟从灯，编号一致才计入亮度。"),
        )),
        _field("fl_red_eye", "红眼修正", ("BOTH", "FLASH", "REMOVE", "OFF"), "OFF",
               ("预闪并数码修正", "预闪", "数码修正", "关")),
        branch("fl_ttl_lock", "TTL 锁定模式", (
            _field("fl_lock_mode", "测光来源", ("LAST", "METER"), "LAST",
                   ("锁定上一次闪光", "锁定计量闪光")),
            _toggle("fl_lock", "模拟 TTL 锁定", note="锁定后仍可调整闪光补偿。"),
        )),
        _field("fl_led", "LED 灯光设置", ("CATCH", "AF", "BOTH", "OFF"), "OFF",
               ("反射光", "自动对焦辅助", "自动对焦辅助与反射光", "关")),
        _field("fl_master", "主闪光灯设置", ("A", "B", "C", "OFF"), "OFF",
               ("A 组", "B 组", "C 组", "不计入主灯亮度")),
        _field("fl_channel", "灯组编号", (1, 2, 3, 4), 1),
    )


_FLASH_DEFAULTS = defaults(flash_fields())


def _modes(s):
    """Group overrides affect this shot only. MULTI has priority over TTL%."""
    if s["fl_type"] == "X":
        return {"x": s["fl_x_mode"]}
    if s["fl_type"] == "SHOE":
        return {"shoe": s["fl_mode"]}
    modes = {g: s[f"fl_{g}_mode"] for g in _GROUPS}
    if "MULTI" in modes.values():
        return {g: "MULTI" for g in modes}
    if "TTL%" in modes.values():
        modes.update(a="TTL%", b="TTL%")
    return modes


def _flash_block(s, speed):
    drive = s.get("drive", "still")
    shutter = s.get("shutter", "MS")
    if s["fl_external"] != "ON":
        return "未启用虚拟闪光灯"
    if drive == "movie":
        return "视频录制不触发闪光"
    if drive == "hdr":
        return "HDR 拍摄不触发闪光"
    if drive in ("es_burst", "es_crop") or (drive != "sports" and (
            shutter == "ES" or ("ES" in shutter.split("+") and speed > 8000))):
        return "电子快门不支持闪光"
    if drive in ("burst", "cl") or drive.endswith("_bkt"):
        return "模拟连拍与包围拍摄停用闪光，请切回单张拍摄"
    if s["fl_ready"] != "ON":
        return "虚拟闪光灯正在回电"
    return ""


def _units(s, modes):
    if s["fl_type"] != "MASTER":
        return {g: 1 for g, mode in modes.items() if mode != "OFF"}
    match = s["fl_channel"] == s["fl_remote_channel"]
    units = {}
    for g, mode in modes.items():
        remote = match and s[f"fl_{g}_remote"] == "ON"
        master = s["fl_master"] == g.upper()
        if mode != "OFF" and (remote or master):
            units[g] = int(remote) + int(master)
    return units


def _ttl_meter(s, base):
    """Uncompensated fraction of full output. The host owns both memories."""
    locked = 0
    error = ""
    if s["fl_lock"] == "ON":
        locked = s.get("fl_locked_ttl") or (
            base if s["fl_lock_mode"] == "METER" else s.get("fl_last_ttl", 0))
        if not locked:
            error = "没有上次 TTL 测光值，本次使用重新测光"
    return dict(fl_last_ttl=locked or base, fl_locked_ttl=locked), error


def _output(s, modes, units, base):
    """Convert virtual group assignments into per-head, per-pulse power."""
    ratio = 2 ** s["fl_ratio"]
    weights = {}
    for g in units:
        if modes[g] == "TTL%":
            weights[g] = (ratio if g == "a" else 1) / (1 + ratio)
        elif modes[g] == "TTL":
            weights[g] = 1
    result = {}
    for g, number in units.items():
        mode = modes[g]
        prefix = f"fl_{g}_" if g in _GROUPS else "fl_"
        if g in weights:
            comp = s["fl_comp"] if mode == "TTL%" else s[prefix + "comp"]
            target = base * weights[g] / sum(weights.values()) / number
            power = min(1., max(1 / 512, target * 2 ** (comp / 3)))
        else:
            thirds = s[prefix + "power"]
            power = 2 ** (-max(6 if mode == "MULTI" else 0, thirds) / 3)
        result[g.upper()] = dict(mode=mode, units=number, power=power)
    return result


def flash(settings, exposure) -> dict:
    """模拟一次曝光。speed 为快门秒数的倒数，bias 为环境光曝光偏差。

    直射光按闪光指数和距离平方估算。自动触发阈值、配光、同步损失、
    TTL 补光目标均为本地近似。预闪、红眼和 LED 仅用作状态标记。
    """
    s = {**_FLASH_DEFAULTS, **settings}
    modes = _modes(s)
    kind = s["fl_type"]
    mode = "MASTER" if kind == "MASTER" else next(iter(modes.values()))
    speed = exposure.get("speed", s.get("speed", 125))
    speed = float(speed) if isinstance(speed, (int, float)) and speed > 0 else 125
    out = dict(source="model", fired=False, ev=0., reason="", mode=mode, type=kind,
               hss=False, speed=speed, sync_limit=250, pulses=0, power=0., groups={},
               channel=s["fl_channel"] if kind == "MASTER" else None,
               ttl_state={}, lock_error="", preflash=False, digital_red_eye=False,
               led=s["fl_led"] if kind == "SHOE" and s["fl_external"] == "ON"
               and s.get("drive") != "movie" else "OFF")
    reason = _flash_block(s, speed)
    if reason:
        return dict(out, reason=reason)
    units = _units(s, modes)
    if not units:
        return dict(out, reason="没有编号匹配的有效闪光组" if kind == "MASTER" else "闪光控制已关闭")

    multi = "MULTI" in modes.values()
    ttl = any(modes[g].startswith("TTL") for g in units)
    bias = min(40, max(-40, exposure.get("bias", 0.)))
    scene = exposure.get("scene_ev", s.get("scene_ev", 13))
    if ttl and s["fl_ttl_mode"] == "AUTO" and scene >= 9 and bias > -1:
        units = {g: n for g, n in units.items() if not modes[g].startswith("TTL")}
        if not units:
            return dict(out, reason="环境光充足，自动闪光未触发")
        ttl = False
    fp = kind != "X" and not multi and s["fl_sync"] == "FP"
    sync = "SECOND" if s["fl_sync"] == "SECOND" else "FIRST"
    auto = exposure.get("mode") in ("P", "A") and s.get("speed", "AUTO") in ("AUTO", "A")
    if speed > 250 and not fp:
        if not auto:
            return dict(out, reason="超过 1/250 秒同步上限，请减慢快门或启用兼容的高速同步")
        speed = 250
    slow_sync = ttl and s["fl_ttl_mode"] == "SLOW"
    if slow_sync and auto and bias < 0:
        # In dim P/A scenes trade shutter speed for the missing background EV.
        slowest = 1 / 4 if exposure["mode"] == "P" else 1 / 30
        speed = min(speed, max(slowest, speed * 2 ** bias))
    hss = speed > 250
    # In P/A, include any extra ambient exposure from the sync ceiling exactly once.
    ambient_gain = out["speed"] / speed
    ambient = 2 ** bias * ambient_gain
    focal = exposure.get("focal", s.get("focal", 23))
    zoom = focal if s["fl_zoom"] == "AUTO" or kind == "X" else s["fl_zoom"]
    beam = 1 if kind == "X" else {"POWER": 1.25, "STANDARD": 1, "EVEN": .8}[s["fl_pattern"]]
    distance = max(.1, exposure.get("subject_m", exposure.get("distance", s.get("distance", 5))))
    aperture = exposure.get("aperture", s.get("aperture", 5.6))
    iso = exposure.get("iso", s.get("iso", 160))
    aperture = float(aperture) if isinstance(aperture, (int, float)) and aperture > 0 else 5.6
    iso = iso if isinstance(iso, (int, float)) and iso > 0 else 160
    full = (s["fl_gn"] / (aperture * distance)) ** 2 * (iso / 100) * beam
    full *= min(2., max(.5, zoom / 35)) if kind != "X" else 1.
    if hss:
        full *= 250 / speed
    if ttl:
        target = max(.25, 1 - ambient)
        memory, error = _ttl_meter(s, target / full)
        out.update(ttl_state=memory, lock_error=error)
    groups = _output(s, modes, units, out["ttl_state"].get("fl_last_ttl", 0))
    power = sum(g["units"] * g["power"] for g in groups.values())
    pulses = min(s["fl_count"], ceil(s["fl_hz"] / speed)) if multi else 1
    duration = (pulses - 1) / s["fl_hz"]
    flash_ev = log2(1 + full * power * pulses / ambient)
    face = exposure.get("face_detected", s.get("subject") == "portrait" or s.get("focus_area") == "face")
    face = face and (s.get("af_face") == "ON" or s.get("focus_area") == "face")
    return dict(out, fired=True, ev=flash_ev + log2(ambient_gain), flash_ev=flash_ev,
                sync=sync, speed=speed, hss=hss, slow_sync=slow_sync, subject_m=distance,
                pulses=pulses, frequency_hz=s["fl_hz"] if multi else 0, zoom_mm=zoom,
                first_pulse_s=0. if sync == "FIRST" else max(0., 1 / speed - duration),
                power=power, groups=groups, ttl=ttl,
                preflash=bool(face and ttl and s["fl_red_eye"] in ("BOTH", "FLASH")),
                digital_red_eye=bool(face and s["fl_red_eye"] in ("BOTH", "REMOVE")
                                     and s.get("quality") != "RAW"))


def _flash_disabled(key, s):
    if key in ("fl_external", "fl_function"):
        return ""
    if s["fl_external"] != "ON":
        return "请先启用虚拟闪光灯"
    kind = s["fl_type"]
    modes = _modes(s)
    if key == "fl_x_mode" and kind != "X":
        return "仅用于手动同步模式"
    if key in ("fl_mode", "fl_led") and kind != "SHOE":
        return "仅用于单灯模式"
    if key in ("fl_wireless", "fl_channel", "fl_master", "fl_ratio", "fl_remote_channel") or any(
            key == f"fl_{g}" or key.startswith(f"fl_{g}_") for g in _GROUPS):
        if kind != "MASTER":
            return "请先选择多灯分组"
        if key == "fl_ratio" and "TTL%" not in modes.values():
            return "请先在 A 组或 B 组选择 TTL 比例联动"
        for g in _GROUPS:
            if key == f"fl_{g}_comp" and modes[g] != "TTL":
                return "独立补偿仅用于本组 TTL 模式"
            if key == f"fl_{g}_power" and modes[g] not in ("M", "MULTI"):
                return "请先选择手动或重复闪光"
    if key in ("fl_count", "fl_hz") and "MULTI" not in modes.values():
        return "请先选择重复闪光"
    if key in ("fl_pattern", "fl_zoom") and kind == "X":
        return "手动同步使用固定配光"
    if key == "fl_power" and (kind == "MASTER" or not set(modes.values()) & {"M", "MULTI"}):
        return "需使用手动或重复闪光，多灯模式请到组内调节"
    if key == "fl_comp" and not (modes.get("shoe") == "TTL" or "TTL%" in modes.values()):
        return "单灯 TTL 或分组比例联动时可调"
    if key in ("fl_ttl_lock", "fl_lock", "fl_lock_mode", "fl_ttl_mode") and not any(
            m.startswith("TTL") for m in modes.values()):
        return "请先选择 TTL 闪光"
    return ""


def disabled(key, settings) -> str:
    """Return the reason a flash setting is unavailable, or an empty string."""
    if key.startswith("fl_"):
        return _flash_disabled(key, {**_FLASH_DEFAULTS, **settings})
    return ""
