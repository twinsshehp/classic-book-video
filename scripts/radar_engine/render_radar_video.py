#!/usr/bin/env python3
"""9:16 竖屏动态六维雷达图排行榜视频渲染器（支持快速单帧视觉验收与全片 30fps 成片渲染）。"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR.parent))

from radar_engine.theme import build_parchment_bg, load_font, prepare_portrait_card
from radar_engine.widgets import (
    draw_centered_stroke,
    draw_closing_leaderboard,
    draw_header,
    draw_opening_frame,
    draw_portrait_and_bio,
    draw_quote_interlude,
    draw_radar_chart,
    draw_stat_bars,
    draw_subtitles_and_disclaimer,
)


def probe_duration(path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ]).decode().strip()
    return float(out)


def split_caption_chunks(text: str, max_chars: int = 20) -> list[str]:
    parts = [p.strip() for p in re.split(r"[。！？!?]+", text.strip()) if p.strip()]
    out: list[str] = []
    for p in parts:
        if len(p) <= max_chars:
            out.append(p)
        else:
            subs = [s.strip() for s in re.split(r"[，,、]+", p) if s.strip()]
            buf = ""
            for s in subs:
                cand = f"{buf} {s}".strip() if buf else s
                if len(cand) <= max_chars:
                    buf = cand
                else:
                    if buf:
                        out.append(buf)
                    buf = s
            if buf:
                out.append(buf)
    return out or [text.strip()]


def format_srt_ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    hh, rem = divmod(ms, 3600_000)
    mm, rem = divmod(rem, 60_000)
    ss, ms = divmod(rem, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def build_audio_track(
    base_dir: Path,
    segments: list[dict[str, Any]],
    total_dur: float,
    bgm_path: str,
    bgm_lufs: float,
    target_lufs: float,
    work_tmp: Path,
) -> Path:
    voice_wav = work_tmp / "voice_full.wav"
    concat_parts: list[Path] = []
    for idx, seg in enumerate(segments):
        dur = float(seg["dur"])
        ap = seg.get("audio_path")
        seg_wav = work_tmp / f"seg_{idx:04d}.wav"
        if ap:
            src_a = (base_dir / ap) if not Path(ap).is_absolute() else Path(ap)
            if src_a.is_file():
                subprocess.run([
                    "ffmpeg", "-y", "-loglevel", "error", "-i", str(src_a),
                    "-af", f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f}",
                    "-ar", "44100", "-ac", "2", str(seg_wav),
                ], check=True)
                concat_parts.append(seg_wav)
                continue
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
            "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dur:.3f}", str(seg_wav),
        ], check=True)
        concat_parts.append(seg_wav)

    list_txt = work_tmp / "concat.txt"
    list_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in concat_parts), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(list_txt), "-c:a", "pcm_s16le", str(voice_wav),
    ], check=True)

    mixed_wav = work_tmp / "mixed_master.wav"
    bp = Path(bgm_path) if bgm_path else None
    if bp and bp.is_file():
        fade_out = max(0.0, total_dur - 2.5)
        fc = (
            f"[0:a]loudnorm=I={target_lufs:.1f}:TP=-1.0:LRA=6[v];"
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_dur:.3f},"
            f"afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out:.3f}:d=2.5,"
            f"loudnorm=I={bgm_lufs:.1f}:TP=-3.0:LRA=8[b];"
            f"[v][b]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I={target_lufs:.1f}:TP=-0.4:LRA=7[m]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(voice_wav), "-i", str(bp),
            "-filter_complex", fc, "-map", "[m]", "-ar", "44100", "-ac", "2", str(mixed_wav),
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(voice_wav),
            "-af", f"loudnorm=I={target_lufs:.1f}:TP=-0.4:LRA=7",
            "-ar", "44100", "-ac", "2", str(mixed_wav),
        ], check=True)
    return mixed_wav


def generate_covers(base_img_path: Path, main_title: str, sub_title: str, out_dir: Path) -> dict[str, str]:
    raw = Image.open(base_img_path).convert("RGB")
    specs = [
        ("cover.jpg", 1920, 1080, 0.04, 0.44),
        ("cover_4x3.jpg", 1440, 1080, 0.09, 0.36),
        ("cover_vertical.jpg", 1080, 1440, 0.07, 0.25),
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
        band_h = int(round(ch * 0.38))
        for y in range(band_h):
            alpha = int(round(150 * (1.0 - y / band_h) ** 1.5))
            gd.line([(0, y), (cw, y)], fill=(20, 12, 8, alpha))
        canvas = Image.alpha_composite(canvas, grad).convert("RGB")

        draw = ImageDraw.Draw(canvas)
        f_main = load_font(int(round(min(cw, ch) * 0.135)), serif=True)
        f_sub = load_font(int(round(min(cw, ch) * 0.050)), serif=False)
        ty = int(round(ch * top_ratio))
        th = draw_centered_stroke(
            draw, cw // 2, ty, main_title, f_main,
            fill=(252, 214, 92), stroke_fill=(56, 22, 8),
            stroke_width=max(4, int(round(min(cw, ch) * 0.008))),
        )
        if sub_title:
            draw_centered_stroke(
                draw, cw // 2, ty + th + int(round(ch * 0.024)), sub_title, f_sub,
                fill=(255, 248, 234), stroke_fill=(24, 14, 8),
                stroke_width=max(2, int(round(min(cw, ch) * 0.0045))),
            )
        out_p = out_dir / fname
        canvas.save(out_p, quality=93)
        paths[fname] = str(out_p)
    return paths


def render_entry_frame(
    w: int,
    h: int,
    rd: dict[str, Any],
    entry: dict[str, Any],
    portrait_img: Image.Image,
    caption: str,
    local_t: float,
) -> Image.Image:
    burst = entry.get("tier") in ("legend", "emperor")
    canvas = build_parchment_bg(w, h, burst=burst).copy()
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_header(ImageDraw.Draw(ov), w, str(rd.get("brand_badge", "名著重排局")), str(rd.get("series_tag", "")))
    canvas.paste(ov, (0, 0), ov)
    draw_portrait_and_bio(canvas, entry, portrait_img, local_t)
    draw_radar_chart(canvas, rd["axes"], entry["stats"], entry["overall"], entry["tier"], local_t)
    draw_stat_bars(canvas, rd["axes"], entry["stats"], local_t)
    draw_subtitles_and_disclaimer(canvas, caption, rd.get("disclaimer_lines") or [])
    return canvas


def load_timeline(base_dir: Path, rd: dict[str, Any], voice_manifest_path: Path | None) -> list[dict[str, Any]]:
    vm_map: dict[str, dict[str, Any]] = {}
    if voice_manifest_path and voice_manifest_path.is_file():
        vm = json.loads(voice_manifest_path.read_text(encoding="utf-8"))
        for sc in vm.get("scenes") or []:
            if sc.get("key"):
                vm_map[sc["key"]] = sc

    raw_segs: list[dict[str, Any]] = []
    raw_segs.append({"key": "opening", "kind": "opening", "payload": rd["opening"], "narration": rd["opening"]["narration"]})
    for e in rd["entries"]:
        if e.get("quote_interlude"):
            raw_segs.append({
                "key": f"quote_{e['id']}", "kind": "quote", "payload": e["quote_interlude"],
                "narration": e["quote_interlude"]["narration"],
            })
        raw_segs.append({"key": f"entry_{e['id']}", "kind": "entry", "payload": e, "narration": e["narration"]})
    raw_segs.append({"key": "closing", "kind": "closing", "payload": rd["closing"], "narration": rd["closing"]["narration"]})

    timeline: list[dict[str, Any]] = []
    cur_t = 0.0
    for seg in raw_segs:
        vm_item = vm_map.get(seg["key"], {})
        ap = vm_item.get("audio_path")
        dur = float(vm_item.get("duration") or max(4.0, len(seg["narration"]) / 3.5 + 0.5))
        if ap:
            p = (base_dir / ap) if not Path(ap).is_absolute() else Path(ap)
            if p.is_file():
                dur = max(dur, probe_duration(p) + 0.35)
        if seg["kind"] == "quote":
            dur = max(dur, 4.2)
        chunks = split_caption_chunks(seg["narration"])
        total_len = sum(max(1, len(c)) for c in chunks) or 1
        caps = []
        ct = cur_t
        for c in chunks:
            cd = dur * (max(1, len(c)) / total_len)
            caps.append((ct, ct + cd, c))
            ct += cd
        timeline.append({**seg, "audio_path": ap, "t0": cur_t, "t1": cur_t + dur, "dur": dur, "captions": caps})
        cur_t += dur
    return timeline


def render_previews(base_dir: Path, rd: dict[str, Any], out_dir: Path, w: int = 1080, h: int = 1920) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    # 1. Opening
    im = draw_opening_frame(w, h, rd["brand_badge"], rd["series_tag"], rd["opening"], "最近有份十多万赞的蜀汉武将榜竟然把姜维排在了五虎前面", rd["disclaimer_lines"], 2.8)
    p = out_dir / "preview_01_opening.jpg"
    im.save(p, quality=90); saved.append(str(p))

    # 2. Entry samples (Jiang Wei No.5 + Zhuge Liang No.1 EX+)
    by_id = {e["id"]: e for e in rd["entries"]}
    for eid, cap in [
        ("jiangwei", "论全能和悲壮他稳稳配得上第五可历史战果难压五虎核心"),
        ("zhugeliang", "谋略忠义传奇三项齐齐破格蜀汉定海神针第一名舍他其谁"),
    ]:
        e = by_id[eid]
        p_img = prepare_portrait_card(base_dir / e["portrait_path"], 340, 438, e.get("portrait_crop"))
        im = render_entry_frame(w, h, rd, e, p_img, cap, 3.2)
        p = out_dir / f"preview_entry_{eid}.jpg"
        im.save(p, quality=90); saved.append(str(p))

    # 3. Quote interlude (Guan Yu)
    im = draw_quote_interlude(w, h, rd["brand_badge"], rd["series_tag"], by_id["guanyu"]["quote_interlude"], "接下来进入前三破格殿堂第三名关羽", rd["disclaimer_lines"], 2.6)
    p = out_dir / "preview_quote_guanyu.jpg"
    im.save(p, quality=90); saved.append(str(p))

    # 4. Closing leaderboard
    im = draw_closing_leaderboard(w, h, rd["brand_badge"], rd["series_tag"], rd["closing"], rd["entries"], "这份按评论区呼声重算的蜀汉榜您觉得公道吗", rd["disclaimer_lines"], 3.0)
    p = out_dir / "preview_closing.jpg"
    im.save(p, quality=90); saved.append(str(p))
    return saved


def render_full_video(base_dir: Path, rd: dict[str, Any], out_dir: Path, w: int, h: int, fps: int) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    timeline = load_timeline(base_dir, rd, base_dir / "voice_manifest.json")
    total_dur = timeline[-1]["t1"]
    total_frames = int(round(total_dur * fps))

    # 写 SRT
    srt_lines: list[str] = []
    srt_idx = 1
    for seg in timeline:
        for t0, t1, txt in seg["captions"]:
            srt_lines.append(f"{srt_idx}\n{format_srt_ts(t0)} --> {format_srt_ts(t1)}\n{txt}\n")
            srt_idx += 1
    srt_path = out_dir / "subtitles.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    # 预加载肖像
    portraits: dict[str, Image.Image] = {}
    for e in rd["entries"]:
        portraits[e["id"]] = prepare_portrait_card(base_dir / e["portrait_path"], 340, 438, e.get("portrait_crop"))

    with tempfile.TemporaryDirectory(prefix="radar_video_") as td:
        master_audio = build_audio_track(
            base_dir, timeline, total_dur,
            str(rd.get("bgm_path") or ""), float(rd.get("bgm_lufs") or -33.0),
            float(rd.get("target_lufs") or -11.5), Path(td),
        )
        final_mp4 = out_dir / "final.mp4"
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-i", str(master_audio),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest",
            str(final_mp4),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        seg_i = 0
        for fi in range(total_frames):
            t = fi / fps
            while seg_i + 1 < len(timeline) and t >= timeline[seg_i]["t1"]:
                seg_i += 1
            seg = timeline[seg_i]
            local_t = t - seg["t0"]
            cap = ""
            for ct0, ct1, ctxt in seg["captions"]:
                if ct0 <= t < ct1:
                    cap = ctxt
                    break
            kind = seg["kind"]
            if kind == "opening":
                frame = draw_opening_frame(w, h, rd["brand_badge"], rd["series_tag"], seg["payload"], cap, rd["disclaimer_lines"], local_t)
            elif kind == "quote":
                frame = draw_quote_interlude(w, h, rd["brand_badge"], rd["series_tag"], seg["payload"], cap, rd["disclaimer_lines"], local_t)
            elif kind == "entry":
                e = seg["payload"]
                frame = render_entry_frame(w, h, rd, e, portraits[e["id"]], cap, local_t)
            else:
                frame = draw_closing_leaderboard(w, h, rd["brand_badge"], rd["series_tag"], seg["payload"], rd["entries"], cap, rd["disclaimer_lines"], local_t)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg 编码失败")

    cover_src = base_dir / str(rd.get("cover_image_path") or "portraits/zhugeliang.jpg")
    if not cover_src.is_file():
        cover_src = base_dir / "portraits/zhugeliang.jpg"
    covers = generate_covers(cover_src, str(rd.get("cover_main_title") or "蜀汉重排"), str(rd.get("cover_sub_title") or ""), out_dir)
    report = {
        "ok": True,
        "video": str(out_dir / "final.mp4"),
        "srt": str(srt_path),
        "covers": covers,
        "resolution": f"{w}x{h}",
        "fps": fps,
        "duration_sec": round(total_dur, 2),
        "segment_count": len(timeline),
    }
    (out_dir / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="9:16 动态六维雷达图排行榜视频渲染器")
    ap.add_argument("--data", required=True, help="ranking_data.json 路径")
    ap.add_argument("--out-dir", required=True, help="输出目录")
    ap.add_argument("--preview-only", action="store_true", help="仅导出关键帧预览用于视觉自检")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=60)
    args = ap.parse_args()

    data_path = Path(args.data).expanduser().resolve()
    rd = json.loads(data_path.read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir).expanduser().resolve()
    if args.preview_only:
        saved = render_previews(data_path.parent, rd, out_dir, args.width, args.height)
        print(json.dumps({"ok": True, "previews": saved}, ensure_ascii=False, indent=2))
    else:
        rep = render_full_video(data_path.parent, rd, out_dir, args.width, args.height, args.fps)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
