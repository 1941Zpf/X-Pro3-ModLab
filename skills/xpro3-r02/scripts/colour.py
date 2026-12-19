# 仅限非商业学习、研究和交流，禁止商用。见包内 LICENSE。
"""离线颜色实验。输入仅限数值参数，所有样本在内存中合成。"""

import argparse
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from itertools import permutations, product
import json
import math


# 自造坐标。源轴末段短一格，目标轴同时改变原点和跨度。
SOURCE = tuple(37 * i for i in range(16)) + (37 * 16 - 1,)
TARGET = tuple(11 + 23 * i for i in range(16))
MAX_CODE = (1 << 12) - 1


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def check_axis(axis):
    require(2 <= len(axis) <= 33, "每轴需要 2 至 33 个坐标")
    require(all(integer(x, -(1 << 31), (1 << 31) - 1) for x in axis),
            "坐标须为有符号 32 位整数")
    require(all(a < b for a, b in zip(axis, axis[1:])), "坐标须严格递增")


def check_peak(peak):
    require(integer(peak, 1, 65535), "输出上限须在 1 至 65535 之间")


def nearest(q):
    """非负有理数的最近整数，正好半码时向上。"""
    whole, rem = divmod(q.numerator, q.denominator)
    return whole + (rem * 2 >= q.denominator)


def xyz(axis):
    for z, y, x in product(axis, repeat=3):
        yield x, y, z


@dataclass(frozen=True)
class Cube:
    axis: tuple
    peak: int
    nodes: tuple

    def __post_init__(self):
        check_axis(self.axis)
        check_peak(self.peak)
        require(len(self.nodes) == len(self.axis) ** 3, "有效节点数不符")
        require(all(len(p) == 3 and all(integer(c, 0, self.peak) for c in p)
                    for p in self.nodes), "节点须有三个域内整数分量")


def unpad(axis, peak, records):
    """三个高端面为填充，第四分量保留。黑色也可以是有效节点。"""
    check_axis(axis)
    n = len(axis)
    require(len(records) == (n + 1) ** 3, "含填充的尺寸不符")
    nodes = []
    for index, row in zip(xyz(range(n + 1)), records):
        require(len(row) == 4 and integer(row[3], 0, 0), "第四分量应为零")
        if n in index:
            require(all(integer(c, 0, 0) for c in row), "填充面非零")
        else:
            nodes.append(row[:3])
    return Cube(axis, peak, tuple(nodes))


def synthetic(name, axis, peak):
    """两组任意多项式，只用于区分配置、轴和输出顺序。"""
    check_axis(axis)
    check_peak(peak)
    require(name in ("NN", "RA"), "未知实验组")
    d = axis[-1] - axis[0]
    rows = []
    for index in xyz(range(len(axis) + 1)):
        if len(axis) in index:
            rows.append((0, 0, 0, 0))
            continue
        x, y, z = (axis[i] - axis[0] for i in index)
        if name == "NN":
            terms = (5*x*d + 2*y*y + y*z, x*z + 4*y*d + 3*z*z, 2*x*x + x*y + 5*z*d)
        else:
            terms = (4*x*d + 3*z*z + x*y, 5*y*d + 2*x*x + y*z, 4*z*d + 3*y*y + x*z)
        rows.append(tuple(nearest(Fraction(v * peak, 8*d*d)) for v in terms) + (0,))
    return unpad(axis, peak, rows)


def bracket(axis, q):
    """返回邻点下标和整数权重，分母是权重和。禁止外推。"""
    require(axis[0] <= q <= axis[-1], "采样坐标越界")
    left = min(bisect_right(axis, q) - 1, len(axis) - 2)
    t = Fraction(q - axis[left], axis[left + 1] - axis[left])
    return ((left, t.denominator - t.numerator), (left + 1, t.numerator))


def samples(cube, axis, peak):
    """把查询轴两端对齐到源域。八角按整数权重累加，保留输出分数。"""
    check_axis(axis)
    check_peak(peak)
    a = cube.axis
    n = len(a)
    scale = Fraction(a[-1] - a[0], axis[-1] - axis[0])
    pairs = [bracket(a, a[0] + (u - axis[0]) * scale) for u in axis]
    for bx, by, bz in xyz(pairs):
        acc = [0, 0, 0]
        mass = 0
        for (i, wx), (j, wy), (k, wz) in product(bx, by, bz):
            weight = wx * wy * wz
            node = cube.nodes[i + n * (j + n * k)]
            mass += weight
            for channel in range(3):
                acc[channel] += weight * node[channel]
        yield tuple(Fraction(v * peak, mass * cube.peak) for v in acc)


def resample(cube, axis, peak):
    nodes = tuple(tuple(map(nearest, row)) for row in samples(cube, axis, peak))
    return Cube(axis, peak, nodes)


def corner_matches(source, target):
    """计数有多少种输入排列、方向、输出排列可同时解释八角。"""
    corners = tuple(product((0, 1), repeat=3))
    orders = tuple(permutations(range(3)))

    def endpoints(cube):
        n = len(cube.axis)
        return {(x, y, z): cube.nodes[(n-1)*(x + n*y + n*n*z)] for x, y, z in corners}

    scaled = {p: tuple(nearest(Fraction(v * target.peak, source.peak)) for v in row)
              for p, row in endpoints(source).items()}
    expected = endpoints(target)
    require(scaled == expected, "原序八角不匹配")
    count = 0
    for axes, flip, outputs in product(orders, corners, orders):
        for p in corners:
            row = scaled[tuple(p[i] ^ bit for i, bit in zip(axes, flip))]
            if tuple(row[i] for i in outputs) != expected[p]:
                break
        else:
            count += 1
    return count


def errors(reference, rows, rounded=False, limit=None):
    """在同一坐标和码域比较，P95 用向上取整的秩。"""
    require(len(reference.nodes) == len(rows), "比较节点数不符")
    diffs = []
    for a, b in zip(reference.nodes, rows):
        require(len(b) == 3, "比较分量数不符")
        diffs.extend(abs(x - (nearest(y) if rounded else y)) for x, y in zip(a, b))
    count = len(diffs)
    worst = max(range(count), key=diffs.__getitem__)
    if limit is not None:
        require(diffs[worst] <= limit, "误差超过指定上限")
    node, channel = divmod(worst, 3)
    axis = reference.axis
    plane_row, i = divmod(node, len(axis))
    k, j = divmod(plane_row, len(axis))
    coords = (axis[i], axis[j], axis[k], channel)
    ordered = sorted(map(float, diffs))
    return dict(count=count, changed=sum(v != 0 for v in diffs),
                mae=round(math.fsum(ordered) / count, 6),
                rms=round(math.sqrt(math.fsum(v*v for v in ordered) / count), 6),
                p95=round(ordered[(95 * count - 1) // 100], 6),
                maximum=round(ordered[-1], 6),
                worst_xyz_channel=coords if ordered[-1] else None)


def experiment(name, src_axis, dst_axis, src_peak, dst_peak):
    source = synthetic(name, src_axis, src_peak)
    target = resample(source, dst_axis, dst_peak)
    back = tuple(samples(target, src_axis, src_peak))
    quant = errors(target, tuple(samples(source, dst_axis, dst_peak)), limit=Fraction(1, 2))
    # 负例一保留节点次序却丢弃真实坐标。负例二对调输入的 x 和 z。
    uniform = Cube(tuple(range(len(src_axis))), src_peak, source.nodes)
    wrong = resample(uniform, dst_axis, dst_peak)
    n = len(dst_axis)
    swapped = tuple(target.nodes[k + n * (j + n * i)] for i, j, k in xyz(range(n)))
    return target, dict(corner_matches=corner_matches(source, target),
                        quantization=quant, back=errors(source, back),
                        back_rounded=errors(source, back, True),
                        uniform_source=errors(target, wrong.nodes),
                        swap_xz=errors(target, swapped))


def signed(word, bits):
    require(integer(bits, 2, 16) and integer(word, 0, (1 << bits) - 1), "有符号字段超宽")
    return word - (1 << bits) if word >= (1 << (bits - 1)) else word


def matrix_demo():
    # 任意零和扰动加在单位阵上。行和不变，非中性色能暴露列顺序错误。
    changes = ((7, -9, 2), (5, 8, -13), (-4, 1, 3))
    values = tuple(v + 256 * (i == j) for i, row in enumerate(changes)
                   for j, v in enumerate(row))
    narrow = [v % (1 << 13) for v in values]
    wide = [v % (1 << 16) for v in values]
    decoded = [signed(v, 13) for v in narrow]
    extended = [signed(v, 16) for v in wide]
    require(decoded == extended == list(values), "符号还原失败")
    rows = [decoded[i:i+3] for i in range(0, 9, 3)]
    probe = (2, 5, 11)

    def apply(vector):
        return [sum(a*b for a, b in zip(row, vector)) for row in rows]

    return dict(unsigned_mismatches=sum(a != b for a, b in zip(narrow, wide)),
                signed_mismatches=sum(a != b for a, b in zip(decoded, extended)),
                row_sums=apply((1, 1, 1)), swapped_detected=apply(probe) != apply(probe[::-1]))


def blend(left, right, weight):
    """色调差值加偏置后向零截断，不能直接对负数用整除。"""
    require(integer(weight, 0, 128), "曲线权重越界")
    require(len(left) == len(right) == 40, "需要两条 40 点曲线")
    out = []
    for a, b in zip(left, right):
        require(integer(a, 0, 65535) and integer(b, 0, 65535), "曲线点越界")
        bias = (b - a) * weight + 64
        step = abs(bias) // 128
        out.append(min(65535, a - step if bias < 0 else a + step))
    return tuple(out)


def splice(shadow, highlight, cut):
    require(len(shadow) == len(highlight) == 40 and integer(cut, 0, 40), "曲线或切分点无效")
    return shadow[:cut] + highlight[cut:]


def resolve(bank, request, known_missing=()):
    """None 表示合法空组。仅明确允许的缺号可走本库首条。"""
    require(bank and next(iter(bank)) == "base", "曲线库缺少首记录")
    if request is None:
        return bank["base"], "empty"
    if request in bank:
        return bank[request], "hit"
    require(request in known_missing, "未核实的缺号")
    return bank["base"], "local_first"


def curve_demo():
    primary = {"base": tuple(i*i + 17 for i in range(40))}
    other = {"base": tuple(71 + i for i in range(40)),
             "low": tuple(100 + i*i for i in range(40)),
             "high": tuple(303 + 3*i*i for i in range(40))}
    report = {}
    for name, bank in (("special", primary), ("control", other)):
        a, reason = resolve(bank, "low", ("low", "high"))
        b, second = resolve(bank, "high", ("low", "high"))
        require(reason == second, "两侧路径不符合实验设计")
        levels = [blend(a, b, nearest(Fraction(i * 128, 6))) for i in range(7)]
        joins = [splice(s, h, 19) for s, h in product(levels, repeat=2)]
        report[name] = dict(route=reason, pairs=len(joins), distinct=len(set(joins)))
    return report


@dataclass
class Menu:
    saved: str
    cursor: str

    def close(self, confirm):
        if confirm:
            self.saved = self.cursor
        self.cursor = self.saved


def capture(shot, tables, passes):
    """合成普通照片。None 为不涉及颜色的处理，错帧或错表使确认失败。"""
    frame, name = shot
    require(name in tables, "未知拍摄配置")
    confirmed = False
    for event in passes:
        if event is None:
            continue
        if event != (frame, tables[name]):
            return frame, None
        confirmed = True
    return frame, name if confirmed else None


def playback(current, published):
    if published and published[0] == current and published[1] in ("NN", "RA"):
        return published[1]
    return None


def frame_demo(frame, selected, later, tables):
    menu = Menu(later, selected)
    preview = menu.cursor
    menu.close(False)
    cancelled = menu.cursor
    menu.cursor = selected
    menu.close(True)
    shot = (frame, menu.saved)
    menu.cursor = later
    menu.close(True)
    record = capture(shot, tables, [(frame, tables[shot[1]]), None])
    failed = capture(shot, tables, [(frame, tables[menu.saved]), None])
    return dict(preview=preview, cancelled=cancelled, at_shutter=shot[1],
                later_menu=menu.saved, playback=playback(frame, record),
                after_switch=playback(frame + 1, record), wrong_lut=playback(frame, failed))


def demo(src_axis=SOURCE, dst_axis=TARGET, src_peak=MAX_CODE, dst_peak=MAX_CODE):
    report = dict(synthetic=True, source=dict(axis=src_axis, peak=src_peak),
                  target=dict(axis=dst_axis, peak=dst_peak),
                  matrix=matrix_demo(), curves=curve_demo(), profiles={}, frames=[])
    tables = {}
    for name in ("NN", "RA"):
        tables[name], report["profiles"][name] = experiment(name, src_axis, dst_axis, src_peak, dst_peak)
    require(tables["NN"] != tables["RA"], "当前参数使两组目标表相同，无法核对身份")
    for frame, (selected, later) in enumerate((("NN", "RA"), ("RA", "NN"))):
        report["frames"].append(frame_demo(frame, selected, later, tables))
    return report


def summary(result):
    print("离线合成实验，统计单位为码值，不代表照片色差。")
    for side, label in (("source", "源"), ("target", "目标")):
        axis = result[side]["axis"]
        print(f"{label}网格 {len(axis)}³，坐标 {axis[0]} 至 {axis[-1]}，输出上限 {result[side]['peak']}")
    for name, stats in result["profiles"].items():
        print(f"\n{name} 八角匹配 {stats['corner_matches']}/288 种排列与方向")
        if stats["corner_matches"] > 1:
            print("八角无法唯一确定轴序。请增加非对称内点或提高输出精度后再核对。")
        print("实验  变化分量/总数    MAE       RMS       P95       最大值")
        for key, label in (("quantization", "量化"), ("back", "回查"), ("back_rounded", "取整"),
                           ("uniform_source", "等距"), ("swap_xz", "换轴")):
            e = stats[key]
            print(f"{label}  {e['changed']:5}/{e['count']:<5}  {e['mae']:9.4f} {e['rms']:9.4f}"
                  f" {e['p95']:9.4f} {e['maximum']:9.4f}")
    m = result["matrix"]
    print(f"\n矩阵按无符号比较有 {m['unsigned_mismatches']} 项差异，恢复符号后有 {m['signed_mismatches']} 项。")
    for key, label in (("special", "本库首条回退"), ("control", "同名请求在另一库命中")):
        item = result["curves"][key]
        print(f"{label}，{item['pairs']} 种组合得到 {item['distinct']} 种曲线。")
    for f in result["frames"]:
        print(f"预览 {f['preview']}，取消回到 {f['cancelled']}。确认拍摄 {f['at_shutter']} 后改选"
              f" {f['later_menu']}，回放 {f['playback']}，换片后{f['after_switch'] or '无标记'}，"
              f"错表时{f['wrong_lut'] or '无标记'}。")


def parse_axis(text):
    try:
        return tuple(map(int, text.split(",")))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("坐标须为逗号分隔的整数，不能留空") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("demo",), help="运行两组合成样本与负例")
    parser.add_argument("--src-axis", type=parse_axis, default=SOURCE, help="逗号分隔的源坐标")
    parser.add_argument("--dst-axis", type=parse_axis, default=TARGET, help="逗号分隔的目标坐标")
    parser.add_argument("--src-max", type=int, default=MAX_CODE, help="源分量上限")
    parser.add_argument("--dst-max", type=int, default=MAX_CODE, help="目标分量上限")
    parser.add_argument("--json", action="store_true", help="输出含峰值坐标的 JSON")
    options = parser.parse_args(argv)
    try:
        result = demo(options.src_axis, options.dst_axis, options.src_max, options.dst_max)
    except ValueError as exc:
        parser.error(str(exc))
    if options.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        summary(result)


if __name__ == "__main__":
    main()
