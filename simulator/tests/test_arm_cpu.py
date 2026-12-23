"""Small hand-written A32 examples. Start with test_add_smoke."""
import unittest

from emulator.arm_cpu import CPU, STOP, UnsupportedInstruction, Watchdog
from emulator.memory import CODE_START, RAM_START, STACK_TOP, ExplicitFault, MemoryMap


BX_LR = 0xE12FFF1E  # Return to the caller.


class TestCPU(unittest.TestCase):
    def test_add_smoke(self):
        # A complete example. The two arguments arrive in r0 and r1.
        memory = MemoryMap.from_words([
            0xE0800001,  # ADD r0, r0, r1
            BX_LR,
        ])
        cpu = CPU(memory)
        result, steps = cpu.call(CODE_START, args=(19, 23))
        self.assertEqual((result, steps), (42, 2))
        self.assertEqual(cpu.r[15], STOP)

    def test_mov_add(self):
        cpu = CPU(MemoryMap.from_words([
            0xE3A00005,  # MOV r0, #5
            0xE2800003,  # ADD r0, r0, #3
            BX_LR,
        ]))
        self.assertEqual(cpu.call(CODE_START), (8, 3))

    def test_sum_one_to_five(self):
        cpu = CPU(MemoryMap.from_words([
            0xE0800001,  # ADD r0, r0, r1
            0xE2511001,  # SUBS r1, r1, #1
            0x1AFFFFFC,  # BNE back to ADD
            BX_LR,
        ]))
        self.assertEqual(cpu.call(CODE_START, args=(0, 5), budget=16), (15, 16))
        self.assertTrue(cpu.z)

    def test_store_and_reload(self):
        memory = MemoryMap.from_words([
            0xE5810000,  # STR r0, [r1]
            0xE5912000,  # LDR r2, [r1]
            BX_LR,
        ])
        cpu = CPU(memory)
        cpu.call(CODE_START, (257, RAM_START))
        self.assertEqual(cpu.r[2], 257)
        self.assertEqual(memory.peek(RAM_START, 4), bytes([1, 1, 0, 0]))

    def test_subroutine_and_stack(self):
        cpu = CPU(MemoryMap.from_words([
            0xE92D4010,  # PUSH {r4, lr}
            0xEB000000,  # BL to the ADD two words ahead
            0xE8BD8010,  # POP {r4, pc}
            0xE2800009,  # ADD r0, r0, #9
            BX_LR,
        ]))
        self.assertEqual(cpu.call(CODE_START, (10,)), (19, 5))
        self.assertEqual(cpu.r[13], STACK_TOP)

    def test_unmapped_fetch_after_last_word(self):
        cpu = CPU(MemoryMap.from_words([0xE3A00001]))  # MOV r0, #1
        with self.assertRaises(ExplicitFault) as error:
            cpu.call(CODE_START)
        self.assertEqual(error.exception.kind, "execute")
        self.assertEqual(error.exception.address, CODE_START + 4)

    def test_execution_denied_in_data(self):
        cpu = CPU(MemoryMap.from_words([BX_LR]))
        with self.assertRaises(ExplicitFault) as error:
            cpu.call(RAM_START)
        self.assertEqual(error.exception.kind, "execute")

    def test_writing_code_is_denied(self):
        cpu = CPU(MemoryMap.from_words([0xE5810000, BX_LR]))  # STR r0, [r1]
        before = cpu.bus.peek(CODE_START, 8)
        with self.assertRaises(ExplicitFault) as error:
            cpu.call(CODE_START, (0, CODE_START))
        self.assertEqual(error.exception.kind, "write")
        self.assertEqual(cpu.bus.peek(CODE_START, 8), before)

    def test_unsupported_encoding_reports_original_word(self):
        invalid = (1 << 32) - 1
        cpu = CPU(MemoryMap.from_words([invalid]))
        with self.assertRaises(UnsupportedInstruction) as error:
            cpu.call(CODE_START)
        self.assertEqual((error.exception.pc, error.exception.word), (CODE_START, invalid))

    def test_loop_has_watchdog_and_bounded_trace(self):
        cpu = CPU(MemoryMap.from_words([0xEAFFFFFE]))  # B to itself
        cpu.trace_limit = 3
        with self.assertRaises(Watchdog):
            cpu.call(CODE_START, budget=7)
        self.assertEqual(cpu.r[15], CODE_START)
        self.assertEqual(len(cpu.trace), 3)

    def test_reject_bad_arguments_before_start(self):
        cpu = CPU(MemoryMap.from_words([BX_LR]))
        for params in (dict(args=[1] * 5), dict(args=[True]), dict(args=[-1]),
                       dict(sp=3), dict(budget=0), dict(budget=1.5)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                cpu.call(CODE_START, **params)
        self.assertEqual(cpu.r, [0] * 16)


if __name__ == "__main__":
    unittest.main()
