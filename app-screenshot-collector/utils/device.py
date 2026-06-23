"""
设备连接封装
提供跨平台（Android/iOS）的统一设备操作接口

Android: 基于 uiautomator2 + ADB
iOS: 基于 facebook-wda (WebDriverAgent)
"""

import os
import re
import subprocess
import time
from abc import ABC, abstractmethod
from typing import Optional, Tuple


# ═══════════════════════════════════════════════════════════════════
# 抽象基类
# ═══════════════════════════════════════════════════════════════════

class DeviceWrapper(ABC):
    """跨平台设备封装抽象基类"""

    @abstractmethod
    def dump_hierarchy(self) -> str:
        """获取当前页面的 UI 层次结构 XML"""
        ...

    @abstractmethod
    def screenshot(self, filepath: str) -> str:
        """截图并保存到指定路径，返回文件路径"""
        ...

    @abstractmethod
    def click(self, x: int, y: int) -> bool:
        """点击指定坐标"""
        ...

    @abstractmethod
    def click_by_bounds(self, bounds_str: str) -> bool:
        """根据 bounds 字符串点击元素中心"""
        ...

    @abstractmethod
    def back(self) -> bool:
        """返回上一页"""
        ...

    @abstractmethod
    def scroll(self, direction: str = "down") -> bool:
        """滑动操作: up/down/left/right"""
        ...

    @abstractmethod
    def get_current_screen_identifier(self) -> str:
        """获取当前页面标识（Android Activity / iOS bundle_id+VC）"""
        ...

    @abstractmethod
    def app_start(self, app_id: str) -> bool:
        """启动 App"""
        ...

    @abstractmethod
    def app_stop(self, app_id: str) -> bool:
        """停止 App"""
        ...

    @property
    @abstractmethod
    def screen_size(self) -> Tuple[int, int]:
        """获取屏幕尺寸 (width, height)"""
        ...


# ═══════════════════════════════════════════════════════════════════
# Android 实现
# ═══════════════════════════════════════════════════════════════════

class AndroidDeviceWrapper(DeviceWrapper):
    """Android 设备封装，基于 uiautomator2"""

    def __init__(self, serial: Optional[str] = None):
        import uiautomator2 as u2
        if serial:
            self._device = u2.connect(serial)
        else:
            self._device = u2.connect()

    @property
    def raw(self):
        return self._device

    def dump_hierarchy(self) -> str:
        return self._device.dump_hierarchy()

    def screenshot(self, filepath: str) -> str:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        self._device.screenshot(filepath)
        return filepath

    def click(self, x: int, y: int) -> bool:
        try:
            self._device.click(x, y)
            return True
        except Exception:
            return False

    def click_by_bounds(self, bounds_str: str) -> bool:
        match = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds_str)
        if not match:
            return False
        x1, y1, x2, y2 = map(int, match.groups())
        return self.click((x1 + x2) // 2, (y1 + y2) // 2)

    def back(self) -> bool:
        try:
            self._device.press("back")
            return True
        except Exception:
            return False

    def scroll(self, direction: str = "down") -> bool:
        w = self._device.info["displayWidth"]
        h = self._device.info["displayHeight"]
        sx, sy = w // 2, h // 2
        offsets = {"down": (0, -h//3), "up": (0, h//3), "left": (w//3, 0), "right": (-w//3, 0)}
        dx, dy = offsets.get(direction, (None, None))
        if dx is None:
            return False
        try:
            self._device.swipe(sx, sy, sx + dx, sy + dy, duration=0.3)
            return True
        except Exception:
            return False

    def get_current_screen_identifier(self) -> str:
        try:
            output = subprocess.check_output(
                ["adb", "shell", "dumpsys", "activity", "activities"],
                timeout=5,
            ).decode("utf-8", errors="replace")

            for marker in ("topResumedActivity", "mResumedActivity", "mFocusedActivity"):
                for line in output.split("\n"):
                    if marker in line.strip():
                        match = re.search(r'u\d+\s+([\w.]+(?:/[\w.]+)?)', line)
                        if match:
                            return match.group(1)
            return "unknown"
        except Exception:
            return "unknown"

    def app_start(self, app_id: str) -> bool:
        try:
            self._device.app_start(app_id)
            time.sleep(2)
            return True
        except Exception:
            return False

    def app_stop(self, app_id: str) -> bool:
        try:
            self._device.app_stop(app_id)
            return True
        except Exception:
            return False

    @property
    def screen_size(self) -> Tuple[int, int]:
        info = self._device.info
        return info.get("displayWidth", 1080), info.get("displayHeight", 1920)
