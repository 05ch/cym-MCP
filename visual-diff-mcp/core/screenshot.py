"""
模拟器截图模块

通过 xcrun simctl 对 iOS 模拟器进行截图，
支持指定设备名称，自动解析输出路径。
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import time
from pathlib import Path

logger = logging.getLogger("visual-diff.screenshot")


def capture_simulator_screenshot(
    device_name: str = "iPhone 17",
    output_path: str | None = None,
) -> str:
    """
    截取指定 iOS 模拟器当前画面。

    Args:
        device_name: 模拟器名称（如 'iPhone 17'）
        output_path: 自定义输出路径，若为 None 则用临时路径

    Returns:
        PNG 截图文件绝对路径
    """
    if output_path is None:
        output_path = os.path.join(
            tempfile.gettempdir(),
            f"visual_diff_{int(time.time())}.png",
        )

    logger.info("📸 截取 '%s' 模拟器画面...", device_name)

    # 1. 确保模拟器已启动
    _ensure_booted(device_name)

    # 2. 执行截图
    result = subprocess.run(
        ["xcrun", "simctl", "io", device_name, "screenshot", output_path],
        capture_output=True,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        stderr = result.stderr.strip()
        # 尝试备用方式: 先 save 到默认路径
        if "not booted" in stderr.lower():
            _boot_device(device_name)
            time.sleep(2)
            result = subprocess.run(
                ["xcrun", "simctl", "io", device_name, "screenshot", output_path],
                capture_output=True,
                text=True,
                timeout=30,
            )

    if not os.path.exists(output_path) or os.path.getsize(output_path) < 100:
        raise RuntimeError(
            f"截图失败: {result.stderr.strip() if result.stderr else '文件为空'}"
        )

    logger.info("✅ 截图已保存: %s (%d bytes)", output_path, os.path.getsize(output_path))
    return output_path


def _ensure_booted(device_name: str) -> None:
    """确保设备已启动，若未启动则启动并等待就绪。"""
    result = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "booted"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if device_name in result.stdout:
        logger.info("模拟器 '%s' 已启动", device_name)
        return

    logger.info("模拟器 '%s' 未启动，正在启动...", device_name)
    _boot_device(device_name)
    time.sleep(3)


def _boot_device(device_name: str) -> None:
    """启动指定名称的模拟器。"""
    subprocess.run(
        ["xcrun", "simctl", "boot", device_name],
        capture_output=True,
        timeout=30,
    )


def list_booted_devices() -> list[str]:
    """列出所有已启动的模拟器。"""
    result = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "booted"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    devices: list[str] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if line and not line.startswith("=") and "Booted" in line:
            # 提取设备名 (括号前的内容)
            name = line.split("(")[0].strip()
            if name:
                devices.append(name)
    return devices
