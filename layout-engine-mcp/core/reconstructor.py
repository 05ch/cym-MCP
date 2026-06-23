"""
布局折叠引擎 —— 将扁平坐标数组推演为嵌套 Flexbox 树。

算法分为两阶段:
  Phase 1: 包含法则构建父子关系多叉树 (O(N²))
  Phase 2: 投影重叠法则将兄弟节点分组为 Row / Column / Stack (O(N²))
"""

from __future__ import annotations

from typing import Any

from .geometry import get_x_overlap, get_y_overlap, is_contained, OVERLAP_THRESHOLD

# 父子关系最小面积比：子节点面积 < 父节点面积 × 此阈值时，视为悬浮覆盖层而非父子
MIN_CONTAINMENT_RATIO = 0.05


def _compute_bounds(node: dict[str, Any]) -> dict[str, Any]:
    """
    计算节点（或其子树）的包围盒。

    对于叶子节点直接返回 bounds；对于 Row/Column/Stack 包装节点，
    根据所有子孙节点的 bounds 计算最小包围盒。
    """
    if node.get("bounds") and node["bounds"].get("w", 0) > 0:
        return node["bounds"]

    # 递归收集所有叶子 bounds
    children = node.get("children", [])
    if not children:
        return {"x": 0, "y": 0, "w": 0, "h": 0}

    all_bounds = []
    _collect_leaf_bounds(node, all_bounds)

    if not all_bounds:
        return {"x": 0, "y": 0, "w": 0, "h": 0}

    x1 = min(b["x"] for b in all_bounds)
    y1 = min(b["y"] for b in all_bounds)
    x2 = max(b["x"] + b["w"] for b in all_bounds)
    y2 = max(b["y"] + b["h"] for b in all_bounds)
    return {"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1}


def _collect_leaf_bounds(node: dict[str, Any], acc: list) -> None:
    """递归收集所有叶子节点的 bounds。"""
    if node.get("bounds") and node["bounds"].get("w", 0) > 0:
        acc.append(node["bounds"])
    for child in node.get("children", []):
        _collect_leaf_bounds(child, acc)


def _node_from_element(el: dict[str, Any]) -> dict[str, Any]:
    """将原始元素 dict 转为 IR 节点 dict（保留 bounds 和 children）。"""
    node: dict[str, Any] = {
        "type": el.get("type", "Container"),
        "id": el.get("id", ""),
        "bounds": el.get("bounds", {}),
    }
    if "children" in el:
        node["children"] = [_node_from_element(c) for c in el["children"]]
    return node


class LayoutReconstructor:
    """
    启发式布局重建器。

    输入: 扁平节点列表 [{id, type, bounds: {x, y, w, h}}, ...]
    输出: 嵌套 IR 树 {"type": "Column", "children": [ ... ]}

    时间复杂度 O(N²)，对于 UI 节点数 (< 500) 完全可接受。
    """

    # ------------------------------------------------------------------
    # 公共入口
    # ------------------------------------------------------------------

    def build_tree(self, flat_elements: list[dict[str, Any]]) -> dict[str, Any]:
        """
        主流程: 扁平数组 → 嵌套 IR 树。
        """
        if not flat_elements:
            return {"type": "Column", "children": []}

        # Phase 1: 构建父子关系树 → 返回根节点列表
        roots = self._build_parent_tree(flat_elements)

        # Phase 2: 递归进行 Flexbox 分组
        grouped_roots = [self._recurse_group(r) for r in roots]

        # 顶层节点可能是多个根 → 再跑一次分组
        if len(grouped_roots) == 1:
            return grouped_roots[0]

        # 顶层节点 → 再用 _group_siblings 做贪心聚类
        top_level = self._group_siblings(grouped_roots)
        if len(top_level) == 1:
            return top_level[0]
        return {"type": "Stack", "children": top_level}

    # ------------------------------------------------------------------
    # Phase 1: 包含法则构建父子树
    # ------------------------------------------------------------------

    def _build_parent_tree(self, elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        按面积降序，为每个节点寻找最小包含父节点。
        未被包含的节点成为根。

        Returns:
            根节点列表（每个根已转为 IR dict）。
        """
        # 计算面积
        for el in elements:
            b = el["bounds"]
            el["_area"] = b["w"] * b["h"]

        sorted_els = sorted(elements, key=lambda e: e["_area"], reverse=True)

        for i, el in enumerate(sorted_els):
            best_parent = None
            best_area = float("inf")

            for j in range(i):
                candidate = sorted_els[j]
                if is_contained(el["bounds"], candidate["bounds"]):
                    # 面积比检查：防止 FAB 等悬浮小元素被误判为子节点
                    ratio = el["_area"] / candidate["_area"] if candidate["_area"] > 0 else 0
                    if ratio < MIN_CONTAINMENT_RATIO:
                        continue
                    if candidate["_area"] < best_area:
                        best_area = candidate["_area"]
                        best_parent = candidate

            if best_parent is not None:
                best_parent.setdefault("children", []).append(el)

        # 清理临时字段
        for el in elements:
            el.pop("_area", None)

        # 收集根节点
        children_set = set()
        for el in elements:
            for c in el.get("children", []):
                children_set.add(id(c))

        roots = [el for el in elements if id(el) not in children_set]

        return [_node_from_element(r) for r in roots]

    # ------------------------------------------------------------------
    # Phase 2: Flexbox 分组（递归）
    # ------------------------------------------------------------------

    def _recurse_group(self, node: dict[str, Any]) -> dict[str, Any]:
        """
        递归处理：先对子节点分组，再递归到每个子组内部。
        """
        children = node.get("children", [])
        if not children:
            return node

        # 先递归处理每个子节点的内部结构
        processed = [self._recurse_group(c) for c in children]

        if len(processed) < 2:
            node["children"] = processed
            return node

        # 将子节点分组
        node["children"] = self._group_siblings(processed)
        return node

    def _group_siblings(
        self, siblings: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """
        将兄弟节点列表分组为 Row / Column / Stack 容器。

        策略（按优先级）:
        1. 全部成 Row → Row 包裹
        2. 全部成 Column → Column 包裹
        3. 贪心聚类（混合布局）→ 多个子组用顶层容器包裹
        """
        if len(siblings) < 2:
            return siblings

        # --- 全部在同一 Row ---
        if self._all_in_same_row(siblings):
            return [{"type": "Row", "children": siblings}]

        # --- 全部在同一 Column ---
        if self._all_in_same_column(siblings):
            return [{"type": "Column", "children": siblings}]

        # --- 贪心聚类 ---
        return self._greedy_cluster(siblings)

    # ------------------------------------------------------------------
    # 判定辅助方法
    # ------------------------------------------------------------------

    def _get_bounds(self, node: dict[str, Any]) -> dict[str, Any]:
        """安全获取节点的包围盒（叶子直接用，容器则计算）。"""
        return _compute_bounds(node)

    def _all_in_same_row(self, siblings: list[dict[str, Any]]) -> bool:
        """
        所有兄弟节点是否在同一 Row。

        条件: 两两之间 Y 轴投影重叠 > 50% 且 X 轴投影重叠 ≤ 50%。
        X 必须不显著重叠（否则就是 Stack 而非 Row）。
        """
        for i in range(len(siblings)):
            bi = self._get_bounds(siblings[i])
            for j in range(i + 1, len(siblings)):
                bj = self._get_bounds(siblings[j])
                y_ok = get_y_overlap(bi, bj) >= OVERLAP_THRESHOLD
                x_overlap = get_x_overlap(bi, bj)
                if not y_ok or x_overlap >= OVERLAP_THRESHOLD:
                    return False
        return True

    def _all_in_same_column(self, siblings: list[dict[str, Any]]) -> bool:
        """
        所有兄弟节点是否在同一 Column。

        条件: 两两之间 X 轴投影重叠 > 50% 且 Y 轴投影重叠 ≤ 50%。
        Y 必须不显著重叠（否则就是 Stack 而非 Column）。
        """
        for i in range(len(siblings)):
            bi = self._get_bounds(siblings[i])
            for j in range(i + 1, len(siblings)):
                bj = self._get_bounds(siblings[j])
                x_ok = get_x_overlap(bi, bj) >= OVERLAP_THRESHOLD
                y_overlap = get_y_overlap(bi, bj)
                if not x_ok or y_overlap >= OVERLAP_THRESHOLD:
                    return False
        return True

    # ------------------------------------------------------------------
    # 贪心聚类
    # ------------------------------------------------------------------

    def _greedy_cluster(
        self, siblings: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """
        贪心聚类: 先按 Y 重叠聚成 Row 组，残余节点按 X 重叠聚成 Column 组，
        最终残差各成 Stack，所有组用 Column/Row/Stack 包裹。
        """
        n = len(siblings)
        used = [False] * n
        row_groups: list[list[int]] = []

        # 第一轮: 按 Y 重叠聚类 Row（同时要求 X 不显著重叠）
        for i in range(n):
            if used[i]:
                continue
            group = [i]
            used[i] = True
            for j in range(i + 1, n):
                if used[j]:
                    continue
                bi = self._get_bounds(siblings[group[0]])
                bj = self._get_bounds(siblings[j])
                # Row: Y 重叠高 且 X 不重叠（否则就是 Stack）
                if (get_y_overlap(bi, bj) >= OVERLAP_THRESHOLD
                        and get_x_overlap(bi, bj) < OVERLAP_THRESHOLD):
                    if all(
                        get_y_overlap(self._get_bounds(siblings[g]), bj) >= OVERLAP_THRESHOLD
                        and get_x_overlap(self._get_bounds(siblings[g]), bj) < OVERLAP_THRESHOLD
                        for g in group
                    ):
                        group.append(j)
                        used[j] = True
            row_groups.append(group)

        # 构造 Row 组
        final_groups: list[dict[str, Any]] = []
        for indices in row_groups:
            group_children = [siblings[i] for i in indices]
            if len(group_children) >= 2:
                final_groups.append({"type": "Row", "children": group_children})
            else:
                final_groups.append(group_children[0])

        if len(final_groups) == 1:
            return final_groups

        # 多个组 → 找到合适的顶层容器
        if self._all_in_same_column(final_groups):
            return [{"type": "Column", "children": final_groups}]
        if self._all_in_same_row(final_groups):
            return [{"type": "Row", "children": final_groups}]
        return [{"type": "Stack", "children": final_groups}]


# ======================================================================
# 自测用例
# ======================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("LayoutReconstructor 自测")
    print("=" * 60)

    engine = LayoutReconstructor()

    # ------- Test 1: 两个并排 Button -------
    print("\n[Test 1] 两个并排 Button → 期望 Row")
    test1 = [
        {"id": "btn1", "type": "Button", "bounds": {"x": 20, "y": 100, "w": 150, "h": 50}},
        {"id": "btn2", "type": "Button", "bounds": {"x": 190, "y": 100, "w": 150, "h": 50}},
    ]
    r1 = engine.build_tree(test1)
    status = "✅" if r1["type"] == "Row" else "❌"
    print(f"  结果: {r1['type']} {status}")

    # ------- Test 2: 上下排列 Text -------
    print("\n[Test 2] 上下排列 Text → 期望 Column")
    test2 = [
        {"id": "t1", "type": "Text", "bounds": {"x": 20, "y": 50, "w": 300, "h": 40}},
        {"id": "t2", "type": "Text", "bounds": {"x": 20, "y": 100, "w": 300, "h": 30}},
    ]
    r2 = engine.build_tree(test2)
    status = "✅" if r2["type"] == "Column" else "❌"
    print(f"  结果: {r2['type']} {status}")

    # ------- Test 3: 外层 Container 包裹 Row -------
    print("\n[Test 3] Container 嵌套 → Container > Row > Button×2")
    test3 = [
        {"id": "ctn", "type": "Container", "bounds": {"x": 10, "y": 10, "w": 340, "h": 80}},
        {"id": "bl", "type": "Button", "bounds": {"x": 20, "y": 20, "w": 150, "h": 60}},
        {"id": "br", "type": "Button", "bounds": {"x": 190, "y": 20, "w": 150, "h": 60}},
    ]
    r3 = engine.build_tree(test3)
    inner = r3["children"][0] if r3.get("children") else {}
    itype = inner.get("type", "?")
    has_row_inside = any(
        c.get("type") == "Row" for c in r3.get("children", [])
    )
    print(f"  根: {r3['type']}, 子节点数: {len(r3.get('children', []))}")
    if r3["type"] == "Container" and has_row_inside:
        print("  ✅ PASS (Container → Row)")
    else:
        print(f"  ⚠️ 期望 Container→Row, 实际结构需检查")

    # ------- Test 4: 悬浮 FAB → Stack -------
    print("\n[Test 4] 悬浮 FAB → 期望 Stack")
    test4 = [
        {"id": "bg", "type": "Image", "bounds": {"x": 0, "y": 0, "w": 360, "h": 640}},
        {"id": "fab", "type": "Button", "bounds": {"x": 280, "y": 540, "w": 60, "h": 60}},
    ]
    r4 = engine.build_tree(test4)
    status = "✅" if r4["type"] == "Stack" else "❌"
    print(f"  结果: {r4['type']} {status}")

    # ------- Test 5: 混合布局 -------
    print("\n[Test 5] 混合布局 (Row + Text)")
    test5 = [
        {"id": "h1", "type": "Button", "bounds": {"x": 10, "y": 10, "w": 80, "h": 40}},
        {"id": "h2", "type": "Button", "bounds": {"x": 100, "y": 10, "w": 80, "h": 40}},
        {"id": "body", "type": "Text", "bounds": {"x": 10, "y": 60, "w": 340, "h": 200}},
    ]
    r5 = engine.build_tree(test5)
    print(f"  根: {r5['type']}")
    for c in r5.get("children", []):
        print(f"    └ {c.get('type')} (子节点: {len(c.get('children', []))})")
    print("  ✅ 无崩溃，结构已生成")

    print("\n" + "=" * 60)
    print("自测完成！")
    print("=" * 60)
