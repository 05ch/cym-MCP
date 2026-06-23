# App UI Crawler MCP

基于 Appium 的真机 UI 自动遍历 MCP 服务。自动导航 App 页面，采集**去敏化的骨架截图**和 UI 层级 JSON，输出跨平台中间表示 (IR)。

## 设计理念

**零隐私泄漏** — 截图转为骨架图（仅保留布局轮廓），UI JSON 剥离文本内容，只保留结构和指纹。

## Tools（2 个）

| Tool | 功能 |
|------|------|
| `attach_and_explore` | 连接真机 → 启动 App → BFS 自动遍历 → 返回所有唯一页面 |
| `extract_cross_platform_templates` | 批量处理去敏 JSON → 生成 `ir_tree.json` |

### `attach_and_explore`

```
输入: platform ("ios"|"android"), app_id, udid
输出: 所有唯一页面的骨架截图 + 去敏 UI JSON + 导航图
```

核心机制：
- **结构指纹哈希** — 防止无限循环遍历
- **BFS 探索** — 广度优先，优先发现有文本的按钮
- **骨架截图** — Pillow 边缘检测，仅保留布局轮廓

### `extract_cross_platform_templates`

```
输入: task_dir (包含去敏 JSON 的任务目录)
输出: 每个页面生成 ir_tree.json（跨平台 IR）
```

## 依赖

```bash
pip install -r requirements.txt
# mcp>=1.0.0, Appium-Python-Client>=4.0.0, Pillow>=10.0.0, lxml>=5.0.0, pydantic>=2.0.0
```

**iOS**: Appium Server + XCUITest Driver  
**Android**: Appium Server + UiAutomator2 Driver

## 使用示例

```python
attach_and_explore(platform="ios", app_id="com.apple.Music", udid="00008101-...")
# → 返回遍历结果：{ pages: [...], nav_graph: {...}, task_dir: "..." }

extract_cross_platform_templates(task_dir="output/com.apple.Music")
# → 每个页面生成 ir_tree.json
```

## 输出结构

```
output/{app_id}/
├── pages/
│   ├── page_001/
│   │   ├── skeleton.png       # 骨架截图
│   │   ├── ui_tree.json       # 去敏 UI 层级
│   │   └── ir_tree.json       # 跨平台 IR
│   └── ...
└── nav_graph.json             # 页面导航图
```
