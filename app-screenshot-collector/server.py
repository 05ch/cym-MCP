#!/usr/bin/env python3
"""
App Screenshot Collector MCP Server

MCP 服务入口，提供 6 个 Tool（Android + iOS 双平台）：

- start_session      连接设备、启动 App、初始化会话
- capture_page       等待稳定 → 指纹去重 → 截图
- get_clickable_elements  获取当前页面未访问的可点击元素
- perform_action     执行点击/返回/滑动
- handle_popup       检测并关闭弹窗
- get_session_status 获取会话状态

用法:
    source venv/bin/activate && python server.py
"""

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_DIR = Path(__file__).parent
sys.path.insert(0, str(PROJECT_DIR))

from mcp.server import Server
from mcp.server.stdio import stdio_server

from models.session import Session
from explorer.fingerprint import get_fingerprint
from explorer.popup_handler import handle_popup as do_handle_popup
from explorer.explorer import (
    get_clickable_elements as do_get_clickable_elements,
    sort_clickable_elements,
)
from capture.stability_checker import wait_until_stable
from capture.screenshot_manager import ScreenshotManager

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("app-screenshot-collector")

_session: Optional[Session] = None
_screenshot_mgr: Optional[ScreenshotManager] = None

server = Server("app-screenshot-collector")


def _require_session():
    if _session is None:
        raise RuntimeError("No active session. Call start_session first.")


# ─────────────────────────────────────────────
# Tool: start_session
# ─────────────────────────────────────────────

@server.tool()
async def start_session(
    ctx,
    package_name: Optional[str] = None,
    app_id: Optional[str] = None,
    platform: str = "android",
    device_serial: Optional[str] = None,
    output_dir: str = "app_assets",
) -> Dict[str, Any]:
    """
    启动 App 探索会话（支持 Android 和 iOS）

    Args:
        package_name: App 包名（Android）/ bundle_id（iOS），向后兼容
        app_id: App 标识（推荐使用）
        platform: "android"（默认）或 "ios"
        device_serial: Android 设备序列号 / iOS WDA URL（可选）
        output_dir: 输出根目录，默认 "app_assets"

    Returns:
        {"status": "success", "app_id": "...", "platform": "...", "output_dir": "..."}
    """
    global _session, _screenshot_mgr

    if app_id is None and package_name is None:
        return {"status": "error", "error": "Either app_id or package_name must be provided"}
    resolved_app_id = app_id or package_name

    logger.info(f"Starting session for {resolved_app_id} on {platform}")

    try:
        if platform == "ios":
            from utils.ios_device import IOSDeviceWrapper
            device = IOSDeviceWrapper(bundle_id=resolved_app_id, udid=device_serial)
        else:
            from utils.device import AndroidDeviceWrapper
            device = AndroidDeviceWrapper(serial=device_serial)

        logger.info(f"Device connected ({platform})")
        device.app_start(resolved_app_id)
        logger.info(f"App started: {resolved_app_id}")

        _session = Session(
            app_id=resolved_app_id, output_dir=output_dir,
            platform=platform, device=device,
        )
        _screenshot_mgr = ScreenshotManager(
            package_name=resolved_app_id, base_dir=output_dir,
        )

        logger.info(f"Session ready. Screenshots → {_screenshot_mgr.screenshots_dir}")

        return {
            "status": "success",
            "app_id": resolved_app_id,
            "platform": platform,
            "output_dir": os.path.abspath(_screenshot_mgr.screenshots_dir),
            "screenshots_existing": len(_screenshot_mgr.list_templates()),
        }

    except Exception as e:
        logger.error(f"start_session failed: {e}")
        return {"status": "error", "error": str(e)}


# ─────────────────────────────────────────────
# Tool: capture_page
# ─────────────────────────────────────────────

@server.tool()
async def capture_page(ctx) -> Dict[str, Any]:
    """
    捕获当前页面截图
    流程：等待稳定 → 生成 fingerprint → 去重检查 → 截图保存

    Returns:
        {"captured": true, "template_id": "tpl_001", "fingerprint": "..."}
        或 {"captured": false, "reason": "duplicate"}
    """
    _require_session()

    try:
        stable = wait_until_stable(_session.device)
        if not stable:
            logger.warning("capture_page: UI did not stabilize, proceeding anyway")

        xml_str = _session.device.dump_hierarchy()
        screen_id = _session.device.get_current_screen_identifier()

        fingerprint, topbar_title, _ = get_fingerprint(
            screen_id, xml_str, platform=_session.platform,
        )
        logger.info(f"Fingerprint: {fingerprint[:16]}... "
                    f"screen={screen_id}, topbar={topbar_title[:30] if topbar_title else 'N/A'}")

        if _session.is_fingerprint_seen(fingerprint):
            return {
                "captured": False, "reason": "duplicate",
                "fingerprint": fingerprint, "screen_id": screen_id,
                "topbar_title": topbar_title,
            }

        template_id = _screenshot_mgr.capture(_session.device, fingerprint=fingerprint)

        _session.mark_fingerprint_seen(fingerprint)
        _session.current_fingerprint = fingerprint

        return {
            "captured": True, "template_id": template_id,
            "fingerprint": fingerprint, "screen_id": screen_id,
            "topbar_title": topbar_title,
            "total_captured": _session.screenshot_counter,
            "platform": _session.platform,
        }

    except Exception as e:
        logger.error(f"capture_page failed: {e}")
        return {"captured": False, "reason": f"error: {str(e)}"}


# ─────────────────────────────────────────────
# Tool: get_clickable_elements
# ─────────────────────────────────────────────

@server.tool()
async def get_clickable_elements(ctx) -> Dict[str, Any]:
    """获取当前页面可点击元素（排除已访问的）"""
    _require_session()
    platform = _session.platform

    try:
        xml_str = _session.device.dump_hierarchy()
        screen_id = _session.device.get_current_screen_identifier()

        fingerprint, _, _ = get_fingerprint(screen_id, xml_str, platform=platform)
        visited = _session.visited_actions.get(fingerprint, set())

        elements = do_get_clickable_elements(xml_str, visited_actions=visited, platform=platform)
        elements = sort_clickable_elements(elements, platform=platform)

        _session.current_fingerprint = fingerprint

        return {
            "elements": elements, "total": len(elements),
            "fingerprint": fingerprint, "platform": platform,
        }

    except Exception as e:
        logger.error(f"get_clickable_elements failed: {e}")
        return {"elements": [], "total": 0, "error": str(e)}


# ─────────────────────────────────────────────
# Tool: perform_action
# ─────────────────────────────────────────────

@server.tool()
async def perform_action(
    ctx,
    action: str,
    element: Optional[Dict[str, str]] = None,
    direction: str = "down",
) -> Dict[str, Any]:
    """执行真机操作: click | back | scroll"""
    _require_session()

    try:
        if action == "click":
            if element is None:
                return {"status": "error", "error": "element required for click action"}

            bounds = element.get("bounds", "")
            action_key = element.get("action_key", "")
            success = _session.device.click_by_bounds(bounds)

            if success and action_key:
                fp = _session.current_fingerprint or "unknown"
                _session.mark_action_visited(fp, action_key)

            return {
                "status": "success" if success else "error",
                "action": "click", "bounds": bounds, "action_key": action_key,
                "platform": _session.platform,
            }

        elif action == "back":
            success = _session.device.back()
            return {"status": "success" if success else "error",
                    "action": "back", "platform": _session.platform}

        elif action == "scroll":
            success = _session.device.scroll(direction)
            return {"status": "success" if success else "error",
                    "action": "scroll", "direction": direction, "platform": _session.platform}

        else:
            return {"status": "error",
                    "error": f"Unknown action: {action}. Supported: click, back, scroll"}

    except Exception as e:
        logger.error(f"perform_action failed: {e}")
        return {"status": "error", "error": str(e)}


# ─────────────────────────────────────────────
# Tool: handle_popup
# ─────────────────────────────────────────────

@server.tool()
async def handle_popup(ctx) -> Dict[str, Any]:
    """主动扫描并关闭弹窗（Android / iOS）"""
    _require_session()
    try:
        return do_handle_popup(_session.device, platform=_session.platform)
    except Exception as e:
        logger.error(f"handle_popup failed: {e}")
        return {"handled": False, "details": f"error: {str(e)}"}


# ─────────────────────────────────────────────
# Tool: get_session_status
# ─────────────────────────────────────────────

@server.tool()
async def get_session_status(ctx) -> Dict[str, Any]:
    """获取当前会话状态"""
    if _session is None:
        return {"active": False, "message": "No active session"}

    return {
        "active": True,
        "app_id": _session.app_id,
        "platform": _session.platform,
        "total_captured": _session.screenshot_counter,
        "seen_pages": len(_session.seen_fingerprints),
        "current_fingerprint": _session.current_fingerprint,
        "screenshots_dir": _screenshot_mgr.screenshots_dir if _screenshot_mgr else "",
    }


# ─────────────────────────────────────────────
# 入口
# ─────────────────────────────────────────────

async def main():
    logger.info("App Screenshot Collector MCP Server starting (Android + iOS)...")
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream, write_stream, server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
