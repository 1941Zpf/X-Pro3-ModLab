"""Typed body menu. A displayed choice always has one unambiguous raw value."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

Value = int | str | float


FILENAME_KEYS = frozenset(("pb_srgb_prefix", "pb_adobe_prefix"))


def valid_prefix(key, value):
    if key not in FILENAME_KEYS or type(value) is not str or len(value) != 4:
        return False
    if key == "pb_adobe_prefix":
        if not value.startswith("_"):
            return False
        value = value[1:]
    return all("A" <= c <= "Z" or "0" <= c <= "9" for c in value)


@dataclass(frozen=True)
class Field:
    key: str
    title: str
    values: tuple[Value, ...] = ()
    default: Value | None = None
    labels: tuple[str, ...] = ()
    effect: str = "setting"
    note: str = ""
    children: tuple[Field, ...] = ()

    def __post_init__(self):
        for name in ("values", "labels", "children"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        if not self.key or not self.title:
            raise ValueError("菜单项需要键名和标题")
        if self.values:
            if self.children or any(type(v) not in (str, int, float) or
                                    type(v) is float and not isfinite(v) for v in self.values):
                raise ValueError(f"{self.key} 含无效的选择值")
            if len(set(self.values)) != len(self.values):
                raise ValueError(f"{self.key} 有重复值")
            if self.default is None:
                object.__setattr__(self, "default", self.values[0])
            if self.default not in self.values:
                raise ValueError(f"{self.key} 默认值超出范围")
            if self.labels and len(self.values) != len(self.labels):
                raise ValueError(f"{self.key} 显示名数量不匹配")
        elif self.labels or self.default is not None:
            raise ValueError(f"{self.key} 分组或操作不能带默认值")

    @property
    def kind(self) -> str:
        return "choice" if self.values else "group" if self.children else "action"

    def label(self, value: Value) -> str:
        if self.labels:
            return str(self.labels[self.values.index(value)])
        return {"OFF": "关", "ON": "开", "AUTO": "自动"}.get(value, str(value))

    def check(self, value: Value) -> Value:
        if self.key in FILENAME_KEYS:
            if not valid_prefix(self.key, value):
                raise ValueError(f"{self.title} 只允许大写字母和数字，Adobe RGB 首位固定为下划线")
            return value
        if type(value) not in (int, str, float) or value not in self.values:
            raise ValueError(f"{self.title} 不接受这个值")
        return self.values[self.values.index(value)]


def branch(key: str, title: str, children: Iterable[Field], *, note="") -> Field:
    items = tuple(children)
    if not items:
        raise ValueError(f"{key} 分组不能为空")
    return Field(key, title, effect="group", note=note, children=items)


def action(key: str, title: str, *, effect="action", note="") -> Field:
    return Field(key, title, effect=effect, note=note)


def toggle(key, title, default="OFF", *, effect="setting", note="") -> Field:
    return Field(key, title, ("OFF", "ON"), default, ("关", "开"), effect, note)


def walk(fields: Iterable[Field]):
    for node in fields:
        yield node
        yield from walk(node.children)


def defaults(fields: Iterable[Field]):
    return {t.key: t.default for t in walk(fields) if t.values}
