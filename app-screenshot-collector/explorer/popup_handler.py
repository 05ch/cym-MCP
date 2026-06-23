"""
弹窗处理
自动检测并关闭弹窗（支持 Android 和 iOS 双平台）
"""

import logging
import re
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
# 弹窗关键词
# ══════════════════════════════════════════════════════════

ANDROID_POPUP_KEYWORDS = [
    "Dialog", "PopupWindow", "BottomSheet", "AlertDialog",
    "Modal", "Overlay",
]

IOS_POPUP_KEYWORDS = [
    "Alert", "ActionSheet", "Modal", "Popover", "Sheet", "Dialog", "Overlay",
]

# ══════════════════════════════════════════════════════════
# 按钮关键词（跨平台——基于文本匹配）
# ══════════════════════════════════════════════════════════

CLOSE_KEYWORDS = [
    "关闭", "取消", "跳过", "以后再说", "暂不", "我知道了", "知道了", "下次再说",
    "close", "cancel", "skip", "later", "dismiss", "no", "not now", "ignore",
]

CONFIRM_KEYWORDS = [
    "同意", "允许", "确定", "好的", "确认",
    "agree", "allow", "ok", "confirm", "accept",
    "yes", "sure", "got it", "understand",
    "始终允许", "仅在使用时允许",
]

ANDROID_BUTTON_KEYWORDS = [
    "Button", "TextView", "ImageView", "CheckedTextView",
    "AppCompatButton", "MaterialButton",
]

IOS_BUTTON_TYPES = ["Button", "StaticText", "TextView", "Image", "Link"]


def _popup_kw(platform: str) -> list:
    return IOS_POPUP_KEYWORDS if platform == "ios" else ANDROID_POPUP_KEYWORDS


def _button_kw(platform: str) -> list:
    return IOS_BUTTON_TYPES if platform == "ios" else ANDROID_BUTTON_KEYWORDS


def _attrs(platform: str) -> dict:
    if platform == "ios":
        return {"class": "type", "text": "label", "desc": "name",
                "id": "identifier", "clickable": "enabled"}
    return {"class": "class", "text": "text", "desc": "content-desc",
            "id": "resource-id", "clickable": "clickable"}


# ══════════════════════════════════════════════════════════
# 边界解析
# ══════════════════════════════════════════════════════════

def _parse_bounds(bounds_str: str, platform: str = "android") -> Optional[Tuple[int, int, int, int]]:
    if platform == "ios":
        match = re.search(r'\{?\{(\d+),(\d+)\},\{(\d+),(\d+)\}\}?', bounds_str)
        if match:
            x, y, w, h = map(int, match.groups())
            return (x, y, x + w, y + h)
        parts = re.split(r'[,;]', bounds_str)
        if len(parts) >= 4:
            try:
                nums = [int(p.strip()) for p in parts[:4]]
                return (nums[0], nums[1], nums[0] + nums[2], nums[1] + nums[3])
            except ValueError:
                pass
        return None

    match = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds_str)
    if match:
        return tuple(map(int, match.groups()))
    return None


def _extract_bounds(node: ET.Element, platform: str = "android") -> str:
    if platform == "ios":
        for attr in ("x,y,w,h", "frame", "rect", "bounds"):
            val = node.attrib.get(attr, "")
            if val:
                return val
        x = node.attrib.get("x", "")
        y = node.attrib.get("y", "")
        w = node.attrib.get("width", "")
        h = node.attrib.get("height", "")
        if x and y and w and h:
            return f"{{{{{x},{y}}},{{{w},{h}}}}}"
        return ""
    return node.attrib.get("bounds", "")


# ══════════════════════════════════════════════════════════
# 弹窗检测
# ══════════════════════════════════════════════════════════

def _is_popup(node: ET.Element, platform: str = "android") -> bool:
    class_attr = "type" if platform == "ios" else "class"
    name = node.attrib.get(class_attr, "")
    return any(kw in name for kw in _popup_kw(platform))


def _find_popup_root(xml_str: str, platform: str = "android") -> Optional[ET.Element]:
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return None

    candidates = [n for n in root.iter() if _is_popup(n, platform)]
    if not candidates:
        return None

    candidates.sort(key=lambda n: len(list(n.iter())), reverse=True)
    return candidates[0]


# ══════════════════════════════════════════════════════════
# 按钮收集
# ══════════════════════════════════════════════════════════

def _collect_buttons(popup_root: ET.Element, platform: str = "android") -> List[Dict]:
    a = _attrs(platform)
    button_kw = _button_kw(platform)
    buttons = []

    for node in popup_root.iter():
        if platform == "ios":
            is_clickable = (
                node.attrib.get(a["clickable"], "").lower() == "true" or
                any(kw in node.attrib.get("type", "") for kw in button_kw)
            )
        else:
            clickable = node.attrib.get(a["clickable"], "").lower() == "true"
            class_name = node.attrib.get(a["class"], "")
            is_clickable = clickable or any(kw in class_name for kw in button_kw)

        if not is_clickable:
            continue

        text = node.attrib.get(a["text"], "").strip()
        desc = node.attrib.get(a["desc"], "").strip()
        identifier = node.attrib.get(a["id"], "")
        bounds = _extract_bounds(node, platform)

        if not bounds:
            continue

        display = text or desc
        priority = _priority(display, identifier)
        if priority > 0:
            buttons.append({
                "text": display, "content_desc": desc,
                "resource_id": identifier, "bounds": bounds,
                "class_name": node.attrib.get(a["class"], ""),
                "priority": priority,
            })

    return buttons


def _priority(text: str, rid: str) -> int:
    tl = (text + rid).lower()
    for kw in CLOSE_KEYWORDS:
        if kw.lower() in tl:
            return 2
    for kw in CONFIRM_KEYWORDS:
        if kw.lower() in tl:
            return 1
    return 0


# ══════════════════════════════════════════════════════════
# 主函数
# ══════════════════════════════════════════════════════════

def handle_popup(device, platform: str = "android") -> Dict:
    try:
        xml_str = device.dump_hierarchy()
    except Exception as e:
        logger.warning(f"handle_popup: dump_hierarchy failed: {e}")
        return {"handled": False, "details": "dump_failed"}

    popup_root = _find_popup_root(xml_str, platform)
    if popup_root is None:
        return {"handled": False, "details": "no_popup_detected"}

    buttons = _collect_buttons(popup_root, platform)
    if not buttons:
        return {"handled": False, "details": "no_buttons_in_popup"}

    buttons.sort(key=lambda b: b["priority"], reverse=True)
    best = buttons[0]
    action_type = "close" if best["priority"] == 2 else "confirm"

    logger.info(f"Popup [{action_type}]: '{best['text']}' at {best['bounds']}")

    success = device.click_by_bounds(best["bounds"])
    return {
        "handled": success,
        "details": f"{action_type}: '{best['text']}'" if success else f"click_failed: '{best['text']}'",
    }
