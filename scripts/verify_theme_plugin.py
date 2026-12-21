#!/usr/bin/env python3
"""Automated verification and polished UI showcase preview generator for Gemini Starlight Theme."""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT
PREVIEWS_DIR = ROOT / "previews"

MAX_SVG_BYTES = 512 * 1024
MAX_RASTER_BYTES = 4 * 1024 * 1024
MAX_THEME_BYTES = 64 * 1024

# Antigravity official Home vertical fade mask stops:
# 100% at 0-12%, 60% at 35%, 25% at 55%, 7% at 72%, 0% at 85-100%
MASK_STOPS = [(0.00, 1.00), (0.12, 1.00), (0.35, 0.60), (0.55, 0.25), (0.72, 0.07), (0.85, 0.00), (1.00, 0.00)]

CANVAS_W = 1600
CANVAS_H = 900
BAR_H = 42
SIDEBAR_W = 248

CONVERSATION_ITEMS = [
    "动态壁纸帧率与大小优化",
    "羽化阅读栏对比度调优",
    "Antigravity 主题配色规范",
    "GitHub 仓库发布整理",
]


def load_font(candidates: Sequence[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def get_ui_fonts() -> Dict[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]:
    reg_candidates = ("msyh.ttc", "simhei.ttf", "segoeui.ttf", "arial.ttf")
    bold_candidates = ("msyhbd.ttc", "msyh.ttc", "segoeuib.ttf", "arial.ttf")
    mono_candidates = ("consola.ttf", "cour.ttf", "arial.ttf")
    return {
        "title": load_font(bold_candidates, 14),
        "ui_lg": load_font(reg_candidates, 17),
        "ui_lg_bold": load_font(bold_candidates, 22),
        "ui_md": load_font(reg_candidates, 15),
        "ui_md_bold": load_font(bold_candidates, 15),
        "ui_sm": load_font(reg_candidates, 13),
        "ui_sm_bold": load_font(bold_candidates, 13),
        "ui_xs": load_font(reg_candidates, 12),
        "code": load_font(mono_candidates, 14),
    }


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: Tuple[int, int, int, int],
) -> None:
    x0, y0, x1, y1 = box
    bb = draw.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    tx = x0 + (x1 - x0 - tw) / 2.0 - bb[0]
    ty = y0 + (y1 - y0 - th) / 2.0 - bb[1]
    draw.text((tx, ty), text, fill=fill, font=font)


def draw_vcentered_text(
    draw: ImageDraw.ImageDraw,
    x: int,
    y0: int,
    y1: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: Tuple[int, int, int, int],
) -> None:
    bb = draw.textbbox((0, 0), text, font=font)
    th = bb[3] - bb[1]
    ty = y0 + (y1 - y0 - th) / 2.0 - bb[1]
    draw.text((x, ty), text, fill=fill, font=font)


def draw_window_controls(draw: ImageDraw.ImageDraw, vw: int, bar_h: int, fg_rgb: Tuple[int, int, int]) -> None:
    stroke = (*fg_rgb, 175)
    cy = bar_h // 2
    # Minimize
    mx = vw - 118
    draw.line([(mx, cy), (mx + 12, cy)], fill=stroke, width=2)
    # Maximize
    rx = vw - 76
    draw.rectangle([rx, cy - 5, rx + 10, cy + 5], outline=stroke, width=1)
    # Close
    cx = vw - 36
    draw.line([(cx, cy - 5), (cx + 10, cy + 5)], fill=stroke, width=2)
    draw.line([(cx, cy + 5), (cx + 10, cy - 5)], fill=stroke, width=2)


def draw_plus_icon(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    half: int,
    color: Tuple[int, int, int, int],
) -> None:
    draw.line([(cx - half, cy), (cx + half, cy)], fill=color, width=2)
    draw.line([(cx, cy - half), (cx, cy + half)], fill=color, width=2)


def draw_send_button(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    prim_rgb: Tuple[int, int, int],
    pfg_rgb: Tuple[int, int, int],
) -> None:
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(*prim_rgb, 255))
    arrow_color = (*pfg_rgb, 255)
    stem_top = cy - 7
    stem_bot = cy + 7
    draw.line([(cx, stem_top), (cx, stem_bot)], fill=arrow_color, width=2)
    draw.line([(cx - 5, stem_top + 5), (cx, stem_top)], fill=arrow_color, width=2)
    draw.line([(cx + 5, stem_top + 5), (cx, stem_top)], fill=arrow_color, width=2)


def parse_hex(h: str) -> Tuple[int, int, int, float]:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 1.0
    if len(s) == 8:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), int(s[6:8], 16) / 255.0
    raise ValueError(f"Invalid hex color: {h}")


def composite(fg: Tuple[int, int, int, float], bg: Tuple[int, int, int, float]) -> Tuple[int, int, int, float]:
    a = fg[3]
    return (
        int(round(fg[0] * a + bg[0] * (1.0 - a))),
        int(round(fg[1] * a + bg[1] * (1.0 - a))),
        int(round(fg[2] * a + bg[2] * (1.0 - a))),
        1.0,
    )


def rel_lum(c: Tuple[int, int, int, float]) -> float:
    def lin(v: int) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def contrast(fg: Tuple[int, int, int, float], bg: Tuple[int, int, int, float]) -> float:
    eff = composite(fg, bg) if fg[3] < 1.0 else fg
    l1, l2 = rel_lum(eff), rel_lum(bg)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


def make_vertical_mask(height: int) -> np.ndarray:
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)
    xs = [s[0] for s in MASK_STOPS]
    ys = [s[1] for s in MASK_STOPS]
    return np.interp(y, xs, ys)[:, None, None]


def object_cover(img: Image.Image, target_w: int, target_h: int) -> np.ndarray:
    sw, sh = img.size
    scale = max(target_w / sw, target_h / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - target_w) // 2
    y0 = (nh - target_h) // 2
    cropped = resized.crop((x0, y0, x0 + target_w, y0 + target_h)).convert("RGB")
    return np.array(cropped, dtype=np.float32)


def draw_app_chrome(
    draw: ImageDraw.ImageDraw,
    fonts: Dict[str, ImageFont.FreeTypeFont | ImageFont.ImageFont],
    label: str,
    mode: str,
    seeds: Dict[str, str],
    active_idx: int = 0,
) -> None:
    mode_title = "Light" if mode.lower() == "light" else "Dark"
    bg_rgba = parse_hex(seeds["background"])
    sb_rgba = parse_hex(seeds.get("sidebar", seeds["background"]))
    border_rgba = parse_hex(seeds.get("border", "#80808030"))
    fg_rgb = parse_hex(seeds["foreground"])[:3]
    prim_rgb = parse_hex(seeds["primary"])[:3]
    pfg_rgb = parse_hex(seeds["primaryForeground"])[:3]
    bd_line = (*border_rgba[:3], int(round(min(1.0, max(0.18, border_rgba[3] * 1.4)) * 255)))

    # Top bar & left sidebar surfaces
    draw.rectangle([0, 0, CANVAS_W, BAR_H], fill=(*sb_rgba[:3], 255))
    draw.rectangle([0, BAR_H, SIDEBAR_W, CANVAS_H], fill=(*sb_rgba[:3], 255))
    draw.line([(0, BAR_H - 1), (CANVAS_W, BAR_H - 1)], fill=bd_line, width=1)
    draw.line([(SIDEBAR_W - 1, BAR_H), (SIDEBAR_W - 1, CANVAS_H)], fill=bd_line, width=1)

    # Top bar title & small theme dot
    draw.ellipse([18, BAR_H // 2 - 5, 28, BAR_H // 2 + 5], fill=(*prim_rgb, 255))
    draw_vcentered_text(
        draw,
        38,
        0,
        BAR_H,
        f"Antigravity  ·  {label} ({mode_title})",
        fonts["title"],
        (*fg_rgb, 235),
    )
    draw_window_controls(draw, CANVAS_W, BAR_H, fg_rgb)

    # Sidebar workspace title
    draw_vcentered_text(draw, 20, BAR_H + 18, BAR_H + 44, "Hakimi-theme", fonts["ui_md_bold"], (*fg_rgb, 230))
    draw.text((20, BAR_H + 46), "Gemini Starlight Theme", fill=(*fg_rgb, 130), font=fonts["ui_xs"])

    # + 新建对话 button
    btn_box = (16, BAR_H + 78, SIDEBAR_W - 16, BAR_H + 116)
    draw.rounded_rectangle(btn_box, radius=10, fill=(*prim_rgb, 255))
    btn_text = "新建对话"
    bb = draw.textbbox((0, 0), btn_text, font=fonts["ui_sm_bold"])
    tw = bb[2] - bb[0]
    total_w = 10 + 8 + tw
    sx = btn_box[0] + (btn_box[2] - btn_box[0] - total_w) // 2
    bcy = (btn_box[1] + btn_box[3]) // 2
    draw_plus_icon(draw, sx + 5, bcy, 5, (*pfg_rgb, 255))
    draw_vcentered_text(draw, sx + 18, btn_box[1], btn_box[3], btn_text, fonts["ui_sm_bold"], (*pfg_rgb, 255))

    # Recent conversations list
    draw.text((20, BAR_H + 140), "最近对话", fill=(*fg_rgb, 135), font=fonts["ui_xs"])
    item_y = BAR_H + 166
    for idx, title in enumerate(CONVERSATION_ITEMS):
        iy0, iy1 = item_y, item_y + 38
        if idx == active_idx:
            draw.rounded_rectangle([12, iy0, SIDEBAR_W - 12, iy1], radius=8, fill=(*prim_rgb, 34))
            draw.rounded_rectangle([12, iy0 + 10, 15, iy1 - 10], radius=2, fill=(*prim_rgb, 235))
            t_color = (*fg_rgb, 240)
            t_font = fonts["ui_sm_bold"]
        else:
            t_color = (*fg_rgb, 175)
            t_font = fonts["ui_sm"]
        draw_vcentered_text(draw, 24, iy0, iy1, title, t_font, t_color)
        item_y += 44

    # Bottom palette swatch strip & mode badge
    strip_y0 = CANVAS_H - 74
    draw.line([(16, strip_y0 - 12), (SIDEBAR_W - 16, strip_y0 - 12)], fill=bd_line, width=1)
    draw.text((20, strip_y0), "主题色板", fill=(*fg_rgb, 135), font=fonts["ui_xs"])
    swatch_keys = ("background", "sidebar", "primary", "codeForeground", "link")
    sx = 20
    sy = strip_y0 + 26
    for key in swatch_keys:
        col = parse_hex(seeds.get(key, seeds["background"]))[:3]
        draw.ellipse([sx, sy, sx + 18, sy + 18], fill=(*col, 255), outline=(*fg_rgb, 70), width=1)
        sx += 26
    # Mode badge on right
    badge_box = (SIDEBAR_W - 68, sy - 2, SIDEBAR_W - 18, sy + 20)
    draw.rounded_rectangle(badge_box, radius=10, fill=(*bg_rgba[:3], 235), outline=bd_line, width=1)
    draw_centered_text(draw, badge_box, mode_title, fonts["ui_xs"], (*fg_rgb, 210))


def render_home_simulation(
    wp_path: Path,
    label: str,
    mode: str,
    seeds: Dict[str, str],
    opacity: float,
    out_path: Path,
) -> None:
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    fonts = get_ui_fonts()
    pane_w = CANVAS_W - SIDEBAR_W
    pane_h = CANVAS_H - BAR_H

    im = Image.open(wp_path)
    im.seek(0)
    wp = im.convert("RGB")
    covered = object_cover(wp, pane_w, pane_h)

    bg_rgb = np.array(parse_hex(seeds["background"])[:3], dtype=np.float32)
    mask = make_vertical_mask(pane_h) * float(opacity)
    comp = covered * mask + bg_rgb[None, None, :] * (1.0 - mask)

    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), parse_hex(seeds["background"])[:3])
    pane = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")
    canvas.paste(pane, (SIDEBAR_W, BAR_H))

    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_app_chrome(draw, fonts, label, mode, seeds, active_idx=0)

    card_rgba = parse_hex(seeds.get("card", seeds["background"]))
    cb_rgba = parse_hex(seeds.get("cardBorder", seeds.get("border", "#80808030")))
    fg_rgb = parse_hex(seeds["foreground"])[:3]
    prim_rgb = parse_hex(seeds["primary"])[:3]
    pfg_rgb = parse_hex(seeds["primaryForeground"])[:3]
    card_fill = (*card_rgba[:3], int(round(min(0.95, max(0.84, card_rgba[3])) * 255)))
    cb_outline = (*cb_rgba[:3], int(round(min(1.0, max(0.22, cb_rgba[3] * 1.4)) * 255)))

    mode_title = "Light" if mode.lower() == "light" else "Dark"
    cx = SIDEBAR_W + int(pane_w * 0.43)

    # Frosted greeting pill above composer
    greeting_text = f"你好，欢迎使用 {label}"
    g_bb = draw.textbbox((0, 0), greeting_text, font=fonts["ui_lg_bold"])
    g_w = max(320, (g_bb[2] - g_bb[0]) + 56)
    g_h = 52
    g_y = BAR_H + int(pane_h * 0.56)
    g_box = (cx - g_w // 2, g_y, cx + g_w // 2, g_y + g_h)
    draw.rounded_rectangle(g_box, radius=g_h // 2, fill=card_fill, outline=cb_outline, width=1)
    draw_centered_text(draw, g_box, greeting_text, fonts["ui_lg_bold"], (*fg_rgb, 240))

    # Clean centered composer card
    comp_w = 620
    comp_h = 112
    comp_y = g_y + g_h + 20
    comp_box = (cx - comp_w // 2, comp_y, cx + comp_w // 2, comp_y + comp_h)
    draw.rounded_rectangle(comp_box, radius=18, fill=card_fill, outline=cb_outline, width=1)
    draw.text((comp_box[0] + 24, comp_box[1] + 22), "输入你的问题，@ 引用文件，/ 调用命令", fill=(*fg_rgb, 145), font=fonts["ui_md"])

    # Bottom-left preset pill inside composer
    tag_text = f"{label} · {mode_title}"
    t_bb = draw.textbbox((0, 0), tag_text, font=fonts["ui_xs"])
    tag_w = (t_bb[2] - t_bb[0]) + 26
    tag_box = (comp_box[0] + 20, comp_box[3] - 42, comp_box[0] + 20 + tag_w, comp_box[3] - 16)
    draw.rounded_rectangle(tag_box, radius=13, fill=(*prim_rgb, 32), outline=(*prim_rgb, 90), width=1)
    draw_centered_text(draw, tag_box, tag_text, fonts["ui_xs"], (*fg_rgb, 220))

    # Bottom-right circular vector send button
    draw_send_button(draw, comp_box[2] - 32, comp_box[3] - 30, 17, prim_rgb, pfg_rgb)

    canvas.save(out_path, format="PNG")


def render_chat_simulation(
    wp_path: Path,
    label: str,
    mode: str,
    seeds: Dict[str, str],
    syntax: Dict[str, str],
    chat_opacity: float,
    col_opacity: float,
    out_path: Path,
    save_image: bool = True,
) -> float:
    """Compute worst-case WCAG reading-column contrast and optionally render 1600x900 Chat showcase."""
    pane_w = CANVAS_W - SIDEBAR_W
    pane_h = CANVAS_H - BAR_H

    im = Image.open(wp_path)
    im.seek(0)
    wp = im.convert("RGB")
    covered = object_cover(wp, pane_w, pane_h)

    bg_rgb = np.array(parse_hex(seeds["background"])[:3], dtype=np.float32)
    fg_rgba = parse_hex(seeds["foreground"])
    fg_rgb = fg_rgba[:3]
    prim_rgb = parse_hex(seeds["primary"])[:3]
    pfg_rgb = parse_hex(seeds["primaryForeground"])[:3]
    card_rgba = parse_hex(seeds.get("card", seeds["background"]))
    cb_rgba = parse_hex(seeds.get("cardBorder", seeds.get("border", "#80808030")))

    # Layer 1: background + chat wallpaper at chat_opacity
    comp = covered * float(chat_opacity) + bg_rgb[None, None, :] * (1.0 - float(chat_opacity))

    # Layer 2: feathered chatColumn veil anchored to reading column inside main pane
    rel_col_x0 = int(pane_w * 0.10)
    rel_col_x1 = int(pane_w * 0.74)
    col_w = rel_col_x1 - rel_col_x0
    u = np.linspace(0.0, 1.0, col_w, dtype=np.float32)
    veil_profile = np.interp(u, [0.00, 0.04, 0.09, 0.91, 0.96, 1.00], [0.00, 0.55, 0.78, 0.78, 0.55, 0.00])
    veil_alpha = np.zeros((pane_h, pane_w, 1), dtype=np.float32)
    veil_alpha[:, rel_col_x0:rel_col_x1, 0] = (veil_profile * float(col_opacity))[None, :]
    comp = comp * (1.0 - veil_alpha) + bg_rgb[None, None, :] * veil_alpha

    # Compute worst-case foreground contrast across the actual reading area
    tx0 = rel_col_x0 + int(col_w * 0.09)
    tx1 = rel_col_x0 + int(col_w * 0.91)
    text_zone = comp[36 : pane_h - 140, tx0:tx1, :]
    lums = 0.2126 * (text_zone[:, :, 0] / 255.0) + 0.7152 * (text_zone[:, :, 1] / 255.0) + 0.0722 * (text_zone[:, :, 2] / 255.0)
    fg_lum = rel_lum(fg_rgba)
    target_px = text_zone[np.unravel_index(int(np.argmin(lums) if fg_lum < 0.5 else np.argmax(lums)), lums.shape)]
    worst_bg = (int(round(target_px[0])), int(round(target_px[1])), int(round(target_px[2])), 1.0)
    worst_ratio = contrast(fg_rgba, worst_bg)

    if not save_image:
        return worst_ratio

    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    fonts = get_ui_fonts()
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), parse_hex(seeds["background"])[:3])
    pane = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")
    canvas.paste(pane, (SIDEBAR_W, BAR_H))

    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_app_chrome(draw, fonts, label, mode, seeds, active_idx=0)

    col_x0 = SIDEBAR_W + rel_col_x0
    col_x1 = SIDEBAR_W + rel_col_x1
    abs_tx0 = SIDEBAR_W + tx0
    abs_tx1 = SIDEBAR_W + tx1

    # Subtle vertical veil guide hairlines
    hx_l = col_x0 + int(col_w * 0.02)
    hx_r = col_x1 - int(col_w * 0.02)
    draw.line([(hx_l, BAR_H + 24), (hx_l, CANVAS_H - 24)], fill=(*prim_rgb, 36), width=1)
    draw.line([(hx_r, BAR_H + 24), (hx_r, CANVAS_H - 24)], fill=(*prim_rgb, 36), width=1)

    card_fill = (*card_rgba[:3], int(round(min(0.96, max(0.86, card_rgba[3])) * 255)))
    cb_outline = (*cb_rgba[:3], int(round(min(1.0, max(0.22, cb_rgba[3] * 1.4)) * 255)))

    # User prompt bubble (top-right of reading column, auto-sized to text)
    prompt_text = "简单介绍一下这套动态主题的配色与壁纸设计"
    p_bb = draw.textbbox((0, 0), prompt_text, font=fonts["ui_md"])
    p_w = (p_bb[2] - p_bb[0]) + 44
    p_h = 46
    p_box = (abs_tx1 - p_w, BAR_H + 46, abs_tx1, BAR_H + 46 + p_h)
    draw.rounded_rectangle(p_box, radius=23, fill=card_fill, outline=cb_outline, width=1)
    draw_centered_text(draw, p_box, prompt_text, fonts["ui_md"], (*fg_rgb, 240))

    # Assistant thinking row & clean Chinese prose directly over feathered veil
    rx = abs_tx0 + 6
    draw.text((rx, BAR_H + 124), "已思考 2s ›", fill=(*fg_rgb, 145), font=fonts["ui_sm"])
    draw.text((rx, BAR_H + 166), "这套主题采用 60 帧、5 秒无缝循环动态 WebP 壁纸，", fill=(*fg_rgb, 245), font=fonts["ui_lg"])
    draw.text((rx, BAR_H + 198), "并配合羽化磨砂阅读栏遮罩，在保留角色画面的同时确保正文与代码清晰易读。", fill=(*fg_rgb, 245), font=fonts["ui_lg"])

    # Translucent syntax-highlighted JSON card
    code_y0 = BAR_H + 258
    code_h = 266
    draw.rounded_rectangle([rx, code_y0, abs_tx1, code_y0 + code_h], radius=14, fill=(*fg_rgb, 14), outline=cb_outline, width=1)
    header_h = 34
    draw.line([(rx, code_y0 + header_h), (abs_tx1, code_y0 + header_h)], fill=cb_outline, width=1)
    draw_vcentered_text(draw, rx + 18, code_y0, code_y0 + header_h, "theme.json", fonts["ui_xs"], (*fg_rgb, 160))

    c_cm = (*parse_hex(syntax.get("comment", seeds["foreground"]))[:3], 240)
    c_kw = (*parse_hex(syntax.get("keyword", seeds["primary"]))[:3], 245)
    c_pr = (*parse_hex(syntax.get("property", seeds["foreground"]))[:3], 245)
    c_st = (*parse_hex(syntax.get("string", seeds["foreground"]))[:3], 245)
    c_nu = (*parse_hex(syntax.get("number", seeds["foreground"]))[:3], 245)
    c_pu = (*parse_hex(syntax.get("punctuation", seeds["foreground"]))[:3], 235)
    theme_id = f"gemini-{wp_path.stem.replace('-home', '')}"

    def draw_tokens(y: int, tokens: Sequence[Tuple[str, Tuple[int, int, int, int]]]) -> None:
        x = rx + 20
        for txt, color in tokens:
            draw.text((x, y), txt, fill=color, font=fonts["code"])
            bb = draw.textbbox((0, 0), txt, font=fonts["code"])
            x += bb[2] - bb[0]

    ly = code_y0 + header_h + 18
    step = 26
    draw_tokens(ly + step * 0, [("// Animated WebP wallpaper paired with a feathered reading veil", c_cm)])
    draw_tokens(ly + step * 1, [("{", c_pu)])
    draw_tokens(ly + step * 2, [("  \"id\"", c_pr), (": ", c_pu), (f'"{theme_id}"', c_st), (",", c_pu)])
    draw_tokens(ly + step * 3, [("  \"label\"", c_pr), (": ", c_pu), (f'"{label}"', c_st), (",", c_pu)])
    draw_tokens(ly + step * 4, [("  \"mode\"", c_pr), (": ", c_pu), (f'"{mode}"', c_st), (",", c_pu)])
    draw_tokens(ly + step * 5, [("  \"wallpaper\"", c_pr), (": ", c_pu), (f'"{wp_path.name}"', c_st), (",", c_pu)])
    draw_tokens(ly + step * 6, [("  \"loopSeconds\"", c_pr), (": ", c_pu), ("5", c_nu), (",  ", c_pu), ("\"frames\"", c_kw), (": ", c_pu), ("60", c_nu)])
    draw_tokens(ly + step * 7, [("}", c_pu)])

    # Bottom composer card matching Home view
    comp_h = 104
    comp_box = (rx, CANVAS_H - 130, abs_tx1, CANVAS_H - 130 + comp_h)
    draw.rounded_rectangle(comp_box, radius=18, fill=card_fill, outline=cb_outline, width=1)
    draw.text((comp_box[0] + 24, comp_box[1] + 22), "继续提问，@ 引用文件，/ 调用命令", fill=(*fg_rgb, 145), font=fonts["ui_md"])
    mode_title = "Light" if mode.lower() == "light" else "Dark"
    tag_text = f"{label} · {mode_title}"
    t_bb = draw.textbbox((0, 0), tag_text, font=fonts["ui_xs"])
    tag_w = (t_bb[2] - t_bb[0]) + 26
    tag_box = (comp_box[0] + 20, comp_box[3] - 40, comp_box[0] + 20 + tag_w, comp_box[3] - 14)
    draw.rounded_rectangle(tag_box, radius=13, fill=(*prim_rgb, 32), outline=(*prim_rgb, 90), width=1)
    draw_centered_text(draw, tag_box, tag_text, fonts["ui_xs"], (*fg_rgb, 220))
    draw_send_button(draw, comp_box[2] - 32, comp_box[3] - 28, 17, prim_rgb, pfg_rgb)

    canvas.save(out_path, format="PNG")
    return worst_ratio


def parse_webp_anmf_durations(path: Path) -> Tuple[List[int], int]:
    """Parse real ANMF frame durations (ms) and ANIM loop count directly from WebP container chunks."""
    raw = path.read_bytes()
    pos = 12
    durations: List[int] = []
    loop_count = 0
    while pos + 8 <= len(raw):
        tag = raw[pos : pos + 4]
        sz = int.from_bytes(raw[pos + 4 : pos + 8], "little")
        payload = raw[pos + 8 : pos + 8 + sz]
        if tag == b"ANIM" and len(payload) >= 6:
            loop_count = int.from_bytes(payload[4:6], "little")
        elif tag == b"ANMF" and len(payload) >= 16:
            durations.append(int.from_bytes(payload[12:15], "little"))
        pos += 8 + sz + (sz % 2)
    return durations, loop_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Gemini Starlight Theme presets and animated WebP assets.")
    parser.add_argument("--no-render", action="store_true", help="Skip generating preview PNG files in previews/.")
    args = parser.parse_args()

    errors: List[str] = []
    manifest_path = PLUGIN_DIR / "plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not str(manifest.get("name", "")).strip():
        errors.append("plugin.json: missing required 'name' field")
    logo = manifest.get("logo")
    if logo:
        logo_path = (PLUGIN_DIR / logo).resolve()
        if PLUGIN_DIR.resolve() not in logo_path.parents or not logo_path.is_file():
            errors.append(f"plugin.json: invalid or missing logo '{logo}'")
    print(f"Plugin: {manifest.get('name')}")

    theme_files = sorted((PLUGIN_DIR / "themes").glob("*.json"))
    print(f"\n=== Themes ({len(theme_files)}) ===")
    home_targets = {
        "gemini-clear-sky-light": "home-clear-sky.png",
        "gemini-golden-dawn-light": "home-golden-dawn.png",
        "gemini-sakura-violet-light": "home-sakura-violet.png",
        "gemini-clear-sky-dark": "home-clear-sky-dark.png",
        "gemini-prism-night-dark": "home-prism-dark.png",
    }
    chat_targets = {
        "gemini-clear-sky-light": "chat-clear-sky.png",
        "gemini-golden-dawn-light": "chat-golden-dawn.png",
        "gemini-sakura-violet-light": "chat-sakura-violet.png",
        "gemini-clear-sky-dark": "chat-clear-sky-dark.png",
        "gemini-prism-night-dark": "chat-prism-dark.png",
    }

    for tf in theme_files:
        raw_bytes = tf.stat().st_size
        if raw_bytes > MAX_THEME_BYTES:
            errors.append(f"{tf.name}: exceeds 64 KiB ({raw_bytes})")
        data = json.loads(tf.read_text(encoding="utf-8"))
        tid = data.get("id", tf.stem)
        label = data.get("label", tid)
        mode = str(data.get("mode", "dark")).lower()
        seeds = data["seeds"]
        bg = parse_hex(seeds["background"])
        fg = parse_hex(seeds["foreground"])
        prim = parse_hex(seeds["primary"])
        pfg = parse_hex(seeds["primaryForeground"])
        code = parse_hex(seeds["codeForeground"])
        card_raw = parse_hex(seeds.get("card", seeds["background"]))
        card = composite(card_raw, bg) if card_raw[3] < 1.0 else card_raw
        sb_raw = parse_hex(seeds.get("sidebar", seeds["background"]))
        sb = composite(sb_raw, bg) if sb_raw[3] < 1.0 else sb_raw
        sb_s_raw = parse_hex(seeds.get("sidebarStrong", seeds.get("sidebar", seeds["background"])))
        sb_s = composite(sb_s_raw, bg) if sb_s_raw[3] < 1.0 else sb_s_raw

        pairs = [
            ("fg/bg", fg, bg, 4.5),
            ("fg/card", fg, card, 4.5),
            ("fg/sidebar", fg, sb, 4.5),
            ("fg/sidebarStrong", fg, sb_s, 4.5),
            ("pfg/prim", pfg, prim, 4.5),
            ("code/bg", code, bg, 3.0),
            ("code/card", code, card, 3.0),
            ("code/sidebar", code, sb, 3.0),
        ]
        for k in ("link", "success", "warning", "error"):
            if k in seeds:
                c = parse_hex(seeds[k])
                pairs.append((f"{k}/bg", c, bg, 3.0))
                pairs.append((f"{k}/card", c, card, 3.0))
                pairs.append((f"{k}/sidebar", c, sb, 3.0))
        cm = data.get("syntax", {}).get("comment")
        if cm:
            cc = parse_hex(cm)
            pairs.append(("comment/bg", cc, bg, 3.0))
            pairs.append(("comment/card", cc, card, 3.0))

        min_r = 99.0
        for name, c1, c2, req in pairs:
            r = contrast(c1, c2)
            min_r = min(min_r, r)
            if r < req:
                errors.append(f"{tf.name}: {name} contrast {r:.2f}:1 < {req}:1")

        wp_info = []
        for slot, cfg in data.get("wallpapers", {}).items():
            src = PLUGIN_DIR / cfg["src"]
            if not src.is_file():
                errors.append(f"{tf.name}: missing wallpaper {slot} -> {cfg['src']}")
                continue
            sz = src.stat().st_size
            if src.suffix.lower() == ".svg":
                if sz > MAX_SVG_BYTES:
                    errors.append(f"{cfg['src']}: SVG > 512 KiB ({sz})")
                xml_text = src.read_text(encoding="utf-8")
                if "<!DOCTYPE" in xml_text or "<script" in xml_text:
                    errors.append(f"{cfg['src']}: forbidden DOCTYPE/script")
                ET.fromstring(xml_text)
                wp_info.append(f"{slot}={src.name}({sz/1024:.1f}KiB)")
            else:
                if sz > MAX_RASTER_BYTES:
                    errors.append(f"{cfg['src']}: raster > 4 MiB ({sz})")
                im = Image.open(src)
                nf = getattr(im, "n_frames", 1)
                dur = im.info.get("duration", 0)
                if nf > 1:
                    wp_info.append(f"{slot}={src.name}({im.size[0]}x{im.size[1]},{nf}f,dur={dur}ms,{sz/1024/1024:.2f}MiB)")
                else:
                    wp_info.append(f"{slot}={src.name}({im.size[0]}x{im.size[1]},{sz/1024:.0f}KiB)")

                if slot == "home" and tid in home_targets:
                    arr = np.array(im.convert("RGB"), dtype=np.float32)
                    h, w, _ = arr.shape
                    left_avg = arr[int(h * 0.25) : int(h * 0.72), int(w * 0.05) : int(w * 0.40), :].mean(axis=(0, 1))
                    wp_bg = (int(left_avg[0]), int(left_avg[1]), int(left_avg[2]), 1.0)
                    card_over_wp = composite(card_raw, wp_bg)
                    r_wp_card = contrast(fg, card_over_wp)
                    if r_wp_card < 4.5:
                        errors.append(f"{tf.name}: fg over card@left-wallpaper {r_wp_card:.2f}:1 < 4.5:1")
                    if not args.no_render:
                        render_home_simulation(
                            src,
                            label,
                            mode,
                            seeds,
                            float(cfg.get("opacity", 1.0)),
                            PREVIEWS_DIR / home_targets[tid],
                        )
                    wp_info.append(f"fg/card@wp={r_wp_card:.2f}:1")

                if slot == "chat" and tid in chat_targets:
                    col_cfg = data.get("wallpapers", {}).get("chatColumn", {})
                    col_op = float(col_cfg.get("opacity", 1.0)) if col_cfg else 0.0
                    worst_chat = render_chat_simulation(
                        src,
                        label,
                        mode,
                        seeds,
                        data.get("syntax", {}),
                        float(cfg.get("opacity", 1.0)),
                        col_op,
                        PREVIEWS_DIR / chat_targets[tid],
                        save_image=not args.no_render,
                    )
                    wp_info.append(f"chatMinContrast={worst_chat:.2f}:1")
                    if worst_chat < 4.5:
                        errors.append(f"{tf.name}: worst-case chat reading-column contrast {worst_chat:.2f}:1 < 4.5:1")

        print(f"  [OK] {tid} | mode={mode} | minContrast={min_r:.2f}:1 | " + ", ".join(wp_info))

    anim_boxes = {
        "sky-light-home.webp": (0.32, 0.44, 0.68, 0.75),
        "sakura-light-home.webp": (0.21, 0.34, 0.68, 0.75),
        "dawn-light-home.webp": (0.21, 0.34, 0.68, 0.75),
        "sky-dark-home.webp": (0.31, 0.44, 0.66, 0.74),
        "prism-dark-home.webp": (0.27, 0.37, 0.68, 0.74),
    }
    anim_webps = []
    for p in sorted((PLUGIN_DIR / "assets").glob("*.webp")):
        im = Image.open(p)
        if getattr(im, "is_animated", False):
            anim_webps.append(p)
    if anim_webps:
        print(f"\n=== Animated WebP Checks ({len(anim_webps)}) ===")
        for p in anim_webps:
            im = Image.open(p)
            n = im.n_frames
            durations, loop_count = parse_webp_anmf_durations(p)
            if not durations:
                errors.append(f"{p.name}: missing ANMF chunks")
                continue
            im.seek(0)
            f0 = np.array(im.convert("RGB"), dtype=np.float32)
            im.seek(n - 1)
            fl = np.array(im.convert("RGB"), dtype=np.float32)
            loop_mad = float(np.abs(f0 - fl).mean())
            im.seek(1)
            f1 = np.array(im.convert("RGB"), dtype=np.float32)
            adj_mad = float(np.abs(f0 - f1).mean())
            h, w, _ = f0.shape
            y0f, y1f, x0f, x1f = anim_boxes.get(p.name, (0.30, 0.42, 0.65, 0.75))
            fy0, fy1, fx0, fx1 = int(h * y0f), int(h * y1f), int(w * x0f), int(w * x1f)
            face_max_mad = 0.0
            for i in range(1, n):
                im.seek(i)
                fi = np.array(im.convert("RGB"), dtype=np.float32)
                face_max_mad = max(face_max_mad, float(np.abs(f0[fy0:fy1, fx0:fx1] - fi[fy0:fy1, fx0:fx1]).mean()))
            total_s = sum(durations) / 1000.0
            sz = p.stat().st_size
            print(
                f"  [ANIM] {p.name} | {w}x{h} | frames={n} | anmf={len(durations)} | duration={total_s:.2f}s "
                f"| avgFrame={sum(durations)/len(durations):.1f}ms | loop={loop_count} | size={sz:,} bytes ({sz/1024/1024:.2f} MiB) "
                f"| adjMAD(0->1)={adj_mad:.3f} | loopMAD(n-1->0)={loop_mad:.3f} | faceMaxMAD={face_max_mad:.3f}"
            )
            if sz > MAX_RASTER_BYTES:
                errors.append(f"{p.name}: animated WebP exceeds 4 MiB ({sz})")
            if len(durations) != n or any(d <= 0 for d in durations):
                errors.append(f"{p.name}: invalid ANMF duration table")

    if errors:
        print("\n=== FAILURES ===")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("\nALL AUTOMATED CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
