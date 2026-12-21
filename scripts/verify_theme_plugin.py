#!/usr/bin/env python3
"""Automated verification and framing preview generator for Gemini Starlight Theme."""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT
PREVIEWS_DIR = ROOT / "previews"

MAX_SVG_BYTES = 512 * 1024
MAX_RASTER_BYTES = 4 * 1024 * 1024
MAX_THEME_BYTES = 64 * 1024

VIEWPORTS = [
    ("1920x1080 (16:9)", 1920, 1080),
    ("2560x1440 (16:9)", 2560, 1440),
    ("2560x1600 (16:10)", 2560, 1600),
    ("1366x768 (16:9)", 1366, 768),
    ("1280x860 (Window)", 1280, 860),
    ("960x1040 (Split)", 960, 1040),
]

# Antigravity official Home vertical fade mask stops:
# 100% at 0-12%, 60% at 35%, 25% at 55%, 7% at 72%, 0% at 85-100%
MASK_STOPS = [(0.00, 1.00), (0.12, 1.00), (0.35, 0.60), (0.55, 0.25), (0.72, 0.07), (0.85, 0.00), (1.00, 0.00)]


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


def render_home_simulation(wp_path: Path, bg_hex: str, card_hex: str, fg_hex: str, opacity: float, out_path: Path) -> None:
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    im = Image.open(wp_path)
    im.seek(0)
    wp = im.convert("RGB")

    bg_rgb = np.array(parse_hex(bg_hex)[:3], dtype=np.float32)
    card_rgba = parse_hex(card_hex)
    fg_rgb = parse_hex(fg_hex)[:3]

    cell_w, cell_h = 560, 340
    cols, rows = 3, 2
    pad, header = 18, 34
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * (cell_h + header) + (rows + 1) * pad + 36), (22, 26, 40))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 16)
        font_sm = ImageFont.truetype("arial.ttf", 13)
    except Exception:
        font = ImageFont.load_default()
        font_sm = font

    draw.text((pad, 10), f"Simulated Antigravity Home Framing  |  {wp_path.name}  (object-cover + official fade mask)", fill=(235, 240, 255), font=font)

    for idx, (label, vw, vh) in enumerate(VIEWPORTS):
        r, c = divmod(idx, cols)
        ox = pad + c * (cell_w + pad)
        oy = 36 + pad + r * (cell_h + header + pad)

        s = min(cell_w / vw, cell_h / vh)
        pw, ph = int(round(vw * s)), int(round(vh * s))
        px = ox + (cell_w - pw) // 2
        py = oy + header + (cell_h - ph) // 2

        covered = object_cover(wp, pw, ph)
        mask = make_vertical_mask(ph) * float(opacity)
        comp = covered * mask + bg_rgb[None, None, :] * (1.0 - mask)
        tile = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")

        td = ImageDraw.Draw(tile, "RGBA")
        if vw >= 1100:
            sb_w = int(round(pw * 0.14))
            td.rectangle([0, 0, sb_w, ph], fill=(*tuple(int(v) for v in bg_rgb), 155))
            td.line([(sb_w, 0), (sb_w, ph)], fill=(120, 130, 170, 90), width=1)
        cx = int(round(pw * (0.57 if vw >= 1100 else 0.5)))
        gy = int(round(ph * 0.48))
        gw, gh = int(round(pw * 0.28)), max(18, int(round(ph * 0.08)))
        td.rounded_rectangle([cx - gw // 2, gy - gh // 2, cx + gw // 2, gy + gh // 2], radius=gh // 2, fill=(*card_rgba[:3], 185), outline=(120, 135, 200, 110))
        comp_w, comp_h = int(round(pw * 0.48)), max(34, int(round(ph * 0.16)))
        comp_y = gy + gh // 2 + max(8, int(round(ph * 0.04)))
        td.rounded_rectangle([cx - comp_w // 2, comp_y, cx + comp_w // 2, comp_y + comp_h], radius=10, fill=(*card_rgba[:3], 235), outline=(110, 125, 205, 130))
        td.text((cx - gw // 2 + 10, gy - 6), "Greeting", fill=(*fg_rgb, 210), font=font_sm)
        td.text((cx - comp_w // 2 + 12, comp_y + 8), "Composer...", fill=(*fg_rgb, 150), font=font_sm)

        draw.text((ox + 2, oy + 8), f"{label}", fill=(205, 215, 245), font=font_sm)
        draw.rectangle([px - 1, py - 1, px + pw, py + ph], outline=(95, 110, 165), width=1)
        sheet.paste(tile, (px, py))

    sheet.save(out_path, format="PNG")


def render_chat_simulation(
    wp_path: Path,
    bg_hex: str,
    sidebar_hex: str,
    border_hex: str,
    card_hex: str,
    fg_hex: str,
    primary_hex: str,
    syntax: Dict[str, str],
    chat_opacity: float,
    col_opacity: float,
    out_path: Path,
    save_image: bool = True,
) -> float:
    """Compute worst-case WCAG reading-column contrast and optionally render 1600x960 Chat preview."""
    vw, vh, bar_h = 1600, 960, 44
    pane_h = vh - bar_h
    im = Image.open(wp_path)
    im.seek(0)
    wp = im.convert("RGB")
    covered = object_cover(wp, vw, pane_h)

    bg_rgb = np.array(parse_hex(bg_hex)[:3], dtype=np.float32)
    sb_rgb = tuple(parse_hex(sidebar_hex)[:3])
    border_rgba = parse_hex(border_hex)
    card_rgba = parse_hex(card_hex)
    fg_rgba = parse_hex(fg_hex)
    fg_rgb = fg_rgba[:3]
    prim_rgb = parse_hex(primary_hex)[:3]

    # Layer 1: background + chat wallpaper at chat_opacity
    comp = covered * float(chat_opacity) + bg_rgb[None, None, :] * (1.0 - float(chat_opacity))

    # Layer 2: feathered chatColumn veil matching SVG gradient stops (0->0.55->0.78->0.78->0.55->0)
    col_x0, col_x1 = int(vw * 0.22), int(vw * 0.78)
    col_w = col_x1 - col_x0
    u = np.linspace(0.0, 1.0, col_w, dtype=np.float32)
    veil_profile = np.interp(u, [0.00, 0.04, 0.09, 0.91, 0.96, 1.00], [0.00, 0.55, 0.78, 0.78, 0.55, 0.00])
    veil_alpha = np.zeros((pane_h, vw, 1), dtype=np.float32)
    veil_alpha[:, col_x0:col_x1, 0] = (veil_profile * float(col_opacity))[None, :]
    comp = comp * (1.0 - veil_alpha) + bg_rgb[None, None, :] * veil_alpha

    # Compute worst-case foreground contrast across the actual text reading column (inner 9%..91% of column)
    tx0 = col_x0 + int(col_w * 0.09)
    tx1 = col_x0 + int(col_w * 0.91)
    text_zone = comp[36 : pane_h - 130, tx0:tx1, :]
    lums = 0.2126 * (text_zone[:, :, 0] / 255.0) + 0.7152 * (text_zone[:, :, 1] / 255.0) + 0.0722 * (text_zone[:, :, 2] / 255.0)
    fg_lum = rel_lum(fg_rgba)
    target_px = text_zone[np.unravel_index(int(np.argmin(lums) if fg_lum < 0.5 else np.argmax(lums)), lums.shape)]
    worst_bg = (int(round(target_px[0])), int(round(target_px[1])), int(round(target_px[2])), 1.0)
    worst_ratio = contrast(fg_rgba, worst_bg)

    if not save_image:
        return worst_ratio

    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGB", (vw, vh), sb_rgb)
    pane = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")
    canvas.paste(pane, (0, bar_h))

    draw = ImageDraw.Draw(canvas, "RGBA")
    try:
        font = ImageFont.truetype("arial.ttf", 17)
        font_sm = ImageFont.truetype("arial.ttf", 14)
        font_code = ImageFont.truetype("consola.ttf", 15)
    except Exception:
        font = font_sm = font_code = ImageFont.load_default()

    draw.line([(0, bar_h - 1), (vw, bar_h - 1)], fill=(*border_rgba[:3], int(round(border_rgba[3] * 255))), width=1)
    draw.text((22, 12), f"Gemini Starlight / {wp_path.stem}", fill=(*fg_rgb, 235), font=font_sm)
    draw.text((vw - 110, 12), "—   □   ×", fill=(*fg_rgb, 175), font=font_sm)

    hx_l = col_x0 + int(col_w * 0.02)
    hx_r = col_x1 - int(col_w * 0.02)
    draw.line([(hx_l, bar_h + 24), (hx_l, vh - 24)], fill=(*prim_rgb, 34), width=1)
    draw.line([(hx_r, bar_h + 24), (hx_r, vh - 24)], fill=(*prim_rgb, 34), width=1)

    card_fill = (*card_rgba[:3], int(round(card_rgba[3] * 255)))
    bd_fill = (*border_rgba[:3], int(round(min(1.0, border_rgba[3] * 1.25) * 255)))
    draw.rounded_rectangle([18, 250, 290, 342], radius=14, fill=card_fill, outline=bd_fill, width=1)
    draw.text((34, 268), "Active Workspace", fill=(*fg_rgb, 235), font=font_sm)
    draw.text((34, 292), "Gemini Starlight · Live Preview", fill=(*fg_rgb, 150), font=font_sm)
    draw.text((34, 314), f"Min col contrast: {worst_ratio:.2f}:1", fill=(*prim_rgb, 235), font=font_sm)

    draw.rounded_rectangle([col_x1 - 310, bar_h + 38, col_x1 - 58, bar_h + 84], radius=22, fill=card_fill, outline=bd_fill, width=1)
    draw.text((col_x1 - 284, bar_h + 52), "简单介绍一下你的新主题", fill=(*fg_rgb, 240), font=font_sm)

    rx = tx0 + 18
    draw.text((rx, bar_h + 124), "Thought for 3s  >", fill=(*fg_rgb, 145), font=font_sm)
    draw.text((rx, bar_h + 158), "Analyzed wallpaper HSL palette and chatColumn veil", fill=(*fg_rgb, 165), font=font_sm)
    draw.text((rx, bar_h + 206), "Now Gemini-chan stays softly visible during chat while the", fill=(*fg_rgb, 245), font=font)
    draw.text((rx, bar_h + 234), "feathered frosted veil keeps prose and code sharp.", fill=(*fg_rgb, 245), font=font)

    draw.rounded_rectangle([rx, bar_h + 286, tx1 - 18, bar_h + 412], radius=12, fill=(*fg_rgb, 12), outline=bd_fill, width=1)
    kw = parse_hex(syntax.get("keyword", fg_hex))[:3]
    st = parse_hex(syntax.get("string", fg_hex))[:3]
    cm = parse_hex(syntax.get("comment", fg_hex))[:3]
    draw.text((rx + 18, bar_h + 306), "// Chat wallpaper stays active with a soft reading veil", fill=(*cm, 245), font=font_code)
    draw.text((rx + 18, bar_h + 334), "const", fill=(*kw, 245), font=font_code)
    draw.text((rx + 74, bar_h + 334), "theme =", fill=(*fg_rgb, 240), font=font_code)
    draw.text((rx + 148, bar_h + 334), f'"{wp_path.stem}"', fill=(*st, 245), font=font_code)
    draw.text((rx + 18, bar_h + 362), "opacity: { home: 0.95, chat: 0.60, chatColumn: 1.0 }", fill=(*fg_rgb, 230), font=font_code)

    draw.rounded_rectangle([col_x0 + 42, vh - 118, col_x1 - 42, vh - 26], radius=18, fill=card_fill, outline=bd_fill, width=1)
    draw.text((col_x0 + 68, vh - 86), "Ask anything, @ to mention, / for actions", fill=(*fg_rgb, 145), font=font_sm)
    draw.ellipse([col_x1 - 92, vh - 72, col_x1 - 58, vh - 38], fill=(*prim_rgb, 255))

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
    framing_targets = {
        "gemini-clear-sky-light": "framing-clear-sky.png",
        "gemini-golden-dawn-light": "framing-golden-dawn.png",
        "gemini-sakura-violet-light": "framing-sakura-violet.png",
        "gemini-clear-sky-dark": "framing-clear-sky-dark.png",
        "gemini-prism-night-dark": "framing-prism-dark.png",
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

                if slot == "home" and tid in framing_targets:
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
                            seeds["background"],
                            seeds.get("card", seeds["background"]),
                            seeds["foreground"],
                            float(cfg.get("opacity", 1.0)),
                            PREVIEWS_DIR / framing_targets[tid],
                        )
                    wp_info.append(f"fg/card@wp={r_wp_card:.2f}:1")

                if slot == "chat" and tid in chat_targets:
                    col_cfg = data.get("wallpapers", {}).get("chatColumn", {})
                    col_op = float(col_cfg.get("opacity", 1.0)) if col_cfg else 0.0
                    worst_chat = render_chat_simulation(
                        src,
                        seeds["background"],
                        seeds.get("sidebar", seeds["background"]),
                        seeds.get("border", "#80808030"),
                        seeds.get("card", seeds["background"]),
                        seeds["foreground"],
                        seeds["primary"],
                        data.get("syntax", {}),
                        float(cfg.get("opacity", 1.0)),
                        col_op,
                        PREVIEWS_DIR / chat_targets[tid],
                        save_image=not args.no_render,
                    )
                    wp_info.append(f"chatMinContrast={worst_chat:.2f}:1")
                    if worst_chat < 4.5:
                        errors.append(f"{tf.name}: worst-case chat reading-column contrast {worst_chat:.2f}:1 < 4.5:1")

        print(f"  [OK] {tid} | mode={data['mode']} | minContrast={min_r:.2f}:1 | " + ", ".join(wp_info))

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
