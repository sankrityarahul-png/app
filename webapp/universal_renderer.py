"""Universal <=30s step-by-step physics/chemistry/maths/biology explainer renderer (H.264 + AAC via PyAV).

Supports ANY question JSON from luna_engine.py using clean reusable diagram templates:
- pendulum_error : swinging pendulum, leveling mean bars, lane-separated number line, least-count ruler
- number_line    : centered spread/range number line with distance arrows
- bars           : animated horizontal/vertical bar comparison chart
- comparison     : side-by-side concept comparison cards
- formula_flow   : clean vertical animated equation flow chart
Plus real-time word-highlighted karaoke captions, vector checkmarks (zero missing glyphs),
and optional Deepgram Aura TTS with pitch-preserving tempo fit strictly <= 29.5s.
"""

from __future__ import annotations

import json
import math
import os
import wave
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

import av
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 30
TARGET_MAX_SEC = 59.5
SAMPLE_RATE = 24000
GAP_SEC = 0.45
TAIL_HOLD_SEC = 0.55
BASE_SLOW_PACE = 0.88  # Calm, clear cadence for Indian secondary-education learners

DG_RATES = {
    "aura-2-thalia-en": 0.030,
    "aura-2-apollo-en": 0.030,
    "aura-asteria-en": 0.015,
    "aura-orion-en": 0.015,
    "aura-luna-en": 0.015,
}

# Midnight EdTech Studio Palette
BG_TOP = np.array([10, 15, 30], dtype=np.float32)
BG_BOT = np.array([16, 26, 48], dtype=np.float32)
CARD = (20, 30, 52, 236)
CARD_ALT = (26, 40, 66, 246)
BORDER = (52, 74, 108, 255)
TEXT = (244, 248, 255)
MUTED = (148, 168, 198)
DIM = (92, 112, 142)
CYAN = (56, 189, 248)
CYAN_DARK = (14, 72, 106)
AMBER = (251, 191, 36)
AMBER_DARK = (92, 62, 12)
EMERALD = (52, 211, 153)
EMERALD_DARK = (15, 78, 59)
CORAL = (251, 113, 133)
VIOLET = (167, 139, 250)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/calibrib.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf"]
    )
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


F_BADGE = _load_font(15, True)
F_SMALL = _load_font(18, False)
F_SMALL_B = _load_font(18, True)
F_BODY = _load_font(21, False)
F_BODY_B = _load_font(22, True)
F_MED = _load_font(25, True)
F_EQ = _load_font(29, True)
F_TITLE = _load_font(33, True)
F_BIG = _load_font(42, True)


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t: float) -> float:
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def sub_p(p: float, a: float, b: float) -> float:
    return 1.0 if (b <= a and p >= b) else clamp((p - a) / max(1e-6, b - a))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _make_background() -> Image.Image:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    arr = np.broadcast_to(BG_TOP[None, None, :] * (1.0 - ys) + BG_BOT[None, None, :] * ys, (H, W, 3)).copy()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g1 = np.exp(-(((xx - 260) / 480) ** 2 + ((yy - 160) / 340) ** 2))
    g2 = np.exp(-(((xx - 1040) / 460) ** 2 + ((yy - 430) / 340) ** 2))
    arr[:, :, 0] += g1 * 10 + g2 * 6
    arr[:, :, 1] += g1 * 32 + g2 * 26
    arr[:, :, 2] += g1 * 48 + g2 * 40
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(32, W, 48):
        for y in range(32, H, 48):
            d.ellipse((x - 1, y - 1, x + 1, y + 1), fill=(110, 145, 195, 28))
    return img


BG_BASE = _make_background()


def text_w(draw: ImageDraw.ImageDraw, s: str, font: ImageFont.FreeTypeFont) -> int:
    b = draw.textbbox((0, 0), s, font=font)
    return b[2] - b[0]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_w(draw, trial, font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_pill(draw: ImageDraw.ImageDraw, box: tuple, fill: tuple, outline: tuple | None = None, width: int = 2, r: int = 16):
    draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def draw_card(draw: ImageDraw.ImageDraw, box: tuple, r: int = 22, accent: tuple = BORDER, width: int = 2):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0 + 4, y0 + 7, x1 + 4, y1 + 7), radius=r, fill=(4, 8, 18, 110))
    draw.rounded_rectangle(box, radius=r, fill=CARD, outline=accent, width=width)


def draw_aa_circle(img: Image.Image, cx: float, cy: float, r: float, fill: tuple, outline: tuple | None = None, width: int = 0):
    pad = int(width + 4)
    side = int(math.ceil((r + pad) * 2))
    hi = Image.new("RGBA", (side * 2, side * 2), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hi)
    hd.ellipse((pad * 2, pad * 2, (side - pad) * 2, (side - pad) * 2), fill=fill, outline=outline, width=width * 2)
    img.alpha_composite(hi.resize((side, side), Image.Resampling.LANCZOS), (int(round(cx - side / 2)), int(round(cy - side / 2))))


def draw_arrow_h(draw: ImageDraw.ImageDraw, x0: float, x1: float, y: float, color: tuple, width: int = 4):
    if abs(x1 - x0) < 2:
        return
    draw.line((x0, y, x1, y), fill=color, width=width)
    direction = 1 if x1 > x0 else -1
    draw.polygon([(x1, y), (x1 - direction * 10, y - 7), (x1 - direction * 10, y + 7)], fill=color)


def draw_checkmark(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, progress: float, color: tuple, width: int = 5):
    p = clamp(progress)
    if p <= 0:
        return
    p0 = (cx - size * 0.45, cy + size * 0.04)
    p1 = (cx - size * 0.12, cy + size * 0.36)
    p2 = (cx + size * 0.46, cy - size * 0.32)
    if p < 0.45:
        t = p / 0.45
        draw.line([p0, (lerp(p0[0], p1[0], t), lerp(p0[1], p1[1], t))], fill=color, width=width, joint="curve")
    else:
        t = (p - 0.45) / 0.55
        draw.line([p0, p1, (lerp(p1[0], p2[0], t), lerp(p1[1], p2[1], t))], fill=color, width=width, joint="curve")


def draw_clock(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float, now: float, accent: tuple = AMBER):
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(18, 28, 48, 255), outline=accent, width=3)
    for k in range(12):
        ang = k * math.pi / 6.0 - math.pi / 2.0
        r_in = radius * (0.72 if k % 3 == 0 else 0.82)
        draw.line(
            (cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in, cx + math.cos(ang) * radius * 0.92, cy + math.sin(ang) * radius * 0.92),
            fill=TEXT if k % 3 == 0 else MUTED,
            width=2,
        )
    ang = (math.floor(now * 2.0) % 12) * math.pi / 6.0 - math.pi / 2.0
    draw.line((cx, cy, cx + math.cos(ang) * radius * 0.68, cy + math.sin(ang) * radius * 0.68), fill=CYAN, width=3)
    draw.ellipse((cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5), fill=accent)


def _render_step_card(d: ImageDraw.ImageDraw, box: tuple, badge: str, badge_color: tuple, steps: list[str], formula: str, p: float):
    x0, y0, x1, y1 = box
    draw_card(d, box, accent=badge_color + (130,))
    bw = max(165, text_w(d, badge, F_BADGE) + 34)
    draw_pill(d, (x0 + 28, y0 + 24, x0 + 28 + bw, y0 + 54), fill=(18, 36, 58, 255), outline=badge_color, width=1, r=15)
    d.text((x0 + 28 + bw / 2, y0 + 39), badge, font=F_BADGE, fill=badge_color, anchor="mm")

    y = y0 + 78
    for i, line in enumerate(steps[:3]):
        sp = ease_out_cubic(sub_p(p, 0.08 + i * 0.16, 0.30 + i * 0.16))
        if sp <= 0.01:
            continue
        ly = int(y + (1 - sp) * 18)
        wrapped = wrap_text(d, line, F_BODY_B, x1 - x0 - 136)[:2]
        bh = 34 + len(wrapped) * 26
        draw_pill(d, (x0 + 28, ly, x1 - 28, ly + bh), fill=CARD_ALT, outline=(72, 102, 146, 255), width=2, r=14)
        d.ellipse((x0 + 44, ly + bh / 2 - 13, x0 + 70, ly + bh / 2 + 13), fill=badge_color)
        d.text((x0 + 57, ly + bh / 2), str(i + 1), font=F_BADGE, fill=(10, 18, 32), anchor="mm")
        ty = ly + 17 if len(wrapped) == 1 else ly + 14
        for j, wl in enumerate(wrapped):
            d.text((x0 + 84, ty + j * 27 + (11 if len(wrapped) == 1 else 10)), wl, font=F_BODY_B, fill=TEXT, anchor="lm")
        y += bh + 14

    if formula:
        fp = ease_out_back(sub_p(p, 0.50, 0.78))
        if fp > 0.01:
            fy = int(y1 - 104 + (1 - min(1.0, fp)) * 20)
            draw_pill(d, (x0 + 28, fy, x1 - 28, y1 - 22), fill=CYAN_DARK if badge_color == CYAN else EMERALD_DARK if badge_color == EMERALD else AMBER_DARK, outline=badge_color, width=2, r=16)
            d.text((x0 + 48, fy + 20), "KEY RESULT", font=F_BADGE, fill=badge_color, anchor="lm")
            f_font = F_MED if text_w(d, formula, F_MED) <= (x1 - x0 - 96) else F_BODY_B
            flines = wrap_text(d, formula, f_font, x1 - x0 - 96)[:2]
            if len(flines) == 1:
                d.text((x0 + 48, fy + 54), flines[0], font=f_font, fill=TEXT, anchor="lm")
            else:
                for j, fl in enumerate(flines):
                    d.text((x0 + 48, fy + 44 + j * 23), fl, font=F_SMALL_B, fill=TEXT, anchor="lm")


def _render_pendulum_scene(img: Image.Image, d: ImageDraw.ImageDraw, spec: dict, sc: dict, s_idx: int, p: float, now: float):
    q = spec["question"]
    vd = spec.get("visual_data", {})
    readings = vd.get("readings") or [90, 91, 95, 92]
    unit = vd.get("unit") or "s"
    mean_val = vd.get("mean") if vd.get("mean") is not None else sum(readings) / len(readings)
    mae = vd.get("mae") if vd.get("mae") is not None else sum(abs(x - mean_val) for x in readings) / len(readings)
    lc = vd.get("least_count") or 1
    rounded_err = vd.get("rounded_error") or round(mae)

    if s_idx == 0:
        draw_card(d, (46, 122, 706, 536), accent=CYAN + (120,))
        draw_pill(d, (74, 148, 224, 178), fill=CYAN_DARK, outline=CYAN, width=1, r=15)
        d.text((149, 163), "THE QUESTION", font=F_BADGE, fill=CYAN, anchor="mm")
        for i, ln in enumerate(wrap_text(d, q.get("short_prompt", ""), F_BODY_B, 600)[:3]):
            d.text((76, 200 + i * 32), ln, font=F_BODY_B, fill=TEXT)
        d.text((76, 306), f"{len(readings)} MEASURED READINGS", font=F_BADGE, fill=MUTED)
        for i, val in enumerate(readings[:4]):
            rp = ease_out_back(sub_p(p, 0.14 + i * 0.12, 0.34 + i * 0.12))
            if rp <= 0.01:
                continue
            bx, by = 76 + i * 150, int(336 + (1 - min(1.0, rp)) * 22)
            active = (0.14 + i * 0.12) <= p <= (0.42 + i * 0.12)
            draw_pill(d, (bx, by, bx + 134, by + 62), fill=(24, 64, 96, 255) if active else CARD_ALT, outline=CYAN if active else (72, 102, 146, 255), width=2, r=14)
            d.text((bx + 67, by + 31), f"{val} {unit}", font=F_MED, fill=TEXT, anchor="mm")
        lp = ease_out_cubic(sub_p(p, 0.56, 0.78))
        if lp > 0.01:
            ly = int(428 + (1 - lp) * 20)
            draw_pill(d, (76, ly, 676, ly + 80), fill=(38, 30, 14, 240), outline=AMBER, width=2, r=16)
            draw_clock(d, 122, ly + 40, 26, now, accent=AMBER)
            d.text((168, ly + 26), f"CLOCK LEAST COUNT = {lc} {unit}", font=F_SMALL_B, fill=AMBER, anchor="lm")
            d.text((168, ly + 54), f"Find:  {q.get('goal', 'Mean ± Uncertainty')}", font=F_MED, fill=TEXT, anchor="lm")

        draw_card(d, (734, 122, 1234, 536), accent=AMBER + (120,))
        d.text((984, 156), "SIMPLE PENDULUM", font=F_BADGE, fill=AMBER, anchor="mm")
        d.line((876, 186, 1092, 186), fill=(110, 134, 168), width=5)
        for hx in range(886, 1090, 20):
            d.line((hx, 186, hx + 10, 174), fill=(86, 110, 144), width=2)
        pivot, length = (984, 190), 198
        ang = 0.44 * math.sin(now * 2.55)
        bx, by = pivot[0] + math.sin(ang) * length, pivot[1] + math.cos(ang) * length
        d.arc((pivot[0] - length, pivot[1] - length, pivot[0] + length, pivot[1] + length), 58, 122, fill=(72, 148, 200, 120), width=3)
        for yy in range(202, 385, 16):
            d.line((pivot[0], yy, pivot[0], yy + 8), fill=(90, 115, 150, 130), width=2)
        d.line((pivot[0], pivot[1], bx, by), fill=CYAN, width=4)
        draw_aa_circle(img, bx, by, 34, fill=(251, 191, 36, 55))
        draw_aa_circle(img, bx, by, 23, fill=AMBER + (255,), outline=TEXT + (255,), width=3)
        draw_aa_circle(img, pivot[0], pivot[1], 7, fill=TEXT + (255,))
        ti = min(len(readings) - 1, int(clamp((p - 0.14) / 0.56) * len(readings)))
        draw_pill(d, (802, 448, 1166, 502), fill=CARD_ALT, outline=CYAN, width=2, r=14)
        d.text((984, 475), f"100 oscillations • Trial {ti + 1}/{len(readings)}: {readings[ti]} {unit}", font=F_SMALL_B, fill=TEXT, anchor="mm")

    elif s_idx == 1:
        total = sum(readings)
        _render_step_card(d, (46, 122, 650, 536), "STEP 1 • MEAN", CYAN, sc.get("steps") or [f"Sum = {total} {unit}", f"{total} ÷ {len(readings)} = {mean_val:g} {unit}"], sc.get("formula") or f"Mean = {mean_val:g} {unit}", p)
        draw_card(d, (678, 122, 1234, 536), accent=CYAN + (120,))
        d.text((956, 156), "EQUALIZING TO THE AVERAGE", font=F_BADGE, fill=CYAN, anchor="mm")
        level_t = ease_out_cubic(sub_p(p, 0.52, 0.90))
        grow_t = ease_out_cubic(sub_p(p, 0.05, 0.34))
        lo_v, hi_v = min(readings) - 4, max(readings) + 1.5
        base_y = 446
        for tick in sorted(set([int(min(readings)), int(round(mean_val)), int(max(readings))])):
            ty = int(base_y - (tick - lo_v) / max(1, hi_v - lo_v) * 235)
            if tick == int(round(mean_val)):
                for xx in range(724, 1196, 16):
                    d.line((xx, ty, xx + 9, ty), fill=AMBER, width=2)
            else:
                d.line((724, ty, 1196, ty), fill=(60, 82, 114, 150), width=1)
            d.text((714, ty), str(tick), font=F_BADGE, fill=AMBER if tick == int(round(mean_val)) else MUTED, anchor="rm")
        cols = [CYAN, (86, 204, 242), CORAL, EMERALD]
        for i, val in enumerate(readings[:4]):
            shown = lerp(val, mean_val, level_t)
            bh = (shown - lo_v) / max(1, hi_v - lo_v) * 235 * grow_t
            x0, x1 = 758 + i * 112, 834 + i * 112
            by0 = int(base_y - bh)
            if bh > 4:
                d.rounded_rectangle((x0, by0, x1, base_y), radius=12, fill=lerp_color(cols[i], CYAN, level_t))
                d.text(((x0 + x1) / 2, by0 - 20), f"{shown:.1f}" if 0.05 < level_t < 0.95 else f"{shown:g} {unit}", font=F_SMALL_B, fill=TEXT, anchor="mm")
            d.text(((x0 + x1) / 2, base_y + 24), f"T{i + 1}", font=F_SMALL_B, fill=MUTED, anchor="mm")
        d.line((720, base_y, 1200, base_y), fill=(115, 140, 175), width=3)
        d.text((956, 502), f"All balance at {mean_val:g} {unit}!" if level_t > 0.7 else f"Readings around {mean_val:g} {unit}", font=F_SMALL_B, fill=AMBER if level_t > 0.7 else MUTED, anchor="mm")

    elif s_idx == 2:
        draw_card(d, (46, 122, 1234, 344), accent=AMBER + (120,))
        draw_pill(d, (74, 144, 314, 174), fill=AMBER_DARK, outline=AMBER, width=1, r=15)
        d.text((194, 159), f"STEP 2 • SPREAD FROM {mean_val:g} {unit}", font=F_BADGE, fill=AMBER, anchor="mm")
        d.text((1202, 159), f"Positive distance  |reading − {mean_val:g}|", font=F_SMALL_B, fill=CYAN, anchor="rm")
        lo, hi = min(readings) - 0.5, max(readings) + 0.5
        xl, xr, ny = 128, 1152, 266
        vx = lambda v: xl + (v - lo) / max(1e-6, hi - lo) * (xr - xl)
        d.line((xl - 24, ny, xr + 24, ny), fill=(115, 140, 175), width=4)
        for tk in range(int(math.ceil(lo)), int(math.floor(hi)) + 1):
            tx = vx(tk)
            d.line((tx, ny - 12, tx, ny + 12), fill=EMERALD if tk == mean_val else MUTED, width=3)
            d.text((tx, ny + 34), f"{tk} {unit}", font=F_BODY_B if tk == mean_val else F_SMALL_B, fill=EMERALD if tk == mean_val else TEXT, anchor="mm")
        cxm = vx(mean_val)
        d.line((cxm, 196, cxm, ny + 14), fill=EMERALD, width=3)
        draw_pill(d, (cxm - 58, 182, cxm + 58, 210), fill=EMERALD_DARK, outline=EMERALD, width=2, r=12)
        d.text((cxm, 196), f"MEAN = {mean_val:g}", font=F_BADGE, fill=EMERALD, anchor="mm")
        lanes = [214, 250, 228]
        cols = [CORAL, AMBER, CYAN]
        non_zero = [r for r in readings if r != mean_val][:3]
        for i, rv in enumerate(non_zero):
            ap = ease_out_cubic(sub_p(p, 0.08 + i * 0.12, 0.32 + i * 0.12))
            if ap > 0.01:
                ay, col = lanes[i], cols[i]
                draw_arrow_h(d, cxm, lerp(cxm, vx(rv), ap), ay, col, width=4)
                if ap > 0.55:
                    mx = (cxm + vx(rv)) / 2
                    dv = rv - mean_val
                    lbl = f"|{dv:+g}| = {abs(dv):g} {unit}"
                    draw_pill(d, (mx - 50, ay - 26, mx + 50, ay - 6), fill=(18, 26, 44, 245), outline=col, width=1, r=8)
                    d.text((mx, ay - 16), lbl, font=F_BADGE, fill=col, anchor="mm")
        for rv, col in zip(readings, [CORAL, AMBER, CYAN, EMERALD]):
            draw_aa_circle(img, vx(rv), ny, 10, fill=col + (255,), outline=TEXT + (255,), width=2)
        if p > 0.42:
            d.text((cxm, ny + 60), f"|0| = 0 {unit}", font=F_BADGE, fill=EMERALD, anchor="mm")

        draw_card(d, (46, 366, 760, 536), accent=CYAN + (120,))
        d.text((76, 392), f"ADD ALL {len(readings)} DISTANCES", font=F_BADGE, fill=MUTED)
        devs = [abs(r - mean_val) for r in readings]
        sdev = sum(devs) or 1
        bx = 76
        for i, dv in enumerate(devs):
            sp = ease_out_cubic(sub_p(p, 0.44 + i * 0.08, 0.62 + i * 0.08))
            sw = int((dv / sdev) * 640 * sp)
            if dv > 0 and sw > 6:
                col = [CORAL, AMBER, CYAN, VIOLET][i % 4]
                d.rounded_rectangle((bx, 422, bx + sw - 4, 474), radius=10, fill=col)
                if sp > 0.6:
                    d.text((bx + (sw - 4) / 2, 448), f"{dv:g} {unit}", font=F_BODY_B, fill=(12, 18, 32), anchor="mm")
                bx += sw
        d.text((76, 496), " + ".join(f"{dv:g}" for dv in devs) + f"  =  {sum(devs):g} {unit} total", font=F_BODY_B, fill=TEXT)

        draw_card(d, (786, 366, 1234, 536), accent=AMBER + (160,))
        d.text((1010, 396), "MEAN ABSOLUTE ERROR", font=F_BADGE, fill=AMBER, anchor="mm")
        if p > 0.62:
            d.text((1010, 442), f"{sum(devs):g} {unit}  ÷  {len(readings)}", font=F_EQ, fill=MUTED, anchor="mm")
            d.text((1010, 496), f"=  ± {mae:g} {unit}", font=F_BIG, fill=AMBER, anchor="mm")
        else:
            d.text((1010, 466), "Sum ÷ N = ?", font=F_EQ, fill=DIM, anchor="mm")

    else:
        draw_card(d, (46, 122, 690, 536), accent=AMBER + (150,))
        draw_pill(d, (74, 148, 286, 178), fill=AMBER_DARK, outline=AMBER, width=1, r=15)
        d.text((180, 163), "KEY CONCEPT RULE", font=F_BADGE, fill=AMBER, anchor="mm")
        d.text((76, 200), f"Clock reads in steps of {lc} {unit}", font=F_BODY_B, fill=TEXT)
        d.text((76, 232), "Error can't be more precise than the clock!", font=F_SMALL_B, fill=MUTED)
        ry, rx0, rx1 = 334, 104, 632
        d.line((rx0, ry, rx1, ry), fill=CYAN, width=5)
        for k in range(4):
            tx = rx0 + k * (rx1 - rx0) / 3.0
            d.line((tx, ry - 20, tx, ry + 20), fill=TEXT, width=4)
            d.text((tx, ry + 42), f"{k * lc:g} {unit}", font=F_BODY_B, fill=TEXT, anchor="mm")
        rt = ease_out_cubic(sub_p(p, 0.24, 0.56))
        val_now = lerp(mae, rounded_err, rt)
        px = rx0 + clamp(val_now / max(1e-6, 3 * lc)) * (rx1 - rx0)
        x_orig = rx0 + clamp(mae / max(1e-6, 3 * lc)) * (rx1 - rx0)
        d.line((x_orig, ry - 30, x_orig, ry + 12), fill=CORAL, width=2)
        col_dot = EMERALD if rt > 0.8 else AMBER
        draw_aa_circle(img, px, ry, 14, fill=col_dot + (255,), outline=TEXT + (255,), width=3)
        draw_pill(d, (px - 44, ry - 64, px + 44, ry - 34), fill=EMERALD_DARK if rt > 0.8 else AMBER_DARK, outline=col_dot, width=2, r=10)
        d.text((px, ry - 49), f"{val_now:.1f} {unit}", font=F_SMALL_B, fill=TEXT, anchor="mm")
        draw_pill(d, (76, 408, 660, 502), fill=EMERALD_DARK, outline=EMERALD, width=2, r=18)
        d.text((368, 434), f"ROUND TO {lc} {unit} LEAST COUNT", font=F_BADGE, fill=EMERALD, anchor="mm")
        d.text((368, 472), f"{mean_val:g} ± {mae:g} {unit}   →   {q.get('correct_answer', '')}", font=F_EQ, fill=TEXT, anchor="mm")
        _render_options_panel(img, d, q, p)


def _render_options_panel(img: Image.Image, d: ImageDraw.ImageDraw, q: dict, p: float, box: tuple = (718, 122, 1234, 536)):
    x0, y0, x1, y1 = box
    draw_card(d, box, accent=EMERALD + (170,))
    d.text(((x0 + x1) / 2, y0 + 34), "FINAL ANSWER", font=F_BADGE, fill=EMERALD, anchor="mm")
    options = q.get("options", [])
    # Resolve correct option safely (supports 1-based correct_option_number, 0-based correct_index, and text match)
    if isinstance(q.get("correct_option_number"), int) and 1 <= q["correct_option_number"] <= len(options):
        c_idx = q["correct_option_number"] - 1
    else:
        c_idx = int(q.get("correct_index", 0))
    ans_txt = str(q.get("correct_answer", "")).strip().lower()
    if ans_txt and options and (c_idx >= len(options) or ans_txt not in str(options[c_idx]).lower()):
        for idx, opt in enumerate(options):
            if ans_txt in str(opt).lower():
                c_idx = idx
                break
    reveal = ease_out_cubic(sub_p(p, 0.40, 0.70))
    for i, opt in enumerate(options[:4]):
        oy = y0 + 70 + i * 78
        is_ok = i == c_idx
        if is_ok:
            fc = lerp_color((26, 40, 66), (18, 102, 74), reveal)
            oc = lerp_color((72, 102, 146), EMERALD, reveal)
            tc = TEXT
            bw = 3 if reveal > 0.2 else 2
        else:
            fc = lerp_color((26, 40, 66), (18, 26, 44), reveal)
            oc = lerp_color((72, 102, 146), (42, 56, 78), reveal)
            tc = lerp_color(TEXT, DIM, reveal)
            bw = 1
        draw_pill(d, (x0 + 32, oy, x1 - 32, oy + 62), fill=fc + (255,), outline=oc + (255,), width=bw, r=16)
        txt = wrap_text(d, opt, F_MED, x1 - x0 - 150)[0]
        d.text((x0 + 58, oy + 31), txt, font=F_MED, fill=tc, anchor="lm")
        if is_ok and reveal > 0.15:
            draw_aa_circle(img, x1 - 74, oy + 31, 20, fill=EMERALD + (255,))
            draw_checkmark(d, x1 - 74, oy + 31, 22, sub_p(p, 0.54, 0.84), color=(10, 28, 22), width=5)
    if reveal > 0.65:
        d.text(((x0 + x1) / 2, y1 - 24), q.get("concept_rule", "Verified solution!"), font=F_SMALL_B, fill=EMERALD, anchor="mm")


def _render_generic_right_panel(img: Image.Image, d: ImageDraw.ImageDraw, spec: dict, sc: dict, s_idx: int, p: float, now: float):
    q = spec["question"]
    vd = spec.get("visual_data", {})
    dtype = spec.get("diagram_type", "formula_flow")
    box = (722, 122, 1234, 536)

    if s_idx == 0:
        draw_card(d, box, accent=AMBER + (120,))
        d.text((978, 156), "GIVEN DATA", font=F_BADGE, fill=AMBER, anchor="mm")
        items = q.get("given_items") or sc.get("steps") or ["Read values carefully"]
        y = 192
        for i, it in enumerate(items[:4]):
            rp = ease_out_back(sub_p(p, 0.12 + i * 0.14, 0.36 + i * 0.14))
            if rp <= 0.01:
                continue
            iy = int(y + (1 - min(1.0, rp)) * 18)
            draw_pill(d, (756, iy, 1200, iy + 56), fill=CARD_ALT, outline=CYAN if i == len(items) - 1 else (72, 102, 146, 255), width=2, r=14)
            txt = wrap_text(d, it, F_BODY_B, 405)[0]
            d.text((978, iy + 28), txt, font=F_BODY_B, fill=TEXT, anchor="mm")
            y += 68
        draw_pill(d, (756, 456, 1200, 508), fill=AMBER_DARK, outline=AMBER, width=2, r=14)
        d.text((978, 482), f"GOAL: {q.get('goal', 'Solve clearly')}", font=F_SMALL_B, fill=AMBER, anchor="mm")
    elif dtype == "bars" and vd.get("bar_values"):
        draw_card(d, box, accent=CYAN + (120,))
        d.text((978, 156), "VISUAL COMPARISON", font=F_BADGE, fill=CYAN, anchor="mm")
        vals = [float(v) for v in vd["bar_values"][:5]]
        labs = vd.get("bar_labels") or [f"#{i + 1}" for i in range(len(vals))]
        mx = max(abs(v) for v in vals) or 1.0
        grow = ease_out_cubic(sub_p(p, 0.12, 0.65))
        cols = [CYAN, AMBER, EMERALD, CORAL, VIOLET]
        for i, v in enumerate(vals):
            yy = 205 + i * 56
            d.text((754, yy + 18), str(labs[i])[:10], font=F_SMALL_B, fill=TEXT, anchor="lm")
            d.rounded_rectangle((870, yy + 4, 1140, yy + 32), radius=9, fill=(32, 48, 72))
            bw = int(max(6, (abs(v) / mx) * 268 * grow))
            d.rounded_rectangle((870, yy + 4, 870 + bw, yy + 32), radius=9, fill=cols[i % 5])
            d.text((1204, yy + 18), f"{v:g} {vd.get('bar_unit', '')}".strip(), font=F_SMALL_B, fill=cols[i % 5], anchor="rm")
    elif dtype == "comparison" and vd.get("compare_left", {}).get("title"):
        draw_card(d, box, accent=VIOLET + (130,))
        d.text((978, 156), "KEY COMPARISON", font=F_BADGE, fill=VIOLET, anchor="mm")
        for idx, side in enumerate([vd.get("compare_left", {}), vd.get("compare_right", {})]):
            sx = 752 if idx == 0 else 992
            col = CYAN if idx == 0 else EMERALD
            draw_pill(d, (sx, 200, sx + 212, 492), fill=CARD_ALT, outline=col, width=2, r=18)
            d.text((sx + 106, 240), side.get("title", ""), font=F_SMALL_B, fill=col, anchor="mm")
            d.text((sx + 106, 336), side.get("value", ""), font=F_BIG, fill=TEXT, anchor="mm")
            for j, ln in enumerate(wrap_text(d, side.get("note", ""), F_SMALL, 180)[:3]):
                d.text((sx + 106, 405 + j * 24), ln, font=F_SMALL, fill=MUTED, anchor="mm")
    else:
        draw_card(d, box, accent=CYAN + (120,))
        d.text((978, 156), "STEP FLOW", font=F_BADGE, fill=CYAN, anchor="mm")
        chain = [q.get("goal", "Question"), q.get("concept_rule", "Core Rule"), sc.get("formula", "Solution")]
        for i, node in enumerate(chain):
            ny = 204 + i * 102
            np_ = ease_out_back(sub_p(p, 0.1 + i * 0.22, 0.38 + i * 0.22))
            col = [AMBER, CYAN, EMERALD][i]
            if np_ > 0.01:
                draw_pill(d, (770, ny, 1186, ny + 68), fill=CARD_ALT, outline=col, width=2, r=16)
                d.text((978, ny + 34), wrap_text(d, node, F_BODY_B, 380)[0], font=F_BODY_B, fill=TEXT, anchor="mm")
            if i < 2 and p > 0.28 + i * 0.22:
                d.line((978, ny + 70, 978, ny + 98), fill=col, width=3)
                d.polygon([(978, ny + 100), (971, ny + 88), (985, ny + 88)], fill=col)


def draw_karaoke_subtitle(d: ImageDraw.ImageDraw, text: str, p: float):
    draw_card(d, (46, 556, 1234, 672), r=18, accent=(56, 189, 248, 85), width=2)
    words = str(text).split()
    if not words:
        return
    active_idx = min(len(words) - 1, int(clamp(p / 0.94) * len(words)))
    space_w = text_w(d, " ", F_BODY_B)
    lines, cur, cur_w = [], [], 0
    for idx, w in enumerate(words):
        ww = text_w(d, w, F_BODY_B)
        needed = ww if not cur else cur_w + space_w + ww
        if needed <= 1120:
            cur.append((idx, w, ww))
            cur_w = needed
        else:
            lines.append((cur, cur_w))
            cur, cur_w = [(idx, w, ww)], ww
    if cur:
        lines.append((cur, cur_w))
    lines = lines[:2]
    y = 614 - (len(lines) - 1) * 18
    for ln_words, ln_w in lines:
        x = 640 - ln_w / 2
        for idx, w, ww in ln_words:
            if idx == active_idx:
                draw_pill(d, (x - 6, y - 16, x + ww + 6, y + 18), fill=CYAN_DARK, outline=CYAN, width=1, r=8)
                col = TEXT
            elif idx < active_idx:
                col = (224, 236, 252)
            else:
                col = (128, 148, 178)
            d.text((x, y), w, font=F_BODY_B, fill=col, anchor="lm")
            x += ww + space_w
        y += 36


def _render_concept_mode(img: Image.Image, d: ImageDraw.ImageDraw, spec: dict, sc: dict, s_idx: int, p: float, now: float):
    """Purpose-built 4-scene step-by-step Concept Explainer layout."""
    c = spec.get("concept", {})
    vd = spec.get("visual_data", {})
    dtype = spec.get("diagram_type", "formula_flow")
    badge = sc.get("badge", f"PART {s_idx + 1}")
    cname = c.get("name") or spec.get("title", "Core Concept")

    # Left Card: step-by-step explanation tailored per scene
    badge_c = [CYAN, EMERALD, AMBER, VIOLET][s_idx % 4]
    _render_step_card(
        d,
        (46, 122, 696, 536),
        badge,
        badge_c,
        sc.get("steps") or [c.get("analogy", "")],
        sc.get("formula") or c.get("core_formula", ""),
        p,
    )

    box = (722, 122, 1234, 536)
    total_sc = len(spec.get("scenes", []))
    is_last = s_idx == total_sc - 1
    if s_idx == 0:
        # Scene 1: Concept Hook + Real-life Analogy Card
        draw_card(d, box, accent=CYAN + (140,))
        d.text((978, 156), "CONCEPT INTUITION", font=F_BADGE, fill=CYAN, anchor="mm")
        draw_pill(d, (756, 186, 1200, 266), fill=CYAN_DARK, outline=CYAN, width=2, r=18)
        name_lines = wrap_text(d, cname, F_EQ, 410)[:2]
        ny = 226 - (len(name_lines) - 1) * 16
        for j, ln in enumerate(name_lines):
            d.text((978, ny + j * 34), ln, font=F_EQ, fill=TEXT, anchor="mm")

        ap = ease_out_cubic(sub_p(p, 0.22, 0.55))
        if ap > 0.01:
            ay = int(294 + (1 - ap) * 18)
            draw_pill(d, (756, ay, 1200, ay + 126), fill=CARD_ALT, outline=AMBER, width=2, r=16)
            d.text((978, ay + 24), "THINK OF IT LIKE THIS", font=F_BADGE, fill=AMBER, anchor="mm")
            alines = wrap_text(d, c.get("analogy", "A simple mental model makes it click."), F_SMALL_B, 404)[:4]
            for j, ln in enumerate(alines):
                d.text((978, ay + 52 + j * 22), ln, font=F_SMALL_B, fill=TEXT, anchor="mm")

        rp = ease_out_back(sub_p(p, 0.58, 0.85))
        if rp > 0.01:
            ry = int(444 + (1 - min(1.0, rp)) * 18)
            draw_pill(d, (756, ry, 1200, ry + 62), fill=EMERALD_DARK, outline=EMERALD, width=2, r=14)
            d.text((978, ry + 31), "Intuition  →  Rule  →  Example  →  Trap", font=F_SMALL_B, fill=EMERALD, anchor="mm")

    elif (not is_last) and dtype == "comparison" and vd.get("compare_left", {}).get("title") and s_idx in (1, 2):
        draw_card(d, box, accent=VIOLET + (130,))
        d.text((978, 156), "SIDE-BY-SIDE COMPARISON", font=F_BADGE, fill=VIOLET, anchor="mm")
        for idx, side in enumerate([vd.get("compare_left", {}), vd.get("compare_right", {})]):
            sx = 752 if idx == 0 else 992
            col = CYAN if idx == 0 else EMERALD
            sp = ease_out_back(sub_p(p, 0.12 + idx * 0.22, 0.45 + idx * 0.22))
            if sp <= 0.01:
                continue
            draw_pill(d, (sx, 200, sx + 212, 496), fill=CARD_ALT, outline=col, width=2, r=18)
            d.text((sx + 106, 238), wrap_text(d, side.get("title", ""), F_BODY_B, 190)[0], font=F_BODY_B, fill=col, anchor="mm")
            val_lines = wrap_text(d, side.get("value", ""), F_MED, 186)[:2]
            for j, vl in enumerate(val_lines):
                d.text((sx + 106, 322 + j * 30), vl, font=F_MED, fill=TEXT, anchor="mm")
            for j, ln in enumerate(wrap_text(d, side.get("note", ""), F_SMALL, 182)[:4]):
                d.text((sx + 106, 398 + j * 24), ln, font=F_SMALL, fill=MUTED, anchor="mm")

    elif (not is_last) and dtype == "bars" and vd.get("bar_values") and s_idx in (1, 2):
        draw_card(d, box, accent=CYAN + (120,))
        d.text((978, 156), "VISUAL COMPARISON", font=F_BADGE, fill=CYAN, anchor="mm")
        vals = [float(v) for v in vd["bar_values"][:5]]
        labs = vd.get("bar_labels") or [f"#{i + 1}" for i in range(len(vals))]
        mx = max(abs(v) for v in vals) or 1.0
        grow = ease_out_cubic(sub_p(p, 0.12, 0.65))
        cols = [CYAN, AMBER, EMERALD, CORAL, VIOLET]
        for i, v in enumerate(vals):
            yy = 205 + i * 56
            d.text((754, yy + 18), str(labs[i])[:10], font=F_SMALL_B, fill=TEXT, anchor="lm")
            d.rounded_rectangle((870, yy + 4, 1140, yy + 32), radius=9, fill=(32, 48, 72))
            bw = int(max(6, (abs(v) / mx) * 268 * grow))
            d.rounded_rectangle((870, yy + 4, 870 + bw, yy + 32), radius=9, fill=cols[i % 5])
            d.text((1204, yy + 18), f"{v:g} {vd.get('bar_unit', '')}".strip(), font=F_SMALL_B, fill=cols[i % 5], anchor="rm")

    elif not is_last:
        # Clean animated Rule / Worked Example Step Flow
        is_example = sc.get("kind") == "concept_example"
        draw_card(d, box, accent=(AMBER if is_example else EMERALD) + (130,))
        title = "EXAMPLE IN ACTION" if is_example else "CORE LAW & MEANING"
        d.text((978, 156), title, font=F_BADGE, fill=AMBER if is_example else EMERALD, anchor="mm")
        if not is_example:
            st = sc.get("steps") or []
            nodes = [
                (st[0] if len(st) > 0 else cname, AMBER),
                (st[1] if len(st) > 1 else (c.get("core_formula") or sc.get("formula", "Core Rule")), CYAN),
                (sc.get("formula") or c.get("symbols_note") or "Apply with SI units", EMERALD),
            ]
        else:
            st = sc.get("steps") or []
            nodes = [
                (st[0] if len(st) > 0 else "Substitute given values", AMBER),
                (st[1] if len(st) > 1 else "Simplify step by step", CYAN),
                (sc.get("formula") or "Result verified", EMERALD),
            ]
        for i, (txt, col) in enumerate(nodes):
            ny = 200 + i * 104
            np_ = ease_out_back(sub_p(p, 0.08 + i * 0.22, 0.36 + i * 0.22))
            if np_ > 0.01:
                draw_pill(d, (760, ny, 1196, ny + 72), fill=CARD_ALT, outline=col, width=2, r=16)
                wrapped = wrap_text(d, txt, F_BODY_B, 404)[:2]
                ty = ny + 36 - (len(wrapped) - 1) * 13
                for j, ln in enumerate(wrapped):
                    d.text((978, ty + j * 26), ln, font=F_BODY_B, fill=TEXT, anchor="mm")
            if i < 2 and p > 0.28 + i * 0.22:
                d.line((978, ny + 74, 978, ny + 100), fill=col, width=3)
                d.polygon([(978, ny + 102), (971, ny + 90), (985, ny + 90)], fill=col)

    else:
        # Scene 4: Exam Takeaway Summary (Golden Rule + Exam Trap + Takeaways + Vector Checkmark!)
        draw_card(d, box, accent=EMERALD + (160,))
        d.text((978, 156), "REMEMBER FOR EXAMS", font=F_BADGE, fill=EMERALD, anchor="mm")

        takeaways = c.get("takeaways") or [c.get("golden_rule", "Master the core law")]
        y = 190
        for i, tk in enumerate(takeaways[:3]):
            tp = ease_out_cubic(sub_p(p, 0.08 + i * 0.16, 0.30 + i * 0.16))
            if tp <= 0.01:
                continue
            ty = int(y + (1 - tp) * 16)
            draw_pill(d, (754, ty, 1202, ty + 58), fill=CARD_ALT, outline=CYAN if i < 2 else EMERALD, width=2, r=14)
            draw_aa_circle(img, 782, ty + 29, 14, fill=EMERALD + (255,))
            draw_checkmark(d, 782, ty + 29, 15, sub_p(p, 0.18 + i * 0.16, 0.42 + i * 0.16), color=(10, 28, 22), width=4)
            tline = wrap_text(d, tk, F_SMALL_B, 378)[:2]
            text_y = ty + 29 - (len(tline) - 1) * 10
            for j, ln in enumerate(tline):
                d.text((810, text_y + j * 21), ln, font=F_SMALL_B, fill=TEXT, anchor="lm")
            y += 68

        # Trap to avoid callout
        tr_p = ease_out_back(sub_p(p, 0.48, 0.78))
        if tr_p > 0.01:
            ty = int(412 + (1 - min(1.0, tr_p)) * 18)
            draw_pill(d, (754, ty, 1202, ty + 96), fill=(72, 22, 34, 240), outline=CORAL, width=2, r=16)
            d.text((978, ty + 24), "COMMON EXAM TRAP TO AVOID", font=F_BADGE, fill=CORAL, anchor="mm")
            tlines = wrap_text(d, c.get("exam_trap", "Check units and signs carefully!"), F_SMALL_B, 412)[:3]
            for j, ln in enumerate(tlines):
                d.text((978, ty + 48 + j * 21), ln, font=F_SMALL_B, fill=TEXT, anchor="mm")


def render_frame(spec: dict, sc: dict, s_idx: int, local_p: float, now: float, total_dur: float) -> Image.Image:
    if spec.get("diagram_type") == "optics_reallife":
        from optics_reallife_anim import render_reallife_optics_frame
        return render_reallife_optics_frame(spec, sc, s_idx, local_p, now, total_dur)
    if spec.get("diagram_type") == "optics_anim" and spec.get("presentation_style") != "step_cards":
        from optics_anim import render_optics_frame
        return render_optics_frame(spec, sc, s_idx, local_p, now, total_dur)
    if spec.get("mode") == "concept" and spec.get("presentation_style", "teacher_callout") != "step_cards":
        from visual_scene_engine import render_visual_scene_frame
        return render_visual_scene_frame(spec, sc, s_idx, local_p, now, total_dur)

    img = BG_BASE.copy()
    d = ImageDraw.Draw(img, "RGBA")
    scenes = spec["scenes"]

    # Header (clean — no part pills or technical clutter)
    d.text((48, 30), str(spec.get("topic", "EXPLAINER VIDEO")).upper(), font=F_BADGE, fill=CYAN, anchor="lm")
    d.text((48, 70), sc.get("heading", spec.get("title", "")), font=F_TITLE, fill=TEXT, anchor="lm")
    badge = sc.get("badge", "")
    d.text((1232, 48), f"{int(now):02d}s / {int(round(total_dur)):02d}s", font=F_SMALL_B, fill=MUTED, anchor="rm")
    d.line((46, 102, 1234, 102), fill=(48, 70, 104, 180), width=2)

    if spec.get("mode") == "concept":
        _render_concept_mode(img, d, spec, sc, s_idx, local_p, now)
    elif spec.get("diagram_type") == "pendulum_error":
        _render_pendulum_scene(img, d, spec, sc, s_idx, local_p, now)
    else:
        q = spec["question"]
        if s_idx == len(scenes) - 1 or sc.get("kind") == "answer_reveal":
            _render_step_card(d, (46, 122, 690, 536), "GOLDEN RULE", AMBER, sc.get("steps") or [q.get("concept_rule", "")], sc.get("formula") or q.get("correct_answer", ""), local_p)
            _render_options_panel(img, d, q, local_p)
        else:
            badge_c = [CYAN, EMERALD, AMBER][s_idx % 3]
            _render_step_card(d, (46, 122, 696, 536), badge, badge_c, sc.get("steps") or [q.get("short_prompt", "")], sc.get("formula", ""), local_p)
            _render_generic_right_panel(img, d, spec, sc, s_idx, local_p, now)

    draw_karaoke_subtitle(d, sc.get("narration", ""), local_p)

    # Clean continuous bottom progress bar (no scene dividers)
    draw_pill(d, (46, 690, 1234, 702), fill=(30, 44, 68), width=0, r=6)
    pw = int(1188 * clamp(now / max(0.001, total_dur)))
    if pw > 12:
        draw_pill(d, (46, 690, 46 + pw, 702), fill=CYAN, width=0, r=6)

    if local_p < 0.06 and s_idx > 0:
        alpha = int((1.0 - local_p / 0.06) * 90)
        img = Image.alpha_composite(img, Image.new("RGBA", (W, H), (10, 15, 30, alpha)))

    return img.convert("RGB")


def _wav_pcm_and_duration(wav_path: Path) -> tuple[bytes, float]:
    raw = wav_path.read_bytes()
    idx = raw.find(b"data")
    if idx != -1 and idx + 8 <= len(raw):
        pcm = raw[idx + 8 :]
    else:
        with wave.open(str(wav_path), "rb") as w:
            pcm = w.readframes(w.getnframes())
    return pcm, len(pcm) / float(SAMPLE_RATE * 2)


def _time_stretch_pcm(pcm: bytes, speed: float) -> tuple[bytes, float]:
    if abs(speed - 1.0) < 0.01:
        return pcm, len(pcm) / float(SAMPLE_RATE * 2)
    samples = np.frombuffer(pcm, dtype=np.int16).reshape(1, -1)
    g = av.filter.Graph()
    abuf = g.add_abuffer(format="s16", sample_rate=SAMPLE_RATE, layout="mono", time_base=Fraction(1, SAMPLE_RATE))
    tempo = g.add("atempo", f"{min(2.0, max(0.5, speed)):.4f}")
    asink = g.add("abuffersink")
    abuf.link_to(tempo)
    tempo.link_to(asink)
    g.configure()
    frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
    frame.sample_rate = SAMPLE_RATE
    frame.pts = 0
    abuf.push(frame)
    abuf.push(None)
    chunks = []
    while True:
        try:
            chunks.append(asink.pull().to_ndarray().reshape(-1).astype(np.int16).tobytes())
        except (av.error.EOFError, av.error.BlockingIOError):
            break
    out_pcm = b"".join(chunks)
    return out_pcm, len(out_pcm) / float(SAMPLE_RATE * 2)


def synthesize_audio_only(
    spec: dict[str, Any],
    out_dir: Path,
    *,
    deepgram_api_key: str | None = None,
    voice_model: str = "aura-2-thalia-en",
    use_tts: bool = True,
) -> dict[str, Any]:
    """Fast (~2-4s) audio + scene-timing builder for the instant 60fps browser Canvas player (ZERO MP4 render cost!)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    scenes = spec.get("scenes") or []
    if not scenes:
        raise ValueError("Script has no scenes.")
    dg_key = deepgram_api_key or os.environ.get("DEEPGRAM_API_KEY")
    dg_stats: dict[str, Any] = {"used": False, "model": voice_model, "characters": 0, "cost_usd": 0.0, "tempo_speed": 1.0}
    audio_path: Path | None = None

    if use_tts and dg_key:
        adir = out_dir / "audio"
        adir.mkdir(parents=True, exist_ok=True)
        raw_clips = []
        total_chars = 0
        for sc in scenes:
            wav_path = adir / f"scene_{sc['id']}.wav"
            url = f"https://api.deepgram.com/v1/speak?model={voice_model}&encoding=linear16&sample_rate={SAMPLE_RATE}&container=wav"
            r = requests.post(
                url,
                headers={
                    "Authorization": f"Token {dg_key}",
                    "Content-Type": "application/json",
                    "Connection": "close",
                },
                json={"text": sc["narration"]},
                timeout=(10, 25),
            )
            r.raise_for_status()
            wav_path.write_bytes(r.content)
            total_chars += int(r.headers.get("dg-char-count") or len(sc["narration"]))
            pcm, dur = _wav_pcm_and_duration(wav_path)
            raw_clips.append((sc, pcm, dur))

        target_max = max(15.0, min(120.0, float(spec.get("target_duration_sec") or TARGET_MAX_SEC)))
        raw_speech = sum(d for _, _, d in raw_clips)
        cursor = 0.0
        combined = bytearray()
        if spec.get("equal_slots") and len(raw_clips) > 0:
            slot_sec = target_max / float(len(raw_clips))
            slot_samples = int(round(slot_sec * SAMPLE_RATE))
            lead_samples = int(round(0.22 * SAMPLE_RATE))
            max_clip = max(1.5, slot_sec - 0.55)
            speeds = []
            for sc, pcm, raw_d in raw_clips:
                # Speak at calm BASE_SLOW_PACE (0.88x) whenever clip fits cleanly inside slot!
                if raw_d / BASE_SLOW_PACE <= max_clip:
                    sc_speed = BASE_SLOW_PACE
                elif raw_d <= max_clip:
                    sc_speed = raw_d / max_clip
                else:
                    sc_speed = min(1.25, raw_d / max_clip)
                speeds.append(sc_speed)
                stretched, dur = _time_stretch_pcm(pcm, sc_speed)
                pcm_samples = np.frombuffer(stretched, dtype=np.int16)
                buf = np.zeros(slot_samples, dtype=np.int16)
                usable = min(len(pcm_samples), max(0, slot_samples - lead_samples))
                buf[lead_samples : lead_samples + usable] = pcm_samples[:usable]
                combined.extend(buf.tobytes())
                sc["start_sec"] = round(cursor, 3)
                sc["audio_sec"] = round(dur, 3)
                cursor += slot_sec
                sc["end_sec"] = round(cursor, 3)
            speed = sum(speeds) / max(1, len(speeds))
        else:
            pad_total = GAP_SEC * max(0, len(raw_clips) - 1) + TAIL_HOLD_SEC
            max_speech = max(5.0, (target_max + 4.5) - pad_total)
            if raw_speech / BASE_SLOW_PACE <= max_speech:
                speed = BASE_SLOW_PACE
            else:
                speed = min(0.96, max(BASE_SLOW_PACE, raw_speech / max_speech))
            for idx, (sc, pcm, _) in enumerate(raw_clips):
                stretched, dur = _time_stretch_pcm(pcm, speed)
                combined.extend(stretched)
                pad = TAIL_HOLD_SEC if idx == len(raw_clips) - 1 else GAP_SEC
                combined.extend(b"\x00" * (int(SAMPLE_RATE * pad) * 2))
                sc["start_sec"] = round(cursor, 3)
                sc["audio_sec"] = round(dur, 3)
                cursor += dur + pad
                sc["end_sec"] = round(cursor, 3)

        audio_path = adir / "full.wav"
        with wave.open(str(audio_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(bytes(combined))
        rate = DG_RATES.get(voice_model, 0.030)
        dg_stats = {
            "used": True,
            "model": voice_model,
            "characters": total_chars,
            "raw_speech_sec": round(raw_speech, 2),
            "tempo_speed": round(speed, 3),
            "cost_usd": round((total_chars / 1000.0) * rate, 6),
        }
        total_dur = cursor
    else:
        target_sec = float(spec.get("target_duration_sec") or 60.0)
        per_scene = target_sec / max(1, len(scenes))
        cursor = 0.0
        for sc in scenes:
            sc["start_sec"] = round(cursor, 3)
            cursor += per_scene
            sc["end_sec"] = round(cursor, 3)
        total_dur = cursor

    spec["duration_seconds"] = round(total_dur, 3)
    (out_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "mode": "canvas_live",
        "has_audio": bool(audio_path and audio_path.exists()),
        "duration_seconds": round(total_dur, 2),
        "deepgram": dg_stats,
    }


def synthesize_and_render(
    spec: dict[str, Any],
    out_dir: Path,
    *,
    video_name: str = "video.mp4",
    deepgram_api_key: str | None = None,
    voice_model: str = "aura-2-thalia-en",
    use_tts: bool = True,
    progress_cb: Callable[[str, float], None] | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    scenes = spec["scenes"]
    dg_key = deepgram_api_key or os.environ.get("DEEPGRAM_API_KEY")
    full_wav: Path | None = None
    dg_stats = {"used": False, "model": voice_model, "characters": 0, "cost_usd": 0.0, "tempo_speed": 1.0}

    if use_tts and dg_key:
        if progress_cb:
            progress_cb("Synthesizing voiceover via Deepgram...", 0.25)
        adir = out_dir / "audio"
        adir.mkdir(parents=True, exist_ok=True)
        raw_clips = []
        total_chars = 0
        for sc in scenes:
            wav_path = adir / f"scene_{sc['id']}.wav"
            url = f"https://api.deepgram.com/v1/speak?model={voice_model}&encoding=linear16&sample_rate={SAMPLE_RATE}&container=wav"
            r = requests.post(
                url,
                headers={
                    "Authorization": f"Token {dg_key}",
                    "Content-Type": "application/json",
                    "Connection": "close",
                },
                json={"text": sc["narration"]},
                timeout=(10, 25),
            )
            r.raise_for_status()
            wav_path.write_bytes(r.content)
            total_chars += int(r.headers.get("dg-char-count") or len(sc["narration"]))
            pcm, dur = _wav_pcm_and_duration(wav_path)
            raw_clips.append((sc, pcm, dur))

        target_max = float(spec.get("target_duration_sec") or TARGET_MAX_SEC)
        target_max = max(15.0, min(120.0, target_max))
        raw_speech = sum(d for _, _, d in raw_clips)
        cursor = 0.0
        combined = bytearray()
        if spec.get("equal_slots") and len(raw_clips) > 0:
            # Fixed equal-time chapters (e.g. 60s / 6 scenes = 10s each -> exact 20s + 20s + 20s split!)
            slot_sec = target_max / float(len(raw_clips))
            slot_samples = int(round(slot_sec * SAMPLE_RATE))
            lead_samples = int(round(0.18 * SAMPLE_RATE))
            max_clip = max(1.5, slot_sec - 0.35)
            speeds = []
            for idx, (sc, pcm, raw_d) in enumerate(raw_clips):
                sc_speed = 1.0 if raw_d <= max_clip else min(1.38, raw_d / max_clip)
                speeds.append(sc_speed)
                stretched, dur = _time_stretch_pcm(pcm, sc_speed)
                # Place clip inside exact slot_samples buffer with gentle lead-in and pause tail
                pcm_samples = np.frombuffer(stretched, dtype=np.int16)
                buf = np.zeros(slot_samples, dtype=np.int16)
                usable = min(len(pcm_samples), max(0, slot_samples - lead_samples))
                buf[lead_samples : lead_samples + usable] = pcm_samples[:usable]
                combined.extend(buf.tobytes())
                sc["start_sec"] = round(cursor, 3)
                sc["audio_sec"] = round(dur, 3)
                cursor += slot_sec
                sc["end_sec"] = round(cursor, 3)
            speed = sum(speeds) / max(1, len(speeds))
        else:
            pad_total = GAP_SEC * max(0, len(raw_clips) - 1) + TAIL_HOLD_SEC
            max_speech = max(5.0, (target_max - 0.5) - pad_total)
            speed = 1.0 if raw_speech <= max_speech else min(1.38, raw_speech / max_speech)
            for idx, (sc, pcm, _) in enumerate(raw_clips):
                stretched, dur = _time_stretch_pcm(pcm, speed)
                combined.extend(stretched)
                pad = TAIL_HOLD_SEC if idx == len(raw_clips) - 1 else GAP_SEC
                combined.extend(b"\x00" * (int(SAMPLE_RATE * pad) * 2))
                sc["start_sec"] = round(cursor, 3)
                sc["audio_sec"] = round(dur, 3)
                cursor += dur + pad
                sc["end_sec"] = round(cursor, 3)

        full_wav = adir / "full.wav"
        with wave.open(str(full_wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(bytes(combined))

        rate = DG_RATES.get(voice_model, 0.030)
        dg_stats = {
            "used": True,
            "model": voice_model,
            "characters": total_chars,
            "raw_speech_sec": round(raw_speech, 2),
            "tempo_speed": round(speed, 3),
            "cost_usd": round((total_chars / 1000.0) * rate, 6),
        }
        total_dur = cursor
    else:
        # Silent timed mode matches the user's selected duration tier evenly across scenes
        target_sec = float(spec.get("target_duration_sec") or (60.0 if len(scenes) >= 6 else 28.0))
        per_scene = target_sec / max(1, len(scenes))
        cursor = 0.0
        for sc in scenes:
            sc["start_sec"] = round(cursor, 3)
            cursor += per_scene
            sc["end_sec"] = round(cursor, 3)
        total_dur = cursor

    spec["duration_seconds"] = round(total_dur, 3)
    (out_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")

    out_mp4 = out_dir / video_name
    total_frames = int(round(total_dur * FPS))
    output = av.open(str(out_mp4), mode="w")
    vstream = output.add_stream("libx264", rate=FPS)
    vstream.width = W
    vstream.height = H
    vstream.pix_fmt = "yuv420p"
    vstream.time_base = Fraction(1, FPS)
    vstream.options = {"crf": "20", "preset": "veryfast"}

    astream = None
    if full_wav and full_wav.exists():
        astream = output.add_stream("aac", rate=48000)
        astream.layout = "stereo"
        astream.time_base = Fraction(1, 48000)

    if progress_cb:
        progress_cb("Rendering H.264 frames...", 0.45)

    for fno in range(total_frames):
        now = fno / FPS
        s_idx = len(scenes) - 1
        active = scenes[-1]
        for i, sc in enumerate(scenes):
            if float(sc["start_sec"]) <= now < float(sc["end_sec"]):
                s_idx, active = i, sc
                break
        st, en = float(active["start_sec"]), float(active["end_sec"])
        local_p = clamp((now - st) / max(0.001, en - st))
        rgb = render_frame(spec, active, s_idx, local_p, now, total_dur)
        vf = av.VideoFrame.from_ndarray(np.asarray(rgb), format="rgb24")
        vf.pts = fno
        vf.time_base = Fraction(1, FPS)
        for pkt in vstream.encode(vf):
            output.mux(pkt)
        if progress_cb and fno % 60 == 0:
            progress_cb(f"Rendering frame {fno}/{total_frames}...", 0.45 + 0.45 * (fno / max(1, total_frames)))

    for pkt in vstream.encode(None):
        output.mux(pkt)

    if astream is not None and full_wav is not None:
        if progress_cb:
            progress_cb("Muxing AAC audio...", 0.93)
        src = av.open(str(full_wav), mode="r")
        ain = next(s for s in src.streams if s.type == "audio")
        resampler = av.AudioResampler(format="fltp", layout="stereo", rate=48000, frame_size=1024)
        cursor_pts = 0
        for dec in src.decode(ain):
            conv = resampler.resample(dec)
            if conv is None:
                continue
            for af in (conv if isinstance(conv, list) else [conv]):
                af.pts = cursor_pts
                af.time_base = Fraction(1, 48000)
                cursor_pts += af.samples
                for pkt in astream.encode(af):
                    output.mux(pkt)
        tail = resampler.resample(None)
        if tail is not None:
            for af in (tail if isinstance(tail, list) else [tail]):
                af.pts = cursor_pts
                af.time_base = Fraction(1, 48000)
                cursor_pts += af.samples
                for pkt in astream.encode(af):
                    output.mux(pkt)
        for pkt in astream.encode(None):
            output.mux(pkt)
        src.close()

    output.close()
    return {
        "mp4_path": str(out_mp4),
        "duration_seconds": round(total_dur, 2),
        "within_30s": total_dur <= 30.0,
        "within_60s": total_dur <= 60.5,
        "frames": total_frames,
        "size_bytes": out_mp4.stat().st_size,
        "deepgram": dg_stats,
    }
