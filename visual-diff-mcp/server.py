"""
Visual Diff MCP Server

暴露两个 MCP 工具:
1. capture_screenshot — 截取 iOS 模拟器当前画面
2. visual_compare — LLM 视觉对比真机骨架 vs Flutter 生成截图
"""

from __future__ import annotations

import logging
import os
import sys

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, os.path.dirname(__file__))

from core.screenshot import capture_simulator_screenshot
from core.diff_engine import compare_renders

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("visual-diff-mcp")

mcp = FastMCP("visual-diff-mcp")


@mcp.tool()
async def capture_screenshot(
    device_name: str = "iPhone 17",
) -> dict:
    """截取 iOS 模拟器当前画面保存为 PNG, 返回 screenshot_path + device_name + file_size"""
    path = capture_simulator_screenshot(device_name=device_name)
    return {
        "screenshot_path": path,
        "device_name": device_name,
        "file_size": os.path.getsize(path),
    }


@mcp.tool()
async def visual_compare(
    skeleton_path: str,
    flutter_screenshot_path: str,
    ir_tree: dict,
    model: str | None = None,
) -> dict:
    """LLM 视觉对比真机骨架图 vs Flutter 截图, 返回 match_score(0-100) + issues + layout_fixes + style_fixes"""
    logger.info("🔍 视觉对比: skeleton=%s, screenshot=%s", skeleton_path, flutter_screenshot_path)

    result = compare_renders(
        skeleton_path=skeleton_path,
        flutter_screenshot_path=flutter_screenshot_path,
        ir_tree=ir_tree,
        model=model,
    )
    return result


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run(transport="stdio")
