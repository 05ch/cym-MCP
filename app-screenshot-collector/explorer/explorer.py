"""
BFS 探索引擎
负责可点击元素筛选、action_key 生成、队列管理，支持 Android + iOS
"""

import re
from typing import Dict, List, Optional, Set
from xml.etree import ElementTree as ET


# ══════════════════════════════════════════════════════════
# 平台常量
# ══════════════════════════════════════════════════════════

ANDROID_PRIORITY_KEYWORDS = [
    "Button", "ImageButton", "Tab", "MenuItem", "CardView",
    "RecyclerView", "ListView", "TextView", "ImageView",
    "CheckedTextView", "AppCompatButton", "MaterialButton",
    "FloatingActionButton", "Chip", "NavigationView",
]

IOS_PRIORITY_TYPES = [
    "Button", "TabBar", "Cell", "Link", "TextField",
    "TextView", "SegmentedControl", "PageIndicator", "Stepper",
]

ANDROID_FILTER_KEYWORDS = ["ad", "ads", "advertisement", "banner_ad", "native_ad"]

IOS_FILTER_KEYWORDS = ["ad", "ads", "advertisement", "banner", "native_ad", "promoted"]

IOS_BOUNDS_RE = re.compile(r'\{?\{(\d+),(\d+)\},\{(\d+),(\d+)\}\}?')


def _platform_config(platform: str) -> dict:
    if platform == "ios":
        return {
            "class_attr": "type", "text_attr": "label",
            "desc_attr": "name", "id_attr": "identifier",
            "clickable_attr": "enabled",
            "priority": IOS_PRIORITY_TYPES,
            "filter_kw": IOS_FILTER_KEYWORDS,
        }
    return {
        "class_attr": "class", "text_attr": "text",
        "desc_attr": "content-desc", "id_attr": "resource-id",
        "clickable_attr": "clickable",
        "priority": ANDROID_PRIORITY_KEYWORDS,
        "filter_kw": ANDROID_FILTER_KEYWORDS,
    }


# ══════════════════════════════════════════════════════════
# 边界解析
# ══════════════════════════════════════════════════════════

def _parse_bounds(bounds_str: str, platform: str = "android") -> Optional[tuple]:
    if platform == "ios":
        match = IOS_BOUNDS_RE.search(bounds_str)
        if match:
            x, y, w, h = map(int, match.groups())
            return (x, y, x + w, y + h)
        parts = re.split(r'[,;]', bounds_str)
        if len(parts) >= 4:
            try:
                x, y, w, h = map(int, (p.strip() for p in parts[:4]))
                return (x, y, x + w, y + h)
            except ValueError:
                pass
        return None

    match = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds_str)
    if match:
        return tuple(map(int, match.groups()))
    return None


def _extract_bounds(node: ET.Element, platform: str = "android") -> str:
    if platform == "ios":
        x = node.attrib.get("x", "")
        y = node.attrib.get("y", "")
        w = node.attrib.get("width", "")
        h = node.attrib.get("height", "")
        if x and y and w and h:
            return f"{{{{{x},{y}}},{{{w},{h}}}}}"
        for attr in ("frame", "rect", "bounds"):
            val = node.attrib.get(attr, "")
            if val:
                return val
        return ""
    return node.attrib.get("bounds", "")


# ══════════════════════════════════════════════════════════
# 元素筛选
# ══════════════════════════════════════════════════════════

def _is_clickable_node(node: ET.Element, platform: str = "android") -> bool:
    if platform == "ios":
        node_type = node.attrib.get("type", "")
        return any(kw in node_type for kw in IOS_PRIORITY_TYPES)

    clickable = node.attrib.get("clickable", "").lower() == "true"
    if clickable:
        return True
    class_name = node.attrib.get("class", "")
    return any(kw in class_name for kw in ANDROID_PRIORITY_KEYWORDS)


def _should_filter_node(node: ET.Element, platform: str = "android") -> bool:
    config = _platform_config(platform)
    id_attr = config["id_attr"]
    text_attr = config["text_attr"]
    desc_attr = config["desc_attr"]

    bounds_str = _extract_bounds(node, platform)
    parsed = _parse_bounds(bounds_str, platform)
    if parsed:
        x1, y1, x2, y2 = parsed
        if x2 - x1 < 20 or y2 - y1 < 20 or x1 < 0 or y1 < 0:
            return True

    identifier = node.attrib.get(id_attr, "").lower()
    if any(kw in identifier for kw in config["filter_kw"]):
        return True

    text = node.attrib.get(text_attr, "").strip().lower()
    desc = node.attrib.get(desc_attr, "").strip().lower()
    if text in ("close", "关闭", "dismiss", "取消") or desc in ("close", "关闭", "dismiss", "取消"):
        return True

    return False


# ══════════════════════════════════════════════════════════
# Action Key
# ══════════════════════════════════════════════════════════

def generate_action_key(node: ET.Element, platform: str = "android") -> str:
    config = _platform_config(platform)
    identifier = node.attrib.get(config["id_attr"], "")
    text = node.attrib.get(config["text_attr"], "")
    desc = node.attrib.get(config["desc_attr"], "")
    bounds = _extract_bounds(node, platform)
    return f"{identifier}|{text or desc}|{bounds}"


# ══════════════════════════════════════════════════════════
# 主函数
# ══════════════════════════════════════════════════════════

def get_clickable_elements(
    xml_str: str,
    visited_actions: Optional[Set[str]] = None,
    platform: str = "android",
) -> List[Dict]:
    if visited_actions is None:
        visited_actions = set()

    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return []

    config = _platform_config(platform)
    elements = []

    for node in root.iter():
        if not _is_clickable_node(node, platform):
            continue
        if _should_filter_node(node, platform):
            continue

        text = node.attrib.get(config["text_attr"], "").strip()
        desc = node.attrib.get(config["desc_attr"], "").strip()
        identifier = node.attrib.get(config["id_attr"], "")
        bounds = _extract_bounds(node, platform)
        class_name = node.attrib.get(config["class_attr"], "")

        if not bounds:
            continue

        action_key = generate_action_key(node, platform)
        if action_key in visited_actions:
            continue

        elements.append({
            "text": text or desc,
            "resource_id": identifier,
            "bounds": bounds,
            "action_key": action_key,
            "class_name": class_name,
        })

    return elements


def sort_clickable_elements(elements: List[Dict], platform: str = "android") -> List[Dict]:
    def key(el: Dict) -> tuple:
        has_text = 0 if el["text"] else 1
        cn = el.get("class_name", "")
        is_button = 0 if "button" in cn.lower() else 1
        bounds = _parse_bounds(el.get("bounds", ""), platform)
        return (has_text, is_button, bounds[1] if bounds else 9999, bounds[0] if bounds else 9999)
    return sorted(elements, key=key)
