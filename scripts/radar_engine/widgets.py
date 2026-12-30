"""9:16 竖屏六维雷达图、分级词条、破格印章、名言过场与字幕安全区绘制组件。"""
from __future__ import annotations

import math
from typing import Any
from PIL import Image, ImageDraw, ImageFilter

from .theme import (
    TAG_STYLE,
    build_parchment_bg,
    ease_out_back,
    ease_out_cubic,
    grade_color,
    grade_score,
    is_ex_grade,
    load_font,
)


def wrap_two_lines(text: str, max_line_chars: int = 12) -> list[str]:
    t = text.strip()
    if len(t) <= max_line_chars:
        return [t]
    mid = (len(t) + 1) // 2
    for sep in ("，", "。", "、", "？", "！", " "):
        pos = t.find(sep, max(3, mid - 3), min(len(t) - 2, mid + 4))
        if pos != -1:
            a = t[:pos].strip("，。、 ")
            b = t[pos + 1:].strip("，。、 ")
            if a and b:
                return [a, b]
    return [t[:mid], t[mid:]]


def draw_centered_stroke(
    draw: ImageDraw.ImageDraw,
    cx: int,
    y: int,
    text: str,
    font,
    fill: tuple[int, ...],
    stroke_fill: tuple[int, ...],
    stroke_width: int,
) -> int:
    bb = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((int(round(cx - tw / 2)), y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
    return th


def draw_header(draw: ImageDraw.ImageDraw, w: int, brand: str, series_tag: str) -> None:
    f_brand = load_font(28, serif=True)
    f_series = load_font(23, serif=False)
    # 左侧菱形徽标 + 栏目名
    dx, dy = 60, 82
    draw.polygon([(dx, dy - 10), (dx + 10, dy), (dx, dy + 10), (dx - 10, dy)], fill=(238, 198, 110))
    draw.text((82, 66), brand, font=f_brand, fill=(242, 212, 138))
    bb = draw.textbbox((0, 0), series_tag, font=f_series)
    tw = bb[2] - bb[0]
    draw.text((w - 54 - tw, 68), series_tag, font=f_series, fill=(196, 174, 138))
    draw.line([(50, 114), (w - 50, 114)], fill=(194, 158, 96, 110), width=2)


def draw_subtitles_and_disclaimer(
    canvas: Image.Image,
    caption: str,
    disclaimer_lines: list[str],
) -> None:
    w, h = canvas.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    sub_font = load_font(54, serif=True)
    disc_font = load_font(21, serif=False)

    if caption:
        lines = wrap_two_lines(caption, max_line_chars=12)
        line_gap = 12
        stroke_w = 5
        heights = [draw.textbbox((0, 0), ln, font=sub_font, stroke_width=stroke_w)[3] - draw.textbbox((0, 0), ln, font=sub_font, stroke_width=stroke_w)[1] for ln in lines]
        total_h = sum(heights) + line_gap * (len(lines) - 1)
        # 严控在 64.5%–70.8%（避开视频号 72% 听/弹 与 80.5% 作者提示）
        cur_y = int(round(h * 0.674 - total_h / 2))
        for ln, lh in zip(lines, heights):
            draw_centered_stroke(
                draw, w // 2, cur_y, ln, sub_font,
                fill=(248, 218, 86, 255),
                stroke_fill=(20, 14, 8, 255),
                stroke_width=stroke_w,
            )
            cur_y += lh + line_gap

    if disclaimer_lines:
        cur_y = int(round(h * 0.766))
        for ln in disclaimer_lines[:3]:
            th = draw_centered_stroke(
                draw, w // 2, cur_y, ln, disc_font,
                fill=(218, 210, 196, 200),
                stroke_fill=(14, 11, 8, 220),
                stroke_width=2,
            )
            cur_y += th + 5

    canvas.paste(ov, (0, 0), ov)


def draw_portrait_and_bio(
    canvas: Image.Image,
    entry: dict[str, Any],
    portrait_img: Image.Image,
    local_t: float,
) -> None:
    w = canvas.size[0]
    card_x, card_y, card_w, card_h = 52, 130, 340, 438
    # 肖像入场轻微上浮淡入
    p_in = ease_out_cubic(local_t / 0.45)
    dy = int(round((1.0 - p_in) * 18))

    # 肖像卡片 + 双层暗金边框
    card_rgba = portrait_img.convert("RGBA")
    # 卡片底部柔暗角 + 注释
    grad = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(card_h - 86, card_h):
        a = int(round(195 * ((y - (card_h - 86)) / 86.0) ** 1.3))
        gd.line([(0, y), (card_w, y)], fill=(12, 9, 6, a))
    card_rgba = Image.alpha_composite(card_rgba, grad)
    cd = ImageDraw.Draw(card_rgba)
    cap = str(entry.get("portrait_caption") or "")
    if cap:
        cd.text((14, card_h - 32), cap, font=load_font(18, serif=False), fill=(224, 212, 186, 230))
    is_top = entry.get("tier") in ("legend", "emperor")
    border_col = (248, 198, 96, 255) if is_top else (196, 162, 102, 235)
    cd.rectangle([0, 0, card_w - 1, card_h - 1], outline=border_col, width=4)
    cd.rectangle([7, 7, card_w - 8, card_h - 8], outline=(255, 236, 178, 110), width=1)
    canvas.paste(card_rgba, (card_x, card_y + dy), card_rgba)

    # 右侧：名次、大姓名、官职生卒、分级词条
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    rx = 424
    rank = int(entry.get("rank", 1))
    tier = str(entry.get("tier", "normal"))
    rank_col = (255, 118, 76, 255) if tier in ("legend", "emperor") else (242, 206, 116, 255)
    draw.text((rx, 134), f"No.{rank}", font=load_font(46, serif=True), fill=rank_col)

    # 右上身份角标
    badge_map = {
        "emperor": ("终极榜首", (196, 38, 28, 240), (255, 220, 120, 255)),
        "legend": ("破格殿堂", (176, 48, 30, 235), (255, 206, 112, 255)),
        "elite": ("核心争议", (156, 98, 28, 235), (248, 212, 128, 255)),
    }
    if tier in badge_map:
        btxt, bbg, bbd = badge_map[tier]
        bf = load_font(22, serif=False)
        bb = draw.textbbox((0, 0), btxt, font=bf)
        bw = (bb[2] - bb[0]) + 26
        bx = w - 52 - bw
        draw.rounded_rectangle([bx, 144, bx + bw, 182], radius=8, fill=bbg, outline=bbd, width=2)
        draw.text((bx + 13, 149), btxt, font=bf, fill=(255, 246, 220, 255))

    # 巨幅姓名 + 官职生卒
    draw.text((rx, 180), str(entry.get("name", "")), font=load_font(68, serif=True), fill=(248, 240, 224, 255))
    sub_meta = f"{entry.get('title', '')}   {entry.get('lifespan', '')}".strip()
    draw.text((rx, 268), sub_meta, font=load_font(23, serif=False), fill=(214, 196, 162, 240))
    draw.line([(rx, 306), (w - 52, 306)], fill=(196, 162, 102, 90), width=1)

    # 词条区域（2列×3行，逐个延迟弹出）
    draw.text((rx, 318), "词条", font=load_font(21, serif=False), fill=(178, 158, 124, 220))
    tags = entry.get("tags") or []
    chip_w, chip_h, gap_x, gap_y = 290, 54, 18, 13
    tf = load_font(24, serif=False)
    for i, tg in enumerate(tags[:6]):
        appear = ease_out_cubic((local_t - (0.35 + i * 0.16)) / 0.28)
        if appear <= 0.02:
            continue
        row, col = divmod(i, 2)
        tx = rx + col * (chip_w + gap_x)
        ty = 352 + row * (chip_h + gap_y) + int(round((1.0 - appear) * 14))
        bg, bd, fg = TAG_STYLE.get(str(tg.get("level", "gold")), TAG_STYLE["gold"])
        bg_a = (*bg[:3], int(round(bg[3] * appear)))
        bd_a = (*bd[:3], int(round(bd[3] * appear)))
        fg_a = (*fg, int(round(255 * appear)))
        draw.rounded_rectangle([tx, ty, tx + chip_w, ty + chip_h], radius=10, fill=bg_a, outline=bd_a, width=2)
        txt = str(tg.get("text", ""))
        bb = draw.textbbox((0, 0), txt, font=tf)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.text((tx + (chip_w - tw) // 2, ty + (chip_h - th) // 2 - 2), txt, font=tf, fill=fg_a)

    canvas.paste(ov, (0, 0), ov)


def draw_radar_chart(
    canvas: Image.Image,
    axes: list[str],
    stats: dict[str, str],
    overall: str,
    tier: str,
    local_t: float,
) -> None:
    w, h = canvas.size
    cx, cy = w // 2, 810
    max_r = 154.0
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    angles = [-math.pi / 2 + i * (math.tau / 6.0) for i in range(6)]
    # 6 层同心六边形网格
    ring_ratios = [0.22, 0.40, 0.56, 0.72, 0.86, 1.00]
    ring_labels = ["D", "C", "B", "A", "S", "SSS"]
    f_tick = load_font(15, serif=False)
    for idx, rr in enumerate(ring_ratios):
        pts = [(cx + max_r * rr * math.cos(a), cy + max_r * rr * math.sin(a)) for a in angles]
        col = (218, 184, 116, 130) if idx == len(ring_ratios) - 1 else (182, 152, 102, 72)
        draw.polygon(pts, outline=col, width=2 if idx == len(ring_ratios) - 1 else 1)
        draw.text((cx + 6, int(cy - max_r * rr) - 9), ring_labels[idx], font=f_tick, fill=(182, 162, 126, 145))

    for a in angles:
        draw.line([(cx, cy), (cx + max_r * math.cos(a), cy + max_r * math.sin(a))], fill=(182, 152, 102, 76), width=1)

    # 雷达多边形弹性展开
    grow = ease_out_cubic(local_t / 0.95)
    has_ex = any(is_ex_grade(stats.get(ax, "B")) for ax in axes)
    poly_pts = []
    for ax, a in zip(axes, angles):
        sc = grade_score(stats.get(ax, "B")) * grow
        # EX 破格轻微呼吸脉冲
        if is_ex_grade(stats.get(ax, "B")) and local_t > 0.95:
            sc += 0.022 * math.sin(local_t * 7.5 + a)
        poly_pts.append((cx + max_r * sc * math.cos(a), cy + max_r * sc * math.sin(a)))

    if has_ex or tier in ("legend", "emperor"):
        # 破格火焰发光外层
        glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow_layer)
        gd.polygon(poly_pts, fill=(216, 48, 28, 128), outline=(255, 168, 72, 240), width=7)
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=9))
        ov = Image.alpha_composite(ov, glow_layer)
        draw = ImageDraw.Draw(ov)
        draw.polygon(poly_pts, fill=(196, 44, 28, 138), outline=(255, 198, 96, 255), width=4)
    elif tier == "elite":
        draw.polygon(poly_pts, fill=(208, 124, 34, 125), outline=(252, 196, 92, 245), width=4)
    else:
        draw.polygon(poly_pts, fill=(84, 166, 152, 120), outline=(146, 224, 206, 245), width=3)

    # 顶点高光与 EX 星芒火花
    for (px, py), ax in zip(poly_pts, axes):
        g = stats.get(ax, "B")
        if is_ex_grade(g) and grow > 0.85:
            pulse = 1.0 + 0.18 * math.sin(local_t * 9.0 + px * 0.05)
            sr = 18 * pulse
            draw.line([(px - sr, py), (px + sr, py)], fill=(255, 242, 186, 245), width=3)
            draw.line([(px, py - sr), (px, py + sr)], fill=(255, 242, 186, 245), width=3)
            draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(255, 246, 212, 255), outline=(255, 102, 54, 255), width=2)
        else:
            r = 5
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 244, 214, 245))

    # 六轴标签与破格徽章
    f_ax = load_font(25, serif=False)
    f_gr = load_font(34, serif=True)
    f_ex = load_font(17, serif=False)
    label_offsets = [
        (0, -212),    # 统帅（顶）
        (238, -104),  # 谋略（右上）
        (238, 80),    # 武勇（右下）
        (0, 184),     # 忠义（底）
        (-238, 80),   # 战绩（左下）
        (-238, -104), # 传奇（左上）
    ]
    for ax, (ox, oy) in zip(axes, label_offsets):
        lx, ly = cx + ox, cy + oy
        g = str(stats.get(ax, "B"))
        gc = grade_color(g)
        draw_centered_stroke(draw, lx, ly - 18, ax, f_ax, (230, 216, 190, 245), (18, 13, 8, 220), 2)
        draw_centered_stroke(draw, lx, ly + 12, g, f_gr, (*gc, 255), (24, 12, 8, 240), 3)
        if is_ex_grade(g):
            draw.rounded_rectangle([lx - 26, ly + 52, lx + 26, ly + 74], radius=5, fill=(186, 36, 24, 245), outline=(255, 206, 112, 255), width=1)
            draw.text((lx, ly + 63), "破格", font=f_ex, fill=(255, 244, 214, 255), anchor="mm")

    # 右下角圆形印章「总评」砸入动画
    stamp_t = (local_t - 1.05) / 0.35
    if stamp_t > 0.0:
        sp = ease_out_back(min(1.0, stamp_t))
        scx, scy = 928, 962
        sr = int(round(62 * min(1.12, max(0.25, sp))))
        scol = (224, 62, 46, 235) if tier in ("legend", "emperor") else (218, 174, 92, 230)
        draw.ellipse([scx - sr, scy - sr, scx + sr, scy + sr], fill=(28, 16, 12, 180), outline=scol, width=4)
        draw.ellipse([scx - sr + 7, scy - sr + 7, scx + sr - 7, scy + sr - 7], outline=scol, width=2)
        if sp > 0.65:
            draw.text((scx, scy - 22), "总评", font=load_font(18, serif=False), fill=scol, anchor="mm")
            draw.text((scx, scy + 12), overall, font=load_font(34, serif=True), fill=(255, 234, 176, 255), anchor="mm")

    canvas.paste(ov, (0, 0), ov)


def draw_stat_bars(
    canvas: Image.Image,
    axes: list[str],
    stats: dict[str, str],
    local_t: float,
) -> None:
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    f_lb = load_font(23, serif=False)
    f_gd = load_font(24, serif=True)
    bar_prog = ease_out_cubic((local_t - 0.15) / 0.85)

    for i, ax in enumerate(axes):
        col = 0 if i < 3 else 1
        row = i % 3
        bx = 56 if col == 0 else 564
        by = 1104 + row * 38
        g = str(stats.get(ax, "B"))
        sc = min(1.06, grade_score(g)) * bar_prog
        draw.text((bx, by), ax, font=f_lb, fill=(214, 198, 168, 235))
        tx0, tx1 = bx + 66, bx + 344
        ty0, ty1 = by + 9, by + 23
        draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=6, fill=(44, 34, 24, 215), outline=(142, 118, 82, 120), width=1)
        fill_w = max(8, int(round((tx1 - tx0) * min(1.03, sc))))
        bar_col = (232, 66, 42, 255) if is_ex_grade(g) else (*grade_color(g), 245)
        draw.rounded_rectangle([tx0, ty0, min(tx1 + 8, tx0 + fill_w), ty1], radius=6, fill=bar_col)
        if is_ex_grade(g) and bar_prog > 0.85:
            tip_x = min(tx1 + 8, tx0 + fill_w)
            draw.ellipse([tip_x - 7, ty0 - 3, tip_x + 7, ty1 + 3], fill=(255, 224, 122, 235))
        draw.text((tx1 + 24, by - 1), g, font=f_gd, fill=(*grade_color(g), 255))

    canvas.paste(ov, (0, 0), ov)


def draw_opening_frame(
    w: int,
    h: int,
    brand: str,
    series_tag: str,
    opening: dict[str, Any],
    caption: str,
    disclaimer_lines: list[str],
    local_t: float,
) -> Image.Image:
    canvas = build_parchment_bg(w, h, burst=True).copy()
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    draw_header(draw, w, brand, series_tag)

    # 烈焰光刃横斩视觉锚点
    slash_p = ease_out_cubic(local_t / 0.55)
    sw = int(round((w - 120) * slash_p))
    sx0 = (w - sw) // 2
    sy = 472
    draw.polygon([(sx0, sy), (w // 2, sy - 16), (sx0 + sw, sy), (w // 2, sy + 16)], fill=(246, 148, 52, 210))
    draw.polygon([(sx0 + 40, sy), (w // 2, sy - 6), (sx0 + sw - 40, sy), (w // 2, sy + 6)], fill=(255, 238, 178, 245))

    draw_centered_stroke(draw, w // 2, 260, str(opening.get("headline", "")), load_font(94, serif=True), (252, 222, 118, 255), (42, 18, 8, 255), 6)
    draw_centered_stroke(draw, w // 2, 384, str(opening.get("subheadline", "")), load_font(44, serif=True), (255, 244, 224, 255), (32, 16, 8, 255), 4)

    # 三条评论区灵魂拷问逐条浮现
    bullets = opening.get("bullets") or []
    bf = load_font(32, serif=False)
    for i, b in enumerate(bullets[:3]):
        ap = ease_out_cubic((local_t - (0.55 + i * 0.45)) / 0.40)
        if ap <= 0.02:
            continue
        by = 560 + i * 114 + int(round((1.0 - ap) * 20))
        draw.rounded_rectangle([74, by, w - 74, by + 84], radius=14, fill=(38, 26, 18, int(220 * ap)), outline=(228, 176, 88, int(215 * ap)), width=2)
        draw.text((w // 2, by + 42), f"热评质疑 {i + 1}   {b}", font=bf, fill=(250, 238, 208, int(255 * ap)), anchor="mm")

    canvas.paste(ov, (0, 0), ov)
    draw_subtitles_and_disclaimer(canvas, caption, disclaimer_lines)
    return canvas


def draw_quote_interlude(
    w: int,
    h: int,
    brand: str,
    series_tag: str,
    interlude: dict[str, Any],
    caption: str,
    disclaimer_lines: list[str],
    local_t: float,
) -> Image.Image:
    # 极暗黑金底 + 水波金环 + 发光毛笔名言过场
    canvas = Image.new("RGB", (w, h), (14, 11, 8))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    draw_header(draw, w, brand, series_tag)

    # 底部金水波涟漪
    rcx, rcy = w // 2, 855
    for k in range(5):
        phase = (local_t * 0.65 + k * 0.2) % 1.0
        rx = int(round(120 + phase * 410))
        ry = int(round(rx * 0.28))
        alpha = int(round(150 * (1.0 - phase)))
        draw.ellipse([rcx - rx, rcy - ry, rcx + rx, rcy + ry], outline=(232, 184, 92, alpha), width=3)

    # 发光毛笔名言
    q_lines = interlude.get("quote") or []
    qf = load_font(76, serif=True)
    y0 = 330
    for i, ql in enumerate(q_lines):
        ap = ease_out_cubic((local_t - i * 0.28) / 0.45)
        if ap <= 0.02:
            continue
        draw_centered_stroke(
            draw, w // 2, y0 + i * 110, ql, qf,
            (252, 224, 134, int(255 * ap)),
            (132, 78, 22, int(220 * ap)),
            4,
        )
    author = str(interlude.get("author") or "")
    if author:
        draw.text((w - 110, y0 + len(q_lines) * 110 + 18), author, font=load_font(28, serif=True), fill=(214, 186, 136, 230), anchor="ra")

    # 履历里程碑逐行点亮
    mf = load_font(30, serif=False)
    for i, ms in enumerate(interlude.get("milestones") or []):
        ap = ease_out_cubic((local_t - (0.55 + i * 0.35)) / 0.35)
        if ap <= 0.02:
            continue
        draw_centered_stroke(
            draw, w // 2, 748 + i * 68, ms, mf,
            (248, 236, 206, int(255 * ap)),
            (20, 14, 8, int(230 * ap)),
            2,
        )

    canvas.paste(ov, (0, 0), ov)
    draw_subtitles_and_disclaimer(canvas, caption, disclaimer_lines)
    return canvas


def draw_closing_leaderboard(
    w: int,
    h: int,
    brand: str,
    series_tag: str,
    closing: dict[str, Any],
    entries: list[dict[str, Any]],
    caption: str,
    disclaimer_lines: list[str],
    local_t: float,
) -> Image.Image:
    canvas = build_parchment_bg(w, h, burst=True).copy()
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    draw_header(draw, w, brand, series_tag)

    draw_centered_stroke(draw, w // 2, 140, str(closing.get("headline", "")), load_font(62, serif=True), (252, 222, 122, 255), (34, 16, 8, 255), 4)
    # 按 No.1 -> No.11 紧凑展示完整榜单（y=230..1180）
    ordered = sorted(entries, key=lambda x: int(x.get("rank", 99)))
    f_rk = load_font(28, serif=True)
    f_nm = load_font(30, serif=True)
    f_ov = load_font(28, serif=True)
    f_tg = load_font(22, serif=False)
    for idx, e in enumerate(ordered[:11]):
        ap = ease_out_cubic((local_t - idx * 0.09) / 0.30)
        if ap <= 0.02:
            continue
        ry = 232 + idx * 86
        rk = int(e["rank"])
        is_hl = rk in (1, 2, 3, 5)
        bg = (132, 36, 26, int(195 * ap)) if rk <= 3 else ((118, 82, 28, int(185 * ap)) if rk == 5 else (44, 34, 24, int(185 * ap)))
        bd = (248, 202, 108, int(230 * ap)) if is_hl else (162, 134, 88, int(145 * ap))
        draw.rounded_rectangle([62, ry, w - 62, ry + 72], radius=12, fill=bg, outline=bd, width=2)
        draw.text((92, ry + 36), f"No.{rk:02d}", font=f_rk, fill=(252, 212, 118, int(255 * ap)), anchor="lm")
        draw.text((206, ry + 36), e["name"], font=f_nm, fill=(252, 246, 232, int(255 * ap)), anchor="lm")
        first_tag = (e.get("tags") or [{}])[0].get("text", "")
        draw.text((346, ry + 36), first_tag, font=f_tg, fill=(224, 212, 186, int(235 * ap)), anchor="lm")
        draw.text((w - 94, ry + 36), f"总评 {e['overall']}", font=f_ov, fill=(255, 224, 128, int(255 * ap)), anchor="rm")

    canvas.paste(ov, (0, 0), ov)
    draw_subtitles_and_disclaimer(canvas, caption, disclaimer_lines)
    return canvas
