# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Aspect registry, exact integer crop and observable selection checkpoints."""
import argparse
from fractions import Fraction
import json
from math import gcd, lcm
import re

from lab import fields, label, labels, positive, read_json, require

QUALITY = ("FINE", "NORMAL", "FINE+RAW", "NORMAL+RAW", "RAW")


def profile():
    """Public reference dimensions, not a device table or a firmware layout."""
    native = ["3:2", "16:9", "1:1"]
    def tier(w, h, wide):
        return {native[0]: [w, h], native[1]: [w, wide], native[2]: [h, h]}
    return {
        "native": native, "added": ["65:24", "5:4", "7:6", "4:3"],
        "alignment": [16, 16],
        "codes": {tier_name: [7 * i + a for a in (1, 2, 3, 4, 5, 6, 0)]
                  for i, tier_name in enumerate("LMS")},
        "modes": {"still": {"L": tier(6240, 4160, 3512), "M": tier(4416, 2944, 2488),
                            "S": tier(3120, 2080, 1760)},
                  "sports": {"M": tier(4992, 3328, 2808)}}}


def ratio(label_text):
    require(isinstance(label_text, str)
            and re.fullmatch(r"[1-9][0-9]{0,4}:[1-9][0-9]{0,4}", label_text),
            "ratio must be a pair of positive integers, e.g. 65:24")
    return Fraction(*map(int, label_text.split(":")))


def axes(pair):
    require(type(pair) is list and len(pair) == 2 and all(positive(x) and x <= 65535 for x in pair),
            "expected two positive integer axes up to 65535")
    return pair


def crop(bounds, target, alignment):
    """Largest exact rectangle. Origin is the centred integer position, not a sensor command."""
    w, h = axes(bounds)
    ax, ay = axes(alignment)
    f = ratio(target)
    x, y = f.numerator, f.denominator
    quantum = lcm(ax // gcd(ax, x), ay // gcd(ay, y))
    scale = min(w // x, h // y) // quantum * quantum
    require(scale > 0, "no aligned rectangle fits")
    cw, ch = scale * x, scale * y
    return [cw, ch], [(w - cw) // 2, (h - ch) // 2]


def registry(p):
    fields(p, "native added alignment codes modes")
    native, added, codes, modes = p["native"], p["added"], p["codes"], p["modes"]
    axes(p["alignment"])
    require(type(native) is list and native and type(added) is list, "expected native and added arrays")
    order = native + added
    require(len(order) <= 64 and len({ratio(x) for x in order}) == len(order), "duplicate or excessive ratios")
    require(type(codes) is dict and 0 < len(codes) <= 24 and labels(list(codes)), "invalid tier names")
    require(type(modes) is dict and 0 < len(modes) <= 64 and labels(list(modes)), "invalid mode names")
    seen = set()
    for values in codes.values():
        require(type(values) is list and len(values) == len(order), "each tier needs one code per ratio")
        for code in values:
            require(type(code) is int and 0 <= code < 2**32 and code not in seen, "invalid or duplicate code")
            seen.add(code)
    result = {}
    for mode, tiers in modes.items():
        require(type(tiers) is dict and tiers and tiers.keys() <= codes.keys(), "unexpected mode tiers")
        visible = []
        for tier, sizes in tiers.items():
            fields(sizes, " ".join(native))
            full = axes(sizes[native[0]])
            for r, value in zip(order, codes[tier]):
                if r in native:
                    size, origin = axes(sizes[r]), None
                    require(all(x <= y for x, y in zip(size, full)), "native size outside its envelope")
                else:
                    size, origin = crop(full, r, p["alignment"])
                visible.append(dict(index=len(visible), tier=tier, ratio=r, code=value, size=size, xy=origin))
        result[mode] = visible
    return result


def select(p, mode, tier, target):
    menus = registry(p)
    require(label(mode) and mode in menus, "unknown mode")
    for row in menus[mode]:
        if (row["tier"], row["ratio"]) == (tier, target):
            return row
    raise ValueError("unavailable tier or aspect in this mode")


def step(p, mode, current, direction):
    require(type(direction) is int and direction in (-1, 1), "expected one detent")
    require(type(current) is int, "invalid selection")
    rows = registry(p).get(mode, [])
    start = next((row for row in rows if row["code"] == current), None)
    require(start is not None, "unknown selection for this context")
    group = [row for row in rows if row["tier"] == start["tier"]]
    return group[(group.index(start) + direction) % len(group)]


def expectation(p, request):
    fields(request, "mode tier ratio quality target")
    mode, quality, target = request["mode"], request["quality"], request["target"]
    require(quality in QUALITY, "unknown quality")
    require(target in ("body", "session"), "choose body or session")
    item = select(p, mode, request["tier"], request["ratio"])
    require(quality != "RAW", "RAW-only is a lock control, not an aspect selection trace")
    value = item["code"]
    after = value
    if target == "session" and item["ratio"] in p["added"]:
        after = select(p, mode, item["tier"], p["native"][0])["code"]
    # Session persistence is checked from a host snapshot. Never shut down with extras enabled for testing.
    return {"menu_codes": [r["code"] for r in registry(p)[mode]],
            "highlight_code": value, "footer_size": item["size"], "confirmed_code": value,
            "return_play_key": value, "return_half_press": value,
            "return_settings": value, "return_finder": value,
            "next_detent": step(p, mode, value, 1)["code"],
            "jpeg_sof": item["size"], "raf_files": int(quality.endswith("+RAW")),
            "stored_code": after}


def trace(p, request, synthetic):
    expected = expectation(p, request)
    return {"source": "synthetic" if synthetic else "unrecorded", "request": request,
            "observed": expected if synthetic else dict.fromkeys(expected)}


def strict_equal(x, y):
    if type(x) is not type(y):
        return False
    if isinstance(x, list):
        return len(x) == len(y) and all(strict_equal(a, b) for a, b in zip(x, y))
    return x == y


def audit(p, observed):
    fields(observed, "source request observed")
    kind = observed["source"]
    require(kind in ("synthetic", "unrecorded", "host", "camera"), "unknown trace source")
    target = expectation(p, observed["request"])
    values = observed["observed"]
    require(type(values) is dict and values.keys() <= target.keys(), "unknown observation key")
    bad, missing = {}, []
    for key, want in target.items():
        if values.get(key) is None:
            missing.append(key)
        elif not strict_equal(values[key], want):
            bad[key] = {"expected": want}
    state = "mismatch" if bad else "incomplete" if missing or kind == "unrecorded" else "match"
    return {"source_as_declared": kind, "status": state, "missing": missing, "conflicts": bad,
            "scope": "reported checkpoints only"}


def main(args=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", help="local JSON, model-specific rules")
    sub = ap.add_subparsers(dest="action", required=True)
    for action in ("profile", "demo", "rows"):
        sub.add_parser(action)
    tr = sub.add_parser("template")
    tr.add_argument("mode")
    tr.add_argument("tier")
    tr.add_argument("ratio")
    tr.add_argument("quality", choices=QUALITY)
    tr.add_argument("target", choices=["body", "session"])
    sub.add_parser("check").add_argument("trace")
    ns = ap.parse_args(args)
    try:
        p = read_json(ns.profile) if ns.profile else profile()
        menus = registry(p)
        rc = 0
        if ns.action == "profile":
            out = p
        elif ns.action == "rows":
            out = menus
        elif ns.action == "template":
            req = dict(mode=ns.mode, tier=ns.tier, ratio=ns.ratio, quality=ns.quality, target=ns.target)
            out = trace(p, req, False)
        elif ns.action == "check":
            out = audit(p, read_json(ns.trace))
            rc = {"match": 0, "incomplete": 3, "mismatch": 4}[out["status"]]
        else:
            require(not ns.profile, "use rows or template for custom profiles")
            req = dict(mode="still", tier="M", ratio="65:24", quality="FINE+RAW", target="body")
            sample = trace(p, req, True)
            out = {"counts": {k: len(v) for k, v in menus.items()},
                   "choice": select(p, "still", "M", "65:24"), "expected": sample["observed"].copy(),
                   "positive": audit(p, sample)}
            sample["observed"]["return_half_press"] = select(p, "still", "M", "3:2")["code"]
            out["negative"] = audit(p, sample)
        print(json.dumps(out, indent=2))
        return rc
    except OSError:
        ap.error("input unavailable")
    except (ValueError, TypeError, RecursionError, KeyError, OverflowError) as exc:
        ap.error(str(exc) if type(exc) is ValueError else "invalid input structure")


if __name__ == "__main__":
    raise SystemExit(main())
