#!/usr/bin/env python3
"""方案B 渲染器：全屏 2K 工笔古画 v3 动势切镜为主视觉 + 出场前 4.6s 轻量磨砂雷达词条浮窗。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
PARENT_SCRIPTS = SCRIPT_DIR.parent
if str(PARENT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PARENT_SCRIPTS))

import render_classic_video as rcv
from radar_engine.gongbi_fusion_widgets import (
    draw_closing_gongbi_overlay,
    draw_entrance_radar_hud,
    draw_opening_gongbi_overlay,
    draw_quote_gongbi_overlay,
    draw_top_nameplate,
)
from radar_engine.render_radar_video import (
    build_audio_track,
    format_srt_ts,
    load_timeline,
)


def _load_src(path: Path, w: int, h: int) -> Image.Image:
    return rcv.prepare_source_image(path, w, h)


def render_fusion_frame(
    seg: dict[str, Any],
    local_t: float,
    global_t: float,
    rd: dict[str, Any],
    src_map: dict[str, Image.Image],
    particles: list[dict[str, float]],
    get_overlay,
    w: int,
    h: int,
    has_prev_vel: bool,
    has_next_vel: bool,
) -> Image.Image:
    kind = seg["kind"]
    dur = float(seg["dur"])
    if kind == "opening":
        frame = rcv.render_shot_frame(src_map["cover_group"], w, h, "zoom_in", local_t, dur, has_next_vel, False)
        rcv.draw_particles_fast(frame, "dust", particles, global_t)
        frame = draw_opening_gongbi_overlay(frame, rd["brand_badge"], rd["series_tag"], seg["payload"], local_t)
    elif kind == "quote":
        eid = seg["key"].replace("quote_", "")
        frame = rcv.render_shot_frame(src_map[eid], w, h, "zoom_out", local_t, dur, False, False)
        frame = draw_quote_gongbi_overlay(frame, rd["series_tag"], seg["payload"], local_t)
    elif kind == "entry":
        e = seg["payload"]
        frame = rcv.render_shot_frame(src_map[e["id"]], w, h, "zoom_reveal", local_t, dur, has_next_vel, has_prev_vel)
        rcv.draw_particles_fast(frame, "dust", particles, global_t)
        draw_top_nameplate(frame, e, rd["series_tag"], local_t)
        draw_entrance_radar_hud(frame, rd["axes"], e, local_t, hold_end=4.6, fade_dur=0.65)
    else:
        frame = rcv.render_shot_frame(src_map["cover_group"], w, h, "zoom_out", local_t, dur, False, has_prev_vel)
        rcv.draw_particles_fast(frame, "dust", particles, global_t)
        frame = draw_closing_gongbi_overlay(frame, seg["payload"], rd["entries"], local_t)

    cap = ""
    for ct0, ct1, ctxt in seg["captions"]:
        if ct0 <= global_t < ct1:
            cap = ctxt
            break
    top_y, band = get_overlay(cap)
    frame.paste(band, (0, top_y), band)
    return frame


def render_previews(base_dir: Path, rd: dict[str, Any], out_dir: Path, w: int = 1080, h: int = 1920) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    timeline = load_timeline(base_dir, rd, base_dir / "voice_manifest.json")
    src_map = {"cover_group": _load_src(base_dir / rd["cover_image_path"], w, h)}
    for e in rd["entries"]:
        src_map[e["id"]] = _load_src(base_dir / e["portrait_path"], w, h)

    sub_font = rcv.load_font(56, calligraphy=True)
    disc_font = rcv.load_font(21, calligraphy=False)
    ov_cache: dict[str, tuple[int, Image.Image]] = {}

    def get_overlay(cap: str):
        if cap not in ov_cache:
            ov_cache[cap] = rcv.build_overlay_band(w, h, cap, rd["disclaimer_lines"], sub_font, disc_font)
        return ov_cache[cap]

    particles = rcv.make_particles("dust", w, h)
    by_key = {s["key"]: s for s in timeline}
    specs = [
        ("preview_01_opening.jpg", "opening", 2.5),
        ("preview_02_jiangwei_hud.jpg", "entry_jiangwei", 2.4),
        ("preview_03_jiangwei_pure.jpg", "entry_jiangwei", 8.5),
        ("preview_04_zhugeliang_ex.jpg", "entry_zhugeliang", 2.6),
        ("preview_05_guanyu_quote.jpg", "quote_guanyu", 2.4),
        ("preview_06_closing.jpg", "closing", 3.0),
    ]
    saved: list[str] = []
    for fname, key, lt in specs:
        seg = by_key[key]
        im = render_fusion_frame(seg, lt, seg["t0"] + lt, rd, src_map, particles, get_overlay, w, h, False, False)
        p = out_dir / fname
        im.save(p, quality=90)
        saved.append(str(p))
    return saved


def _render_chunk(args: tuple[int, int, int, str, dict[str, Any], list[dict[str, Any]], str, int, int, int]) -> str:
    chunk_idx, f_start, f_end, base_dir_str, rd, timeline, chunk_path, w, h, fps = args
    base_dir = Path(base_dir_str)
    src_map = {"cover_group": _load_src(base_dir / rd["cover_image_path"], w, h)}
    for e in rd["entries"]:
        src_map[e["id"]] = _load_src(base_dir / e["portrait_path"], w, h)

    scale = w / 1080.0
    sub_font = rcv.load_font(int(round(56 * scale)), calligraphy=True)
    disc_font = rcv.load_font(int(round(21 * scale)), calligraphy=False)
    ov_cache: dict[str, tuple[int, Image.Image]] = {}

    def get_overlay(cap: str):
        if cap not in ov_cache:
            ov_cache[cap] = rcv.build_overlay_band(w, h, cap, rd["disclaimer_lines"], sub_font, disc_font)
        return ov_cache[cap]

    particles = rcv.make_particles("dust", w, h)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-video_track_timescale", "60000",
        "-g", str(fps * 2), "-bf", "2",
        chunk_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    seg_i = 0
    t_init = f_start / fps
    while seg_i + 1 < len(timeline) and t_init >= timeline[seg_i]["t1"]:
        seg_i += 1
    dissolve_win = 0.28
    for fi in range(f_start, f_end):
        t = fi / fps
        while seg_i + 1 < len(timeline) and t >= timeline[seg_i]["t1"]:
            seg_i += 1
        seg = timeline[seg_i]
        local_t = t - seg["t0"]
        has_prev = seg_i > 0 and seg["kind"] == "entry"
        has_next = seg_i + 1 < len(timeline) and timeline[seg_i + 1]["kind"] == "entry"
        frame = render_fusion_frame(seg, local_t, t, rd, src_map, particles, get_overlay, w, h, has_prev, has_next)
        if seg_i > 0 and local_t < dissolve_win:
            prev_seg = timeline[seg_i - 1]
            prev_lt = max(0.0, prev_seg["dur"] - (dissolve_win - local_t))
            prev_f = render_fusion_frame(prev_seg, prev_lt, t, rd, src_map, particles, get_overlay, w, h, False, False)
            frame = Image.blend(prev_f, frame, max(0.0, min(1.0, local_t / dissolve_win)))
        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg chunk {chunk_idx} 编码失败")
    return chunk_path


def render_full_video(
    base_dir: Path,
    rd: dict[str, Any],
    out_dir: Path,
    w: int,
    h: int,
    fps: int,
    workers: int = 6,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    timeline = load_timeline(base_dir, rd, base_dir / "voice_manifest.json")
    total_dur = timeline[-1]["t1"]
    total_frames = int(round(total_dur * fps))

    srt_lines: list[str] = []
    idx = 1
    for seg in timeline:
        for t0, t1, txt in seg["captions"]:
            srt_lines.append(f"{idx}\n{format_srt_ts(t0)} --> {format_srt_ts(t1)}\n{txt}\n")
            idx += 1
    srt_path = out_dir / "subtitles.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    n_workers = max(1, min(int(workers), os.cpu_count() or 1, total_frames))
    with tempfile.TemporaryDirectory(prefix="gongbi_radar_") as td:
        td_path = Path(td)
        master_audio = build_audio_track(
            base_dir, timeline, total_dur,
            str(rd.get("bgm_path") or ""), float(rd.get("bgm_lufs") or -33.0),
            float(rd.get("target_lufs") or -11.5), td_path,
        )
        final_mp4 = out_dir / "final.mp4"

        chunk_tasks = []
        base_sz = total_frames // n_workers
        rem = total_frames % n_workers
        cur = 0
        for ci in range(n_workers):
            sz = base_sz + (1 if ci < rem else 0)
            cp = str(td_path / f"chunk_{ci:02d}.mp4")
            chunk_tasks.append((ci, cur, cur + sz, str(base_dir), rd, timeline, cp, w, h, fps))
            cur += sz

        if n_workers == 1:
            chunk_paths = [_render_chunk(chunk_tasks[0])]
        else:
            with ProcessPoolExecutor(max_workers=n_workers) as pool:
                chunk_paths = list(pool.map(_render_chunk, chunk_tasks))

        concat_txt = td_path / "chunks.txt"
        concat_txt.write_text("".join(f"file '{p}'\n" for p in chunk_paths), encoding="utf-8")
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(master_audio),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest",
            str(final_mp4),
        ], check=True)

    report = {
        "ok": True,
        "mode": "gongbi_radar_fusion_b",
        "video": str(out_dir / "final.mp4"),
        "srt": str(srt_path),
        "resolution": f"{w}x{h}",
        "fps": fps,
        "workers": n_workers,
        "duration_sec": round(total_dur, 2),
        "segment_count": len(timeline),
    }
    (out_dir / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="方案B：全屏 2K 工笔画 + 出场轻量磨砂雷达浮窗渲染器")
    ap.add_argument("--data", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--preview-only", action="store_true")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    dp = Path(args.data).expanduser().resolve()
    rd = json.loads(dp.read_text(encoding="utf-8"))
    od = Path(args.out_dir).expanduser().resolve()
    if args.preview_only:
        saved = render_previews(dp.parent, rd, od, args.width, args.height)
        print(json.dumps({"ok": True, "previews": saved}, ensure_ascii=False, indent=2))
    else:
        rep = render_full_video(dp.parent, rd, od, args.width, args.height, args.fps, args.workers)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
