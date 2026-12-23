"""Little-endian memory with explicit regions and immutable page snapshots.

MemoryMap.from_words builds a 2 KiB example. Only supplied words are
executable. The upper 1 KiB is zero-initialized workspace and stack.
"""
from dataclasses import dataclass
import struct


CODE_START = 0x100
RAM_START = 0x400
STACK_TOP = 0x800
PAGE = 256
MAX_WORDS = (RAM_START - CODE_START) // 4


class ExplicitFault(Exception):
    """A memory access that the model refuses to satisfy."""

    def __init__(self, kind, address, size, reason="unmapped"):
        self.kind = kind
        self.address = address
        self.size = size
        self.reason = reason
        super().__init__(f"{kind} at 0x{address:08X}+{size}: {reason}")


@dataclass(frozen=True)
class Region:
    name: str
    start: int
    size: int
    perms: str

    @property
    def end(self):
        return self.start + self.size


class MemoryMap:
    """A private byte store with non-overlapping read/write/execute regions."""

    def __init__(self, raw, regions):
        if not isinstance(raw, (bytes, bytearray)) or not 0 < len(raw) <= 1 << 32:
            raise ValueError("Expected a nonempty byte buffer")
        regions = tuple(regions)
        for r in regions:
            if (not isinstance(r, Region) or not isinstance(r.name, str) or not r.name
                    or type(r.start) is not int or type(r.size) is not int
                    or not 0 <= r.start < r.end <= len(raw)
                    or not isinstance(r.perms, str) or not r.perms or set(r.perms) - set("rwx")):
                raise ValueError("Invalid region, bounds or permissions")
        self.regions = tuple(sorted(regions, key=lambda r: r.start))
        if any(left.end > right.start for left, right in zip(self.regions, self.regions[1:])):
            raise ValueError("Regions must not overlap")
        self.raw = bytes(raw)
        # Each write replaces whole immutable pages. Checkpoints need only
        # shallow copies of this mapping, even on a cross-page write.
        self.pages = {}

    @classmethod
    def from_words(cls, words):
        """Map an explicit list or tuple of A32 words at CODE_START."""
        if not isinstance(words, (list, tuple)) or not 1 <= len(words) <= MAX_WORDS:
            raise ValueError(f"Expected a list or tuple of 1..{MAX_WORDS} instructions")
        if any(type(w) is not int or not 0 <= w < 1 << 32 for w in words):
            raise ValueError("Instructions must be unsigned 32-bit integers")
        raw = bytearray(STACK_TOP)
        struct.pack_into(f"<{len(words)}I", raw, CODE_START, *words)
        return cls(raw, (
            Region("code", CODE_START, len(words) * 4, "rx"),
            Region("data", RAM_START, STACK_TOP - RAM_START, "rw"),
        ))

    def region_for(self, address):
        return next((r for r in self.regions if r.start <= address < r.end), None)

    def validate(self, kind, address, size, *, aligned=True):
        if (kind not in ("read", "write", "execute") or type(address) is not int
                or type(size) is not int):
            raise ValueError("Invalid memory access")
        if size < 1 or address < 0 or address + size > len(self.raw):
            raise ExplicitFault(kind, address, size, "outside memory")
        if aligned and size == 4 and address % 4:
            raise ExplicitFault(kind, address, size, "unaligned-32")
        region = self.region_for(address)
        if region is None:
            raise ExplicitFault(kind, address, size)
        if address + size > region.end:
            raise ExplicitFault(kind, address, size, f"crosses end of {region.name}")
        required = {"read": "r", "write": "w", "execute": "x"}[kind]
        if required not in region.perms:
            raise ExplicitFault(kind, address, size, f"{region.name} lacks '{required}'")

    def _event(self, address, size, kind):
        """Observation hook used by the debugger."""

    def _bytes(self, address, size):
        end = address + size
        if not self.pages:
            return self.raw[address:end]
        out = bytearray(self.raw[address:end])
        for base in range(address - address % PAGE, end, PAGE):
            page = self.pages.get(base)
            if page is not None:
                lo, hi = max(address, base), min(base + PAGE, end)
                out[lo-address:hi-address] = page[lo-base:hi-base]
        return bytes(out)

    def read(self, address, size=4, *, kind="read"):
        self.validate(kind, address, size)
        if kind == "write":
            # The CPU probes all pieces of a packed store before writing.
            return bytes(size)
        self._event(address, size, kind)
        return self._bytes(address, size)

    def read_u32(self, address):
        return int.from_bytes(self.read(address, 4), "little")

    def write(self, address, data, *, kind="write"):
        if kind != "write" or not isinstance(data, (bytes, bytearray)):
            raise ValueError("Expected a byte write")
        size = len(data)
        self.validate(kind, address, size)
        end = address + size
        for base in range(address - address % PAGE, end, PAGE):
            lo, hi = max(address, base), min(base + PAGE, end)
            page = self.pages.get(base, self.raw[base:base + PAGE])
            self.pages[base] = page[:lo-base] + bytes(data[lo-address:hi-address]) + page[hi-base:]
        self._event(address, size, kind)

    def peek(self, address, size):
        """Inspect a readable byte range without emitting a read event."""
        self.validate("read", address, size, aligned=False)
        return self._bytes(address, size)

    def snapshot(self, start, size):
        return self.peek(start, size)

    def fault_report(self, fault):
        return {
            "kind": fault.kind, "address": f"0x{fault.address:08X}",
            "size": fault.size, "reason": fault.reason,
        }
