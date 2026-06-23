"""
UI 指纹系统
基于 UI 树结构生成页面指纹，实现跨平台页面去重

原理：md5(screen_id | topbar_title | sha256(clean_xml))
"""

import hashlib
from typing import Tuple
from xml.etree import ElementTree as ET


# ══════════════════════════════════════════════════════════
# Android 常量
# ══════════════════════════════════════════════════════════

ANDROID_KEEP_ATTRS = {"class", "resource-id", "package"}

ANDROID_TOPBAR_KEYWORDS = [
    "Toolbar", "ActionBar", "actionbar", "action_bar",
    "Title", "CollapsingToolbarLayout", "MaterialToolbar",
]

# ══════════════════════════════════════════════════════════
# iOS 常量
# ══════════════════════════════════════════════════════════

IOS_KEEP_ATTRS = {"type", "name", "label", "identifier", "enabled", "visible"}

IOS_TOPBAR_KEYWORDS = ["NavigationBar", "UINavigationBar", "TabBar", "UITabBar"]


def _platform_config(platform: str) -> dict:
    if platform == "ios":
        return {"keep_attrs": IOS_KEEP_ATTRS, "class_attr": "type"}
    return {"keep_attrs": ANDROID_KEEP_ATTRS, "class_attr": "class"}


# ══════════════════════════════════════════════════════════
# 标题提取
# ══════════════════════════════════════════════════════════

def extract_topbar_title(xml_str: str, platform: str = "android") -> str:
    if platform == "ios":
        return _extract_ios_title(xml_str)
    return _extract_android_title(xml_str)


def _extract_android_title(xml_str: str) -> str:
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return ""

    titles = []
    for node in root.iter():
        class_name = node.attrib.get("class", "")
        if any(kw in class_name for kw in ANDROID_TOPBAR_KEYWORDS):
            text = node.attrib.get("text", "").strip()
            desc = node.attrib.get("content-desc", "").strip()
            if text:
                titles.append(text)
            if desc and desc != text:
                titles.append(desc)
    return "|".join(titles)


def _extract_ios_title(xml_str: str) -> str:
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return ""

    titles = []
    for node in root.iter():
        node_type = node.attrib.get("type", "")

        if "NavigationBar" in node_type:
            for child in node.iter():
                child_type = child.attrib.get("type", "")
                if "StaticText" in child_type or "Button" in child_type:
                    text = child.attrib.get("label", "").strip() or child.attrib.get("name", "").strip()
                    if text and text.lower() not in ("back", "返回", "navigation"):
                        titles.append(text)

        if "TabBar" in node_type:
            for child in node.iter():
                if "Button" in child.attrib.get("type", ""):
                    label = child.attrib.get("label", "").strip()
                    if label and child.attrib.get("value", "") == "1":
                        titles.append(label)

    return "|".join(titles)


# ══════════════════════════════════════════════════════════
# Clean XML
# ══════════════════════════════════════════════════════════

def _clean_node(src: ET.Element, keep_attrs: set) -> ET.Element:
    clean = ET.Element(src.tag)
    for attr in keep_attrs:
        val = src.attrib.get(attr, "")
        if val:
            clean.attrib[attr] = val
    for child in src:
        clean.append(_clean_node(child, keep_attrs))
    if src.text and src.text.strip():
        clean.text = ""
    return clean


def generate_clean_xml(xml_str: str, platform: str = "android") -> str:
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return ""

    config = _platform_config(platform)
    clean_root = _clean_node(root, config["keep_attrs"])

    result = ET.tostring(clean_root, encoding="unicode", method="xml")
    if result.startswith("<?"):
        idx = result.find("?>")
        if idx != -1:
            result = result[idx + 2:]
    return result.strip()


# ══════════════════════════════════════════════════════════
# 指纹计算
# ══════════════════════════════════════════════════════════

def compute_fingerprint(screen_id: str, topbar_title: str, clean_xml: str) -> str:
    xml_hash = hashlib.sha256(clean_xml.encode("utf-8")).hexdigest()
    return hashlib.md5(f"{screen_id}|{topbar_title}|{xml_hash}".encode("utf-8")).hexdigest()


def get_fingerprint(
    screen_id: str,
    xml_str: str,
    platform: str = "android",
) -> Tuple[str, str, str]:
    """一站式获取页面指纹。返回 (fingerprint, topbar_title, clean_xml)"""
    topbar_title = extract_topbar_title(xml_str, platform)
    clean_xml = generate_clean_xml(xml_str, platform)
    fingerprint = compute_fingerprint(screen_id, topbar_title, clean_xml)
    return fingerprint, topbar_title, clean_xml
