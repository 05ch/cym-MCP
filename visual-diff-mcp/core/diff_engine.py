"""
视觉对比引擎

双模式:
1. API 模式: 有 ANTHROPIC_VISION_KEY 时直接发图片给 Claude Vision
2. 结构模式 (默认): Pillow 提取几何特征 → 文本 LLM 分析 (无需视觉 API)
"""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
from typing import Any

from PIL import Image

logger = logging.getLogger("visual-diff.diff_engine")


def _encode_image(path: str) -> str:
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("utf-8")
    ext = os.path.splitext(path)[1].lower().replace(".", "")
    return f"data:image/{'jpeg' if ext=='jpg' else ext};base64,{data}"


def _parse_llm_response(text: str) -> dict:
    text = text.strip()
    if "```json" in text:
        s = text.index("```json") + 7
        e = text.index("```", s)
        text = text[s:e].strip()
    elif "```" in text:
        s = text.index("```") + 3
        e = text.index("```", s)
        text = text[s:e].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"match_score": 0, "summary": "parse error", "issues": [{"element":"unknown","problem":text[:500],"severity":"high"}], "layout_fixes": [], "style_fixes": []}


# ==========================================================================
# API 模式
# ==========================================================================

def _call_vision_api(prompt: str, image_paths: list[str]) -> dict | None:
    vision_key = os.environ.get("ANTHROPIC_VISION_KEY")
    if not vision_key:
        return None
    base_url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    import urllib.request, urllib.error
    content = []
    for p in image_paths:
        b64 = _encode_image(p)
        content.append({"type":"image","source":{"type":"base64","media_type":"image/png","data":b64.split(",",1)[1]}})
    content.append({"type":"text","text":prompt})
    body = json.dumps({"model":"claude-sonnet-4-6","max_tokens":4096,"messages":[{"role":"user","content":content}]}).encode()
    req = urllib.request.Request(f"{base_url}/v1/messages", data=body, headers={"x-api-key":vision_key,"anthropic-version":"2023-06-01","content-type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            text = json.loads(r.read())["content"][0]["text"]
        return _parse_llm_response(text)
    except Exception as e:
        logger.warning("Vision API failed: %s", e)
        return None


# ==========================================================================
# 结构对比模式
# ==========================================================================

_PROMPT = """你是一个 UI 还原质量审核员。以下是骨架图 vs Flutter 截图的自动结构对比报告。

{report}

请评估覆盖质量，输出 JSON:
{{"match_score": 0-100, "summary": "...", "issues": [{{"element":"...","problem":"...","severity":"high|medium|low","suggestion":"..."}}], "layout_fixes": [], "style_fixes": []}}

评分标准: 覆盖率>90→90+, 70-90→70-90, <70→<70。尺寸偏移>20%或完全缺失→high severity。"""


def _structural_compare(image_paths: list[str], _visual_prompt: str) -> dict:
    if len(image_paths) < 2:
        return {"match_score": 0, "summary": "Need 2 images", "issues": [], "layout_fixes": [], "style_fixes": []}

    skel = Image.open(image_paths[0]).convert("RGB")
    shot = Image.open(image_paths[1]).convert("RGB")
    if skel.size != shot.size:
        shot = shot.resize(skel.size, Image.LANCZOS)
    sw, sh = skel.size

    # 提取骨架区域
    regions = _extract_regions(skel, sw, sh)
    # 计算覆盖率
    report = _coverage(regions, shot, sw, sh)
    # 调用文本 LLM
    lp = _PROMPT.format(report=json.dumps(report, indent=2, ensure_ascii=False))
    llm_result = _call_text_llm(lp)

    if llm_result:
        return llm_result

    score = min(100, int(report["coverage_pct"]))
    return {
        "match_score": score,
        "summary": f"覆盖率 {report['coverage_pct']:.1f}% ({report['matched_regions']}/{report['total_regions']})",
        "issues": [{"element": r["label"], "problem": r["issue"], "severity": "high" if r["overlap_pct"]<50 else "medium", "suggestion":"检查位置/尺寸"} for r in report["regions"] if r["overlap_pct"]<70],
        "layout_fixes": [],
        "style_fixes": [],
    }


def _extract_regions(skel: Image.Image, sw: int, sh: int) -> list[dict]:
    pixels = skel.load()
    visited = [[False]*sh for _ in range(sw)]
    regions = []
    for x in range(0, sw, 5):
        for y in range(0, sh, 5):
            if visited[x][y]:
                continue
            r, g, b = pixels[x, y]
            if 170 < r < 245 and 170 < g < 245 and 170 < b < 245:
                x1, y1, x2, y2 = x, y, x, y
                queue = [(x, y)]
                visited[x][y] = True
                while queue:
                    cx, cy = queue.pop(0)
                    x1, y1 = min(x1, cx), min(y1, cy)
                    x2, y2 = max(x2, cx), max(y2, cy)
                    for dx, dy in [(1,0),(-1,0),(0,1),(0,-1)]:
                        nx, ny = cx+dx, cy+dy
                        if 0 <= nx < sw and 0 <= ny < sh and not visited[nx][ny]:
                            r2, g2, b2 = pixels[nx, ny]
                            if 170 < r2 < 245 and 170 < g2 < 245 and 170 < b2 < 245:
                                visited[nx][ny] = True
                                queue.append((nx, ny))
                if (x2-x1) >= 10 and (y2-y1) >= 10:
                    regions.append({"x":x1,"y":y1,"w":x2-x1,"h":y2-y1,"label":f"region_{len(regions)}"})
    # 去嵌套
    regions.sort(key=lambda r: r["w"]*r["h"], reverse=True)
    filtered = []
    for r in regions:
        if not any(f["x"]<=r["x"] and f["y"]<=r["y"] and f["x"]+f["w"]>=r["x"]+r["w"] and f["y"]+f["h"]>=r["y"]+r["h"] and r["w"]*r["h"]<f["w"]*f["h"]*0.9 for f in filtered):
            filtered.append(r)
    return filtered[:30]


def _coverage(regions: list[dict], shot: Image.Image, sw: int, sh: int) -> dict:
    pixels = shot.load()
    matched = 0
    results = []
    for r in regions:
        x1, y1 = max(0, r["x"]), max(0, r["y"])
        x2, y2 = min(sw, r["x"]+r["w"]), min(sh, r["y"]+r["h"])
        if x2 <= x1 or y2 <= y1:
            continue
        t = f = 0
        for sx in range(x1, x2, 3):
            for sy in range(y1, y2, 3):
                t += 1
                if max(pixels[sx, sy]) > 30:
                    f += 1
        cov = f/t*100 if t else 0
        issue = "匹配" if cov > 60 else ("缺失" if cov < 20 else "部分")
        if cov > 60:
            matched += 1
        results.append({"label":r["label"],"bounds":{"x":r["x"],"y":r["y"],"w":r["w"],"h":r["h"]},"overlap_pct":round(cov,1),"issue":issue})
    total = len(results)
    return {"total_regions":total,"matched_regions":matched,"missing_regions":total-matched,"coverage_pct":round(matched/total*100,1) if total else 0,"regions":results}


def _call_text_llm(prompt: str) -> dict | None:
    try:
        r = subprocess.run(["claude","-p",prompt,"--output-format","text"], capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and r.stdout.strip():
            return _parse_llm_response(r.stdout.strip())
    except Exception as e:
        logger.warning("Text LLM failed: %s", e)
    return None


# ==========================================================================
# 公开 API
# ==========================================================================

_COMPARISON_PROMPT = """你是一个 iOS UI 还原质量审核员。对比两张图：

**图1: 真机骨架图** — 灰色矩形 = 真实 UI 元素位置/大小
**图2: Flutter 生成截图** — 待评估

当前 IR 树 (含 semantic_role, icon_hint):
```json
{ir_json}
```

逐项对比并输出 JSON:
{{"match_score":0-100,"summary":"...","issues":[{{"element":"...","problem":"...","severity":"high|medium|low","suggestion":"..."}}],"layout_fixes":[{{"action":"add|remove|resize|reposition","target_element":"...","current_bounds":{{}},"target_bounds":{{}},"reason":"..."}}],"style_fixes":[{{"element":"...","current":"...","target":"...","reason":"..."}}]}}

评估维度: 元素完整性、位置准确度、层级关系、视觉风格。忽略≤3px差异。"""


def compare_renders(skeleton_path: str, flutter_screenshot_path: str, ir_tree: dict, model: str | None = None) -> dict:
    ir_summary = _summarize_ir(ir_tree)
    prompt = _COMPARISON_PROMPT.format(ir_json=json.dumps(ir_summary, ensure_ascii=False, indent=2))
    logger.info("🧠 视觉对比: skeleton=%s, screenshot=%s", skeleton_path, flutter_screenshot_path)

    # API 模式优先
    result = _call_vision_api(prompt, [skeleton_path, flutter_screenshot_path])
    if result and "error" not in result:
        logger.info("✅ Vision API: score=%d", result.get("match_score", 0))
        return result

    # 结构模式回退
    result = _structural_compare([skeleton_path, flutter_screenshot_path], prompt)
    logger.info("✅ 结构对比: score=%d", result.get("match_score", 0))
    return result


def _summarize_ir(ir_tree: dict) -> dict:
    def _s(node):
        s = {"type": node.get("type","?"), "bounds": node.get("bounds",{})}
        if "semantic_role" in node: s["role"] = node["semantic_role"]
        if "icon_hint" in node: s["icon"] = node["icon_hint"]
        children = node.get("children",[])
        if children: s["children"] = [_s(c) for c in children]
        return s
    return _s(ir_tree)
