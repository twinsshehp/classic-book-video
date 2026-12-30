#!/usr/bin/env python3
"""名著工笔评书短视频（classic-book-video）口播与分镜自动化硬机检器。

用法：
  python3 scripts/lint_script.py /path/to/storyboard.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BANNED_SYMBOLS = [
    (":", "半角冒号（项目红线：口播与字幕严禁冒号）"),
    ("：", "全角冒号（项目红线：口播与字幕严禁冒号）"),
    ("——", "全角破折号（严禁破折号）"),
    ("--", "半角双连字符破折号（口播严禁破折号）"),
    (";", "半角分号（口播严禁分号）"),
    ("；", "全角分号（口播严禁分号，请改逗号或句号）"),
]

AI_SLOP_PHRASES = [
    "底层逻辑", "降维打击", "叙事闭环", "情绪价值", "核心本质",
    "总而言之", "综上所述", "值得注意的是", "不可否认的是",
    "说白了", "问题来了", "说出来你可能不信", "一锤定音",
    "炸了锅", "震撼全网", "公开炮轰", "赋能", "赛道",
    "剥洋葱", "一层层剥", "再剥", "第一层", "第二层", "第三层",
    "第1层", "第2层", "第3层",
]

PLATFORM_BANNED_PHRASES = [
    "扣个一", "扣个1", "扣1", "扣一", "点个红心", "点红心",
    "双击屏幕", "点个关注", "一键三连", "小红书", "B站", "哔哩哔哩",
    "快手", "微博", "知乎", "YouTube", "油管",
]

VALID_MOTIONS = {"zoom_in", "zoom_out", "zoom_reveal", "pan_left", "pan_right", "tilt_up", "tilt_down", "static"}
VALID_PRESETS = {"gongbi_classic", "ink_epic", "classical_oil"}


def cn_char_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff0-9A-Za-z]", text or ""))


def lint_storyboard(sb: dict) -> tuple[list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []

    book = str(sb.get("book") or "").strip()
    title = str(sb.get("episode_title") or "").strip()
    preset = str(sb.get("style_preset") or "gongbi_classic").strip()
    scenes = sb.get("scenes") or []
    characters = sb.get("characters") or []

    if not book:
        errors.append("[MISSING_BOOK] 缺少 book（书名）字段")
    if not title:
        errors.append("[MISSING_TITLE] 缺少 episode_title（单集标题）字段")
    if preset not in VALID_PRESETS:
        errors.append(f"[INVALID_PRESET] style_preset={preset!r} 非法，允许值：{sorted(VALID_PRESETS)}")
    if not scenes:
        errors.append("[NO_SCENES] scenes 为空")
        return errors, warnings, {}

    # Check title banned symbols / special punctuation / <= 20 chars / platforms
    if len(title) > 20:
        errors.append(f"[TITLE_TOO_LONG] episode_title 长度 {len(title)} 字超过通用标题上限 20 字：{title}")
    if re.search(r"[《》<>「」『』“”\"'‘’（）()【】\[\]：:；;，,。、·•—\-–_!?！？|｜/\\#]", title):
        errors.append(f"[TITLE_SPECIAL_SYMBOL] episode_title 严禁含书名号、括号、标点等特殊符号：{title}")
    for bp in PLATFORM_BANNED_PHRASES:
        if bp in title:
            errors.append(f"[TITLE_COMPLIANCE] episode_title 含违规/跨平台词 {bp!r}")

    char_ids = {str(c.get("id") or "").strip() for c in characters if str(c.get("id") or "").strip()}
    for c in characters:
        cid = c.get("id") or c.get("name") or "?"
        if not c.get("appearance") or not c.get("costume"):
            errors.append(f"[CHAR_LOCK_INCOMPLETE] 角色 {cid!r} 缺少 appearance 或 costume 跨镜视觉锁定锚点")

    total_chars = 0
    total_dur = 0.0
    imagery_shots = 0

    for idx, sc in enumerate(scenes, start=1):
        sid = sc.get("id", idx)
        narr = str(sc.get("narration") or "").strip()
        dur = float(sc.get("duration") or 0.0)
        motion = str(sc.get("motion") or "zoom_in").strip()
        role = str(sc.get("shot_role") or "").strip()
        cid = str(sc.get("character_id") or "").strip()
        prompt = str(sc.get("image_prompt") or "").strip()

        if not narr:
            errors.append(f"[EMPTY_NARRATION] Scene #{sid} 口播为空")
        if dur <= 0:
            errors.append(f"[INVALID_DURATION] Scene #{sid} duration={dur} 必须 > 0")
        elif dur < 2.2:
            warnings.append(f"[SHORT_SHOT] Scene #{sid} 时长 {dur:.1f}s 偏短（推荐 4–9s）")
        elif dur > 12.5:
            warnings.append(f"[LONG_SHOT] Scene #{sid} 时长 {dur:.1f}s 偏长（推荐 4–9s，建议拆镜）")

        if motion not in VALID_MOTIONS:
            errors.append(f"[INVALID_MOTION] Scene #{sid} motion={motion!r} 非法")
        if cid and cid not in char_ids:
            errors.append(f"[UNKNOWN_CHAR_ID] Scene #{sid} 引用未建卡角色 character_id={cid!r}")
        if not prompt and not sc.get("image_path"):
            errors.append(f"[MISSING_VISUAL] Scene #{sid} 同时缺少 image_prompt 与 image_path")
        if role in ("imagery", "metaphor", "empty_metaphor"):
            imagery_shots += 1

        for sym, reason in BANNED_SYMBOLS:
            if sym in narr:
                errors.append(f"[BANNED_SYMBOL] Scene #{sid} 含 {sym!r}：{reason} | 原句：{narr[:40]}")
        for slop in AI_SLOP_PHRASES:
            if slop in narr:
                errors.append(f"[AI_SLOP] Scene #{sid} 含禁用 AI 腔词 {slop!r} | 原句：{narr[:40]}")
        for bp in PLATFORM_BANNED_PHRASES:
            if bp in narr:
                errors.append(f"[PLATFORM_COMPLIANCE] Scene #{sid} 含诱导/跨平台违规词 {bp!r} | 原句：{narr[:40]}")
        if re.search(r"不是.{1,16}而是", narr):
            warnings.append(f"[FANAN_TONE] Scene #{sid} 疑似「不是…而是…」AI 翻案腔，建议口语改写：{narr[:45]}")

        cc = cn_char_count(narr)
        total_chars += cc
        total_dur += dur
        if dur > 0:
            shot_cps = cc / dur
            if shot_cps > 4.6:
                warnings.append(f"[FAST_SHOT] Scene #{sid} 语速 {shot_cps:.2f} 字/秒偏快（标杆 3.2–3.6 字/秒）")

    avg_cps = (total_chars / total_dur) if total_dur > 0 else 0.0
    if total_dur > 0:
        if avg_cps > 4.1:
            errors.append(f"[SPEECH_TOO_FAST] 全片均速 {avg_cps:.2f} 字/秒超过评书上限 4.1 字/秒（推荐 3.2–3.6）")
        elif avg_cps < 2.2:
            warnings.append(f"[SPEECH_TOO_SLOW] 全片均速 {avg_cps:.2f} 字/秒偏慢（推荐 3.2–3.6）")

    if len(scenes) >= 6 and imagery_shots == 0:
        warnings.append("[NO_IMAGERY_SHOT] 全片未标注象征意象空镜（shot_role='imagery'），建议为每个人物/幕次末尾补配 1 镜诗意空镜")

    stats = {
        "book": book,
        "episode_title": title,
        "style_preset": preset,
        "scene_count": len(scenes),
        "character_count": len(characters),
        "imagery_shots": imagery_shots,
        "total_chars": total_chars,
        "total_duration_sec": round(total_dur, 2),
        "avg_chars_per_sec": round(avg_cps, 2),
        "avg_shot_sec": round(total_dur / len(scenes), 2) if scenes else 0.0,
    }
    return errors, warnings, stats


def main() -> int:
    ap = argparse.ArgumentParser(description="名著工笔评书短视频脚本与分镜机检")
    ap.add_argument("storyboard", help="storyboard.json 路径")
    ap.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = ap.parse_args()

    path = Path(args.storyboard).expanduser().resolve()
    if not path.is_file():
        print(f"ERROR: 文件不存在：{path}", file=sys.stderr)
        return 2
    try:
        sb = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERROR: JSON 解析失败：{exc}", file=sys.stderr)
        return 2

    errors, warnings, stats = lint_storyboard(sb)
    passed = len(errors) == 0

    if args.json:
        print(json.dumps({
            "ok": passed,
            "verdict": "PASS_CLASSIC_LINT" if passed else "FAIL_CLASSIC_LINT",
            "stats": stats,
            "errors": errors,
            "warnings": warnings,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"=== classic-book-video 机检报告 ({path.name}) ===")
        print(f"书目：{stats.get('book')} | 标题：{stats.get('episode_title')} | 画风：{stats.get('style_preset')}")
        print(
            f"分镜数：{stats.get('scene_count')}（意象空镜 {stats.get('imagery_shots')}）| "
            f"总字数：{stats.get('total_chars')} | 总时长：{stats.get('total_duration_sec')}s | "
            f"均速：{stats.get('avg_chars_per_sec')} 字/秒 | 均镜长：{stats.get('avg_shot_sec')}s"
        )
        if errors:
            print(f"\n[阻断错误 {len(errors)} 项]")
            for e in errors:
                print(f"  ✗ {e}")
        if warnings:
            print(f"\n[优化提示 {len(warnings)} 项]")
            for w in warnings:
                print(f"  ! {w}")
        print("\n结论：" + ("PASS_CLASSIC_LINT" if passed else "FAIL_CLASSIC_LINT"))

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
