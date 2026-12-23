"""Optional virtual registers for the in-memory A32 interpreter.

No registers are present by default. Hooks receive a temporary dictionary
of register values. Changes become visible only after validation succeeds.
"""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Callable, NamedTuple

from emulator.memory import ExplicitFault

__all__ = ["Bus", "Device", "Register", "ReadyTimer", "DebugPort"]

_SPACE = 1 << 32
_CLOCK = 1 << 64
_Hook = Callable[[dict[int, int], int], None]


def _uint(value, limit):
    return type(value) is int and 0 <= value < limit


@dataclass(frozen=True, slots=True)
class Register:
    offset: int
    size: int = 4
    access: str = "rw"
    reset: int = 0
    mask: int | None = None

    def __post_init__(self):
        if (not _uint(self.offset, _SPACE) or type(self.size) is not int
                or self.size not in (1, 2, 4) or self.offset % self.size
                or self.access not in ("r", "w", "rw")):
            raise ValueError("Invalid register offset, width or access")
        limit = 1 << (8 * self.size)
        if not _uint(self.reset, limit) or (self.mask is not None and not _uint(self.mask, limit)):
            raise ValueError("Register reset or mask exceeds its width")


@dataclass(frozen=True, slots=True)
class Device:
    """Hooks receive (registers_by_offset, offset) or (registers_by_offset, delta).

    Reads latch their result before on_read. Writes apply the mask before
    on_write. ready is an optional (status_offset, asserted_bits) pair.
    """
    registers: tuple[Register, ...]
    on_read: _Hook | None = None
    on_write: _Hook | None = None
    on_tick: _Hook | None = None
    ready: tuple[int, int] | None = None


class _Access(NamedTuple):
    op: str
    address: int
    bytes: int
    value: int
    tick: int


@dataclass(frozen=True, slots=True)
class _Snapshot:
    layout: object
    now: int
    values: tuple[tuple[int, ...], ...]
    touched: tuple[_Access, ...] = ()
    hit: _Access | None = None


class Bus:
    """Sparse exact-width registers and level-triggered virtual interrupts."""

    def __init__(self, *, trace_limit=24):
        if not _uint(trace_limit, 65):
            raise ValueError("Trace limit must be 0..64")
        self._limit = trace_limit
        self._ports = ()
        self._index = {}
        self._lines = ()
        self._watch = ()
        self._state = _Snapshot(object(), 0, ())
        self._depth = 0
        self._in_hook = False

    def _guard(self, config=False):
        if self._in_hook:
            raise ValueError("Device hooks cannot re-enter the bus")
        if config and self._depth:
            raise ValueError("Cannot reconfigure the bus during a transaction")

    def attach(self, base, device, *, irq=None):
        """Map one device instance. A descriptor can be reused at another base."""
        self._guard(config=True)
        if (not _uint(base, _SPACE) or any(b == base for b, _, _ in self._ports)
                or not isinstance(device, Device) or type(device.registers) is not tuple
                or not device.registers or len(self._ports) >= 32
                or len(self._index) + len(device.registers) > 256):
            raise ValueError("Invalid device, duplicate base or bus budget exceeded")
        if any(h is not None and not callable(h) for h in (device.on_read, device.on_write, device.on_tick)):
            raise ValueError("Expected callable device hooks")
        if irq is not None and (not _uint(irq, 1024) or device.ready is None
                                or any(line == irq for line, _, _, _ in self._lines)):
            raise ValueError("Invalid or duplicate virtual interrupt")
        if not all(isinstance(reg, Register) for reg in device.registers):
            raise ValueError("Expected Register descriptors")
        initial = tuple(reg.reset for reg in device.registers)
        self._configure(self._ports + ((base, device, irq),), self._state.values + (initial,))

    def detach(self, base):
        self._guard(config=True)
        for i, (address, _, _) in enumerate(self._ports):
            if _uint(base, _SPACE) and address == base:
                values = self._state.values
                self._configure(self._ports[:i] + self._ports[i+1:], values[:i] + values[i+1:])
                return
        raise ValueError("Unknown device base")

    def _configure(self, ports, values):
        index, occupied, lines = {}, set(), []
        for slot, (base, device, irq) in enumerate(ports):
            for i, reg in enumerate(device.registers):
                addr = base + reg.offset
                span = range(addr, addr + reg.size)
                if addr % reg.size or span.stop > _SPACE or not occupied.isdisjoint(span):
                    raise ValueError("Unaligned, overlapping or out-of-range register")
                occupied.update(span)
                index[addr] = slot, i
            if device.ready is not None:
                pair = device.ready
                if type(pair) is not tuple or len(pair) != 2 or not _uint(pair[0], _SPACE):
                    raise ValueError("Expected a ready register and bit mask")
                j = next((j for j, reg in enumerate(device.registers) if reg.offset == pair[0]), None)
                if j is None or not _uint(pair[1], 1 << (8 * device.registers[j].size)) or not pair[1]:
                    raise ValueError("Invalid ready register or mask")
                if irq is not None:
                    lines.append((irq, slot, j, pair[1]))
        self._state = _Snapshot(object(), self.now, values)
        self._ports, self._index, self._lines = ports, index, tuple(sorted(lines))

    @property
    def now(self):
        return self._state.now

    @property
    def ready_irqs(self):
        values = self._state.values
        return tuple(line for line, slot, i, mask in self._lines if values[slot][i] & mask)

    def handles(self, addr, size):
        if not _uint(addr, _SPACE) or type(size) is not int or addr not in self._index:
            return False
        slot, i = self._index[addr]
        return size == self._ports[slot][1].registers[i].size

    def validate(self, kind, addr, size):
        """Probe permissions without an access, side effect or observation."""
        if type(addr) is not int or type(size) is not int or kind not in ("read", "write", "execute"):
            raise ValueError("Invalid peripheral access")
        if not self.handles(addr, size):
            raise ExplicitFault(kind, addr, size, "unknown register or wrong width")
        slot, i = self._index[addr]
        reg = self._ports[slot][1].registers[i]
        if kind == "execute" or kind[0] not in reg.access:
            raise ExplicitFault(kind, addr, size, "register permission")
        return slot, i, reg

    def peek(self, addr, size):
        slot, i, _ = self.validate("read", addr, size)
        return self._state.values[slot][i]

    def _run(self, device, values, hook, arg):
        regs = {reg.offset: v for reg, v in zip(device.registers, values)}
        self._in_hook = True
        try:
            hook(regs, arg)
            if (len(regs) != len(values) or any(type(k) is not int for k in regs)
                    or any(not _uint(regs.get(r.offset), 1 << (8 * r.size)) for r in device.registers)):
                raise ValueError("Device changed the register layout or exceeded a register width")
            proposed = tuple(regs[r.offset] for r in device.registers)
            return values if proposed == values else proposed
        finally:
            self._in_hook = False

    def read(self, addr, size) -> int:
        return self._access("read", addr, size, None)

    def write(self, addr, size, value):
        self._access("write", addr, size, value)

    def _access(self, op, addr, size, value):
        self._guard()
        slot, i, reg = self.validate(op, addr, size)
        state = self._state
        device = self._ports[slot][1]
        bank = state.values[slot]
        if op == "read":
            value, hook = bank[i], device.on_read
        else:
            mask = reg.mask if reg.mask is not None else (1 << (8 * size)) - 1
            if not _uint(value, 1 << (8 * size)) or value & ~mask:
                raise ExplicitFault(op, addr, size, "value exceeds register width or write mask")
            bank = bank[:i] + ((bank[i] & ~mask) | value,) + bank[i+1:]
            hook = device.on_write
        if hook is not None:
            try:
                bank = self._run(device, bank, hook, reg.offset)
            except ValueError as exc:
                raise ExplicitFault(op, addr, size, str(exc)) from exc
        values = state.values
        if bank != values[slot]:
            values = values[:slot] + (bank,) + values[slot+1:]
        if self._limit or self._watch:
            event = _Access(op, addr, size, value, state.now)
            touched = (state.touched + (event,))[-self._limit:] if self._limit else ()
            match = any(kind in (op, "rw") and addr < start + n and start < addr + size
                        for start, n, kind in self._watch)
            self._state = _Snapshot(state.layout, state.now, values, touched, event if match else state.hit)
        elif values is not state.values:
            self._state = replace(state, values=values)
        return value

    def tick(self, delta):
        """Advance all timers once, independent of delta magnitude. Return asserted IRQs."""
        self._guard()
        if not _uint(delta, _CLOCK - self.now):
            raise ValueError("Tick must fit the unsigned 64-bit virtual clock")
        if delta:
            banks = list(self._state.values)
            for slot, (_, device, _) in enumerate(self._ports):
                if device.on_tick is not None:
                    banks[slot] = self._run(device, banks[slot], device.on_tick, delta)
            self._state = replace(self._state, now=self.now + delta, values=tuple(banks))
        return self.ready_irqs

    def set_watch(self, ranges=()):
        """Use Debugger's internal (address, byte_count, read/write/rw) triples."""
        self._guard(config=True)
        if not isinstance(ranges, (list, tuple)) or len(ranges) > 64:
            raise ValueError("Expected up to 64 watch ranges")
        watch = []
        for row in ranges:
            if not isinstance(row, (tuple, list)) or len(row) != 3:
                raise ValueError("Expected (address, size, operation)")
            addr, size, kind = row
            if (not _uint(addr, _SPACE) or type(size) is not int or not 0 < size <= _SPACE - addr
                    or kind not in ("read", "write", "rw")):
                raise ValueError("Invalid watch range")
            watch.append((addr, size, kind))
        self._watch = tuple(watch)
        self.clear_hit()

    @property
    def touched(self):
        return self._state.touched

    @property
    def hit(self):
        return self._state.hit

    def clear_hit(self):
        self._guard()
        self._state = replace(self._state, hit=None)

    def snapshot(self):
        """Opaque immutable checkpoint. Unchanged banks and trace entries are shared."""
        return self._state

    def restore(self, snapshot):
        self._guard()
        if type(snapshot) is not _Snapshot or snapshot.layout is not self._state.layout:
            raise ValueError("Expected a checkpoint from this unchanged bus layout")
        if (not _uint(snapshot.now, _CLOCK) or type(snapshot.values) is not tuple
                or len(snapshot.values) != len(self._ports) or type(snapshot.touched) is not tuple
                or len(snapshot.touched) > self._limit
                or any(type(item) is not _Access for item in snapshot.touched)
                or (snapshot.hit is not None and type(snapshot.hit) is not _Access)):
            raise ValueError("Invalid bus checkpoint")
        for (_, device, _), bank in zip(self._ports, snapshot.values):
            if (type(bank) is not tuple or len(bank) != len(device.registers)
                    or any(not _uint(v, 1 << (8 * r.size)) for r, v in zip(device.registers, bank))):
                raise ValueError("Invalid register checkpoint")
        self._state = snapshot

    @contextmanager
    def atomic(self):
        """Roll back a group of bus operations if an exception leaves the block."""
        self._guard()
        prior = self._state
        self._depth += 1
        try:
            yield self
        except BaseException:
            self._state = prior
            raise
        finally:
            self._depth -= 1


class ReadyTimer(Device):
    """One-shot example. Start, wait for READY, then acknowledge explicitly."""
    __slots__ = ()
    DELAY, COMMAND, STATUS, LEFT = 0, 4, 5, 6
    START, ACK = 1, 2
    BUSY, READY = 1, 2

    def __init__(self, delay=3):
        if not _uint(delay, 65536) or not delay:
            raise ValueError("Delay must be 1..65535 ticks")
        super().__init__((Register(self.DELAY, reset=delay, mask=0xFFFF),
                          Register(self.COMMAND, 1, "w", mask=3),
                          Register(self.STATUS, 1, "r"), Register(self.LEFT, 2, "r")),
                         on_write=self._write, on_tick=self._tick, ready=(self.STATUS, self.READY))

    @classmethod
    def _write(cls, r, offset):
        status = r[cls.STATUS]
        if offset == cls.DELAY:
            if status or not r[cls.DELAY]:
                raise ValueError("Set a nonzero delay while idle")
        elif r[cls.COMMAND] == cls.START and not status:
            r[cls.STATUS], r[cls.LEFT] = cls.BUSY, r[cls.DELAY]
        elif r[cls.COMMAND] == cls.ACK and status == cls.READY:
            r[cls.STATUS] = 0
        else:
            raise ValueError("Invalid timer command or state")

    @classmethod
    def _tick(cls, r, delta):
        if r[cls.STATUS] == cls.BUSY:
            r[cls.LEFT] = max(0, r[cls.LEFT] - delta)
            if not r[cls.LEFT]:
                r[cls.STATUS] = cls.READY


class DebugPort:
    """Route guest accesses to RAM or explicitly attached virtual registers."""

    def __init__(self, ram, bus):
        if any(address < len(ram.raw) for address in bus._index):
            raise ValueError("Virtual registers must be above the RAM buffer")
        self.ram, self.bus = ram, bus

    def read(self, addr, size=4, *, kind="read"):
        if addr < len(self.ram.raw):
            return self.ram.read(addr, size, kind=kind)
        if kind != "read":
            # Probes are side-effect free. Register execution always faults.
            self.bus.validate(kind, addr, size)
            return bytes(size)
        value = self.bus.read(addr, size)
        self.ram._event(addr, size, kind)
        return value.to_bytes(size, "little")

    def read_u32(self, addr):
        return int.from_bytes(self.read(addr, 4), "little")

    def write(self, addr, data, *, kind="write"):
        if kind != "write" or not isinstance(data, (bytes, bytearray)):
            raise ValueError("Expected a byte write")
        if addr < len(self.ram.raw):
            return self.ram.write(addr, data, kind=kind)
        size = len(data)
        self.bus.write(addr, size, int.from_bytes(data, "little"))
        self.ram._event(addr, size, kind)

    def peek(self, addr, size):
        if addr < len(self.ram.raw):
            return self.ram.peek(addr, size)
        return self.bus.peek(addr, size).to_bytes(size, "little")

    @contextmanager
    def instruction(self, delta=1):
        """Commit memory, virtual registers and time together after one step."""
        with self.bus.atomic(), self.ram.instruction():
            yield
            self.bus.tick(delta)
