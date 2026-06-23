"""
三 MCP 编排脚本 (优化 4)

一键串联: crawl → IR → layout → Flutter code → validate

使用 importlib 直接加载跨项目模块，避免 sys.path 与包名冲突。
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("pipeline")

# ---- 路径常量 ----
_FLUTTER_SANDBOX_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_APP_UI_DIR = os.path.join(_FLUTTER_SANDBOX_DIR, "..", "app-ui-crawler-mcp")
_LAYOUT_ENGINE_DIR = os.path.join(_FLUTTER_SANDBOX_DIR, "..", "layout-engine-mcp")
_VISUAL_DIFF_DIR = os.path.join(_FLUTTER_SANDBOX_DIR, "..", "visual-diff-mcp")


def _load_module(name: str, path: str):
    """用 importlib 从路径加载单个模块，不受包名冲突影响。"""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # fix relative imports within the module
    try:
        spec.loader.exec_module(mod)
    except ImportError as e:
        # 如果该模块有相对导入，确保它所在的目录在 sys.path 中
        parent_dir = os.path.dirname(path)
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        spec.loader.exec_module(mod)
    return mod


def _load_mapper():
    """加载 app-ui-crawler 的 mapper（及其依赖 geometry → layout-engine）。"""
    # 先加载 geometry（layout-engine 的依赖）
    _load_module(
        "core.geometry",
        os.path.join(_LAYOUT_ENGINE_DIR, "core", "geometry.py"),
    )
    return _load_module(
        "core.mapper",
        os.path.join(_APP_UI_DIR, "core", "mapper.py"),
    )


def _load_reconstructor():
    """加载 layout-engine 的 reconstructor。"""
    return _load_module(
        "core.reconstructor",
        os.path.join(_LAYOUT_ENGINE_DIR, "core", "reconstructor.py"),
    )


# ---------------------------------------------------------------------------
# Step 1: crawled data → IR (含 semantic_role, icon_hint)
# ---------------------------------------------------------------------------


def step_crawl_to_ir(task_dir: str, platform: str = "ios") -> dict:
    cleaned_path = os.path.join(task_dir, "cleaned_tree.json")
    if not os.path.exists(cleaned_path):
        raise FileNotFoundError(f"找不到 cleaned_tree.json: {cleaned_path}")
    with open(cleaned_path) as f:
        cleaned_tree = json.load(f)

    mapper = _load_mapper()
    ir_tree = mapper.normalize_to_ir(cleaned_tree, platform)
    logger.info("Step 1 ✓: cleaned_tree → IR (%d top-level children)", len(ir_tree.get("children", [])))
    return ir_tree


# ---------------------------------------------------------------------------
# Step 2: IR → 扁平元素 → Flexbox 布局
# ---------------------------------------------------------------------------


def step_ir_to_layout(ir_tree: dict) -> dict:
    flat_elements: list[dict] = []

    def _flatten(node: dict):
        b = node.get("bounds", {})
        if b.get("width", 0) > 0:
            el = {
                "id": str(len(flat_elements)),
                "type": node.get("type", "Container"),
                # layout-engine expects {x, y, w, h}
                "bounds": {"x": b["x"], "y": b["y"], "w": b["width"], "h": b["height"]},
            }
            if "semantic_role" in node:
                el["semantic_role"] = node["semantic_role"]
            if "icon_hint" in node:
                el["icon_hint"] = node["icon_hint"]
            flat_elements.append(el)
        for child in node.get("children", []):
            _flatten(child)

    _flatten(ir_tree)
    if not flat_elements:
        raise ValueError("IR 树中未找到有效元素")

    reconstructor = _load_reconstructor()
    layout_tree = reconstructor.LayoutReconstructor().build_tree(flat_elements)
    logger.info("Step 2 ✓: %d elements → Flexbox (root=%s)", len(flat_elements), layout_tree.get("type", "?"))
    return layout_tree


# ---------------------------------------------------------------------------
# Step 3: IR → Flutter Dart
# ---------------------------------------------------------------------------


def step_ir_to_flutter(ir_tree: dict, class_name: str = "GeneratedWidget") -> str:
    sys.path.insert(0, _FLUTTER_SANDBOX_DIR)
    from core.ir_to_flutter import generate_complete_file

    dart_code = generate_complete_file(ir_tree, class_name=class_name)
    logger.info("Step 3 ✓: %d lines Dart", dart_code.count("\n"))
    return dart_code


# ---------------------------------------------------------------------------
# Step 4: Analyze + Test
# ---------------------------------------------------------------------------


def step_validate(dart_code: str, class_name: str) -> dict:
    workspace_lib = os.path.join(_FLUTTER_SANDBOX_DIR, "workspace", "lib")
    os.makedirs(workspace_lib, exist_ok=True)
    with open(os.path.join(workspace_lib, "generated_ui.dart"), "w") as f:
        f.write(dart_code)

    sys.path.insert(0, _FLUTTER_SANDBOX_DIR)
    from core.container_manager import FlutterSandbox
    from core.analyzer import DartAnalyzer
    from core.widget_tester import HeadlessTester

    sandbox = FlutterSandbox()
    results = {}
    try:
        sandbox.start()
        analyzer = DartAnalyzer(sandbox)
        analyze_result = analyzer.analyze_and_format(dart_code)
        results["analyze"] = analyze_result
        logger.info("Step 4a: analyze → %s (%d errors)", "PASS" if analyze_result["success"] else "FAIL", len(analyze_result["errors"]))

        if analyze_result["success"]:
            tester = HeadlessTester(sandbox)
            test_result = tester.run_widget_test(class_name)
            results["test"] = test_result
            logger.info("Step 4b: flutter test → %s (overflow=%s)", "PASS" if test_result["passed"] else "FAIL", test_result["render_overflow"])
        else:
            results["test"] = {"passed": False, "error_details": "Skipped (analyze failed)"}
    finally:
        sandbox.cleanup()
    return results


# ---------------------------------------------------------------------------
# 完整流水线
# ---------------------------------------------------------------------------


def run_pipeline(task_dir: str, class_name: str = "GeneratedWidget", platform: str = "ios", device: str = "iPhone 17", max_iterations: int = 3) -> dict[str, Any]:
    logger.info("="*60)
    logger.info("🚀 启动完整流水线: %s", class_name)
    logger.info("="*60)

    ir_tree = step_crawl_to_ir(task_dir, platform)
    layout_tree = step_ir_to_layout(ir_tree)
    final_diff = {}

    for iteration in range(max_iterations):
        logger.info("--- Iteration %d/%d ---", iteration + 1, max_iterations)

        dart_code = step_ir_to_flutter(ir_tree, class_name)
        validation = step_validate(dart_code, class_name)

        if not validation["analyze"]["success"]:
            logger.error("❌ Analyze failed at iteration %d, stopping", iteration + 1)
            return {"ir_tree": ir_tree, "layout_tree": layout_tree, "dart_code": dart_code, "validation": validation}

        if not validation["test"]["passed"]:
            logger.warning("⚠️  Widget test failed, but continuing to visual diff")

        # Deploy
        deployed = step_deploy(class_name, device)
        if not deployed:
            logger.error("❌ Deploy failed at iteration %d", iteration + 1)
            return {"ir_tree": ir_tree, "layout_tree": layout_tree, "dart_code": dart_code, "validation": validation}

        # Visual diff
        final_diff = step_visual_diff(task_dir, class_name, device)
        score = final_diff.get("match_score", 0)

        if score >= 80:
            logger.info("✅ Visual score %d ≥ 80 — PASS (iteration %d)", score, iteration + 1)
            return {"ir_tree": ir_tree, "layout_tree": layout_tree, "dart_code": dart_code, "validation": validation, "visual_diff": final_diff}

        logger.info("🔄 Score %d < 80, applying fixes and retrying...", score)
        ir_tree = step_apply_fixes(ir_tree, final_diff)

    logger.warning("⚠️  Max iterations (%d) reached, final score: %d", max_iterations, final_diff.get("match_score", 0))
    dart_code = step_ir_to_flutter(ir_tree, class_name)
    return {"ir_tree": ir_tree, "layout_tree": layout_tree, "dart_code": dart_code, "validation": step_validate(dart_code, class_name), "visual_diff": final_diff}


# ---------------------------------------------------------------------------
# Step 4.5: Deploy to Simulator
# ---------------------------------------------------------------------------


def step_deploy(class_name: str, device: str = "iPhone 17") -> bool:
    """
    构建并部署到 iOS 模拟器。
    使用 flutter build + xcrun simctl install 避免交互式 flutter run。
    """
    workspace = os.path.join(_FLUTTER_SANDBOX_DIR, "workspace")

    # 确保 main.dart 引用了正确的类
    main_path = os.path.join(workspace, "lib", "main.dart")
    main_content = f"""import 'package:flutter/material.dart';
import 'generated_ui.dart';

void main() => runApp(const _App());

class _App extends StatelessWidget {{
  const _App();

  @override
  Widget build(BuildContext context) {{
    return const MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(backgroundColor: Colors.black, body: Center(child: {class_name}())),
    );
  }}
}}
"""
    with open(main_path, "w") as f:
        f.write(main_content)

    logger.info("Building Flutter app for simulator...")
    import subprocess
    result = subprocess.run(
        ["flutter", "build", "ios", "--simulator", "--debug"],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        logger.error("Build failed: %s", result.stderr[-500:])
        return False

    # 找到 .app 路径
    build_dir = os.path.join(workspace, "build", "ios")
    app_path = None
    for root, dirs, files in os.walk(build_dir):
        for d in dirs:
            if d.endswith(".app"):
                app_path = os.path.join(root, d)
                break
    if not app_path:
        logger.error("未找到 .app 产物")
        return False

    logger.info("Installing on %s: %s", device, os.path.basename(app_path))
    result = subprocess.run(
        ["xcrun", "simctl", "install", device, app_path],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        logger.warning("Install warning: %s", result.stderr[:200])

    # 启动 app — 从 Info.plist 读取 bundle ID
    info_plist = os.path.join(app_path, "Info.plist")
    r = subprocess.run(
        ["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleIdentifier", info_plist],
        capture_output=True, text=True,
    )
    bundle_id = r.stdout.strip() if r.returncode == 0 else "com.chaix.calcsandbox"
    logger.info("Bundle ID: %s", bundle_id)

    result = subprocess.run(
        ["xcrun", "simctl", "launch", device, bundle_id],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        logger.warning("Launch warning: %s", result.stderr[:200])

    import time
    time.sleep(3)  # 等 app 渲染
    logger.info("Deployed to %s", device)
    return True


# ---------------------------------------------------------------------------
# Step 5: Visual Diff
# ---------------------------------------------------------------------------


def step_visual_diff(task_dir: str, class_name: str, device: str = "iPhone 17") -> dict:
    """截取模拟器画面，与骨架图做结构对比。"""
    # 用 importlib 避免 core 包名冲突
    _load_module(
        "core_screenshot",
        os.path.join(_VISUAL_DIFF_DIR, "core", "screenshot.py"),
    )
    _load_module(
        "core_diff_engine",
        os.path.join(_VISUAL_DIFF_DIR, "core", "diff_engine.py"),
    )
    import core_screenshot
    import core_diff_engine

    skeleton_path = os.path.join(task_dir, "skeleton.png")
    if not os.path.exists(skeleton_path):
        logger.warning("骨架图不存在: %s", skeleton_path)
        return {"match_score": 0, "summary": "skeleton not found"}

    screenshot = core_screenshot.capture_simulator_screenshot(device)
    ir_tree = step_crawl_to_ir(task_dir, "ios")

    result = core_diff_engine.compare_renders(
        skeleton_path=skeleton_path,
        flutter_screenshot_path=screenshot,
        ir_tree=ir_tree,
    )
    logger.info("Step 5: visual diff → score=%d, issues=%d", result.get("match_score", 0), len(result.get("issues", [])))
    return result


def step_apply_fixes(ir_tree: dict, diff: dict) -> dict:
    """根据 visual diff 结果修正 IR。"""
    import copy
    fixed = copy.deepcopy(ir_tree)
    for fix in diff.get("layout_fixes", []):
        if isinstance(fix, str):
            continue  # LLM 可能返回字符串建议
        action = fix.get("action", "")
        if action == "add":
            parent_role = fix.get("parent_role", "")
            element = fix.get("element", {})
            if parent_role and element:
                _find_and_add(fixed, parent_role, element)
        elif action in ("resize", "reposition"):
            target_bounds = fix.get("target_bounds", {})
            target_type = fix.get("target_element", "")
            if target_type and target_bounds:
                _find_and_update(fixed, target_type, target_bounds)
    logger.info("Applied %d layout fixes from visual diff", len(diff.get("layout_fixes", [])))
    return fixed


def _find_and_add(node: dict, role: str, element: dict) -> bool:
    if node.get("semantic_role") == role:
        node.setdefault("children", []).append(element)
        return True
    for child in node.get("children", []):
        if _find_and_add(child, role, element):
            return True
    return False


def _find_and_update(node: dict, target_type: str, new_bounds: dict) -> bool:
    if node.get("type") == target_type:
        node["bounds"] = {"x": new_bounds.get("x", 0), "y": new_bounds.get("y", 0), "width": new_bounds.get("w", 0), "height": new_bounds.get("h", 0)}
        return True
    for child in node.get("children", []):
        if _find_and_update(child, target_type, new_bounds):
            return True
    return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python pipeline.py <task_dir> [class_name] [platform]")
        print("Example: python pipeline.py /tmp/mcp_reverse/page_000_T123456")
        sys.exit(1)
    task_dir = sys.argv[1]
    class_name = sys.argv[2] if len(sys.argv) > 2 else "GeneratedWidget"
    platform = sys.argv[3] if len(sys.argv) > 3 else "ios"
    result = run_pipeline(task_dir, class_name, platform)
    print("\n" + "=" * 60)
    print("PIPELINE COMPLETE")
    print("=" * 60)
    a = result["validation"]["analyze"]
    t = result["validation"]["test"]
    print(f"  dart analyze: {'✅' if a['success'] else '❌'} ({len(a['errors'])} errors)")
    if t.get('passed') is not None:
        print(f"  flutter test: {'✅' if t['passed'] else '❌'} (overflow={t.get('render_overflow', False)})")
    else:
        print(f"  flutter test: ⏭ skipped (analyze failed)")
    print(f"  Dart: {len(result['dart_code'])} chars, {result['dart_code'].count(chr(10))} lines")
