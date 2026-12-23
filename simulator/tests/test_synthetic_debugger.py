"""Run this module for a short tour of the in-memory debugger."""
import unittest

from emulator.memory import CODE_START, RAM_START, STACK_TOP, ExplicitFault
from emulator.xpro3_sim.debugger import Debugger
from emulator.xpro3_sim.peripherals import Bus, Device, ReadyTimer, Register


BX_LR = 0xE12FFF1E
ADD_ONE = 0xE2800001     # ADD r0, r0, #1
STORE = 0xE5810000       # STR r0, [r1]
LOAD = 0xE5910000        # LDR r0, [r1]
LOOP = 0xEAFFFFFE        # B to itself
BASE = 0x1000


class DebuggerSmokeTests(unittest.TestCase):
    def test_add_and_return(self):
        # A complete two-instruction example. No other inputs are needed.
        debug = Debugger([ADD_ONE, BX_LR], args=[41])
        result = debug.run(2)
        self.assertEqual(result["state"], "returned")
        self.assertEqual(result["regs"][0], "0x0000002A")
        self.assertEqual(result["instructions"], 2)
        self.assertTrue(result["stack_balanced"])
        self.assertIsNone(result["devices"])
        self.assertEqual(debug.run(), result)

    def test_step_break_watch_and_inspect(self):
        debug = Debugger([ADD_ONE, STORE, LOAD, BX_LR], args=[41, RAM_START])
        debug.set_points(
            breaks=[CODE_START + 4],
            watch=[{"address": RAM_START + 1, "bytes": 1, "op": "write"}],
        )
        first = debug.run()
        self.assertEqual(first["state"], "paused")
        self.assertEqual(first["trace"][0]["registers"], {"r0": "0x0000002A"})
        paused = debug.run(10)
        self.assertEqual((paused["state"], paused["instructions"]), ("breakpoint", 1))
        stored = debug.run(10)
        self.assertEqual((stored["state"], stored["instructions"]), ("watchpoint", 2))
        self.assertEqual(stored["watch_hit"], {
            "op": "write", "address": f"0x{RAM_START:08X}", "bytes": 4,
            "pc": f"0x{CODE_START + 4:08X}",
        })
        self.assertEqual(debug.inspect(RAM_START, 4)["hex"], "2a 00 00 00")
        self.assertEqual(debug.snapshot(), stored)
        returned = debug.run(10)
        self.assertEqual(returned["state"], "returned")
        self.assertEqual(returned["access"], dict(read=1, write=1, execute=4))
        self.assertIsNone(returned["watch_hit"])

    def test_explicit_ram_initializer(self):
        debug = Debugger([LOAD, BX_LR], args=(0, RAM_START),
                         writes=[{"address": RAM_START, "hex": "41 42 43 44"}])
        self.assertEqual(debug.inspect(RAM_START, 4)["ascii"], "ABCD")
        self.assertEqual(debug.snapshot()["access"], dict(read=0, write=0, execute=0))
        result = debug.run(2)
        self.assertEqual(result["regs"][0], "0x44434241")
        self.assertEqual([item["op"] for item in result["touches"]], ["read"])

    def test_virtual_timer_round_trip(self):
        bus = Bus()
        timer = ReadyTimer(2)
        bus.attach(BASE, timer, irq=3)
        bus.write(BASE + timer.COMMAND, 1, timer.START)
        debug = Debugger([
            ADD_ONE,
            ADD_ONE,
            0xE5D12005,  # LDRB r2, [r1, #5], read the virtual timer status
            BX_LR,
        ], args=(0, BASE), devices=bus)
        debug.set_points(watch=[{"address": BASE + timer.STATUS, "bytes": 1, "op": "read"}])
        self.assertEqual(debug.run()["devices"], dict(ticks=1, interrupts=[]))
        debug.checkpoint(0)
        before = bus.snapshot()
        self.assertEqual(debug.inspect(BASE + timer.LEFT, 2)["hex"], "01 00")
        self.assertIs(bus.snapshot(), before)
        hit = debug.run(10)
        self.assertEqual(hit["state"], "watchpoint")
        self.assertEqual(hit["devices"], dict(ticks=3, interrupts=[3]))
        self.assertEqual(int(hit["regs"][2], 16), timer.READY)
        debug.restore(0)
        self.assertEqual(bus.snapshot(), before)
        self.assertEqual(debug.run(10), hit)
        self.assertEqual(debug.run()["state"], "returned")


class DebuggerStateTests(unittest.TestCase):
    def test_partial_store_fault_rolls_back_registers_memory_and_observations(self):
        # STMIA r2!, {r0, r1}. Only the first word fits.
        debug = Debugger([0xE8A20003, BX_LR], args=(7, 9, STACK_TOP - 4),
                         writes=[{"address": STACK_TOP - 4, "hex": "44 33 22 11"}])
        debug.set_points(watch=[{"address": STACK_TOP - 4, "bytes": 4, "op": "rw"}])
        before = debug.snapshot()
        failed = debug.run()
        self.assertEqual(failed["state"], "fault")
        self.assertEqual(failed["fault"]["action"], "write")
        self.assertEqual(failed["fault"]["address"], f"0x{STACK_TOP:08X}")
        self.assertEqual(debug.inspect(STACK_TOP - 4, 4)["hex"], "44 33 22 11")
        for key in ("regs", "access", "instructions", "touches", "trace", "watch_hit"):
            self.assertEqual(failed[key], before[key])
        self.assertEqual(debug.run(), failed)

    def test_partial_load_fault_rolls_back_registers(self):
        # LDMIA r2!, {r0, r1}. The second read must fail.
        debug = Debugger([0xE8B20003], args=(7, 9, STACK_TOP - 4))
        before = debug.snapshot()
        failed = debug.run()
        self.assertEqual(failed["fault"]["action"], "read")
        self.assertEqual(failed["regs"], before["regs"])
        self.assertEqual(failed["access"], before["access"])

    def test_unsupported_word_stops_at_original_pc(self):
        debug = Debugger([ADD_ONE, (1 << 32) - 1])
        result = debug.run(8)
        self.assertEqual(result["fault"]["type"], "UnsupportedInstruction")
        self.assertEqual(result["pc"], f"0x{CODE_START + 4:08X}")
        self.assertEqual(result["instructions"], 1)
        self.assertEqual(len(result["trace"]), 1)

    def test_watchpoint_checkpoint_repeated_restore(self):
        debug = Debugger([STORE, ADD_ONE, STORE, BX_LR], args=(1, RAM_START))
        debug.set_points(watch=[dict(address=RAM_START, bytes=4, op="write")])
        self.assertEqual(debug.run()["state"], "watchpoint")
        debug.checkpoint(1)
        original = debug.snapshot()
        for _ in range(2):
            self.assertEqual(debug.run(8)["state"], "watchpoint")
            self.assertEqual(debug.inspect(RAM_START, 4)["hex"], "02 00 00 00")
            debug.restore(1)
            self.assertEqual(debug.snapshot(), original)
            self.assertEqual(debug.inspect(RAM_START, 4)["hex"], "01 00 00 00")

    def test_checkpoint_includes_flags_and_vector_registers(self):
        debug = Debugger([0xE2900001, BX_LR], args=[(1 << 32) - 1])  # ADDS r0, r0, #1
        debug.cpu.d = (9,) + debug.cpu.d[1:]
        debug.run()
        debug.checkpoint(0)
        debug.cpu.d = (0,) * 32
        debug.cpu.c = debug.cpu.z = False
        debug.restore(0)
        self.assertEqual(debug.cpu.d[0], 9)
        self.assertTrue(debug.cpu.c and debug.cpu.z)

    def test_snapshot_is_detached(self):
        debug = Debugger([ADD_ONE, STORE, BX_LR], args=(1, RAM_START))
        debug.run(3)
        before = debug.snapshot()
        result = debug.snapshot()
        result["trace"][0]["registers"]["r0"] = "changed"
        result["touches"][0].clear()
        result["regs"][0] = "changed"
        self.assertEqual(debug.snapshot(), before)

    def test_fault_after_timer_update_rolls_back_entire_step(self):
        def fail(registers, delta):
            raise RuntimeError("tick failed")

        bus = Bus()
        bus.attach(BASE, Device((Register(0),), on_tick=fail))
        debug = Debugger([STORE], args=(17, RAM_START), devices=bus)
        before = debug.snapshot()
        result = debug.run()
        self.assertEqual(result["state"], "fault")
        self.assertEqual(result["fault"]["detail"], "tick failed")
        self.assertEqual(debug.inspect(RAM_START, 4)["hex"], "00 00 00 00")
        for key in ("devices", "access", "instructions", "regs"):
            self.assertEqual(result[key], before[key])

    def test_register_read_side_effect_rolls_back_on_failed_load(self):
        bus = Bus()
        bus.attach(BASE, Device((Register(0, reset=10),),
                                on_read=lambda regs, offset: regs.update({offset: 0})))
        debug = Debugger([0xE8B20003], args=(7, 9, BASE), devices=bus)  # LDMIA
        prior = bus.snapshot()
        self.assertEqual(debug.run()["state"], "fault")
        self.assertIs(bus.snapshot(), prior)
        self.assertEqual(bus.peek(BASE, 4), 10)

    def test_missing_register_and_wrong_width_fault(self):
        for bus in (None, Bus()):
            if bus is not None:
                bus.attach(BASE, Device((Register(0, 1),)))
            debug = Debugger([LOAD], args=(0, BASE), devices=bus)
            result = debug.run()
            self.assertEqual(result["state"], "fault")
            self.assertEqual(result["fault"]["type"], "ExplicitFault")
            self.assertEqual(result["instructions"], 0)

    def test_budget_and_trace_bounds(self):
        debug = Debugger([LOOP])
        paused = debug.run(71)
        self.assertEqual((paused["state"], paused["instructions"]), ("paused", 71))
        self.assertEqual(len(paused["trace"]), 60)
        debug.set_points(breaks=[CODE_START])
        self.assertEqual(debug.run(10)["instructions"], 71)
        self.assertEqual(debug.run(10)["instructions"], 72)

    def test_invalid_configuration_and_initializers(self):
        for params in (dict(args=[0] * 5), dict(args=[-1]), dict(entry=CODE_START + 2),
                       dict(sp=STACK_TOP - 4), dict(devices=object()), dict(writes=[{}]),
                       dict(writes=[dict(address=RAM_START, hex="xy")])):
            with self.subTest(params=params), self.assertRaises(ValueError):
                Debugger([BX_LR], **params)
        for params in (dict(entry=RAM_START), dict(sp=CODE_START),
                       dict(writes=[dict(address=CODE_START, hex="01")])):
            with self.subTest(params=params), self.assertRaises(ExplicitFault):
                Debugger([BX_LR], **params)

    def test_invalid_debug_commands(self):
        debug = Debugger([BX_LR])
        debug.set_points([CODE_START])
        before = debug.snapshot()
        for command, args in (
            (debug.run, (0,)), (debug.run, (1_000_001,)), (debug.run, (True,)),
            (debug.inspect, (RAM_START, 0)), (debug.inspect, (RAM_START, 257)),
            (debug.checkpoint, (4,)), (debug.restore, (1,)),
            (debug.set_points, ([1],)), (debug.set_points, ([0] * 65,)),
            (debug.set_points, ([], [dict(address=0, bytes=1, op="unknown")])),
            (debug.set_points, ([], [dict(address=0, bytes=0, op="rw")])),
            (debug.set_points, ([], [dict(address=(1 << 32) - 1, bytes=2, op="rw")])),
        ):
            with self.subTest(command=command, args=args), self.assertRaises(ValueError):
                command(*args)
            self.assertEqual(debug.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
