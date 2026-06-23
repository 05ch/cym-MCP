"""
Headless Widget Tester — 动态无头测试执行与渲染异常捕获。

核心能力:
1. 动态生成 flutter_test 包装代码，包裹大模型生成的 Widget
2. 在沙盒容器中执行 flutter test
3. 精准解析 RenderFlex overflowed 等渲染异常
"""

from __future__ import annotations

import logging
import os
import re
import textwrap
from typing import Any

from .container_manager import FlutterSandbox

logger = logging.getLogger(__name__)

# 测试文件模板
TEST_TEMPLATE = textwrap.dedent("""\
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import '../lib/generated_ui.dart';

void main() {
  testWidgets('UI Render Test', (WidgetTester tester) async {
    // iPhone 13 标准分辨率
    tester.view.physicalSize = const Size(1170, 2532);
    tester.view.devicePixelRatio = 3.0;

    // 收集所有渲染异常
    final List<FlutterErrorDetails> renderErrors = [];
    FlutterError.onError = (FlutterErrorDetails details) {
      renderErrors.add(details);
    };

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: {widget_name}(),
        ),
      ),
    );

    // 多帧 pump 确保布局完成
    await tester.pump();
    await tester.pump();
    await tester.pump();

    // 断言：不应该有任何渲染异常
    if (renderErrors.isNotEmpty) {
      final msg = renderErrors.map((e) => e.exceptionAsString()).join(' | ');
      // 包含 RenderFlex 等关键词方便解析
      throw Exception('RENDER_ERROR: $msg');
    }
  });
}
""")


class HeadlessTester:
    """封装无头 Widget 测试的生成、执行与结果解析。"""

    def __init__(self, sandbox: FlutterSandbox) -> None:
        self._sandbox = sandbox

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------

    def run_widget_test(self, widget_class_name: str) -> dict[str, Any]:
        """
        使用 flutter test 无头渲染 widget_class_name。

        Args:
            widget_class_name: generated_ui.dart 中的主 Widget 类名

        Returns:
            {
                "passed": bool,
                "render_overflow": bool,
                "overflow_pixels": list[str],     # 具体溢出像素值
                "error_details": str,              # 解析后的核心异常
                "raw_output": str,                 # flutter test 完整输出
            }
        """
        # 1. 生成测试文件
        test_content = TEST_TEMPLATE.replace("{widget_name}", widget_class_name)
        self._write_test_file(test_content)

        # 2. 获取容器内的 pubspec 并确保 flutter_test 依赖已就绪
        self._ensure_test_deps()

        # 3. 执行测试
        code, stdout, stderr = self._sandbox.run_command(
            ["bash", "-c", "cd /workspace && flutter test test/widget_test.dart --no-pub"],
            timeout=180,
        )
        combined = stdout + "\n" + stderr if stderr else stdout

        # 4. 解析结果
        passed = code == 0
        overflow_info = self._parse_renderflex_errors(combined) if not passed else []
        error_details = self._extract_core_error(combined) if not passed else ""

        return {
            "passed": passed,
            "render_overflow": len(overflow_info) > 0,
            "overflow_pixels": overflow_info,
            "error_details": error_details,
            "raw_output": combined,
        }

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _write_test_file(self, content: str) -> None:
        """将测试文件写入宿主机 workspace。"""
        host_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "workspace",
            "test",
            "widget_test.dart",
        )
        os.makedirs(os.path.dirname(host_path), exist_ok=True)
        with open(host_path, "w", encoding="utf-8") as f:
            f.write(content)
        logger.debug("测试文件已写入 %s (%d bytes)", host_path, len(content))

    def _ensure_test_deps(self) -> None:
        """
        确保 pubspec.yaml 包含 flutter_test 依赖。

        在 /workspace 中执行 flutter pub get，让 flutter_test 可用。
        """
        code, stdout, stderr = self._sandbox.run_command(
            "flutter pub get",
            timeout=120,
            workdir="/workspace",
        )
        if code != 0:
            logger.warning("flutter pub get 可能失败: %s", (stderr or stdout)[:300])

    @staticmethod
    def _parse_renderflex_errors(output: str) -> list[str]:
        """
        从 flutter test 输出中精准抓取 RenderFlex overflow 错误。

        匹配模式:
          RENDER_ERROR: A RenderFlex overflowed by XXXX pixels on the right.
          或原始格式: A RenderFlex overflowed by XXX pixels on the bottom.
        """
        # 匹配我们的自定义 RENDER_ERROR 格式
        render_error_pattern = re.compile(
            r"RENDER_ERROR:\s*(.+?)(?:\n|$)",
            re.IGNORECASE,
        )
        for m in render_error_pattern.finditer(output):
            return [m.group(1).strip()]

        # 回退: 匹配原始 RenderFlex 溢出格式
        pattern = re.compile(
            r"(?:A\s+)?RenderFlex\s+overflowed\s+by\s+\d+[.,]?\d*\s+pixels?\s+on\s+the\s+(right|bottom|left|top)[^.]*\.?",
            re.IGNORECASE,
        )
        return [m.group(0) for m in pattern.finditer(output)]

    @staticmethod
    def _extract_core_error(output: str) -> str:
        """
        从大量输出中提取最核心的异常信息。

        优先级:
        1. RENDER_ERROR 自定义格式
        2. RenderFlex overflow 行
        3. Exception / Error 行
        4. 测试摘要尾行
        """
        # 1. RENDER_ERROR
        m = re.search(r"RENDER_ERROR:\s*(.+?)(?:\n|$)", output, re.IGNORECASE)
        if m:
            return m.group(1).strip()

        # 2. RenderFlex
        rf = HeadlessTester._parse_renderflex_errors(output)
        if rf:
            return "\n".join(rf)

        # 3. Exception / Error / Test failed
        test_fail = re.findall(
            r"(?:Exception|Error|Test failed)[:\s]*(.+?)(?:\n|$)",
            output,
            re.IGNORECASE,
        )
        if test_fail:
            return "\n".join(test_fail[:5])

        # 4. 取最后 15 行有意义的内容
        lines = [l.strip() for l in output.split("\n") if l.strip()]
        return "\n".join(lines[-10:])
