# cym-MCP

个人 MCP (Model Context Protocol) 服务合集，面向 AI 驱动的移动端 UI 自动化。

## MCP 列表

| MCP | 描述 | 框架 | 平台 |
|-----|------|------|------|
| [app-screenshot-collector](./app-screenshot-collector/) | 真机截图采集，指纹去重，弹窗处理 | `mcp` SDK | Android / iOS |
| [app-ui-crawler-mcp](./app-ui-crawler-mcp/) | Appium UI 自动遍历，跨平台模板提取 | `FastMCP` | Android / iOS |
| [layout-engine-mcp](./layout-engine-mcp/) | 坐标数组 → Flexbox 嵌套布局树 → Figma JSON | `FastMCP` | — |
| [visual-diff-mcp](./visual-diff-mcp/) | 骨架截图 vs Flutter 渲染，视觉差异对比 | `FastMCP` | iOS |
| [flutter-sandbox-mcp](./flutter-sandbox-mcp/) | Docker Flutter 沙箱，IR → 代码生成 + 静态分析 | `FastMCP` | — |

## 流水线

```
app-ui-crawler-mcp          layout-engine-mcp       flutter-sandbox-mcp      visual-diff-mcp
─────────────────          ─────────────────       ───────────────────      ───────────────
采集 UI 层级 + 骨架截图  →  推断 Flexbox 布局  →  生成 Flutter 代码    →   视觉差异对比
(attach_and_explore)        (infer_flexbox_layout)  (ir_to_flutter)          (visual_compare)
```

## 使用

每个 MCP 独立运行，详见各自 README。通用启动方式：

```bash
cd <mcp-directory>
pip install -r requirements.txt
python server.py
```

在 Claude Code 中配置 `~/.claude/mcp.json` 添加对应 MCP 即可。
