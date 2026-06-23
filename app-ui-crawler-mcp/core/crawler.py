"""
状态图遍历爬虫核心模块。

基于 Appium 驱动真机 App，通过结构指纹 Hash 防死循环，
自动遍历页面并输出脱敏 JSON + 骨架图。

红线：
- 真机接管模式：appPackage/bundleId + noReset，禁止安装 APK/IPA
- 每步计算结构指纹，Hash 碰撞 → 回退
- 零隐私泄漏：只保存脱敏 JSON + 灰色骨架图
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.options.ios import XCUITestOptions
from appium.webdriver.common.appiumby import AppiumBy

from core.fingerprint import (
    clean_and_parse_xml,
    compute_structure_hash,
    draw_skeleton_image,
)

logger = logging.getLogger("app-ui-crawler")

# ---------------------------------------------------------------------------
# 输出目录
# ---------------------------------------------------------------------------

OUTPUT_DIR = Path("/tmp/mcp_reverse")


# ---------------------------------------------------------------------------
# Android / iOS Capabilities 模板
# ---------------------------------------------------------------------------

def _build_android_options(app_id: str) -> UiAutomator2Options:
    """构建 Android UiAutomator2 配置（接管已安装 App，不重装）。"""
    options = UiAutomator2Options()
    options.platform_name = "Android"
    options.automation_name = "UiAutomator2"
    options.app_package = app_id
    options.app_activity = "*"
    options.no_reset = True
    options.dont_stop_app_on_reset = True
    # 跳过权限弹窗等系统对话框
    options.auto_grant_permissions = True
    options.skip_server_installation = True
    return options


def _build_ios_options(app_id: str, udid: str = "") -> XCUITestOptions:
    """构建 iOS XCUITest 配置（接管已安装 App，不重装）。"""
    import os

    options = XCUITestOptions()
    options.platform_name = "iOS"
    options.automation_name = "XCUITest"
    options.bundle_id = app_id
    options.no_reset = True
    if udid:
        options.udid = udid
    # 跳过系统对话框
    options.auto_accept_alerts = True

    # 签名配置（真机必需）
    # 优先从环境变量读取，回退到默认值
    xcode_org_id = os.environ.get("APPIUM_XCODE_ORG_ID", "A59ATN2JN2")
    xcode_signing_id = os.environ.get("APPIUM_XCODE_SIGNING_ID", "iPhone Developer")
    updated_wda_bundle_id = os.environ.get(
        "APPIUM_WDA_BUNDLE_ID", "com.chaix.WebDriverAgentRunner"
    )

    options.xcode_org_id = xcode_org_id
    options.xcode_signing_id = xcode_signing_id
    options.updated_wda_bundle_id = updated_wda_bundle_id
    # 首次构建 WDA 可能很慢，给足超时时间
    options.wda_launch_timeout = 300000

    return options


# ---------------------------------------------------------------------------
# StateGraphCrawler
# ---------------------------------------------------------------------------

class StateGraphCrawler:
    """
    状态图遍历爬虫 —— 维护访问过的 Hash 集合，防死循环探索。

    用法:
        crawler = StateGraphCrawler("android", "com.example.app")
        result = crawler.start_exploration(max_steps=30)
    """

    def __init__(
        self,
        platform: str,
        app_id: str,
        device_udid: str = "",
        appium_server_url: str = "http://127.0.0.1:4723",
    ):
        """
        Args:
            platform:          'android' 或 'ios'
            app_id:            Android appPackage 或 iOS bundleId
            device_udid:       iOS 设备 UDID（Android 可留空）
            appium_server_url: Appium Server 地址
        """
        platform = platform.lower()
        if platform not in ("android", "ios"):
            raise ValueError(f"不支持的平台: {platform}，仅支持 'android' / 'ios'")

        self.platform = platform
        self.app_id = app_id
        self.device_udid = device_udid
        self.appium_server_url = appium_server_url
        self.driver: webdriver.Remote | None = None
        self.visited_hashes: set[str] = set()
        self.step_count = 0
        self.pages: list[dict[str, Any]] = []
        self.navigation_edges: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # 连接 / 断开
    # ------------------------------------------------------------------

    def connect(self) -> None:
        """建立 Appium 会话，接管真机 App。"""
        if self.platform == "android":
            options = _build_android_options(self.app_id)
        else:
            options = _build_ios_options(self.app_id, self.device_udid)

        logger.info("正在连接 Appium Server (%s) ...", self.appium_server_url)
        self.driver = webdriver.Remote(
            command_executor=self.appium_server_url,
            options=options,
        )
        # 等待页面稳定
        time.sleep(3)
        logger.info("会话已建立，当前 package/bundle: %s", self.app_id)

    def disconnect(self) -> None:
        """安全关闭 Appium 会话。"""
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        logger.info("会话已关闭")

    # ------------------------------------------------------------------
    # 单步操作
    # ------------------------------------------------------------------

    def _get_screen_size(self) -> tuple[int, int]:
        """获取当前屏幕尺寸 (width, height)。"""
        size = self.driver.get_window_size()
        return size["width"], size["height"]

    def _capture_page(self) -> dict | None:
        """
        抓取当前页面：解析 XML → 脱敏 → 计算 Hash → 保存骨架。

        Returns:
            页面描述 dict，若 Hash 已访问则返回 None。
        """
        driver = self.driver
        page_source = driver.page_source
        screen_size = self._get_screen_size()

        # 1. 脱敏
        cleaned_tree = clean_and_parse_xml(page_source, self.platform)

        # 2. 结构指纹
        hash_val = compute_structure_hash(cleaned_tree)

        if hash_val in self.visited_hashes:
            logger.info("Hash %s 已访问过，跳过", hash_val[:8])
            return None

        self.visited_hashes.add(hash_val)

        # 3. 保存脱敏 JSON
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        page_dir = OUTPUT_DIR / f"page_{self.step_count:03d}_{timestamp}"
        page_dir.mkdir(parents=True, exist_ok=True)

        json_path = page_dir / "cleaned_tree.json"
        json_path.write_text(
            json.dumps(cleaned_tree, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        # 4. 绘制骨架图
        skeleton_path = page_dir / "skeleton.png"
        draw_skeleton_image(cleaned_tree, str(skeleton_path), screen_size)

        page_info = {
            "step": self.step_count,
            "hash": hash_val,
            "screen_size": screen_size,
            "cleaned_tree_path": str(json_path),
            "skeleton_path": str(skeleton_path),
            "timestamp": timestamp,
        }
        self.pages.append(page_info)
        logger.info(
            "新页面 step=%d hash=%s skeleton=%s",
            self.step_count,
            hash_val[:8],
            skeleton_path,
        )
        return page_info

    def _go_back(self) -> bool:
        """
        回退到上一页面。
        优先查找并点击 Back/返回按钮，失败时降级为手势。
        iOS: 边缘右滑  |  Android: driver.back()
        """
        driver = self.driver
        try:
            # 先尝试找 Back 按钮（iOS 导航栏左侧按钮）
            if self.platform == "ios":
                back_btns = driver.find_elements(
                    AppiumBy.XPATH,
                    "//XCUIElementTypeButton[contains(@label, 'Back') or contains(@label, '返回') "
                    "or contains(@label, '日历') or contains(@name, 'Back')]"
                )
                if back_btns:
                    back_btns[0].click()
                    time.sleep(1.5)
                    return True
                # 降级：边缘右滑
                size = driver.get_window_size()
                w, h = size["width"], size["height"]
                driver.swipe(
                    start_x=int(w * 0.05),
                    start_y=int(h * 0.5),
                    end_x=int(w * 0.6),
                    end_y=int(h * 0.5),
                    duration=300,
                )
            else:
                driver.back()
            time.sleep(1.5)
            return True
        except Exception as e:
            logger.warning("回退失败: %s", e)
            return False

    def _find_clickables(self) -> list:
        """找到当前页面所有可交互元素。iOS 用 accessible, Android 用 clickable。"""
        driver = self.driver
        try:
            if self.platform == "ios":
                elements = driver.find_elements(AppiumBy.XPATH, "//*[@accessible='true' and @enabled='true']")
            else:
                elements = driver.find_elements(AppiumBy.XPATH, "//*[@clickable='true']")
            return elements
        except Exception:
            return []

    def _record_nav_edge(self, from_hash: str, trigger: dict, to_hash: str) -> None:
        """记录一条导航边 from --[trigger]--> to。"""
        edge = {"from": from_hash, "via": trigger, "to": to_hash}
        self.navigation_edges.append(edge)
        logger.info("导航边: %s --[%s]--> %s", from_hash[:8], trigger.get("type", "?"), to_hash[:8])

    def _get_element_info(self, elem) -> dict:
        """从 Appium 元素提取导航所需的元信息 (iOS/Android 通用)。"""
        try:
            rect = elem.rect
            bounds = [rect["x"], rect["y"], rect["x"] + rect["width"], rect["y"] + rect["height"]]
        except Exception:
            bounds = [0, 0, 0, 0]
        # iOS: type/tag_name/label  |  Android: class/text/content-desc
        try:
            elem_class = (elem.get_attribute("type")
                          or elem.tag_name
                          or elem.get_attribute("class")
                          or "")
        except Exception:
            elem_class = ""
        try:
            elem_text = (elem.get_attribute("label")
                         or elem.get_attribute("name")
                         or elem.get_attribute("text")
                         or elem.get_attribute("content-desc")
                         or "")
        except Exception:
            elem_text = ""
        short_class = elem_class.split(".")[-1] if elem_class else "UIElement"
        return {"type": short_class, "bounds": bounds, "text": elem_text[:50] if elem_text else ""}

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------

    def start_exploration(self, max_steps: int = 20) -> dict[str, Any]:
        """
        启动自动遍历。

        Args:
            max_steps: 最大探索步数。

        Returns:
            {
                "platform": ...,
                "app_id": ...,
                "total_steps": ...,
                "unique_pages": ...,
                "hashes": [...],
                "pages": [...],
            }
        """
        if self.driver is None:
            self.connect()

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        # 冷启动：强制终止再激活，确保从首页开始
        try:
            self.driver.terminate_app(self.app_id)
            time.sleep(1)
            self.driver.activate_app(self.app_id)
            time.sleep(3)
        except Exception as e:
            logger.warning("冷启动失败（可能不支持 terminate_app）: %s", e)

        # 记录已点击过的元素（按页面 Hash 分组，避免重复点击同一元素）
        clicked_by_page: dict[str, set[int]] = {}
        consecutive_backoff = 0
        max_consecutive_backoff = 5

        # 导航边追踪
        last_page_hash: str | None = None
        last_trigger_elem: dict | None = None

        while self.step_count < max_steps:
            logger.info("--- Step %d / %d ---", self.step_count, max_steps)

            # 1. 采集当前页面
            page_info = self._capture_page()
            self.step_count += 1

            if page_info is None:
                # 当前页面 Hash 已访问过
                consecutive_backoff += 1
                if consecutive_backoff >= max_consecutive_backoff:
                    logger.info("连续 %d 次回退，终止遍历", consecutive_backoff)
                    break
                self._go_back()
                time.sleep(1)
                continue

            consecutive_backoff = 0
            hash_val = page_info["hash"]

            # 若上一轮点击了某元素到达了当前新页面 → 记录导航边
            if last_page_hash and last_trigger_elem and last_page_hash != hash_val:
                self._record_nav_edge(last_page_hash, last_trigger_elem, hash_val)
                last_page_hash = None
                last_trigger_elem = None

            # 2. 查找可点击元素
            clickables = self._find_clickables()
            if not clickables:
                logger.info("无可点击元素，回退")
                self._go_back()
                continue

            # 3. 该页面的点击记录
            if hash_val not in clicked_by_page:
                clicked_by_page[hash_val] = set()

            clicked_set = clicked_by_page[hash_val]

            # 4. 找第一个未点击过的元素，点击后验证页面是否变化
            clicked = False
            for idx, elem in enumerate(clickables):
                if idx in clicked_set:
                    continue
                try:
                    # 记录触发元素（用于导航图）
                    last_trigger_elem = self._get_element_info(elem)
                    last_page_hash = hash_val
                    elem.click()
                    time.sleep(2)

                    # 验证页面是否真的变了（过滤掉点了不导航的元素）
                    new_source = self.driver.page_source
                    new_cleaned = clean_and_parse_xml(new_source, self.platform)
                    new_hash = compute_structure_hash(new_cleaned)
                    clicked_set.add(idx)

                    if new_hash == hash_val:
                        # 点击未产生导航（如搜索框、键盘），跳过继续试下一个
                        logger.debug("元素 %d 未产生导航 (same hash)，跳过", idx)
                        continue

                    clicked = True
                    break
                except Exception as e:
                    logger.debug("点击元素 %d 失败: %s", idx, e)
                    clicked_set.add(idx)
                    continue

            if not clicked:
                # 所有元素都点击过了，回退
                logger.info("页面所有元素均已点击，回退")
                self._go_back()

        self.disconnect()

        # 输出导航图
        nav_graph = {
            "entry_page": self.pages[0]["hash"] if self.pages else "",
            "edges": self.navigation_edges,
        }
        nav_path = OUTPUT_DIR / "navigation_graph.json"
        nav_path.write_text(json.dumps(nav_graph, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info("导航图已写入 %s (%d 条边)", nav_path, len(self.navigation_edges))

        return {
            "platform": self.platform,
            "app_id": self.app_id,
            "total_steps": self.step_count,
            "unique_pages": len(self.pages),
            "hashes": [p["hash"] for p in self.pages],
            "pages": self.pages,
            "navigation_graph": {"entry_page": nav_graph["entry_page"], "edge_count": len(self.navigation_edges), "path": str(nav_path)},
        }
