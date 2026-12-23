"""Synthetic memory boundaries, byte order, permissions and isolation."""
import unittest

from emulator.memory import (
    CODE_START, MAX_WORDS, PAGE, RAM_START, STACK_TOP,
    ExplicitFault, MemoryMap, Region,
)


class TestMemory(unittest.TestCase):
    def setUp(self):
        self.memory = MemoryMap.from_words([0xE3A00007])  # MOV r0, #7

    def test_example_layout(self):
        self.assertEqual(self.memory.read_u32(CODE_START), 0xE3A00007)
        self.assertEqual(self.memory.read(CODE_START, kind="execute"), bytes([7, 0, 160, 227]))
        self.assertEqual(self.memory.peek(RAM_START, STACK_TOP - RAM_START),
                         bytes(STACK_TOP - RAM_START))
        self.assertEqual(self.memory.region_for(CODE_START).perms, "rx")
        self.assertEqual(self.memory.region_for(RAM_START).perms, "rw")
        self.assertIsNone(self.memory.region_for(CODE_START + 4))

    def test_unsigned_words_only_and_finite_capacity(self):
        for words in ([], [True], [-1], [1 << 32], [1.0], [0] * (MAX_WORDS + 1),
                      "text", bytes(4), None):
            with self.subTest(words=words), self.assertRaises(ValueError):
                MemoryMap.from_words(words)
        full = MemoryMap.from_words([0] * MAX_WORDS)
        self.assertEqual(full.region_for(CODE_START).end, RAM_START)
        self.assertEqual(full.read(RAM_START - 4, kind="execute"), bytes(4))

    def test_unmapped_report(self):
        with self.assertRaises(ExplicitFault) as caught:
            self.memory.read_u32(CODE_START + 4)
        self.assertEqual(self.memory.fault_report(caught.exception), {
            "kind": "read", "address": f"0x{CODE_START + 4:08X}",
            "size": 4, "reason": "unmapped",
        })

    def test_zero_negative_and_overflow_ranges(self):
        for address, size in ((RAM_START, 0), (RAM_START, -1), (-1, 1),
                              (STACK_TOP, 1), (STACK_TOP - 1, 2), (RAM_START, 1 << 32)):
            with self.subTest(address=address, size=size), self.assertRaises(ExplicitFault):
                self.memory.read(address, size)

    def test_invalid_parameter_types(self):
        for address, size in ((True, 1), (0, False), (0.5, 4), (1, "1")):
            with self.subTest(address=address, size=size), self.assertRaises(ValueError):
                self.memory.read(address, size)
        with self.assertRaises(ValueError):
            self.memory.write(RAM_START, "abc")

    def test_permissions_cannot_be_changed_by_access_kind(self):
        with self.assertRaises(ExplicitFault):
            self.memory.write(CODE_START, bytes(4))
        with self.assertRaises(ExplicitFault):
            self.memory.read(RAM_START, kind="execute")
        with self.assertRaises(ValueError):
            self.memory.write(CODE_START, bytes(4), kind="read")
        with self.assertRaises(ValueError):
            self.memory.read(RAM_START, kind="unknown")

    def test_write_probe_does_not_leak_contents(self):
        memory = MemoryMap(b"abcd", [Region("out", 0, 4, "w")])
        self.assertEqual(memory.read(0, 4, kind="write"), bytes(4))
        memory.write(0, b"efgh")
        with self.assertRaises(ExplicitFault):
            memory.peek(0, 4)
        with self.assertRaises(ExplicitFault):
            memory.read(0)

    def test_word_alignment_and_byte_inspection(self):
        self.memory.write(RAM_START, b"ABCDE")
        with self.assertRaises(ExplicitFault):
            self.memory.read_u32(RAM_START + 1)
        with self.assertRaises(ExplicitFault):
            self.memory.write(RAM_START + 1, bytes(4))
        self.assertEqual(self.memory.peek(RAM_START + 1, 4), b"BCDE")

    def test_immutable_backing_and_snapshot(self):
        source = bytearray(b"abcd")
        memory = MemoryMap(source, [Region("example", 0, 4, "rw")])
        source[0] = 0
        saved = memory.snapshot(0, 4)
        value = bytearray(b"efgh")
        memory.write(0, value)
        value[0] = 0
        self.assertEqual(saved, b"abcd")
        self.assertEqual(memory.read(0), b"efgh")

    def test_multilevel_page_boundaries_and_partial_last_page(self):
        length = 2 * PAGE + 9
        memory = MemoryMap(bytes(length), [Region("sample", 0, length, "rw")])
        payload = bytes(range(256)) + b"sample"
        memory.write(PAGE - 2, payload)
        self.assertEqual(memory.peek(PAGE - 3, len(payload) + 2),
                         bytes(1) + payload + bytes(1))
        memory.write(length - 1, b"!")
        self.assertEqual(memory.peek(length - 2, 2), bytes([0, 33]))

    def test_cross_region_store_has_no_partial_result(self):
        memory = MemoryMap(bytes(16), [Region("b", 8, 8, "rw"), Region("a", 0, 8, "rw")])
        with self.assertRaisesRegex(ExplicitFault, "crosses end"):
            memory.write(7, b"xy")
        self.assertEqual(memory.peek(0, 8), bytes(8))
        self.assertEqual(memory.peek(8, 8), bytes(8))

    def test_invalid_region_descriptors(self):
        for regions in ([Region("x", 0, 9, "r")], [Region("x", -1, 1, "r")],
                        [Region("x", 0, 0, "w")], [Region("x", 0, 1, "z")],
                        [Region("x", False, 1, "r")], [Region("x", 0, 1, "")],
                        [Region("x", 0, 5, "r"), Region("y", 4, 4, "w")]):
            with self.subTest(regions=regions), self.assertRaises(ValueError):
                MemoryMap(bytes(8), regions)


if __name__ == "__main__":
    unittest.main()
