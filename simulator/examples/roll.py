"""Reproduce a virtual shooting session. No device, filesystem or firmware I/O.

This is glue for the exported host components. Event delays and byte budgets
are synthetic inputs, not measured properties of the camera.
"""

from dataclasses import dataclass

from emulator.xpro3_body import cube, lut_transition as lut
from emulator.xpro3_body.cards import Cards
from emulator.xpro3_sim import config
from emulator.xpro3_sim.timeline import Scheduler


@dataclass(frozen=True)
class Frame:
    token: int
    mode: str
    settings: tuple
    files: tuple[str, ...]
    table: str | None


class Workbench:
    """One session with two virtual cards. A saved frame is only a receipt."""

    def __init__(self):
        self.settings = config.initial_values("research")
        self.settings.update(policy="sequential", pb_still_slot=1, quality="FINE+RAW")
        self.clock, self.media = Scheduler(), Cards(self)
        self.phase = "OFF"
        self.last = "NORMAL"
        self.count = self.serial = 0
        self.locked = self.hint = False
        self.dial = None
        self.pending = None
        self.frames = []
        self.session = lut.Session(0, ())
        self.table = None

    def _unload(self):
        self.session = lut.Session(self.session.generation + 1, ())
        self.table = None

    def start(self):
        if self.phase != "OFF":
            raise ValueError("already powered")
        self.phase = "PICK"
        self.clock.post(3000, "mode", "default")

    def select(self, mode):
        if self.phase != "PICK" or mode not in ("NORMAL", "FILM"):
            raise ValueError("no such active choice")
        self.clock.cancel("mode")
        self.phase = self.last = mode

    def off(self):
        if self.pending is not None:
            raise ValueError("write pending")
        self.clock.reset()
        self.phase, self.dial, self.hint = "OFF", None, False
        self._unload()

    def mount_table(self, data):
        """Only U1 is connected in this example. A replacement retires old events."""
        if self.pending is not None:
            raise ValueError("write pending")
        self._unload()
        if self.phase not in ("NORMAL", "FILM") or not self.media.cards[0].inserted:
            raise ValueError("no active slot 1")
        table = cube.parse(data)
        self.table = table
        self.session = lut.Session(self.session.generation, ("U1",))

    def slot(self, number, **changes):
        if type(number) is not int or number not in (1, 2):
            raise ValueError("bad slot")
        card = self.media.cards[number - 1]
        before = card.generation
        card.configure(changes)
        if number == 1 and card.generation != before:
            self._unload()

    def effective(self):
        if self.phase not in ("FILM", "NORMAL"):
            raise ValueError("not ready to shoot")
        return config.effective(self.settings, self.phase == "FILM")

    def wind(self, position):
        if position not in config.DIALS:
            raise ValueError("unknown dial position")
        active = self.phase == "FILM" and self.locked and self.pending is None
        if active and self.dial == "+3" and position in ("C", "-3"):
            self.dial = None
            self.locked = self.hint = False
            self.clock.cancel("hint")
            return True
        self.dial = position if active else None
        return False

    def press(self, *, fail=None):
        frame = self.effective()
        if self.pending or self.session.route or frame["drive"] != "still":
            raise ValueError("finish selection or pending job, use still mode")
        if self.phase == "FILM" and self.locked:
            self.hint = True
            self.clock.cancel("hint")
            self.clock.post(1000, "hint", "clear")
            return False
        # Byte budgets exercise split and backup policies. No payloads exist.
        quality = frame["quality"]
        sizes = {}
        if quality != "RAW":
            sizes["J"] = 250_000
        if "RAW" in quality:
            sizes["R"] = 800_000
        if fail is not None:
            plan = self.media.split(sizes)
            if fail not in {f"{kind}{i}" for i, part in enumerate(plan, 1) for kind in part}:
                raise ValueError("fault must name one planned output")
        g = config.geometry(frame)
        self.serial += 1
        token = self.serial
        files = tuple(self.media.begin(token, sizes))
        self.pending = Frame(
            token, self.phase, (g["tier"], g["ratio"], g["width"], g["height"]),
            files, self.table.digest if self.session.active and "J" in sizes else None,
        )
        for index, key in enumerate(files, 1):
            self.clock.post(index * 10, "write", "file", token, key, key != fail)
        self.clock.post(10 * len(files), "write", "end", token, priority=20)
        return True

    def tick(self, ms):
        self.clock.advance(ms, self._event, lambda elapsed: None)

    def _event(self, event):
        if event.owner == "mode":
            if event.op == "default":
                self.select(self.last)
            else:
                self.phase = "NORMAL"
            return
        if event.owner == "hint":
            self.hint = False
            return
        if event.op == "file":
            self.media.complete(*event.args)
            return
        token, = event.args
        if self.pending is None or self.pending.token != token:
            return
        frame, self.pending = self.pending, None
        if not self.media.end(token):
            return
        self.frames.append(frame)
        if frame.mode == "FILM":
            self.count += 1
            if self.count < 36:
                self.dial, self.locked = None, True
            else:
                self.count, self.locked, self.hint = 0, False, False
                self.phase, self.last = "FINISH", "NORMAL"
                self._unload()
                self.clock.post(1200, "mode", "normal")


def run():
    cam = Workbench()
    cam.settings.update(ratio="65:24", shutter="ES")
    cam.start()
    cam.select("FILM")
    cam.press()
    cam.tick(20)
    print("First virtual exposure", cam.frames[-1])
    print("Locked release accepted", cam.press())
    cam.off()
    cam.start()
    cam.tick(3000)
    for _ in range(35):
        cam.wind("+3")
        cam.wind("C")
        cam.press()
        cam.tick(20)
    cam.tick(1200)
    print("After 36", cam.phase, cam.effective()["shutter"], len(cam.frames), "frames")
    return cam


if __name__ == "__main__":
    run()
