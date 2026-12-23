"""Immutable FAT32 photo snapshots for in-process, sector-addressed readers."""

from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
from operator import itemgetter
import re
from struct import pack_into, unpack_from

__all__ = ["VirtualFAT"]

_SECTOR = 512
_RESERVED = 32
_EOC = 0x0FFFFFFF
_UNKNOWN = 0xFFFFFFFF
_MAX_READ = 2048
_MAX_FILES = 4096
_MAX_BYTES = 256 << 20
_NAME = re.compile(r"[A-Z0-9!#$%&'()@^_`{}~-]{1,8}\.(?:JPG|DNG|AVI)")


def _ceil(n, unit):
    return (n + unit - 1) // unit


@dataclass(frozen=True, slots=True)
class _Geometry:
    total: int
    spc: int
    fat_sectors: int

    @property
    def data_lba(self):
        return _RESERVED + 2 * self.fat_sectors

    @property
    def clusters(self):
        return (self.total - self.data_lba) // self.spc

    @property
    def unit(self):
        return self.spc * _SECTOR

    def lba(self, cluster):
        return self.data_lba + (cluster - 2) * self.spc


def _geometry(capacity_mib):
    if type(capacity_mib) is not int or not 64 <= capacity_mib <= 32768:
        raise ValueError("Expected an integer capacity of 64..32768 MiB")
    total = capacity_mib * 2048
    spc = min(64, 1 << (capacity_mib.bit_length() - 7))
    # Each FAT sector holds 128 entries. Both copies consume data space.
    fat = _ceil(total - _RESERVED + 2 * spc, 128 * spc + 2)
    data = _ceil(_RESERVED + 2 * fat, spc) * spc
    return _Geometry(total, spc, (data - _RESERVED) // 2)


def _vbr(g):
    sector = bytearray(_SECTOR)
    sector[:11] = b"\xeb\x58\x90XPRO3SIM"  # FAT jump field and OEM ID only
    pack_into("<HBHBHHBHHHII", sector, 11, _SECTOR, g.spc, _RESERVED,
              2, 0, 0, 0xF8, 0, 63, 255, 0, g.total)
    pack_into("<IHHIHH", sector, 36, g.fat_sectors, 0, 0, 2, 1, 6)
    pack_into("<BBBI11s8s", sector, 64, 0x80, 0, 0x29, 0x33505258,
              b"NO NAME    ", b"FAT32   ")
    sector[510:] = b"\x55\xaa"
    return bytes(sector)


def _fsinfo(free, hint):
    sector = bytearray(_SECTOR)
    pack_into("<I", sector, 0, 0x41615252)
    pack_into("<III", sector, 484, 0x61417272, free, hint)
    pack_into("<I", sector, 508, 0xAA550000)
    return bytes(sector)


def _entry(name, first, size=None):
    # A missing size denotes a directory. All dates are fixed at 2000-01-01.
    short = name
    if size is not None:
        base, ext = name.split(".")
        short = base.ljust(8) + ext
    entry = bytearray(32)
    pack_into("<11sB", entry, 0, short.ljust(11).encode("ascii"), 16 if size is None else 32)
    pack_into("<HHH", entry, 16, 0x2821, 0x2821, first >> 16)
    pack_into("<HHI", entry, 24, 0x2821, first & 0xFFFF, size or 0)
    return bytes(entry)


def _dots(first, parent):
    return _entry(".", first) + _entry("..", parent)


def _normalize(files):
    if type(files) is not dict or len(files) > _MAX_FILES:
        raise ValueError("Expected a dict of at most 4096 photo files")
    normalized = {}
    total = 0
    for name, data in files.items():
        if (type(name) is not str or len(name) > 12 or not name.isascii()
                or not _NAME.fullmatch(name.upper())):
            raise ValueError("Expected an ASCII 8.3 JPG, DNG or AVI basename")
        name = name.upper()
        if name in normalized:
            raise ValueError("Duplicate FAT short name")
        if type(data) is not bytes:
            raise ValueError("Expected immutable bytes for each file")
        total += len(data)
        if total > _MAX_BYTES:
            raise ValueError("Photo data exceeds 256 MiB")
        normalized[name] = data
    return sorted(normalized.items())


def _build(g, items):
    # Clusters 2, 3 and 4 begin the root, DCIM and 100_FUJI respectively.
    # The photo directory includes two dot entries and a zero terminator.
    cursor = 4 + _ceil((len(items) + 3) * 32, g.unit)
    ends = [2, 3, cursor - 1]
    photos = bytearray(_dots(4, 3))
    payloads = []
    for name, data in items:
        photos.extend(_entry(name, cursor if data else 0, len(data)))
        if data:
            payloads.append((g.lba(cursor) * _SECTOR, data))
            cursor += _ceil(len(data), g.unit)
            ends.append(cursor - 1)
    free = g.clusters - (cursor - 2)
    if free < 0:
        raise ValueError("Files and directories exceed the FAT32 data area")

    # Store the allocated prefix once, including the two reserved FAT entries.
    table = bytearray(cursor * 4)
    pack_into("<II", table, 0, 0x0FFFFFF8, _EOC)
    for cluster in range(2, cursor):
        pack_into("<I", table, cluster * 4, cluster + 1)
    for last in ends:
        pack_into("<I", table, last * 4, _EOC)
    fat = bytes(table)
    boot = _vbr(g)
    info = _fsinfo(free, cursor if free else _UNKNOWN)
    metadata = (
        (0, boot), (1, info), (6, boot), (7, info),
        (_RESERVED, fat), (_RESERVED + g.fat_sectors, fat),
        (g.lba(2), _entry("DCIM", 3)),
        (g.lba(3), _dots(3, 0) + _entry("100_FUJI", 4)),
        (g.lba(4), bytes(photos)),
    )
    return tuple((lba * _SECTOR, data) for lba, data in metadata) + tuple(payloads)


@dataclass(frozen=True, slots=True, init=False, repr=False, eq=False)
class VirtualFAT:
    """Sparse read-only snapshot. Only immutable file bytes are retained."""

    sector_size = _SECTOR
    max_read_sectors = _MAX_READ
    capacity_mib: int
    total_sectors: int
    _extents: tuple[tuple[int, bytes], ...]
    _manifest: tuple[tuple[str, int, str], ...]

    def __init__(self, files: dict[str, bytes], *, capacity_mib: int = 512):
        if hasattr(self, "_extents"):
            raise ValueError("A snapshot cannot be reinitialized")
        g = _geometry(capacity_mib)
        items = _normalize(files)
        extents = _build(g, items)
        manifest = tuple((name, len(data), sha256(data).hexdigest()) for name, data in items)
        object.__setattr__(self, "capacity_mib", capacity_mib)
        object.__setattr__(self, "total_sectors", g.total)
        object.__setattr__(self, "_extents", extents)
        object.__setattr__(self, "_manifest", manifest)

    def read(self, lba: int, count: int = 1) -> bytes:
        """Read 1..2048 complete sectors. Holes and allocation slack read as zero."""
        if (type(lba) is not int or type(count) is not int or lba < 0
                or not 1 <= count <= _MAX_READ or lba > self.total_sectors - count):
            raise ValueError("Invalid or out-of-bounds FAT32 sector read")
        start, stop = lba * _SECTOR, (lba + count) * _SECTOR
        index = bisect_right(self._extents, start, key=itemgetter(0)) - 1
        offset, data = self._extents[index]
        if stop <= offset + len(data):
            return data[start - offset:stop - offset]
        result = bytearray(stop - start)
        while index < len(self._extents):
            offset, data = self._extents[index]
            if offset >= stop:
                break
            lo, hi = max(offset, start), min(offset + len(data), stop)
            if lo < hi:
                result[lo - start:hi - start] = memoryview(data)[lo - offset:hi - offset]
            index += 1
        return bytes(result)

    def describe(self) -> dict:
        """Read and check the snapshot, raising ValueError for malformed blocks."""
        return _inspect(self.read, self.capacity_mib, self._manifest)

    def verify(self) -> dict:
        """Return the same evidence as describe(), or a payload-free failure."""
        try:
            return self.describe()
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _u32(data, offset):
    return unpack_from("<I", data, offset)[0]


def _read_fats(blocks, g, end):
    """Check both complete FATs, retaining just the claimed allocated prefix."""
    prefix = bytearray()
    for sector in range(0, g.fat_sectors, 256):
        count = min(256, g.fat_sectors - sector)
        first = blocks(_RESERVED + sector, count)
        second = blocks(_RESERVED + g.fat_sectors + sector, count)
        _check(first == second, "FAT copies differ")
        keep = max(0, end * 4 - sector * _SECTOR)
        prefix.extend(first[:keep])
        _check(not first[keep:].strip(b"\0"), "Unexpected allocation in free FAT space")
    _check(unpack_from("<II", prefix) == (0x0FFFFFF8, _EOC), "Invalid reserved FAT entries")
    return prefix


def _lookup(directory, slot, name, size=None):
    entry = directory[slot * 32:(slot + 1) * 32]
    first = (unpack_from("<H", entry, 20)[0] << 16) | unpack_from("<H", entry, 26)[0]
    actual = _u32(entry, 28)
    _check(actual == (size or 0), "Incorrect directory file size")
    _check(entry == _entry(name, first, size), "Incorrect short name or directory attributes")
    return first, actual


def _inspect(read, capacity_mib, manifest):
    # No access to the sparse extents here. All offsets after the BPB are
    # derived from checked sectors, and only the final comparison needs hashes.
    def blocks(lba, count=1):
        data = read(lba, count)
        _check(type(data) is bytes and len(data) == count * _SECTOR, "Incomplete sector read")
        return data

    boot = blocks(0)
    g = _Geometry(_u32(boot, 32), boot[13], _u32(boot, 36))
    _check(g == _geometry(capacity_mib) and boot == _vbr(g), "Invalid FAT32 volume header")
    _check(65525 <= g.clusters and g.clusters + 2 <= g.fat_sectors * 128, "Invalid FAT32 geometry")
    _check(blocks(6) == boot, "VBR backup differs")
    info = blocks(1)
    free, hint = unpack_from("<II", info, 488)
    _check(info == _fsinfo(free, hint) and info == blocks(7), "Invalid FSInfo or backup")
    end = g.clusters + 2 - free
    _check(end >= 5 and hint == (end if free else _UNKNOWN), "Invalid FSInfo free count or hint")
    fat = _read_fats(blocks, g, end)
    cursor = 2

    def chain(first, count):
        # This snapshot format allocates consecutively in directory order.
        # Requiring that order excludes overlaps, gaps and cycles in one pass.
        nonlocal cursor
        if not count:
            _check(first == 0, "Empty file owns clusters")
            return dict(first_cluster=0, last_cluster=0, clusters=0, first_lba=None)
        stop = first + count
        _check(first == cursor and stop <= end, "Invalid or overlapping FAT chain")
        for cluster in range(first, stop):
            expected = cluster + 1 if cluster + 1 < stop else _EOC
            _check(_u32(fat, cluster * 4) == expected, "Invalid FAT chain link or terminator")
        cursor = stop
        return dict(first_cluster=first, last_cluster=stop - 1, clusters=count, first_lba=g.lba(first))

    directories = []

    def directory(name, first, entries):
        count = _ceil((entries + 1) * 32, g.unit)
        span = chain(first, count)
        directories.append(dict(name=name, **span))
        data = blocks(span["first_lba"], count * g.spc)
        _check(not data[entries * 32:].strip(b"\0"), "Unexpected directory entries or padding")
        return data

    root = directory("/", _u32(boot, 44), 1)
    dcim = directory("DCIM", _lookup(root, 0, "DCIM")[0], 3)
    _check(dcim[:64] == _dots(3, 0), "Invalid DCIM parent entries")
    photos = directory("100_FUJI", _lookup(dcim, 2, "100_FUJI")[0], len(manifest) + 2)
    _check(photos[:64] == _dots(4, 3), "Invalid 100_FUJI parent entries")
    files = []
    for slot, (name, expected_size, expected_hash) in enumerate(manifest, 2):
        first, size = _lookup(photos, slot, name, expected_size)
        span = chain(first, _ceil(size, g.unit))
        digest = sha256()
        sectors = span["clusters"] * g.spc
        for offset in range(0, sectors, _MAX_READ):
            data = blocks(span["first_lba"] + offset, min(_MAX_READ, sectors - offset))
            used = min(len(data), size - offset * _SECTOR)
            digest.update(memoryview(data)[:used])
            _check(not data[used:].strip(b"\0"), "Nonzero file padding")
        actual_hash = digest.hexdigest()
        _check(actual_hash == expected_hash, "File content differs from snapshot")
        files.append(dict(name=name, size=size, sha256=actual_hash, **span))
    _check(cursor == end, "Unreferenced FAT allocation or incorrect free count")
    return dict(
        ok=True, filesystem="FAT32", read_only=True, virtual_only=True,
        capacity_mib=capacity_mib, sector_size=_SECTOR, total_sectors=g.total,
        sectors_per_cluster=g.spc, cluster_size=g.unit, cluster_count=g.clusters,
        fat_count=2, fat_lbas=[_RESERVED, _RESERVED + g.fat_sectors],
        fat_sectors=g.fat_sectors, fats_match=True, data_lba=g.data_lba,
        used_clusters=cursor - 2, free_clusters=free, free_bytes=free * g.unit,
        next_free_cluster=hint if free else None, directories=directories,
        photo_directory="DCIM/100_FUJI", file_count=len(files), files=files,
        payload_bytes=sum(file["size"] for file in files),
    )
