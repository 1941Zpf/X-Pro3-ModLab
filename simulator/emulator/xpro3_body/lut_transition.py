"""临时色表的只读会话模型。无设置写入口，不持有机身、配方或色表对象。

Session 仅保存宿主已接纳的槽名。每次加载用新的 generation，事件携带
产生时的代次。transition 返回新状态，调用方只在交接成功后接受它。
visible 供预览，active 供拍摄。原生菜单行永远不解释成 U 槽。

这里只导出主机状态转换。菜单由测试传入，不读取相机。
"""

from dataclasses import dataclass, replace

TEMP_SLOTS = ("U1", "U2", "U3")


_ROUTES = ("main", "fn", "q")


def _check(valid, reason):
    if not valid:
        raise ValueError(reason)


@dataclass(frozen=True, slots=True)
class Session:
    """一轮加载的状态。route 为 None 表示没有正在预览的胶片列表。"""

    generation: int
    loaded: tuple[str, ...]
    active: str | None = None
    route: str | None = None
    candidate: str | None = None
    enabled: bool = True

    def __post_init__(self):
        _check(type(self.generation) is int and self.generation >= 0, "会话代次无效")
        _check(type(self.loaded) is tuple and len(self.loaded) <= len(TEMP_SLOTS) and
               all(type(k) is str and k in TEMP_SLOTS for k in self.loaded) and
               len(set(self.loaded)) == len(self.loaded), "临时槽目录无效")
        _check(type(self.enabled) is bool and (self.enabled or self.route is None and self.active is None),
               "停用时不能保留选择或预览")
        _check(self.route is None or type(self.route) is str and self.route in _ROUTES and self.loaded,
               "菜单入口无效")
        _check(self.route is not None or self.candidate is None, "列表关闭后不能保留预览")
        for slot in (self.active, self.candidate):
            _check(slot is None or type(slot) is str and slot in self.loaded, "临时槽未加载")

    @property
    def visible(self):
        return self.active if self.route is None else self.candidate


def transition(state: Session, event: str, *, generation: int,
               route: str | None = None, slot: str | None = None) -> Session:
    """消费单个观察事件。仅 select 或 Q 的 turn 可以携带槽名。

    select 的 slot=None 表示预览原生行或不支持覆盖的候选画质。
    原厂画质确认后另送 raw 或 mode，恢复可用时送 available。
    Q 父页拨轮直接生效，从 Q 打开的选项页则分开处理预览和退出。
    off、eject、switch 后只能由调用方以新代次重新建立会话。
    """
    _check(type(generation) is int and generation == state.generation, "已失效的会话事件")
    _check(type(event) is str, "事件名称无效")
    _check(slot is None or event in ("select", "turn"), "此事件不能指定槽")
    if event in ("off", "eject", "switch"):
        return Session(generation, ())
    _check(state.loaded, "临时槽会话已关闭")
    if event in ("raw", "mode"):
        return Session(generation, state.loaded, enabled=False)
    if event == "available":
        return replace(state, enabled=True)
    if event in ("native", "recall", "failed"):
        return Session(generation, state.loaded, enabled=state.enabled)
    if event in ("raw_once", "storage"):
        # 只有 JPEG 与 JPEG+RAW 的单次切换和输出位置变化沿用当前选择。
        # 源卡退出由 eject 处理。
        return state
    _check(state.enabled, "当前模式不支持临时色表")
    _check(type(route) is str and route in _ROUTES, "需要主菜单、Fn 或 Q 来源")
    if event == "open":
        _check(state.route is None, "已有未结束的预览")
        return replace(state, route=route, candidate=state.active)
    if event == "turn":
        _check(route == "q" and state.route is None, "只有 Q 父页可直接拨动")
        return replace(state, active=slot)
    _check(state.route == route, "事件与当前预览入口不同")
    if event == "select":
        return replace(state, candidate=slot)
    _check(event in ("confirm", "cancel"), "未知的菜单事件")
    active = state.candidate if event == "confirm" else state.active
    return Session(generation, state.loaded, active)
