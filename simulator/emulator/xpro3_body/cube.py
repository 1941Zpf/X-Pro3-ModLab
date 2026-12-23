"""在内存中解析和预览全范围 sRGB 三维 .cube 色表。

parse 接收 UTF-8 字节。Cube.evaluate 处理归一化 RGB，preview_rgb8 处理
8 位 RGB 色块或图像。调用方须确认输入和输出均为编码 sRGB，本模块
不根据标题、注释或数值推断色彩空间，也不转换视频电平、Log 或 HDR。
"""

from codecs import BOM_UTF8
from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import re

import numpy as np

__all__ = ("Cube", "parse", "preview_rgb8", "MAX_BYTES", "MAX_SIZE")

_BLOCK_SIZE = 32768
MAX_BYTES = 16 * 1024 * 1024
MAX_SIZE = 65
_LINE = 250
_EXTRA_LINES = 4096
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?")
_TITLE = re.compile(r'TITLE[ \t]+"([^"]*)"(?:[ \t]+#.*)?')
_HEADERS = {"TITLE", "LUT_3D_SIZE", "DOMAIN_MIN", "DOMAIN_MAX"}
_KEYWORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_NONFINITE = {"NAN", "INF", "INFINITY"}


def _lines(data):
    stream = BytesIO(data)
    if data.startswith(BOM_UTF8):
        stream.seek(len(BOM_UTF8))
    number = 0
    while raw := stream.readline(_LINE + 3):
        number += 1
        if raw.endswith(b"\n"):
            raw = raw[:-1].removesuffix(b"\r")
        if len(raw) > _LINE:
            raise ValueError(f"第 {number} 行超过 {_LINE} 字节")
        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"第 {number} 行不是有效的 UTF-8") from None
        if not line.replace("\t", " ").isprintable():
            raise ValueError(f"第 {number} 行含控制字符")
        line = line.strip(" \t")
        # 引号内的井号属于标题。只允许空白隔开的行尾注释。
        if "#" in line and not line.startswith("TITLE"):
            line = re.sub(r"(?:^|[ \t])#.*", "", line).rstrip(" \t")
        yield number, line


def _unit(token, line, channel):
    if not _NUMBER.fullmatch(token):
        raise ValueError(f"第 {line} 行的 {channel} 通道需要有限十进制数")
    value = float(token)
    # 内部点无需重复转换。只在端点复核原十进制文本，防止越界值舍入为 0 或 1。
    if 0 < value < 1 or token in ("0", "1"):
        return value
    if value == 0 or value == 1:
        exact = Decimal(token)
        if 0 <= exact <= 1:
            if value == 0 and exact:
                raise ValueError(f"第 {line} 行的 {channel} 通道数值过小，无法用双精度表示")
            return value
    raise ValueError(f"第 {line} 行的 {channel} 通道输出超出 0 至 1，未裁切")


def _unsupported(key, number):
    """仅解释实际出现的字段，不从标题或注释推断色域。"""
    name = key.upper()
    if name in _HEADERS:
        raise ValueError(f"第 {number} 行表头须大写，请使用 {name}")
    if name.startswith("LUT_1D"):
        raise ValueError(f"第 {number} 行不支持一维表或一维与三维复合表，请导出单张三维表")
    if name == "LUT_3D_INPUT_RANGE":
        raise ValueError(f"第 {number} 行不支持 LUT_3D_INPUT_RANGE，请核实电平后导出单位输入域的三维表")
    if name.startswith(("INPUT_", "OUTPUT_", "LUT_3D_INPUT_", "LUT_3D_OUTPUT_", "COLOR", "COLOUR")):
        raise ValueError(f"第 {number} 行不支持色彩字段 {key[:48]}，仅接收两端均为全范围 sRGB 的表，不能转换视频色域、Log 或 HDR")
    raise ValueError(f"第 {number} 行含不支持的表头 {key[:48]}")


def _trilinear(values, base, strides, frac):
    """依次在红、绿、蓝三个方向插值，保持常量通道和端点的精确值。"""
    red, green, blue = frac.T[..., None]
    _, step_g, step_b = strides

    def mix(left, right, weight):
        return np.where(left == right, left, (1 - weight) * left + weight * right)

    def plane(index):
        near = mix(values[index], values[index + 1], red)
        far = mix(values[index + step_g], values[index + step_g + 1], red)
        return mix(near, far, green)

    return mix(plane(base), plane(base + step_b), blue)


@dataclass(frozen=True, slots=True, eq=False)
class Cube:
    """红通道最快。数值存于不可修改的字节中，每次返回独立的只读数组视图。"""

    size: int
    digest: str
    title: str
    _data: bytes = field(repr=False)

    @property
    def values(self):
        return np.frombuffer(self._data, dtype=np.float64).reshape(self.size**3, 3)

    def evaluate(self, inputs, method="tetrahedral"):
        """在编码 sRGB 中求值，保留 (..., 3) 形状，不施加额外传递曲线。"""
        if type(method) is not str or method not in ("tetrahedral", "trilinear"):
            raise ValueError("请选择四面体或三线性插值")
        rgb = np.asarray(inputs)
        if (not rgb.size or rgb.shape[-1:] != (3,) or rgb.dtype.kind not in "fiu"
                or not np.isfinite(rgb).all() or rgb.min() < 0 or rgb.max() > 1):
            raise ValueError("需要 0 至 1 的有限 RGB 三元组")
        values = self.values
        n = self.size
        strides = np.array([1, n, n * n])
        flat = rgb.reshape(-1, 3)
        out = np.empty(flat.shape, dtype=np.float64)
        for start in range(0, len(flat), _BLOCK_SIZE):
            block = slice(start, start + _BLOCK_SIZE)
            q = flat[block].astype(np.float64, copy=False) * (n - 1)
            low = np.minimum(q.astype(np.int32), n - 2)
            frac = q - low
            base = low @ strides
            if method == "trilinear":
                out[block] = _trilinear(values, base, strides, frac)
                continue

            axes = np.argsort(-frac, axis=1, kind="stable")
            a, b, c = np.take_along_axis(frac, axes, axis=1).T
            weights = np.column_stack((1 - a, a - b, b - c, c))
            # 从低角依次沿三个轴前进到高角。相等分量之间的边权为零。
            corners = np.column_stack((base, strides[axes])).cumsum(axis=1)
            tetra = values[corners]
            interpolated = np.einsum("ij,ijk->ik", weights, tetra)
            # 仅比较权重非零的顶点，避免常量通道在量化边界产生舍入误差。
            anchor = tetra[np.arange(len(q)), weights.argmax(axis=1)]
            same = ((tetra == anchor[:, None, :]) | (weights[:, :, None] == 0)).all(axis=1)
            out[block] = np.where(same, anchor, interpolated)
        np.clip(out, 0, 1, out=out)
        return out.reshape(rgb.shape)


def parse(data: bytes) -> Cube:
    """解析一张 2³ 至 65³ 的三维表。标题可缺省，摘要覆盖传入的所有字节。

    最多 16 MiB，每行至多 250 字节，除数据外至多 4096 行。
    """
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("请传入非空且不超过 16 MiB 的 .cube 字节")
    seen = set()
    size, title, rows, number = 0, "", 0, 0
    values = None
    for number, line in _lines(data):
        parts = line.split()
        if number - rows > _EXTRA_LINES and (not parts or parts[0] in _HEADERS):
            raise ValueError(f"第 {number} 行使表头、空行和注释合计超过 {_EXTRA_LINES} 行")
        if not parts:
            continue
        key, *args = parts
        if key in _HEADERS:
            if rows:
                raise ValueError(f"第 {number} 行的 {key} 必须写在采样数据之前")
            if key in seen:
                raise ValueError(f"第 {number} 行重复声明 {key}")
            seen.add(key)
            if key == "TITLE":
                match = _TITLE.fullmatch(line)
                if not match:
                    raise ValueError(f"第 {number} 行标题须用双引号包围")
                title = match[1]
            elif key == "LUT_3D_SIZE":
                if (len(args) != 1 or not re.fullmatch(r"[0-9]+", args[0])
                        or not 2 <= int(args[0]) <= MAX_SIZE):
                    raise ValueError(f"第 {number} 行的 LUT_3D_SIZE 需要一个 2 至 {MAX_SIZE} 的整数边长")
                size = int(args[0])
            else:
                expected = int(key == "DOMAIN_MAX")
                if len(args) != 3 or any(not _NUMBER.fullmatch(t) or Decimal(t) != expected for t in args):
                    raise ValueError(f"第 {number} 行输入域不支持，只接受 {key} {expected} {expected} {expected}")
            continue
        if _KEYWORD.fullmatch(key) and key.upper() not in _NONFINITE:
            _unsupported(key, number)
        if not size:
            raise ValueError(f"第 {number} 行采样前缺少 LUT_3D_SIZE 表头")
        if len(args) != 2:
            raise ValueError(f"第 {number} 行应有 3 个 RGB 输出值，实际有 {len(parts)} 项")
        if rows >= size**3:
            raise ValueError(f"第 {number} 行多出采样，{size}³ 表只需 {size**3} 行数据")
        if values is None:
            values = np.empty((size**3, 3), dtype=np.float64)
        values[rows] = (_unit(key, number, "R"), _unit(args[0], number, "G"), _unit(args[1], number, "B"))
        rows += 1
    if not size:
        raise ValueError(f"读至第 {max(number, 1)} 行未找到 LUT_3D_SIZE 表头")
    if rows != size**3:
        raise ValueError(f"第 {number} 行后文件结束，{size}³ 表需要 {size**3} 行采样，实际有 {rows} 行")
    return Cube(size, sha256(data).hexdigest(), title, values.tobytes())


def preview_rgb8(table: Cube | bytes, rgb, method="tetrahedral") -> np.ndarray:
    """用 .cube 字节或已解析的表预览整数 RGB 色块或图像。

    输入形状为 (..., 3)，通道取值 0 至 255。返回同形状的新 uint8 数组，
    四舍五入到最近的整数。预览多张图像时可先调用 parse 复用同一张表。
    """
    if isinstance(table, bytes):
        table = parse(table)
    if not isinstance(table, Cube):
        raise ValueError("需要 .cube 字节或已解析的三维表")
    pixels = np.asarray(rgb)
    if (not pixels.size or pixels.shape[-1:] != (3,) or pixels.dtype.kind not in "iu"
            or pixels.min() < 0 or pixels.max() > 255):
        raise ValueError("需要 0 至 255 的整数 RGB 三元组")
    flat = pixels.reshape(-1, 3)
    result = np.empty(flat.shape, dtype=np.uint8)
    for start in range(0, len(flat), _BLOCK_SIZE):
        block = slice(start, start + _BLOCK_SIZE)
        mapped = table.evaluate(flat[block] / 255.0, method=method)
        result[block] = np.floor(mapped * 255.0 + 0.5)
    return result.reshape(pixels.shape)
