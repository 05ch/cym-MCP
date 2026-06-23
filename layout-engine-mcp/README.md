# Layout Engine MCP

将 UI 爬虫采集的**扁平坐标数组**转换为**嵌套 Flexbox 布局树**，并导出 Figma 兼容 JSON。

## Tools（2 个）

| Tool | 功能 |
|------|------|
| `infer_flexbox_layout` | 扁平元素列表 → 嵌套 IR 树（Row/Column/Stack） |
| `export_figma_json` | IR 树 → Figma Auto Layout JSON |

### `infer_flexbox_layout`

```
输入: [{id, type, bounds: {x, y, width, height}}, ...]
输出: { type: "Column", children: [{ type: "Row", children: [...] }] }
```

推断算法：
1. **投影重叠分析** — X/Y 轴投影重叠 → 同行/同列分组
2. **递归分割** — 每组内递归应用同算法
3. **容器类型判定** — 水平排列 → Row，垂直排列 → Column，重叠 → Stack

### `export_figma_json`

```
输入: IR 树
输出: Figma 兼容 JSON（Auto Layout HORIZONTAL/VERTICAL）
```

类型映射：`Text → TEXT`, `Button → FRAME`, `Image → RECTANGLE`, `TextField → FRAME`

## 依赖

```bash
pip install -r requirements.txt
# mcp>=1.0.0, pydantic>=2.0.0
```

纯几何计算，无外部渲染依赖。

## 使用示例

```python
infer_flexbox_layout(elements=[
    {"id": "1", "type": "Text", "bounds": {"x": 0, "y": 0, "width": 100, "height": 20}},
    {"id": "2", "type": "Button", "bounds": {"x": 0, "y": 30, "width": 100, "height": 40}},
])
# → { type: "Column", children: [{ type: "Text", ... }, { type: "Button", ... }] }

export_figma_json(ir_tree={...})
# → { "type": "FRAME", "layoutMode": "VERTICAL", "children": [...] }
```
