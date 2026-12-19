# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""Teaching model of a roll record. Toy tag, synthetic slots, no device input or output."""
import argparse
from dataclasses import asdict, dataclass
from itertools import product
import json
import struct

from lab import require


# Fictional example layout. Never transplant this tag to a camera.
TAG = int.from_bytes(b"\x00LAB", "little")
MASK = 2**32 - 1


@dataclass(frozen=True)
class State:
    mode: str = "NORMAL"
    count: int = 0
    locked: bool = False

    def __post_init__(self):
        require(self.mode in ("NORMAL", "FILM"), "unknown mode")
        require(type(self.count) is int and 0 <= self.count < 36, "stored count must be 0..35")
        require(type(self.locked) is bool and (not self.locked or self.count != 0),
                "a lock requires at least one completed exposure")

    @property
    def payload(self):
        return (int(self.mode == "FILM") << 7) | (int(self.locked) << 6) | self.count


def blank(fill):
    require(type(fill) is int and fill in (0, 255), "expected uniform padding")
    return bytes([fill]) * 32


def decode(area):
    require(type(area) is bytes and len(area) == 32, "unexpected area length")
    empty = blank(area[-1])
    require(area[8:] == empty[8:], "reservation already in use")
    if area == empty:
        return State()
    word, inverse = struct.unpack("<II", area[:8])
    require(word & ~255 == TAG and inverse == (word ^ MASK), "unknown or incomplete record")
    return State("FILM" if word & 128 else "NORMAL", word & 63, bool(word & 64))


def encode(area, state):
    decode(area)  # Validate ownership even for a reset to NORMAL.
    require(type(state) is State, "invalid state")
    if not state.payload:
        return blank(area[-1])
    word = TAG | state.payload
    return struct.pack("<II", word, word ^ MASK) + area[8:]


def load_or_hold(area):
    """Fallback for this load only. An unknown slot must never be normalised in place."""
    try:
        return decode(area), True
    except ValueError:
        return State(), False


def save_if_allowed(area, state, allowed):
    if allowed is not True:
        return area
    return encode(area, state)


def publish(previous, candidate, external_commit):
    # In a real port, let the platform select and validate the complete settings record.
    # Here the caller models its independent decision with a boolean.
    decode(previous)
    require(type(external_commit) is bool, "use a boolean publication status")
    try:
        decoded = decode(candidate)
    except ValueError:
        return decode(previous)
    return decoded if external_commit else decode(previous)


def experiment(old, new, fill=0):
    active = encode(blank(fill), old)
    incoming = encode(active, new)
    require(decode(incoming) == new and active[8:] == incoming[8:], "round trip")
    table = []
    for count in range(9):
        staged = incoming[:count] + active[count:]
        partial, well_formed = load_or_hold(staged)
        # The data may appear valid before publication. Never infer external commit from it.
        chosen = publish(active, staged, False)
        require(chosen == old, "uncommitted state became visible")
        table.append(dict(prefix_bytes=count, decodable=well_formed,
                          matches_new=well_formed and partial == new, kept_previous=chosen == old))
    return dict(before=asdict(old), requested=asdict(new), append_needed=incoming != active,
                during_write=table, after_external_commit=asdict(publish(active, incoming, True)))


def power_cycle(previous, events, committed):
    """Build a new controller each time. Bridge only the three documented roll fields."""
    from roll import replay
    state = decode(previous)
    end = replay({"start": asdict(state), "events": events})
    require(end["phase"] == "OFF" and end["pending"] is None,
            "normal power-off required after all pending work")
    ready = encode(previous, State(end["mode"], end["count"], end["locked"]))
    visible = publish(previous, ready, committed)
    return (ready if committed else previous), {
        "before": asdict(state), "requested": asdict(decode(ready)), "committed": committed,
        "on_next_load": asdict(visible)}


def cycle(fill=0):
    enter = [["on"], ["ready"], ["key", "down"], ["wait", 3000]]
    enter += [["reply", stage, "ok"] for stage in ("DRIVE", "OVF", "SYNC", "VERIFY")]
    double = [["shot", ["J1", "R1"]], ["file", 1, "J1", "ok"],
              ["file", 1, "R1", "ok"], ["end", 1, "ok"]]
    held = [["shot", ["J1"]], ["check", {"result": "locked", "hint": True, "count": 35}]]
    unlock = [["dial", "+3"], ["dial", "C"], ["check", {"result": "advanced"}]]
    plans = [
        ("pair", enter + double + [["check", {"count": 35, "locked": True}]], True),
        ("switch", [["on"], ["key", "back"], ["reply", "RESTORE", "ok"],
                    ["check", {"mode": "NORMAL", "locked": True, "count": 35}]], True),
        ("discard", enter + held + unlock, False),
        ("retry", enter + held + unlock, True),
        ("finish", enter + double + [["check", {"panel": "36/36", "count": 0, "locked": False}],
                                    ["idle"], ["reply", "RESTORE", "ok"]], True),
        ("restart", [["on"], ["ready"], ["wait", 3000],
                     ["check", {"phase": "NORMAL", "panel": None, "count": 0}]], True)
    ]
    record = encode(blank(fill), State("FILM", 34))
    rows = []
    for label, events, committed in plans:
        record, result = power_cycle(record, events + [["off"]], committed)
        rows.append({"case": label, **result})
    require(record == blank(fill), "roll not cleared")
    return {"cycles": rows, "scope": "fresh in-memory controllers, outer publication supplied by test"}


def sweep():
    records = bit_errors = 0
    for fill, mode, count, locked in product((0, 255), ("NORMAL", "FILM"), range(36), (False, True)):
        if count == 0 and locked:
            continue
        state = State(mode, count, locked)
        original = blank(fill)
        area = encode(original, state)
        require(decode(area) == state and encode(area, State()) == original, "round trip")
        records += 1
        for bit in range(8 * len(area)):
            flipped = bytearray(area)
            flipped[bit // 8] ^= 1 << (bit % 8)
            corrupt = bytes(flipped)
            fallback, allowed = load_or_hold(corrupt)
            require(not allowed and fallback == State(), "bad record accepted")
            require(save_if_allowed(corrupt, state, allowed) == corrupt, "overwrote foreign state")
            bit_errors += 1
    return {"model": "in-memory", "round_trips": records, "single_bit_faults_rejected": bit_errors,
            "scope": "synthetic records only, no hardware atomicity claim"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="action", required=True)
    sub.add_parser("demo")
    sub.add_parser("sweep")
    sub.add_parser("cycle")
    change = sub.add_parser("change")
    for name in ("before", "after"):
        change.add_argument(name, nargs=3, metavar="FIELD", help="MODE COUNT LOCK, use 0 or 1 for LOCK")
    change.add_argument("--fill", choices=(0,255), type=int, default=0)
    ns = ap.parse_args()
    try:
        def parse(values):
            mode, count, lock = values
            require(lock in ("0", "1"), "LOCK must be 0 or 1")
            return State(mode, int(count), lock == "1")
        if ns.action == "demo":
            result = experiment(State("FILM", 35, False), State())
        elif ns.action == "cycle":
            result = cycle()
        elif ns.action == "sweep":
            result = sweep()
        else:
            result = experiment(parse(ns.before), parse(ns.after), ns.fill)
        print(json.dumps(result, indent=2))
    except ValueError as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
