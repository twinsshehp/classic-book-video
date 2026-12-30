"""方案B：全屏 2K 工笔古画动势运镜 + 出场前 4.8s 轻量磨砂雷达词条浮窗绘制模块。"""
from __future__ import annotations

import math
from typing import Any
from PIL import Image, ImageDraw, ImageFilter

from .theme import (
    TAG_STYLE,
    ease_out_back,
    ease_out_cubic,
    grade_color,
    grade_score,
    is_ex_grade,
    load_font,
)
from .widgets import draw_centered_stroke


def draw_top_nameplate(
    canvas: Image.Image,
    entry: dict[str, Any],
    series_tag: str,
    local_t: float,
) -> None:
    """全程极简顶部暗金名牌（不遮人物面部，保持全屏古画呼吸感）。"""
    w = canvas.size[0]
    ap = ease_out_cubic(local_t / 0.45)
    ov = Image.new("RGBA", (w, 160), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    # 顶部柔暗角条，保证在浅米黄宣纸天际线上依然清晰利落
    for y in range(152):
        a = int(round(172 * ((1.0 - y / 152.0) ** 1.45) * ap))
        draw.line([(0, y), (w, y)], fill=(16, 11, 7, a))

    tier = str(entry.get("tier", "normal"))
    rank = int(entry.get("rank", 1))
    name = str(entry.get("name", ""))
    title = str(entry.get("title", ""))
    overall = str(entry.get("overall", "S"))
    rank_col = (255, 132, 86, int(255 * ap)) if tier in ("legend", "emperor") else (250, 216, 112, int(255 * ap))
    st_dark = (18, 12, 8, int(235 * ap))

    # 左侧：No.X + 姓名 + 官职（加细暗描边，浅底清晰锐利）
    draw.text((48, 42), f"No.{rank}", font=load_font(44, serif=True), fill=rank_col, stroke_width=3, stroke_fill=st_dark)
    draw.text((174, 40), name, font=load_font(48, serif=True), fill=(254, 248, 236, int(255 * ap)), stroke_width=3, stroke_fill=st_dark)
    draw.text((176, 98), title, font=load_font(22, serif=False), fill=(242, 228, 198, int(245 * ap)), stroke_width=2, stroke_fill=st_dark)

    # 右侧：小巧总评徽章 + 栏目小字
    badge_bg = (182, 42, 28, int(232 * ap)) if tier in ("legend", "emperor") else (42, 31, 20, int(220 * ap))
    badge_bd = (255, 212, 112, int(248 * ap)) if tier in ("legend", "emperor") else (224, 188, 112, int(235 * ap))
    bx1 = w - 48
    bx0 = bx1 - 168
    draw.rounded_rectangle([bx0, 44, bx1, 96], radius=10, fill=badge_bg, outline=badge_bd, width=2)
    draw.text(((bx0 + bx1) // 2, 70), f"总评 {overall}", font=load_font(26, serif=True), fill=(255, 244, 210, int(255 * ap)), anchor="mm")
    draw.text((bx1, 108), series_tag, font=load_font(19, serif=False), fill=(238, 224, 194, int(235 * ap)), anchor="ra", stroke_width=2, stroke_fill=st_dark)

    canvas.paste(ov, (0, 0), ov)


def draw_entrance_radar_hud(
    canvas: Image.Image,
    axes: list[str],
    entry: dict[str, Any],
    local_t: float,
    hold_end: float = 4.6,
    fade_dur: float = 0.65,
) -> None:
    """出场前 4.6 秒在画面中下部轻盈浮现半透明磨砂六维雷达 + 分级词条，随后丝滑淡出还给全屏工笔画。"""
    if local_t > hold_end + fade_dur:
        return
    in_p = ease_out_cubic((local_t - 0.18) / 0.42)
    if in_p <= 0.01:
        return
    out_p = 1.0 if local_t <= hold_end else max(0.0, 1.0 - (local_t - hold_end) / fade_dur)
    alpha_mul = in_p * out_p
    if alpha_mul <= 0.01:
        return

    w, h = canvas.size
    # 卡片紧贴 63% 字幕上方（y = 708..1116，高度 408px，完全不遮中上部人物面部、不碰 63% 字幕）
    px0, py0, px1, py1 = 44, 706, w - 44, 1114
    pw, ph = px1 - px0, py1 - py0
    slide_y = int(round((1.0 - in_p) * 26))

    # 截取底图做柔和毛玻璃模糊，透出工笔画墨色与肌理
    crop_box = (px0, py0 + slide_y, px1, min(h, py1 + slide_y))
    bg_slice = canvas.crop(crop_box).filter(ImageFilter.GaussianBlur(radius=10)).convert("RGBA")
    tint = Image.new("RGBA", bg_slice.size, (22, 16, 11, int(round(182 * alpha_mul))))
    frosted = Image.alpha_composite(bg_slice, tint)

    # 掩码圆角 + 暗金发丝边框
    mask = Image.new("L", bg_slice.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bg_slice.size[0] - 1, bg_slice.size[1] - 1], radius=22, fill=int(round(255 * alpha_mul)))
    canvas.paste(frosted, (px0, py0 + slide_y), mask)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    tier = str(entry.get("tier", "normal"))
    is_top = tier in ("legend", "emperor")
    bd_col = (252, 198, 98, int(235 * alpha_mul)) if is_top else (210, 174, 108, int(205 * alpha_mul))
    draw.rounded_rectangle([px0, py0 + slide_y, px1, py1 + slide_y], radius=22, outline=bd_col, width=2)

    # 左半区：精致动态六维雷达图（中心 x=278, y=910+slide_y, R=90，为 EX+ 破格留足安全边距）
    rcx, rcy = px0 + 236, py0 + slide_y + 204
    max_r = 90.0
    angles = [-math.pi / 2 + i * (math.tau / 6.0) for i in range(6)]
    for rr in (0.33, 0.66, 1.0):
        pts = [(rcx + max_r * rr * math.cos(a), rcy + max_r * rr * math.sin(a)) for a in angles]
        draw.polygon(pts, outline=(212, 178, 116, int((135 if rr == 1.0 else 75) * alpha_mul)), width=2 if rr == 1.0 else 1)
    for a in angles:
        draw.line([(rcx, rcy), (rcx + max_r * math.cos(a), rcy + max_r * math.sin(a))], fill=(202, 168, 108, int(75 * alpha_mul)), width=1)

    stats = entry.get("stats") or {}
    grow = ease_out_cubic((local_t - 0.25) / 0.85)
    has_ex = any(is_ex_grade(stats.get(ax, "B")) for ax in axes)
    poly_pts = []
    for ax, a in zip(axes, angles):
        sc = grade_score(stats.get(ax, "B")) * grow
        if is_ex_grade(stats.get(ax, "B")) and local_t > 1.05:
            sc += 0.025 * math.sin(local_t * 8.0 + a)
        poly_pts.append((rcx + max_r * sc * math.cos(a), rcy + max_r * sc * math.sin(a)))

    if has_ex or is_top:
        fill_c = (214, 52, 32, int(148 * alpha_mul))
        out_c = (255, 206, 102, int(255 * alpha_mul))
    elif tier == "elite":
        fill_c = (212, 132, 38, int(140 * alpha_mul))
        out_c = (255, 206, 104, int(245 * alpha_mul))
    else:
        fill_c = (78, 168, 152, int(136 * alpha_mul))
        out_c = (152, 232, 214, int(245 * alpha_mul))
    draw.polygon(poly_pts, fill=fill_c, outline=out_c, width=3)

    for (vx, vy), ax in zip(poly_pts, axes):
        if is_ex_grade(stats.get(ax, "B")) and grow > 0.85:
            sr = 13
            draw.line([(vx - sr, vy), (vx + sr, vy)], fill=(255, 242, 186, int(250 * alpha_mul)), width=2)
            draw.line([(vx, vy - sr), (vx, vy + sr)], fill=(255, 242, 186, int(250 * alpha_mul)), width=2)
            draw.ellipse([vx - 5, vy - 5, vx + 5, vy + 5], fill=(255, 246, 214, int(255 * alpha_mul)), outline=(255, 96, 48, int(255 * alpha_mul)), width=2)
        else:
            draw.ellipse([vx - 4, vy - 4, vx + 4, vy + 4], fill=(255, 244, 214, int(245 * alpha_mul)))

    f_ax = load_font(20, serif=False)
    f_gr = load_font(23, serif=True)
    offsets = [(0, -142), (160, -68), (160, 58), (0, 144), (-160, 58), (-160, -68)]
    for ax, (ox, oy) in zip(axes, offsets):
        lx, ly = rcx + ox, rcy + oy
        g = str(stats.get(ax, "B"))
        gc = grade_color(g)
        draw.text((lx, ly - 10), ax, font=f_ax, fill=(236, 224, 198, int(240 * alpha_mul)), anchor="mm")
        tag_str = f"{g}破格" if is_ex_grade(g) else g
        draw.text((lx, ly + 15), tag_str, font=f_gr, fill=(*gc, int(255 * alpha_mul)), anchor="mm")

    # 竖向分隔发丝线
    sep_x = px0 + 468
    draw.line([(sep_x, py0 + slide_y + 28), (sep_x, py1 + slide_y - 28)], fill=(210, 174, 108, int(95 * alpha_mul)), width=1)

    # 右半区：关键人物词条（2列×3行）+ 破格印章
    tx_base = sep_x + 24
    draw.text((tx_base, py0 + slide_y + 26), "人物词条与争议", font=load_font(22, serif=False), fill=(216, 194, 152, int(230 * alpha_mul)))
    tags = entry.get("tags") or []
    cw, ch, gx, gy = 222, 52, 14, 14
    tf = load_font(22, serif=False)
    for i, tg in enumerate(tags[:6]):
        tap = ease_out_cubic((local_t - (0.35 + i * 0.14)) / 0.25) * alpha_mul
        if tap <= 0.02:
            continue
        r, c = divmod(i, 2)
        cx0 = tx_base + c * (cw + gx)
        cy0 = py0 + slide_y + 68 + r * (ch + gy)
        bg, bd, fg = TAG_STYLE.get(str(tg.get("level", "gold")), TAG_STYLE["gold"])
        draw.rounded_rectangle(
            [cx0, cy0, cx0 + cw, cy0 + ch], radius=9,
            fill=(*bg[:3], int(bg[3] * tap)), outline=(*bd[:3], int(bd[3] * tap)), width=2,
        )
        draw.text((cx0 + cw // 2, cy0 + ch // 2), str(tg.get("text", "")), font=tf, fill=(*fg, int(255 * tap)), anchor="mm")

    # 底部一句话核心判语
    hl = (entry.get("highlights") or [""])[0]
    if hl:
        if len(hl) > 22:
            hl = hl[:21].rstrip("，、 ") + "…"
        draw.text((tx_base, py1 + slide_y - 46), hl, font=load_font(20, serif=False), fill=(238, 224, 194, int(230 * alpha_mul)))

    # 小印章砸入右下角
    stamp_t = (local_t - 0.95) / 0.32
    if stamp_t > 0.0:
        sp = ease_out_back(min(1.0, stamp_t))
        scx, scy = px1 - 56, py0 + slide_y + 42
        sr = int(round(28 * min(1.1, max(0.3, sp))))
        scol = (232, 68, 48, int(235 * alpha_mul)) if is_top else (228, 184, 102, int(225 * alpha_mul))
        draw.ellipse([scx - sr, scy - sr, scx + sr, scy + sr], fill=(28, 16, 12, int(190 * alpha_mul)), outline=scol, width=3)
        if sp > 0.65:
            draw.text((scx, scy), str(entry.get("overall", "")), font=load_font(20, serif=True), fill=(255, 236, 178, int(255 * alpha_mul)), anchor="mm")

    canvas.paste(ov, (0, 0), ov)


def draw_opening_gongbi_overlay(
    frame: Image.Image,
    brand: str,
    series_tag: str,
    opening: dict[str, Any],
    local_t: float,
) -> Image.Image:
    """开场：全屏 2K 五人终极对峙群像慢推 + 顶部暗金光幕与三条热评质疑。"""
    w, h = frame.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    # 上半区柔和暗金压暗，突出标题与热评卡，下半区透出五位武将群像
    for y in range(int(h * 0.56)):
        a = int(round(192 * (1.0 - (y / (h * 0.56)) ** 1.45)))
        draw.line([(0, y), (w, y)], fill=(18, 12, 8, a))

    draw.text((52, 54), f"◆ {brand}", font=load_font(26, serif=True), fill=(246, 214, 134, 240))
    draw.text((w - 52, 56), series_tag, font=load_font(22, serif=False), fill=(214, 194, 158, 225), anchor="ra")

    draw_centered_stroke(draw, w // 2, 132, str(opening.get("headline", "")), load_font(86, serif=True), (252, 220, 112, 255), (42, 18, 8, 255), 6)
    draw_centered_stroke(draw, w // 2, 244, str(opening.get("subheadline", "")), load_font(40, serif=True), (255, 246, 226, 255), (28, 14, 8, 255), 4)

    bullets = opening.get("bullets") or []
    bf = load_font(29, serif=False)
    for i, b in enumerate(bullets[:3]):
        ap = ease_out_cubic((local_t - (0.45 + i * 0.45)) / 0.38)
        if ap <= 0.02:
            continue
        by = 326 + i * 86 + int(round((1.0 - ap) * 16))
        draw.rounded_rectangle([68, by, w - 68, by + 68], radius=12, fill=(24, 17, 11, int(205 * ap)), outline=(232, 182, 96, int(215 * ap)), width=2)
        draw.text((w // 2, by + 34), f"热评质疑 {i + 1}   {b}", font=bf, fill=(252, 240, 212, int(255 * ap)), anchor="mm")

    out = frame.convert("RGBA")
    out = Image.alpha_composite(out, ov).convert("RGB")
    return out


def draw_quote_gongbi_overlay(
    frame: Image.Image,
    series_tag: str,
    interlude: dict[str, Any],
    local_t: float,
) -> Image.Image:
    """前三破格殿堂过场：柔焦暗化工笔底图 + 水波金环 + 发光毛笔名言。"""
    w, h = frame.size
    dimmed = frame.filter(ImageFilter.GaussianBlur(radius=6)).convert("RGBA")
    veil = Image.new("RGBA", (w, h), (14, 10, 7, 198))
    base = Image.alpha_composite(dimmed, veil)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    draw.text((w // 2, 68), f"◆ {series_tag} · 破格殿堂 ◆", font=load_font(24, serif=False), fill=(224, 192, 132, 225), anchor="mm")

    # 顶部名言背后的极淡金环涟漪（不穿过下方生平事迹）
    rcx, rcy = w // 2, 415
    for k in range(3):
        phase = (local_t * 0.55 + k * 0.33) % 1.0
        rx = int(round(140 + phase * 320))
        ry = int(round(rx * 0.34))
        draw.ellipse([rcx - rx, rcy - ry, rcx + rx, rcy + ry], outline=(236, 188, 96, int(52 * (1.0 - phase))), width=2)

    q_lines = interlude.get("quote") or []
    qf = load_font(74, serif=True)
    y0 = 295
    for i, ql in enumerate(q_lines):
        ap = ease_out_cubic((local_t - i * 0.26) / 0.42)
        if ap > 0.02:
            draw_centered_stroke(draw, w // 2, y0 + i * 108, ql, qf, (254, 226, 134, int(255 * ap)), (118, 66, 18, int(230 * ap)), 4)
    author = str(interlude.get("author") or "")
    if author:
        draw.text((w - 104, y0 + len(q_lines) * 108 + 18), author, font=load_font(28, serif=True), fill=(224, 196, 144, 235), anchor="ra")

    milestones = interlude.get("milestones") or []
    if milestones:
        card_ap = ease_out_cubic((local_t - 0.35) / 0.35)
        if card_ap > 0.02:
            box_h = len(milestones) * 66 + 42
            by0 = 708
            draw.rounded_rectangle(
                [76, by0, w - 76, by0 + box_h], radius=16,
                fill=(24, 18, 13, int(196 * card_ap)),
                outline=(226, 182, 102, int(175 * card_ap)), width=2,
            )
        mf = load_font(28, serif=False)
        for i, ms in enumerate(milestones):
            ap = ease_out_cubic((local_t - (0.50 + i * 0.30)) / 0.35)
            if ap > 0.02:
                draw_centered_stroke(draw, w // 2, 738 + i * 66, ms, mf, (250, 238, 210, int(255 * ap)), (18, 12, 8, int(235 * ap)), 2)

    return Image.alpha_composite(base, ov).convert("RGB")


def draw_closing_gongbi_overlay(
    frame: Image.Image,
    closing: dict[str, Any],
    entries: list[dict[str, Any]],
    local_t: float,
) -> Image.Image:
    """终榜收尾：柔暗工笔五人群像底图 + 半透明磨砂 11 强终榜卡。"""
    w, h = frame.size
    dimmed = frame.filter(ImageFilter.GaussianBlur(radius=4)).convert("RGBA")
    veil = Image.new("RGBA", (w, h), (18, 13, 9, 178))
    base = Image.alpha_composite(dimmed, veil)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)

    draw_centered_stroke(draw, w // 2, 88, str(closing.get("headline", "")), load_font(58, serif=True), (252, 222, 120, 255), (34, 16, 8, 255), 4)
    ordered = sorted(entries, key=lambda x: int(x.get("rank", 99)))
    f_rk = load_font(26, serif=True)
    f_nm = load_font(28, serif=True)
    f_ov = load_font(26, serif=True)
    f_tg = load_font(21, serif=False)
    for idx, e in enumerate(ordered[:11]):
        ap = ease_out_cubic((local_t - idx * 0.08) / 0.28)
        if ap <= 0.02:
            continue
        ry = 178 + idx * 84
        rk = int(e["rank"])
        is_hl = rk <= 3
        bg = (146, 38, 26, int(208 * ap)) if rk <= 3 else (34, 26, 18, int(192 * ap))
        bd = (250, 206, 112, int(235 * ap)) if is_hl else (172, 144, 96, int(150 * ap))
        draw.rounded_rectangle([60, ry, w - 60, ry + 70], radius=12, fill=bg, outline=bd, width=2)
        draw.text((90, ry + 35), f"No.{rk:02d}", font=f_rk, fill=(252, 214, 120, int(255 * ap)), anchor="lm")
        draw.text((198, ry + 35), e["name"], font=f_nm, fill=(254, 248, 234, int(255 * ap)), anchor="lm")
        first_tag = (e.get("tags") or [{}])[0].get("text", "")
        draw.text((336, ry + 35), first_tag, font=f_tg, fill=(228, 216, 190, int(235 * ap)), anchor="lm")
        draw.text((w - 90, ry + 35), f"总评 {e['overall']}", font=f_ov, fill=(255, 224, 128, int(255 * ap)), anchor="rm")

    return Image.alpha_composite(base, ov).convert("RGB")
