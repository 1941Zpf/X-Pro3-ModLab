"""Bounded A32 debugger for explicit, hand-written instruction lists.

    >>> example = Debugger([0xE2800001, 0xE12FFF1E], args=[41])  # ADD, BX lr
    >>> example.run(2)["regs"][0]
    '0x0000002A'

The program starts at CODE_START. Supply a Bus to include virtual registers.
One successful instruction advances that bus by one tick.
"""
from collections import deque
from contextlib import contextmanager
from copy import copy, deepcopy
from dataclasses import dataclass
import struct

from emulator.arm_cpu import CPU, STOP, UnsupportedInstruction
from emulator.memory import CODE_START, STACK_TOP, ExplicitFault, MemoryMap
from .peripherals import Bus, DebugPort


def integer(value, hi=0xFFFFFFFF):
    if isinstance(value, str) and len(value) <= 16:
        value = int(value, 0)
    if type(value) is not int or not 0 <= value <= hi:
        raise ValueError("Expected a nonnegative integer within range")
    return value


def word(value):
    return f"0x{value:08X}"


class Ram(MemoryMap):
    """Copy-on-write RAM with observations committed per instruction."""

    def __init__(self, raw, regions):
        super().__init__(raw, regions)
        self.touched = deque(maxlen=24)
        self.watch = []
        self.hit = None
        self.counts = dict(read=0, write=0, execute=0)
        self.pc = None
        self._events = None

    @contextmanager
    def instruction(self):
        """Discard all stores and observations if any part of a step fails."""
        if self._events is not None:
            raise RuntimeError("Overlapping debugger steps")
        prior = self.pages.copy()
        self._events = []
        try:
            yield
        except BaseException:
            self.pages = prior
            raise
        else:
            events, self._events = self._events, None
            for event in events:
                self._event(*event)
        finally:
            self._events = None

    def _event(self, address, size, kind):
        if self._events is not None:
            self._events.append((address, size, kind))
            return
        self.counts[kind] += 1
        if kind == "execute":
            return
        event = dict(pc=word(self.pc) if self.pc is not None else None,
                     op=kind, address=word(address), bytes=size)
        self.touched.append(event)
        for start, n, op in self.watch:
            if op in (kind, "rw") and address < start + n and start < address + size:
                self.hit = event


@dataclass(frozen=True)
class _Checkpoint:
    cpu: CPU
    steps: int
    pages: dict
    counts: dict
    history: tuple
    touched: tuple
    state: str
    fault: dict | None
    hit: dict | None
    devices: object


def _copy_cpu(cpu):
    # Keep the same bus. Vector registers are immutable tuples.
    saved = copy(cpu)
    saved.r = cpu.r.copy()
    saved.trace = cpu.trace.copy()
    saved.packed_access = frozenset(cpu.packed_access)
    return saved


class Debugger:
    """Step an explicit A32 snippet or run to a breakpoint, watch or return."""

    def __init__(self, words, args=(), *, entry=CODE_START, sp=STACK_TOP, writes=(), devices=None):
        self.bus = Ram.from_words(words)
        if devices is not None and not isinstance(devices, Bus):
            raise ValueError("Expected a virtual register bus")
        self.devices = devices
        self.port = DebugPort(self.bus, devices) if devices is not None else self.bus
        self.cpu = CPU(self.port)
        self.cpu.trace_limit = 0
        self.entry, self.start_sp = integer(entry), integer(sp)
        if not isinstance(args, (tuple, list)) or len(args) > 4:
            raise ValueError("Pass up to four register arguments")
        if self.entry % 4 or self.start_sp % 8:
            raise ValueError("A32 requires aligned PC and an 8-byte call stack")
        self.bus.validate("execute", self.entry, 4)
        self.bus.validate("write", self.start_sp - 4, 4)
        self.cpu.r[:len(args)] = [integer(a) for a in args]
        self.cpu.r[13:] = [self.start_sp, STOP, self.entry]
        if not isinstance(writes, (tuple, list)) or len(writes) > 32:
            raise ValueError("Expected up to 32 RAM initializers")
        for row in writes:
            if (not isinstance(row, dict) or set(row) != {"address", "hex"}
                    or not isinstance(row["hex"], str) or len(row["hex"]) > 1024):
                raise ValueError("RAM initializers need address and hex")
            self.bus.write(integer(row["address"]), bytes.fromhex(row["hex"]))
        self.bus.touched.clear()
        self.bus.counts["write"] = 0
        self.steps = 0
        self.history = deque(maxlen=60)
        self.breakpoints = set()
        self.state = "paused"
        self.fault = None
        self.checkpoints = {}

    def set_points(self, breaks=(), watch=()):
        """Replace breakpoints and watch ranges together after validation."""
        if (not isinstance(breaks, (tuple, list)) or not isinstance(watch, (tuple, list))
                or len(breaks) + len(watch) > 64):
            raise ValueError("At most 64 breakpoints and ranges")
        points = set(integer(v) for v in breaks)
        if any(v % 4 for v in points):
            raise ValueError("A32 breakpoints must be word aligned")
        ranges = []
        for w in watch:
            if (not isinstance(w, dict) or set(w) != {"address", "bytes", "op"}
                    or w["op"] not in ("read", "write", "rw")):
                raise ValueError("Watchpoint requires address, bytes and read/write/rw")
            start, n = integer(w["address"]), integer(w["bytes"], 1 << 20)
            if not n or start + n > 1 << 32:
                raise ValueError("Invalid watch range")
            ranges.append((start, n, w["op"]))
        self.breakpoints = points
        self.bus.watch = ranges

    def checkpoint(self, key):
        """Save one of four states. Breakpoint configuration stays live."""
        key = integer(key, 3)
        self.checkpoints[key] = _Checkpoint(
            _copy_cpu(self.cpu), self.steps, self.bus.pages.copy(), self.bus.counts.copy(),
            tuple(self.history), tuple(self.bus.touched), self.state, self.fault, self.bus.hit,
            self.devices.snapshot() if self.devices is not None else None,
        )

    def restore(self, key):
        key = integer(key, 3)
        if key not in self.checkpoints:
            raise ValueError("No saved state in this slot")
        saved = self.checkpoints[key]
        if self.devices is not None:
            self.devices.restore(saved.devices)
        self.cpu = _copy_cpu(saved.cpu)
        self.steps = saved.steps
        self.bus.pages = saved.pages.copy()
        self.bus.counts = saved.counts.copy()
        self.history = deque(saved.history, maxlen=60)
        self.bus.touched = deque(saved.touched, maxlen=24)
        self.state, self.fault, self.bus.hit = saved.state, saved.fault, saved.hit
        self.bus.pc = None

    def run(self, budget=1):
        """Run up to budget instructions. A call without arguments steps once."""
        budget = integer(budget, 1_000_000)
        if budget < 1:
            raise ValueError("Use a positive instruction budget")
        if self.state in ("fault", "returned"):
            return self.snapshot()
        skip = self.state == "breakpoint"
        self.state = "paused"
        self.bus.hit = None
        for index in range(budget):
            c = self.cpu
            pc = c.r[15]
            if pc in self.breakpoints and not (index == 0 and skip):
                self.state = "breakpoint"
                break
            self.bus.pc = pc
            prior = _copy_cpu(c)
            try:
                with self.port.instruction():
                    c.step()
            except BaseException as exc:
                self.cpu = prior
                if not isinstance(exc, (ExplicitFault, UnsupportedInstruction, ValueError,
                                        IndexError, struct.error, ArithmeticError, RuntimeError)):
                    raise
                self.fault = dict(pc=word(pc), type=type(exc).__name__, detail=str(exc)[:256])
                if isinstance(exc, ExplicitFault):
                    self.fault.update(address=word(exc.address), bytes=exc.size, action=exc.kind)
                self.state = "fault"
                break
            finally:
                self.bus.pc = None
            self.steps += 1
            self.history.append({
                "pc": word(pc), "word": word(struct.unpack_from("<I", self.bus.raw, pc)[0]),
                "registers": {f"r{i}": word(v) for i, v in enumerate(c.r[:15]) if v != prior.r[i]},
            })
            if c.r[15] == STOP:
                self.state = "returned"
                break
            if self.bus.hit:
                self.state = "watchpoint"
                break
        return self.snapshot()

    def snapshot(self):
        """Return a detached, serializable view of the current state."""
        c = self.cpu
        devices = None
        if self.devices is not None:
            devices = dict(ticks=self.devices.now, interrupts=list(self.devices.ready_irqs))
        return dict(
            devices=devices, entry=word(self.entry), instructions=self.steps,
            state=self.state, pc=word(c.r[15]), regs=[word(r) for r in c.r],
            flags=dict(zip("NZCVQ", map(int, (c.n, c.z, c.c, c.v, c.q)))),
            stack_balanced=c.r[13] == self.start_sp if self.state == "returned" else None,
            access=self.bus.counts.copy(), watch_hit=deepcopy(self.bus.hit),
            trace=deepcopy(list(self.history)), touches=deepcopy(list(self.bus.touched)),
            fault=deepcopy(self.fault), slots=sorted(self.checkpoints),
            breaks=[word(n) for n in sorted(self.breakpoints)],
        )

    def inspect(self, address, size=32):
        """Inspect readable bytes without triggering watches or register hooks."""
        p, n = integer(address), integer(size, 256)
        if n < 1:
            raise ValueError("Nonempty read required")
        data = self.port.peek(p, n)
        return {"address": word(p), "hex": data.hex(" "),
                "ascii": "".join(chr(v) if 32 <= v < 127 else "." for v in data)}
