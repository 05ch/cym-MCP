"""
UI 稳定检测
替代 sleep(1) 的智能等待方案

连续采集 xml1, xml2, xml3，
若 hash(xml1) == hash(xml2) == hash(xml3) 且持续时间 >= 500ms，
判定页面稳定。
"""

import hashlib
import logging
import time

logger = logging.getLogger(__name__)

# 默认参数
DEFAULT_POLL_INTERVAL_MS = 200    # 轮询间隔
DEFAULT_STABLE_COUNT = 3          # 连续相同时判定稳定
DEFAULT_MAX_WAIT_MS = 10000       # 最大等待时间


def _hash_xml(xml_str: str) -> str:
    """计算 XML 的快速哈希"""
    return hashlib.md5(xml_str.encode("utf-8")).hexdigest()


def wait_until_stable(
    device,
    max_wait_ms: int = DEFAULT_MAX_WAIT_MS,
    poll_interval_ms: int = DEFAULT_POLL_INTERVAL_MS,
    stable_count: int = DEFAULT_STABLE_COUNT,
) -> bool:
    """
    等待 UI 稳定

    连续采集 XML N 次，若全部哈希相同且持续时间 >= poll_interval_ms * (N-1)，
    判定页面稳定。
    """
    start_time = time.time()
    max_wait_s = max_wait_ms / 1000.0
    recent_hashes: list = []

    logger.debug(f"wait_until_stable: max_wait={max_wait_ms}ms, "
                 f"interval={poll_interval_ms}ms, stable_count={stable_count}")

    while time.time() - start_time < max_wait_s:
        try:
            xml_str = device.dump_hierarchy()
        except Exception as e:
            logger.warning(f"dump_hierarchy failed: {e}")
            time.sleep(poll_interval_ms / 1000.0)
            continue

        current_hash = _hash_xml(xml_str)
        recent_hashes.append(current_hash)

        if len(recent_hashes) > stable_count:
            recent_hashes.pop(0)

        if len(recent_hashes) >= stable_count:
            if len(set(recent_hashes)) == 1:
                elapsed_ms = int((time.time() - start_time) * 1000)
                logger.debug(f"UI stable after {elapsed_ms}ms")
                return True

        time.sleep(poll_interval_ms / 1000.0)

    elapsed_ms = int((time.time() - start_time) * 1000)
    logger.warning(f"wait_until_stable timeout after {elapsed_ms}ms")
    return False
