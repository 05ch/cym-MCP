"""
脱敏与结构指纹核心模块。

三大职责:
1. 解析 Appium XML 并彻底抹除隐私文本/ID
2. 计算抗抖动的结构指纹 Hash（防死循环）
3. 生成纯骨架矩形图（零隐私泄漏）
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from lxml import etree
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# 1. XML 清理与解析
# ---------------------------------------------------------------------------

# Android 需要强制抹除的属性
_ANDROID_PII_ATTRS = {"text", "content-desc", "resource-id", "hint"}

# iOS 需要强制抹除的属性（内容元素）
_IOS_PII_ATTRS = {"label", "name", "value"}

# 系统 UI 的白名单 class —— 保留 label，因为 label = "Back"/"More" 不涉及用户隐私
_IOS_SYSTEM_UI_CLASSES = {
    "XCUIElementTypeNavigationBar",
    "XCUIElementTypeButton",
    "XCUIElementTypeTabBar",
    "XCUIElementTypeTab",
    "XCUIElementTypeToolbar",
    "XCUIElementTypeSegmentedControl",
    "XCUIElementTypeSwitch",
    "XCUIElementTypePageIndicator",
    "XCUIElementTypeAlert",
    "XCUIElementTypeSheet",
}

_ANDROID_SYSTEM_UI_CLASSES = {
    "android.widget.ImageButton",
    "android.widget.Toolbar",
    "androidx.appcompat.widget.Toolbar",
    "android.widget.TabHost",
    "android.widget.TabWidget",
}

# 跨平台保留的结构属性
_KEEP_ATTRS = {"class", "type", "bounds", "clickable", "accessible",
               "enabled", "focused", "scrollable", "checkable", "checked"}


def _parse_android_bounds(raw: str) -> list[int]:
    """解析 Android bounds 格式: '[x1,y1][x2,y2]' -> [x1, y1, x2, y2]"""
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", raw)
    if not m:
        raise ValueError(f"无法解析 Android bounds: {raw}")
    return [int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))]


def _parse_ios_bounds(raw: str) -> list[int]:
    """解析 iOS bounds 格式: '{x, y}, {width, height}' 或字典形式"""
    # 格式 1: "{{x, y}, {width, height}}"  (XCUITest 标准格式)
    m = re.match(r"\{\{?(\d+),\s*(\d+)\}?,\s*\{(\d+),\s*(\d+)\}\}?", raw)
    if m:
        x, y, w, h = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        return [x, y, x + w, y + h]

    # 格式 2: JSON 对象 {"x": ..., "y": ..., "width": ..., "height": ...}
    try:
        d = json.loads(raw)
        return [int(d["x"]), int(d["y"]), int(d["x"]) + int(d["width"]), int(d["y"]) + int(d["height"])]
    except (json.JSONDecodeError, KeyError):
        raise ValueError(f"无法解析 iOS bounds: {raw}")


def _collect_bounds_and_classes(node: dict, bounds_list: list, class_seq: list) -> None:
    """递归收集所有节点的 bounds 和 class 序列（用于后续 Hash 和骨架图）。"""
    b = node.get("bounds")
    cls = node.get("class", "Unknown")
    if b and len(b) == 4:
        # 附带 class 信息，供骨架图过滤用
        bounds_list.append((b, cls))
    class_seq.append(cls)
    for child in node.get("children", []):
        _collect_bounds_and_classes(child, bounds_list, class_seq)


def clean_and_parse_xml(page_source: str, platform: str) -> dict:
    """
    解析 Appium page_source XML 并彻底脱敏。

    Args:
        page_source: Appium driver.page_source 的 XML 字符串。
        platform:   'android' 或 'ios'。

    Returns:
        脱敏后的嵌套 dict 树，结构为:
        {
            "class": "...",
            "bounds": [x1, y1, x2, y2],
            "clickable": bool,
            "children": [...]
        }
    """
    platform = platform.lower()
    if platform not in ("android", "ios"):
        raise ValueError(f"不支持的平台: {platform}，仅支持 'android' / 'ios'")

    pii_attrs = _ANDROID_PII_ATTRS if platform == "android" else _IOS_PII_ATTRS
    root = etree.fromstring(page_source.encode("utf-8"))

    def _parse_node(elem) -> dict | None:
        node: dict[str, Any] = {"children": []}

        # --- 提取 class ---
        cls = elem.get("class") or elem.get("type")
        if cls is None:
            # iOS XCUITest: tag 名即 class（如 XCUIElementTypeButton）
            tag = elem.tag
            if tag and tag not in ("hierarchy", "AppiumAUT"):
                cls = tag
        if cls is None:
            # 跳过纯包装节点（如 <hierarchy> 根、<AppiumAUT> 根）
            for child in elem:
                parsed = _parse_node(child)
                if parsed:
                    node["children"].append(parsed)
            if len(node["children"]) == 1:
                # 恰好一个子节点 → 直接解包返回，避免无意义的 wrapper 层
                return node["children"][0]
            return node if node["children"] else None
        node["class"] = cls

        # --- 清洗 bounds ---
        raw_bounds = elem.get("bounds")
        if raw_bounds:
            try:
                if platform == "android":
                    node["bounds"] = _parse_android_bounds(raw_bounds)
                else:
                    node["bounds"] = _parse_ios_bounds(raw_bounds)
            except ValueError:
                node["bounds"] = [0, 0, 0, 0]
        else:
            # 新版 Appium XCUITest 直接用 x/y/width/height 属性
            x = elem.get("x")
            y = elem.get("y")
            w = elem.get("width")
            h = elem.get("height")
            if x is not None and y is not None and w is not None and h is not None:
                node["bounds"] = [
                    int(float(x)), int(float(y)),
                    int(float(x)) + int(float(w)),
                    int(float(y)) + int(float(h)),
                ]
            else:
                node["bounds"] = [0, 0, 0, 0]

        # --- 保留结构属性，抹除隐私属性 ---
        system_ui_classes = _IOS_SYSTEM_UI_CLASSES if platform == "ios" else _ANDROID_SYSTEM_UI_CLASSES
        is_system_ui = cls in system_ui_classes

        for attr_name, attr_val in elem.attrib.items():
            if attr_name in pii_attrs:
                # 系统 UI 控件（如导航栏按钮）的 label 不是用户 PII，保留用于 icon 推断
                if is_system_ui:
                    node[attr_name] = attr_val
                    continue
                continue  # 抹除
            if attr_name in _KEEP_ATTRS and attr_name not in ("class", "type", "bounds"):
                # 布尔属性转换
                if attr_val.lower() in ("true", "false"):
                    node[attr_name] = attr_val.lower() == "true"
                else:
                    node[attr_name] = attr_val

        # --- 递归子节点 ---
        for child in elem:
            parsed = _parse_node(child)
            if parsed:
                node["children"].append(parsed)

        return node

    result = _parse_node(root)
    return result if result else {"class": "Root", "bounds": [0, 0, 0, 0], "children": []}


# ---------------------------------------------------------------------------
# 2. 结构指纹 Hash
# ---------------------------------------------------------------------------

_LIST_COLLAPSE_THRESHOLD = 3       # 连续出现次数阈值
_LIST_COLLAPSE_MARKER = "<List_Item_Collection>"


def compute_structure_hash(cleaned_tree: dict) -> str:
    """
    基于脱敏树的 class 层级结构计算 MD5 指纹。

    防抖策略:
    - 同一父节点下连续 ≥3 个同名 class 子节点，折叠为一个 <List_Item_Collection> 标记。
    - 这确保瀑布流 / Feed 流中列表项数量变化不会导致 Hash 变化。

    Args:
        cleaned_tree: clean_and_parse_xml 的输出。

    Returns:
        32 位小写 MD5 hex 字符串。
    """

    def _build_signature(node: dict) -> str:
        parts = [node.get("class", "?")]

        children = node.get("children", [])
        if not children:
            return parts[0]

        # --- 列表项折叠 ---
        collapsed: list[str] = []
        i = 0
        while i < len(children):
            cls = children[i].get("class", "?")
            # 统计连续同名节点
            j = i + 1
            while j < len(children) and children[j].get("class", "?") == cls:
                j += 1
            run_len = j - i
            if run_len >= _LIST_COLLAPSE_THRESHOLD:
                collapsed.append(_LIST_COLLAPSE_MARKER)
            else:
                # 展开每个子节点的签名
                for k in range(i, j):
                    collapsed.append(_build_signature(children[k]))
            i = j

        parts.append("[" + ",".join(collapsed) + "]")
        return "".join(parts)

    sig = _build_signature(cleaned_tree)
    return hashlib.md5(sig.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 3. 骨架图绘制
# ---------------------------------------------------------------------------

SKELETON_BG = (255, 255, 255)       # 纯白背景
SKELETON_FILL = (229, 229, 234)     # 浅灰填色 (#E5E5EA) — 叶子元素
SKELETON_OUTLINE = (180, 180, 186)  # 边框颜色 — 容器元素
SKELETON_LEAF_FILL = (200, 200, 206)  # 重要交互元素的深色填充


def _is_leaf(node: dict) -> bool:
    """判断节点是否为叶子（无子节点或子节点都无 bounds）。"""
    children = node.get("children", [])
    if not children:
        return True
    return not any(c.get("bounds") and len(c.get("bounds", [])) == 4 for c in children)


def _collect_bounds_with_depth(node: dict, results: list, depth: int = 0) -> None:
    """递归收集所有节点的 bounds、class、是否叶子、深度。"""
    b = node.get("bounds")
    cls = node.get("class", "Unknown")
    if b and len(b) == 4:
        results.append({
            "bounds": b,
            "class": cls,
            "is_leaf": _is_leaf(node),
            "depth": depth,
        })
    for child in node.get("children", []):
        _collect_bounds_with_depth(child, results, depth + 1)


def draw_skeleton_image(
    cleaned_tree: dict,
    output_path: str,
    screen_size: tuple[int, int] = (1080, 2400),
) -> str:
    """
    基于脱敏树的所有 bounds 绘制灰色矩形骨架图。

    新策略 (优化):
    - 叶子节点 (Button/Text/Image): 填色 + 边框，确保可见
    - 容器节点 (Container/ScrollView/Window): 只画边框，不遮挡内部
    - 按深度排序：深层（小元素）后画，覆盖在浅层（大容器）之上
    - 全屏包裹器 (>95%): 跳过不画
    """
    _CONTAINER_CLASSES = {
        "XCUIElementTypeOther", "XCUIElementTypeWindow", "XCUIElementTypeGroup",
        "XCUIElementTypeApplication", "android.view.ViewGroup", "android.view.View",
        "android.widget.FrameLayout", "android.widget.LinearLayout",
        "android.widget.RelativeLayout", "android.widget.ConstraintLayout",
        "XCUIElementTypeScrollView", "XCUIElementTypeNavigationBar",
        "XCUIElementTypeToolbar", "XCUIElementTypeTabBar",
        "Container", "ScrollView",
    }

    items: list[dict] = []
    _collect_bounds_with_depth(cleaned_tree, items)

    if not items:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", screen_size, SKELETON_BG).save(output_path, "PNG")
        return output_path

    screen_area = screen_size[0] * screen_size[1]
    max_area_threshold = 0.95 * screen_area

    img = Image.new("RGB", screen_size, SKELETON_BG)
    draw = ImageDraw.Draw(img)

    # 按深度降序排列: 叶子元素最后画（在最上层）
    items.sort(key=lambda x: x["depth"], reverse=True)

    for item in items:
        b = item["bounds"]
        x1, y1, x2, y2 = b
        x1 = max(0, min(x1, screen_size[0]))
        y1 = max(0, min(y1, screen_size[1]))
        x2 = max(0, min(x2, screen_size[0]))
        y2 = max(0, min(y2, screen_size[1]))
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue

        box_area = (x2 - x1) * (y2 - y1)
        if box_area > max_area_threshold:
            continue  # 全屏包裹器跳过

        cls = item["class"]
        is_container = cls in _CONTAINER_CLASSES
        is_leaf = item["is_leaf"]

        if is_container:
            # 容器: 只画浅边框，不填色
            draw.rectangle([x1, y1, x2, y2], outline=SKELETON_OUTLINE)
        elif is_leaf:
            # 叶子元素: 深色填充 + 边框
            draw.rectangle([x1, y1, x2, y2], fill=SKELETON_LEAF_FILL, outline=SKELETON_OUTLINE)
        else:
            # 非容器非叶子: 浅填充
            draw.rectangle([x1, y1, x2, y2], fill=SKELETON_FILL, outline=SKELETON_OUTLINE)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, "PNG")
    return output_path
