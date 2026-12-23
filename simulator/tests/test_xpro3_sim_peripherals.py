"""Virtual register tests using a blank RAM and synthetic values."""

from dataclasses import replace
import unittest

from emulator.memory import ExplicitFault, Region
from emulator.xpro3_sim.debugger import Ram
from emulator.xpro3_sim.peripherals import Bus, DebugPort, Device, ReadyTimer, Register


BASE = 0x1000
LAST_BYTE = (1 << 32) - 1


class PeripheralTests(unittest.TestCase):
    def test_exact_mapping_permissions_and_reserved_bits(self):
        bus = Bus()
        self.assertFalse(bus.handles(BASE, 4))
        bus.attach(BASE, Device((Register(0, reset=0xA0, mask=15),
                                 Register(4, 2, "r", reset=513), Register(6, 1, "w"))))
        for addr, width in ((BASE, 4), (BASE + 4, 2), (BASE + 6, 1)):
            self.assertTrue(bus.handles(addr, width))
        for addr, width in ((BASE, 1), (BASE + 1, 4), (BASE + 6, True), (BASE + 7, 1), (-1, 1)):
            self.assertFalse(bus.handles(addr, width))
        bus.write(BASE, 4, 5)
        self.assertEqual(bus.read(BASE, 4), 0xA5)
        self.assertEqual(bus.read(BASE + 4, 2), 513)
        bus.write(BASE + 6, 1, 255)
        saved = bus.snapshot()
        for operation, args in (
            (bus.read, (BASE, 2)), (bus.read, (BASE + 6, 1)), (bus.read, (BASE + 7, 1)),
            (bus.write, (BASE, 4, 16)), (bus.write, (BASE + 4, 2, 1)),
            (bus.write, (BASE + 6, 1, 256)), (bus.write, (BASE, 4, -1)),
            (bus.write, (BASE, 4, True)), (bus.validate, ("execute", BASE, 4)),
        ):
            with self.assertRaises(ExplicitFault):
                operation(*args)
            self.assertIs(bus.snapshot(), saved)

    def test_attachment_is_sparse_bounded_and_atomic(self):
        bus = Bus()
        bus.attach(BASE, ReadyTimer(), irq=5)
        saved = bus.snapshot()
        for base, device, irq in (
            (BASE + 1, Device((Register(0, 1),)), None),
            (BASE + 16, Device((Register(0), Register(2, 2))), None),
            (BASE + 9, ReadyTimer(), None),
            (BASE + 16, ReadyTimer(), 5),
            (BASE + 16, Device((Register(0, 1),), ready=(0, 256)), 6),
            (LAST_BYTE - 3, ReadyTimer(), None),
            (0, Device(tuple(Register(i, 1) for i in range(257))), None),
        ):
            with self.assertRaises(ValueError):
                bus.attach(base, device, irq=irq)
            self.assertIs(bus.snapshot(), saved)
        bus.attach(LAST_BYTE, Device((Register(0, 1, reset=123),)))
        self.assertEqual(bus.read(LAST_BYTE, 1), 123)
        bus.detach(BASE)
        self.assertFalse(bus.handles(BASE, 4))
        self.assertEqual(bus.read(LAST_BYTE, 1), 123)
        with self.assertRaises(ValueError):
            bus.restore(saved)

    def test_timer_ready_ack_and_checkpoint_replay(self):
        bus = Bus()
        timer = ReadyTimer(delay=3)
        other = BASE + 32
        bus.attach(BASE, timer, irq=9)
        bus.attach(other, timer, irq=2)
        bus.write(other, 4, 2)
        for addr in (BASE, other):
            bus.write(addr + timer.COMMAND, 1, timer.START)
        self.assertEqual(bus.tick(1), ())
        self.assertEqual(bus.peek(BASE + timer.LEFT, 2), 2)
        self.assertEqual(bus.peek(other + timer.LEFT, 2), 1)
        mid = bus.snapshot()
        for addr, width, value in ((BASE, 4, 5), (BASE + 4, 1, 1), (BASE + 4, 1, 2)):
            with self.assertRaises(ExplicitFault):
                bus.write(addr, width, value)
            self.assertIs(bus.snapshot(), mid)
        self.assertEqual(bus.tick(1), (2,))
        self.assertEqual(bus.tick(1), (2, 9))
        self.assertEqual(bus.read(BASE + timer.STATUS, 1), timer.READY)
        self.assertEqual(bus.tick(0), (2, 9))
        bus.write(BASE + timer.COMMAND, 1, timer.ACK)
        self.assertEqual(bus.ready_irqs, (2,))
        self.assertEqual(bus.peek(BASE + timer.STATUS, 1), 0)
        bus.restore(mid)
        self.assertEqual((bus.now, bus.ready_irqs), (1, ()))
        self.assertEqual(bus.tick(2), (2, 9))
        self.assertEqual(bus.peek(BASE + timer.LEFT, 2), 0)
        bus.detach(other)
        self.assertEqual(bus.ready_irqs, (9,))

    def test_read_to_clear_and_side_effect_free_inspection(self):
        scratch = []

        def clear(r, offset):
            r[offset] = 0
            scratch.append(r)

        bus = Bus(trace_limit=0)
        bus.attach(BASE, Device((Register(0, 2, "r", 7),), on_read=clear, ready=(0, 1)), irq=4)
        bus.set_watch([(BASE + 1, 1, "read")])
        prior = bus.snapshot()
        self.assertEqual(bus.peek(BASE, 2), 7)
        bus.validate("read", BASE, 2)
        self.assertIs(bus.snapshot(), prior)
        self.assertEqual(scratch, [])
        self.assertEqual(bus.read(BASE, 2), 7)
        scratch[0][0] = 33
        self.assertEqual(bus.peek(BASE, 2), 0)
        self.assertEqual((bus.touched, bus.ready_irqs), ((), ()))
        self.assertEqual(bus.hit, ("read", BASE, 2, 7, 0))
        bus.restore(prior)
        self.assertEqual(bus.ready_irqs, (4,))
        self.assertIsNone(bus.hit)

    def test_hook_faults_and_atomic_multi_device_tick(self):
        def fail(r, arg):
            r[0] = 123
            raise RuntimeError("failed update")

        def overflow(r, offset):
            r[offset] = 256

        bus = Bus()
        bus.attach(BASE, ReadyTimer(delay=1), irq=1)
        bus.attach(BASE + 16, Device((Register(0, 1),), on_read=fail, on_write=overflow, on_tick=fail))
        bus.write(BASE + 4, 1, 1)
        prior = bus.snapshot()
        with self.assertRaises(RuntimeError):
            bus.tick(1)
        with self.assertRaises(RuntimeError):
            bus.read(BASE + 16, 1)
        with self.assertRaises(ExplicitFault):
            bus.write(BASE + 16, 1, 2)
        self.assertIs(bus.snapshot(), prior)
        self.assertEqual((bus.now, bus.ready_irqs, bus.peek(BASE + 6, 2)), (0, (), 1))
        bus.detach(BASE + 16)
        self.assertEqual(bus.tick(1), (1,))

    def test_transaction_watch_limits_and_rollback(self):
        bus = Bus(trace_limit=2)
        bus.attach(BASE, Device((Register(0),)))
        bus.set_watch([(BASE + 3, 1, "write")])
        for n in range(10):
            bus.write(BASE, 4, n)
        self.assertEqual([e.value for e in bus.touched], [8, 9])
        self.assertEqual(bus.hit.value, 9)
        before = bus.snapshot()
        with self.assertRaises(ExplicitFault):
            with bus.atomic():
                bus.clear_hit()
                bus.tick(2)
                bus.write(BASE, 4, 12)
                self.assertEqual(bus.hit.tick, 2)
                bus.write(BASE + 4, 4, 0)
        self.assertIs(bus.snapshot(), before)
        self.assertEqual(bus.peek(BASE, 4), 9)
        with bus.atomic():
            bus.clear_hit()
            bus.read(BASE, 4)
            self.assertIsNone(bus.hit)
            with self.assertRaises(ValueError):
                bus.detach(BASE)
        self.assertEqual(bus.touched[-1].op, "read")

    def test_invalid_time_checkpoint_and_reentry(self):
        bus = Bus()
        bus.attach(BASE, Device((Register(0, 1),), on_write=lambda r, offset: bus.tick(1)))
        bus.tick(2**64 - 1)
        saved = bus.snapshot()
        for bad in (1, -1, True, 1.0):
            with self.assertRaises(ValueError):
                bus.tick(bad)
        for invalid in (None, Bus().snapshot(), replace(saved, now=-1),
                        replace(saved, values=((256,),)), replace(saved, values=())):
            with self.assertRaises(ValueError):
                bus.restore(invalid)
        with self.assertRaises(ExplicitFault):
            bus.write(BASE, 1, 2)
        self.assertIs(bus.snapshot(), saved)

    def test_debugger_byte_port_and_instruction_commit(self):
        ram, bus = Ram(bytes(128), [Region("scratch", 0, 128, "rw")]), Bus()
        ram.pc = 16
        bus.attach(BASE, ReadyTimer(), irq=7)
        port = DebugPort(ram, bus)
        ram.watch = [(BASE + 4, 1, "rw")]
        port.write(4, b"test")
        self.assertEqual(port.read(4), b"test")
        self.assertEqual(bus.touched, ())
        port.write(BASE, b"\x02\0\0\0")
        self.assertEqual(port.read_u32(BASE), 2)
        before = bus.snapshot()
        self.assertEqual(port.read(BASE + 4, 1, kind="write"), b"\0")
        self.assertEqual(port.peek(BASE, 4), b"\x02\0\0\0")
        with self.assertRaises(ExplicitFault):
            port.read(BASE, 4, kind="execute")
        self.assertIs(bus.snapshot(), before)
        counts = ram.counts.copy()
        with self.assertRaises(ExplicitFault):
            with port.instruction():
                port.write(BASE + 4, b"\x01")
                port.read(BASE + 4, 1)
        self.assertIs(bus.snapshot(), before)
        self.assertEqual(ram.counts, counts)
        self.assertIsNone(ram.hit)
        with port.instruction():
            port.write(BASE + 4, b"\x01")
            self.assertIsNone(ram.hit)
        self.assertEqual(ram.hit, dict(pc="0x00000010", address=f"0x{BASE + 4:08X}", bytes=1, op="write"))
        self.assertEqual((bus.now, port.peek(BASE + 6, 2)), (1, b"\x01\0"))
        with port.instruction():
            self.assertEqual(port.read(BASE + 5, 1), b"\x01")
        self.assertEqual((bus.now, bus.ready_irqs), (2, (7,)))

    def test_debugger_rejects_ram_overlap(self):
        ram = Ram(bytes(128), [Region("scratch", 0, 128, "rw")])
        bus = Bus()
        bus.attach(64, ReadyTimer())
        with self.assertRaises(ValueError):
            DebugPort(ram, bus)

    def test_failed_tick_rolls_back_changes_to_ram_and_registers(self):
        def broken_tick(registers, delta):
            raise ValueError("synthetic tick failure")

        ram = Ram(bytes(128), [Region("scratch", 0, 128, "rw")])
        bus = Bus()
        bus.attach(BASE, Device((Register(0),), on_tick=broken_tick))
        port = DebugPort(ram, bus)
        before = bus.snapshot()
        with self.assertRaisesRegex(ValueError, "synthetic tick failure"):
            with port.instruction():
                port.write(8, b"abcd")
                port.write(BASE, b"efgh")
        self.assertEqual(port.peek(8, 4), bytes(4))
        self.assertEqual(ram.counts["write"], 0)
        self.assertIs(bus.snapshot(), before)

    def test_bad_register_descriptors(self):
        for args in ((-1,), (1, 2), (0, 3), (0, 1, "x"), (0, 1, "r", 256)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                Register(*args)
        for delay in (0, -1, 65536, True):
            with self.subTest(delay=delay), self.assertRaises(ValueError):
                ReadyTimer(delay)


if __name__ == "__main__":
    unittest.main()
