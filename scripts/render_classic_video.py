#!/usr/bin/env python3
"""名著工笔评书短视频（classic-book-video）9:16 竖屏高清合成引擎（v3 动势衔接自然切镜版）。

基于对标原片 30fps 逐帧动势曲线实测重构，彻底摒弃生硬 PPT 横推、黑影接缝与脏糊叠化：
  1. 动势衔接推拉切镜（velocity_zoom_cut，主力切镜）：
     - 前镜最后 0.35s 顺势平滑加速轻推（ease_in_cubic），在动势峰值瞬间用 3 帧（0.10s）极轻纯净过渡切入新镜，
       新镜前 0.50s 承接惯性平滑减速落位（ease_out_cubic），零黑闪、零卡顿、零横推黑线；
  2. 人物定场大气拉远（zoom_reveal，人物首镜专属）：
     - 切入时由 1.36x 近景平滑指数缓出拉远至 1.00x 全身定场，同步聚焦人物上半身再回正构图；
  3. 纯净水墨柔叠（clean_dissolve，悲情落幕与意象空镜专属）：
     - 0.32s 纯净原色叠化（零 BoxBlur 发糊、零压暗），自然衔接古画意境；
  4. 暗景亮度防突降保护：
     - 自动检测极暗夜景原画并做克制 gamma 提亮，防止亮景切暗景产生「闪黑」观感；
  5. 预缓存暖金黄黑边无错字双行字幕 + 底部三行合规声明 + 轻书卷微尘 + -11.5 LUFS 音频母带 + 三版封面。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/Library/Fonts/Songti.ttc",
]

CALLIGRAPHY_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Kaiti.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
]

DEFAULT_DISCLAIMER = [
    "内容参考公开原著与通行解读整理",
    "非学术定论 不映射现实 不宣扬不良价值观",
    "无不良引导",
]


def load_font(size: int, calligraphy: bool = False) -> ImageFont.FreeTypeFont:
    candidates = CALLIGRAPHY_FONT_CANDIDATES if calligraphy else FONT_CANDIDATES
    for fp in candidates:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size=size, index=0)
            except Exception:
                try:
                    return ImageFont.truetype(fp, size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def ease_in_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - pow(1.0 - t, 3)


def ease_out_quart(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - pow(1.0 - t, 4)


def split_caption_chunks(text: str, max_chunk_chars: int = 20) -> list[str]:
    cleaned = re.sub(r"[“”\"『』「」《》]", "", text or "").strip()
    parts = [p.strip() for p in re.split(r"[，。！？、,.!?]+", cleaned) if p.strip()]
    if not parts:
        return []
    chunks: list[str] = []
    buf = ""
    for p in parts:
        if not buf:
            buf = p
        elif len(buf) + len(p) <= max_chunk_chars:
            buf = f"{buf} {p}"
        else:
            chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    final: list[str] = []
    for c in chunks:
        if len(c) <= max_chunk_chars:
            final.append(c)
        else:
            mid = len(c) // 2
            final.append(c[:mid].strip())
            final.append(c[mid:].strip())
    return [x for x in final if x]


def wrap_two_lines(text: str, max_line_chars: int = 11) -> list[str]:
    s = text.strip()
    if len(s) <= max_line_chars:
        return [s]
    if " " in s:
        tokens = [t for t in s.split(" ") if t]
        if len(tokens) == 2 and max(len(tokens[0]), len(tokens[1])) <= max_line_chars + 1:
            return tokens
    mid = (len(s) + 1) // 2
    return [s[:mid].strip(), s[mid:].strip()]


def probe_duration(path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ]
    return float(subprocess.check_output(cmd, text=True).strip())


def prepare_source_image(img_path: Path, target_w: int, target_h: int, oversample: float = 1.24) -> Image.Image:
    im = Image.open(img_path).convert("RGB")
    # 暗景亮度防突降保护：仅当整图均值过暗（< 82）时做极温和中间调 gamma 提亮，保持夜景氛围同时不「闪黑」
    arr_small = np.asarray(im.resize((90, 160)), dtype=np.float32)
    mean_luma = float(arr_small.mean())
    if mean_luma < 82.0:
        gamma = max(0.76, mean_luma / 88.0)
        lut = [int(round(255.0 * pow(i / 255.0, gamma))) for i in range(256)]
        im = im.point(lut * 3)

    need_w = int(round(target_w * oversample))
    need_h = int(round(target_h * oversample))
    scale = max(need_w / im.width, need_h / im.height)
    new_w = max(need_w, int(round(im.width * scale)))
    new_h = max(need_h, int(round(im.height * scale)))
    return im.resize((new_w, new_h), Image.Resampling.LANCZOS)


def resolve_transition_style(sc: dict[str, Any]) -> str:
    """仅保留自然高级的三种电影切镜：zoom_reveal / velocity_zoom_cut / clean_dissolve。"""
    explicit = str(sc.get("transition") or "").strip().lower()
    if explicit in ("zoom_reveal", "velocity_zoom_cut", "clean_dissolve", "cut"):
        return explicit
    role = str(sc.get("shot_role") or "").strip().lower()
    if role == "portrait_intro":
        return "zoom_reveal"
    if role in ("imagery", "metaphor", "empty_metaphor", "tragedy_turn", "outro_cta"):
        return "clean_dissolve"
    return "velocity_zoom_cut"


def render_shot_frame(
    src: Image.Image,
    out_w: int,
    out_h: int,
    motion: str,
    local_t: float,
    dur: float,
    has_next_velocity_cut: bool = False,
    has_prev_velocity_cut: bool = False,
) -> Image.Image:
    """渲染单帧：自然持续运镜 + 动势尾段平滑加速 + 动势首段惯性减速落位（零黑边、零抖动）。"""
    prog = max(0.0, min(1.0, local_t / max(0.001, dur)))
    p = ease_in_out(prog)
    sw, sh = src.size
    max_crop_w = min(sw, int(round(sh * out_w / out_h)))
    max_crop_h = int(round(max_crop_w * out_h / out_w))

    cx, cy = sw / 2.0, sh / 2.0
    if motion == "zoom_reveal":
        # 复刻原片人物定场动效：前 0.9s 由 1.36x 近景平滑拉远至 1.12x，余下时长柔和继续拉远至 1.00x
        reveal_p = ease_out_quart(min(1.0, local_t / min(1.1, dur * 0.35)))
        z = 1.36 - 0.22 * reveal_p - 0.14 * p
        cy = sh * (0.44 + 0.06 * reveal_p)
    elif motion == "zoom_in":
        z = 1.00 + 0.18 * p
    elif motion == "zoom_out":
        z = 1.18 - 0.18 * p
    elif motion == "pan_left":
        z = 1.16
        dx = (sw - max_crop_w / z) * 0.42
        cx = sw / 2.0 + dx * (1.0 - 2.0 * p)
    elif motion == "pan_right":
        z = 1.16
        dx = (sw - max_crop_w / z) * 0.42
        cx = sw / 2.0 - dx * (1.0 - 2.0 * p)
    elif motion == "tilt_up":
        z = 1.16
        dy = (sh - max_crop_h / z) * 0.42
        cy = sh / 2.0 + dy * (1.0 - 2.0 * p)
    elif motion == "tilt_down":
        z = 1.16
        dy = (sh - max_crop_h / z) * 0.42
        cy = sh / 2.0 - dy * (1.0 - 2.0 * p)
    else:
        z = 1.04 + 0.08 * p

    # 动势衔接：尾段 0.35s 顺势轻加速推近 (+11%)，与下镜首段 0.50s 惯性拉出 (+11% -> 0) 丝滑对接
    tail_win = min(0.35, dur * 0.18)
    head_win = min(0.50, dur * 0.22)
    extra_z = 1.0
    if has_next_velocity_cut and (dur - local_t) < tail_win:
        u_out = 1.0 - (dur - local_t) / max(0.001, tail_win)
        extra_z *= 1.0 + 0.11 * ease_in_cubic(u_out)
    if has_prev_velocity_cut and motion != "zoom_reveal" and local_t < head_win:
        u_in = local_t / max(0.001, head_win)
        extra_z *= 1.0 + 0.11 * (1.0 - ease_out_cubic(u_in))

    z = max(1.0, z * extra_z)
    cw = max_crop_w / z
    ch = max_crop_h / z
    x0 = max(0.0, min(sw - cw, cx - cw / 2.0))
    y0 = max(0.0, min(sh - ch, cy - ch / 2.0))

    sx = cw / out_w
    sy = ch / out_h
    return src.transform(
        (out_w, out_h),
        Image.Transform.AFFINE,
        (sx, 0.0, x0, 0.0, sy, y0),
        resample=Image.Resampling.BILINEAR,
    )


def make_particles(mode: str, w: int, h: int, seed: int = 42) -> list[dict[str, float]]:
    if mode not in ("petals", "snow", "dust"):
        return []
    rng = np.random.default_rng(seed)
    count = 14 if mode == "petals" else (22 if mode == "snow" else 16)
    pts = []
    for _ in range(count):
        pts.append({
            "x0": float(rng.uniform(0, w)),
            "y0": float(rng.uniform(0, h)),
            "vx": float(rng.uniform(-20, 24)),
            "vy": float(rng.uniform(20, 44) if mode != "dust" else rng.uniform(-14, 14)),
            "phase": float(rng.uniform(0, math.tau)),
            "size": float(rng.uniform(4.5, 9.0) if mode == "petals" else rng.uniform(2.2, 4.6)),
            "alpha": float(rng.uniform(0.16, 0.30)),
        })
    return pts


def draw_particles_fast(frame: Image.Image, mode: str, particles: list[dict[str, float]], t: float) -> None:
    if not particles:
        return
    w, h = frame.size
    color = (246, 192, 204) if mode == "petals" else ((250, 250, 255) if mode == "snow" else (255, 236, 186))
    draw = ImageDraw.Draw(frame, "RGBA")
    for pt in particles:
        x = (pt["x0"] + pt["vx"] * t + 18.0 * math.sin(t * 0.9 + pt["phase"])) % (w + 40) - 20
        y = (pt["y0"] + pt["vy"] * t) % (h + 40) - 20
        s = pt["size"]
        a = int(round(pt["alpha"] * 255))
        if mode == "petals":
            draw.ellipse([x - s, y - s * 0.55, x + s, y + s * 0.55], fill=(*color, a))
        else:
            draw.ellipse([x - s, y - s, x + s, y + s], fill=(*color, a))


def draw_text_with_stroke(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int] | tuple[int, int, int],
    stroke_fill: tuple[int, int, int, int] | tuple[int, int, int],
    stroke_width: int,
) -> int:
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = int(round(center_x - tw / 2))
    draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
    return th


def build_overlay_band(
    w: int,
    h: int,
    caption: str,
    disclaimer_lines: list[str],
    sub_font: ImageFont.FreeTypeFont,
    disc_font: ImageFont.FreeTypeFont,
) -> tuple[int, Image.Image]:
    top_y = int(round(h * 0.50))
    band_h = h - top_y
    band = Image.new("RGBA", (w, band_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(band)
    scale = w / 1080.0

    if caption:
        lines = wrap_two_lines(caption, max_line_chars=11)
        line_gap = int(round(14 * scale))
        stroke_w = max(2, int(round(5 * scale)))
        heights = []
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=sub_font, stroke_width=stroke_w)
            heights.append(bb[3] - bb[1])
        total_h = sum(heights) + line_gap * (len(lines) - 1)
        # 中心抬至 63.0%（双行约占 59.0%-67.0%），完整避开视频号「听/弹」悬浮条（~72%）与抖音底部信息区，且不遮人物面部
        cur_y = int(round(h * 0.630 - total_h / 2)) - top_y
        for ln, lh in zip(lines, heights):
            draw_text_with_stroke(
                draw, w // 2, cur_y, ln, sub_font,
                fill=(246, 214, 72, 255),
                stroke_fill=(22, 16, 10, 255),
                stroke_width=stroke_w,
            )
            cur_y += lh + line_gap

    if disclaimer_lines:
        d_stroke = max(1, int(round(2.2 * scale)))
        d_gap = int(round(5 * scale))
        # 抬至 76.2%（三行紧凑约占 76.2%-79.9%），避开视频号「作者提示」（80.5%+）与账号标题区（86%+）
        cur_y = int(round(h * 0.762)) - top_y
        for ln in disclaimer_lines[:3]:
            th = draw_text_with_stroke(
                draw, w // 2, cur_y, ln, disc_font,
                fill=(242, 242, 242, 255),
                stroke_fill=(18, 18, 18, 255),
                stroke_width=d_stroke,
            )
            cur_y += th + d_gap

    return top_y, band


def generate_covers(
    base_img_path: Path,
    main_title: str,
    sub_title: str,
    out_dir: Path,
) -> dict[str, str]:
    raw = Image.open(base_img_path).convert("RGB")
    specs = [
        ("cover.jpg", 1920, 1080, 0.035, 0.62),
        ("cover_4x3.jpg", 1440, 1080, 0.12, 0.36),
        ("cover_vertical.jpg", 1080, 1440, 0.08, 0.25),
    ]
    paths: dict[str, str] = {}
    for fname, cw, ch, top_ratio, y_bias in specs:
        scale = max(cw / raw.width, ch / raw.height)
        nw, nh = int(round(raw.width * scale)), int(round(raw.height * scale))
        resized = raw.resize((nw, nh), Image.Resampling.LANCZOS)
        x0 = (nw - cw) // 2
        y0 = int(round((nh - ch) * y_bias))
        canvas = resized.crop((x0, y0, x0 + cw, y0 + ch)).convert("RGBA")

        grad = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        band_h = int(round(ch * 0.36))
        for y in range(band_h):
            alpha = int(round(135 * (1.0 - y / band_h) ** 1.6))
            gd.line([(0, y), (cw, y)], fill=(20, 12, 8, alpha))
        canvas = Image.alpha_composite(canvas, grad).convert("RGB")

        draw = ImageDraw.Draw(canvas)
        f_main = load_font(int(round(min(cw, ch) * 0.145)), calligraphy=True)
        f_sub = load_font(int(round(min(cw, ch) * 0.052)), calligraphy=False)

        ty = int(round(ch * top_ratio))
        th = draw_text_with_stroke(
            draw, cw // 2, ty, main_title, f_main,
            fill=(248, 212, 92), stroke_fill=(56, 26, 8),
            stroke_width=max(4, int(round(min(cw, ch) * 0.008))),
        )
        if sub_title:
            draw_text_with_stroke(
                draw, cw // 2, ty + th + int(round(ch * 0.025)), sub_title, f_sub,
                fill=(252, 248, 238), stroke_fill=(28, 18, 10),
                stroke_width=max(2, int(round(min(cw, ch) * 0.0045))),
            )

        out_p = out_dir / fname
        canvas.save(out_p, quality=93)
        paths[fname] = str(out_p)
    return paths


def format_srt_ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    hh, rem = divmod(ms, 3600_000)
    mm, rem = divmod(rem, 60_000)
    ss, ms = divmod(rem, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def build_audio_track(
    sb_dir: Path,
    scenes: list[dict[str, Any]],
    total_dur: float,
    bgm_path: str,
    bgm_lufs: float,
    target_lufs: float,
    work_tmp: Path,
) -> Path:
    voice_wav = work_tmp / "voice_full.wav"
    concat_parts: list[Path] = []
    for idx, sc in enumerate(scenes):
        dur = float(sc["_dur"])
        ap = sc.get("audio_path")
        seg_wav = work_tmp / f"seg_{idx:04d}.wav"
        if ap:
            src_a = (sb_dir / ap) if not Path(ap).is_absolute() else Path(ap)
            if src_a.is_file():
                subprocess.run([
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-i", str(src_a),
                    "-af", f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f}",
                    "-ar", "44100", "-ac", "2", str(seg_wav),
                ], check=True)
                concat_parts.append(seg_wav)
                continue
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", f"{dur:.3f}", str(seg_wav),
        ], check=True)
        concat_parts.append(seg_wav)

    list_txt = work_tmp / "concat.txt"
    list_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in concat_parts), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_txt),
        "-c:a", "pcm_s16le", str(voice_wav),
    ], check=True)

    has_voice = any(
        sc.get("audio_path")
        and ((sb_dir / sc["audio_path"]) if not Path(sc["audio_path"]).is_absolute() else Path(sc["audio_path"])).is_file()
        for sc in scenes
    )
    mixed_wav = work_tmp / "mixed_master.wav"
    bgm_file = None
    if bgm_path:
        bp = (sb_dir / bgm_path) if not Path(bgm_path).is_absolute() else Path(bgm_path)
        if bp.is_file():
            bgm_file = bp

    if bgm_file and has_voice:
        fade_out_start = max(0.0, total_dur - 2.5)
        fc = (
            f"[0:a]loudnorm=I={target_lufs:.1f}:TP=-1.0:LRA=6[v];"
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_dur:.3f},"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_start:.3f}:d=2.5,"
            f"loudnorm=I={bgm_lufs:.1f}:TP=-3.0:LRA=8[b];"
            f"[v][b]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I={target_lufs:.1f}:TP=-0.4:LRA=5[out]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(voice_wav), "-i", str(bgm_file),
            "-filter_complex", fc, "-map", "[out]",
            "-ar", "44100", "-ac", "2", str(mixed_wav),
        ], check=True)
    elif has_voice:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(voice_wav),
            "-af", f"loudnorm=I={target_lufs:.1f}:TP=-0.4:LRA=5",
            "-ar", "44100", "-ac", "2", str(mixed_wav),
        ], check=True)
    else:
        return voice_wav
    return mixed_wav


def render_video(
    sb_path: Path,
    out_dir: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    max_scenes: int = 0,
) -> dict[str, Any]:
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    sb_dir = sb_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    scenes = sb.get("scenes") or []
    if max_scenes > 0:
        scenes = scenes[:max_scenes]
    if not scenes:
        raise ValueError("storyboard.json 中 scenes 为空")

    timeline = []
    cur_t = 0.0
    srt_entries = []
    for idx, sc in enumerate(scenes):
        ap = sc.get("audio_path")
        dur = float(sc.get("duration") or 5.0)
        if ap:
            src_a = (sb_dir / ap) if not Path(ap).is_absolute() else Path(ap)
            if src_a.is_file():
                dur = max(dur, probe_duration(src_a) + 0.18)
        sc["_dur"] = dur
        ip = sc.get("image_path")
        if not ip:
            raise ValueError(f"Scene #{sc.get('id', idx+1)} 缺少 image_path")
        img_file = (sb_dir / ip) if not Path(ip).is_absolute() else Path(ip)
        if not img_file.is_file():
            raise FileNotFoundError(f"Scene #{sc.get('id', idx+1)} 图片不存在：{img_file}")

        chunks = split_caption_chunks(str(sc.get("narration") or ""))
        total_len = sum(max(1, len(c)) for c in chunks) or 1
        cap_spans = []
        sub_t = cur_t
        for c in chunks:
            c_dur = dur * (max(1, len(c)) / total_len)
            cap_spans.append((sub_t, sub_t + c_dur, c))
            srt_entries.append((sub_t, sub_t + c_dur, c))
            sub_t += c_dur

        trans_style = resolve_transition_style(sc)
        motion = "zoom_reveal" if trans_style == "zoom_reveal" else str(sc.get("motion") or "zoom_in")

        timeline.append({
            "scene": sc,
            "t0": cur_t,
            "t1": cur_t + dur,
            "dur": dur,
            "img_file": img_file,
            "motion": motion,
            "transition": trans_style,
            "captions": cap_spans,
        })
        cur_t += dur

    total_dur = cur_t
    total_frames = int(round(total_dur * fps))

    srt_path = out_dir / "subtitles.srt"
    srt_lines = [f"{i}\n{format_srt_ts(t0)} --> {format_srt_ts(t1)}\n{txt}\n" for i, (t0, t1, txt) in enumerate(srt_entries, start=1)]
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    scale = width / 1080.0
    sub_font = load_font(int(round(56 * scale)), calligraphy=True)
    disc_font = load_font(int(round(21 * scale)), calligraphy=False)
    disclaimer_lines = sb.get("disclaimer_lines")
    if disclaimer_lines is None:
        disclaimer_lines = DEFAULT_DISCLAIMER
    atmo_mode = str(sb.get("atmosphere") or "dust")
    particles = make_particles(atmo_mode, width, height)

    overlay_cache: dict[str, tuple[int, Image.Image]] = {}

    def get_overlay(cap: str) -> tuple[int, Image.Image]:
        if cap not in overlay_cache:
            overlay_cache[cap] = build_overlay_band(width, height, cap, disclaimer_lines, sub_font, disc_font)
        return overlay_cache[cap]

    img_cache: dict[str, Image.Image] = {}

    def get_src(p: Path) -> Image.Image:
        key = str(p)
        if key not in img_cache:
            if len(img_cache) >= 4:
                img_cache.pop(next(iter(img_cache)))
            img_cache[key] = prepare_source_image(p, width, height)
        return img_cache[key]

    with tempfile.TemporaryDirectory(prefix="classic_book_render_") as td:
        work_tmp = Path(td)
        master_audio = build_audio_track(
            sb_dir, scenes, total_dur,
            str(sb.get("bgm_path") or ""),
            float(sb.get("bgm_lufs") or -34.0),
            float(sb.get("target_lufs") or -11.5),
            work_tmp,
        )

        final_mp4 = out_dir / "final.mp4"
        ff_cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{width}x{height}", "-r", str(fps),
            "-i", "pipe:0",
            "-i", str(master_audio),
            "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ]
        proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None

        seg_idx = 0
        for f_idx in range(total_frames):
            t = f_idx / fps
            while seg_idx + 1 < len(timeline) and t >= timeline[seg_idx]["t1"]:
                seg_idx += 1
            seg = timeline[seg_idx]
            local_t = t - seg["t0"]
            t_style = seg["transition"]

            next_is_vel = (seg_idx + 1 < len(timeline)) and (timeline[seg_idx + 1]["transition"] in ("velocity_zoom_cut", "zoom_reveal"))
            prev_is_vel = (seg_idx > 0) and (t_style in ("velocity_zoom_cut", "zoom_reveal"))

            curr_frame = render_shot_frame(
                get_src(seg["img_file"]), width, height, seg["motion"],
                local_t, seg["dur"],
                has_next_velocity_cut=next_is_vel,
                has_prev_velocity_cut=prev_is_vel,
            )

            # Pure clean blend window (3 frames = 0.10s for velocity cuts, 0.32s for clean_dissolve; ZERO black seam / ZERO blur!)
            blend_dur = 0.0
            if seg_idx > 0:
                if t_style == "clean_dissolve":
                    blend_dur = 0.32
                elif t_style in ("velocity_zoom_cut", "zoom_reveal"):
                    blend_dur = 0.10

            if seg_idx > 0 and blend_dur > 0 and local_t < blend_dur:
                prev = timeline[seg_idx - 1]
                prev_prev_vel = (seg_idx - 1 > 0) and (prev["transition"] in ("velocity_zoom_cut", "zoom_reveal"))
                prev_frame = render_shot_frame(
                    get_src(prev["img_file"]), width, height, prev["motion"],
                    prev["dur"], prev["dur"],
                    has_next_velocity_cut=(t_style in ("velocity_zoom_cut", "zoom_reveal")),
                    has_prev_velocity_cut=prev_prev_vel,
                )
                alpha = ease_in_out(local_t / blend_dur)
                frame = Image.blend(prev_frame, curr_frame, alpha)
            else:
                frame = curr_frame

            draw_particles_fast(frame, atmo_mode, particles, t)

            cap_text = ""
            for ct0, ct1, txt in seg["captions"]:
                if ct0 <= t < ct1:
                    cap_text = txt
                    break
            top_y, band = get_overlay(cap_text)
            frame.paste(band, (0, top_y), band)
            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg 编码失败，退出码 {ret}")

    cover_src_raw = sb.get("cover_image_path") or timeline[0]["img_file"]
    cover_src = (sb_dir / cover_src_raw) if not Path(cover_src_raw).is_absolute() else Path(cover_src_raw)
    covers = generate_covers(
        cover_src,
        str(sb.get("cover_main_title") or sb.get("book") or "名著精讲"),
        str(sb.get("cover_sub_title") or ""),
        out_dir,
    )

    transitions_used = {}
    for seg in timeline[1:]:
        transitions_used[seg["transition"]] = transitions_used.get(seg["transition"], 0) + 1

    report = {
        "ok": True,
        "video": str(out_dir / "final.mp4"),
        "srt": str(srt_path),
        "covers": covers,
        "resolution": f"{width}x{height}",
        "fps": fps,
        "duration_sec": round(total_dur, 2),
        "scene_count": len(timeline),
        "transitions_used": transitions_used,
    }
    (out_dir / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="名著工笔评书短视频渲染器 v3（动势衔接自然切镜版）")
    ap.add_argument("-s", "--storyboard", required=True, help="storyboard.json 路径")
    ap.add_argument("-o", "--out-dir", required=True, help="输出目录")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--max-scenes", type=int, default=0)
    args = ap.parse_args()

    rep = render_video(
        Path(args.storyboard).expanduser().resolve(),
        Path(args.out_dir).expanduser().resolve(),
        width=args.width,
        height=args.height,
        fps=args.fps,
        max_scenes=args.max_scenes,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
