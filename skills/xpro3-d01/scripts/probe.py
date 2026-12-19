# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Search private local observations by behaviour, without copying the data into the report."""
import argparse
from contextlib import ExitStack
import json
import os
import re

from lab import positive, regular, require


def fields(states, streams, limit=24):
    """Bits constant within both states and different between A and B. Offsets are local."""
    require(isinstance(states, str) and 5 <= len(states) <= 32 and set(states) == {"A", "B"}
            and states.count("A") >= 2 and states.count("B") >= 2 and states[0] == states[-1]
            and len(streams) == len(states), "supply 5..32 snapshots, repeat both states and return to the first")
    require(positive(limit) and limit <= 256, "limit must be 1..256")
    sizes = {f.seek(0, 2) for f in streams}
    require(len(sizes) == 1 and next(iter(sizes)) > 0, "use nonempty aligned snapshots of equal length")
    for f in streams:
        f.seek(0)
    groups = [[i for i, v in enumerate(states) if v == code] for code in "AB"]
    offset, count, examples = 0, 0, []
    while offset < next(iter(sizes)):
        n = min(next(iter(sizes)) - offset, 65536)
        parts = [f.read(n) for f in streams]
        require(all(len(p) == n for p in parts), "short read")
        words = [int.from_bytes(p, "little") for p in parts]
        noisy = 0
        for group in groups:
            for idx in group[1:]:
                noisy |= words[group[0]] ^ words[idx]
        varying = words[groups[0][0]] ^ words[groups[1][0]]
        masks = (varying & ~noisy).to_bytes(n, "little")
        count += n - masks.count(0)
        if len(examples) < limit:
            for i, mask in enumerate(masks):
                if mask:
                    examples.append(dict(offset=offset+i, stable_change_mask=mask))
                    if len(examples) == limit:
                        break
        offset += n
    return {"candidate_bytes": count, "examples": examples, "truncated": count > len(examples),
            "scope": "correlation only, re-run with independent controls"}


def rows(f, pairs, stride, gap=0, bits=16, order="little", reverse=False, limit=24):
    """Infer repeated integer component pairs at a declared stride. The first field is the anchor."""
    require(bits in (16, 32) and order in ("little", "big"), "use 16 or 32 bit integers")
    unit = bits // 8
    require(positive(stride) and stride <= 65536 and type(gap) is int
            and 0 <= gap <= stride - 2*unit, "invalid stride or intra-row gap in bytes")
    require(3 <= len(pairs) <= 32 and len(set(pairs)) >= 3, "use at least three distinct ordered pairs")
    require(positive(limit) and limit <= 256, "limit must be 1..256")
    checks = []
    for i, pair in enumerate(pairs):
        require(len(pair) == 2 and all(positive(v) and v < 1 << bits for v in pair), "invalid dimensions")
        a, b = pair[::-1] if reverse else pair
        checks.append((stride * i, a.to_bytes(unit, order)))
        checks.append((stride * i + unit + gap, b.to_bytes(unit, order)))
    span = checks[-1][0] + unit
    require(span <= 1024 * 1024, "sample pattern exceeds 1 MiB")
    size = f.seek(0, 2)
    require(size > 0, "empty file")
    start, hits, examples = 0, 0, []
    while start + span <= size:
        # Adjacent chunks share span - 1 bytes. Every possible start belongs to one chunk only.
        n = min(1024 * 1024, size - span - start + 1)
        f.seek(start)
        data = f.read(n + span - 1)
        require(len(data) == n + span - 1, "short read")
        at = data.find(checks[0][1])
        while 0 <= at < n:
            if all(data[at+i:at+i+unit] == v for i, v in checks[1:]):
                hits += 1
                if len(examples) < limit:
                    examples.append(start + at)
            at = data.find(checks[0][1], at + 1)
        start += n
    return {"candidate_rows": hits, "first_field_offsets": examples, "truncated": hits > len(examples),
            "scope": "matching bytes only, no reader or write ownership inferred"}


def demo():
    from io import BytesIO
    # In AABBA alone, the counter's second bit exactly tracks B. A new order breaks the tie.
    states = "AABBABAABA"
    frames = [BytesIO(bytes([17, i | (32 if x == "B" else 0), 42, i]))
              for i, x in enumerate(states)]
    dims = [(800,600),(800,450),(600,600)]
    data = b"LAB!" + b"".join(a.to_bytes(2,"little") + b".." + b.to_bytes(2,"little") + b"++"
                               for a, b in dims)
    return {"synthetic": True, "first_series": fields(states[:5], frames[:5]),
            "fields": fields(states, frames),
            "dimensions": rows(BytesIO(data), dims, 8, 2),
            "wrong_order": rows(BytesIO(data), dims, 8, 2, order="big")}


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("demo")
    states = sub.add_parser("fields")
    states.add_argument("states")
    states.add_argument("inputs", nargs="+")
    pattern = sub.add_parser("rows")
    pattern.add_argument("file")
    pattern.add_argument("pairs", nargs="+")
    pattern.add_argument("--stride", type=int, required=True)
    pattern.add_argument("--gap", type=int, default=0)
    pattern.add_argument("--bits", choices=(16, 32), type=int, default=16)
    pattern.add_argument("--order", choices=("little", "big"), default="little")
    pattern.add_argument("--reverse", action="store_true")
    for item in [states, pattern]:
        item.add_argument("--limit", type=int, default=24)
    ns = parser.parse_args(args)
    try:
        if ns.action == "demo":
            result = demo()
        elif ns.action == "fields":
            require(len(ns.inputs) == len(ns.states) <= 32, "wrong number of inputs")
            with ExitStack() as stack:
                files = [stack.enter_context(regular(x)) for x in ns.inputs]
                identities = [os.fstat(f.fileno()) for f in files]
                require(not any(os.path.samestat(x, y) for i, x in enumerate(identities)
                                for y in identities[:i]), "use independent snapshots, not repeated files")
                result = fields(ns.states, files, ns.limit)
        else:
            require(all(re.fullmatch("[1-9][0-9]{0,9}x[1-9][0-9]{0,9}", p)
                        for p in ns.pairs), "expected pairs such as 800x600")
            pairs = [tuple(map(int, item.split("x"))) for item in ns.pairs]
            with regular(ns.file) as f:
                result = rows(f, pairs, ns.stride, ns.gap, ns.bits, ns.order, ns.reverse, ns.limit)
        print(json.dumps(result, indent=2))
    except (OSError, RuntimeError):
        parser.error("input unavailable")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
