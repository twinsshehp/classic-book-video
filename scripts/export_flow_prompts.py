#!/usr/bin/env python3
"""按任意 storyboard.json 动态导出 Google Flow 智能体一次性全量派单提示词。

特点：
- 不写死任何镜头总数 N，自动读取 storyboard.json 实际分镜数量；
- 开头自动生成「先帮我创建一个新的合集，命名为『...』」及统一画风/模型/锁脸规则；
- 结尾按每批 24 张的平台上限动态拼装分批衔接尾句（N<=24 一次性生成；24<N<=48 先 1-24 再 25-N；N>48 依次每 24 张接力）。

用法：
  python3 scripts/export_flow_prompts.py --storyboard <storyboard.json> [--out <flow_prompts.md>] [--batch-size 24]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

STYLE_MASTER_PROMPTS: dict[str, str] = {
    "gongbi_classic": (
        "中国清代宫廷仕女图与工笔重彩连环画风格，温润做旧米黄色宣纸纹理，极细墨线勾勒，"
        "低饱和矿物质复古色调（朱红、藕紫、黛青、姜黄、月白），前景上方点缀盛开的海棠或桃花枝叶，"
        "前景下方虚化衬托工笔粉牡丹花丛，柔和自然暖光，9:16 竖屏满幅无边框，"
        "画面纯净绝对不要出现任何中英文文字、书法题字、字幕、印章或现代物品。"
    ),
    "ink_epic": (
        "中国宋明古籍绢本设色与青绿山水工笔重彩史诗连环画风格，温润做旧米黄色古绢宣纸底色，"
        "精细铁线描人物与汉魏古建筑云山，低饱和矿物质复古色调（石青、赭石、暗金、玄墨、朱砂、月白），"
        "前景适当点缀苍松枝叶或淡墨云雾营造景深，9:16 竖屏满幅无边框，"
        "画面纯净绝对不要出现任何中英文文字、书法题字、字幕、印章或现代物品。"
    ),
    "classical_oil": (
        "19世纪欧洲古典学院派叙事油画与精装书彩绘插画质感，温润复古亚麻画布笔触，"
        "伦勃朗式戏剧光影与克制低饱和暖金、深勃艮第、墨绿与普鲁士蓝配色，严谨时代服饰与建筑考据，"
        "9:16 竖屏满幅无边框，画面纯净绝对不要出现任何文字、字幕、印章或现代物品。"
    ),
}

EMPTY_ROLES = {"imagery", "metaphor", "empty_metaphor", "establishing", "outro_cta"}


def build_closing_instruction(collection_name: str, total: int, batch_size: int = 24) -> str:
    if total <= batch_size:
        return (
            f"请先帮我创建好「{collection_name}」这个新合集，"
            f"然后依次生成这 {total} 张（第 01 张到第 {total:02d} 张）放进合集里。"
        )
    ranges = []
    start = 1
    while start <= total:
        end = min(total, start + batch_size - 1)
        ranges.append((start, end))
        start = end + 1

    first_s, first_e = ranges[0]
    parts = [
        f"请先帮我创建好「{collection_name}」这个新合集，"
        f"然后先生成前 {first_e} 张（第 {first_s:02d} 张到第 {first_e:02d} 张）放进合集里"
    ]
    for idx, (s, e) in enumerate(ranges[1:], start=2):
        if idx == 2:
            parts.append(f"生成完成以后接下来的第 {s:02d} 张到第 {e:02d} 张再接着生成")
        else:
            parts.append(f"完成后继续生成第 {s:02d} 张到第 {e:02d} 张")
    return "，".join(parts) + "。"


def render_flow_prompt(
    sb: dict[str, Any],
    collection_name: str | None = None,
    model: str = "Nano Banana 3",
    aspect_ratio: str = "9:16",
    batch_size: int = 24,
) -> str:
    scenes = sb.get("scenes") or []
    total = len(scenes)
    if total == 0:
        raise ValueError("storyboard.json 中 scenes 为空")

    chars = sb.get("characters") or []
    char_map = {str(c.get("id")): c for c in chars if c.get("id")}
    preset = str(sb.get("style_preset") or "gongbi_classic")
    style_text = sb.get("style_master_prompt") or STYLE_MASTER_PROMPTS.get(preset, STYLE_MASTER_PROMPTS["gongbi_classic"])

    col = (collection_name or sb.get("collection_name") or sb.get("episode_title") or sb.get("book") or "名著分镜合集").strip()
    col = col.replace("《", "").replace("》", "")

    # Identify each character's first non-empty anchor shot dynamically
    char_first: dict[str, int] = {}
    for idx, sc in enumerate(scenes, start=1):
        sid = int(sc.get("id", idx))
        cid = str(sc.get("character_id") or "").strip()
        role = str(sc.get("shot_role") or "").strip()
        if cid and cid not in char_first and role not in EMPTY_ROLES:
            char_first[cid] = sid

    anchor_summary = "、".join(
        f"{sid:02d} {char_map[cid]['name']}"
        for cid, sid in char_first.items()
        if cid in char_map
    )

    shot_lines: list[str] = []
    for idx, sc in enumerate(scenes, start=1):
        sid = int(sc.get("id", idx))
        cid = str(sc.get("character_id") or "").strip()
        role = str(sc.get("shot_role") or "").strip()
        custom_tag = str(sc.get("flow_ref_tag") or "").strip()
        body = str(sc.get("flow_prompt") or sc.get("image_prompt") or "").strip()

        if custom_tag:
            tag = custom_tag
        elif cid and cid in char_map and role not in EMPTY_ROLES:
            c = char_map[cid]
            if char_first.get(cid) == sid:
                tag = f"【{c['name']}定妆首图｜{c.get('appearance', '')}，穿{c.get('costume', '')}】"
            else:
                tag = f"【参考{c['name']}首图保持同脸同服饰】"
        elif role == "group_recap" and anchor_summary:
            tag = f"【参考人物首图：{anchor_summary}】"
        else:
            tag = ""
        shot_lines.append(f"{sid:02d}. {tag}{body}")

    consistency_line = (
        f"- 跨镜一致性要求：同一人物的后续镜头务必参考该人物的定妆首图（{anchor_summary}），"
        "保持脸型五官、发冠胡须和服装配色完全一致。"
        if anchor_summary
        else "- 跨镜一致性要求：全集保持同一画师笔触、一致古画底色与色调。"
    )

    closing = build_closing_instruction(col, total, batch_size=batch_size)
    return (
        f"先帮我创建一个新的合集，命名为「{col}」，后面生成的所有 {total} 张图片都放进这个合集里。\n\n"
        "统一生图参数与画风要求：\n"
        f"- 模型：{model}，图片模式，{aspect_ratio} 竖屏，每条生成 1 张（x1）。\n"
        f"- 全局统一画风：{style_text}\n"
        f"{consistency_line}\n\n"
        f"完整 {total} 张分镜提示词如下（第 01 张到第 {total:02d} 张）：\n\n"
        + "\n".join(shot_lines)
        + "\n\n"
        + closing
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="动态导出 Google Flow 智能体全量派单提示词")
    ap.add_argument("--storyboard", required=True, help="storyboard.json 路径")
    ap.add_argument("--out", default="", help="输出 Markdown 路径（默认同目录 flow_prompts_<N>.md）")
    ap.add_argument("--collection", default="", help="自定义 Flow 合集名称")
    ap.add_argument("--model", default="Nano Banana 3")
    ap.add_argument("--aspect-ratio", default="9:16")
    ap.add_argument("--batch-size", type=int, default=24)
    args = ap.parse_args()

    sb_path = Path(args.storyboard).expanduser().resolve()
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    total = len(sb.get("scenes") or [])
    prompt_text = render_flow_prompt(
        sb,
        collection_name=args.collection or None,
        model=args.model,
        aspect_ratio=args.aspect_ratio,
        batch_size=args.batch_size,
    )
    out_path = Path(args.out).expanduser().resolve() if args.out else (sb_path.parent / f"flow_prompts_{total}.md")
    title = sb.get("episode_title") or sb.get("book") or "名著分镜"
    out_path.write_text(
        f"# {title} Google Flow 智能体一次性全量派单提示词（共 {total} 张）\n\n```text\n{prompt_text}\n```\n",
        encoding="utf-8",
    )
    print(f"OK: {out_path} ({total} shots, batch_size={args.batch_size})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
