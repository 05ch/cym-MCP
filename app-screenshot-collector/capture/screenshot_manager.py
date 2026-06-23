"""
截图管理
负责截图文件的保存、命名、目录管理

输出结构:
    {output_dir}/
    └── {app_id}/
        ├── tpl_001.png
        ├── tpl_002.png
        └── ...
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class ScreenshotManager:
    """截图文件管理器"""

    def __init__(self, package_name: str, base_dir: str = "app_assets"):
        self.package_name = package_name
        self.base_dir = base_dir
        self.screenshots_dir = os.path.join(base_dir, package_name)
        self._counter = 0
        self._ensure_dir()

    def _ensure_dir(self) -> None:
        os.makedirs(self.screenshots_dir, exist_ok=True)
        logger.info(f"Screenshot directory: {self.screenshots_dir}")

    def _infer_counter(self) -> None:
        if not os.path.exists(self.screenshots_dir):
            self._counter = 0
            return

        max_num = 0
        for fname in os.listdir(self.screenshots_dir):
            if fname.startswith("tpl_") and fname.endswith(".png"):
                try:
                    num = int(fname.replace("tpl_", "").replace(".png", ""))
                    max_num = max(max_num, num)
                except ValueError:
                    pass
        self._counter = max_num

    def capture(self, device, fingerprint: Optional[str] = None) -> str:
        """
        截图并保存

        :param device: DeviceWrapper 实例
        :param fingerprint: 页面指纹（用于日志）
        :return: template_id，如 "tpl_001"
        """
        if self._counter == 0:
            self._infer_counter()

        self._counter += 1
        template_id = f"tpl_{self._counter:03d}"
        filepath = os.path.join(self.screenshots_dir, f"{template_id}.png")

        device.screenshot(filepath)
        logger.info(f"Screenshot saved: {template_id} "
                    f"(fingerprint={fingerprint[:12] if fingerprint else 'N/A'}...)")

        return template_id

    def list_templates(self) -> list:
        """列出所有已截图模板"""
        if not os.path.exists(self.screenshots_dir):
            return []
        templates = []
        for fname in sorted(os.listdir(self.screenshots_dir)):
            if fname.startswith("tpl_") and fname.endswith(".png"):
                templates.append(fname.replace(".png", ""))
        return templates
