# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Inspect one local JPEG header, estimate file budgets, or check a preview surface."""
import argparse
import json

from aspect import QUALITY, profile, select
from lab import offset, positive, read_json, regular, require


def exact(f, n):
    data = f.read(n)
    require(len(data) == n, "truncated JPEG segment")
    return data


def main_image(f):
    """Skip APPn and COM payloads as units. Never search for a thumbnail's SOF."""
    require(exact(f, 2) == b"\xff\xd8", "not a JPEG stream")
    result = None
    components = set()
    for _ in range(4096):
        require(exact(f, 1) == b"\xff", "bad JPEG marker")
        code = exact(f, 1)[0]
        while code == 255:
            require(f.tell() < 32 * 1024 * 1024, "header too long")
            code = exact(f, 1)[0]
        require(code not in (0, 1) and not 0xD0 <= code <= 0xD9, "unexpected marker before scan")
        length = int.from_bytes(exact(f, 2), "big") - 2
        require(length >= 0 and length + f.tell() <= 32 * 1024 * 1024, "bad or excessive header")
        if code in (0xC0, 0xC1, 0xC2):
            require(result is None and length >= 9, "invalid or multiple frame headers")
            header = exact(f, length)
            h, w = int.from_bytes(header[1:3], "big"), int.from_bytes(header[3:5], "big")
            k = header[5]
            require(w and h and k and length == 6 + k * 3, "invalid stored frame dimensions")
            components = set(header[6::3])
            require(len(components) == k, "duplicate frame component")
            result = {"size": [w, h], "precision": header[0], "components": k}
        elif code == 0xDA:
            require(result is not None, "missing supported frame header")
            scan = exact(f, length)
            require(len(scan) >= 6 and 1 <= scan[0] <= result["components"]
                    and len(scan) == 4 + 2 * scan[0], "invalid first scan header")
            selectors = set(scan[1:1+2*scan[0]:2])
            require(len(selectors) == scan[0] and selectors <= components,
                    "unknown or duplicate first scan component")
            start = f.tell()
            require(f.seek(0, 2) > start + 2, "missing scan data")
            f.seek(-2, 2)
            result["ends_in_eoi"] = exact(f, 2) == b"\xff\xd9"
            result["scope"] = "SOF, first SOS length and component IDs, final EOI only. No pixel decoding"
            return result
        else:
            f.seek(length, 1)
    raise ValueError("no scan within header bound")


def estimate(quality, jpeg, raw, slots, policy, peak_jpeg=None):
    """A file budget is supplied per type. Allocation rounding is per file, then per card."""
    require(quality in QUALITY and policy in ("single", "backup", "split"), "invalid quality or policy")
    has_jpeg, has_raw = quality != "RAW", quality.endswith("RAW")
    for need, n in [(has_jpeg, jpeg), (has_raw, raw)]:
        require(positive(n) if need else type(n) is int and n == 0,
                "give a positive byte budget for each selected file type, omit other types")
    require(len(slots) == (1 if policy == "single" else 2), "slot count inconsistent with policy")
    require(policy != "split" or (has_raw and has_jpeg), "split expects a RAW+JPEG pair")
    require(peak_jpeg is None or (quality in ("FINE", "NORMAL")
            and positive(peak_jpeg) and peak_jpeg >= jpeg),
            "a first-three peak must be at least the normal JPEG-only budget")
    counts = []
    for index, (free, unit, entries) in enumerate(slots):
        require(offset(free) and positive(unit) and offset(entries), "invalid capacity, unit or file count")
        sizes = [raw, jpeg] if policy != "split" else [[raw], [jpeg]][index]
        used = sum((n + unit - 1) // unit * unit for n in sizes)
        files = sum(1 for n in sizes if n)
        peak = used if peak_jpeg is None else (peak_jpeg + unit - 1) // unit * unit
        initial = min(3, free // peak)
        by_space = initial + ((free - 3 * peak) // used if initial == 3 else 0)
        counts.append({"allocated_per_shot": used, "first_three_each": peak,
                       "files_per_shot": files, "shots": min(by_space, entries // files)})
    return {"policy": policy, "quality": quality, "per_slot": counts,
            "estimated_groups": min(s["shots"] for s in counts),
            "scope": "supplied budgets only, not actual future file lengths"}


def surface(total, stride, pixel, start, width, height, source_stride=None):
    """All offsets, allocation and stride in bytes. Width/height use physical pixels."""
    require(all(positive(x) for x in [total, stride, pixel, width, height]) and type(start) is int,
            "invalid units")
    end = start + (height - 1) * stride + width * pixel
    issues = []
    if start < 0:
        issues.append("before_buffer")
    if stride % pixel or start % pixel:
        issues.append("partial_pixel")
    if width * pixel + (start % stride) > stride:
        issues.append("row_crossing")
    if end > total:
        issues.append("past_end")
    bounded = not issues
    if source_stride is not None:
        require(positive(source_stride), "invalid measured source stride")
        if stride != source_stride:
            issues.append("different_source_stride")
    return dict(exclusive_end=end, issues=issues, within_bounds=bounded,
                stride_matches_source=None if source_stride is None else stride == source_stride,
                scope="contiguous single-plane layout with row zero at buffer start")


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    photo = sub.add_parser("jpeg")
    photo.add_argument("image")
    photo.add_argument("--expect", nargs=3, metavar=("MODE", "TIER", "RATIO"))
    photo.add_argument("--profile")
    count = sub.add_parser("estimate")
    count.add_argument("quality", choices=QUALITY)
    count.add_argument("--slot", type=int, nargs=3, action="append", required=True,
                       metavar=("FREE_BYTES", "ALLOCATION_UNIT", "FREE_FILE_ENTRIES"))
    count.add_argument("--policy", choices=["single", "backup", "split"], default="single")
    count.add_argument("--jpeg", type=int, default=0)
    count.add_argument("--raw", type=int, default=0)
    count.add_argument("--peak-jpeg", type=int, help="JPEG only, separate byte budget for each of shots 1..3")
    plane = sub.add_parser("surface")
    plane.add_argument("--source-stride", type=int, help="measured producer pitch in bytes for the same plane")
    for name in ["total", "stride", "pixel", "start", "width", "height"]:
        plane.add_argument(name, type=int)
    try:
        ns = parser.parse_args(args)
        rc = 0
        if ns.action == "jpeg":
            require(not ns.profile or ns.expect, "use --profile with --expect")
            with regular(ns.image) as f:
                result = main_image(f)
            if not result["ends_in_eoi"]:
                rc = 4
            if ns.expect:
                p = read_json(ns.profile) if ns.profile else profile()
                desired = select(p, *ns.expect)["size"]
                result.update(expected=desired, dimensions_match=desired == result["size"])
                if not result["dimensions_match"]:
                    rc = 4
        elif ns.action == "estimate":
            result = estimate(ns.quality, ns.jpeg, ns.raw, ns.slot, ns.policy, ns.peak_jpeg)
        else:
            result = surface(ns.total, ns.stride, ns.pixel, ns.start, ns.width, ns.height, ns.source_stride)
            if result["issues"]:
                rc = 4
        print(json.dumps(result, indent=2))
        return rc
    except OSError:
        parser.error("local input unavailable")
    except (ValueError, TypeError, OverflowError, RecursionError, KeyError) as exc:
        parser.error(str(exc) if type(exc) is ValueError else "invalid input structure")


if __name__ == "__main__":
    raise SystemExit(main())
