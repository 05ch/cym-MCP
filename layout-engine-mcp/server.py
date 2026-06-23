"""
layout-engine-mcp — MCP Server 入口。

基于 FastMCP 暴露布局推断引擎能力:
- infer_flexbox_layout: 扁平坐标 → 嵌套 IR 树
- export_figma_json:    IR 树 → Figma JSON
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# ── 确保项目根目录在 sys.path 中 ──
_project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_project_root))

from mcp.server.fastmcp import FastMCP

from core.reconstructor import LayoutReconstructor
from core.figma_exporter import export_to_figma

# ---------------------------------------------------------------------------
# FastMCP Application
# ---------------------------------------------------------------------------

mcp = FastMCP("layout-engine-mcp")


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------

@mcp.tool()
def infer_flexbox_layout(
    flat_elements: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    将爬虫提取的扁平坐标数组推演为嵌套 Flexbox IR 树。

    输入示例:
    [
        {"id": "btn1", "type": "Button", "bounds": {"x": 20, "y": 100, "w": 150, "h": 50}},
        {"id": "btn2", "type": "Button", "bounds": {"x": 190, "y": 100, "w": 150, "h": 50}},
    ]

    输出:
    {"type": "Row", "children": [ ... ]}

    Args:
        flat_elements: 扁平节点列表，每个节点含 id/type/bounds。

    Returns:
        嵌套 IR JSON（根节点通常是 Column / Row / Stack）。
    """
    engine = LayoutReconstructor()
    return engine.build_tree(flat_elements)


@mcp.tool()
def export_figma_json(
    layout_tree: dict[str, Any],
) -> str:
    """
    将 IR 树转化为 Figma Plugin 兼容的 JSON 字符串。

    转换规则:
    - Row → Auto Layout HORIZONTAL
    - Column → Auto Layout VERTICAL
    - Text → TEXT 节点
    - Button → FRAME + 内嵌 TEXT
    - Image → RECTANGLE

    Args:
        layout_tree: infer_flexbox_layout 输出的 IR 树。

    Returns:
        JSON 字符串，可直接用于 Figma Plugin API 导入。
    """
    figma_doc = export_to_figma(layout_tree)
    return json.dumps(figma_doc, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

def main():
    """启动 MCP Server (stdio 模式)。"""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
