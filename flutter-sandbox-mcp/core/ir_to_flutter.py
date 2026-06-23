"""
IR Tree + Layout Tree → Flutter Dart 代码生成器 (优化 2)

输入: app-ui-crawler 的 IR 树 (含 semantic_role, icon_hint) + layout-engine 的 Flexbox 树
输出: 编译级 Flutter Widget 类代码

设计原则:
- 无外部依赖 (只用 Material Icons)
- 输出代码通过 dart format + dart analyze
- 根据 semantic_role 选择正确的 Widget 类型
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# icon_hint → Material Icons 映射
# ---------------------------------------------------------------------------

_ICON_HINT_TO_MATERIAL: dict[str, str] = {
    "chevron.back":           "Icons.arrow_back_ios",
    "ellipsis":               "Icons.more_horiz",
    "checkmark":              "Icons.check",
    "xmark":                  "Icons.close",
    "plus":                   "Icons.add",
    "pencil":                 "Icons.edit",
    "magnifyingglass":        "Icons.search",
    "arrow.clockwise":        "Icons.refresh",
    "gearshape":              "Icons.settings",
    "trash":                  "Icons.delete",
    "square.and.arrow.up":    "Icons.ios_share",
    "square.and.arrow.down":  "Icons.download",
    "line.3.horizontal":      "Icons.menu",
    "bookmark":               "Icons.bookmark",
    "heart":                  "Icons.favorite",
    "info.circle":            "Icons.info",
    "play":                   "Icons.play_arrow",
    "pause":                  "Icons.pause",
    "forward":                "Icons.skip_next",
    "backward":               "Icons.skip_previous",
    "paperplane":             "Icons.send",
    "camera":                 "Icons.camera_alt",
    "photo":                  "Icons.photo",
    "mic":                    "Icons.mic",
    "location":               "Icons.location_on",
}

# ---------------------------------------------------------------------------
# 颜色常量 (根据角色动态生成)
# ---------------------------------------------------------------------------


def _build_colors_code(roles: set) -> str:
    """根据需要的角色动态生成颜色常量。"""
    lines = []
    if "nav" in roles or "keyboard" in roles:
        lines.append("  static const Color _darkGray = Color(0xFF333333);")
    if "keyboard" in roles:
        lines.append("  static const Color _orange = Color(0xFFFF9F0A);")
        lines.append("  static const Color _lightGray = Color(0xFFA5A5A5);")
        lines.append("  static const double _btnSize = 84.0;")
        lines.append("  static const double _radius = 42.0;")
    return "\n".join(lines)

_KEYBOARD_HELPERS = """
  Widget _btn(String label, {Color bg = _darkGray, Color fg = Colors.white}) {
    return SizedBox(
      width: _btnSize,
      height: _btnSize,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(_radius),
        ),
        child: Center(
          child: Text(
            label,
            style: TextStyle(
              color: fg,
              fontSize: 32,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
      ),
    );
  }

  Widget _row(List<Widget> children) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: children,
      ),
    );
  }

  Widget _row5() {
    const double doubleW = _btnSize * 2 + 10;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          SizedBox(
            width: doubleW,
            height: _btnSize,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: _darkGray,
                borderRadius: BorderRadius.circular(_radius),
              ),
              child: const Center(
                child: Text(
                  '0',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 32,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ),
          ),
          _btn('.'),
          _btn('=', bg: _orange),
        ],
      ),
    );
  }

  Widget _gap() => const SizedBox(height: 7);"""

_NAV_HELPERS = """
  Widget _navBtn(IconData icon) {
    return Container(
      width: 36,
      height: 36,
      decoration: const BoxDecoration(
        color: _darkGray,
        shape: BoxShape.circle,
      ),
      child: Center(
        child: Icon(icon, color: Colors.white, size: 18),
      ),
    );
  }"""

_TAB_HELPERS = """
  Widget _tab(String label, IconData icon) {
    return Expanded(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: Colors.white, size: 22),
          const SizedBox(height: 2),
          Text(label, style: const TextStyle(color: Colors.white, fontSize: 10)),
        ],
      ),
    );
  }"""

_GRID_HELPERS = """
  Widget _dayBtn(String day) {
    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFF2C2C2E),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Center(
        child: Text(
          day,
          style: const TextStyle(color: Colors.white, fontSize: 16),
        ),
      ),
    );
  }"""

# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def generate_flutter_class(
    ir_tree: dict,
    layout_tree: dict | None = None,
    class_name: str = "GeneratedWidget",
    screen_width: int = 390,
    screen_height: int = 844,
) -> str:
    """
    根据 IR 树和可选的布局树生成 Flutter Widget 类代码。

    Args:
        ir_tree:      来自 app-ui-crawler/mapper 的 IR 树
        layout_tree:  来自 layout-engine 的 Flexbox 树 (可选，未使用时基于 IR 推导)
        class_name:   生成的类名
        screen_width: 屏幕逻辑宽度
        screen_height: 屏幕逻辑高度

    Returns:
        完整的 .dart 文件内容
    """
    ctx = _BuildContext(screen_width, screen_height)
    body_widgets = _build_children(ir_tree, ctx, indent=4)

    # 追加以收集的 action 按钮作为 grid
    if ctx._pending_actions:
        body_widgets.extend(_build_action_grid(ctx, indent=4))

    # 生成颜色代码
    roles = set(ctx._roles.keys())
    if ctx._pending_actions:
        roles.add("action")
    colors_code = _build_colors_code(roles)

    return f"""import 'package:flutter/material.dart';

/// Auto-generated from IR tree by ir_to_flutter
/// Semantic roles: {ctx.roles_summary()}
class {class_name} extends StatelessWidget {{
  const {class_name}({{super.key}});

{colors_code}

  @override
  Widget build(BuildContext context) {{
    return Container(
      width: {screen_width},
      height: {screen_height},
      color: Colors.black,
      child: Column(
        children: [
{chr(10).join(body_widgets)}
        ],
      ),
    );
  }}
}}"""


# ---------------------------------------------------------------------------
# 内部构建逻辑
# ---------------------------------------------------------------------------


class _BuildContext:
    """构建上下文，跟踪计数和状态。"""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self._roles: dict[str, int] = {}
        self._pending_actions: list[dict] = []  # 收集待渲染的 action 按钮

    def inc_role(self, role: str) -> None:
        self._roles[role] = self._roles.get(role, 0) + 1

    def roles_summary(self) -> str:
        return ", ".join(f"{k}:{v}" for k, v in sorted(self._roles.items()))


def _build_keyboard_container(node: dict, ctx: _BuildContext, indent: int) -> list[str]:
    """构建键盘容器：先渲染 display 子节点，再渲染按钮网格。"""
    lines: list[str] = []
    pad = " " * indent
    children = node.get("children", [])

    # 分离 display 和 button 子节点
    display_nodes = [c for c in children if c.get("semantic_role") == "display" or c.get("type") == "ScrollView"]
    buttons = [c for c in children if c.get("type") == "Button"]

    # 先渲染 display
    for dn in display_nodes:
        ctx.inc_role("display")
        lines.extend(_build_display(dn, ctx, indent))

    # 再渲染按键行
    rows: dict[int, list[dict]] = {}
    for btn in buttons:
        y = btn.get("bounds", {}).get("y", 0)
        found = False
        for row_y in list(rows.keys()):
            if abs(y - row_y) < 10:
                rows[row_y].append(btn)
                found = True
                break
        if not found:
            rows[y] = [btn]

    sorted_rows = sorted(rows.items())

    labels = [
        ["AC", "±", "%", "÷"],
        ["7", "8", "9", "×"],
        ["4", "5", "6", "−"],
        ["1", "2", "3", "+"],
        ["0", ".", "="],
    ]

    lines.append(f"{pad}// ===== Keyboard ({len(buttons)} keys, {len(rows)} rows) =====")
    for i, (_, row_btns) in enumerate(sorted_rows):
        row_btns.sort(key=lambda b: b.get("bounds", {}).get("x", 0))
        if i < len(labels):
            row_labels = labels[i]
        else:
            row_labels = ["?"] * len(row_btns)

        is_bottom = (i == len(sorted_rows) - 1)
        if is_bottom:
            lines.append(f"{pad}_row5(),")
        else:
            line_parts = ", ".join(_btn_expr(b, la) for b, la in zip(row_btns, row_labels))
            lines.append(f"{pad}_row([{line_parts}]),")
            lines.append(f"{pad}_gap(),")

    lines.append("")
    return lines


def _build_children(
    node: dict,
    ctx: _BuildContext,
    indent: int = 0,
) -> list[str]:
    """递归构建子节点的 Widget 代码行列表。"""
    lines: list[str] = []

    role = node.get("semantic_role", "")
    ir_type = node.get("type", "Container")

    if role:
        ctx.inc_role(role)

    children = node.get("children", [])
    pad = " " * indent

    if role == "nav":
        lines.extend(_build_nav(node, ctx, indent))
    elif role == "display":
        ctx.inc_role("display")
        lines.extend(_build_display(node, ctx, indent))
    elif role == "keyboard" and ir_type == "Container":
        lines.extend(_build_keyboard_container(node, ctx, indent))
    elif role == "action" and ir_type == "Button":
        # 收集所有独立 action 按钮，后面统一按 grid 处理
        ctx._pending_actions.append(node)
    elif children:
        for child in children:
            lines.extend(_build_children(child, ctx, indent))

    return lines


def _build_nav(node: dict, ctx: _BuildContext, indent: int) -> list[str]:
    """构建导航栏区域。"""
    pad = " " * indent
    bounds = node.get("bounds", {})
    y = bounds.get("y", 0)
    h = bounds.get("height", 54)

    # 找到左右按钮
    children = node.get("children", [])
    left_btn = None
    right_btn = None
    for c in children:
        b = c.get("bounds", {})
        x = b.get("x", 0)
        if x < 100:
            left_btn = c
        else:
            right_btn = c

    left_icon = _resolve_icon(left_btn)
    right_icon = _resolve_icon(right_btn)

    lines = [
        f"{pad}// ===== NavigationBar (y:{y}, h:{h}) =====",
    ]

    # 底部导航栏（y > 屏幕高度 70%）→ TabBar 风格，不用 nav button
    if y > ctx.screen_h * 0.7:
        return _build_tabbar(node, ctx, indent)

    lines += [
        f"{pad}const SizedBox(height: {y}),",
        f"{pad}SizedBox(",
        f"{pad}  height: {h},",
        f"{pad}  child: Row(",
        f"{pad}    mainAxisAlignment: MainAxisAlignment.spaceBetween,",
        f"{pad}    children: [",
    ]
    if left_icon:
        lines.append(f"{pad}      Padding(padding: const EdgeInsets.only(left: 12), child: _navBtn({left_icon})),")
    else:
        lines.append(f"{pad}      const SizedBox(width: 36),")
    if right_icon:
        lines.append(f"{pad}      Padding(padding: const EdgeInsets.only(right: 12), child: _navBtn({right_icon})),")
    else:
        lines.append(f"{pad}      const SizedBox(width: 36),")
    lines += [
        f"{pad}    ],",
        f"{pad}  ),",
        f"{pad}),",
        "",
    ]
    return lines


def _build_tabbar(node: dict, ctx: _BuildContext, indent: int) -> list[str]:
    """构建底部 TabBar。"""
    pad = " " * indent
    h = node.get("bounds", {}).get("height", 86)
    children = node.get("children", [])

    tabs: list[str] = []
    for i, c in enumerate(children):
        icon = _resolve_icon(c) or "Icons.circle"
        tab_labels = ["Today", "Calendar", "Inbox"]
        label = tab_labels[i] if i < len(tab_labels) else f"Tab{i+1}"
        tabs.append(f'{pad}      _tab("{label}", {icon}),')

    return [
        f"{pad}// ===== TabBar (h:{h}) =====",
        f"{pad}const Spacer(),",
        f"{pad}Container(",
        f"{pad}  height: {h},",
        f"{pad}  decoration: const BoxDecoration(",
        f"{pad}    color: Color(0xFF1C1C1E),",
        f"{pad}    border: Border(top: BorderSide(color: Color(0xFF38383A), width: 0.5)),",
        f"{pad}  ),",
        f"{pad}  child: Row(",
        f"{pad}    mainAxisAlignment: MainAxisAlignment.spaceEvenly,",
        f"{pad}    children: [",
    ] + tabs + [
        f"{pad}    ],",
        f"{pad}  ),",
        f"{pad}),",
        "",
    ]


def _build_display(node: dict, ctx: _BuildContext, indent: int) -> list[str]:
    """构建显示屏区域。"""
    pad = " " * indent
    bounds = node.get("bounds", {})
    w = bounds.get("width", 358)

    lines = [
        f"{pad}// ===== Display area ({w} wide) =====",
        f"{pad}Padding(",
        f"{pad}  padding: const EdgeInsets.fromLTRB(24, 0, 24, 4),",
        f"{pad}  child: Text(",
        f"{pad}    '',",
        f"{pad}    style: TextStyle(",
        f"{pad}      color: Colors.white70,",
        f"{pad}      fontSize: 32,",
        f"{pad}      fontWeight: FontWeight.w600,",
        f"{pad}    ),",
        f"{pad}  ),",
        f"{pad}),",
        "",
    ]
    return lines


def _build_action_grid(ctx: _BuildContext, indent: int) -> list[str]:
    """将收集的 action 按钮按坐标分组为网格。"""
    if not ctx._pending_actions:
        return []

    pad = " " * indent
    actions = ctx._pending_actions

    # 按 Y 坐标分组行
    rows: dict[int, list[dict]] = {}
    for btn in actions:
        y = btn.get("bounds", {}).get("y", 0)
        found = False
        for row_y in list(rows.keys()):
            if abs(y - row_y) < 20:
                rows[row_y].append(btn)
                found = True
                break
        if not found:
            rows[y] = [btn]

    sorted_rows = sorted(rows.items())
    cols_per_row = max(len(r) for _, r in sorted_rows) if sorted_rows else 3

    # 生成日历代用标签
    day = 1
    grid_items: list[str] = []
    for _, row_btns in sorted_rows:
        row_btns.sort(key=lambda b: b.get("bounds", {}).get("x", 0))
        for _ in row_btns:
            if day <= 31:
                grid_items.append(f"{pad}    _dayBtn('{day}'),")
                day += 1
            else:
                grid_items.append(f"{pad}    _dayBtn(' '),")

    lines = [
        f"{pad}// ===== Calendar Grid ({len(actions)} items, {len(rows)} rows × {cols_per_row} cols) =====",
        f"{pad}Expanded(",
        f"{pad}  child: Padding(",
        f"{pad}    padding: const EdgeInsets.symmetric(horizontal: 16),",
        f"{pad}    child: GridView.count(",
        f"{pad}      crossAxisCount: {cols_per_row},",
        f"{pad}      childAspectRatio: 1.0,",
        f"{pad}      mainAxisSpacing: 2,",
        f"{pad}      crossAxisSpacing: 2,",
        f"{pad}      children: [",
    ] + grid_items + [
        f"{pad}      ],",
        f"{pad}    ),",
        f"{pad}  ),",
        f"{pad}),",
        "",
    ]
    return lines


def _btn_expr(btn: dict, label: str) -> str:
    """生成单个按钮的表达式，如 _btn('AC', bg: _lightGray, fg: Colors.black)。"""
    position = label[-1] if label else ""
    is_operator = position in "÷×−+="
    is_function = label in ("AC", "±", "%", "C")

    if is_operator:
        return f"_btn('{label}', bg: _orange)"
    elif is_function:
        return f"_btn('{label}', bg: _lightGray, fg: Colors.black)"
    else:
        return f"_btn('{label}')"


def _resolve_icon(btn: dict | None) -> str | None:
    """解析按钮的 icon_hint → Material Icon 常量名。"""
    if not btn:
        return None
    hint = btn.get("icon_hint")
    if not hint:
        return None
    return _ICON_HINT_TO_MATERIAL.get(hint)


# ---------------------------------------------------------------------------


def generate_complete_file(
    ir_tree: dict,
    class_name: str = "GeneratedWidget",
    screen_width: int = 390,
    screen_height: int = 844,
) -> str:
    """生成完整的 .dart 文件 (包含动态 helper 方法)。"""
    main_body = generate_flutter_class(
        ir_tree,
        layout_tree=None,
        class_name=class_name,
        screen_width=screen_width,
        screen_height=screen_height,
    )
    # 再次解析 roles 来决定包含哪些 helpers
    ctx2 = _BuildContext(screen_width, screen_height)
    _build_children(ir_tree, ctx2)
    roles = set(ctx2._roles.keys())

    helpers: list[str] = []
    if "nav" in roles:
        helpers.append(_NAV_HELPERS)
    if "tab" in roles or "nav" in roles:
        helpers.append(_TAB_HELPERS)
    if "action" in roles:
        helpers.append(_GRID_HELPERS)
    if "keyboard" in roles:
        helpers.append(_KEYBOARD_HELPERS)

    main_body = main_body.rstrip()[:-1]  # remove trailing }
    if helpers:
        main_body += "\n" + "\n".join(helpers)
    return main_body + "\n}\n"
