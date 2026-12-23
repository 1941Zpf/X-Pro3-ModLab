"""Exercise the in-memory card through a separate short-name FAT32 reader."""

from hashlib import sha256
import json
from struct import iter_unpack, unpack_from
import unittest
from unittest.mock import patch

from emulator.xpro3_sim.virtual_fat import VirtualFAT


def _word(data, pos):
    return unpack_from("<H", data, pos)[0]


def _long(data, pos):
    return unpack_from("<I", data, pos)[0]


def _entries(data):
    for pos in range(0, len(data), 32):
        if data[pos] == 0:
            break
        stem = data[pos:pos + 8].rstrip().decode("ascii")
        ext = data[pos + 8:pos + 11].rstrip().decode("ascii")
        name = stem + ("." + ext if ext else "")
        start = (_word(data, pos + 20) << 16) | _word(data, pos + 26)
        yield name, (data[pos + 11], start, _long(data, pos + 28))


class VirtualFATTests(unittest.TestCase):
    def test_bpb_geometry_and_backups_at_cluster_size_transitions(self):
        for mib in (64, 127, 128, 255, 256, 511, 512, 1023, 1024, 2047, 2048, 4095, 4096, 32768):
            with self.subTest(capacity_mib=mib):
                card = VirtualFAT({}, capacity_mib=mib)
                boot = card.read(0)
                self.assertEqual(len(boot), 512)
                self.assertEqual(boot[82:90], b"FAT32   ")
                self.assertEqual(boot[90:], bytes(420) + b"\x55\xaa")
                self.assertEqual(_word(boot, 11), 512)
                spc, reserved, copies = boot[13], _word(boot, 14), boot[16]
                self.assertIn(spc, (1, 2, 4, 8, 16, 32, 64))
                self.assertEqual((reserved, copies), (32, 2))
                self.assertEqual([_word(boot, i) for i in (17, 19, 22, 40, 42)], [0] * 5)
                self.assertEqual((_long(boot, 28), _long(boot, 32)), (0, mib * 2048))
                self.assertEqual((_long(boot, 44), _word(boot, 48), _word(boot, 50)), (2, 1, 6))
                self.assertEqual(card.read(6, 2), card.read(0, 2))
                self.assertEqual(card.read(2, 4), bytes(2048))
                fat_size = _long(boot, 36)
                data_lba = reserved + copies * fat_size
                clusters, tail = divmod(card.total_sectors - data_lba, spc)
                self.assertEqual(tail, 0)
                self.assertGreaterEqual(clusters, 65525)
                self.assertGreaterEqual(fat_size * 128, clusters + 2)
                info = card.read(1)
                self.assertEqual(info[:4], b"RRaA")
                self.assertEqual(info[484:488], b"rrAa")
                self.assertEqual(info[508:], b"\0\0\x55\xaa")
                self.assertEqual((_long(info, 488), _long(info, 492)), (clusters - 3, 5))
                self.assertEqual(card.read(card.total_sectors - 2, 2), bytes(1024))

    def test_independent_walk_of_both_fats_directories_and_payloads(self):
        files = {f"p{i:04d}.Jpg": bytes([i]) * (i * 101) for i in range(23)}
        files.update({"_DSF0001.dng": bytes(range(256)) * 270, "clip.AVI": b"clip" * 128})
        card = VirtualFAT(files, capacity_mib=64)
        boot = card.read(0)
        reserved, size, spc = _word(boot, 14), _long(boot, 36), boot[13]
        base = reserved + 2 * size
        fat = card.read(reserved, size)
        self.assertEqual(fat, card.read(reserved + size, size))
        self.assertEqual(unpack_from("<II", fat), (0x0FFFFFF8, 0x0FFFFFFF))
        seen = set()

        def walk(cluster):
            data = bytearray()
            while cluster < 0x0FFFFFF8:
                self.assertGreaterEqual(cluster, 2)
                self.assertNotIn(cluster, seen)
                seen.add(cluster)
                data.extend(card.read(base + (cluster - 2) * spc, spc))
                cluster = _long(fat, 4 * cluster) & 0x0FFFFFFF
            return data

        root = dict(_entries(walk(_long(boot, 44))))
        self.assertEqual(root, {"DCIM": (16, 3, 0)})
        dcim = dict(_entries(walk(root["DCIM"][1])))
        self.assertEqual(dcim, {".": (16, 3, 0), "..": (16, 0, 0), "100_FUJI": (16, 4, 0)})
        photos = dict(_entries(walk(dcim["100_FUJI"][1])))
        self.assertEqual(photos.pop("."), (16, 4, 0))
        self.assertEqual(photos.pop(".."), (16, 3, 0))
        self.assertEqual(list(photos), sorted(name.upper() for name in files))
        for name, payload in files.items():
            attr, first, length = photos[name.upper()]
            self.assertEqual((attr, length), (32, len(payload)))
            if length:
                raw = walk(first)
                self.assertEqual(raw[:length], payload)
                self.assertEqual(raw[length:], bytes(-length % (512 * spc)))
            else:
                self.assertEqual(first, 0)
        count = (card.total_sectors - base) // spc
        free = sum(value == 0 for value, in iter_unpack("<I", fat[8:4 * (count + 2)]))
        self.assertEqual(free + len(seen), count)
        self.assertEqual(_long(card.read(1), 488), free)
        report = card.verify()
        self.assertTrue(report["ok"])
        self.assertTrue(report["fats_match"])
        self.assertEqual(report["directories"][-1]["clusters"], 2)
        self.assertEqual(report["free_bytes"], free * 512 * spc)
        self.assertEqual({f["name"]: (f["size"], f["sha256"]) for f in report["files"]},
                         {k.upper(): (len(v), sha256(v).hexdigest()) for k, v in files.items()})

    def test_read_bounds_and_sparse_crossings(self):
        card = VirtualFAT({"b.avi": b"BA", "a.jpg": b"A" * 4095})
        self.assertEqual((card.capacity_mib, card.total_sectors, card.sector_size), (512, 1048576, 512))
        first = card.describe()["files"][0]["first_lba"]
        self.assertEqual(card.read(first + 7, 3), b"A" * 511 + b"\0BA" + bytes(1022))
        self.assertEqual(card.read(31, 3), bytes(512) + card.read(32) + bytes(512))
        self.assertEqual(card.read(card.total_sectors - 2048, 2048), bytes(1 << 20))
        for args in [(-1,), (card.total_sectors,), (card.total_sectors - 1, 2), (0, 2049),
                     (0, -1), (0, 0), (0, True), (0, 1.0), (False,), ("0",), (2**90,)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                card.read(*args)

    def test_immutable_deterministic_and_json_only_reports(self):
        source = {"IMG_002.jpg": b"second", "img_001.jpg": b"sensitive-payload"}
        card = VirtualFAT(source)
        twin = VirtualFAT({name.upper(): data for name, data in reversed(source.items())})
        source.clear()
        report = card.describe()
        self.assertNotIn("sensitive-payload", json.dumps(report))
        self.assertNotIn("sensitive-payload", repr(card))
        self.assertEqual(json.loads(json.dumps(report)), twin.verify())
        report["files"].clear()
        self.assertEqual(card.verify()["file_count"], 2)
        self.assertIs(type(card.read(0)), bytes)
        self.assertFalse(hasattr(card, "write"))
        with self.assertRaises(AttributeError):
            card.total_sectors = 1
        with self.assertRaises(ValueError):
            card.__init__({})

    def test_large_sparse_volume_skips_free_data_and_streams_media(self):
        reads = []

        class Observed(VirtualFAT):
            def read(self, lba, count=1):
                reads.append((lba, count))
                return super().read(lba, count)

        video = bytes(1 << 20) + b"tail"
        card = Observed({"clip.avi": video}, capacity_mib=32768)
        evidence = card.verify()
        self.assertTrue(evidence["ok"])
        clip, = evidence["files"]
        self.assertEqual(clip["sha256"], sha256(video).hexdigest())
        self.assertEqual(clip["clusters"], 33)
        self.assertIn((clip["first_lba"], 2048), reads)
        self.assertIn((clip["first_lba"] + 2048, 64), reads)
        first_free = evidence["data_lba"] + evidence["used_clusters"] * 64
        self.assertTrue(all(lba + count <= first_free for lba, count in reads))
        self.assertEqual(card.read(first_free), bytes(512))
        self.assertEqual(card.read(card.total_sectors - 1), bytes(512))

    def test_input_validation_and_limits(self):
        for name in ("", ".", "..", ".JPG", "FILE", "A..JPG", "A.JPG ", "A B.JPG", "123456789.JPG",
                     "A.JPEG", "A.EXE", "A.IMG", "a/b.jpg", "a\\b.jpg", "a:b.jpg", "a\0.jpg",
                     "a\n.jpg", "a?.jpg", "ß.jpg", "猫.jpg", b"A.JPG", 3):
            with self.subTest(name=name), self.assertRaises(ValueError):
                VirtualFAT({name: b"a"})
        for source in ([], None, {"a.jpg": b"a", "A.JPG": b"b"}, {"A.JPG": bytearray()},
                       {"A.DNG": memoryview(b"x")}, {"A.AVI": "text"}, {"A.JPG": None}):
            with self.assertRaises(ValueError):
                VirtualFAT(source)
        for capacity in (True, 512.0, "512", -1, 0, 32, 63, 32769, 2**63):
            with self.assertRaises(ValueError):
                VirtualFAT({}, capacity_mib=capacity)
        with self.assertRaises(ValueError):
            VirtualFAT({f"A{i}.JPG": b"" for i in range(4097)})
        shared = bytes(1 << 20)
        with self.assertRaisesRegex(ValueError, "256 MiB"):
            VirtualFAT({f"A{i}.DNG": shared for i in range(257)})

    def test_exact_fill_high_cluster_numbers_and_one_byte_overflow(self):
        # Reuse a single immutable MiB. 63 files need five 512-byte directory clusters.
        boot = VirtualFAT({}, capacity_mib=64).read(0)
        clusters = _long(boot, 32) - _word(boot, 14) - 2 * _long(boot, 36)
        shared = b"x" * (1 << 20)
        files = {f"F{i:02d}.DNG": shared for i in range(62)}
        files["Z.AVI"] = b"z" * ((clusters - 7 - 62 * 2048) * 512)
        card = VirtualFAT(files, capacity_mib=64)
        self.assertEqual(card.read(card.total_sectors - 1), b"z" * 512)
        self.assertEqual(unpack_from("<II", card.read(1), 488), (0, 0xFFFFFFFF))
        report = card.verify()
        self.assertTrue(report["ok"])
        self.assertEqual(report["free_bytes"], 0)
        self.assertIsNone(report["next_free_cluster"])
        self.assertGreater(report["files"][-1]["first_cluster"], 65535)
        self.assertEqual(report["files"][-1]["last_cluster"], clusters + 1)
        files["Z.AVI"] += b"!"
        with self.assertRaisesRegex(ValueError, "data area"):
            VirtualFAT(files, capacity_mib=64)

    def test_verification_really_reads_both_tables_directories_and_data(self):
        card = VirtualFAT({"A.JPG": b"a" * 513}, capacity_mib=64)
        read = card.read
        boot = read(0)
        a, b = _word(boot, 14), _word(boot, 14) + _long(boot, 36)
        base = b + _long(boot, 36)
        # Each group injects a fault only in returned sectors. Some faults
        # affect both copies identically so comparing the mirrors cannot suffice.
        for faults in (
            [(0, 13)], [(6, 510)], [(1, 484)], [(1, 488), (7, 488)],
            [(b, 20)], [(a, 20), (b, 20)], [(a, 24), (b, 24)],
            [(a + 900, 4), (b + 900, 4)], [(base, 0)], [(base + 1, 32 + 26)],
            [(base + 2, 64 + 28)], [(base + 2, 64 + 26)], [(base + 3, 10)],
            [(base + 4, 0)], [(base + 4, 1)],
        ):
            def damaged(self, lba, count=1):
                result = bytearray(read(lba, count))
                for sector, pos in faults:
                    if lba <= sector < lba + count:
                        result[(sector - lba) * 512 + pos] ^= 1
                return bytes(result)

            with self.subTest(faults=faults), patch.object(VirtualFAT, "read", damaged):
                with self.assertRaises(ValueError):
                    card.describe()
                failure = card.verify()
                self.assertFalse(failure["ok"])
                self.assertEqual(set(failure), {"ok", "error"})
        with patch.object(VirtualFAT, "read", return_value=b""):
            self.assertFalse(card.verify()["ok"])
        self.assertTrue(card.verify()["ok"])


if __name__ == "__main__":
    unittest.main()
