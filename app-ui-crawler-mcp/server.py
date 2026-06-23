"""
app-ui-crawler-mcp — MCP Server 入口。

基于 FastMCP 暴露两个工具：
1. attach_and_explore — 接管真机并启动自动遍历爬虫
2. extract_cross_platform_templates — 批量归一化采集结果，写入 IR 文件

红线：
- 真机接管模式（appPackage/bundleId + noReset）
- 零隐私泄漏（骨架图 + 脱敏 JSON）
- 结构指纹 Hash 防死循环
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

# 确保项目根目录在 sys.path 中
_project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_project_root))

from core.crawler import StateGraphCrawler
from core.mapper import normalize_to_ir

# ── 日志 ──────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("app-ui-crawler-mcp")

# ── FastMCP ───────────────────────────────────────────────────────────

mcp = FastMCP(
    name="app-ui-crawler-mcp",
    instructions="App UI 逆向工程 — Appium 真机遍历 + IR 归一化",
)

# ═══════════════════════════════════════════════════════════════════════
# Tool 1: 真机接管 + 自动遍历
# ═══════════════════════════════════════════════════════════════════════

@mcp.tool()
def attach_and_explore(
    platform: str,
    app_id: str,
    device_udid: str = "",
    max_steps: int = 20,
) -> dict[str, Any]:
    """接管 Android/iOS 真机 App 自动遍历页面，返回唯一页面列表与骨架图路径。platform: 'android'|'ios', app_id: appPackage/bundleId"""
    logger.info(
        "启动遍历: platform=%s app_id=%s max_steps=%d",
        platform, app_id, max_steps,
    )
    crawler = StateGraphCrawler(
        platform=platform,
        app_id=app_id,
        device_udid=device_udid,
    )
    result = crawler.start_exploration(max_steps=max_steps)
    logger.info(
        "遍历完成: %d 步, %d 个唯一页面",
        result["total_steps"], result["unique_pages"],
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# Tool 2: 跨平台模板提取
# ═══════════════════════════════════════════════════════════════════════

@mcp.tool()
def extract_cross_platform_templates(
    task_dir: str = "/tmp/mcp_reverse",
    platform: str = "android",
) -> list[dict[str, Any]]:
    """批量读取脱敏 JSON 归一化为跨端统一 IR，写入 ir_tree.json 并返回文件路径列表。避免内联大 JSON 臃肿上下文"""
    base = Path(task_dir)
    if not base.exists():
        return []

    results: list[dict[str, Any]] = []

    for page_dir in sorted(base.iterdir()):
        if not page_dir.is_dir():
            continue

        json_path = page_dir / "cleaned_tree.json"
        skeleton_path = page_dir / "skeleton.png"

        if not json_path.exists():
            logger.warning("跳过 %s：缺少 cleaned_tree.json", page_dir.name)
            continue

        try:
            cleaned_tree = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            logger.warning("跳过 %s：JSON 解析失败 %s", page_dir.name, e)
            continue

        try:
            ir_tree = normalize_to_ir(cleaned_tree, platform)
        except Exception as e:
            logger.warning("跳过 %s：归一化失败 %s", page_dir.name, e)
            continue

        # 写入 IR 文件到页面目录，避免内联返回大 JSON
        ir_path = page_dir / "ir_tree.json"
        ir_path.write_text(json.dumps(ir_tree, indent=2, ensure_ascii=False), encoding="utf-8")

        results.append({
            "template_id": page_dir.name,
            "skeleton_path": str(skeleton_path) if skeleton_path.exists() else "",
            "ir_path": str(ir_path),
        })

    logger.info("归一化完成: %d 个模板 (platform=%s)", len(results), platform)
    return results


# ═══════════════════════════════════════════════════════════════════════
# Entry Point
# ═══════════════════════════════════════════════════════════════════════

def main():
    """启动 MCP Server (stdio 模式)。"""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
