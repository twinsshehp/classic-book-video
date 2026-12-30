"""暗金古籍羊皮纸底纹、色板、评级映射与字体工具模块。"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# 评级 -> 雷达半径比例（>1.0 触发 EX 破格火焰冲出外框）
GRADE_SCORE: dict[str, float] = {
    "D-": 0.14, "D": 0.18, "D+": 0.23,
    "C-": 0.28, "C": 0.34, "C+": 0.40,
    "B-": 0.46, "B": 0.52, "B+": 0.58,
    "A-": 0.64, "A": 0.70, "A+": 0.76,
    "S-": 0.81, "S": 0.85, "S+": 0.89,
    "SS-": 0.92, "SS": 0.95, "SS+": 0.98,
    "SSS-": 1.00, "SSS": 1.02,
    "EX": 1.13, "EX+": 1.21,
}

# 评级文字主色
GRADE_COLOR: dict[str, tuple[int, int, int]] = {
    "EX+": (255, 112, 82),
    "EX": (255, 126, 86),
    "SSS": (252, 166, 86),
    "SSS-": (248, 174, 96),
    "SS+": (246, 198, 102),
    "SS": (242, 196, 106),
    "SS-": (236, 192, 112),
    "S+": (232, 198, 120),
    "S": (222, 194, 128),
    "S-": (210, 192, 136),
    "A+": (168, 212, 162),
    "A": (156, 204, 158),
    "A-": (146, 194, 154),
    "B+": (136, 188, 212),
    "B": (126, 178, 204),
    "B-": (118, 168, 196),
    "C+": (146, 194, 148),
    "C": (136, 182, 142),
    "D": (162, 154, 142),
}

# 词条分级样式：(背景RGBA, 边框RGBA, 文字RGB)
TAG_STYLE: dict[str, tuple[tuple[int, int, int, int], tuple[int, int, int, int], tuple[int, int, int]]] = {
    "ex": ((178, 36, 26, 238), (255, 214, 112, 255), (255, 245, 214)),
    "red": ((158, 46, 34, 228), (235, 146, 98, 235), (255, 240, 224)),
    "gold": ((142, 102, 34, 225), (238, 198, 112, 235), (255, 246, 216)),
    "purple": ((78, 56, 116, 225), (176, 152, 226, 220), (242, 236, 255)),
    "flaw": ((62, 56, 48, 225), (132, 122, 108, 190), (206, 198, 184)),
}

CALLIGRAPHY_FONTS = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
BODY_FONTS = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
]


@lru_cache(maxsize=64)
def load_font(size: int, serif: bool = False) -> ImageFont.FreeTypeFont:
    candidates = CALLIGRAPHY_FONTS if serif else BODY_FONTS
    for fp in candidates:
        if Path(fp).is_file():
            try:
                idx = 1 if (fp.endswith("Songti.ttc") and serif) else 0
                return ImageFont.truetype(fp, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(fp, size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def grade_score(grade: str) -> float:
    return GRADE_SCORE.get(str(grade).strip().upper(), 0.5)


def is_ex_grade(grade: str) -> bool:
    return str(grade).strip().upper().startswith("EX")


def grade_color(grade: str) -> tuple[int, int, int]:
    return GRADE_COLOR.get(str(grade).strip().upper(), (222, 198, 144))


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


@lru_cache(maxsize=6)
def build_parchment_bg(w: int, h: int, burst: bool = False) -> Image.Image:
    """生成暗金古籍羊皮纸底图（带自然云斑纹理、柔暗角与可选帝王放射金光）。"""
    rng = np.random.default_rng(20261220 if not burst else 20261221)
    # 低频斑驳纸纹（在 1/8 分辨率生成后双线性上采样，既有古纸云斑又极快）
    lw, lh = max(16, w // 8), max(16, h // 8)
    noise_low = rng.normal(0.0, 1.0, (lh, lw)).astype(np.float32)
    n_img = Image.fromarray(np.clip((noise_low * 36 + 128), 0, 255).astype(np.uint8))
    n_img = n_img.filter(ImageFilter.GaussianBlur(radius=4.5)).resize((w, h), Image.Resampling.BILINEAR)
    tex = (np.asarray(n_img, dtype=np.float32) - 128.0) / 128.0

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.44) / (h * 0.56)
    dist = np.sqrt(nx * nx * 0.95 + ny * ny)
    vig = np.clip(1.0 - 0.52 * (dist ** 1.7), 0.34, 1.05)

    # 暗青铜暖羊皮基底色
    base_r = (78.0 if burst else 66.0) * vig + tex * 14.0
    base_g = (58.0 if burst else 52.0) * vig + tex * 11.0
    base_b = (33.0 if burst else 31.0) * vig + tex * 7.0

    if burst:
        # 帝王/破格放射光束（绕雷达中心 0.50, 0.44）
        ang = np.arctan2(yy - h * 0.44, xx - w * 0.50)
        rays = (0.5 + 0.5 * np.cos(ang * 16.0)) ** 2.2
        glow = np.exp(-dist * 1.15)
        ray_add = rays * glow * 42.0 + glow * 26.0
        base_r += ray_add * 1.15
        base_g += ray_add * 0.72
        base_b += ray_add * 0.25

    # 底部 80% 以下略压暗，给平台底层 UI 干净托底
    bottom_fade = np.clip((yy / h - 0.76) / 0.24, 0.0, 1.0)
    dark_mul = 1.0 - 0.36 * bottom_fade
    rgb = np.stack([
        np.clip(base_r * dark_mul, 8, 255),
        np.clip(base_g * dark_mul, 6, 255),
        np.clip(base_b * dark_mul, 4, 255),
    ], axis=-1).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def prepare_portrait_card(
    img_path: Path,
    card_w: int,
    card_h: int,
    crop_spec: list[float] | None = None,
) -> Image.Image:
    """按人物焦点 crop_spec=[cx, cy, zoom] 将源图精裁为 3:4 卡片肖像。"""
    if not img_path.is_file():
        # 占位暗金英雄剪影（仅用于 --preview-only 尚未跑图前的视觉布局自检）
        ph = Image.new("RGB", (card_w, card_h), (44, 34, 24))
        d = ImageDraw.Draw(ph)
        d.rectangle([8, 8, card_w - 9, card_h - 9], outline=(168, 134, 78), width=2)
        f = load_font(28, serif=True)
        d.text((card_w // 2, card_h // 2), "待放入工笔肖像", fill=(210, 182, 128), font=f, anchor="mm")
        return ph

    raw = Image.open(img_path).convert("RGB")
    sw, sh = raw.size
    cx, cy, zoom = (0.5, 0.42, 1.05) if not crop_spec else (
        float(crop_spec[0]), float(crop_spec[1]), max(1.0, float(crop_spec[2]))
    )
    target_ratio = card_w / card_h
    if sw / sh > target_ratio:
        base_h = sh
        base_w = sh * target_ratio
    else:
        base_w = sw
        base_h = sw / target_ratio
    cw = base_w / zoom
    ch = base_h / zoom
    x0 = max(0.0, min(sw - cw, sw * cx - cw / 2.0))
    y0 = max(0.0, min(sh - ch, sh * cy - ch / 2.0))
    cropped = raw.crop((int(round(x0)), int(round(y0)), int(round(x0 + cw)), int(round(y0 + ch))))
    return cropped.resize((card_w, card_h), Image.Resampling.LANCZOS)
