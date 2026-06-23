# Flutter Sandbox MCP

Docker 隔离的 Flutter 代码生成与验证沙箱。接收 IR 树，生成完整 Flutter App，静态分析 + Widget 测试。

## Tools（4 个）

| Tool | 功能 |
|------|------|
| `analyze_and_format_dart` | `dart format` + `dart analyze` 快速静态检查 |
| `run_semantic_widget_test` | 无头渲染 Widget，捕获 RenderFlex overflow |
| `ir_to_flutter` | IR 树 → 单个 Flutter Widget Dart 文件 |
| `ir_to_app` | 导航图 + IR 树 → 完整多页面 Flutter App |

### `analyze_and_format_dart`

```
输入: dart_code (Flutter widget 代码)
输出: { formatted: "...", analysis_errors: [...], passed: bool }
```

先格式化再静态分析，作为快速失败检查。

### `run_semantic_widget_test`

```
输入: widget_name, dart_code
输出: { rendered: bool, overflow_errors: [...], screenshot_path: "..." }
```

在 Docker 容器中以 iPhone 13 尺寸 (390x844) 无头渲染，捕获布局溢出。

### `ir_to_flutter`

IR 节点 → Flutter Widget 映射：
- `Row` → `Row(children: [...])`
- `Column` → `Column(children: [...])`
- `Stack` → `Stack(children: [...])`
- `Text` → `Text("label")`
- `Button` → `ElevatedButton(onPressed: (){}, child: Text(...))`

### `ir_to_app`

生成完整 Flutter App 结构：
```
lib/
├── main.dart          # MaterialApp + 路由表
└── page_{hash}.dart   # 各页面 Widget
```

## 依赖

```bash
pip install -r requirements.txt
# mcp[cli]>=1.0.0, docker>=7.0.0, Pillow>=10.0.0
```

**前置条件**：Docker Desktop 运行中，Flutter 镜像可用。

## 容器管理

MCP 启动时自动检查/创建 Docker 容器（`lifespan` hook），退出时自动清理。宿主机无需安装 Flutter SDK，全部在容器内完成。

## 流水线位置

```
crawler → layout-engine → flutter-sandbox → visual-diff
                            ↑ 当前 MCP
```
