"""Synthetic AF/MF controls, tracking and viewfinder previews.

The caller owns the focus mode, distance in metres, frame size, aim and
transient state. Coordinates are normalized from the top left of the image.
"""
from __future__ import annotations

from math import isfinite

from .catalog import Field, branch, action, toggle


# 1000 is the infinity stop on the simulator's focus ring.
_INF = 1000
_PIXEL_MM = 23.5 / 6240
_DISTANCES = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9,
              1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 15, 20, 30, 50, 100, _INF)
_METRES = tuple("无穷远" if v == _INF else f"{v:g} 米" for v in _DISTANCES)
_PRESETS = ((2, 0, "AUTO"), (3, 0, "center"), (2, 2, "AUTO"),
            (0, 1, "front"), (3, 2, "AUTO"))
_PEAK = {"white": (255, 255, 255), "red": (255, 38, 34),
         "blue": (32, 120, 255), "yellow": (255, 235, 0)}


def controls():
    """Optional physical controls for a host that does not already register them."""
    return (
        Field("af_size", "对焦框大小", (1, 2, 3, 4, 5, 6), 3, effect="model"),
        Field("distance", "对焦环距离", _DISTANCES, 5, labels=_METRES, effect="model"),
    )


def fields():
    """Focus, tracking and preview choices for still photography."""
    return (
        action("focus_pick", "对焦区域", note="用对焦杆移动，按下回到中央。后拨轮调整框的大小。"),
        Field("focus_area", "自动对焦模式", ("single", "zone", "wide", "all"), "single",
              labels=("单点", "区", "广域／跟踪", "全部"), effect="model",
              note="选全部后，在对焦区域中转动后拨轮可切换模式。"),
        branch("af_c", "AF-C 自定义设置", (
            Field("af_c_set", "追踪方案", (1, 2, 3, 4, 5, 6), 1,
                  labels=("1 通用", "2 忽略遮挡", "3 加速与减速", "4 突然入画",
                          "5 不规则运动", "6 自定义"), effect="model"),
            Field("af_c_tracking", "追踪灵敏度", tuple(range(5)), 2, effect="model",
                  note="数值越大，切换到新主体前等待越久。"),
            Field("af_c_speed", "速度追踪灵敏度", (0, 1, 2), 0, effect="model",
                  note="数值越大，追焦越快适应距离变化。"),
            Field("af_c_zone", "区域切换", ("front", "AUTO", "center"), "AUTO",
                  labels=("前方优先", "自动", "中心优先"), effect="model",
                  note="只影响区对焦。自动会优先跟随最初选中的主体。"),
        ), note="切到机身 C 档启用追踪。方案 6 可单独调整参数。"),
        Field("af_orientation", "按方向存储 AF 模式", ("OFF", "area", "ON"), "OFF",
              labels=("关", "仅对焦区域", "模式和区域"), effect="model"),
        toggle("af_show_points", "区与广域 AF 点显示", "ON", effect="model",
               note="在区和广域框内显示独立对焦点。"),
        Field("af_points", "焦点数", (117, 425), 117, effect="model",
              labels=("117 点（13×9）", "425 点（25×17）"),
              note="用于单点和手动对焦，区对焦使用 117 点。"),
        toggle("af_pre", "预对焦", effect="model", note="自动对焦时，未半按也会更新对焦距离。"),
        toggle("af_light", "AF 辅助灯", "ON", effect="model", note="模拟暗处近距离对焦辅助。"),
        branch("af_face_eye", "脸部识别／眼睛识别设置", (
            toggle("af_face", "脸部识别", effect="model", note="使用模拟场景提供的脸部位置。"),
            Field("af_eye", "眼睛识别", ("OFF", "AUTO", "right", "left"), "AUTO",
                  labels=("关", "自动", "右眼优先", "左眼优先"), effect="model",
                  note="按人物自身的左右区分，眼位不可用时对准脸部。"),
        )),
        toggle("af_mf", "自动对焦后手动微调", effect="model",
               note="在 AF-S 锁焦后转动对焦环可继续微调。"),
        branch("mf_options", "手动聚焦助手", (
            Field("mf_assist", "辅助方式", ("standard", "split", "prism", "peak"), "standard",
                  labels=("标准", "数码裂像屏", "数字微棱镜", "峰值对焦"), effect="model"),
            Field("mf_split", "裂像显示", ("mono", "color"), "mono",
                  labels=("黑白", "彩色"), effect="model"),
            Field("mf_peak_color", "峰值颜色", tuple(_PEAK), "white",
                  labels=("白色", "红色", "蓝色", "黄色"), effect="model"),
            Field("mf_peak_level", "峰值强度", ("low", "high"), "high",
                  labels=("低", "高"), effect="model"),
        ), note="只影响电子取景预览。"),
        toggle("af_check", "对焦确认", effect="model", note="转动对焦环时放大所选位置。"),
        toggle("af_spot", "点测光与对焦区域互锁", "ON", effect="model",
               note="在 AF-S 或 AF-C 下让点测光跟随对焦框。"),
        Field("af_instant", "即时自动对焦设定", ("AF-S", "AF-C"), "AF-S",
              labels=("单次自动对焦", "连续自动对焦"), effect="model",
              note="手动对焦时按 AF-ON 使用。"),
        Field("af_dof", "景深标尺", ("pixel", "film"), "pixel",
              labels=("像素", "底片格式"), effect="model",
              note="像素档对清晰度要求更高，底片格式档适合估算印刷景深。"),
        branch("af_priority", "释放／对焦优先", (
            Field("af_priority_s", "单次自动对焦", ("release", "focus"), "focus",
                  labels=("释放优先", "对焦优先"), effect="model"),
            Field("af_priority_c", "连续自动对焦", ("release", "focus"), "release",
                  labels=("释放优先", "对焦优先"), effect="model"),
        ), note="对焦优先时，未合焦会暂缓释放快门。"),
        branch("af_limiter", "自动对焦范围限制器", (
            Field("af_range", "限制范围", ("OFF", "custom", "preset1", "preset2"), "OFF",
                  labels=("关", "自定义", "预设 1 · 2 米至无穷远", "预设 2 · 5 米至无穷远"),
                  effect="model", note="选择自定义后，两个端点之间的距离立即生效。"),
            Field("af_near", "距离 A", _DISTANCES, 0.3, labels=_METRES, effect="model"),
            Field("af_far", "距离 B", _DISTANCES, _INF, labels=_METRES, effect="model"),
        )),
        Field("af_touch", "触摸屏模式", ("shoot", "af", "area", "OFF"), "area",
              labels=("触控拍摄", "触控自动对焦", "区域", "关"), effect="model"),
        toggle("af_corrected", "已修正的 AF 框", effect="model",
               note="在光学取景器中显示近摄参考框，近于 50 厘米时隐藏。"),
    )


def disabled(key, settings):
    """Only block dependent controls. Presets can be prepared before moving the lever."""
    if key == "meter" and _face_enabled(settings):
        return "脸部识别开启时自动测光"
    if key in ("af_c_tracking", "af_c_speed", "af_c_zone") and settings.get("af_c_set") != 6:
        return "请选择追踪方案 6 自定义"
    if key == "af_eye" and not _face_enabled(settings):
        return "请先开启脸部识别"
    if key == "mf_split" and settings.get("mf_assist") != "split":
        return "请选择数码裂像屏"
    if key in ("mf_peak_color", "mf_peak_level") and settings.get("mf_assist") != "peak":
        return "请选择峰值对焦"
    if key in ("af_near", "af_far") and settings.get("af_range") != "custom":
        return "请先将限制范围设为自定义"
    if key == "af_touch" and settings.get("su_touch_screen") == "OFF":
        return "请先开启拍摄触摸屏"
    return ""


def tracking(settings):
    """Resolve presets without overwriting the independently stored custom values."""
    preset = settings.get("af_c_set", 1)
    if preset == 6:
        params = (settings.get("af_c_tracking", 2), settings.get("af_c_speed", 0),
                  settings.get("af_c_zone", "AUTO"))
    else:
        params = _PRESETS[preset - 1]
    return dict(tracking=params[0], speed=params[1], zone=params[2])


def _face_enabled(s):
    return s.get("af_face") == "ON" or s.get("focus_area") == "face"


def _mode(s):
    if s.get("af") == "MF":
        return "single"
    mode = s.get("focus_area", "single")
    if mode == "all":
        return s.get("af_all_mode", "single")
    return "wide" if mode == "face" else mode


def _clamp(x, low, high):
    return min(high, max(low, x))


def _xy(point):
    if isinstance(point, dict):
        point = (point["x"], point["y"])
    x, y = point
    if not (isfinite(x) and isfinite(y)):
        raise ValueError("对焦位置须为有限数值")
    return [_clamp(x, 0., 1.), _clamp(y, 0., 1.)]


def _grid(settings):
    mode = _mode(settings)
    fine = mode == "single" and settings.get("af_points") == 425
    # Map each pair of size settings to one zone size.
    size = _clamp(settings.get("af_size", 3), 1, 6)
    zone = (3, 5, 7)[(size - 1) // 2] if mode == "zone" else 1
    return (25, 17, zone) if fine else (13, 9, zone)


def move(point, dx, dy, settings):
    """Move by grid steps. A zero step snaps a tap. Keep the entire zone in view."""
    cols, rows, zone = _grid(settings)
    margin = zone // 2
    result = []
    for v, step, count, base in zip(_xy(point), (dx, dy), (cols, rows), (13, 9)):
        # Both grids have the same outermost points. Every second fine point
        # coincides with a coarse one, so changing density preserves position.
        pitch = (base - 1) / (base * (count - 1))
        center = count // 2
        index = _clamp(round((v - 0.5) / pitch) + int(step), margin - center, center - margin)
        result.append(round(0.5 + index * pitch, 10))
    return result


def resize(settings, steps=1, *, reset=False):
    """Rear-dial patch. af_all_mode is transient and only used with 'all'."""
    mode = _mode(settings)
    size = _clamp(settings.get("af_size", 3), 1, 6)
    if reset:
        return {} if mode == "wide" else {"af_size": 3}
    slots = {"single": (1, 2, 3, 4, 5, 6), "zone": (1, 3, 5), "wide": (size,)}
    all_modes = settings.get("focus_area") == "all" and settings.get("af") != "MF"
    modes = slots if all_modes else (mode,)
    levels = [(m, n) for m in modes for n in slots[m]]
    at = levels.index((mode, size - (size - 1) % 2 if mode == "zone" else size))
    target = (at + steps) % len(levels) if all_modes else _clamp(at + steps, 0, len(levels) - 1)
    new_mode, n = levels[target]
    patch = {"af_all_mode": new_mode} if all_modes else {}
    if new_mode != "wide":
        patch["af_size"] = n
    return patch


def orient(settings, point, old, new, memory=None):
    """Return (point, settings patch, memory) for a simulated orientation change."""
    saved = dict(memory or {})
    point = _xy(point)
    policy = settings.get("af_orientation", "OFF")
    if policy == "OFF" or old == new:
        return point, {}, saved
    keys = ("af_size", "focus_area", "af_all_mode") if policy == "ON" else ("af_size",)
    saved[old] = (point, {k: settings[k] for k in keys if k in settings})
    target, values = saved.get(new, (point, {}))
    patch = {k: values[k] for k in keys if k in values}
    return move(target, 0, 0, {**settings, **patch}), patch, saved


def _rectangle(point, width, height):
    x, y = _xy(point)
    w, h = _clamp(width, 0.001, 1.), _clamp(height, 0.001, 1.)
    return dict(x=_clamp(x, w/2, 1-w/2), y=_clamp(y, h/2, 1-h/2), w=w, h=h)


def _subject(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, (int, float)):
        return {"distance": value}
    return dict(zip(("x", "y", "w", "h"), value))


def _offset2(a, b):
    x, y = _xy(a)
    u, v = _xy(b)
    return (x-u)**2 + (y-v)**2


def _face_box(subject, point, eye):
    face = subject.get("face")
    if face is False or not (face or subject.get("eyes")):
        return None
    data = subject if not face or face is True else {**subject, **_subject(face)}
    if "x" not in data or "y" not in data:
        return None
    w, h = data.get("w", 0.16), data.get("h", 0.28)
    eyes = data.get("eyes") or {}
    if eye != "OFF":
        visible = {k: eyes[k] for k in ("left", "right") if eyes.get(k)}
        if visible:
            side = eye if eye in visible else min(visible, key=lambda k: _offset2(visible[k], point))
            return dict(_rectangle(visible[side], w*0.24, h*0.19), target=side + "_eye")
    return dict(_rectangle(data, w, h), target="face")


def _scene_distance(settings, point):
    """Estimate the depth of a synthetic scene when a sample has no distance."""
    scene = settings.get("scene")
    if scene == "chart":
        return 2
    if scene == "gradient":
        return 1.5
    y = _xy(point)[1]
    return _INF if y < 0.63 else round(2 + 80 * (1 - y)**2, 2)


def depth_of_field(settings, *, distance=None, subject=None, aperture=None):
    """Thin lens in mm. Input/output object distances in metres, far_m=None for ∞.

    The assumed acceptable blur is one sensor pixel or 0.020 mm for prints.
    focus_depth_mm is the image-side tolerance span at the sensor, distinct
    from the object-space near and far limits. AUTO falls back to f/5.6.
    """
    f = float(settings.get("focal", 23))
    stop = settings.get("aperture", "AUTO") if aperture is None else aperture
    n = 5.6 if stop in ("A", "AUTO") else float(stop)
    if distance is None:
        distance = settings.get("focus_m", settings.get("distance", 5))
    if subject is None:
        subject = settings.get("subject_m", distance)
    d, u = float(distance), float(subject)
    if not (all(map(isfinite, (f, n, d, u))) and f > 0 and n > 0 and min(d, u)*1000 > f):
        raise ValueError("焦距和光圈须为正数，对焦距离和物距须大于焦距")
    coc = 0.020 if settings.get("af_dof") == "film" else _PIXEL_MM
    # Use reciprocal distances so the infinity stop is exact.
    di = 0 if d >= _INF else 1 / (d*1000)
    ui = 0 if u >= _INF else 1 / (u*1000)
    k = f*f / (n*(1-f*di))
    tolerance = coc/k
    near = 1 / (di+tolerance) / 1000
    far = None if di <= tolerance + 1e-15 else 1 / (di-tolerance) / 1000
    blur = k * abs(ui-di)
    return dict(source="model", focus_m=d, subject_m=u, aperture=n, coc_mm=coc,
                near_m=near, far_m=far, hyperfocal_m=(f*f/(n*coc) + f)/1000,
                focus_depth_mm=2*n*coc/(1-f*di), blur_mm=blur,
                in_focus=blur <= coc*(1+1e-10))


def _depth(settings, point, subject):
    actual = subject.get("distance", subject.get("subject_m", settings.get("subject_m")))
    if actual is None:
        actual = _scene_distance(settings, point)
    manual = settings.get("af") == "MF" or settings.get("af_override")
    focus = settings.get("focus_m")
    if focus is None:
        focus = settings.get("distance", 5) if manual else actual
    return depth_of_field(settings, distance=focus, subject=actual)


def frame(settings, point, *, subject=None):
    """Normalized display box, cell boxes, metering point and depth estimate.

    subject can be a distance, [x, y], [x, y, w, h], or a mapping with those
    keys plus distance, face=True and eyes={left: [x, y], right: [x, y]}.
    Use faces=[...] for multiple annotated people. No image classifier runs.
    """
    obj = _subject(subject)
    if _face_enabled(settings) and obj.get("faces") and settings.get("af") != "MF":
        person = min(obj["faces"], key=lambda f: _offset2(f, point))
        obj = {**obj, **_subject(person), "face": True, "faces": []}
    mode = _mode(settings)
    cols, rows, zone = _grid(settings)
    x, y = move(point, 0, 0, settings)
    size = _clamp(settings.get("af_size", 3), 1, 6)
    if mode == "zone":
        extent = zone
    elif mode == "wide":
        extent = 1
    else:
        extent = (0.32, 0.43, 0.55, 0.68, 0.82, 1.)[size-1]
    box = dict(_rectangle((x, y), extent/13, extent/9), target=mode)
    af = settings.get("af", "AF-S")
    if mode == "wide" and "x" in obj and "y" in obj:
        box = dict(_rectangle(obj, obj.get("w", 1/13), obj.get("h", 1/9)),
                   target="tracking" if af == "AF-C" else "wide")
    if af != "MF" and _face_enabled(settings):
        box = _face_box(obj, point, settings.get("af_eye", "AUTO")) or box
    face = box["target"] in ("left_eye", "right_eye", "face")
    cells = []
    if mode == "zone" and not face:
        offsets = range(-(zone//2), zone//2 + 1)
        cells = [_rectangle((x+i/13, y+j/9), 1/13, 1/9) for j in offsets for i in offsets]
        if "x" in obj and "y" in obj and (abs(obj["x"]-x) <= zone/26
                                           and abs(obj["y"]-y) <= zone/18):
            min(cells, key=lambda cell: _offset2(obj, cell))["active"] = True
    linked = (settings.get("meter") == "spot" and settings.get("af_spot", "ON") == "ON"
              and af != "MF" and not _face_enabled(settings))
    meter = [box["x"], box["y"]] if face or linked else [0.5, 0.5]
    dof = _depth(settings, box, obj)
    guide = corrected = None
    if (settings.get("finder") == "OVF" and settings.get("af_corrected") == "ON"
            and dof["focus_m"] >= 0.5):
        # Illustrative viewfinder offset for a 0.5 m reference. No calibration.
        def parallax(factor):
            return _rectangle((box["x"] + 0.07*factor, box["y"] + 0.05*factor),
                              box["w"], box["h"])
        guide = parallax(1)
        corrected = parallax(0 if dof["focus_m"] >= _INF else 0.5/dof["focus_m"])
    return dict(box, source="model", mode=mode, grid=[cols, rows], zone=zone,
                zones=cells, show_points=mode != "single" and not face and
                settings.get("af_show_points", "ON") == "ON", meter_point=meter,
                dof=dof, guide=guide, corrected=corrected)


def _zoom(settings, manual, mode):
    # af_zoom is an explicit rear-dial request. A ring event may auto-enable it.
    af = settings.get("af", "AF-S")
    if af == "AF-C" or (af == "AF-S" and (_mode(settings) != "single"
                                          or settings.get("af_pre") == "ON")):
        return 1
    automatic = manual and settings.get("af_check") == "ON" and settings.get("ring_active")
    scale = settings.get("af_zoom", 3 if automatic else 1)
    if scale <= 1:
        return 1
    return 3 if mode in ("split", "prism") else min(10, scale)


def control_zoom(settings, requested=3):
    """Select a 3× or 6× preview, subject to the current focus mode."""
    manual = settings.get("af") == "MF"
    mode = settings.get("mf_assist", "standard") if manual else "standard"
    scale = 3 if mode in ("split", "prism") or requested < 6 else 6
    return _zoom(dict(settings, af_zoom=scale), manual, mode)


def turn_zoom(settings, current, steps):
    """Step between preview magnifications. Split and prism use a fixed scale."""
    if current not in (3, 6) or type(steps) is not int or not steps:
        raise ValueError("需要已放大的画面和非零拨轮步数")
    return control_zoom(settings, 6 if steps > 0 else 3)


def _peaking(image, settings):
    from PIL import Image, ImageChops, ImageFilter

    grey = image.convert("L")
    contrast = ImageChops.difference(grey.filter(ImageFilter.MaxFilter(3)),
                                     grey.filter(ImageFilter.MinFilter(3)))
    high = settings.get("mf_peak_level", "high") == "high"
    threshold, alpha = (30, 240) if high else (70, 170)
    mask = contrast.point([_clamp((v-threshold)*5, 0, alpha) for v in range(256)])
    color = _PEAK[settings.get("mf_peak_color", "white")]
    return Image.composite(Image.new("RGB", image.size, color), image, mask)


def _split(image, settings, dof):
    w, h = image.size
    left, right = w//4, w-w//4
    top, height = h//4, h-2*(h//4)
    miss = max(0., dof["blur_mm"] - dof["coc_mm"])
    shift = min(left, round(w*min(0.045, 0.5*miss)))
    if dof["focus_m"] < dof["subject_m"]:
        shift = -shift
    result = image.copy()
    for i in range(4):
        y0, y1 = top + i*height//4, top + (i+1)*height//4
        if y0 == y1:
            continue
        dx = shift if i % 2 else -shift
        band = image.crop((left+dx, y0, right+dx, y1))
        if settings.get("mf_split", "mono") == "mono":
            band = band.convert("L")
        result.paste(band, (left, y0))
    return result


def _prism(image, dof):
    from PIL import Image, ImageDraw

    if dof["in_focus"]:
        return image
    w, h = image.size
    side = max(1, min(w, h)//2)
    x, y = (w-side)//2, (h-side)//2
    region = image.crop((x, y, x+side, y+side))
    # Alternating triangular facets in a circular patch. Contrast and
    # displacement fade as blur approaches the circle of confusion.
    strength = min(1., (dof["blur_mm"]/dof["coc_mm"] - 1)/6)
    cell = max(4, side//24)
    mesh = Image.new("L", region.size)
    draw = ImageDraw.Draw(mesh)
    for j in range(0, side, cell):
        for i in range(0, side, cell):
            draw.polygon(((i, j), (i+cell-1, j), (i, j+cell-1)), fill=255)
    offset = max(1, round(cell*strength*0.4))
    pad = image.crop((x-offset, y, x+side+offset, y+side))
    dark = Image.blend(pad.crop((0, 0, side, side)), Image.new("RGB", region.size), 0.25)
    light = pad.crop((offset*2, 0, side+offset*2, side))
    light = Image.blend(light, Image.new("RGB", region.size, "white"), 0.25)
    facets = Image.composite(light, dark, mesh)
    mask = Image.new("L", region.size)
    ImageDraw.Draw(mask).ellipse((0, 0, side-1, side-1), fill=round(255*strength))
    result = image.copy()
    result.paste(facets, (x, y), mask)
    return result


def assist(image, settings):
    """RGB Pillow preview only. Pass the metered aperture, subject_m, focus_m
    and point/aim with settings when available. ring_active requests auto zoom,
    af_zoom sets magnification, af_override indicates AF-S manual fine tuning.
    An optical finder itself cannot show an electronic assist.
    """
    from PIL import Image

    result = image.convert("RGB")
    if settings.get("finder") == "OVF" and not settings.get("inset"):
        return result
    af = settings.get("af", "AF-S")
    override = af == "AF-S" and settings.get("af_mf") == "ON" and settings.get("af_override")
    manual = af == "MF" or override
    mode = settings.get("mf_assist", "standard") if manual else "standard"
    if override and mode in ("split", "prism"):
        mode = "standard"
    point = settings.get("point", settings.get("aim", (0.5, 0.5)))
    scale = _zoom(settings, manual, mode)
    if scale > 1:
        w, h = result.size
        dw, dh = max(1, round(w/scale)), max(1, round(h/scale))
        x, y = _xy(point)
        left = _clamp(round(w*x - dw/2), 0, w-dw)
        top = _clamp(round(h*y - dh/2), 0, h-dh)
        result = result.resize((w, h), Image.Resampling.BICUBIC, (left, top, left+dw, top+dh))
    if mode == "peak":
        return _peaking(result, settings)
    if mode in ("split", "prism"):
        # The print/display scale is a readout preference, not a lens setting.
        dof = _depth(dict(settings, af_dof="pixel"), point, {})
        return _split(result, settings, dof) if mode == "split" else _prism(result, dof)
    return result


def focus_limits(settings):
    """Effective AF limits, including the simulated lens minimum, in metres."""
    minimum = settings.get("min_focus_m", 0.1)
    mode = settings.get("af_range")
    if mode == "custom":
        near, far = sorted((settings.get("af_near", 0.3), settings.get("af_far", _INF)))
    else:
        near, far = {"preset1": 2, "preset2": 5}.get(mode, minimum), _INF
    return (minimum, _INF) if near < minimum else (near, far)


def _choose(settings, point, subject, previous, continuous, frame_fn=frame):
    """Pick among annotated scene samples, giving face AF priority over the area."""
    obj = _subject(subject)
    choices = obj.get("candidates", [obj])
    if _face_enabled(settings) and obj.get("faces"):
        choices = [dict(_subject(person), face=True) for person in obj["faces"]]
    box = frame_fn(settings, point)
    low, high = focus_limits(settings)
    mode = box["mode"]
    policy = tracking(settings)["zone"] if continuous and mode == "zone" else "AUTO"
    found = []
    for i, raw in enumerate(choices):
        item = _subject(raw)
        pos = item if "x" in item and "y" in item else box
        distance = item.get("distance", item.get("subject_m", settings.get("subject_m")))
        if distance is None:
            distance = _scene_distance(settings, pos)
        face = _face_enabled(settings) and _face_box(item, point, "OFF") is not None
        inside = (abs(pos["x"] - box["x"]) <= box["w"]/2 + 1e-9
                  and abs(pos["y"] - box["y"]) <= box["h"]/2 + 1e-9)
        if not (low <= distance <= high and (face or mode == "wide" or inside)):
            continue
        ident = item.get("id", i)
        offset = _offset2(pos, box)
        if mode == "wide" and not continuous:
            rank = -item.get("contrast", 1)
        elif policy == "front":
            rank = distance
        elif policy == "AUTO" and continuous and ident == previous.get("id"):
            rank = -1
        else:
            rank = offset
        found.append(((not face, rank, offset), dict(item, distance=distance, id=ident)))
    return min(found, key=lambda pair: pair[0])[1] if found else None


def evaluate(settings, point, *, subject=None, previous=None, half=True, af_on=False, ring=False, frame_fn=frame):
    """Advance one local focus observation. Feed the result back as previous.

    Use subject as in frame(), or {"candidates": [...]} with stable ids, distance
    in metres and optional contrast in [0, 1]. An empty candidate list means
    the subject is missing. Tracking delays are measured in samples.
    Pass half=False on release or clear previous before the next press to
    avoid carrying over AF-S lock. af_on also drives instant AF in MF.
    """
    af = settings.get("af", "AF-S")
    manual = af == "MF"
    effective = settings.get("af_instant", "AF-S") if manual and af_on else af
    continuous = effective == "AF-C"
    shutter_af = settings.get("su_af_c" if af == "AF-C" else "su_af_s", "ON") == "ON"
    demand = af_on or (half and shutter_af and not manual)
    pre = not demand and not manual and settings.get("af_pre") == "ON"
    same_lever = previous and previous.get("lever") == af
    prior = previous if same_lever and previous.get("af") == effective else {}
    locked = demand and prior.get("status") == "locked"
    override = (af == "AF-S" and settings.get("af_mf") == "ON" and demand and
                (prior.get("af_override", False) or (locked and ring)))
    item = _choose(settings, point, subject, prior, continuous, frame_fn) if demand or pre else None
    obj = item or _subject(subject)
    distance = obj.get("distance", obj.get("subject_m", settings.get("subject_m")))
    if distance is None:
        distance = _scene_distance(settings, point)
    ring_m = settings.get("distance", 5)
    focus_m = prior.get("focus_m", settings.get("focus_m") or ring_m)
    ident, wait = prior.get("id"), 0
    dark = settings.get("scene_ev", 13) < 3
    lamp = (demand and not locked and not override and dark and distance <= 3 and
            settings.get("af_light", "ON") == "ON")
    if override or (manual and not af_on):
        status, focus_m = "manual", ring_m
        if manual and same_lever and not ring and previous["ring_m"] == ring_m:
            # Releasing AF-ON in MF leaves the lens at the acquired distance.
            focus_m = previous["focus_m"]
    elif not demand and not pre:
        status, ident = "idle", None
    elif locked:
        status = "locked"
    elif item is None or item.get("contrast", 1) <= 0 or (dark and not lamp):
        status = "failed"
    else:
        params = tracking(settings)
        new_id = item["id"]
        if continuous and ident is not None and new_id != ident:
            wait = prior.get("wait", 0) + 1 if prior.get("pending") == new_id else 1
        if 0 < wait <= params["tracking"]:
            status = "seeking"
        else:
            if continuous and ident == new_id:
                # Smooth a moving target in dioptres. Higher speed sensitivity
                # follows larger distance changes within fewer observations.
                fraction = (0.60, 0.82, 1.)[params["speed"]]
                focus_m = 1 / ((1-fraction)/focus_m + fraction/distance)
                if abs(focus_m-distance) < 0.001:
                    focus_m = distance
            else:
                focus_m = distance
            ident, wait = new_id, 0
            status = "prefocus" if pre else "tracking" if continuous else "locked"
    view = frame_fn(dict(settings, focus_m=focus_m), point, subject=dict(obj, distance=distance))
    if (locked or wait) and "frame" in prior:
        # The distance readout can change while the reticle still marks the
        # locked target or the target awaiting reacquisition after occlusion.
        view = dict(prior["frame"], dof=view["dof"])
    priority = (settings.get("af_priority_c", "release") if continuous
                else settings.get("af_priority_s", "focus"))
    focused = (status in ("locked", "tracking", "prefocus", "manual")
               and view["dof"]["blur_mm"] <= _PIXEL_MM*(1+1e-10))
    can_release = manual or override or locked or not shutter_af or priority == "release" or focused
    return dict(source="model", status=status, af=effective, lever=af, ring_m=ring_m,
                id=ident, wait=wait,
                pending=item["id"] if wait else None, lamp=lamp, af_override=override,
                focus_m=focus_m, subject_m=distance, frame=view, focused=focused,
                can_release=can_release)


def touch(settings, point, *, recording=False, zoomed=False, cancel=False):
    """Describe one touch for the host, without pressing a shutter or writing media."""
    mode = settings.get("af_touch", "area")
    movie = settings.get("drive") == "movie"
    af = settings.get("af", "AF-S")
    x, y = _xy(point)
    if cancel:
        return dict(action="af_off")
    if disabled("af_touch", settings):
        return dict(action="none")
    if zoomed and max(abs(x-0.5), abs(y-0.5)) > 0.25:
        return dict(action="pan", point=[x, y])
    if mode == "OFF":
        return dict(action="none")
    target = settings.get("point", settings.get("aim", (0.5, 0.5))) if zoomed else point
    aim = move(target, 0, 0, settings)
    if mode == "area" and not zoomed and not (movie and af == "AF-C"):
        return dict(action="area", point=aim)
    operation = {"AF-S": "lock", "AF-C": "track", "MF": "instant"}[af]
    if mode == "shoot" and not movie:
        return dict(action="shoot", point=aim, focus=operation,
                    burst=settings.get("drive") in ("burst", "es_burst", "es_crop", "cl"))
    if mode == "shoot" and not (recording or zoomed):
        return dict(action="record_start", point=aim, focus=operation)
    return dict(action="af", point=aim, focus=operation)
