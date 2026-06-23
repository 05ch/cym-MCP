"""
会话状态管理
维护探索过程中所有状态：已见指纹、已访问操作、截图计数

支持 Android 和 iOS 双平台
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Set, Optional
import os


@dataclass
class Session:
    """App 探索会话状态（跨平台）"""

    app_id: str                              # App 标识（Android package / iOS bundle_id）
    output_dir: str                          # 输出根目录
    platform: str = "android"                # 平台标识: "android" | "ios"
    device: Any = None                       # DeviceWrapper 实例

    # 已截图的页面指纹集合（去重）
    seen_fingerprints: Set[str] = field(default_factory=set)

    # 每个页面上已执行过的操作：fingerprint -> {action_key, ...}
    visited_actions: Dict[str, Set[str]] = field(default_factory=dict)

    # 截图计数器
    screenshot_counter: int = 0

    # 当前页面指纹
    current_fingerprint: Optional[str] = None

    @property
    def screenshots_dir(self) -> str:
        """截图输出目录"""
        return os.path.join(self.output_dir, self.app_id)

    def is_fingerprint_seen(self, fingerprint: str) -> bool:
        """检查指纹是否已截图"""
        return fingerprint in self.seen_fingerprints

    def mark_fingerprint_seen(self, fingerprint: str) -> None:
        """标记指纹已截图"""
        self.seen_fingerprints.add(fingerprint)

    def is_action_visited(self, fingerprint: str, action_key: str) -> bool:
        """检查某页面上的某操作是否已执行过"""
        return action_key in self.visited_actions.get(fingerprint, set())

    def mark_action_visited(self, fingerprint: str, action_key: str) -> None:
        """标记操作为已执行"""
        if fingerprint not in self.visited_actions:
            self.visited_actions[fingerprint] = set()
        self.visited_actions[fingerprint].add(action_key)

    def next_screenshot_name(self) -> str:
        """生成下一个截图文件名"""
        self.screenshot_counter += 1
        return f"tpl_{self.screenshot_counter:03d}.png"
