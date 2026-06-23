"""
纯几何数学工具模块。

提供矩形间关系判断的纯函数，是整个布局推断引擎的数学基础。
所有函数均为无副作用的纯函数，输入输出均为 dict。
"""

from typing import Any


# 坐标容差（px），用于对抗移动端 UI 的亚像素 Padding 差异
TOLERANCE = 5

# Flexbox 分组判定阈值：投影重叠比例需超过此值
OVERLAP_THRESHOLD = 0.5


def _rect_to_tuple(rect: dict[str, Any]) -> tuple[int, int, int, int]:
    """将 {x, y, w, h} 转为 (x1, y1, x2, y2)，方便计算。"""
    x, y, w, h = int(rect["x"]), int(rect["y"]), int(rect["w"]), int(rect["h"])
    return (x, y, x + w, y + h)


def is_contained(
    rect_inner: dict[str, Any],
    rect_outer: dict[str, Any],
    tolerance: int = TOLERANCE,
) -> bool:
    """
    判断 rect_inner 是否完全位于 rect_outer 内部（带容差）。

    移动端 UI 存在细微 Padding 差异，不能做绝对 == 比较。
    因此每条边都允许 tolerance px 的误差。

    Args:
        rect_inner: 内框 {x, y, w, h}
        rect_outer: 外框 {x, y, w, h}
        tolerance:   每条边的容差（默认 5px）

    Returns:
        True 如果内框在外框内部（含容差），否则 False
    """
    ix1, iy1, ix2, iy2 = _rect_to_tuple(rect_inner)
    ox1, oy1, ox2, oy2 = _rect_to_tuple(rect_outer)

    return (
        ix1 >= ox1 - tolerance
        and iy1 >= oy1 - tolerance
        and ix2 <= ox2 + tolerance
        and iy2 <= oy2 + tolerance
    )


def get_y_overlap(rect1: dict[str, Any], rect2: dict[str, Any]) -> float:
    """
    计算两个矩形在 Y 轴上的投影重叠比例。

    重叠比例 = overlap_height / min(h1, h2)

    用于判断两个节点是否在同一"行"（Row）上。

    Args:
        rect1, rect2: {x, y, w, h}

    Returns:
        0.0 ~ 1.0 的重叠比例。若无重叠则为 0.0。
    """
    _, y1a, _, y2a = _rect_to_tuple(rect1)
    _, y1b, _, y2b = _rect_to_tuple(rect2)

    overlap_start = max(y1a, y1b)
    overlap_end = min(y2a, y2b)
    overlap_height = max(0, overlap_end - overlap_start)

    min_height = min(y2a - y1a, y2b - y1b)
    if min_height <= 0:
        return 0.0

    return overlap_height / min_height


def get_x_overlap(rect1: dict[str, Any], rect2: dict[str, Any]) -> float:
    """
    计算两个矩形在 X 轴上的投影重叠比例。

    重叠比例 = overlap_width / min(w1, w2)

    用于判断两个节点是否在同一"列"（Column）上。

    Args:
        rect1, rect2: {x, y, w, h}

    Returns:
        0.0 ~ 1.0 的重叠比例。若无重叠则为 0.0。
    """
    x1a, _, x2a, _ = _rect_to_tuple(rect1)
    x1b, _, x2b, _ = _rect_to_tuple(rect2)

    overlap_start = max(x1a, x1b)
    overlap_end = min(x2a, x2b)
    overlap_width = max(0, overlap_end - overlap_start)

    min_width = min(x2a - x1a, x2b - x1b)
    if min_width <= 0:
        return 0.0

    return overlap_width / min_width
