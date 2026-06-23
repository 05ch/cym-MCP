"""
跨端标签映射模块。

将 Android / iOS 的平台特有 UI 标签归一化为统一的 IR 中间表示，
供 layout-engine-mcp 等下游模块消费。

映射规则：
- class 标签:  Android/iOS → IR (Text, Image, Button, TextField, ScrollView, ListView)
- bounds 格式: [x1,y1,x2,y2] → {x, y, width, height}
- 保留 clickable / scrollable 等布尔属性
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Icon 推断：系统 UI label → icon_hint (方案 A)
# ---------------------------------------------------------------------------

# iOS 系统控件的常见 label → 语义 icon 名称
_LABEL_TO_ICON_HINT: dict[str, str] = {
    # 导航
    "back": "chevron.back",
    "backbutton": "chevron.back",
    "navigationbackbutton": "chevron.back",
    "返回": "chevron.back",
    "done": "checkmark",
    "完成": "checkmark",
    "cancel": "xmark",
    "取消": "xmark",
    "close": "xmark",
    "more": "ellipsis",
    "更多": "ellipsis",
    "share": "square.and.arrow.up",
    "分享": "square.and.arrow.up",
    "add": "plus",
    "添加": "plus",
    "plus": "plus",
    "edit": "pencil",
    "编辑": "pencil",
    "search": "magnifyingglass",
    "搜索": "magnifyingglass",
    "refresh": "arrow.clockwise",
    "刷新": "arrow.clockwise",
    "settings": "gearshape",
    "设置": "gearshape",
    "delete": "trash",
    "删除": "trash",
    "save": "square.and.arrow.down",
    "保存": "square.and.arrow.down",
    "menu": "line.3.horizontal",
    "bookmark": "bookmark",
    "heart": "heart",
    "favorite": "heart",
    "info": "info.circle",
    "play": "play",
    "pause": "pause",
    "next": "forward",
    "previous": "backward",
    "send": "paperplane",
    "camera": "camera",
    "photo": "photo",
    "mic": "mic",
    "location": "location",
}


def _infer_icon_hint(label: str | None, parent_type: str, bounds: dict) -> str | None:
    """
    组合方案 A（label 映射）+ 方案 C（位置推断）。

    Args:
        label:       从 fingerprint 保留的系统 UI label（可能为 None）
        parent_type: 父容器的 IR 类型
        bounds:      元素的 bounds {x, y, width, height}

    Returns:
        icon_hint 字符串，如 "chevron.back"；无法推断时返回 None
    """
    # --- 方案 A: label 直接命中 ---
    if label:
        key = label.strip().lower()
        if key in _LABEL_TO_ICON_HINT:
            return _LABEL_TO_ICON_HINT[key]

    # --- 方案 C: 位置 + 容器类型推断 ---
    x = bounds.get("x", 0)
    screen_w = 390  # 常见 iPhone 逻辑宽度
    is_left = x < screen_w / 3
    is_right = x > screen_w * 2 / 3

    if parent_type == "NavigationBar":
        if is_left:
            return "chevron.back"
        if is_right:
            return "ellipsis"

    if parent_type == "Toolbar":
        if is_left:
            return "chevron.back"
        # 右侧可能是分享
        if is_right:
            return "square.and.arrow.up"

    if parent_type == "TabBar":
        # 无法推断具体 icon，标记为系统 tab 图标
        return None

    return None


# ---------------------------------------------------------------------------
# Semantic Role 推断 (优化 1)
# ---------------------------------------------------------------------------

def _infer_semantic_role(
    ir_type: str,
    parent_type: str,
    children: list[dict] | None,
    bounds: dict,
    sibling_count: int = 0,
) -> str:
    """
    根据 IR 类型、父容器类型、子节点特征推断语义角色。

    角色:
      - nav:      导航栏及子元素
      - display:  显示屏区域 (ScrollView + Text)
      - keyboard: 密集按钮网格
      - input:    文本输入
      - action:   独立功能按钮
      - tab:      标签栏
      - indicator: 进度/滑块/指示器
      - container: 通用容器
    """
    # --- Navigation ---
    if ir_type in ("NavigationBar", "Toolbar"):
        return "nav"
    if parent_type in ("NavigationBar", "Toolbar"):
        return "nav"

    # --- TabBar ---
    if ir_type in ("TabBar", "SegmentedControl"):
        return "tab"
    if parent_type == "TabBar":
        return "tab"

    # --- Input ---
    if ir_type in ("TextField",):
        return "input"

    # --- Indicator ---
    if ir_type in ("Progress", "Slider", "Switch", "PageIndicator"):
        return "indicator"

    # --- Display ---
    # ScrollView 内含 Text/StaticText → 很可能是 display
    if ir_type == "ScrollView" and children:
        child_types = {c.get("type", "") for c in children}
        if child_types & {"Text"}:
            return "display"
    # 大面积的 Text (高度 > 40px) 且不在导航中 → display
    if ir_type == "Text" and bounds.get("height", 0) > 40:
        if parent_type not in ("NavigationBar", "Toolbar", "TabBar", "Button"):
            return "display"

    # --- Keyboard (密集按钮网格，≥8 个 Button 即视为键盘) ---
    if ir_type == "Container" and children:
        button_count = sum(1 for c in children if c.get("type") == "Button")
        if button_count >= 8:
            return "keyboard"

    # --- Action (独立按钮) ---
    if ir_type == "Button":
        if parent_type not in ("NavigationBar", "Toolbar", "TabBar", "keyboard"):
            # 不在系统导航/键盘中的按钮 → action
            return "action"

    # --- Container fallback ---
    if ir_type == "Container":
        return "container"

    return "container"


# ---------------------------------------------------------------------------
# Android → IR 映射
# ---------------------------------------------------------------------------

_ANDROID_TO_IR: dict[str, str] = {
    "android.widget.TextView": "Text",
    "android.widget.ImageView": "Image",
    "android.widget.Button": "Button",
    "android.widget.EditText": "TextField",
    "android.widget.ScrollView": "ScrollView",
    "android.widget.ListView": "ListView",
    "android.widget.RecyclerView": "ListView",
    "android.widget.GridView": "GridView",
    "android.widget.CheckBox": "CheckBox",
    "android.widget.RadioButton": "RadioButton",
    "android.widget.Switch": "Switch",
    "android.widget.SeekBar": "Slider",
    "android.widget.ProgressBar": "Progress",
    "android.widget.WebView": "WebView",
    "android.widget.VideoView": "Video",
    "android.widget.FrameLayout": "Container",
    "android.widget.LinearLayout": "Container",
    "android.widget.RelativeLayout": "Container",
    "android.widget.ConstraintLayout": "Container",
    "android.view.ViewGroup": "Container",
    "android.view.View": "Container",
}

# ---------------------------------------------------------------------------
# iOS → IR 映射
# ---------------------------------------------------------------------------

_IOS_TO_IR: dict[str, str] = {
    "XCUIElementTypeStaticText": "Text",
    "XCUIElementTypeImage": "Image",
    "XCUIElementTypeButton": "Button",
    "XCUIElementTypeTextField": "TextField",
    "XCUIElementTypeSecureTextField": "TextField",
    "XCUIElementTypeTextView": "TextField",
    "XCUIElementTypeScrollView": "ScrollView",
    "XCUIElementTypeTable": "ListView",
    "XCUIElementTypeCollectionView": "GridView",
    "XCUIElementTypeSwitch": "Switch",
    "XCUIElementTypeSlider": "Slider",
    "XCUIElementTypeProgressIndicator": "Progress",
    "XCUIElementTypeWebView": "WebView",
    "XCUIElementTypeCell": "ListItem",
    "XCUIElementTypeKey": "Button",        # iOS 键盘按键 → Button
    "XCUIElementTypeNavigationBar": "NavigationBar",
    "XCUIElementTypeTabBar": "TabBar",
    "XCUIElementTypeToolbar": "Toolbar",
    "XCUIElementTypeSegmentedControl": "SegmentedControl",
    "XCUIElementTypePageIndicator": "PageIndicator",
    "XCUIElementTypeOther": "Container",
    "XCUIElementTypeGroup": "Container",
    "XCUIElementTypeWindow": "Container",
}


def _get_mapping(platform: str) -> dict[str, str]:
    """获取平台对应的映射表。"""
    if platform == "android":
        return _ANDROID_TO_IR
    elif platform == "ios":
        return _IOS_TO_IR
    else:
        raise ValueError(f"不支持的平台: {platform}，仅支持 'android' / 'ios'")


def _map_class(android_ios_class: str, platform: str) -> str:
    """将单个 Android/iOS class 映射为 IR 类型。"""
    mapping = _get_mapping(platform)
    # 精确匹配
    if android_ios_class in mapping:
        return mapping[android_ios_class]
    # 前缀匹配（处理带子类型的 class，如 XCUIElementTypeButton 的不同变体）
    for prefix, ir_type in sorted(mapping.items(), key=lambda x: -len(x[0])):
        if android_ios_class.startswith(prefix):
            return ir_type
    # Fallback: 基于命名惯例推导
    lower = android_ios_class.lower()
    if any(kw in lower for kw in ("text", "label")):
        return "Text"
    if any(kw in lower for kw in ("image", "icon", "picture")):
        return "Image"
    if any(kw in lower for kw in ("button", "btn")):
        return "Button"
    if any(kw in lower for kw in ("edit", "input", "textfield")):
        return "TextField"
    if any(kw in lower for kw in ("scroll", "scrollview")):
        return "ScrollView"
    if any(kw in lower for kw in ("list", "table", "recycler")):
        return "ListView"
    return "Container"


def _normalize_bounds(bounds: list[int]) -> dict[str, int]:
    """
    将 [x1, y1, x2, y2] 转为 {x, y, width, height}。

    Args:
        bounds: [x1, y1, x2, y2] 数组。

    Returns:
        {"x": int, "y": int, "width": int, "height": int}
    """
    if not bounds or len(bounds) != 4:
        return {"x": 0, "y": 0, "width": 0, "height": 0}
    x1, y1, x2, y2 = bounds
    return {
        "x": x1,
        "y": y1,
        "width": max(0, x2 - x1),
        "height": max(0, y2 - y1),
    }


def normalize_to_ir(cleaned_tree: dict, platform: str) -> dict:
    """
    将脱敏后的 Android/iOS UI 树递归归一化为平台无关的 IR。

    Args:
        cleaned_tree: clean_and_parse_xml 输出的脱敏树。
        platform:     'android' 或 'ios'。

    Returns:
        归一化后的 IR 树，每个节点格式:
        {
            "type": "Text" | "Image" | "Button" | ...,
            "bounds": {"x": ..., "y": ..., "width": ..., "height": ...},
            "clickable": bool,
            "scrollable": bool | None,
            "children": [...]
        }
    """
    platform = platform.lower()
    if platform not in ("android", "ios"):
        raise ValueError(f"不支持的平台: {platform}，仅支持 'android' / 'ios'")

    def _normalize_node(node: dict, parent_type: str = "Root") -> dict:
        ir_node: dict[str, Any] = {}

        # --- 类型映射 ---
        cls = node.get("class", "Unknown")
        ir_type = _map_class(cls, platform)
        ir_node["type"] = ir_type

        # --- bounds 格式转换 ---
        bounds = node.get("bounds", [0, 0, 0, 0])
        ir_bounds = _normalize_bounds(bounds)
        ir_node["bounds"] = ir_bounds

        # --- 先递归子节点（后续需要子类型做 semantic_role 推断）---
        children = node.get("children", [])
        if children:
            ir_node["children"] = [
                _normalize_node(child, ir_type) for child in children
            ]

        # --- Icon 推断 (方案 A + C) ---
        if ir_type == "Button":
            label = node.get("label") or node.get("name")
            icon_hint = _infer_icon_hint(label, parent_type, ir_bounds)
            if icon_hint:
                ir_node["icon_hint"] = icon_hint

        # --- Semantic Role 推断 (优化 1) ---
        ir_children = ir_node.get("children", [])
        role = _infer_semantic_role(
            ir_type, parent_type,
            ir_children if ir_children else None,
            ir_bounds,
        )
        if role and role != "container":
            ir_node["semantic_role"] = role
        # 子节点传 semantic_role 给子孙做判断（keyboard 检测）
        if role == "keyboard":
            parent_type = "keyboard"  # 覆盖，让子 Button 知道自己在键盘中

        # --- 保留布尔属性 ---
        for bool_key in ("clickable", "enabled", "focused",
                         "scrollable", "checkable", "checked",
                         "accessible"):
            if bool_key in node:
                ir_node[bool_key] = bool(node[bool_key])

        return ir_node

    ir_tree = _normalize_node(cleaned_tree)

    # --- 后处理: 将 keyboard 容器的 Button 子节点标记为 keyboard ---
    _propagate_keyboard_role(ir_tree)

    return ir_tree


def _propagate_keyboard_role(node: dict) -> None:
    """递归传播 keyboard 角色：如果节点是 keyboard 容器，其 Button 子节点也标记为 keyboard。"""
    if node.get("semantic_role") == "keyboard":
        for child in node.get("children", []):
            if child.get("type") == "Button" and child.get("semantic_role") == "action":
                child["semantic_role"] = "keyboard"
    for child in node.get("children", []):
        _propagate_keyboard_role(child)


def normalize_batch(
    cleaned_trees: list[dict],
    platform: str,
) -> list[dict]:
    """
    批量归一化（每个 tree 对应一个页面）。

    Args:
        cleaned_trees: 脱敏树列表。
        platform:      'android' 或 'ios'。

    Returns:
        归一化 IR 树列表。
    """
    return [normalize_to_ir(tree, platform) for tree in cleaned_trees]
