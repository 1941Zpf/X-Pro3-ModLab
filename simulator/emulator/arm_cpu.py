"""Small ARMv7-A (A32) interpreter for hand-written, in-memory examples.

Fetch, read and write permissions are checked separately. Unsupported
instructions raise UnsupportedInstruction. CPU.call stops on return or
raises Watchdog when the instruction budget is exhausted.
"""
import struct
from typing import List

from .memory import MemoryMap, ExplicitFault, STACK_TOP

STOP = 0xFFFFFFF0  # sentinel return address


class UnsupportedInstruction(Exception):
    def __init__(self, pc, word, reason="unsupported encoding"):
        self.pc, self.word, self.reason = pc, word, reason
        super().__init__(f"0x{pc:08X}: 0x{word:08X} {reason}")


class Watchdog(Exception):
    pass


def _rotr(v, n):
    n &= 31
    return ((v >> n) | (v << (32 - n))) & 0xFFFFFFFF if n else v


class CPU:
    def __init__(self, bus: MemoryMap):
        self.bus = bus
        self.r = [0] * 16
        self.n = self.z = self.c = self.v = False
        self.q = False
        # Immutable raw double-register bits can be shared by checkpoints.
        self.d = (0,) * 32
        self.trace: List[str] = []
        self.trace_limit = 64
        self._pc_written = False
        self._sh_carry = False
        self.packed_access = frozenset()  # (PC, effective address, width, load)

    # ---------- flag helpers ----------
    def _set_nz(self, res):
        self.n = bool(res >> 31)
        self.z = res == 0

    def _set_add_flags(self, a, b, res):
        self._set_nz(res)
        self.c = res < a  # unsigned carry out of bit 31 (a+b mod 2^32)
        va = a - (1 << 32) if a >> 31 else a
        vb = b - (1 << 32) if b >> 31 else b
        vr = res - (1 << 32) if res >> 31 else res
        self.v = (va + vb) != vr

    def _set_sub_flags(self, a, b, res):
        self._set_nz(res)
        self.c = a >= b  # no borrow
        va = a - (1 << 32) if a >> 31 else a
        vb = b - (1 << 32) if b >> 31 else b
        vr = res - (1 << 32) if res >> 31 else res
        self.v = (va - vb) != vr

    # ---------- operand2 ----------
    def _imm12(self, w):
        rot = ((w >> 8) & 0xF) * 2
        imm = w & 0xFF
        val = _rotr(imm, rot)
        self._sh_carry = bool((val >> 31) if rot else self.c)
        return val

    def _shift(self, w):
        """Register operand2 with shift; returns value, sets _sh_carry."""
        rm = w & 0xF
        val = self.r[rm]
        stype = (w >> 5) & 3
        if (w >> 4) & 1:
            # register-specified shift amount
            rs = self.r[(w >> 8) & 0xF] & 0xFF
            # Only the immediate form encodes #32 or RRX as zero.
            if not rs:
                self._sh_carry = self.c
                return val
        else:
            rs = (w >> 7) & 0x1F
        if stype == 0:      # LSL
            if rs == 0:
                self._sh_carry = self.c
            elif rs < 32:
                self._sh_carry = bool((val >> (32 - rs)) & 1)
                val = (val << rs) & 0xFFFFFFFF
            elif rs == 32:
                self._sh_carry = bool(val & 1)
                val = 0
            else:
                self._sh_carry = False
                val = 0
        elif stype == 1:    # LSR
            if rs == 0:
                rs = 32
            if rs < 32:
                self._sh_carry = bool((val >> (rs - 1)) & 1)
                val >>= rs
            else:
                self._sh_carry = bool(val >> 31) if rs == 32 else False
                val = 0
        elif stype == 2:    # ASR
            s = val - (1 << 32) if val >> 31 else val
            if rs == 0:
                rs = 32
            if rs < 32:
                self._sh_carry = bool((s >> (rs - 1)) & 1)
                r = s >> rs
            else:
                self._sh_carry = bool(val >> 31)
                r = -1 if s < 0 else 0
            val = r & 0xFFFFFFFF
        else:               # ROR/RRX
            if rs == 0:     # RRX
                new_c = bool(val & 1)
                val = (val >> 1) | (0x80000000 if self.c else 0)
                self._sh_carry = new_c
            else:
                rs &= 31
                if rs:
                    self._sh_carry = bool((val >> (rs - 1)) & 1)
                    val = _rotr(val, rs)
                else:
                    self._sh_carry = bool(val >> 31)
        return val

    def _operand2(self, w):
        return self._imm12(w) if (w >> 25) & 1 else self._shift(w)

    # ---------- main step ----------
    def step(self):
        pc = self.r[15]
        w = struct.unpack("<I", self.bus.read(pc, 4, kind="execute"))[0]
        if len(self.trace) < self.trace_limit:
            self.trace.append(f"0x{pc:08X} 0x{w:08X}")
        self.r[15] = (pc + 8) & 0xFFFFFFFF   # architectural PC value
        self._pc_written = False
        cond = w >> 28
        if cond == 15 and w in (0xF57FF05B, 0xF57FF05F):
            # DMB ISH / SY. Memory writes on the synchronous bus are already
            # ordered. A scheduling bus can observe the boundary explicitly.
            barrier = getattr(self.bus, "data_memory_barrier", None)
            if barrier is not None:
                barrier(pc, w & 15)
            self.r[15] = (pc + 4) & 0xFFFFFFFF
            return
        if cond == 15:
            raise UnsupportedInstruction(pc, w, "unknown unconditional instruction")
        if not self._cond(cond):
            self.r[15] = (pc + 4) & 0xFFFFFFFF
            return
        self._execute(pc, w)
        if not self._pc_written:   # PC untouched by this instruction
            self.r[15] = (pc + 4) & 0xFFFFFFFF

    def _cond(self, cond):
        # Avoid building a condition dictionary on every loop back-edge.
        if cond == 14: return True
        if cond == 0: return self.z
        if cond == 1: return not self.z
        if cond == 2: return self.c
        if cond == 3: return not self.c
        if cond == 4: return self.n
        if cond == 5: return not self.n
        if cond == 6: return self.v
        if cond == 7: return not self.v
        if cond == 8: return self.c and not self.z
        if cond == 9: return not self.c or self.z
        if cond == 10: return self.n == self.v
        if cond == 11: return self.n != self.v
        if cond == 12: return not self.z and self.n == self.v
        if cond == 13: return self.z or self.n != self.v
        raise ValueError("Unknown condition")

    def _execute(self, pc, w):
        # Decode unambiguous transfers and branches first. Media encodings
        # below share bit 4 of register offsets.
        op27_26 = (w >> 26) & 3
        if op27_26 == 2:
            if (w & 0x0E000000) == 0x08000000 and not (w & 0x02000000):  # LDM/STM (bit25=0)
                self._block_transfer(pc, w)
                return
            if (w >> 25) & 1:                                          # B/BL
                off = w & 0xFFFFFF
                if off & 0x800000: off -= 0x1000000
                target = (pc + 8 + (off << 2)) & 0xFFFFFFFF
                if (w >> 24) & 1:
                    self.r[14] = (pc + 4) & 0xFFFFFFFF
                self.r[15] = target
                self._pc_written = True
                return
            raise UnsupportedInstruction(pc, w, "branch-space extension")
        if op27_26 == 1 and (w & 0x02000010) != 0x02000010:
            self._ls_single(pc,w)
            return
        if (w & 0x0FFFFFFF) == 0x0320F000:  # architectural NOP
            return
        # Exclude special non-test encodings including MOVW, MOVT and MSR.
        if (w & 0x0E000000) == 0x02000000 and (w & 0x01900000) != 0x01000000:
            self._data_processing(w)
            return
        # VFP VPUSH / VPOP of D registers, little endian.
        transfer = w & 0x0FBF0F00
        if transfer in (0x0D2D0B00, 0x0CBD0B00):
            first = ((w >> 18) & 16) | ((w >> 12) & 15)
            words = w & 255
            count = words // 2
            if words & 1 or not 1 <= count <= 16 or first + count > 32:
                raise UnsupportedInstruction(pc, w, "invalid VFP stack register list")
            pop = transfer == 0x0CBD0B00
            length = words * 4
            sp = self.r[13]
            address = sp if pop else (sp - length) & 0xFFFFFFFF
            if address & 3:
                raise ExplicitFault("read" if pop else "write", address, length, "unaligned-32")
            fmt = f"<{count}Q"
            if pop:
                values = struct.unpack(fmt, self.bus.read(address, length))
                self.d = self.d[:first] + values + self.d[first + count:]
                self.r[13] = (sp + length) & 0xFFFFFFFF
            else:
                self.bus.write(address, struct.pack(fmt, *self.d[first:first + count]))
                self.r[13] = address
            return
        if (w & 0x0FFFFFF0) == 0x01A0F000:  # MOV PC, Rm (A32 only)
            rm = w & 15
            if rm==15 or self.r[rm] & 3:
                raise UnsupportedInstruction(pc,w,"unsupported MOV PC target")
            self.r[15] = self.r[rm]
            self._pc_written = True
            return
        if (w & 0x0FFF0FFF) == 0x010F0000:  # MRS, modeled APSR flags only
            rd = (w >> 12) & 15
            if rd == 15: raise UnsupportedInstruction(pc,w,"MRS to PC")
            self.r[rd] = sum(int(flag) << bit for bit,flag in
                             zip(range(31,26,-1),(self.n,self.z,self.c,self.v,self.q)))
            return
        if (w & 0x0FFFFFF0) == 0x0128F000:  # MSR APSR_nzcvq, Rm
            if (w & 15) == 15: raise UnsupportedInstruction(pc,w,"MSR from PC")
            self.n,self.z,self.c,self.v,self.q = (bool(self.r[w&15] & (1<<i)) for i in range(31,26,-1))
            return
        if (w & 0x0FF0F0F0) in (0x0710F010, 0x0730F010):  # SDIV / UDIV
            rd, rn, rm = (w >> 16) & 15, w & 15, (w >> 8) & 15
            if 15 in (rd, rn, rm):
                raise UnsupportedInstruction(pc, w, "division with PC")
            dividend, divisor = self.r[rn] & 0xFFFFFFFF, self.r[rm] & 0xFFFFFFFF
            # ARMv7-A integer division returns zero on division by zero.
            if divisor and not w & (1 << 21):
                # Truncate toward zero. Read both operands before overwriting
                # an aliased divisor.
                dividend, divisor = ((v ^ 0x80000000) - 0x80000000 for v in (dividend, divisor))
                quotient = abs(dividend) // abs(divisor)
                self.r[rd] = (-quotient if (dividend < 0) != (divisor < 0) else quotient) & 0xFFFFFFFF
            else:
                self.r[rd] = dividend // divisor if divisor else 0
            return
        if (w & 0x0FE00030) == 0x06E00010:  # USAT, immediate LSL / ASR
            rd, rn = (w >> 12) & 15, w & 15
            if 15 in (rd, rn):
                raise UnsupportedInstruction(pc, w, "saturation with PC")
            shift, width = (w >> 7) & 31, (w >> 16) & 31
            raw = self.r[rn]
            if w & 64:
                value = ((raw ^ 0x80000000) - 0x80000000) >> (shift or 32)
            else:
                bits = (raw << shift) & 0xFFFFFFFF
                value = (bits ^ 0x80000000) - 0x80000000
            result = min(max(value, 0), (1 << width) - 1)
            self.q = self.q or result != value
            self.r[rd] = result
            return
        if (w & 0x0FE00070) == 0x07C00010:  # BFI / BFC
            rd, rn = (w >> 12) & 15, w & 15
            lo, hi = (w >> 7) & 31, (w >> 16) & 31
            if rd == 15 or hi < lo:
                raise UnsupportedInstruction(pc, w, "invalid bitfield insert")
            mask = (1 << (hi+1)) - (1 << lo)
            value = 0 if rn == 15 else self.r[rn]
            self.r[rd] = (self.r[rd] & ~mask) | ((value << lo) & mask)
            return
        if (w & 0x0FE00070) in (0x07A00050, 0x07E00050):  # SBFX / UBFX
            rd, rn = (w >> 12) & 15, w & 15
            lo, width = (w >> 7) & 31, ((w >> 16) & 31) + 1
            if 15 in (rd, rn) or lo+width > 32:
                raise UnsupportedInstruction(pc, w, "invalid bitfield extract")
            bits = (self.r[rn] >> lo) & ((1 << width) - 1)
            if not w & (1 << 22) and bits & (1 << (width-1)):
                bits -= 1 << width
            self.r[rd] = bits & 0xFFFFFFFF
            return
        if (w & 0x0FFF0FF0) == 0x06BF0F30:  # REV
            rd, rm = (w >> 12) & 15, w & 15
            if 15 in (rd, rm):
                raise UnsupportedInstruction(pc, w, "byte reverse with PC")
            self.r[rd] = int.from_bytes(self.r[rm].to_bytes(4, "little"), "big")
            return
        if (w & 0x0FFF0FF0) == 0x016F0F10:  # CLZ
            rd, rm = (w >> 12) & 15, w & 15
            if 15 in (rd, rm):
                raise UnsupportedInstruction(pc, w, "CLZ with PC")
            self.r[rd] = 32 - self.r[rm].bit_length()
            return
        # SXTAH / UXTAH / UXTAB, no rotation. Rn=15 selects plain extend below.
        if (w & 0x0FF00FF0) in (0x06B00070, 0x06F00070, 0x06E00070) and ((w >> 16) & 15) != 15:
            rd, rn, rm = (w >> 12) & 15, (w >> 16) & 15, w & 15
            if 15 in (rd, rm):
                raise UnsupportedInstruction(pc, w, "extend and add with PC")
            delta = self.r[rm] & (0xFFFF if w & (1 << 20) else 0xFF)
            if not w & (1 << 22) and delta & 0x8000:
                delta -= 0x10000
            self.r[rd] = (self.r[rn] + delta) & 0xFFFFFFFF
            return
        # A32 SXTB/SXTH/UXTB/UXTH without rotation.
        if (w & 0x0FFF0FF0) in (0x06AF0070, 0x06BF0070, 0x06EF0070, 0x06FF0070):
            rd, rm = (w >> 12) & 15, w & 15
            if 15 in (rd, rm):
                raise UnsupportedInstruction(pc, w, "extend with PC")
            mask = 0xFFFF if w & (1 << 20) else 0xFF
            value = self.r[rm] & mask
            if not w & (1 << 22) and value > mask//2:
                value |= 0xFFFFFFFF ^ mask
            self.r[rd] = value
            return
        if op27_26 == 0:
            if (w & 0x0FF00000) in (0x03000000, 0x03400000):  # MOVW / MOVT
                rd = (w >> 12) & 0xF
                if rd == 15:
                    raise UnsupportedInstruction(pc, w, "wide immediate to PC")
                imm = (((w >> 16) & 0xF) << 12) | (w & 0xFFF)
                self.r[rd] = (self.r[rd] & 0xFFFF) | (imm << 16) if w & (1 << 22) else imm
                return
            if (w & 0x0FFFFFF0) in (0x012FFF10, 0x012FFF30):         # BX / BLX
                target = self.r[w & 0xF]
                if target & 3: raise UnsupportedInstruction(pc, w, "unaligned A32 branch")
                if w & 0x20: self.r[14] = pc + 4
                self.r[15] = target & 0xFFFFFFFE
                self._pc_written = True
                return
            accumulate_half = (w & 0x0FF00090) == 0x01000080  # SMLAxy
            if accumulate_half or (w & 0x0FF0F090) == 0x01600080:  # SMULxy
                rd, rn, rm = (w >> 16) & 15, (w >> 8) & 15, w & 15
                if 15 in (rd, rn, rm):
                    raise UnsupportedInstruction(pc, w, "signed halfword multiply with PC")
                a = (self.r[rm] >> (16 if w & 32 else 0)) & 0xFFFF
                b = (self.r[rn] >> (16 if w & 64 else 0)) & 0xFFFF
                result = ((a ^ 0x8000) - 0x8000) * ((b ^ 0x8000) - 0x8000)
                if accumulate_half:
                    ra = (w >> 12) & 15
                    if ra == 15:
                        raise UnsupportedInstruction(pc, w, "signed halfword accumulate with PC")
                    result += (self.r[ra] ^ 0x80000000) - 0x80000000
                    if not -(1 << 31) <= result < (1 << 31):
                        self.q = True
                self.r[rd] = result & 0xFFFFFFFF
                return
            if (w & 0x0FE000F0) == 0x00000090:                        # MUL
                rd, rn, rm = (w >> 16) & 0xF, (w >> 8) & 0xF, w & 0xF
                if 15 in (rd, rn, rm) or w & 0xF000:
                    raise UnsupportedInstruction(pc, w, "invalid multiply registers")
                self.r[rd] = (self.r[rn] * self.r[rm]) & 0xFFFFFFFF
                if self._should_set_flags(w): self._set_nz(self.r[rd])
                return
            if (w & 0x0F9000F0) == 0x00800090:  # UMULL / SMULL / UMLAL / SMLAL, S=0
                hi, lo = (w >> 16) & 15, (w >> 12) & 15
                if hi == lo or 15 in (hi, lo, (w >> 8) & 15, w & 15):
                    raise UnsupportedInstruction(pc, w, "invalid long multiply")
                a,b = self.r[w & 15],self.r[(w >> 8) & 15]
                if w & 0x00400000:
                    a = a-0x100000000 if a & 0x80000000 else a
                    b = b-0x100000000 if b & 0x80000000 else b
                result = a * b
                if w & (1 << 21):
                    result += (self.r[hi] << 32) | self.r[lo]
                result &= 0xFFFFFFFFFFFFFFFF
                self.r[lo], self.r[hi] = result & 0xFFFFFFFF, result >> 32
                return
            if (w & 0x0FE000F0) == 0x00200090:                        # MLA
                # Rd=[19:16], addend Ra=[15:12], mult1 Rn=[11:8], mult2 Rm=[3:0]
                rd, ra, rn, rm = (w >> 16) & 0xF, (w >> 12) & 0xF, (w >> 8) & 0xF, w & 0xF
                if 15 in (rd, ra, rn, rm):
                    raise UnsupportedInstruction(pc, w, "multiply-add with PC")
                self.r[rd] = (self.r[ra] + self.r[rn] * self.r[rm]) & 0xFFFFFFFF
                if self._should_set_flags(w):
                    self._set_nz(self.r[rd])
                return
            if (w & 0x0FF000F0) == 0x00600090:                        # MLS
                rd, ra, rn, rm = (w >> 16) & 0xF, (w >> 12) & 0xF, (w >> 8) & 0xF, w & 0xF
                if 15 in (rd, ra, rn, rm):
                    raise UnsupportedInstruction(pc, w, "multiply-subtract with PC")
                self.r[rd] = (self.r[ra] - self.r[rn] * self.r[rm]) & 0xFFFFFFFF
                return
            if (w & 0x0E0000F0)==0x00000090:
                raise UnsupportedInstruction(pc,w,"unsupported multiply or synchronization form")
            # halfword/doubleword extension loads share the 00x encoding
            # space, but only in the REGISTER-operand form (bit25=0).
            # Immediate-operand data processing (bit25=1) must not match,
            # even when rotate/imm8 bits look like 1011/1101/1111.
            if ((w >> 25) & 1) == 0 and ((w >> 4) & 0xF) in (0xB, 0xD, 0xF):
                self._ls_single(pc, w)
                return
            # everything else in the 00x encoding space is data processing
            # (multiplies / BX / MOVW / MOVT were handled above)
            self._data_processing(w)
            return
        if op27_26 == 1:
            raise UnsupportedInstruction(pc, w, "unsupported media instruction")
        if w & 0x0FB00FF0 == 0x0EB00B00:  # VMOV.F64 Dd, #imm8
            dest = ((w >> 18) & 16) | ((w >> 12) & 15)
            imm = ((w >> 12) & 0xF0) | (w & 15)
            exponent = 0x3FC if imm & 64 else 0x400
            bits = ((imm & 128) << 56) | (exponent << 52) | ((imm & 63) << 48)
            self.d = self.d[:dest] + (bits,) + self.d[dest+1:]
            return
        if (w >> 8) & 15 == 11 or w & 0x0FBF0FD0 == 0x0EB70AC0:
            self._vfp_double(pc, w)
            return
        if (w >> 8) & 15 == 10:
            self._vfp_single(pc, w)
            return
        raise UnsupportedInstruction(pc, w, "coprocessor/media")

    def _s_bits(self, index):
        return (self.d[index // 2] >> (32 * (index & 1))) & 0xFFFFFFFF

    def _set_s_bits(self, index, bits):
        reg, shift = index // 2, 32 * (index & 1)
        value = (self.d[reg] & ~(0xFFFFFFFF << shift)) | ((bits & 0xFFFFFFFF) << shift)
        self.d = self.d[:reg] + (value,) + self.d[reg + 1:]

    def _vfp_double(self, pc, w):
        """Finite scalar conversions and addition."""
        dd = ((w >> 18) & 16) | ((w >> 12) & 15)
        dn = ((w >> 3) & 16) | ((w >> 16) & 15)
        dm = ((w >> 1) & 16) | (w & 15)
        sd = ((w >> 11) & 30) | ((w >> 22) & 1)
        sm = ((w & 15) << 1) | ((w >> 5) & 1)

        def put(reg, bits):
            self.d = self.d[:reg] + (bits,) + self.d[reg + 1:]

        if w & 0x0F300F00 == 0x0D000B00:  # VSTR Dd, [Rn, +/-imm]
            base = (w >> 16) & 15
            if base==15:
                raise UnsupportedInstruction(pc,w,"VSTR with PC")
            delta = (w & 255)*(4 if w & (1 << 23) else -4)
            addr = (self.r[base]+delta) & 0xFFFFFFFF
            if addr & 3:
                raise ExplicitFault("write",addr,8,"unaligned-32")
            self.bus.write(addr,self.d[dd].to_bytes(8,'little'))
            return

        def scalar(bits, width):
            fmt, shift, mask = ('<d',52,2047) if width==64 else ('<f',23,255)
            if bits & ((1 << (width-1))-1) and (bits >> shift) & mask in (0,mask):
                raise UnsupportedInstruction(pc, w, "unsupported VFP exponent")
            return struct.unpack(fmt,bits.to_bytes(width//8,'little'))[0]

        if w & 0x0FE00FD0 == 0x0C400B10:  # VMOV Dm and two core registers
            lo,hi = (w >> 12) & 15, (w >> 16) & 15
            if 15 in (lo,hi) or (lo==hi and w & (1 << 20)):
                raise UnsupportedInstruction(pc,w,"invalid VFP transfer registers")
            if w & (1 << 20):
                self.r[lo],self.r[hi] = self.d[dm] & 0xFFFFFFFF,self.d[dm] >> 32
            else:
                put(dm,self.r[lo] | (self.r[hi] << 32))
            return
        convert = w & 0x0FBF0FD0
        if convert==0x0EB80BC0:  # VCVT.F64.S32
            raw = self._s_bits(sm)
            result = float(raw-(1 << 32) if raw >> 31 else raw)
        elif convert==0x0EB70AC0:  # VCVT.F64.F32
            result = scalar(self._s_bits(sm),32)
        elif convert==0x0EB70BC0:  # VCVT.F32.F64
            value = scalar(self.d[dm],64)
            if value and not 2.0**-126 <= abs(value) <= (2.0-2.0**-23)*2.0**127:
                raise UnsupportedInstruction(pc,w,"VFP single result out of range")
            self._set_s_bits(sd,int.from_bytes(struct.pack('<f',value),'little'))
            return
        elif convert==0x0EBC0BC0:  # VCVT.U32.F64, toward zero
            value = int(scalar(self.d[dm],64))
            if not 0<=value<1<<32:
                raise UnsupportedInstruction(pc,w,"VFP integer overflow")
            self._set_s_bits(sd,value)
            return
        elif w & 0x0FB00F50 == 0x0E300B00:  # VADD.F64
            result = scalar(self.d[dn],64)+scalar(self.d[dm],64)
        else:
            raise UnsupportedInstruction(pc,w,"unknown VFP double instruction")
        bits = int.from_bytes(struct.pack('<d',result),'little')
        scalar(bits,64)
        put(dd,bits)

    def _vfp_single(self, pc, w):
        """A32 scalar operations, finite normal values and signed zero.

        Round to binary32 at each result. No FPSCR emulation or FP exceptions.
        Reject operands that would depend on exceptional or denormal handling.
        """
        d = ((w >> 11) & 30) | ((w >> 22) & 1)
        n = ((w >> 15) & 30) | ((w >> 7) & 1)
        m = ((w & 15) << 1) | ((w >> 5) & 1)
        if w & 0x0F300F00 == 0x0D000A00:  # VSTR Sd, [Rn, +/-imm]
            base = (w >> 16) & 15
            if base==15:
                raise UnsupportedInstruction(pc,w,"VSTR with PC")
            delta = (w & 255)*(4 if w & (1 << 23) else -4)
            addr = (self.r[base]+delta) & 0xFFFFFFFF
            if addr & 3:
                raise ExplicitFault("write",addr,4,"unaligned-32")
            self.bus.write(addr,self._s_bits(d).to_bytes(4,'little'))
            return
        if w & 0x0FE00F7F == 0x0E000A10:  # VMOV Rt, Sn or Sn, Rt
            rt = (w >> 12) & 15
            if rt == 15:
                raise UnsupportedInstruction(pc, w, "VMOV with PC")
            if w & (1 << 20):
                self.r[rt] = self._s_bits(n)
            else:
                self._set_s_bits(n, self.r[rt])
            return
        if w & 0x0F3F0F00 == 0x0D1F0A00:  # VLDR Sd, [pc, +/-imm]
            offset = (w & 255) * (4 if w & (1 << 23) else -4)
            self._set_s_bits(d, self.bus.read_u32((pc + 8 + offset) & 0xFFFFFFFF))
            return
        if w & 0x0FB00FF0 == 0x0EB00A00:  # VMOV.F32 immediate
            imm = ((w >> 12) & 0xF0) | (w & 15)
            exp = 0x3E000000 if imm & 64 else 0x40000000
            self._set_s_bits(d, ((imm & 128) << 24) | exp | ((imm & 63) << 19))
            return

        def scalar(index):
            bits = self._s_bits(index)
            if bits & 0x7FFFFFFF and (bits >> 23) & 255 in (0, 255):
                raise UnsupportedInstruction(pc, w, "unsupported VFP operand")
            return struct.unpack('<f', struct.pack('<I', bits))[0]

        convert = w & 0x0FBF0FD0
        operation = w & 0x0FB00F50
        if convert in (0x0EBD0AC0, 0x0EBC0AC0):  # VCVT.{S,U}32.F32, toward zero
            integer = int(scalar(m))
            low = -(1 << 31) if convert == 0x0EBD0AC0 else 0
            if not low <= integer < low + (1 << 32):
                raise UnsupportedInstruction(pc, w, "VFP integer overflow")
            self._set_s_bits(d, integer)
            return
        if convert == 0x0EB80A40:  # VCVT.F32.U32
            result = float(self._s_bits(m))
        elif convert == 0x0EB80AC0:  # VCVT.F32.S32
            raw = self._s_bits(m)
            result = float(raw - (1 << 32) if raw >> 31 else raw)
        elif operation == 0x0E800A00:  # VDIV.F32
            divisor = scalar(m)
            if divisor == 0:
                raise UnsupportedInstruction(pc, w, "VFP zero divisor")
            result = scalar(n) / divisor
        elif operation in (0x0E200A00, 0x0E200A40):  # VMUL.F32 / VNMUL.F32
            result = scalar(n) * scalar(m)
            if w & 64:
                result = -result
        else:
            raise UnsupportedInstruction(pc, w, "unknown VFP scalar instruction")
        if result and not 2.0 ** -126 <= abs(result) < (2.0 - 2.0 ** -24) * 2.0 ** 127:
            raise UnsupportedInstruction(pc, w, "VFP result out of range")
        self._set_s_bits(d, struct.unpack('<I', struct.pack('<f', result))[0])

    @staticmethod
    def _should_set_flags(w):
        return bool((w >> 20) & 1)

    def _data_processing(self, w):
        opcode = (w >> 21) & 0xF
        rn = self.r[(w >> 16) & 0xF]
        rd = (w >> 12) & 0xF
        op2 = self._operand2(w)
        s = self._should_set_flags(w)

        if opcode == 0x0: res = rn & op2
        elif opcode == 0x1: res = rn ^ op2
        elif opcode == 0x2: res = (rn - op2) & 0xFFFFFFFF
        elif opcode == 0x3: res = (op2 - rn) & 0xFFFFFFFF
        elif opcode == 0x4: res = (rn + op2) & 0xFFFFFFFF
        elif opcode == 0x5:
            res = (rn + op2 + (1 if self.c else 0)) & 0xFFFFFFFF
        elif opcode == 0x6:
            res = (rn - op2 - (0 if self.c else 1)) & 0xFFFFFFFF
        elif opcode == 0x7:
            res = (op2 - rn - (0 if self.c else 1)) & 0xFFFFFFFF
        elif opcode in (0x8, 0x9):  # TST/TEQ
            res = rn & op2 if opcode == 8 else rn ^ op2
            if not s:
                raise UnsupportedInstruction(self.r[15]-8, w, "non-test encoding")
            self._set_nz(res)
            self.c = self._sh_carry
            return
        elif opcode in (0xA, 0xB):  # CMP/CMN
            if not s:
                raise UnsupportedInstruction(self.r[15]-8, w, "non-compare encoding")
            if opcode == 0xA:
                res = (rn - op2) & 0xFFFFFFFF
                if s: self._set_sub_flags(rn, op2, res)
            else:
                res = (rn + op2) & 0xFFFFFFFF
                if s: self._set_add_flags(rn, op2, res)
            return
        elif opcode == 0xC: res = rn | op2
        elif opcode == 0xD: res = op2
        elif opcode == 0xE: res = rn & ~op2 & 0xFFFFFFFF
        elif opcode == 0xF: res = ~op2 & 0xFFFFFFFF
        else: res = 0
        if s:
            if opcode in (0x2, 0xA): self._set_sub_flags(rn, op2, res)
            elif opcode in (0x3,): self._set_sub_flags(op2, rn, res)
            elif opcode in (0x4, 0xB): self._set_add_flags(rn, op2, res)
            elif opcode in (5, 6, 7):
                # ADC, SBC and RSC use AddWithCarry. C and V both depend on
                # the input carry, including signed overflows at MIN/MAX.
                left, right = (op2, rn) if opcode == 7 else (rn, op2)
                if opcode != 5:
                    right ^= 0xFFFFFFFF
                self._set_nz(res)
                self.c = left + right + int(self.c) > 0xFFFFFFFF
                self.v = bool((left ^ res) & (right ^ res) & 0x80000000)
            else:
                self._set_nz(res); self.c = self._sh_carry
        if rd != 15:
            self.r[rd] = res
        else:
            raise UnsupportedInstruction(self.r[15]-8, w, "dp-to-pc unsupported")

    def _ls_single(self, pc, w):
        p = (w >> 24) & 1; u = (w >> 23) & 1; b = (w >> 22) & 1
        wl = (w >> 21) & 1; load = (w >> 20) & 1
        rn = (w >> 16) & 0xF; rd = (w >> 12) & 0xF
        # halfword / doubleword extension space (bits 7:4)
        ext = (w >> 4) & 0xF
        half = False
        signed = False
        double = False
        if (w & 0x0E000000) == 0 and ext in (0xB, 0xD, 0xF):
            if (w >> 22) & 1:  # immediate offset variant
                off = (((w >> 8) & 0xF) << 4) | (w & 0xF)
            else:              # register offset variant
                off = self.r[w & 0xF]
            # With bit 20 clear, D/F encode LDRD/STRD. With it set they
            # select LDRSB/LDRSH, which transfer just one signed scalar.
            double = ext in (0xD, 0xF) and not load
            if double:
                load = ext == 0xD
                if rd & 1 or rd == 14 or (not p and wl):
                    raise UnsupportedInstruction(pc, w, "invalid doubleword encoding")
                if (not p or wl) and rn in (rd, rd + 1, 15):
                    raise UnsupportedInstruction(pc, w, "invalid doubleword writeback")
                if not b:  # bit 22 selects the offset form in this space
                    rm = w & 15
                    if w & 0xF00 or rm == 15 or (load and rm in (rd, rd + 1)):
                        raise UnsupportedInstruction(pc, w, "invalid doubleword offset")
            else:
                half = ext != 0xD
                signed = ext != 0xB
                b = not half
        elif (w >> 25) & 1 == 0:
            off = w & 0xFFF
        else:
            off = self._shift(w)
        base = self.r[rn]
        addr = (base + off if u else base - off) & 0xFFFFFFFF
        eff = base if not p else addr
        if double:
            # A32 permits word alignment. Check the entire pair through the
            # bus in one access so a region fault cannot leave a partial store.
            if eff & 3:
                raise ExplicitFault("read" if load else "write", eff, 8, "unaligned-32")
            if load:
                self.r[rd], self.r[rd + 1] = struct.unpack("<II", self.bus.read(eff, 8))
            else:
                self.bus.write(eff, struct.pack("<II", self.r[rd], self.r[rd + 1]))
        elif load:
            if b:
                val = self.bus.read(eff, 1)[0]
                if signed and val & 0x80:
                    val |= 0xFFFFFF00
            elif half:
                if eff % 2 and (pc,eff,2,True) not in self.packed_access:
                    raise ExplicitFault("read", eff, 2, "unaligned-16")
                val = struct.unpack("<H", self.bus.read(eff, 2))[0]
                if signed and val & 0x8000:
                    val |= 0xFFFF0000
            else:
                if eff % 4:
                    if eff % 2 or (pc,eff,4,True) not in self.packed_access:
                        raise ExplicitFault("read", eff, 4, "unaligned-32")
                    val = struct.unpack("<I", self.bus.read(eff,2)+self.bus.read(eff+2,2))[0]
                else:
                    val = struct.unpack("<I", self.bus.read(eff, 4))[0]
            if rd == 15:  # LDR-to-PC: computed branch (jump tables)
                if val & 3:
                    raise UnsupportedInstruction(pc, w, "unaligned A32 jump")
                self.r[15] = val & 0xFFFFFFFE
                self._pc_written = True
            else:
                self.r[rd] = val
        else:
            if b:
                self.bus.write(eff, bytes([self.r[rd] & 0xFF]))
            elif half:
                data = struct.pack("<H", self.r[rd] & 0xFFFF)
                if eff % 2:
                    if (pc,eff,2,False) not in self.packed_access:
                        raise ExplicitFault("write", eff, 2, "unaligned-16")
                    for offset in (0,1):
                        self.bus.read(eff+offset,1,kind='write')
                    for offset in (0,1):
                        self.bus.write(eff+offset,data[offset:offset+1])
                else:
                    self.bus.write(eff,data)
            else:
                data = struct.pack("<I", self.r[rd])
                if eff % 4:
                    if (pc,eff,4,False) not in self.packed_access:
                        raise ExplicitFault("write", eff, 4, "unaligned-32")
                    unit = 1 if eff%2 else 2
                    for offset in range(0,4,unit):
                        self.bus.read(eff+offset,unit,kind='write')
                    for offset in range(0,4,unit):
                        self.bus.write(eff+offset,data[offset:offset+unit])
                else:
                    self.bus.write(eff,data)
        if not p or wl:
            self.r[rn] = addr

    def _block_transfer(self, pc, w):
        p = (w >> 24) & 1; u = (w >> 23) & 1; s = (w >> 22) & 1
        wl = (w >> 21) & 1; load = (w >> 20) & 1
        rn = (w >> 16) & 0xF
        reglist = w & 0xFFFF
        if s or not reglist or rn == 15:
            raise UnsupportedInstruction(pc, w, "invalid block transfer")
        count = bin(reglist).count("1")
        base = self.r[rn]
        if u and not p:      start = base                # IA
        elif u and p:        start = base + 4            # IB
        elif (not u) and (not p): start = base - 4 * (count - 1)  # DA
        else:                start = base - 4 * count    # DB (PUSH)
        cur = start & 0xFFFFFFFF
        for i in range(16):
            if not (reglist >> i) & 1: continue
            if load:
                self.r[i] = struct.unpack("<I", self.bus.read(cur, 4))[0]
            else:
                self.bus.write(cur, struct.pack("<I", self.r[i]))
            cur += 4
        if wl:
            self.r[rn] = (base + 4 * count) & 0xFFFFFFFF if u else (base - 4 * count) & 0xFFFFFFFF
        if load and (reglist & 0x8000):
            pc_val = self.r[15]
            if pc_val & 3: raise UnsupportedInstruction(pc, w, "unaligned A32 return")
            self.r[15] = pc_val & 0xFFFFFFFE
            self._pc_written = True

    # ---------- harness ----------
    def call(self, entry: int, args=(), sp: int = STACK_TOP, budget: int = 200000):
        """Call a word-aligned entry with up to four unsigned register arguments."""
        if type(budget) is not int or budget < 1:
            raise ValueError("Expected a positive instruction budget")
        if not isinstance(args, (list, tuple)) or len(args) > 4:
            raise ValueError("Expected up to four register arguments")
        if any(type(x) is not int or not 0 <= x < (1 << 32) for x in (entry, sp, *args)):
            raise ValueError("Expected unsigned 32-bit register values")
        if entry == STOP or entry % 4 or sp % 4:
            raise ValueError("Invalid entry or stack alignment")
        self.r[15] = entry
        self.r[13] = sp
        self.r[14] = STOP
        for i, a in enumerate(args):
            self.r[i] = a
        executed = 0
        while True:
            if self.r[15] == STOP:
                return self.r[0], executed
            if executed >= budget:
                raise Watchdog(f"budget exhausted at pc=0x{self.r[15]:08X}")
            self.step()
            executed += 1
