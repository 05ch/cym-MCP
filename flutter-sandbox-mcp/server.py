"""
Flutter Sandbox MCP Server

为 AI Agent 提供极速的 Flutter 代码编译与无头渲染验证能力。

暴露三个 MCP Tool:
1. analyze_and_format_dart  — dart format + dart analyze 静态检查
2. run_semantic_widget_test  — flutter test 无头渲染 + 溢出异常捕获
3. ir_to_flutter            — IR 树 → 完整 Flutter Widget 代码
"""

import logging
import os
import sys

from mcp.server.fastmcp import FastMCP

# 确保 core 包可导入
sys.path.insert(0, os.path.dirname(__file__))

from core.container_manager import FlutterSandbox
from core.analyzer import DartAnalyzer
from core.widget_tester import HeadlessTester
from core.ir_to_flutter import generate_complete_file
from core.router_generator import generate_app

# ---------------------------------------------------------------------------
# 日志
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stderr,  # MCP 通过 stdout 通信，日志必须走 stderr
)
logger = logging.getLogger("flutter-sandbox-mcp")

# ---------------------------------------------------------------------------
# 初始化
# ---------------------------------------------------------------------------

mcp = FastMCP("flutter-sandbox")

# 全局单例 — 在 lifespan 中启动
_sandbox: FlutterSandbox | None = None
_analyzer: DartAnalyzer | None = None
_tester: HeadlessTester | None = None


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@mcp.lifespan
async def lifespan(server: FastMCP):
    """Server 启动时拉起沙盒容器，关闭时清理。"""
    global _sandbox, _analyzer, _tester

    logger.info("🚀 启动 Flutter Sandbox...")
    _sandbox = FlutterSandbox()
    try:
        _sandbox.start()
        _analyzer = DartAnalyzer(_sandbox)
        _tester = HeadlessTester(_sandbox)
        logger.info("✅ Flutter Sandbox 就绪")
    except Exception as exc:
        logger.error("❌ Sandbox 启动失败: %s", exc)
        raise

    yield  # <-- server 运行中

    logger.info("🛑 关闭 Flutter Sandbox...")
    if _sandbox:
        _sandbox.cleanup()
    logger.info("✅ Sandbox 已清理")


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------

@mcp.tool()
async def analyze_and_format_dart(dart_code: str) -> dict:
    """对 Flutter Widget 代码执行 dart format + dart analyze 静态检查, 快速失败拦截器"""
    if _analyzer is None:
        return {"success": False, "formatted_code": None, "errors": [], "raw_errors": "Sandbox 未初始化"}

    result = _analyzer.analyze_and_format(dart_code)
    logger.info(
        "analyze_and_format_dart: success=%s errors=%d",
        result["success"],
        len(result["errors"]),
    )
    return result


@mcp.tool()
async def run_semantic_widget_test(widget_class_name: str) -> dict:
    """无头渲染 Flutter Widget (iPhone 13 尺寸) 并捕获 RenderFlex overflow 等渲染异常"""
    if _tester is None:
        return {
            "passed": False,
            "render_overflow": False,
            "overflow_pixels": [],
            "error_details": "Sandbox 未初始化",
            "raw_output": "",
        }

    result = _tester.run_widget_test(widget_class_name)
    logger.info(
        "run_semantic_widget_test: passed=%s overflow=%s",
        result["passed"],
        result["render_overflow"],
    )
    return result


@mcp.tool()
async def ir_to_flutter(ir_tree: dict, class_name: str = "GeneratedWidget") -> dict:
    """IR 树 → Flutter 代码, 写入 workspace/lib/generated_ui.dart 并返回 path+lines (避免内联大段代码臃肿上下文)"""
    dart_code = generate_complete_file(
        ir_tree,
        class_name=class_name,
        screen_width=390,
        screen_height=844,
    )
    # 写入 workspace (与 analyzer 共享同一路径)
    output_dir = os.path.join(os.path.dirname(__file__), "workspace", "lib")
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(output_dir, "generated_ui.dart")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(dart_code)
    return {
        "file_path": file_path,
        "class_name": class_name,
        "lines": dart_code.count("\n"),
        "roles": "auto-detected from IR",
    }


@mcp.tool()
async def ir_to_app(task_dir: str, app_name: str = "GeneratedApp") -> dict:
    """navigation_graph.json + IR 树 → 完整多页面 Flutter App (main.dart + 页面文件), 写入 workspace/lib/"""
    result = generate_app(task_dir, app_name)
    return {
        "main_dart_path": result["main_dart_path"],
        "page_count": len(result["page_files"]),
        "route_table": result["route_table"],
        "edge_count": result["edge_count"],
    }


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # stdio transport — 供 Claude Code 等 MCP Host 直接调用
    mcp.run(transport="stdio")
