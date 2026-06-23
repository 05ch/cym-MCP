"""
iOS 设备封装
基于 Appium + XCUITest 驱动（自动管理 WDA 部署和签名）

连接方式：Appium Server (默认 http://127.0.0.1:4723)
依赖：
    pip3 install Appium-Python-Client
    npm install -g appium
    appium driver install xcuitest
"""

import logging
import os
import re
import time
from typing import Optional, Tuple

from utils.device import DeviceWrapper

logger = logging.getLogger(__name__)

# Appium 默认地址
APPIUM_DEFAULT_URL = "http://127.0.0.1:4723"
IOS_BOUNDS_PATTERN = re.compile(r'\{\{(\d+),(\d+)\},\{(\d+),(\d+)\}\}')


class IOSDeviceWrapper(DeviceWrapper):
    """iOS 设备封装，基于 Appium XCUITest"""

    def __init__(
        self,
        bundle_id: Optional[str] = None,
        udid: Optional[str] = None,
        appium_url: Optional[str] = None,
    ):
        self._bundle_id = bundle_id
        self._udid = udid
        self._appium_url = appium_url or APPIUM_DEFAULT_URL
        self._driver = None
        self._screen_size_cache: Optional[Tuple[int, int]] = None

    # ── 连接管理 ──────────────────────────────────────────────

    def _require_driver(self):
        if self._driver is None:
            raise RuntimeError(
                "Appium driver not connected. "
                "Ensure Appium server is running (appium) and the device is connected."
            )

    def _ensure_driver(self, app_id: str):
        """确保 Appium driver 已连接（延迟连接）"""
        if self._driver is not None:
            return

        from appium import webdriver
        from appium.options.ios import XCUITestOptions

        options = XCUITestOptions()
        options.platform_name = "iOS"
        options.automation_name = "XCUITest"
        options.bundle_id = app_id
        options.no_reset = True
        options.auto_accept_alerts = True

        if self._udid:
            options.udid = self._udid

        # 签名配置（从环境变量读取，与 app-ui-crawler 保持一致）
        options.xcode_org_id = os.environ.get("APPIUM_XCODE_ORG_ID", "A59ATN2JN2")
        options.xcode_signing_id = os.environ.get("APPIUM_XCODE_SIGNING_ID", "iPhone Developer")
        options.updated_wda_bundle_id = os.environ.get(
            "APPIUM_WDA_BUNDLE_ID", "com.chaix.WebDriverAgentRunner"
        )
        options.wda_launch_timeout = 300000  # 5 分钟，首次 WDA 构建

        logger.info(f"Connecting to Appium at {self._appium_url}...")
        self._driver = webdriver.Remote(
            command_executor=self._appium_url,
            options=options,
        )
        logger.info("Appium driver connected")

    @property
    def raw(self):
        return self._driver

    # ── 核心接口 ──────────────────────────────────────────────

    def dump_hierarchy(self) -> str:
        self._require_driver()
        return self._driver.page_source

    def screenshot(self, filepath: str) -> str:
        self._require_driver()
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        self._driver.save_screenshot(filepath)
        return filepath

    def click(self, x: int, y: int) -> bool:
        self._require_driver()
        try:
            # Appium: tap 接受相对坐标 [(x, y)]
            self._driver.tap([(x, y)])
            return True
        except Exception:
            return False

    def click_by_bounds(self, bounds_str: str) -> bool:
        x, y, w, h = _parse_bounds(bounds_str)
        return self.click(x + w // 2, y + h // 2)

    def back(self) -> bool:
        self._require_driver()
        try:
            self._driver.back()
            return True
        except Exception:
            return False

    def scroll(self, direction: str = "down") -> bool:
        self._require_driver()
        w, h = self.screen_size
        sx, sy = w // 2, h // 2
        offsets = {"down": (0, -h//3), "up": (0, h//3), "left": (w//3, 0), "right": (-w//3, 0)}
        dx, dy = offsets.get(direction, (None, None))
        if dx is None:
            return False
        try:
            self._driver.swipe(sx, sy, sx + dx, sy + dy)
            return True
        except Exception:
            return False

    def get_current_screen_identifier(self) -> str:
        self._require_driver()
        try:
            import xml.etree.ElementTree as ET
            root = ET.fromstring(self._driver.page_source)

            nav_titles = []
            for node in root.iter():
                if "NavigationBar" in node.attrib.get("type", ""):
                    for child in node.iter():
                        if "StaticText" in child.attrib.get("type", ""):
                            label = child.attrib.get("label", "")
                            if label and label not in nav_titles:
                                nav_titles.append(label)

            bundle_id = self._bundle_id or "unknown"
            title_part = "|".join(nav_titles[:2]) if nav_titles else "unknown"
            return f"{bundle_id}/{title_part}"
        except Exception:
            return f"{self._bundle_id or 'unknown'}/unknown"

    def app_start(self, app_id: str) -> bool:
        self._bundle_id = app_id
        try:
            self._ensure_driver(app_id)

            # 冷启动：先终止再从首页开始
            try:
                self._driver.terminate_app(app_id)
                time.sleep(1)
            except Exception:
                pass

            self._driver.activate_app(app_id)
            time.sleep(3)
            logger.info(f"App started via Appium: {app_id}")
            return True
        except Exception as e:
            logger.error(f"Appium app_start failed: {e}")
            return False

    def app_stop(self, app_id: str) -> bool:
        if self._driver:
            try:
                self._driver.terminate_app(app_id)
                return True
            except Exception:
                pass
        return False

    @property
    def screen_size(self) -> Tuple[int, int]:
        if self._screen_size_cache:
            return self._screen_size_cache

        if self._driver:
            try:
                size = self._driver.get_window_size()
                w, h = int(size["width"]), int(size["height"])
                self._screen_size_cache = (w, h)
                return w, h
            except Exception:
                pass

        return 1170, 2532


# ── 辅助函数 ──────────────────────────────────────────────────

def _parse_bounds(bounds_str: str) -> Tuple[int, int, int, int]:
    """解析 bounds 为 (x, y, w, h)"""
    match = IOS_BOUNDS_PATTERN.match(bounds_str)
    if match:
        return tuple(map(int, match.groups()))
    # 降级: Android 格式 [x1,y1][x2,y2]
    match = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds_str)
    if match:
        x1, y1, x2, y2 = map(int, match.groups())
        return x1, y1, x2 - x1, y2 - y1
    return 0, 0, 0, 0
