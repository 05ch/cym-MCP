"""
Figma Plugin JSON 格式导出器。

将 LayoutReconstructor 输出的 IR 树转化为 Figma Plugin API 兼容的 JSON。
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# 类型映射
# ---------------------------------------------------------------------------

# IR type → Figma node type
_TYPE_MAP = {
    "Text": "TEXT",
    "Image": "RECTANGLE",
    "Button": "FRAME",
    "TextField": "FRAME",
    "Container": "FRAME",
    "ListView": "FRAME",
    "ScrollView": "FRAME",
    "Row": "FRAME",
    "Column": "FRAME",
    "Stack": "FRAME",
}

# Row/Column → Figma Auto Layout
_LAYOUT_MODE = {
    "Row": "HORIZONTAL",
    "Column": "VERTICAL",
}


def _make_figma_node(
    node_type: str,
    bounds: dict[str, Any],
    children: list[dict[str, Any]] | None = None,
    layout_mode: str | None = None,
    text_content: str = "",
) -> dict[str, Any]:
    """构建一个 Figma 节点 dict。"""
    figma_node: dict[str, Any] = {
        "type": _TYPE_MAP.get(node_type, "FRAME"),
        "name": node_type,
        "absoluteBoundingBox": {
            "x": bounds.get("x", 0),
            "y": bounds.get("y", 0),
            "width": bounds.get("w", 0),
            "height": bounds.get("h", 0),
        },
    }

    if layout_mode:
        figma_node["layoutMode"] = layout_mode
        figma_node["primaryAxisSizingMode"] = "AUTO"
        figma_node["counterAxisSizingMode"] = "AUTO"

    # Text 节点特殊处理
    if _TYPE_MAP.get(node_type) == "TEXT":
        figma_node["characters"] = text_content or "[Text]"
        figma_node["fontSize"] = bounds.get("h", 16)
        figma_node["fontName"] = {"family": "Roboto", "style": "Regular"}

    if children:
        figma_node["children"] = children

    return figma_node


def _compute_node_bounds(node: dict[str, Any]) -> dict[str, Any]:
    """递归计算节点的包围盒（如果节点自身没有有效 bounds）。"""
    b = node.get("bounds", {})
    if b.get("w", 0) > 0 and b.get("h", 0) > 0:
        return b

    children = node.get("children", [])
    if not children:
        return {"x": 0, "y": 0, "w": 100, "h": 40}

    child_bounds = [_compute_node_bounds(c) for c in children]
    x1 = min(cb["x"] for cb in child_bounds)
    y1 = min(cb["y"] for cb in child_bounds)
    x2 = max(cb["x"] + cb["w"] for cb in child_bounds)
    y2 = max(cb["y"] + cb["h"] for cb in child_bounds)
    return {"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1}


def export_to_figma(layout_tree: dict[str, Any]) -> dict[str, Any]:
    """
    将 LayoutReconstructor IR 树转化为 Figma Plugin JSON。

    Args:
        layout_tree: LayoutReconstructor.build_tree() 输出的 IR 树。

    Returns:
        Figma 兼容的节点树 dict（可被 JSON.dump 序列化）。
    """

    def _convert(node: dict[str, Any]) -> dict[str, Any]:
        node_type = node.get("type", "Container")
        bounds = _compute_node_bounds(node)
        children = node.get("children", [])

        converted_children = [_convert(c) for c in children] if children else None

        layout_mode = _LAYOUT_MODE.get(node_type)

        # Button: 添加内部 Text 子节点
        if node_type == "Button" and not converted_children:
            text_bounds = {
                "x": bounds["x"] + 8,
                "y": bounds["y"] + 4,
                "w": bounds["w"] - 16,
                "h": bounds["h"] - 8,
            }
            text_node = _make_figma_node("Text", text_bounds, text_content="Button")
            converted_children = [text_node]

        # 叶子节点无 children 时省略 children 字段
        return _make_figma_node(
            node_type, bounds,
            children=converted_children,
            layout_mode=layout_mode,
        )

    result = _convert(layout_tree)

    # 顶层包裹一个 PAGE
    return {
        "name": "Imported UI",
        "type": "DOCUMENT",
        "children": [{
            "name": "Page 1",
            "type": "CANVAS",
            "children": [result],
        }],
    }
