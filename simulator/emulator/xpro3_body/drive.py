"""拍摄菜单、虚拟快门和内存中的图像合成。

plan 按时间返回渲染任务。delay_ms 从本次全按算起，bias 以 EV 为单位。
将每项 changes 独立叠加到按键前的设置上，避免影响后续帧或菜单。
相同 exposure_id 复用一次采样。merge 指定合成方式，save 标记成片。
"""
from __future__ import annotations

from fractions import Fraction
from math import ceil

from ..xpro3_sim.config import FILMS, ISO, STOPS, VALUES
from .catalog import Field, branch, toggle


_DRIVES = {
    "still": "单张", "burst": "高速连拍", "es_burst": "电子快门连拍",
    "es_crop": "裁切连拍", "cl": "低速连拍",
    "iso_bkt": "感光度包围", "wb_bkt": "白平衡包围", "ae_bkt": "曝光包围",
    "film_bkt": "风格包围", "dr_bkt": "动态范围包围", "focus_bkt": "对焦包围",
    "hdr": "HDR 合成", "multiple": "多重曝光", "filter": "创意滤镜",
    "sports": "运动裁切", "movie": "视频",
}
_FILTERS = {
    "toy": "玩具相机", "miniature": "微缩景观", "pop": "流行色彩",
    "high-key": "高调", "low-key": "暗调", "dynamic": "动态色调", "soft": "柔焦",
    "red": "局部色彩（红）", "orange": "局部色彩（橙）", "yellow": "局部色彩（黄）",
    "green": "局部色彩（绿）", "blue": "局部色彩（蓝）", "purple": "局部色彩（紫）",
}
_SHUTTERS = {
    "MS": "机械快门", "ES": "电子快门", "EFCS": "电子前帘快门",
    "MS+ES": "机械＋电子", "EFCS+MS": "电子前帘＋机械",
    "EFCS+MS+ES": "电子前帘＋机械＋电子",
}
# Continuous integer rates make timing experiments reproducible.
_RATES = {
    "burst": tuple(range(11, 5, -1)),
    "es_burst": tuple(range(20, 5, -1)),
    "es_crop": tuple(range(30, 9, -1)),
    "cl": tuple(range(5, 0, -1)),
}
_EV_STEPS = tuple(str(Fraction(n, 3)) for n in range(1, 10))
_ISO_SPEEDS = ("AUTO", *(n for n in STOPS[1:] if 4 <= n <= 500))
_ISO_CEILINGS = tuple(n for n in ISO[1:] if n >= 400)
_MAX_ISO = (800, 1600, 3200)
_MOUNT_FOCALS = (21, 24, 28, 35, 50, 75)
_FILM_DEFAULTS = FILMS[:3]
_FOCUS = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9,
          1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 15, 20, 30, 50, 100, 1000)
_COUNTS = tuple(range(1, 1000))
_ORDERS = {"0-+": "标准、暗、亮", "0+-": "标准、亮、暗",
           "-0+": "由暗到亮", "+0-": "由亮到暗"}


def _choice(key, title, mapping, default, *, note=""):
    return Field(key, title, tuple(mapping), default, labels=tuple(mapping.values()),
                 effect="model", note=note)


def drive_field() -> Field:
    """单独提供拍摄模式，便于独立切换。"""
    return _choice("drive", "驱动模式", _DRIVES, "still",
                   note="电子连拍使用电子快门，运动裁切使用机械快门。")


def _auto_iso():
    slots = (1, 2, 3)
    groups = []
    for i, maximum in enumerate(_MAX_ISO, 1):
        groups.append(branch(f"drv_auto{i}", f"自动 {i}", (
            Field(f"auto_min{i}", "ISO 下限", ISO[1:], 160, effect="model",
                  note="高于上限时按上限使用。"),
            Field(f"auto_max{i}", "ISO 上限", _ISO_CEILINGS, maximum, effect="model"),
            Field(f"auto_speed{i}", "快门速度下限", _ISO_SPEEDS, 60, effect="model",
                  labels=("自动",) + tuple(f"1/{n} 秒" for n in _ISO_SPEEDS[1:]),
                  note="自动档按镜头焦距估算。达到感光度上限后允许再放慢快门。"),
        )))
    return branch("drv_auto", "ISO 自动设定", (
        Field("iso_auto", "使用的自动组", slots, 1, labels=("自动 1", "自动 2", "自动 3"),
              effect="model", note="感光度拨盘位于 A 时使用。"),
        *groups,
    ))


def _interval():
    def clock_fields(name):
        return (Field(f"drv_{name}_h", "小时", tuple(range(25)), 0, effect="model"),
                Field(f"drv_{name}_m", "分钟", tuple(range(60)), 0, effect="model"))

    return branch("drv_interval_menu", "定时序列", (
        toggle("drv_interval", "启用定时序列", effect="model",
               note="下次全按启动。最短间隔一秒，优先于自拍，连拍每次只取一张。"),
        branch("drv_interval_time", "拍摄间隔", (
            *clock_fields("interval"),
            Field("drv_interval_s", "秒", tuple(range(60)), 1, effect="model"),
        )),
        Field("drv_interval_count", "拍摄次数", _COUNTS + ("∞",), 3, effect="model",
              note="无限档按开始时的剩余容量计算。未提供容量时只规划首轮。"),
        branch("drv_start_time", "开始前等待", clock_fields("start")),
    ))


def _bracketing():
    distances = tuple("无穷远" if n == 1000 else f"{n} 米" for n in _FOCUS)
    symmetric = tuple(range(3, 10, 2))
    one_sided = tuple(f"{sign}{n}" for sign in ("+", "-") for n in (2, 3))
    counts = symmetric + one_sided
    labels = tuple(f"双向 {n} 张" for n in symmetric) + tuple(
        ("偏亮" if value[0] == "+" else "偏暗") + f" {value[1:]} 张" for value in one_sided
    )
    return (
        branch("drv_ae", "曝光包围", (
            branch("drv_ae_steps", "帧数与步长", (
                Field("drv_ae_frames", "包围张数", counts, 3, labels=labels,
                      effect="model", note="单向包围包含基准曝光。"),
                Field("bkt", "曝光步长", tuple(range(1, 10)), 3, effect="model",
                      labels=tuple(f"{s} EV" for s in _EV_STEPS)),
            )),
            _choice("drv_ae_release", "单帧或连续", {"single": "单帧", "continuous": "连续"},
                    "continuous", note="单帧每按一次前进一张，连续一次拍完整组。"),
            _choice("drv_ae_order", "序列设置", _ORDERS, "0-+"),
        )),
        branch("drv_film", "风格包围", tuple(
            Field(f"drv_film{i}", f"风格 {i}", FILMS, film, effect="model")
            for i, film in enumerate(_FILM_DEFAULTS, 1)
        ), note="对同一次曝光应用三种风格，帧计划只传递风格名称。"),
        branch("drv_focus", "对焦包围设定", (
            _choice("drv_focus_mode", "包围方式", {"AUTO": "自动", "MANUAL": "手动"}, "MANUAL"),
            Field("drv_focus_frames", "手动拍摄张数", _COUNTS, 3, effect="model"),
            Field("drv_focus_step", "移焦幅度", tuple(range(1, 11)), 5, effect="model",
                  labels=tuple(f"{i * 10}%" for i in range(1, 11)),
                  note="从当前距离向远处移焦，到无穷远即停止。"),
            Field("drv_focus_a", "自动端点 A", _FOCUS, 1, labels=distances, effect="model"),
            Field("drv_focus_b", "自动端点 B", _FOCUS, 2, labels=distances, effect="model"),
            Field("drv_focus_interval", "移焦等待（秒）", tuple(range(61)), 0, effect="model",
                  note="零表示不额外等待。自动模式按焦距和光圈估算步数。"),
        )),
    )


def _drive_options():
    rates = tuple(Field(f"drv_{mode}_fps", _DRIVES[mode], choices,
                        20 if mode == "es_crop" else choices[0],
                        labels=tuple(f"每秒 {v} 张" for v in choices), effect="model")
                  for mode, choices in _RATES.items())
    return branch("drv_options", "驱动模式选项", (
        Field("burst", "模拟按住连拍张数", tuple(range(1, 31)), 3, effect="model",
              note="模拟一次按住快门，预拍缓存另计。"),
        *rates,
        Field("drv_iso_step", "感光度包围步长", (1, 2, 3), 3, effect="model",
              labels=tuple(f"±{v} EV" for v in _EV_STEPS[:3])),
        Field("drv_wb_step", "白平衡包围步长", (1, 2, 3), 1, effect="model",
              labels=("±1", "±2", "±3")),
        _choice("drv_hdr", "HDR 强度", {"AUTO": "自动", 200: "200%", 400: "400%",
                                      800: "800%", "PLUS": "增强"}, "AUTO"),
        Field("drv_multi_frames", "模拟多重曝光张数", tuple(range(2, 10)), 2, effect="model",
              note="每次全按只采一层，达到此张数后合成。"),
        _choice("filter", "创意滤镜", _FILTERS, "toy"),
    ), note="设置连拍速率、包围步长和多重曝光张数。")


def _mount():
    # A choice-only catalogue can offer name presets, but cannot accept free text.
    profiles = []
    for i, focal in enumerate(_MOUNT_FOCALS, 1):
        key = f"drv_lens{i}"
        corners = tuple(branch(f"{key}_{pos}", title, (
            Field(f"{key}_{pos}_r", "青色至红色", tuple(range(-9, 10)), 0, effect="model"),
            Field(f"{key}_{pos}_b", "蓝色至黄色", tuple(range(-9, 10)), 0, effect="model"),
        )) for pos, title in (("tl", "左上"), ("tr", "右上"), ("bl", "左下"), ("br", "右下")))
        profiles.append(branch(key, f"镜头 {i}", (
            Field(key + "_focal", "焦距（毫米）", _COUNTS, focal, effect="model"),
            Field(key + "_distortion", "畸变校正", tuple(range(-3, 4)), 0, effect="model",
                  labels=("桶形强", "桶形中", "桶形弱", "关", "枕形弱", "枕形中", "枕形强")),
            branch(key + "_color", "色差校正", corners),
            Field(key + "_vignette", "周边亮度校正", tuple(range(-5, 6)), 0, effect="model"),
            Field(key + "_name", "编辑镜头名称", ("default", "wide", "normal", "portrait", "tele", "macro"),
                  "default", labels=(f"镜头 {i}", "广角", "标准", "人像", "远摄", "微距"),
                  note="本地菜单提供预设名称。"),
        )))
    return branch("drv_mount", "转接环设置", (
        Field("drv_bright", "亮框亮度", tuple(range(-5, 6)), 0),
        Field("drv_lens", "使用的转接镜头", ("OFF", 1, 2, 3, 4, 5, 6), "OFF",
              labels=("关",) + tuple(p.title for p in profiles), effect="model",
              note="套用镜头焦距和校正量。畸变及边缘颜色按简化光学模型估算。"),
        *profiles,
    ))


def fields() -> tuple[Field, ...]:
    """返回可用于模拟拍摄的菜单与各模式参数。"""
    return (
        toggle("drv_sports", "运动取景器模式", effect="model",
               note="中央裁切 1.25 倍，保留画面外的取景余量。"),
        toggle("drv_pre", "预拍摄", effect="model",
               note="电子高速连拍时保留全按之前的半按缓存。"),
        Field("timer", "自拍", VALUES["timer"], 0, labels=("关", "2 秒", "10 秒"), effect="model"),
        toggle("drv_save_timer", "保存自拍设置", effect="model",
               note="开启后拍摄结束或关机仍保留自拍秒数。"),
        _interval(),
        toggle("drv_smooth", "间隔定时拍摄平滑曝光", effect="model",
               note="在自动曝光或自动感光度下减缓相邻画面的亮度跳变。"),
        *_bracketing(),
        _choice("drv_multi", "多重曝光控制", {"add": "叠加", "average": "平均",
                                         "bright": "明", "dark": "暗"}, "average"),
        _choice("meter", "测光", {"multi": "多重", "center": "中心加强",
                                 "spot": "点", "average": "平均"}, "multi"),
        _choice("shutter", "快门类型", _SHUTTERS, "MS"),
        _choice("drv_flicker", "减少闪烁", {"OFF": "关", "first": "第一帧", "all": "所有帧"},
                "OFF", note="模拟检测的额外等待，所有帧模式会降低连拍速度。"),
        Field("stabilize", "防抖模式", ("always", "shooting", "OFF"), "always",
              labels=("常时", "仅拍摄时", "关"), note="保存镜头防抖偏好，不模拟防抖机构。"),
        _auto_iso(),
        _mount(),
        _drive_options(),
    )


def _shutter(s):
    if s.get("drive") in ("es_burst", "es_crop"):
        return "ES"
    if s.get("drive") == "sports":
        return "MS"
    return s.get("shutter", "MS")


def effective_shutter(settings, speed=None) -> str:
    """按快门速度分母选择实际帘幕。自动曝光可在测光后传入最终速度。"""
    kind = _shutter(settings)
    if speed is None:
        speed = settings.get("speed", "AUTO")
    n = speed if isinstance(speed, (int, float)) else 0
    if kind == "ES" or ("ES" in kind.split("+") and n > 8000):
        return "ES"
    if kind.startswith("EFCS") and n <= 2000:
        return "EFCS"
    return "MS"


def iso_limits(settings) -> tuple[int, int, float]:
    """所选自动组的有效下限、上限和最低快门分母。"""
    i = settings.get("iso_auto", 1)
    if type(i) is not int or i not in (1, 2, 3):
        raise ValueError("自动感光度组应为 1、2 或 3")
    high = settings.get(f"auto_max{i}", _MAX_ISO[i - 1])
    low = min(high, settings.get(f"auto_min{i}", 160))
    speed = settings.get(f"auto_speed{i}", 60)
    return low, high, settings.get("focal", 23) if speed == "AUTO" else speed


def disabled(key, settings) -> str:
    """返回当前不可用的原因。切换模式不会改写已保存的设置。"""
    s = settings
    mode = s.get("drive", "still")
    if key == "drv_sports" and ("ES" in _shutter(s).split("+") or mode == "movie"):
        return "运动取景器需要不含电子快门的照片模式"
    if key == "drv_pre" and (mode not in ("burst", "es_burst", "es_crop") or _shutter(s) != "ES"):
        return "预拍摄需要高速连拍和电子快门"
    if key in ("drv_interval", "drv_interval_menu"):
        if mode in ("multiple", "movie"):
            return "多重曝光和视频不能使用间隔拍摄"
        # A body snapshot can include the physical mark alongside the
        # projected, numeric exposure time.
        if "B" in (s.get("speed"), s.get("speed_dial"), s.get("dials", {}).get("speed")):
            return "B 门不能使用间隔拍摄"
    if key == "drv_smooth" and all(s.get(k, "AUTO") not in ("AUTO", "A")
                                   for k in ("aperture", "speed", "iso")):
        return "手动曝光时请先启用自动感光度"
    if key == "meter" and (s.get("af_face") == "ON" or s.get("focus_area") == "face"):
        return "脸部识别开启时由相机决定测光"
    if key == "drv_flicker" and (mode == "movie" or effective_shutter(s) == "ES"):
        return "视频或电子快门下不使用减少闪烁"
    if key == "timer" and mode == "movie":
        return "自拍仅用于照片"
    if key in ("drv_focus_a", "drv_focus_b") and s.get("drv_focus_mode", "MANUAL") != "AUTO":
        return "请先选择自动对焦包围"
    if key in ("drv_focus_frames", "drv_focus_step") and s.get("drv_focus_mode") == "AUTO":
        return "自动对焦包围会计算张数和步长"
    return ""


def _interval_active(s):
    return s.get("drv_interval") == "ON" and not disabled("drv_interval", s)


def _seconds(s, name):
    seconds = s.get("drv_interval_s", 1) if name == "interval" else 0
    return s.get(f"drv_{name}_h", 0) * 3600 + s.get(f"drv_{name}_m", 0) * 60 + seconds


def _ae_offsets(s):
    selection = s.get("drv_ae_frames", 3)
    count = abs(int(selection))
    order = s.get("drv_ae_order", "0-+")
    sign = -1 if order.index("-") < order.index("+") else 1
    if isinstance(selection, str):
        direction = -1 if selection.startswith("-") else 1
        sequence = [k * direction for k in range(count)]
    else:
        pairs = [k * direction for k in range(1, count // 2 + 1) for direction in (sign, -sign)]
        sequence = [0] + pairs[:count - 1]
    if not order.startswith("0"):
        sequence.sort(reverse=sign > 0)
    return [k * s.get("bkt", 3) / 3 for k in sequence]


def _distances(s):
    # Approximate equal steps in dioptres with a 0.02 mm circle of confusion.
    aperture = s.get("aperture", "AUTO")
    f = 5.6 if aperture in ("AUTO", "A") else float(aperture)
    pitch = 20 * f / s.get("focal", 23) ** 2
    if s.get("drv_focus_mode") == "AUTO":
        near, far = sorted((s.get("drv_focus_a", 1), s.get("drv_focus_b", 2)))
        yield near
        span = 1 / near - 1 / far
        steps = min(998, ceil(span / pitch))
        for i in range(1, steps):
            yield round(1 / (1 / near - span * i / steps), 6)
        if steps:
            yield far
    else:
        start = s.get("distance", 5)
        delta = pitch * s.get("drv_focus_step", 5) / 10
        for i in range(s.get("drv_focus_frames", 3)):
            dioptres = 1 / start - i * delta
            if dioptres <= 1 / 1000:
                yield 1000
                break
            yield round(1 / dioptres, 6)


def _changes(s):
    """Apply per-frame overrides while preserving the logical bracket mode."""
    mode = s.get("drive", "still")
    changes = {}
    if mode in ("sports", "es_crop", "es_burst"):
        changes["shutter"] = _shutter(s)
    if mode == "es_crop":
        changes["tier"] = "M"
    if mode == "sports" or (s.get("drv_sports") == "ON" and not disabled("drv_sports", s)):
        changes.update(drive="sports", tier="M")
    if disabled("meter", s):
        changes["meter"] = "multi"
    lens = s.get("drv_lens", "OFF")
    if lens != "OFF":
        changes["focal"] = s.get(f"drv_lens{lens}_focal", _MOUNT_FOCALS[lens - 1])
    if s.get("timer"):
        changes["timer"] = 0  # already applied to delay_ms
    iso = s.get("iso", "AUTO")
    if mode == "dr_bkt":
        changes["iq_d_priority"] = "OFF"
        if iso in ("A", "AUTO"):
            slot = s.get("iso_auto", 1)
            low, high, _ = iso_limits(s)
            changes[f"auto_min{slot}"] = max(640, low)
            changes[f"auto_max{slot}"] = max(640, high)
        elif isinstance(iso, (float, int)):
            changes["iso"] = min(12800, max(640, iso))
    elif mode == "hdr" or effective_shutter(s) == "ES":
        if isinstance(iso, (float, int)) and not 160 <= iso <= 12800:
            changes["iso"] = min(12800, max(160, iso))
    return changes


def _frame(exposure_id, changes, bias=0.0, **extra):
    return dict(exposure_id=exposure_id, changes=changes.copy(), bias=float(bias),
                delay_ms=0, save=True) | extra


def _copies(s, changes, mode):
    """One physical exposure, three independently developed outputs."""
    if mode == "film_bkt":
        for i, default in enumerate(_FILM_DEFAULTS, 1):
            film = s.get(f"drv_film{i}", default)
            yield _frame(1, dict(changes, film=film, look="OFF"), copy=i)
        return
    iso = mode == "iso_bkt"
    key = "drv_iso_step" if iso else "drv_wb_step"
    step = min(3, s.get(key, s.get("bkt", 3 if iso else 1)))
    for i, delta in enumerate((0, -step, step), 1):
        if iso:
            # Simulate gain after exposure. Changing metered ISO here would
            # let autoexposure cancel the effect of the virtual copies.
            yield _frame(1, changes, delta / 3, copy=i, iso_steps=delta)
        else:
            red = min(9, max(-9, s.get("wb_r", 0) + delta))
            yield _frame(1, dict(changes, wb_r=red), copy=i)


def _burst(s, changes, mode, interval, exposure_ms):
    choices = _RATES[mode]
    fps = s.get(f"drv_{mode}_fps", 20 if mode == "es_crop" else choices[0])
    if mode == "burst" and effective_shutter(s) == "ES":
        fps = min(10, fps)
    period = max(1000 / fps, exposure_ms)
    count = 1 if interval else s.get("burst", 3)
    before = 0
    if not interval and s.get("drv_pre") == "ON" and not disabled("drv_pre", s):
        # Model a ten-frame rolling cache and a default half-press of 100 ms.
        before = min(10, int(max(0, s.get("drv_half_ms", 100)) / period + 1e-9))
    for i in range(-before, count):
        row = _frame(i + before + 1, changes, fps=fps, pre=i < 0)
        if i < 0:
            row["sample_ms"] = round(i * period)
        else:
            row["delay_ms"] = round(i * period)
        yield row


def _series(s, changes, interval, exposure_ms):
    mode = s.get("drive", "still")
    if mode in _RATES:
        yield from _burst(s, changes, mode, interval, exposure_ms)
    elif mode in ("film_bkt", "iso_bkt", "wb_bkt"):
        yield from _copies(s, changes, mode)
    elif mode == "ae_bkt":
        offsets = _ae_offsets(s)
        if s.get("drv_ae_release") == "single":
            pos = s.get("drv_ae_index", 0) % len(offsets)
            yield _frame(1, changes, offsets[pos], ae_index=pos)
        else:
            for i, bias in enumerate(offsets):
                yield _frame(i + 1, changes, bias, ae_index=i)
    elif mode == "dr_bkt":
        for i, value in enumerate(("DR100", "DR200", "DR400"), 1):
            yield _frame(i, dict(changes, dynamic=value), iso_floor=640)
    elif mode == "focus_bkt":
        for i, distance in enumerate(_distances({**s, **changes}), 1):
            yield _frame(i, dict(changes, af="MF", distance=distance))
    elif mode == "hdr":
        # Estimate the bracket span in stops of light.
        strength = s.get("drv_hdr", "AUTO")
        span = {200: 1, 400: 2, 800: 3, "PLUS": 4,
                "AUTO": min(3, max(1, s.get("drv_hdr_ev", 2)))}[strength]
        for i, bias in enumerate((0, -span, span), 1):
            yield _frame(i, changes, bias, merge="hdr", layer=i, layers=3, save=i == 3)
    elif mode == "multiple":
        count = s.get("drv_multi_frames", 2)
        i = s.get("drv_multi_index", 0) % count + 1
        yield _frame(1, changes, merge=s.get("drv_multi", "average"),
                     layer=i, layers=count, save=i == count)
    elif mode == "filter":
        yield _frame(1, dict(changes, film=FILMS[0], look="OFF"), filter=s.get("filter", "toy"))
    elif mode in ("still", "sports"):
        yield _frame(1, changes)
    else:
        raise ValueError("未知的驱动模式")


def _timed_series(s, interval):
    """Schedule physical exposures before expanding any interval repetitions."""
    mode = s.get("drive", "still")
    speed = s.get("speed")
    exposure_ms = 1000 / speed if isinstance(speed, (float, int)) and speed > 0 else 0
    # Nominal non-burst readout time and 50 Hz lighting detection are estimates.
    period = 100
    if mode == "focus_bkt":
        period = max(period, s.get("drv_focus_interval", 0) * 1000)
    flicker = "OFF" if disabled("drv_flicker", s) else s.get("drv_flicker", "OFF")
    changes = _changes(s)
    rows = list(_series(s, changes, interval, exposure_ms))
    if not rows:
        raise ValueError("拍摄张数必须大于零")
    due = 0
    for row in rows:
        # ISO, WB and film copies all use the original integration time.
        elapsed = exposure_ms * (2 ** row["bias"] if mode in ("ae_bkt", "hdr") else 1)
        if mode not in _RATES:
            row["delay_ms"] = round(due)
            if "copy" not in row:
                due += max(period, elapsed)
        if flicker != "OFF":
            row["delay_ms"] += 10 * (row["exposure_id"] if flicker == "all" else 1)
    return rows, rows[-1]["delay_ms"] + max(1, ceil(elapsed))


def interval_ev(settings, previous, current):
    """平滑相邻帧的测光值。传入叠加 changes 的设置和上一帧的返回值，首次用 None。"""
    if (previous is not None and _interval_active(settings)
            and settings.get("drv_smooth") == "ON" and not disabled("drv_smooth", settings)):
        # Remove the intentional difference between successive bracket offsets
        # from the smoothing error. A constant scene retains its entire bracket.
        previous += settings.get("drv_ev_delta", 0.0)
        return previous + (current - previous) * 0.5
    return current


def iter_plan(settings):
    """按帧产生任务，长间隔序列可直接流式消费。所有时间均为虚拟毫秒。"""
    s = settings
    mode = s.get("drive", "still")
    if mode == "movie":
        return
    if not _interval_active(s):
        rows, _ = _timed_series(s, False)
        for row in rows:
            row["delay_ms"] += 1000 * s.get("timer", 0)
            yield row
        return

    count = s.get("drv_interval_count", 3)
    unlimited = count == "∞"
    remaining = s.get("drv_remaining") if unlimited else None
    start = 1000 * _seconds(s, "start")
    spacing = 1000 * max(1, _seconds(s, "interval"))
    smooth = s.get("drv_smooth") == "ON" and not disabled("drv_smooth", s)
    rows, duration = _timed_series(s, True)
    if unlimited:
        # Remaining capacity counts delivered pictures. HDR consumes one
        # place for three layers, while a film bracket consumes three places.
        pictures = sum(r["save"] for r in rows)
        count = 1 if remaining is None else (remaining + pictures - 1) // pictures
    single_ae = mode == "ae_bkt" and s.get("drv_ae_release") == "single"
    previous_bias = 0.0
    for i in range(count):
        if single_ae and i:
            # The chosen bias changes the duration of this physical release.
            next_ae = s.get("drv_ae_index", 0) + i
            rows, duration = _timed_series(dict(s, drv_ae_index=next_ae), True)
        for template in rows:
            row = dict(template, changes=template["changes"].copy(), interval=i + 1, smooth=smooth)
            row["delay_ms"] += start
            row["exposure_id"] += i * rows[-1]["exposure_id"]
            if smooth and previous_bias != row["bias"]:
                row["changes"]["drv_ev_delta"] = row["bias"] - previous_bias
            previous_bias = row["bias"]
            if unlimited and remaining is None:
                row["until_full"] = True
            yield row
            if remaining is not None and row["save"]:
                remaining -= 1
                if remaining == 0:
                    return
        start += max(duration, spacing)


def plan(settings) -> list[dict]:
    """一次全按的计划。视频模式没有静态帧计划，返回空列表。

    可传入临时量 drv_half_ms、drv_remaining、drv_ae_index、drv_multi_index。
    两个 index 均从零开始。半按缓存以负 sample_ms 表示，释放时立即可用。
    副本的 copy 从 1 开始。iso_steps 为感光度副本偏移的 1/3 EV 格数，
    bias 已包含增益。iso_floor 是动态范围包围的最低感光度。HDR 自动强度
    可由场景分析传入 drv_hdr_ev（1 至 3），缺省按 2 EV 估算。
    layer 和 layers 对应当前合成层号和总层数。将 merge 传给 compose。
    """
    return list(iter_plan(settings))


def after_capture(settings, *, power_off=False) -> dict:
    """完成整次快门后返回状态增量。取消、失败或重拍时不要提交。"""
    s = settings
    changes = {}
    if power_off or s.get("drive") != "movie":
        if s.get("drv_save_timer") != "ON" and s.get("timer"):
            changes["timer"] = 0
    interval = _interval_active(s)
    if power_off or interval:
        changes["drv_interval"] = "OFF"
    if not power_off and s.get("drive") == "ae_bkt" and s.get("drv_ae_release") == "single":
        n = s.get("drv_interval_count", 3) if interval else 1
        if n == "∞":
            n = s.get("drv_remaining", 1)
        changes["drv_ae_index"] = (s.get("drv_ae_index", 0) + n) % len(_ae_offsets(s))
    elif s.get("drv_ae_index"):
        changes["drv_ae_index"] = 0
    if not power_off and s.get("drive") == "multiple":
        changes["drv_multi_index"] = (s.get("drv_multi_index", 0) + 1) % s.get("drv_multi_frames", 2)
    elif s.get("drv_multi_index"):
        changes["drv_multi_index"] = 0
    return changes


def apply_mount(image, settings):
    """对 Pillow RGB 画面应用一份转接镜头配置。焦距已在帧计划中应用。

    仅模拟径向畸变和四角渐变。输入是尚未套用胶片或创意滤镜的画面。
    """
    from PIL import Image
    import numpy as np

    lens = settings.get("drv_lens", "OFF")
    if lens == "OFF":
        return image
    key = f"drv_lens{lens}"
    distortion = settings.get(key + "_distortion", 0)
    vignette = settings.get(key + "_vignette", 0)
    corners = [[settings.get(f"{key}_{pos}_{axis}", 0) for axis in ("r", "b")]
               for pos in ("tl", "tr", "bl", "br")]
    tint = any(any(values) for values in corners)
    if not (distortion or vignette or tint):
        return image

    rgb = image.convert("RGB")
    w, h = rgb.size
    if distortion:
        # Inverse radial map. Slightly scale the positive correction to keep
        # source coordinates in bounds, avoiding black output corners.
        strength = distortion * 0.015

        def source(x, y):
            u, v = 2 * x / w - 1, 2 * y / h - 1
            radius = (u * u + v * v) * 0.5
            scale = (1 + strength * radius) / (1 + max(0, strength))
            return (u * scale + 1) * w / 2, (v * scale + 1) * h / 2

        step = max(2, max(w, h) // 32)
        mesh = []
        for y in range(0, h, step):
            for x in range(0, w, step):
                r, b = min(w, x + step), min(h, y + step)
                mesh.append(((x, y, r, b), (*source(x, y), *source(x, b),
                                            *source(r, b), *source(r, y))))
        rgb = rgb.transform(rgb.size, Image.Transform.MESH, mesh, Image.Resampling.BICUBIC)

    if vignette or tint:
        x = (np.arange(w, dtype=np.float32)[None, :] + 0.5) / w
        for top in range(0, h, 128):
            bottom = min(h, top + 128)
            box = 0, top, w, bottom
            y = (np.arange(top, bottom, dtype=np.float32)[:, None] + 0.5) / h
            radius = ((2 * x - 1) ** 2 + (2 * y - 1) ** 2) * 0.5
            pixels = np.asarray(rgb.crop(box), dtype=np.float32)
            pixels *= np.exp2(radius * (vignette / 5))[..., None]
            if tint:
                for channel, (tl, tr, bl, br) in zip((0, 2), zip(*corners)):
                    a, b = tl + (tr - tl) * x, bl + (br - bl) * x
                    shift = radius * (a + (b - a) * y)
                    pixels[..., channel] *= np.exp2(shift / 28)
            rgb.paste(Image.fromarray(np.clip(np.rint(pixels), 0, 255).astype("uint8")), box)
    return rgb


def compose(images, merge):
    """合成等尺寸的 Pillow 图像。HDR 顺序为标准、暗、亮，其他模式支持一至九层。

    使用显示空间的局部混合，不估计运动、配准或真实感光元件响应。
    """
    from PIL import Image, ImageChops

    if merge not in ("hdr", "add", "average", "bright", "dark"):
        raise ValueError("未知的曝光合成方式")
    if not 1 <= len(images) <= 9 or (merge == "hdr" and len(images) != 3):
        raise ValueError("HDR 需要三张照片，多重曝光需要一至九张")
    if any(image.size != images[0].size for image in images):
        raise ValueError("参与合成的画面尺寸必须一致")
    base = images[0].convert("RGB")
    if merge == "hdr":
        lightness = base.convert("L")
        # Hold midtones and progressively recover the two brightness tails.
        for layer, direction in zip(images[1:], (1, -1)):
            alpha = [round(160 * max(0, direction * (v / 127.5 - 1)) ** 2)
                     for v in range(256)]
            base = Image.composite(layer.convert("RGB"), base, lightness.point(alpha))
    elif merge == "average":
        # Keep all additions in a wider accumulator. Tiling bounds memory at
        # full resolution and rounding once avoids bias toward earlier frames.
        import numpy as np

        for y in range(0, base.height, 128):
            box = (0, y, base.width, min(base.height, y + 128))
            total = np.zeros((box[3] - y, base.width, 3), dtype=np.uint16)
            for image in images:
                total += np.asarray(image.crop(box).convert("RGB"))
            base.paste(Image.fromarray(((total + len(images) // 2) // len(images)).astype("uint8")), box)
    else:
        op = {"add": ImageChops.add, "bright": ImageChops.lighter, "dark": ImageChops.darker}[merge]
        for image in images[1:]:
            base = op(base, image.convert("RGB"))
    return base


def apply_filter(image, effect):
    """在尚未加滤镜的 Pillow 图像上应用单个创意滤镜，返回新的 RGB 图像。"""
    from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

    if effect not in _FILTERS:
        raise ValueError("未知的创意滤镜")
    rgb = image.convert("RGB")
    if effect == "toy":
        falloff = Image.radial_gradient("L").resize(rgb.size, Image.Resampling.BILINEAR)
        mask = falloff.point([255 - round(150 * (v / 255) ** 2) for v in range(256)])
        tinted = ImageEnhance.Color(rgb).enhance(1.2)
        return ImageChops.multiply(tinted, mask.convert("RGB"))
    if effect == "miniature":
        band = Image.linear_gradient("L").resize(rgb.size, Image.Resampling.BILINEAR)
        mask = band.point([max(0, min(255, (abs(v - 128) - 20) * 4)) for v in range(256)])
        blur = rgb.filter(ImageFilter.GaussianBlur(max(1, rgb.width / 120)))
        return Image.composite(blur, rgb, mask)
    if effect == "pop":
        return ImageEnhance.Color(ImageEnhance.Contrast(rgb).enhance(1.12)).enhance(1.55)
    if effect == "high-key":
        return rgb.point([round(255 * (0.18 + 0.82 * (v / 255) ** 0.8)) for v in range(256)] * 3)
    if effect == "low-key":
        return rgb.point([round(238 * (v / 255) ** 1.55) for v in range(256)] * 3)
    if effect == "dynamic":
        stretched = ImageOps.autocontrast(rgb, cutoff=1, preserve_tone=True)
        return stretched.filter(ImageFilter.UnsharpMask(max(1, rgb.width / 80), 110, 2))
    if effect == "soft":
        blurred = rgb.filter(ImageFilter.GaussianBlur(max(1, rgb.width / 200)))
        return Image.blend(rgb, blurred, 0.65)

    center, radius = {"red": (0, 11), "orange": (21, 10), "yellow": (43, 12),
                      "green": (85, 27), "blue": (170, 28), "purple": (213, 18)}[effect]
    hue, saturation, _ = rgb.convert("HSV").split()
    weight = [min(255, max(0, (radius + 3 - abs((v - center + 128) % 256 - 128)) * 42))
              for v in range(256)]
    sat = saturation.point([min(255, max(0, (v - 15) * 5)) for v in range(256)])
    mask = ImageChops.multiply(hue.point(weight), sat)
    return Image.composite(rgb, rgb.convert("L").convert("RGB"), mask)
