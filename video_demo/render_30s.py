"""High-craft step-by-step <=30s student physics explainer renderer (H.264 + AAC via PyAV).

Features:
- Pre-rendered midnight gradient + subtle dot grid background with soft glow.
- Crisp 2x-friendly anti-aliased vector graphics (swinging pendulum, clock dial, leveling bars,
  number line with sliding distance brackets, least-count ruler, rolling rounding transition,
  and stroke-drawn animated vector checkmark — zero missing-glyph boxes!).
- Step-by-step choreographed animations tied directly to each scene's Deepgram audio timing.
- Smooth scene fade transitions & real-time word-highlighted karaoke captions.
"""

import json
import math
import os
import sys
import wave
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 30
MAX_TOTAL_SEC = 29.5
DG_MODEL = "aura-2-thalia-en"
DG_RATE_PER_1K_CHARS = 0.030
SAMPLE_RATE = 24000
GAP_SEC = 0.18
TAIL_HOLD_SEC = 0.45
TARGET_MAX_SEC = 29.4

# Modern dark-mode EdTech palette
BG_TOP = np.array([10, 15, 30], dtype=np.float32)
BG_BOT = np.array([16, 26, 48], dtype=np.float32)
CARD = (20, 30, 52, 235)
CARD_ALT = (26, 40, 66, 245)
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


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    if bold:
        paths = [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/calibrib.ttf",
        ]
    else:
        paths = [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
        ]
    for p in paths:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


F_BADGE = load_font(15, True)
F_SMALL = load_font(18, False)
F_SMALL_B = load_font(18, True)
F_BODY = load_font(22, False)
F_BODY_B = load_font(22, True)
F_MED = load_font(26, True)
F_TITLE = load_font(34, True)
F_EQ = load_font(30, True)
F_BIG = load_font(44, True)
F_HUGE = load_font(54, True)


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


def sub_p(p: float, start: float, end: float) -> float:
    if end <= start:
        return 1.0 if p >= end else 0.0
    return clamp((p - start) / (end - start))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def lerp_color(c1: tuple, c2: tuple, t: float) -> tuple:
    t = clamp(t)
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def make_background() -> Image.Image:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    arr = np.broadcast_to(BG_TOP[None, None, :] * (1.0 - ys) + BG_BOT[None, None, :] * ys, (H, W, 3)).copy()
    # Soft radial cyan glow top-left and emerald/violet glow bottom-right
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g1 = np.exp(-(((xx - 260) / 480) ** 2 + ((yy - 160) / 340) ** 2))
    g2 = np.exp(-(((xx - 1040) / 460) ** 2 + ((yy - 430) / 340) ** 2))
    arr[:, :, 0] += g1 * 10 + g2 * 6
    arr[:, :, 1] += g1 * 32 + g2 * 26
    arr[:, :, 2] += g1 * 48 + g2 * 40
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(32, W, 48):
        for y in range(32, H, 48):
            d.ellipse((x - 1, y - 1, x + 1, y + 1), fill=(110, 145, 195, 28))
    return img


BG_BASE = make_background()


def text_w(draw: ImageDraw.ImageDraw, s: str, font: ImageFont.FreeTypeFont) -> int:
    b = draw.textbbox((0, 0), s, font=font)
    return b[2] - b[0]


def draw_pill(draw: ImageDraw.ImageDraw, box: tuple, fill: tuple, outline: tuple = None, width: int = 2, r: int = 16):
    draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def draw_card(draw: ImageDraw.ImageDraw, box: tuple, r: int = 22, accent: tuple = BORDER, width: int = 2):
    # Subtle drop shadow
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0 + 4, y0 + 7, x1 + 4, y1 + 7), radius=r, fill=(4, 8, 18, 110))
    draw.rounded_rectangle(box, radius=r, fill=CARD, outline=accent, width=width)


def draw_arrow_h(draw: ImageDraw.ImageDraw, x_start: float, x_end: float, y: float, color: tuple, width: int = 4):
    if abs(x_end - x_start) < 2:
        return
    draw.line((x_start, y, x_end, y), fill=color, width=width)
    direction = 1 if x_end > x_start else -1
    head = 10
    draw.polygon(
        [
            (x_end, y),
            (x_end - direction * head, y - 7),
            (x_end - direction * head, y + 7),
        ],
        fill=color,
    )


def draw_checkmark(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, progress: float, color: tuple, width: int = 5):
    """Smooth stroke-drawn vector checkmark — crisp at any scale, never a missing glyph."""
    p = clamp(progress)
    if p <= 0:
        return
    p0 = (cx - size * 0.45, cy + size * 0.04)
    p1 = (cx - size * 0.12, cy + size * 0.36)
    p2 = (cx + size * 0.46, cy - size * 0.32)
    if p < 0.45:
        t = p / 0.45
        mid = (lerp(p0[0], p1[0], t), lerp(p0[1], p1[1], t))
        draw.line([p0, mid], fill=color, width=width, joint="curve")
    else:
        t = (p - 0.45) / 0.55
        end = (lerp(p1[0], p2[0], t), lerp(p1[1], p2[1], t))
        draw.line([p0, p1, end], fill=color, width=width, joint="curve")


def draw_clock_icon(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float, t: float, accent: tuple = AMBER):
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(18, 28, 48, 255), outline=accent, width=3)
    for k in range(12):
        ang = k * math.pi / 6.0 - math.pi / 2.0
        r_in = radius * (0.72 if k % 3 == 0 else 0.82)
        draw.line(
            (
                cx + math.cos(ang) * r_in,
                cy + math.sin(ang) * r_in,
                cx + math.cos(ang) * (radius * 0.92),
                cy + math.sin(ang) * (radius * 0.92),
            ),
            fill=TEXT if k % 3 == 0 else MUTED,
            width=2,
        )
    # Ticking hand (1-second discrete step to illustrate least count = 1 s!)
    step_sec = math.floor(t * 2.0) % 12
    ang = step_sec * math.pi / 6.0 - math.pi / 2.0
    draw.line(
        (cx, cy, cx + math.cos(ang) * radius * 0.68, cy + math.sin(ang) * radius * 0.68),
        fill=CYAN,
        width=3,
    )
    draw.ellipse((cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5), fill=accent)


def draw_aa_circle(img: Image.Image, cx: float, cy: float, r: float, fill: tuple, outline: tuple = None, width: int = 0):
    """Draw a smooth anti-aliased circle using a tiny 2x supersampled patch."""
    pad = int(width + 4)
    side = int(math.ceil((r + pad) * 2))
    hi = Image.new("RGBA", (side * 2, side * 2), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hi)
    hd.ellipse(
        (pad * 2, pad * 2, (side - pad) * 2, (side - pad) * 2),
        fill=fill,
        outline=outline,
        width=width * 2,
    )
    lo = hi.resize((side, side), Image.Resampling.LANCZOS)
    img.alpha_composite(lo, (int(round(cx - side / 2)), int(round(cy - side / 2))))


def render_scene_1(img: Image.Image, d: ImageDraw.ImageDraw, q: dict, p: float, now: float):
    """Scene 1: Read the question clearly + pendulum & 4 readings popping in step-by-step."""
    # Left Card: Question Breakdown
    draw_card(d, (46, 122, 706, 536), accent=(56, 189, 248, 120))
    draw_pill(d, (74, 148, 224, 178), fill=CYAN_DARK, outline=CYAN, width=1, r=15)
    d.text((149, 163), "THE QUESTION", font=F_BADGE, fill=CYAN, anchor="mm")

    # Prompt line 1 & 2 revealed smoothly
    a1 = ease_out_cubic(sub_p(p, 0.0, 0.25))
    y_off = int((1 - a1) * 18)
    prompt = q.get("short_prompt", "Find the reported mean time of 100 pendulum oscillations.")
    # Word-wrap into left card
    words, lines, cur = prompt.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_w(d, trial, F_BODY_B) <= 600:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    for i, ln in enumerate(lines[:3]):
        d.text((76, 200 + i * 33 + y_off), ln, font=F_BODY_B, fill=TEXT)

    # Readings row (step-by-step pop!)
    d.text((76, 308), "4 MEASURED READINGS", font=F_BADGE, fill=MUTED)
    readings = q.get("readings", [90, 91, 95, 92])
    unit = q.get("unit", "s")
    for i, val in enumerate(readings):
        rp = ease_out_back(sub_p(p, 0.16 + i * 0.12, 0.34 + i * 0.12))
        if rp <= 0.01:
            continue
        bx = 76 + i * 150
        by = int(336 + (1.0 - min(1.0, rp)) * 24)
        bw, bh = 134, 62
        active = (0.16 + i * 0.12) <= p <= (0.34 + i * 0.12 + 0.10)
        bg_c = (24, 64, 96, 255) if active else CARD_ALT
        bd_c = CYAN if active else (72, 102, 146, 255)
        draw_pill(d, (bx, by, bx + bw, by + bh), fill=bg_c, outline=bd_c, width=2, r=14)
        d.text((bx + bw / 2, by + bh / 2), f"{val} {unit}", font=F_MED, fill=TEXT, anchor="mm")

    # Clock Least Count badge + Goal
    lp = ease_out_cubic(sub_p(p, 0.58, 0.78))
    if lp > 0.01:
        ly = int(428 + (1 - lp) * 20)
        draw_pill(d, (76, ly, 676, ly + 80), fill=(38, 30, 14, 240), outline=AMBER, width=2, r=16)
        draw_clock_icon(d, 122, ly + 40, 26, now, accent=AMBER)
        d.text((168, ly + 26), "CLOCK LEAST COUNT = 1 s", font=F_SMALL_B, fill=AMBER, anchor="lm")
        d.text((168, ly + 54), "Find:   Mean  ±  Uncertainty", font=F_MED, fill=TEXT, anchor="lm")

    # Right Card: Live Animated Simple Pendulum
    draw_card(d, (734, 122, 1234, 536), accent=(251, 191, 36, 120))
    d.text((984, 156), "SIMPLE PENDULUM", font=F_BADGE, fill=AMBER, anchor="mm")
    d.line((876, 186, 1092, 186), fill=(110, 134, 168), width=5)
    for hx in range(886, 1090, 20):
        d.line((hx, 186, hx + 10, 174), fill=(86, 110, 144), width=2)

    pivot = (984, 190)
    length = 198
    angle = 0.44 * math.sin(now * 2.55)
    bob_x = pivot[0] + math.sin(angle) * length
    bob_y = pivot[1] + math.cos(angle) * length

    # Ghost arc trajectory (slightly wider than max swing so both ends remain clearly visible)
    d.arc((pivot[0] - length, pivot[1] - length, pivot[0] + length, pivot[1] + length), 58, 122, fill=(72, 148, 200, 120), width=3)
    # Center dashed reference
    for yy in range(202, 385, 16):
        d.line((pivot[0], yy, pivot[0], yy + 8), fill=(90, 115, 150, 130), width=2)
    # String
    d.line((pivot[0], pivot[1], bob_x, bob_y), fill=CYAN, width=4)
    # Glowing bob (anti-aliased)
    draw_aa_circle(img, bob_x, bob_y, 34, fill=(251, 191, 36, 55))
    draw_aa_circle(img, bob_x, bob_y, 23, fill=AMBER + (255,), outline=TEXT + (255,), width=3)
    draw_aa_circle(img, pivot[0], pivot[1], 7, fill=TEXT + (255,))

    # Trial pill below pendulum
    trial_idx = min(3, int(clamp((p - 0.14) / 0.56) * 4))
    osc_label = f"100 oscillations  •  Trial {trial_idx + 1}/4: {readings[trial_idx]} s"
    draw_pill(d, (802, 448, 1166, 502), fill=CARD_ALT, outline=CYAN, width=2, r=14)
    d.text((984, 475), osc_label, font=F_SMALL_B, fill=TEXT, anchor="mm")


def render_scene_2(img: Image.Image, d: ImageDraw.ImageDraw, q: dict, p: float, now: float):
    """Scene 2: Step 1 — Calculate the Mean with animated leveling bars."""
    readings = q.get("readings", [90, 91, 95, 92])
    total = sum(readings)
    mean_val = q.get("mean", total / len(readings))

    # Left Card: Step-by-step Equation
    draw_card(d, (46, 122, 650, 536), accent=(56, 189, 248, 130))
    draw_pill(d, (74, 148, 250, 178), fill=CYAN_DARK, outline=CYAN, width=1, r=15)
    d.text((162, 163), "STEP 1: FIND MEAN", font=F_BADGE, fill=CYAN, anchor="mm")

    s1 = ease_out_cubic(sub_p(p, 0.0, 0.25))
    d.text((76, int(202 + (1 - s1) * 16)), "Formula:  Mean = Sum of readings ÷ Count", font=F_SMALL_B, fill=MUTED)

    # Line 1: Sum expression
    s2 = ease_out_cubic(sub_p(p, 0.12, 0.36))
    if s2 > 0.01:
        y1 = int(244 + (1 - s2) * 20)
        draw_pill(d, (76, y1, 620, y1 + 66), fill=CARD_ALT, outline=(72, 102, 146, 255), width=2, r=14)
        cur_sum = int(round(total * ease_out_cubic(sub_p(p, 0.22, 0.50))))
        expr = f"90 + 91 + 95 + 92  =  {cur_sum} s" if p >= 0.22 else "90 + 91 + 95 + 92"
        d.text((348, y1 + 33), expr, font=F_EQ, fill=TEXT, anchor="mm")

    # Line 2: Divide by 4
    s3 = ease_out_cubic(sub_p(p, 0.44, 0.68))
    if s3 > 0.01:
        y2 = int(330 + (1 - s3) * 20)
        draw_pill(d, (76, y2, 620, y2 + 66), fill=CARD_ALT, outline=CYAN, width=2, r=14)
        d.text((348, y2 + 33), f"{total} s  ÷  4  =  {mean_val} s", font=F_EQ, fill=CYAN, anchor="mm")

    # Result highlight badge
    s4 = ease_out_back(sub_p(p, 0.66, 0.86))
    if s4 > 0.01:
        y3 = int(420 + (1 - min(1.0, s4)) * 24)
        draw_pill(d, (76, y3, 620, y3 + 82), fill=CYAN_DARK, outline=CYAN, width=3, r=18)
        d.text((348, y3 + 24), "CENTRAL VALUE (MEAN)", font=F_BADGE, fill=AMBER, anchor="mm")
        d.text((348, y3 + 56), f"Mean  =  {mean_val} s", font=F_EQ, fill=TEXT, anchor="mm")

    # Right Card: Animated Bars Leveling Out to 92 s!
    draw_card(d, (678, 122, 1234, 536), accent=(56, 189, 248, 120))
    d.text((956, 156), "EQUALIZING TO THE AVERAGE", font=F_BADGE, fill=CYAN, anchor="mm")

    level_t = ease_out_cubic(sub_p(p, 0.56, 0.90))
    grow_t = ease_out_cubic(sub_p(p, 0.06, 0.36))
    baseline_y = 446
    min_disp = 86.0
    max_disp = 96.5

    # Y-axis reference ticks (90, 92, 95)
    for tick in [90, 92, 95]:
        ty = int(baseline_y - (tick - min_disp) / (max_disp - min_disp) * 235)
        col = AMBER if tick == 92 else (60, 82, 114, 150)
        if tick == 92:
            for xx in range(724, 1196, 16):
                d.line((xx, ty, xx + 9, ty), fill=AMBER, width=2)
        else:
            d.line((724, ty, 1196, ty), fill=col, width=1)
        d.text((714, ty), f"{tick}", font=F_BADGE, fill=AMBER if tick == 92 else MUTED, anchor="rm")

    # 4 vertical bars that grow and then smoothly level to 92!
    colors = [CYAN, (86, 204, 242), CORAL, EMERALD]
    for i, val in enumerate(readings):
        shown_val = lerp(val, mean_val, level_t)
        target_h = (shown_val - min_disp) / (max_disp - min_disp) * 235 * grow_t
        bx0 = 758 + i * 112
        bx1 = bx0 + 76
        by0 = int(baseline_y - target_h)
        bar_col = lerp_color(colors[i], CYAN, level_t)
        if target_h > 4:
            d.rounded_rectangle((bx0, by0, bx1, baseline_y), radius=12, fill=bar_col)
            d.text(((bx0 + bx1) / 2, by0 - 20), f"{shown_val:.1f} s" if 0.05 < level_t < 0.95 else f"{int(round(shown_val))} s", font=F_SMALL_B, fill=TEXT, anchor="mm")
        d.text(((bx0 + bx1) / 2, baseline_y + 24), f"T{i+1}", font=F_SMALL_B, fill=MUTED, anchor="mm")

    d.line((720, baseline_y, 1200, baseline_y), fill=(115, 140, 175), width=3)
    msg = "All 4 balance at 92 s!" if level_t > 0.7 else "Readings cluster around 92 s"
    d.text((956, 502), msg, font=F_SMALL_B, fill=AMBER if level_t > 0.7 else MUTED, anchor="mm")


def render_scene_3(img: Image.Image, d: ImageDraw.ImageDraw, q: dict, p: float, now: float):
    """Scene 3: Step 2 — Mean Absolute Error with crystal-clear number line & zero overlap."""
    readings = q.get("readings", [90, 91, 95, 92])
    mean_val = q.get("mean", 92)
    devs_abs = q.get("deviations_abs", [2, 1, 3, 0])
    mae = q.get("mae", 1.5)

    # Top Wide Visual Card: Clean Number Line showing distances from 92 s
    draw_card(d, (46, 122, 1234, 344), accent=(251, 191, 36, 120))
    draw_pill(d, (74, 144, 314, 174), fill=AMBER_DARK, outline=AMBER, width=1, r=15)
    d.text((194, 159), "STEP 2: SPREAD FROM 92 s", font=F_BADGE, fill=AMBER, anchor="mm")
    d.text((1202, 159), "Always take POSITIVE distance  |reading − 92|", font=F_SMALL_B, fill=CYAN, anchor="rm")

    # Number line 89.5 .. 95.5
    nl_y = 266
    x_left, x_right = 128, 1152

    def val_to_x(v: float) -> float:
        return x_left + (v - 89.5) / (95.5 - 89.5) * (x_right - x_left)

    d.line((x_left - 24, nl_y, x_right + 24, nl_y), fill=(115, 140, 175), width=4)
    for tick in range(90, 96):
        tx = val_to_x(tick)
        d.line((tx, nl_y - 12, tx, nl_y + 12), fill=EMERALD if tick == mean_val else MUTED, width=3)
        d.text((tx, nl_y + 34), f"{tick} s", font=F_BODY_B if tick == mean_val else F_SMALL_B, fill=EMERALD if tick == mean_val else TEXT, anchor="mm")

    # Vertical glowing center line at 92 s
    cx92 = val_to_x(92)
    d.line((cx92, 196, cx92, nl_y + 14), fill=EMERALD, width=3)
    draw_pill(d, (cx92 - 58, 182, cx92 + 58, 210), fill=EMERALD_DARK, outline=EMERALD, width=2, r=12)
    d.text((cx92, 196), "MEAN = 92", font=F_BADGE, fill=EMERALD, anchor="mm")

    # Staggered animated distance arrows — each on its own clean lane so ZERO overlap!
    arrow_specs = [
        (90, 214, CORAL, "|-2| = 2 s", 0.08, 0.30),
        (91, 250, AMBER, "|-1| = 1 s", 0.20, 0.42),
        (95, 228, CYAN, "|+3| = 3 s", 0.32, 0.54),
    ]
    for target, ay, col, lbl, t0, t1 in arrow_specs:
        ap = ease_out_cubic(sub_p(p, t0, t1))
        if ap > 0.01:
            end_x = lerp(cx92, val_to_x(target), ap)
            draw_arrow_h(d, cx92, end_x, ay, col, width=4)
            if ap > 0.55:
                mid_x = (cx92 + val_to_x(target)) / 2
                py_top = ay - 26
                draw_pill(d, (mid_x - 48, py_top, mid_x + 48, py_top + 20), fill=(18, 26, 44, 245), outline=col, width=1, r=8)
                d.text((mid_x, py_top + 10), lbl, font=F_BADGE, fill=col, anchor="mm")

    # Plot reading dots
    for val, col in [(90, CORAL), (91, AMBER), (92, EMERALD), (95, CYAN)]:
        draw_aa_circle(img, val_to_x(val), nl_y, 10, fill=col + (255,), outline=TEXT + (255,), width=2)
    # 0 s label neatly under 92
    if p > 0.42:
        d.text((cx92, nl_y + 60), "|0| = 0 s", font=F_BADGE, fill=EMERALD, anchor="mm")

    # Bottom Row: Left Sum Bar + Right Mean Absolute Error Result
    draw_card(d, (46, 366, 760, 536), accent=(56, 189, 248, 120))
    d.text((76, 392), "ADD ALL 4 DISTANCES", font=F_BADGE, fill=MUTED)
    seg_info = [(2, CORAL, "2"), (1, AMBER, "1"), (3, CYAN, "3"), (0, EMERALD, "0")]
    bar_x = 76
    total_w = 640
    for idx, (dv, col, txt) in enumerate(seg_info):
        sp = ease_out_cubic(sub_p(p, 0.46 + idx * 0.08, 0.62 + idx * 0.08))
        sw = int((dv / 6.0) * total_w * sp)
        if dv > 0 and sw > 6:
            d.rounded_rectangle((bar_x, 422, bar_x + sw - 4, 474), radius=10, fill=col)
            if sp > 0.6:
                d.text((bar_x + (sw - 4) / 2, 448), f"{txt} s", font=F_BODY_B, fill=(12, 18, 32), anchor="mm")
            bar_x += sw
    d.text((76, 496), "2 + 1 + 3 + 0  =  6 s total", font=F_BODY_B, fill=TEXT)

    # Bottom-Right Card: Divide by 4 -> 1.5 s
    draw_card(d, (786, 366, 1234, 536), accent=(251, 191, 36, 160))
    d.text((1010, 396), "MEAN ABSOLUTE ERROR", font=F_BADGE, fill=AMBER, anchor="mm")
    mp = ease_out_back(sub_p(p, 0.68, 0.90))
    if mp > 0.01:
        d.text((1010, 442), "6 s  ÷  4", font=F_EQ, fill=MUTED, anchor="mm")
        d.text((1010, 496), f"=  ± {mae:.1f} s", font=F_BIG, fill=AMBER, anchor="mm")
    else:
        d.text((1010, 466), "Sum ÷ 4 = ?", font=F_EQ, fill=DIM, anchor="mm")


def render_scene_4(img: Image.Image, d: ImageDraw.ImageDraw, q: dict, p: float, now: float):
    """Scene 4: Key Concept (Least Count Rounding) + MCQ Option Reveal with Vector Checkmark."""
    options = q.get("options", ["(1) 92 ± 1.8 s", "(2) 92 ± 3 s", "(3) 92 ± 2 s", "(4) 92 ± 5.0 s"])
    correct_idx = int(q.get("correct_index", 2))

    # Left Card: The Golden Concept (Least Count Ruler + 1.5 -> 2 rounding!)
    draw_card(d, (46, 122, 690, 536), accent=(251, 191, 36, 150))
    draw_pill(d, (74, 148, 286, 178), fill=AMBER_DARK, outline=AMBER, width=1, r=15)
    d.text((180, 163), "KEY CONCEPT RULE", font=F_BADGE, fill=AMBER, anchor="mm")

    d.text((76, 200), "Clock can only read whole seconds (1 s)", font=F_BODY_B, fill=TEXT)
    d.text((76, 232), "Error can't be more precise than the clock!", font=F_SMALL_B, fill=MUTED)

    # Magnified 1-second ruler (0, 1, 2, 3)
    ry = 334
    rx0, rx1 = 104, 632
    d.line((rx0, ry, rx1, ry), fill=CYAN, width=5)
    for k in range(4):
        tx = rx0 + k * (rx1 - rx0) / 3.0
        d.line((tx, ry - 20, tx, ry + 20), fill=TEXT, width=4)
        d.text((tx, ry + 42), f"{k} s", font=F_BODY_B, fill=TEXT, anchor="mm")

    # Animated pointer moving from 1.5 s to 2 s!
    roll_t = ease_out_cubic(sub_p(p, 0.25, 0.56))
    val_now = lerp(1.5, 2.0, roll_t)
    px = rx0 + val_now * (rx1 - rx0) / 3.0
    # Mark original 1.5 dashed
    x15 = rx0 + 1.5 * (rx1 - rx0) / 3.0
    d.line((x15, ry - 30, x15, ry + 12), fill=CORAL, width=2)
    draw_aa_circle(img, px, ry, 14, fill=EMERALD + (255,) if roll_t > 0.8 else AMBER + (255,), outline=TEXT + (255,), width=3)
    draw_pill(d, (px - 44, ry - 64, px + 44, ry - 34), fill=EMERALD_DARK if roll_t > 0.8 else AMBER_DARK, outline=EMERALD if roll_t > 0.8 else AMBER, width=2, r=10)
    d.text((px, ry - 49), f"{val_now:.1f} s", font=F_SMALL_B, fill=TEXT, anchor="mm")

    # Big rounding equation box
    draw_pill(d, (76, 408, 660, 502), fill=EMERALD_DARK, outline=EMERALD, width=2, r=18)
    d.text((368, 434), "ROUND TO 1 s LEAST COUNT", font=F_BADGE, fill=EMERALD, anchor="mm")
    d.text((368, 472), "92 ± 1.5 s   →   92 ± 2 s", font=F_EQ, fill=TEXT, anchor="mm")

    # Right Card: Animated Option Reveal with Vector Checkmark!
    draw_card(d, (718, 122, 1234, 536), accent=(52, 211, 153, 170))
    d.text((976, 156), "FINAL ANSWER", font=F_BADGE, fill=EMERALD, anchor="mm")

    reveal = ease_out_cubic(sub_p(p, 0.45, 0.72))
    for i, opt in enumerate(options[:4]):
        oy = 192 + i * 78
        is_ok = i == correct_idx
        if is_ok:
            fill_c = lerp_color((26, 40, 66), (18, 102, 74), reveal)
            out_c = lerp_color((72, 102, 146), EMERALD, reveal)
            txt_c = TEXT
            bw = 3 if reveal > 0.2 else 2
        else:
            fill_c = lerp_color((26, 40, 66), (18, 26, 44), reveal)
            out_c = lerp_color((72, 102, 146), (42, 56, 78), reveal)
            txt_c = lerp_color(TEXT, DIM, reveal)
            bw = 1

        draw_pill(d, (754, oy, 1198, oy + 62), fill=fill_c + (255,), outline=out_c + (255,), width=bw, r=16)
        d.text((782, oy + 31), opt, font=F_MED, fill=txt_c, anchor="lm")

        if is_ok and reveal > 0.15:
            check_p = sub_p(p, 0.58, 0.85)
            draw_aa_circle(img, 1156, oy + 31, 20, fill=EMERALD + (255,))
            draw_checkmark(d, 1156, oy + 31, 22, check_p, color=(10, 28, 22), width=5)

    if reveal > 0.65:
        d.text((976, 512), "Matched to precision & least count!", font=F_SMALL_B, fill=EMERALD, anchor="mm")


def draw_karaoke_subtitle(d: ImageDraw.ImageDraw, text: str, p: float):
    """Bottom glass caption bar with real-time word-by-word highlight."""
    draw_card(d, (46, 556, 1234, 672), r=18, accent=(56, 189, 248, 85), width=2)
    words = text.split()
    if not words:
        return
    # Estimate active word index smoothly across narration progress (leave small pad at end)
    active_idx = min(len(words) - 1, int(clamp(p / 0.94) * len(words)))

    max_w = 1120
    # Wrap words into lines while tracking original indices
    lines, cur, cur_w = [], [], 0
    space_w = text_w(d, " ", F_BODY_B)
    for idx, w in enumerate(words):
        ww = text_w(d, w, F_BODY_B)
        needed = ww if not cur else cur_w + space_w + ww
        if needed <= max_w:
            cur.append((idx, w, ww))
            cur_w = needed
        else:
            lines.append((cur, cur_w))
            cur = [(idx, w, ww)]
            cur_w = ww
    if cur:
        lines.append((cur, cur_w))

    lines = lines[:2]
    total_h = len(lines) * 34
    y = 614 - total_h / 2 + 12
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


def render_frame_img(spec: dict, scene: dict, scene_idx: int, total_scenes: int, local_p: float, now: float, total_dur: float) -> Image.Image:
    img = BG_BASE.copy()
    d = ImageDraw.Draw(img, "RGBA")

    # Header bar
    topic = spec.get("topic", "PHYSICS • UNITS & MEASUREMENTS")
    d.text((48, 30), topic.upper(), font=F_BADGE, fill=CYAN, anchor="lm")
    d.text((48, 70), scene.get("heading", spec.get("title", "")), font=F_TITLE, fill=TEXT, anchor="lm")

    # Top-right scene pill + timer
    badge = scene.get("badge", f"PART {scene_idx + 1}")
    draw_pill(d, (966, 26, 1146, 58), fill=CARD_ALT, outline=BORDER, width=1, r=16)
    d.text((1056, 42), badge, font=F_BADGE, fill=AMBER, anchor="mm")
    d.text((1232, 42), f"{int(now):02d}s / {int(round(total_dur)):02d}s", font=F_SMALL_B, fill=MUTED, anchor="rm")

    # Step indicator dots top-right row 2
    for i in range(total_scenes):
        dx = 1152 + i * 22
        dy = 82
        if i == scene_idx:
            draw_pill(d, (dx - 8, dy - 4, dx + 8, dy + 4), fill=CYAN, r=4, width=0)
        elif i < scene_idx:
            d.ellipse((dx - 4, dy - 4, dx + 4, dy + 4), fill=EMERALD)
        else:
            d.ellipse((dx - 4, dy - 4, dx + 4, dy + 4), fill=(62, 82, 114))

    d.line((46, 102, 1234, 102), fill=(48, 70, 104, 180), width=2)

    # Scene body
    q = spec["question"]
    kind = scene.get("kind", "")
    if kind == "question_intro" or scene_idx == 0:
        render_scene_1(img, d, q, local_p, now)
    elif kind == "mean_step" or scene_idx == 1:
        render_scene_2(img, d, q, local_p, now)
    elif kind == "error_step" or scene_idx == 2:
        render_scene_3(img, d, q, local_p, now)
    else:
        render_scene_4(img, d, q, local_p, now)

    # Karaoke subtitle bar
    draw_karaoke_subtitle(d, scene.get("narration", ""), local_p)

    # Bottom progress bar with scene dividers
    draw_pill(d, (46, 690, 1234, 702), fill=(30, 44, 68), width=0, r=6)
    pw = int(1188 * clamp(now / max(0.001, total_dur)))
    if pw > 12:
        draw_pill(d, (46, 690, 46 + pw, 702), fill=CYAN, width=0, r=6)
    for sc in spec["scenes"][:-1]:
        sx = 46 + int(1188 * float(sc["end_sec"]) / max(0.001, total_dur))
        d.line((sx, 688, sx, 704), fill=(12, 18, 32), width=3)

    # Subtle quick fade-in at start of each scene
    if local_p < 0.06 and scene_idx > 0:
        alpha = int((1.0 - local_p / 0.06) * 90)
        overlay = Image.new("RGBA", (W, H), (10, 15, 30, alpha))
        img = Image.alpha_composite(img, overlay)

    return img.convert("RGB")


def wav_pcm_and_duration(wav_path: Path) -> tuple[bytes, float]:
    raw = wav_path.read_bytes()
    idx = raw.find(b"data")
    if idx != -1 and idx + 8 <= len(raw):
        pcm = raw[idx + 8 :]
    else:
        with wave.open(str(wav_path), "rb") as w:
            pcm = w.readframes(w.getnframes())
    return pcm, len(pcm) / float(SAMPLE_RATE * 2)


def time_stretch_pcm(pcm: bytes, speed: float, sample_rate: int = SAMPLE_RATE) -> tuple[bytes, float]:
    """Pitch-preserving tempo adjust using PyAV's FFmpeg atempo filter."""
    if abs(speed - 1.0) < 0.01:
        return pcm, len(pcm) / float(sample_rate * 2)
    samples = np.frombuffer(pcm, dtype=np.int16).reshape(1, -1)
    g = av.filter.Graph()
    abuf = g.add_abuffer(format="s16", sample_rate=sample_rate, layout="mono", time_base=Fraction(1, sample_rate))
    tempo = g.add("atempo", f"{speed:.4f}")
    asink = g.add("abuffersink")
    abuf.link_to(tempo)
    tempo.link_to(asink)
    g.configure()
    frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
    frame.sample_rate = sample_rate
    frame.pts = 0
    abuf.push(frame)
    abuf.push(None)
    chunks = []
    while True:
        try:
            out_f = asink.pull()
            chunks.append(out_f.to_ndarray().reshape(-1).astype(np.int16).tobytes())
        except (av.error.EOFError, av.error.BlockingIOError):
            break
    out_pcm = b"".join(chunks)
    return out_pcm, len(out_pcm) / float(sample_rate * 2)


def synthesize_audio(spec_path: Path, voice_model: str = DG_MODEL, reuse: bool = False) -> Path:
    api_key = os.environ.get("DEEPGRAM_API_KEY")
    if not api_key and not reuse:
        raise RuntimeError("DEEPGRAM_API_KEY environment variable is not set.")

    base = spec_path.parent
    adir = base / "audio_30s"
    adir.mkdir(parents=True, exist_ok=True)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    total_chars = 0
    raw_clips = []
    scenes = spec["scenes"]

    for sc in scenes:
        wav_path = adir / f"scene_{sc['id']}.wav"
        if reuse and wav_path.exists():
            pcm, dur = wav_pcm_and_duration(wav_path)
            chars = len(sc["narration"])
        else:
            url = f"https://api.deepgram.com/v1/speak?model={voice_model}&encoding=linear16&sample_rate={SAMPLE_RATE}&container=wav"
            r = requests.post(
                url,
                headers={"Authorization": f"Token {api_key}", "Content-Type": "application/json"},
                json={"text": sc["narration"]},
                timeout=30,
            )
            r.raise_for_status()
            wav_path.write_bytes(r.content)
            chars = int(r.headers.get("dg-char-count") or len(sc["narration"]))
            pcm, dur = wav_pcm_and_duration(wav_path)
        total_chars += chars
        raw_clips.append((sc, pcm, dur))

    total_raw_speech = sum(d for _, _, d in raw_clips)
    total_padding = GAP_SEC * max(0, len(raw_clips) - 1) + TAIL_HOLD_SEC
    max_speech = TARGET_MAX_SEC - total_padding
    speed = 1.0 if total_raw_speech <= max_speech else total_raw_speech / max_speech

    cursor = 0.0
    combined = bytearray()
    for idx, (sc, pcm, _) in enumerate(raw_clips):
        stretched, dur = time_stretch_pcm(pcm, speed)
        combined.extend(stretched)
        pad = TAIL_HOLD_SEC if idx == len(raw_clips) - 1 else GAP_SEC
        combined.extend(b"\x00" * (int(SAMPLE_RATE * pad) * 2))
        sc["start_sec"] = round(cursor, 3)
        sc["audio_sec"] = round(dur, 3)
        cursor += dur + pad
        sc["end_sec"] = round(cursor, 3)

    full_wav = adir / "full_30s.wav"
    with wave.open(str(full_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(combined))

    spec["duration_seconds"] = round(cursor, 3)
    spec["tempo_speed"] = round(speed, 3)
    spec_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")

    dg_cost = (total_chars / 1000.0) * DG_RATE_PER_1K_CHARS
    print(
        json.dumps(
            {
                "deepgram_30s_usage": {
                    "model": voice_model,
                    "total_characters": total_chars,
                    "raw_speech_seconds": round(total_raw_speech, 2),
                    "tempo_speed": round(speed, 3),
                    "total_seconds": round(cursor, 2),
                    "within_30s_limit": cursor <= 30.0,
                    "deepgram_cost_usd": round(dg_cost, 6),
                    "full_wav": str(full_wav),
                }
            },
            indent=2,
        )
    )
    return full_wav


def render_mp4(spec_path: Path, full_wav: Path, out_mp4: Path) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    scenes = spec["scenes"]
    total_dur = float(scenes[-1]["end_sec"])
    total_frames = int(round(total_dur * FPS))

    output = av.open(str(out_mp4), mode="w")
    vstream = output.add_stream("libx264", rate=FPS)
    vstream.width = W
    vstream.height = H
    vstream.pix_fmt = "yuv420p"
    vstream.time_base = Fraction(1, FPS)
    vstream.options = {"crf": "19", "preset": "veryfast"}

    astream = output.add_stream("aac", rate=48000)
    astream.layout = "stereo"
    astream.time_base = Fraction(1, 48000)

    # Encode & mux all video frames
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
        rgb = render_frame_img(spec, active, s_idx, len(scenes), local_p, now, total_dur)
        vf = av.VideoFrame.from_ndarray(np.asarray(rgb), format="rgb24")
        vf.pts = fno
        vf.time_base = Fraction(1, FPS)
        for pkt in vstream.encode(vf):
            output.mux(pkt)
    for pkt in vstream.encode(None):
        output.mux(pkt)

    # Encode & mux audio stream
    src = av.open(str(full_wav), mode="r")
    ain = next(s for s in src.streams if s.type == "audio")
    resampler = av.AudioResampler(format="fltp", layout="stereo", rate=48000, frame_size=1024)
    cursor = 0
    for dec in src.decode(ain):
        conv = resampler.resample(dec)
        if conv is None:
            continue
        for af in (conv if isinstance(conv, list) else [conv]):
            af.pts = cursor
            af.time_base = Fraction(1, 48000)
            cursor += af.samples
            for pkt in astream.encode(af):
                output.mux(pkt)
    tail = resampler.resample(None)
    if tail is not None:
        for af in (tail if isinstance(tail, list) else [tail]):
            af.pts = cursor
            af.time_base = Fraction(1, 48000)
            cursor += af.samples
            for pkt in astream.encode(af):
                output.mux(pkt)
    for pkt in astream.encode(None):
        output.mux(pkt)
    src.close()
    output.close()
    print(f"Rendered {total_frames} frames ({total_dur:.2f}s) -> {out_mp4}")


def main() -> None:
    args = sys.argv[1:]
    reuse = "--reuse-audio" in args
    pos = [a for a in args if not a.startswith("--")]
    base = Path(pos[0]) if pos else Path(__file__).resolve().parent
    spec_path = base / "video_spec_30s.json"
    out_mp4 = base / "explainer_30s.mp4"
    full_wav = synthesize_audio(spec_path, reuse=reuse)
    render_mp4(spec_path, full_wav, out_mp4)


if __name__ == "__main__":
    main()
