"""In-memory colour metrics for encoded sRGB samples and D65 CIELAB."""

import numpy as np

__all__ = ["srgb_to_lab", "ciede2000", "compare_rgb"]

_BLOCK_SIZE = 65536
_DELTA = 6 / 29


def _triples(values, name, *, rgb=False):
    array = np.asarray(values)
    if array.ndim == 0 or array.shape[-1] != 3:
        raise ValueError(f"{name} must have shape (..., 3)")
    if array.dtype.kind not in "iuf":
        raise TypeError(f"{name} must contain real numbers")
    if array.size:
        lo, hi = array.min(), array.max()
        if not (np.isfinite(lo) and np.isfinite(hi)):
            raise ValueError(f"{name} must be finite")
        if rgb and (lo < 0 or hi > 1):
            raise ValueError(f"{name} must be encoded sRGB in [0, 1]")
    return array


def _blocks(*arrays):
    # Iterate over pixels so a buffer boundary cannot split a triple. This
    # also avoids copying entire strided images or expanding broadcast inputs.
    planes = [plane for array in arrays for plane in np.moveaxis(array, -1, 0)]
    start = 0
    for channels in np.nditer(planes, order="C", op_dtypes=np.dtype(np.float64),
                              casting="same_kind", buffersize=_BLOCK_SIZE,
                              flags=["external_loop", "buffered", "zerosize_ok"]):
        stop = start + channels[0].size
        yield slice(start, stop), channels
        start = stop


def _linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _lab_f(t):
    return np.where(t > _DELTA**3, np.cbrt(t), t / (3 * _DELTA**2) + 4 / 29)


def _lab(r, g, b):
    r, g, b = _linear(r), _linear(g), _linear(b)
    # sRGB primaries, D65 white XYZ = (0.95047, 1, 1.08883). Each relative
    # XYZ row sums to one. Using G as the base keeps grays exactly neutral.
    dr, db = r - g, b - g
    x = _lab_f(g + (0.412456439089692 * dr + 0.180437483266399 * db) / 0.95047)
    y = _lab_f(g + 0.212672851405623 * dr + 0.072174993306560 * db)
    z = _lab_f(g + (0.019333895582329 * dr + 0.950304078536368 * db) / 1.08883)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def srgb_to_lab(rgb):
    """Convert finite encoded sRGB in [0, 1] to D65 Lab in float64.

    Accepts a single triple or any (..., 3) array and preserves its shape.
    There is no clipping, integer rescaling, ICC processing or D50 adaptation.
    """
    rgb = _triples(rgb, "rgb", rgb=True)
    result = np.empty(rgb.shape, dtype=np.float64)
    flat = result.reshape(-1, 3)
    for rows, channels in _blocks(rgb):
        flat[rows] = np.column_stack(_lab(*channels))
    return result


def _chroma_factor(c):
    c7 = c**7
    return np.sqrt(c7 / (c7 + 25**7))


def _hue(a, b):
    # atan2(-0, -0) can give -180 degrees, but a neutral has hue zero.
    return np.where((a == 0) & (b == 0), 0.0, np.degrees(np.arctan2(b, a)) % 360)


def _delta_e(l1, a1, b1, l2, a2, b2):
    # Sharma, Wu & Dalal (2005), equations 1-22, kL = kC = kH = 1.
    c_mean = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - _chroma_factor(c_mean))
    a1, a2 = (1 + g) * a1, (1 + g) * a2
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = _hue(a1, b1), _hue(a2, b2)

    neutral = (c1 == 0) | (c2 == 0)
    dh, h_sum = h2 - h1, h1 + h2
    # Opposite vectors can round a few ulps beyond the inclusive 180° tie.
    wrap = np.abs(dh) > 180 + 2 * np.spacing(360.0)
    dh = np.where(wrap, dh - np.copysign(360.0, dh), dh)
    dh = np.where(neutral, 0.0, dh)
    delta_h = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh / 2))
    h_mean = np.where(wrap, h_sum / 2 + np.where(h_sum < 360, 180, -180), h_sum / 2)
    h_mean = np.where(neutral, h_sum, h_mean)

    c_mean = (c1 + c2) / 2
    l_offset_sq = ((l1 + l2) / 2 - 50) ** 2
    t = (1 - 0.17 * np.cos(np.radians(h_mean - 30))
         + 0.24 * np.cos(np.radians(2 * h_mean))
         + 0.32 * np.cos(np.radians(3 * h_mean + 6))
         - 0.20 * np.cos(np.radians(4 * h_mean - 63)))
    theta = 30 * np.exp(-((h_mean - 275) / 25) ** 2)
    rt = -2 * _chroma_factor(c_mean) * np.sin(np.radians(2 * theta))
    dl = (l2 - l1) / (1 + 0.015 * l_offset_sq / np.sqrt(20 + l_offset_sq))
    dc = (c2 - c1) / (1 + 0.045 * c_mean)
    d_h = delta_h / (1 + 0.015 * c_mean * t)
    return np.sqrt(dl**2 + dc**2 + d_h**2 + rt * dc * d_h)


def ciede2000(lab1, lab2):
    """Compute CIEDE2000 with unit weights for finite Lab (..., 3) inputs.

    Leading dimensions broadcast. Returns a float64 array without the channel
    axis, or a NumPy float64 scalar for two single colours.
    """
    first = _triples(lab1, "lab1")
    second = _triples(lab2, "lab2")
    shape = np.broadcast_shapes(first.shape[:-1], second.shape[:-1])
    result = np.empty(shape, dtype=np.float64)
    flat = result.reshape(-1)
    try:
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            for rows, channels in _blocks(first, second):
                flat[rows] = _delta_e(*channels)
    except FloatingPointError as exc:
        raise ValueError("Lab values exceed the numerical range of CIEDE2000") from exc
    return result[()]


def _summary(errors, sums):
    count = errors.size
    if count:
        mean, maximum = float(errors.mean()), float(errors.max())
        # The caller supplies private scratch space, disposable after this call.
        median, p90, p95 = np.percentile(errors, [50, 90, 95], overwrite_input=True).tolist()
        bias, mae = (sums / count).tolist()
    else:
        mean = maximum = median = p90 = p95 = None
        bias, mae = [None] * 3, [None] * 3
    return {
        "count": count,
        "delta_e2000": {"mean": mean, "median": median, "p90": p90, "p95": p95, "max": maximum},
        "rgb_bias": bias,
        "rgb_mae": mae,
    }


def _rgb_sums(diff):
    return np.stack((diff.sum(axis=0), np.abs(diff).sum(axis=0)))


def compare_rgb(predicted, reference):
    """Compare aligned, equally shaped nonempty sRGB arrays in [0, 1].

    The overall and regional summaries contain count, delta_e2000 (mean,
    median, p90, p95, max), rgb_bias (mean predicted minus reference) and
    rgb_mae (mean absolute error). Both RGB lists use encoded R, G, B units
    in the input scale. Percentiles use linear interpolation. Empty regions
    have count zero and JSON null for every unavailable measurement.

    Reference L* defines shadows (<30), midtones ([30, 70)) and highlights
    (>=70). The overlapping "skin" proxy selects warm colours with L* 20-90,
    C*ab 8-50 and hab 25-75 degrees, inclusive. It is not a face detector.
    """
    predicted = _triples(predicted, "predicted", rgb=True)
    reference = _triples(reference, "reference", rgb=True)
    if predicted.shape != reference.shape or not predicted.size:
        raise ValueError("predicted and reference must have the same nonempty shape")

    count = predicted.size // 3
    errors = np.empty(count, dtype=np.float64)
    masks = {name: np.empty(count, dtype=bool)
             for name in ("shadows", "midtones", "highlights", "skin")}
    overall = np.zeros((2, 3))
    sums = {name: np.zeros_like(overall) for name in masks}
    for rows, channels in _blocks(predicted, reference):
        pred, ref = channels[:3], channels[3:]
        l, a, b = _lab(*ref)
        errors[rows] = _delta_e(*_lab(*pred), l, a, b)
        masks["shadows"][rows] = l < 30
        masks["midtones"][rows] = (l >= 30) & (l < 70)
        masks["highlights"][rows] = l >= 70
        c, h = np.hypot(a, b), _hue(a, b)
        masks["skin"][rows] = ((l >= 20) & (l <= 90) & (c >= 8) & (c <= 50)
                               & (h >= 25) & (h <= 75))
        diff = np.column_stack([p - r for p, r in zip(pred, ref)])
        overall += _rgb_sums(diff)
        for name, mask in masks.items():
            sums[name] += _rgb_sums(diff[mask[rows]])

    # Compute regional percentiles before partitioning the full error array.
    regions = {name: _summary(errors[mask], sums[name]) for name, mask in masks.items()}
    return {**_summary(errors, overall), "regions": regions}
