# App Screenshot Collector

真机截图采集 MCP 服务，支持 **Android** 和 **iOS** 双平台。提供页面指纹去重、UI 稳定检测、可点击元素发现、弹窗自动关闭等能力。

## 架构

```
server.py (MCP 入口)
├── models/session.py          — 会话状态（指纹去重、操作跟踪）
├── capture/
│   ├── stability_checker.py   — UI 稳定检测（连续 hash 一致）
│   └── screenshot_manager.py  — 截图保存 {output_dir}/{app_id}/
├── explorer/
│   ├── fingerprint.py         — 跨平台页面指纹 (md5 + sha256)
│   ├── explorer.py            — 可点击元素发现（双平台关键词）
│   └── popup_handler.py       — 弹窗检测关闭（中英双语关键词）
└── utils/
    ├── device.py              — DeviceWrapper ABC + Android (uiautomator2)
    └── ios_device.py          — iOS (Appium XCUITest)
```

## Tools（6 个）

| Tool | 功能 |
|------|------|
| `start_session` | 连接设备、启动 App、初始化会话 |
| `capture_page` | 等待稳定 → 指纹去重 → 截图保存 |
| `get_clickable_elements` | 获取当前页面未访问的可点击元素 |
| `perform_action` | 执行点击 / 返回 / 滑动 |
| `handle_popup` | 检测并关闭弹窗 |
| `get_session_status` | 获取会话状态 |

## 依赖

```bash
pip install mcp uiautomator2 Appium-Python-Client Pillow lxml
```

**Android**: ADB + uiautomator2  
**iOS**: Appium Server (`npm install -g appium && appium driver install xcuitest`) + Xcode 签名配置

## iOS 环境变量

```bash
export APPIUM_XCODE_ORG_ID="YOUR_TEAM_ID"
export APPIUM_XCODE_SIGNING_ID="iPhone Developer"
export APPIUM_WDA_BUNDLE_ID="com.your.WDARunner"
```

## 使用示例

```python
# MCP Tool 调用
start_session(platform="ios", app_id="com.apple.Music", output_dir="./screenshots")
capture_page()                    # → { captured: true, template_id: "tpl_001" }
get_clickable_elements()          # → { elements: [...], total: 5 }
perform_action(action="click", element={...})
handle_popup()                    # → { handled: true, details: "close: '取消'" }
```

## 截图输出

```
{output_dir}/
└── {app_id}/
    ├── tpl_001.png
    ├── tpl_002.png
    └── ...
```

## 已验证设备

- iPhone (iOS 26.3.1) via Appium XCUITest
- Android 真机 via uiautomator2
