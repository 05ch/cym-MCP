# Visual Diff MCP

**骨架截图 vs Flutter 渲染** 视觉差异对比 MCP。流水线最终验证环节：采集原始 UI → 推断布局 → 生成 Flutter → 对比截图。

## Tools（2 个）

| Tool | 功能 |
|------|------|
| `capture_screenshot` | 截取 iOS 模拟器当前屏幕 |
| `visual_compare` | 骨架截图 vs Flutter 截图 → LLM 视觉对比 + 差异报告 |

### `capture_screenshot`

```
输入: filepath
输出: { path: "...", width: 390, height: 844 }
```

### `visual_compare`

```
输入:
  - skeleton_path: 骨架截图路径
  - flutter_path: Flutter 渲染截图路径
  - ir_tree: 页面 IR 树（用于语义化差异报告）

输出:
  {
    match_score: 85,          // 0-100 匹配度
    layout_fixes: [...],      // 布局修正建议
    style_fixes: [...],       // 样式修正建议
    issues: [...]             // 具体问题列表
  }
```

## 依赖

```bash
pip install -r requirements.txt
# mcp>=1.0.0, pydantic>=2.0.0, Pillow>=10.0.0
```

## 使用示例

```python
capture_screenshot(filepath="/tmp/original.png")
# → { path: "/tmp/original.png", ... }

visual_compare(
    skeleton_path="output/skeleton.png",
    flutter_path="workspace/screenshot.png",
    ir_tree={...}
)
# → { match_score: 85, layout_fixes: [...], issues: [...] }
```

## 流水线位置

```
crawler → layout-engine → flutter-sandbox → visual-diff
                                              ↑ 当前 MCP
```
