"""
Router Generator — 从 navigation_graph.json + IR 树自动生成 Flutter 多页面路由 App。

输入: task_dir (含 navigation_graph.json + 各页面 ir_tree.json)
输出: workspace/lib/ 下的 main.dart + 独立页面 Widget 文件
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from core.ir_to_flutter import generate_complete_file

logger = logging.getLogger(__name__)


def generate_app(
    task_dir: str,
    app_name: str = "GeneratedApp",
    screen_width: int = 390,
    screen_height: int = 844,
) -> dict[str, Any]:
    """
    从导航图 + IR 树生成完整 Flutter App。

    Returns:
        {
            "main_dart": str,
            "main_dart_path": str,
            "page_files": [str],
            "route_table": {hash: route_name},
            "edge_count": int,
        }
    """
    base = Path(task_dir)
    nav_path = base / "navigation_graph.json"
    if not nav_path.exists():
        raise FileNotFoundError(f"导航图不存在: {nav_path}")

    nav = json.loads(nav_path.read_text(encoding="utf-8"))
    entry_hash = nav.get("entry_page", "")
    edges: list[dict] = nav.get("edges", [])

    # ── Step 1: 收集所有唯一页面 hash ──
    all_hashes: set[str] = set()
    if entry_hash:
        all_hashes.add(entry_hash)
    for edge in edges:
        all_hashes.add(edge["from"])
        all_hashes.add(edge["to"])

    # ── Step 2: 匹配 hash → page_dir ──
    import hashlib

    def _compute_simple_hash(cleaned_tree: dict) -> str:
        """精确复制 fingerprint.compute_structure_hash 逻辑 (stdlib only)。"""
        def _signature(node: dict) -> str:
            parts = [node.get("class", "?")]
            children = node.get("children", [])
            if not children:
                return parts[0]
            collapsed = []
            i = 0
            while i < len(children):
                cls = children[i].get("class", "?")
                j = i + 1
                while j < len(children) and children[j].get("class", "?") == cls:
                    j += 1
                if j - i >= 3:
                    collapsed.append("<List_Item_Collection>")
                else:
                    for k in range(i, j):
                        collapsed.append(_signature(children[k]))
                i = j
            parts.append("[" + ",".join(collapsed) + "]")
            return "".join(parts)
        return hashlib.md5(_signature(cleaned_tree).encode("utf-8")).hexdigest()

    hash_to_dir: dict[str, Path] = {}
    for page_dir in sorted(base.iterdir()):
        if not page_dir.is_dir() or not page_dir.name.startswith("page_"):
            continue
        cleaned_path = page_dir / "cleaned_tree.json"
        if not cleaned_path.exists():
            continue
        try:
            cleaned = json.loads(cleaned_path.read_text(encoding="utf-8"))
            h = _compute_simple_hash(cleaned)
            if h in all_hashes:
                hash_to_dir[h] = page_dir
        except Exception:
            continue

    logger.info("匹配到 %d/%d 个页面", len(hash_to_dir), len(all_hashes))
    if not hash_to_dir:
        raise ValueError(f"未在 {task_dir} 中找到匹配导航图的页面目录")

    # ── Step 3: 排序页面 (entry first, then by appearance in edges) ──
    ordered_hashes: list[str] = []
    if entry_hash and entry_hash in hash_to_dir:
        ordered_hashes.append(entry_hash)
    for h in all_hashes:
        if h not in ordered_hashes and h in hash_to_dir:
            ordered_hashes.append(h)

    # ── Step 4: 生成页面 Widget ──
    workspace_lib = Path(__file__).resolve().parent.parent / "workspace" / "lib"
    workspace_lib.mkdir(parents=True, exist_ok=True)

    route_table: dict[str, str] = {}
    page_files: list[str] = []
    imports: list[str] = []

    for i, h in enumerate(ordered_hashes):
        page_dir = hash_to_dir[h]
        ir_path = page_dir / "ir_tree.json"
        if not ir_path.exists():
            logger.warning("跳过 %s: 无 ir_tree.json (需先运行 extract_cross_platform_templates)", page_dir.name)
            continue
        ir_tree = json.loads(ir_path.read_text(encoding="utf-8"))

        class_name = f"Page{_hash_suffix(h)}Widget"
        route_name = "/" if h == entry_hash else f"/page_{_hash_suffix(h)}"

        dart_code = generate_complete_file(ir_tree, class_name=class_name,
                                           screen_width=screen_width, screen_height=screen_height)
        file_name = f"page_{_hash_suffix(h)}.dart"
        file_path = workspace_lib / file_name
        file_path.write_text(dart_code, encoding="utf-8")

        route_table[h] = route_name
        page_files.append(str(file_path))
        imports.append(f"import '{file_name}';")
        logger.info("  %s → %s (%d lines)", route_name, file_name, dart_code.count("\n"))

    # ── Step 5: 生成 main.dart ──
    route_entries = []
    for h in ordered_hashes:
        class_name = f"Page{_hash_suffix(h)}Widget"
        route_path = route_table[h]
        route_entries.append(f"      '{route_path}': (_) => const {class_name}(),")

    main_dart = f"""// Auto-generated by router_generator — {app_name}
import 'package:flutter/material.dart';
{chr(10).join(imports)}

void main() => runApp(const {app_name}());

class {app_name} extends StatelessWidget {{
  const {app_name}({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: '{app_name}',
      initialRoute: '/',
      routes: {{
{chr(10).join(route_entries)}
      }},
    );
  }}
}}
"""

    main_path = workspace_lib / "main.dart"
    main_path.write_text(main_dart, encoding="utf-8")
    logger.info("main.dart → %s (%d lines)", main_path, main_dart.count("\n"))

    return {
        "main_dart": main_dart,
        "main_dart_path": str(main_path),
        "page_files": page_files,
        "route_table": route_table,
        "edge_count": len(edges),
    }


def _hash_suffix(hash_val: str) -> str:
    """取 hash 前 8 位作为类名后缀（合法 Dart 标识符）。"""
    suffix = hash_val[:8]
    # 确保以字母开头（Dart 标识符要求）
    if suffix[0].isdigit():
        suffix = "h" + suffix
    return suffix
