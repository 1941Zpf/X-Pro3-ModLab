# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Read-only check of two local files against a separately reviewed, fixed-length change plan."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import re

from lab import fields, label, offset, positive, read_json, regular, require


def digest(value):
    return sha256(value).hexdigest()


def example():
    return {"length": 20, "baseline": digest(b"BASEaaaaSITEbbbbKEEP"),
            "areas": [{"id": "left", "offset": 4, "length": 4, "result": digest(b"aaax")},
                      {"id": "right", "offset": 12, "length": 4, "result": digest(b"ccbb")}]}


def is_digest(text):
    return isinstance(text, str) and re.fullmatch(r"[0-9a-f]{64}", text)


def validate(plan):
    fields(plan, "length baseline areas")
    require(positive(plan["length"]) and is_digest(plan["baseline"]), "invalid baseline or length")
    areas = plan["areas"]
    require(type(areas) is list and 0 < len(areas) <= 4096, "expected 1..4096 changed areas")
    names = set()
    for area in areas:
        fields(area, "id offset length result")
        key, start, size = area["id"], area["offset"], area["length"]
        require(label(key) and key not in names and offset(start) and positive(size)
                and start + size <= plan["length"] and is_digest(area["result"]), "invalid changed area")
        names.add(key)
    ordered = sorted(areas, key=lambda a: a["offset"])
    for left, right in zip(ordered, ordered[1:]):
        require(left["offset"] + left["length"] <= right["offset"], "overlapping areas")
    return ordered


def verify(plan, old, new):
    areas = validate(plan)
    for f in old, new:
        require(f.seek(0, 2) == plan["length"], "unexpected length, use files at the same layer")
        f.seek(0)
    whole = sha256()

    def compare_span(amount):
        h = sha256()
        changes = 0
        while amount:
            n = min(65536, amount)
            a, b = old.read(n), new.read(n)
            require(len(a) == len(b) == n, "unexpected short read")
            whole.update(a)
            h.update(b)
            if a != b:
                changes += sum(x != y for x, y in zip(a, b))
            amount -= n
        return changes, h.hexdigest()

    reports, at, extra = [], 0, 0
    for area in areas:
        extra += compare_span(area["offset"] - at)[0]
        n, observed = compare_span(area["length"])
        at = area["offset"] + area["length"]
        reports.append({"id": area["id"], "changed_bytes": n, "expected_result": observed == area["result"]})
    extra += compare_span(plan["length"] - at)[0]
    require(not old.read(1) and not new.read(1), "unexpected trailing content")
    require(whole.hexdigest() == plan["baseline"], "wrong baseline")
    ok = extra == 0 and all(r["changed_bytes"] and r["expected_result"] for r in reports)
    return {"status": "match" if ok else "mismatch", "outside_changed_bytes": extra, "areas": reports,
            "scope": "same-length local files, no execution or device validation"}


def demo():
    base = b"BASEaaaaSITEbbbbKEEP"
    changed = b"BASEaaaxSITEccbbKEEP"
    cases = {"planned": changed, "unexpected_tail": changed[:-1] + b"Q",
             "wrong_inside": changed[:6] + b"x" + changed[7:], "missing": base}
    return {k: verify(example(), BytesIO(base), BytesIO(v)) for k, v in cases.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("demo")
    sub.add_parser("example")
    check = sub.add_parser("check")
    check.add_argument("plan")
    check.add_argument("old")
    check.add_argument("new")
    ns = parser.parse_args(argv)
    try:
        if ns.action == "check":
            plan = read_json(ns.plan)
            with regular(ns.old) as old, regular(ns.new) as new:
                result = verify(plan, old, new)
        else:
            result = demo() if ns.action == "demo" else example()
        print(json.dumps(result, indent=2))
        return 4 if result.get("status") == "mismatch" else 0
    except OSError:
        parser.error("local input unavailable")
    except (ValueError, TypeError, RecursionError, OverflowError, KeyError) as exc:
        parser.error(str(exc) if type(exc) is ValueError else "invalid input structure")


if __name__ == "__main__":
    raise SystemExit(main())
