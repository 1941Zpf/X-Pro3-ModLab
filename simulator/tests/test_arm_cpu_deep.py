"""Hand-assembled A32 arithmetic, bit operations and memory transfers."""
import unittest

from emulator.arm_cpu import CPU, STOP, UnsupportedInstruction
from emulator.memory import CODE_START, RAM_START, STACK_TOP, ExplicitFault, MemoryMap


MASK = (1 << 32) - 1
SIGN = 1 << 31
BX_LR = 0xE12FFF1E


def machine(*instructions):
    return CPU(MemoryMap.from_words([*instructions, BX_LR]))


def signed(value):
    return value - (1 << 32) if value & SIGN else value


class TestArithmetic(unittest.TestCase):
    def test_add_with_carry_chain(self):
        cpu = machine(
            0xE2900001,  # ADDS r0, r0, #1
            0xE0A11001,  # ADC r1, r1, r1
        )
        cpu.call(CODE_START, (MASK, 5))
        self.assertEqual(cpu.r[:2], [0, 11])
        self.assertTrue(cpu.z and cpu.c)
        self.assertFalse(cpu.v or cpu.n)

    def test_borrow_from_compare(self):
        cpu = machine(
            0xE1500001,  # CMP r0, r1
            0xE0C00001,  # SBC r0, r0, r1
        )
        result, _ = cpu.call(CODE_START, (3, 5))
        self.assertEqual(signed(result), -3)
        self.assertFalse(cpu.c)

    def test_arithmetic_flags_at_signed_and_unsigned_boundaries(self):
        edges = (0, 1, SIGN - 1, SIGN, SIGN + 1, MASK)
        for name, instruction in (("ADCS", 0xE0B02001), ("SBCS", 0xE0D02001),
                                  ("RSCS", 0xE0F02001)):
            for a in edges:
                for b in edges:
                    for carry in (0, 1):
                        with self.subTest(op=name, a=a, b=b, carry=carry):
                            cpu = machine(instruction)  # Each writes r2 from r0 and r1.
                            cpu.c = bool(carry)
                            cpu.call(CODE_START, (a, b))
                            left, right = (b, a) if name == "RSCS" else (a, b)
                            if name == "ADCS":
                                unsigned = left + right + carry
                                total = signed(left) + signed(right) + carry
                                carry_out = unsigned > MASK
                            else:
                                unsigned = left - right - (1 - carry)
                                total = signed(left) - signed(right) - (1 - carry)
                                carry_out = unsigned >= 0
                            result = total & MASK
                            self.assertEqual(cpu.r[2], result)
                            self.assertEqual((cpu.n, cpu.z, cpu.c, cpu.v),
                                             (bool(result & SIGN), result == 0, carry_out,
                                              not -SIGN <= total < SIGN))

    def test_signed_overflow_and_conditional_execution(self):
        cpu = machine(
            0xE2900001,  # ADDS r0, r0, #1
            0x63A01009,  # MOVVS r1, #9
            0x73A01005,  # MOVVC r1, #5
        )
        cpu.call(CODE_START, (SIGN - 1,))
        self.assertTrue(cpu.v and cpu.n)
        self.assertEqual(cpu.r[:2], [SIGN, 9])
        cpu.call(CODE_START, (0,))
        self.assertFalse(cpu.v or cpu.n)
        self.assertEqual(cpu.r[:2], [1, 5])

    def test_immediate_shifts(self):
        cpu = machine(
            0xE1A01100,  # MOV r1, r0, LSL #2
            0xE1A020A0,  # MOV r2, r0, LSR #1
            0xE1A030E0,  # MOV r3, r0, ROR #1
            0xE1A04040,  # MOV r4, r0, ASR #32
        )
        cpu.call(CODE_START, (SIGN + 3,))
        self.assertEqual(cpu.r[1:5], [12, (SIGN >> 1) + 1, SIGN + (SIGN >> 1) + 1, MASK])

    def test_register_shift_amounts(self):
        # MOVS r2, r0, LSL r1. Only the low byte of r1 specifies the shift.
        for amount, value, carry in ((0, 3, True), (1, 6, False), (31, SIGN, True),
                                     (32, 0, True), (33, 0, False), (256, 3, True)):
            with self.subTest(amount=amount):
                cpu = machine(0xE1B02110)
                cpu.c = True
                cpu.call(CODE_START, (3, amount))
                self.assertEqual((cpu.r[2], cpu.c), (value, carry))

    def test_rotate_right_with_extend(self):
        cpu = machine(0xE1B00060)  # MOVS r0, r0, RRX
        cpu.c = True
        cpu.call(CODE_START, (6,))
        self.assertEqual(cpu.r[0], SIGN + 3)
        self.assertFalse(cpu.c)

    def test_wide_immediate_combination(self):
        cpu = machine(
            0xE3050678,  # MOVW r0, #0x5678
            0xE3410234,  # MOVT r0, #0x1234
        )
        self.assertEqual(cpu.call(CODE_START)[0], 0x12345678)

    def test_multiply_add_subtract(self):
        cpu = machine(
            0xE0230192,  # MLA r3, r2, r1, r0
            0xE0643192,  # MLS r4, r2, r1, r3
            0xE0050192,  # MUL r5, r2, r1
        )
        cpu.call(CODE_START, (5, 7, 3))
        self.assertEqual(cpu.r[3:6], [26, 5, 21])

    def test_multiply_add_updates_only_n_and_z(self):
        cpu = machine(0xE0330192)  # MLAS r3, r2, r1, r0
        cpu.c = cpu.v = True
        cpu.call(CODE_START, (MASK, 1, 1))
        self.assertEqual(cpu.r[3], 0)
        self.assertEqual((cpu.n, cpu.z, cpu.c, cpu.v), (False, True, True, True))

    def test_signed_halfword_multiply_accumulate_saturating_flag(self):
        cpu = machine(0xE1032180)  # SMLABB r3, r0, r1, r2
        cpu.call(CODE_START, (1, 1, SIGN - 1))
        self.assertEqual(cpu.r[3], SIGN)
        self.assertTrue(cpu.q)

    def test_invalid_arithmetic_registers_are_rejected(self):
        for instruction in (
            0xE16FFF10,  # CLZ with PC as destination
            0xE300F007,  # MOVW to PC
            0xE340F007,  # MOVT to PC
            0xE00F0190,  # MUL with PC as destination
            0xE023F192,  # MLA with PC as addend
            0xE063F192,  # MLS with PC as minuend
        ):
            with self.subTest(instruction=instruction), self.assertRaises(UnsupportedInstruction):
                machine(instruction).call(CODE_START)

    def test_pc_operand_is_two_instructions_ahead(self):
        cpu = machine(0xE28F0004)  # ADD r0, pc, #4
        self.assertEqual(cpu.call(CODE_START)[0], CODE_START + 12)

    def test_long_multiply_and_accumulate(self):
        for name, opcode, expected in (
            ("UMULL", 0xE0832190, MASK * 3),
            ("SMULL", 0xE0C32190, (1 << 64) - 3),
            ("UMLAL", 0xE0A32190, MASK * 3 + 4),
            ("SMLAL", 0xE0E32190, 1),
        ):
            with self.subTest(op=name):
                cpu = machine(opcode)  # r3:r2 from r0, r1
                cpu.call(CODE_START, (MASK, 3, 4, 0))
                self.assertEqual((cpu.r[3] << 32) | cpu.r[2], expected)

    def test_signed_and_unsigned_division(self):
        for opcode, a, b, expected in (
            (0xE710F110, -17, 3, -5),  # SDIV r0, r0, r1
            (0xE710F110, 17, -3, -5),
            (0xE710F110, -SIGN, -1, -SIGN),
            (0xE730F110, MASK, 2, MASK // 2),  # UDIV r0, r0, r1
            (0xE730F110, 15, 0, 0),
        ):
            with self.subTest(a=a, b=b):
                cpu = machine(opcode)
                self.assertEqual(cpu.call(CODE_START, (a & MASK, b & MASK))[0], expected & MASK)

    def test_saturation_flag_stays_set(self):
        cpu = machine(
            0xE6E80010,  # USAT r0, #8, r0
            0xE6E81011,  # USAT r1, #8, r1
        )
        cpu.call(CODE_START, (300, 11))
        self.assertEqual(cpu.r[:2], [255, 11])
        self.assertTrue(cpu.q)

    def test_division_preserves_aliased_input(self):
        cpu = machine(0xE711F110)  # SDIV r1, r0, r1
        cpu.call(CODE_START, ((-13) & MASK, 4))
        self.assertEqual(signed(cpu.r[1]), -3)

    def test_bitfields(self):
        cpu = machine(
            0xE7CF0411,  # BFI r0, r1, #8, #8
            0xE7E72450,  # UBFX r2, r0, #8, #8
            0xE7A73450,  # SBFX r3, r0, #8, #8
            0xE7CF041F,  # BFC r0, #8, #8
        )
        cpu.call(CODE_START, (7, 0xF2))
        self.assertEqual(cpu.r[0], 7)
        self.assertEqual(cpu.r[2], 242)
        self.assertEqual(signed(cpu.r[3]), -14)

    def test_reverse_and_count_leading_zeroes(self):
        cpu = machine(
            0xE6BF1F30,  # REV r1, r0
            0xE16F2F10,  # CLZ r2, r0
        )
        cpu.call(CODE_START, (0x1234,))
        self.assertEqual(cpu.r[1:3], [0x34120000, 19])

    def test_immediate_test_is_not_halfword_load(self):
        cpu = machine(
            0xE31000FD,  # TST r0, #253
            0x03A01001,  # MOVEQ r1, #1
        )
        cpu.call(CODE_START, (2,))
        self.assertEqual(cpu.r[1], 1)


class TestTransfers(unittest.TestCase):
    def test_byte_store_and_sign_extension(self):
        cpu = machine(
            0xE5C10000,  # STRB r0, [r1]
            0xE5D12000,  # LDRB r2, [r1]
            0xE1D130D0,  # LDRSB r3, [r1]
        )
        cpu.call(CODE_START, (0x1FE, RAM_START))
        self.assertEqual(cpu.r[2], 254)
        self.assertEqual(signed(cpu.r[3]), -2)

    def test_halfword_register_offset(self):
        cpu = machine(
            0xE18100B2,  # STRH r0, [r1, r2]
            0xE19130B2,  # LDRH r3, [r1, r2]
            0xE19140F2,  # LDRSH r4, [r1, r2]
        )
        cpu.call(CODE_START, (0xFF80, RAM_START, 2))
        self.assertEqual(cpu.r[3], 0xFF80)
        self.assertEqual(signed(cpu.r[4]), -128)
        self.assertEqual(cpu.bus.peek(RAM_START + 2, 2), bytes([128, 255]))

    def test_doubleword_round_trip(self):
        cpu = machine(
            0xE1C200F0,  # STRD r0, r1, [r2]
            0xE1C240D0,  # LDRD r4, r5, [r2]
        )
        cpu.call(CODE_START, (11, 22, RAM_START + 4))
        self.assertEqual(cpu.r[4:6], [11, 22])

    def test_doubleword_crossing_end_is_not_partially_stored(self):
        cpu = machine(0xE1C200F0)  # STRD r0, r1, [r2]
        with self.assertRaises(ExplicitFault):
            cpu.call(CODE_START, (11, 22, STACK_TOP - 4))
        self.assertEqual(cpu.bus.read_u32(STACK_TOP - 4), 0)

    def test_pre_and_post_index(self):
        cpu = machine(
            0xE5A10004,  # STR r0, [r1, #4]!
            0xE4912004,  # LDR r2, [r1], #4
        )
        cpu.call(CODE_START, (45, RAM_START))
        self.assertEqual(cpu.r[1:3], [RAM_START + 8, 45])
        self.assertEqual(cpu.bus.read_u32(RAM_START + 4), 45)

    def test_stack_writeback_on_return(self):
        cpu = machine(0xE8BD8001)  # POP {r0, pc}
        cpu.bus.write(STACK_TOP - 8, (21).to_bytes(4, "little") + STOP.to_bytes(4, "little"))
        self.assertEqual(cpu.call(CODE_START, sp=STACK_TOP - 8), (21, 1))
        self.assertEqual(cpu.r[13], STACK_TOP)

    def test_unaligned_word_read_is_rejected(self):
        cpu = machine(0xE5910000)  # LDR r0, [r1]
        with self.assertRaisesRegex(ExplicitFault, "unaligned-32"):
            cpu.call(CODE_START, (0, RAM_START + 2))

    def test_packed_halfword_requires_exact_permission(self):
        odd = RAM_START + 1
        for permission in (None, (CODE_START, odd, 2, True), (CODE_START + 4, odd, 2, False),
                           (CODE_START, odd + 2, 2, False), (CODE_START, odd, 4, False)):
            with self.subTest(permission=permission):
                cpu = machine(0xE1C100B0)  # STRH r0, [r1]
                if permission:
                    cpu.packed_access = {permission}
                with self.assertRaises(ExplicitFault):
                    cpu.call(CODE_START, (0x1234, odd))
                self.assertEqual(cpu.bus.read_u32(RAM_START), 0)
        cpu = machine(0xE1C100B0)
        cpu.packed_access = {(CODE_START, odd, 2, False)}
        cpu.call(CODE_START, (0x1234, odd))
        self.assertEqual(cpu.bus.read(RAM_START), bytes([0, 52, 18, 0]))

    def test_packed_write_probes_each_byte_first(self):
        cpu = machine(0xE1C100B0)  # STRH r0, [r1]
        cpu.packed_access = {(CODE_START, STACK_TOP - 1, 2, False)}
        with self.assertRaises(ExplicitFault):
            cpu.call(CODE_START, (0x1234, STACK_TOP - 1))
        self.assertEqual(cpu.bus.peek(STACK_TOP - 1, 1), bytes(1))

    def test_misaligned_branch_target(self):
        cpu = machine(0xE12FFF10)  # BX r0
        for offset in (1, 2, 3):
            with self.subTest(offset=offset), self.assertRaises(UnsupportedInstruction):
                cpu.call(CODE_START, (CODE_START + offset,))


class TestFloatingPoint(unittest.TestCase):
    def test_square_integer_in_single_precision(self):
        cpu = machine(
            0xEE000A10,  # VMOV s0, r0
            0xEEB80AC0,  # VCVT.F32.S32 s0, s0
            0xEE200A00,  # VMUL.F32 s0, s0, s0
            0xEEBD0AC0,  # VCVT.S32.F32 s0, s0
            0xEE100A10,  # VMOV r0, s0
        )
        self.assertEqual(cpu.call(CODE_START, ((-7) & MASK,))[0], 49)

    def test_double_precision_add_and_convert(self):
        cpu = machine(
            0xEEB70B00,  # VMOV.F64 d0, #1.0
            0xEE300B00,  # VADD.F64 d0, d0, d0
            0xEEBC0BC0,  # VCVT.U32.F64 s0, d0
            0xEE100A10,  # VMOV r0, s0
        )
        self.assertEqual(cpu.call(CODE_START)[0], 2)

    def test_vector_stack(self):
        cpu = machine(
            0xED2D0B02,  # VPUSH {d0}
            0xEEB70B00,  # VMOV.F64 d0, #1.0
            0xECBD0B02,  # VPOP {d0}
        )
        cpu.d = (123,) + cpu.d[1:]
        cpu.call(CODE_START)
        self.assertEqual((cpu.d[0], cpu.r[13]), (123, STACK_TOP))

    def test_zero_divisor_fault(self):
        cpu = machine(0xEE800A00)  # VDIV.F32 s0, s0, s0
        with self.assertRaisesRegex(UnsupportedInstruction, "zero divisor"):
            cpu.call(CODE_START)


if __name__ == "__main__":
    unittest.main()
