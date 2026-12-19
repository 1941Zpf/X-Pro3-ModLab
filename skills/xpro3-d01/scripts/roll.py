# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""D0.1 合成事件回放。只在内存中维护一卷和一笔未结束的拍摄。"""

import argparse
import json
import os
from pathlib import Path
import stat
import sys


LIMIT = 64 * 1024
ENTRY = {"DRIVE": "OVF", "OVF": "SYNC", "SYNC": "VERIFY", "VERIFY": "FILM"}
FILES = ("J1", "R1", "J2", "R2")
KEYS = ("up", "down", "ok", "back", "half", "fn2", "fn3", "window",
        "menu", "play", "q", "drive", "view")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_plan(items):
    return (type(items) is list and 1 <= len(items) <= len(FILES)
            and all(i in FILES for i in items) and len(set(items)) == len(items))


def number(n):
    return type(n) is int and 1 <= n <= 86_400_000


# 每条指令的参数固定，连被当前场景拦截的按键也先检查格式。
SCHEMA = {
    "on": (), "off": (), "ready": (), "idle": (), "wait": (number,),
    "key": (KEYS,), "front": ((-1, 1),), "rear": ((-1, 1),),
    "dial": (("+3", "C", "-3", "0", "virtual"),),
    "eligible": (lambda v: type(v) is bool,),
    "reply": ((*ENTRY, "RESTORE"), ("ok", "busy", "reject", "veto", "timeout")),
    "shot": (valid_plan,), "file": (number, FILES, ("ok", "fail")),
    "end": (number, ("ok", "fail", "cancel")),
    "check": (lambda v: type(v) is dict and bool(v),),
}


def validate(event):
    require(type(event) is list and event and type(event[0]) is str
            and event[0] in SCHEMA, "事件须以已知操作名开头")
    op, *args = event
    rules = SCHEMA[op]
    require(len(args) == len(rules), f"{op} 需要 {len(rules)} 个参数")
    for i, (value, rule) in enumerate(zip(args, rules), 1):
        valid = rule(value) if callable(rule) else (
            type(value) is type(rule[0]) and value in rule)
        require(valid, f"{op} 的第 {i} 个参数无效")
    if op == "reply" and args[1] == "timeout":
        require(args[0] == "SYNC", "只有 SYNC 接受 timeout")
    return op, args


class Roll:
    def __init__(self, start):
        require(type(start) is dict and set(start) <= {"mode", "count", "locked", "size"},
                "start 字段无效")
        self.mode = start.get("mode", "NORMAL")
        self.count = start.get("count", 0)
        self.locked = start.get("locked", False)
        self.size = start.get("size", "M")
        require(self.mode in ("NORMAL", "FILM") and self.size in ("L", "M", "S"),
                "模式或尺寸无效")
        require(type(self.count) is int and 0 <= self.count < 36
                and type(self.locked) is bool and (self.count or not self.locked),
                "张数须为 0 至 35 的整数，锁须为布尔值，空卷不能上锁")
        self.settings = dict(aspect=0, ev=0, wb=0, look=0)
        self.last_id = 0  # 回放中分配的拍摄序号，跨开关机也不复用
        self.pending = None
        self.result = "init"
        self.reset_ui()

    def reset_ui(self):
        self.phase = "OFF"
        self.dial = self.wind_from = None
        self.pick = self.menu = self.preview = None
        self.ready = self.window = False
        self.eligible = True
        self.left = self.hint = self.full = self.rejects = 0

    def state(self):
        active = self.phase in ("FILM", "FINISH")
        default = "native" if self.phase == "NORMAL" else None
        effective = self.dial if self.phase == "NORMAL" else None
        view = default
        if active:
            effective = "C"
            view = "OVF+window" if self.window and self.eligible else "OVF"
        panel = self.pick
        if self.full:
            panel = "36/36"
        elif self.phase == "FILM" or self.phase in ENTRY:
            panel = f"{self.count}/36"
        return dict(phase=self.phase, mode=self.mode, count=self.count, locked=self.locked,
                    panel=panel, left=self.left, rejects=self.rejects, view=view,
                    profile="single-mechanical" if active else default,
                    review="blocked" if active else default,
                    dial=self.dial, effective=effective,
                    size=self.size, **self.settings, menu=self.menu, preview=self.preview,
                    pending=self.pending, files=dict(self.files) if self.pending else None,
                    hint=bool(self.hint), result=self.result)

    def select(self, target):
        self.phase = "RESTORE" if self.mode == "FILM" else "NORMAL"
        if target == "FILM":
            self.phase = "DRIVE"
        self.pick, self.left = None, 0
        self.mode = target
        return "selected"

    def reply(self, stage, status):
        if stage != self.phase:
            return "stale"
        if status == "busy":
            return "busy"
        if stage == "RESTORE":
            if status != "ok":
                return "restore-pending"
            self.phase, self.window, self.rejects = "NORMAL", False, 0
            return "restored"
        if status != "ok":
            self.rejects += 1
            if status == "veto" or self.rejects == 3:
                self.phase, self.mode = "RESTORE", "NORMAL"
                return "fallback"
            return "retry"
        self.phase = ENTRY[stage]
        if self.phase == "FILM":
            self.wind_from = None
            self.rejects = 0
        return "accepted"

    def control(self, op, value):
        if self.phase == "PICK":
            if value in ("view", "window"):
                return "blocked"
            if op != "key" or value in ("up", "down"):
                self.pick = "FILM" if value in (1, "down") else "NORMAL"
                self.left = 3000
                return "highlight"
            self.select("NORMAL" if value == "back" else self.pick)
            if value in ("ok", "back", "half"):
                return "selected"
        if self.phase == "NORMAL":
            return "native"
        if self.phase != "FILM" or self.pending:
            return "busy"
        if self.menu:
            if value in ("up", "down"):
                self.preview = (self.preview + (1 if value == "down" else -1)) % 3
                return "preview"
            owner = "fn2" if self.menu == "wb" else "fn3"
            if value not in ("ok", owner, "back"):
                return "blocked"
            if value != "back":
                self.settings[self.menu] = self.preview
            self.menu = self.preview = None
            return "cancelled" if value == "back" else "confirmed"
        if op == "front":
            self.settings["aspect"] = (self.settings["aspect"] + value) % 3
            return "aspect"
        if op == "rear":
            ev = self.settings["ev"] + value
            if abs(ev) > 15:
                return "limit"
            self.settings["ev"] = ev
            return "ev"
        if value in ("fn2", "fn3"):
            self.menu = "wb" if value == "fn2" else "look"
            self.preview = self.settings[self.menu]
            return "opened"
        if value == "window":
            self.window = not self.window
            return "window"
        return "half" if value == "half" else "blocked"

    def shoot(self, plan):
        if self.phase == "PICK":
            self.select(self.pick)
        if self.phase == "NORMAL":
            return "native"
        if self.phase != "FILM" or self.pending or self.menu:
            return "busy"
        if self.locked:
            self.hint = self.hint or 1000
            return "locked"
        self.last_id += 1
        self.pending = self.last_id
        self.files = dict.fromkeys(plan)
        self.extra = False
        return "started"

    def storage(self, op, shot, *args):
        if self.pending != shot:
            return "stale"
        if op == "file":
            name, status = args
            if name not in self.files:
                self.extra = True
                return "unexpected"
            repeated = self.files[name] == status
            self.files[name] = status
            return "duplicate" if repeated else "recorded"
        # 只有本次拍摄的结束通知能结算。失败、缺项也结束本次等待。
        self.pending = None
        if args[0] != "ok":
            return args[0]
        if self.extra or any(v != "ok" for v in self.files.values()):
            return "incomplete"
        if self.count == 35:
            self.mode, self.count = "NORMAL", 0
            self.phase, self.full = "FINISH", 1200
            return "completed"
        self.count += 1
        self.wind_from = None
        self.locked = True
        return "counted"

    def apply(self, op, *args):
        if op == "on":
            require(self.phase == "OFF", "已开机")
            self.phase, self.pick, self.left = "PICK", self.mode, 12000
            return "boot"
        if op in ("file", "end"):
            return self.storage(op, *args)
        require(self.phase != "OFF", "请先开机")
        if op == "off":
            if self.pending:
                return "busy"
            self.reset_ui()
            return "off"
        if op == "ready":
            if self.phase != "PICK" or self.ready:
                return "stale"
            self.ready, self.left = True, 3000
            return "ready"
        if op == "wait":
            # A gap in the toy trace is not evidence of uninterrupted physical sampling.
            self.wind_from = None
            ms = args[0]
            self.full, self.hint = max(0, self.full - ms), max(0, self.hint - ms)
            if self.phase == "PICK":
                self.left = max(0, self.left - ms)
                if not self.left:
                    self.select(self.pick)
                    return "timeout"
            return "elapsed"
        if op == "reply":
            return self.reply(*args)
        if op == "idle":
            if self.phase != "FINISH":
                return "stale"
            self.phase = "RESTORE"
            return "restoring"
        if op == "eligible":
            self.eligible = args[0]
            return "eligibility"
        if op == "dial":
            if args[0] == "virtual":
                return "synthetic"
            self.dial = args[0]
            armed = self.phase == "FILM" and self.locked and not self.pending
            old, self.wind_from = self.wind_from, self.dial if armed else None
            if armed and old == "+3" and self.dial in ("C", "-3"):
                self.wind_from = None
                self.locked, self.hint = False, 0
                return "advanced"
            return "position"
        if op == "shot":
            return self.shoot(*args)
        return self.control(op, *args)

    def step(self, event):
        op, args = validate(event)
        if op == "check":
            state = self.state()
            for field, expected in args[0].items():
                require(field in state, "断言含未知字段")
                actual = state[field]
                require(type(actual) is type(expected) and actual == expected,
                        f"{field} 断言失败，期望 {expected!r}，得到 {actual!r}")
            return state
        self.result = self.apply(op, *args)
        require(0 <= self.count < 36 and (self.count or not self.locked)
                and (not self.pending or self.phase == "FILM" and not self.locked)
                and (not self.hint or self.phase == "FILM" and self.locked)
                and (not self.full or self.mode == "NORMAL" and not self.count),
                "卷状态违反不变量")
        return self.state()


def replay(data, emit=None):
    require(type(data) is dict and set(data) <= {"start", "events"}
            and type(data.get("events")) is list and 1 <= len(data["events"]) <= 1024,
            "需要包含 1 至 1024 条 events 的对象，可附 start")
    roll = Roll(data.get("start", {}))
    previous = roll.state()
    checks = 0
    if emit:
        emit(f"合成回放从 {roll.mode} 开始，已完成 {roll.count}/36 张。每步列出事件、结果和变化字段。")
    for i, event in enumerate(data["events"], 1):
        try:
            current = roll.step(event)
        except ValueError as exc:
            raise ValueError(f"第 {i} 步，{exc}") from exc
        checking = event[0] == "check"
        if checking:
            checks += len(event[1])
        if emit:
            changes = {k: v for k, v in current.items() if previous[k] != v and k != "result"}
            detail = "断言通过" if checking else current["result"] + " " + json.dumps(changes)
            emit(f"{i:03} {json.dumps(event)} → {detail}")
        previous = current
    if emit:
        emit(f"末态 {json.dumps(previous)}")
        if roll.pending:
            emit(f"拍摄 {roll.pending} 仍在等待结束通知，尚未计数。")
        emit(f"通过 {i} 步，逐步检查卷状态，共核对 {checks} 项显式断言。")
    return previous


def demo():
    return {"start": {"count": 34}, "events": [
        ["on"], ["ready"], ["key", "down"], ["wait", 3000],
        ["check", {"phase": "DRIVE", "result": "timeout"}],
        ["reply", "DRIVE", "ok"], ["reply", "OVF", "reject"],
        ["reply", "OVF", "ok"], ["reply", "SYNC", "ok"], ["reply", "VERIFY", "ok"],
        ["front", 1], ["rear", -1], ["key", "fn3"], ["key", "down"], ["key", "ok"],
        ["check", {"view": "OVF", "aspect": 1, "ev": -1, "look": 1, "count": 34}],
        ["shot", ["J1", "R1"]], ["file", 1, "J1", "ok"], ["file", 1, "J1", "ok"],
        ["end", 1, "ok"], ["check", {"result": "incomplete", "count": 34}],
        ["shot", ["J1", "R1"]], ["file", 1, "R1", "ok"], ["check", {"result": "stale"}],
        ["file", 2, "R1", "ok"], ["file", 2, "J1", "ok"],
        ["check", {"pending": 2, "count": 34}], ["end", 2, "ok"],
        ["shot", ["J1"]], ["dial", "-3"], ["dial", "C"],
        ["check", {"panel": "35/36", "locked": True, "hint": True}],
        ["wait", 1000], ["check", {"hint": False, "locked": True}],
        ["dial", "+3"], ["dial", "-3"], ["check", {"locked": False}],
        ["shot", ["J1"]], ["file", 3, "J1", "ok"], ["end", 3, "ok"],
        ["check", {"phase": "FINISH", "mode": "NORMAL", "count": 0, "panel": "36/36"}],
        ["idle"], ["reply", "RESTORE", "ok"],
        ["check", {"phase": "NORMAL", "effective": "-3", "panel": "36/36"}],
        ["wait", 1200], ["check", {"panel": None, "locked": False}],
    ]}


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "JSON 有重复字段")
    return obj


def invalid_number(_):
    raise ValueError("JSON 只接受整数")


def read_json(name):
    name = os.fspath(name)
    path = Path(name)
    reserved = (os.path.isreserved(name) if hasattr(os.path, "isreserved")
                else os.name == "nt" and path.is_reserved())
    require(path.suffix.lower() == ".json" and not name.replace("\\", "/").startswith("//")
            and ":" not in name[len(path.drive):] and not reserved,
            "只接受本地常规 .json 文件")
    # 系统临时目录本身可以是别名。仅检查末级文件，打开后核对身份。
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not getattr(info, "st_reparse_tag", 0)
            and 0 < info.st_size <= LIMIT, "须为非链接的常规文件，非空且最多 64 KiB")

    def opener(filename, flags):
        return os.open(filename, flags | getattr(os, "O_NOFOLLOW", 0)
                       | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as stream:
        actual = os.fstat(stream.fileno())
        require(stat.S_ISREG(actual.st_mode) and os.path.samestat(info, actual),
                "文件已发生替换")
        raw = stream.read(LIMIT + 1)
    require(len(raw) == info.st_size, "读取时文件长度变化")
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=invalid_number, parse_float=invalid_number)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cmds = parser.add_subparsers(dest="command", required=True)
    example = cmds.add_parser("demo", help="演示一卷的最后两张", allow_abbrev=False)
    example.add_argument("--json", action="store_true", help="只输出可编辑的输入")
    cmds.add_parser("replay", help="回放本地合成 JSON").add_argument("path")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo" and args.json:
            print(json.dumps(demo(), indent=2))
        else:
            replay(demo() if args.command == "demo" else read_json(args.path), print)
    except OSError as exc:
        print(f"输入输出失败，{exc.strerror or type(exc).__name__}", file=sys.stderr)
        return 2
    except (ValueError, RecursionError) as exc:
        print(f"回放失败，{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
