"""X-Pro3 双卡路由与虚拟容量。只处理字节预算，不创建媒体文件。

照片按每个文件占用的分配单元计数。视频查询给出每秒字节数，提交时
给出整段字节数。一个 V 键代表一次录像，实际容器分段不在本模型内。
"""
from collections.abc import Mapping

from emulator.xpro3_sim.config import VALUES
from emulator.xpro3_sim.timeline import Storage, VirtualCard

from .playback import record_plan


_MANUAL = "https://fujifilm-dsc.com/zhs/manual/x-pro3/"
SOURCES = (
    _MANUAL + "first_step/insert_card/index.html",
    _MANUAL + "menu_setup/save_data_set-up/index.html",
    _MANUAL + "technical_notes/capacity/index.html",
)

_CURRENT = object()
_FILE_LIMIT = 999999  # Same virtual directory limit as Storage.can_fit.


class _SystemCard(VirtualCard):
    """Read-only XP3LUT files share capacity with DCIM, never file numbers."""

    lut_space = 0

    def account(self, files):
        # Reserve one directory cluster and round each file separately. These
        # are already on virtual media, not writes to the photo journal.
        need = (self.unit + sum(self.alloc(len(blob)) for blob in files.values())) if files else 0
        # VirtualCard.free already excludes DCIM and pending writes only.
        # Keep the current directory charged until its replacement fits.
        if need > super().free:
            raise ValueError("插槽 1 的可用空间不足以容纳 XP3LUT 目录")
        self.lut_space = need

    @property
    def free(self):
        return max(0, super().free - self.lut_space)

    def state(self):
        return dict(super().state(), lut_space=self.lut_space)


class Cards(Storage):
    """Use the body's slot selectors without changing physical slot identities.

    Existing callers supply the policy captured at shutter release. If omitted,
    use the current menu value. The inherited transaction owns all reservations
    and freezes the chosen destinations until commit or rollback.
    """

    def __init__(self, cam):
        super().__init__()
        self.cards[0] = _SystemCard()
        self.cam = cam

    def _routes(self, sizes, policy):
        settings = self.cam.settings
        if policy is _CURRENT:
            policy = settings.get("policy", "sequential")
        if policy not in VALUES["policy"]:
            raise ValueError("未知的卡槽设置")
        if (not isinstance(sizes, Mapping) or not sizes
                or any(k not in ("J", "R", "V") or type(v) is not int or v <= 0
                       for k, v in sizes.items())):
            raise ValueError("文件预算需要有效的类型和正整数字节数")

        # The output budget is authoritative, including when the user changes
        # quality or switches between playback, stills and movie recording.
        stills = sizes.keys() & {"J", "R"}
        movie = ()
        if "V" in sizes:
            movie = record_plan({"drive": "movie", "pb_movie_slot": settings.get("pb_movie_slot", 1)})
        quality = "FINE+RAW" if len(stills) == 2 else "RAW" if "R" in stills else "FINE"
        photo = dict(policy=policy, pb_still_slot=settings.get("pb_still_slot", 1), quality=quality)

        def route(full):
            outputs = record_plan(photo, first_full=full) if stills else ()
            plan = [{}, {}]
            for kind, slot in outputs + movie:
                plan[int(slot) - 1][kind] = sizes[kind]
            return plan

        preferred = route(False)
        alternate = route(True)
        return (preferred,) if preferred == alternate else (preferred, alternate)

    def split(self, sizes, policy=_CURRENT):
        """Choose one complete route. Never spill part of a sequential pair."""
        routes = self._routes(sizes, policy)
        if len(routes) == 1:
            return routes[0]  # Storage.begin checks all mandatory destinations.
        for plan in routes:
            if all(not part or self.can_fit(card, part) for card, part in zip(self.cards, plan)):
                return plan
        # Let Storage.begin explain the failure. Prefer a full or protected
        # mounted card over an empty slot when both routes are unavailable.
        return min(routes, key=lambda plan: sum(bool(part) and not card.inserted
                                               for card, part in zip(self.cards, plan)))

    def begin(self, token, sizes, policy=_CURRENT):
        return super().begin(token, sizes, policy)

    def remaining(self, sizes, policy=_CURRENT):
        """Return complete still releases or whole seconds on the movie card."""
        plans = self._routes(sizes, policy)
        if sizes.keys() == {"V"}:
            card = self.cards[0 if plans[0][0] else 1]
            if (not card.inserted or card.protected
                    or len(card.files) + len(card.reserved) >= _FILE_LIMIT):
                return 0
            # The movie consumes one file entry. Rounding the byte rate to
            # clusters on every second would undercount a continuous clip.
            return (card.free // card.unit * card.unit) // sizes["V"]

        # Free space already excludes pending reservations. Simulate exhaustion
        # of each route in order, without modifying the cards or the menu.
        free = [c.free if c.inserted and not c.protected else 0 for c in self.cards]
        slots = [max(0, _FILE_LIMIT - len(c.files) - len(c.reserved)) for c in self.cards]
        total = 0
        for plan in plans:
            costs = [(i, sum(self.cards[i].alloc(n) for n in part.values()), len(part))
                     for i, part in enumerate(plan) if part]
            count = min(min(free[i] // cost, slots[i] // files) for i, cost, files in costs)
            total += count
            for i, cost, files in costs:
                free[i] -= count * cost
                slots[i] -= count * files
        return total
