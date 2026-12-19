# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Read only local samples. No device access, firmware transformation or network."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import stat
import sys


def require(test, why):
    if not test:
        raise ValueError(why)


@contextmanager
def regular(path):
    name = os.fspath(path)
    path = Path(name)
    reserved = (os.path.isreserved(name) if hasattr(os.path, "isreserved")
                else os.name == "nt" and path.is_reserved())
    require(not name.replace("\\", "/").startswith("//") and ":" not in name[len(path.drive):]
            and not reserved, "use local files only")
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not getattr(info, "st_reparse_tag", 0),
            "expected a regular file, without a symlink")

    def opener(filename, flags):
        return os.open(filename, flags | getattr(os, "O_NOFOLLOW", 0)
                       | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as f:
        opened = os.fstat(f.fileno())
        require(stat.S_ISREG(opened.st_mode) and os.path.samestat(info, opened),
                "input changed before open")
        yield f
        after = os.fstat(f.fileno())
        require((after.st_mtime_ns, after.st_size) == (opened.st_mtime_ns, opened.st_size),
                "input changed during analysis")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def read_json(path):
    with regular(path) as stream:
        data = stream.read(1024 * 1024 + 1)
    require(len(data) <= 1024 * 1024, "JSON exceeds 1 MiB")
    # json.loads(bytes) understands UTF-8 BOM and UTF-16 console redirection.
    def invalid_number(_):
        raise ValueError("non-finite JSON constant")

    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid_number)


def positive(x):
    return type(x) is int and 0 < x <= 2**63 - 1


def offset(x):
    return type(x) is int and 0 <= x <= 2**63 - 1


def label(x):
    return isinstance(x, str) and re.fullmatch(r"[A-Za-z][a-zA-Z0-9_-]{0,47}", x) is not None


def labels(xs):
    return type(xs) is list and all(label(x) for x in xs) and len(xs) == len(set(xs))


def fields(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()), "expected fields " + keys)


def disjoint(spans, why):
    ordered = sorted(spans)
    for first, second in zip(ordered, ordered[1:]):
        require(first[1] <= second[0], why)


def compare(a, b, block):
    """Exact byte count, bounded detail. No file names, paths, offsets or content."""
    require(positive(block) and 16 <= block <= 1024 * 1024, "block must be 16..1048576 bytes")
    hx, hy = sha256(), sha256()
    n = m = changed = blocks = dirty = runs = 0
    was_dirty = False
    while True:
        x, y = a.read(block), b.read(block)
        if not x and not y:
            break
        hx.update(x)
        hy.update(y)
        n += len(x)
        m += len(y)
        blocks += 1
        if x != y:
            changed += abs(len(x) - len(y)) + sum(u != v for u, v in zip(x, y))
            dirty += 1
            runs += int(not was_dirty)
        was_dirty = x != y
    return {"left": {"bytes": n, "sha256": hx.hexdigest()},
            "right": {"bytes": m, "sha256": hy.hexdigest()},
            "different_bytes": changed, "block_bytes": block, "blocks": blocks,
            "different_blocks": dirty, "dirty_runs": runs,
            "same_length": n == m, "nonempty": bool(n and m)}


def region_hash(f, start, size):
    f.seek(start)
    result = sha256()
    while size:
        part = f.read(min(size, 256 * 1024))
        require(part, "mapped span exceeds its input")
        result.update(part)
        size -= len(part)
    return result.digest()


def reconcile(regions, sources):
    """Four coordinate spaces. Never emit a candidate image or treat a damaged read as truth."""
    require(len(sources) == 4 and type(regions) is list and regions, "expected four inputs and regions")
    seen, per_file, rows = set(), [[], [], [], []], []
    for region in regions:
        fields(region, "id kind offsets size")
        key, kind = region["id"], region["kind"]
        require(label(key) and key not in seen, "invalid or duplicate region id")
        seen.add(key)
        require(kind in ("code", "settings", "device", "unknown"), "unknown region kind")
        starts, size = region["offsets"], region["size"]
        require(positive(size) and type(starts) is list and len(starts) == 4,
                "expected positive size and four region offsets")
        for spans, start, f in zip(per_file, starts, sources):
            if start is not None:
                require(offset(start) and start + size <= f.seek(0, 2), "region outside its file")
                spans.append((start, start + size))
        if kind != "code":
            why = "excluded_" + kind
        elif None in starts:
            why = "unmapped"
        else:
            old, new, good, damaged = [region_hash(f, off, size) for f, off in zip(sources, starts)]
            if old != good:
                why = "baseline_mismatch"
            elif new != damaged:
                why = "observed_differs"
            else:
                why = "unchanged_consistent" if old == new else "new_consistent"
        rows.append({"region": key, "evidence": why})
    for spans in per_file:
        disjoint(spans, "overlapping region declarations")
    return {"observations": rows, "counts": dict(Counter(row["evidence"] for row in rows)),
            "complete_device_image": False}


def check_phases(plan):
    """Check simultaneous placement and all transitive dependencies for each entry path."""
    fields(plan, "spaces parts phases regions")
    spaces, parts, phases = plan["spaces"], plan["parts"], plan["phases"]
    require(type(spaces) is dict and spaces and all(label(k) and positive(v) for k, v in spaces.items()),
            "provide nonempty space capacities")
    require(type(parts) is dict and parts and all(label(k) for k in parts), "invalid parts")
    require(type(phases) is list and phases, "missing phases")
    for name, part in parts.items():
        fields(part, "space start bytes alignment needs")
        space, start = part["space"], part["start"]
        size, align = part["bytes"], part["alignment"]
        require(label(space) and space in spaces and offset(start) and positive(size)
                and start + size <= spaces[space], "invalid span for " + name)
        require(positive(align) and not (align & (align - 1)) and start % align == 0,
                "invalid alignment for " + name)
        require(labels(part["needs"]) and set(part["needs"]) <= parts.keys(), "unknown dependency in " + name)
    found, used, reports = set(), set(), []
    for phase in phases:
        fields(phase, "name loaded roots")
        key, loaded, roots = phase["name"], phase["loaded"], phase["roots"]
        require(label(key) and key not in found, "invalid or duplicate phase")
        found.add(key)
        for xs in [loaded, roots]:
            require(labels(xs) and xs and set(xs) <= parts.keys(), "missing or unknown parts in " + key)
        spans = {}
        for item in loaded:
            p = parts[item]
            spans.setdefault(p["space"], []).append((p["start"], p["start"] + p["bytes"]))
        for entries in spans.values():
            disjoint(entries, "simultaneous overlap in " + key)
        queue, visited = [(n, [n]) for n in roots], set()
        while queue:
            name, path = queue.pop()
            if name in visited:
                continue
            require(name in loaded, "unavailable in " + key + " via " + " -> ".join(path))
            visited.add(name)
            for dep in parts[name]["needs"]:
                queue.append((dep, path + [dep]))
        used.update(visited)
        reports.append({"phase": key, "reachable": sorted(visited)})
    return {"phases": reports, "not_exercised": sorted(set(parts) - used),
            "scope": "declared dependencies only"}


def example():
    # Synthetic space with a dormant overlay. Units, sample bytes and names are invented.
    def part(start, size, *edges):
        return dict(space="ram", start=start, bytes=size, alignment=4, needs=list(edges))
    return {
        "spaces": {"ram": 128},
        "parts": {"panel": part(0, 16, "counts"), "counts": part(16, 12, "resident"),
                  "resident": part(28, 12), "preview": part(40, 48, "panel"),
                  "review": part(40, 40, "panel")},
        "phases": [
            dict(name="off_insert", loaded=["panel", "counts", "resident"], roots=["panel"]),
            dict(name="shoot", loaded=["panel", "counts", "resident", "preview"], roots=["preview"]),
            dict(name="playback", loaded=["panel", "counts", "resident", "review"], roots=["review"])],
        "regions": [
            dict(id="same", kind="code", offsets=[0, 0, 4, 8], size=4),
            dict(id="update", kind="code", offsets=[4, 4, 8, 12], size=4),
            dict(id="uncertain", kind="code", offsets=[8, 8, 12, 16], size=4),
            dict(id="personal", kind="settings", offsets=[None, None, 16, 20], size=4)]}


def demo():
    samples = [b"BASEold1old2", b"BASEnew1new2", b"....BASEold1old2user", b"........BASEnew1oopsconf"]
    config = example()
    checks = check_phases(config)
    recon = reconcile(config["regions"], [io.BytesIO(x) for x in samples])
    bad = example()
    bad["phases"][0]["loaded"].remove("resident")
    try:
        check_phases(bad)
    except ValueError as exc:
        failure = str(exc)
    else:
        raise RuntimeError("negative control was accepted")
    return {"model": "synthetic", "reconcile": recon, "coverage": checks, "negative_control": failure}


def main(args=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    for action in ["example", "demo"]:
        commands.add_parser(action)
    pair = commands.add_parser("compare")
    pair.add_argument("left")
    pair.add_argument("right")
    pair.add_argument("--block", type=int, default=65536)
    commands.add_parser("phases").add_argument("plan")
    mapping = commands.add_parser("reconcile")
    mapping.add_argument("plan")
    for key in ("old_update", "new_update", "good_old_read", "damaged_new_read"):
        mapping.add_argument(key)
    ns = p.parse_args(args)
    try:
        if ns.action == "example":
            result = example()
        elif ns.action == "demo":
            result = demo()
        elif ns.action == "compare":
            with regular(ns.left) as a, regular(ns.right) as b:
                result = compare(a, b, ns.block)
        elif ns.action == "phases":
            result = check_phases(read_json(ns.plan))
        else:
            cfg = read_json(ns.plan)
            with ExitStack() as stack:
                files = [stack.enter_context(regular(x)) for x in
                         [ns.old_update, ns.new_update, ns.good_old_read, ns.damaged_new_read]]
                result = reconcile(cfg["regions"], files)
        print(json.dumps(result, indent=2, allow_nan=False))
    except OSError:
        p.error("local input unavailable")
    except (ValueError, OverflowError, KeyError, TypeError, RecursionError) as exc:
        p.error(str(exc) if type(exc) is ValueError else "invalid input structure")


if __name__ == "__main__":
    main()
