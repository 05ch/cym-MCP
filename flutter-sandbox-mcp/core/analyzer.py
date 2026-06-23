"""
Dart Static Analyzer — 快速失败拦截器。

将大模型生成的 Dart 代码写入 workspace，依次执行:
1. dart format  — 格式化 + 语法正确性检查
2. dart analyze — 类型与静态语义检查

只有当两步都通过后，才进入耗时的 flutter test 环节。
"""

from __future__ import annotations

import logging
import os
import re

from .container_manager import FlutterSandbox

logger = logging.getLogger(__name__)

# 生成的代码写入位置 (容器内路径)
GENERATED_DART = "/workspace/lib/generated_ui.dart"


class DartAnalyzer:
    """封装 dart format + dart analyze 的静态检查流水线。"""

    def __init__(self, sandbox: FlutterSandbox) -> None:
        self._sandbox = sandbox

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------

    def analyze_and_format(self, dart_code: str) -> dict:
        """
        对 dart_code 执行 format → analyze 流水线。

        Args:
            dart_code: 完整的 .dart 文件内容 (含 import 和 class 定义)

        Returns:
            {
                "success": bool,
                "formatted_code": str | None,   # 格式化后的代码
                "errors": list[dict],            # [{ "line": int, "severity": str, "message": str }]
                "raw_errors": str                # 原始错误输出 (供调试)
            }
        """
        self._write_code(dart_code)

        # 第一步: format
        fmt_ok, formatted = self._run_format()

        # 第二步: analyze (无论 format 是否成功都执行，因为分析结果更有价值)
        analyze_ok, errors, raw = self._run_analyze()

        success = fmt_ok and analyze_ok

        return {
            "success": success,
            "formatted_code": formatted if formatted != dart_code else None,
            "errors": errors,
            "raw_errors": raw if not success else "",
        }

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _write_code(self, dart_code: str) -> None:
        """将代码写入宿主机 workspace，容器自动可见。"""
        host_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "workspace",
            "lib",
            "generated_ui.dart",
        )
        os.makedirs(os.path.dirname(host_path), exist_ok=True)
        with open(host_path, "w", encoding="utf-8") as f:
            f.write(dart_code)
        logger.debug("代码已写入 %s (%d bytes)", host_path, len(dart_code))

    def _run_format(self) -> tuple[bool, str]:
        """
        执行 dart format，返回 (ok, formatted_code)。

        dart format 一旦出错 (exit_code != 0) 说明代码有语法错误
        无法被 formatter 解析。
        """
        code, stdout, stderr = self._sandbox.run_command(
            f"dart format {GENERATED_DART}",
            timeout=30,
        )

        # 读取格式化后的代码（无论是否成功，format 会就地修改文件）
        formatted = self._read_code()

        if code != 0:
            error_text = stderr or stdout
            logger.warning("dart format 失败 (exit=%d): %s", code, error_text[:300])
            return False, formatted

        logger.debug("dart format 通过")
        return True, formatted

    def _run_analyze(self) -> tuple[bool, list[dict], str]:
        """
        执行 dart analyze，解析错误输出为标准格式。

        注意: 仅 error/warning 视为失败，info (lint 建议) 不影响 success。

        返回 (ok, parsed_errors, raw_output)。
        """
        code, stdout, stderr = self._sandbox.run_command(
            f"dart analyze {GENERATED_DART}",
            timeout=60,
        )

        combined = stdout + "\n" + stderr if stderr else stdout

        # 解析所有问题（包括 info）
        all_issues = self._parse_analyze_output(combined)

        # 仅 error 和 warning 算真正的失败
        real_errors = [e for e in all_issues if e["severity"] in ("error", "warning")]

        if not real_errors:
            logger.debug("dart analyze 通过 (仅 info 级别提示)")
            return True, all_issues, ""

        logger.info("dart analyze 发现 %d 个 error/warning", len(real_errors))
        return False, real_errors, combined

    @staticmethod
    def _parse_analyze_output(output: str) -> list[dict]:
        """
        从 dart analyze 输出中提取结构化错误。

        匹配模式（允许前导空格）:
            info - generated_ui.dart:3:7 - ...message... - lint_rule
            error - lib/generated_ui.dart:42:15 - Undefined class 'Foo'.
            warning - generated_ui.dart:10:5 - ...
        """
        errors: list[dict] = []
        # 关键: file path 部分可选前缀目录 (如 lib/ 或直接文件名)
        pattern = re.compile(
            r"^\s*(error|warning|info)\s*[-•]\s*"
            r"(?:.*[/\\])?"
            r"(generated_ui\.dart):(\d+):(\d+)\s*[-•]\s*"
            r"(.+?)(?:\s*[-•]\s*\w+)?$",  # message 末尾可能带 lint rule
            re.MULTILINE | re.IGNORECASE,
        )
        for match in pattern.finditer(output):
            errors.append({
                "severity": match.group(1).lower(),
                "file": match.group(2),
                "line": int(match.group(3)),
                "column": int(match.group(4)),
                "message": match.group(5).strip(),
            })

        # 如果没有匹配到标准格式，提取所有非空错误行
        if not errors and output.strip():
            for line in output.split("\n"):
                line = line.strip()
                # 跳过 "No issues found!" 等正面信息
                if not line or line.startswith("Analyzing"):
                    continue
                if "no issues found" in line.lower() or "no issues!" in line.lower():
                    continue
                if any(kw in line.lower() for kw in ("error", "warning", "undefined", "not found", "cannot resolve", "isn't a")):
                    errors.append({
                        "severity": "error",
                        "file": "generated_ui.dart",
                        "line": 0,
                        "column": 0,
                        "message": line,
                    })

        return errors

    def _read_code(self) -> str:
        """从 workspace 读取当前代码。"""
        host_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "workspace",
            "lib",
            "generated_ui.dart",
        )
        try:
            with open(host_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return ""
