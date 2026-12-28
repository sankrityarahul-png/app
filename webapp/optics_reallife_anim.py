"""Simple, real-life everyday Reflection vs Refraction explainer (for below-12th / zero-jargon learners).

Strict 3-part equal pacing for 60s (scales cleanly to any duration):
  Part 1 (0-20s)  : REFLECTION — mirror/calm pond shows your face + bouncing ball angle rule
  Part 2 (20-40s) : REFRACTION — straw looks bent in a glass of water + why light slows down & bends
  Part 3 (40-60s) : WHAT CHANGES + REAL-LIFE QUIZ — calm water (face) vs sparkly diamond!

Plain everyday English, zero scary formulas, warm visual metaphors, teacher pause-and-point moments.
"""

from __future__ import annotations

import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720

# Warm, friendly daylight-meets-studio palette (high contrast, inviting for school students)
SKY_BLUE = (56, 189, 248)
SUN_GOLD = (255, 209, 76)
WARM_ORANGE = (255, 149, 70)
MINT = (52, 211, 153)
CORAL = (251, 113, 133)
LAVENDER = (180, 156, 255)
WHITE = (248, 251, 255)
SOFT = (184, 204, 232)
DARK_CARD = (14, 24, 44, 240)
BORDER_DIM = (58, 84, 122, 220)


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    paths = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for p in paths:
        try:
            return ImageFont.truetype(p, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


F_TINY = _font(14, True)
F_SMALL = _font(17, False)
F_SMALL_B = _font(17, True)
F_LABEL = _font(19, True)
F_MED = _font(23, True)
F_BIG = _font(28, True)
F_TITLE = _font(32, True)
F_KARAOKE = _font(21, True)


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_back(t: float) -> float:
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def _make_bg() -> Image.Image:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    top = np.array([10, 19, 38], dtype=np.float32)
    bot = np.array([16, 30, 56], dtype=np.float32)
    arr = np.broadcast_to(top[None, None, :] * (1.0 - ys) + bot[None, None, :] * ys, (H, W, 3)).copy()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # Soft warm radial glow behind stage center
    dist2 = ((xx - W * 0.5) / (W * 0.55)) ** 2 + ((yy - H * 0.44) / (H * 0.55)) ** 2
    arr += np.clip(1.0 - dist2, 0.0, 1.0)[:, :, None] * np.array([8, 12, 18], dtype=np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")


BG_BASE = _make_bg()


def _pill(d: ImageDraw.ImageDraw, box: tuple, fill: tuple, outline: tuple | None = None, width: int = 2, r: int = 12):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def _text_w(d: ImageDraw.ImageDraw, s: str, font: ImageFont.FreeTypeFont) -> float:
    bb = d.textbbox((0, 0), s, font=font)
    return float(bb[2] - bb[0])


def _wrap(d: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: float) -> list[str]:
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        cand = w if not cur else f"{cur} {w}"
        if _text_w(d, cand, font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _glow_line(gd: ImageDraw.ImageDraw, cd: ImageDraw.ImageDraw, p0: tuple, p1: tuple, color: tuple, w: int = 4, alpha: float = 1.0):
    r, g, b = color[:3]
    gd.line([p0, p1], fill=(r, g, b, int(195 * alpha)), width=w + 8)
    cd.line([p0, p1], fill=(r, g, b, int(255 * alpha)), width=w)
    if alpha > 0.55:
        cd.line([p0, p1], fill=(255, 255, 255, int(230 * alpha)), width=max(1, w - 2))


def _arrowhead(d: ImageDraw.ImageDraw, tip: tuple, dx: float, dy: float, color: tuple, size: float = 12):
    m = math.hypot(dx, dy) or 1.0
    ux, uy = dx / m, dy / m
    nx, ny = -uy, ux
    bx, by = tip[0] - ux * size, tip[1] - uy * size
    d.polygon([tip, (bx + nx * size * 0.55, by + ny * size * 0.55), (bx - nx * size * 0.55, by - ny * size * 0.55)], fill=color[:3] + (255,))


def _photons(gd: ImageDraw.ImageDraw, cd: ImageDraw.ImageDraw, p0: tuple, p1: tuple, t: float, speed: float, gap: float, color: tuple, frac: float = 1.0):
    if frac <= 0.04:
        return
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 12:
        return
    ux, uy = dx / L, dy / L
    dist = (t * speed) % gap
    r, g, b = color[:3]
    while dist < L * frac:
        px, py = p0[0] + ux * dist, p0[1] + uy * dist
        gd.ellipse((px - 6, py - 6, px + 6, py + 6), fill=(r, g, b, 210))
        cd.ellipse((px - 3, py - 3, px + 3, py + 3), fill=(255, 255, 255, 250))
        dist += gap


def _draw_check(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple, width: int = 4):
    d.line([(cx - r * 0.5, cy + r * 0.05), (cx - r * 0.12, cy + r * 0.45), (cx + r * 0.55, cy - r * 0.4)], fill=color, width=width, joint="curve")


def _draw_cross(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple, width: int = 4):
    d.line([(cx - r * 0.42, cy - r * 0.42), (cx + r * 0.42, cy + r * 0.42)], fill=color, width=width)
    d.line([(cx + r * 0.42, cy - r * 0.42), (cx - r * 0.42, cy + r * 0.42)], fill=color, width=width)


def _draw_face(d: ImageDraw.ImageDraw, cx: float, cy: float, scale: float = 1.0, flip_x: bool = False, alpha: int = 255):
    """Simple, friendly cartoon face (looking right, or mirrored left when inside mirror)."""
    s = scale
    dir_x = -1.0 if flip_x else 1.0
    skin = (255, 214, 165, alpha)
    hair = (64, 46, 36, alpha)
    shirt = (56, 160, 224, alpha) if not flip_x else (120, 200, 245, int(alpha * 0.85))
    eye_col = (24, 30, 44, alpha)
    # Shirt shoulders
    d.pieslice((cx - 32 * s, cy + 28 * s, cx + 32 * s, cy + 84 * s), 180, 360, fill=shirt)
    # Neck
    d.rectangle((cx - 8 * s, cy + 18 * s, cx + 8 * s, cy + 36 * s), fill=skin)
    # Head
    d.ellipse((cx - 26 * s, cy - 28 * s, cx + 26 * s, cy + 26 * s), fill=skin, outline=(224, 174, 122, alpha), width=max(1, int(2 * s)))
    # Hair cap
    d.pieslice((cx - 27 * s, cy - 30 * s, cx + 27 * s, cy + 8 * s), 175, 365, fill=hair)
    # Eye on facing side
    ex = cx + 10 * s * dir_x
    d.ellipse((ex - 3.5 * s, cy - 6 * s, ex + 3.5 * s, cy + 1 * s), fill=eye_col)
    # Smile
    d.arc((cx + (2 if not flip_x else -18) * s, cy + 2 * s, cx + (18 if not flip_x else -2) * s, cy + 15 * s), 15, 165, fill=(140, 68, 48, alpha), width=max(1, int(2 * s)))


def _draw_teacher_bar(d: ImageDraw.ImageDraw, text: str, p: float, real_t: float):
    """Bottom caption bar with friendly teacher avatar & live speech bars."""
    _pill(d, (46, 588, 1234, 676), fill=(12, 22, 42, 238), outline=(56, 189, 248, 115), width=2, r=16)
    ax, ay = 92, 632
    d.ellipse((ax - 24, ay - 24, ax + 24, ay + 24), fill=(18, 56, 82, 255), outline=SKY_BLUE, width=2)
    d.ellipse((ax - 7, ay - 13, ax + 7, ay + 1), fill=WHITE)
    d.pieslice((ax - 15, ay + 3, ax + 15, ay + 25), 180, 360, fill=SKY_BLUE)
    for i in range(4):
        amp = 5 + 10 * abs(math.sin(real_t * (7.2 + i * 1.8) + i * 0.85))
        bx = 130 + i * 7
        d.rounded_rectangle((bx, ay - amp, bx + 4, ay + amp), radius=2, fill=MINT if i % 2 == 0 else SKY_BLUE)

    words = str(text).split()
    if not words:
        return
    active = min(len(words) - 1, int(clamp(p / 0.94) * len(words)))
    sw = _text_w(d, " ", F_KARAOKE)
    lines, cur, cur_w = [], [], 0.0
    for idx, w in enumerate(words):
        ww = _text_w(d, w, F_KARAOKE)
        need = ww if not cur else cur_w + sw + ww
        if need <= 1030:
            cur.append((idx, w, ww))
            cur_w = need
        else:
            lines.append((cur, cur_w))
            cur, cur_w = [(idx, w, ww)], ww
    if cur:
        lines.append((cur, cur_w))
    lines = lines[:2]
    y = 632 - (len(lines) - 1) * 16
    for ln_words, ln_w in lines:
        x = 696 - ln_w / 2
        for idx, w, ww in ln_words:
            if idx == active:
                _pill(d, (x - 4, y - 14, x + ww + 4, y + 16), fill=(16, 76, 114, 255), outline=SKY_BLUE, width=1, r=7)
                col = WHITE
            elif idx < active:
                col = (228, 238, 252)
            else:
                col = (128, 150, 180)
            d.text((x, y), w, font=F_KARAOKE, fill=col, anchor="lm")
            x += ww + sw
        y += 33


def _draw_top_timeline(d: ImageDraw.ImageDraw, now: float, total_dur: float, u: float, part_idx: int, title: str, badge_text: str, badge_col: tuple):
    """Clean, minimal header without part bars or chapter labels."""
    d.text((48, 28), "EASY REAL-LIFE SCIENCE", font=F_TINY, fill=SKY_BLUE, anchor="lm")
    d.text((48, 60), title, font=F_TITLE, fill=WHITE, anchor="lm")
    d.text((1232, 46), f"{int(now):02d}s / {int(round(total_dur)):02d}s", font=F_LABEL, fill=SOFT, anchor="rm")

    colors = [SUN_GOLD, MINT, LAVENDER]
    _pill(d, (46, 691, 1234, 704), fill=(24, 38, 62), width=0, r=6)
    pw = int(1188 * u)
    if pw > 10:
        _pill(d, (46, 691, 46 + pw, 704), fill=colors[part_idx], width=0, r=6)


def _draw_footer_strip(d: ImageDraw.ImageDraw, text: str, col: tuple):
    _pill(d, (46, 530, 1234, 574), fill=(18, 30, 52, 236), outline=col[:3] + (165,), width=2, r=12)
    d.text((640, 552), text, font=F_LABEL, fill=WHITE, anchor="mm")


def _draw_callout(img: Image.Image, target: tuple, box: tuple, tag: str, lines: list[str], col: tuple, p: float, real_t: float):
    ep = ease_out(p)
    if ep <= 0.02:
        return
    ov = ImageDraw.Draw(img, "RGBA")
    tx, ty = target
    x0, y0, x1, y1 = box
    pulse = 1.0 + 0.14 * math.sin(real_t * 6.0)
    ov.ellipse((tx - 22 * pulse, ty - 22 * pulse, tx + 22 * pulse, ty + 22 * pulse), outline=col[:3] + (int(235 * ep),), width=3)
    ov.ellipse((tx - 7, ty - 7, tx + 7, ty + 7), fill=col[:3] + (int(120 * ep),), outline=WHITE + (int(255 * ep),), width=2)
    cx_b, cy_b = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    ax = x1 if cx_b < tx - 60 else (x0 if cx_b > tx + 60 else cx_b)
    ay = cy_b if abs(cx_b - tx) > 60 else (y1 if cy_b < ty else y0)
    ex, ey = lerp(ax, tx, clamp(p * 1.4)), lerp(ay, ty, clamp(p * 1.4))
    ov.line((ax, ay, ex, ey), fill=col[:3] + (int(240 * ep),), width=3)
    if p > 0.35:
        _arrowhead(ov, (tx, ty), tx - ax, ty - ay, col, size=11)
    _pill(ov, (x0, y0, x1, y1), fill=(11, 20, 38, int(248 * ep)), outline=col[:3] + (int(240 * ep),), width=2, r=14)
    ov.text((x0 + 16, y0 + 20), tag.upper(), font=F_TINY, fill=col[:3] + (int(255 * ep),), anchor="lm")
    for i, ln in enumerate(lines[:3]):
        ov.text((x0 + 16, y0 + 46 + i * 24), ln, font=F_SMALL_B, fill=WHITE + (int(255 * ep),), anchor="lm")


# ==================== SCENE DRAWINGS ====================

def _scene_reflection(base, bd, gd, cd, s_idx: int, lp: float, t: float) -> Image.Image:
    """Part 1 (0-20s): Mirror shows your face + simple bouncing ball rule."""
    # Left card: Person looking into a real mirror (your face!)
    _pill(bd, (46, 126, 690, 514), fill=DARK_CARD, outline=SUN_GOLD + (175,), width=2, r=18)
    bd.text((368, 156), "REAL LIFE:  A Mirror Shows Your Face", font=F_MED, fill=SUN_GOLD, anchor="mm")

    # Mirror frame in the center-right of left card
    mx = 456
    bd.rectangle((mx, 204, mx + 18, 466), fill=(168, 222, 255, 220), outline=WHITE, width=2)
    for yy in range(214, 464, 18):
        bd.line((mx + 18, yy, mx + 32, yy + 10), fill=(135, 168, 204, 160), width=2)
    bd.text((mx + 9, 488), "MIRROR", font=F_TINY, fill=SKY_BLUE, anchor="mm")

    # Real person on left + faint reflection image behind mirror
    _draw_face(bd, 232, 344, scale=1.55, flip_x=False, alpha=255)
    bd.text((232, 488), "YOU", font=F_TINY, fill=WHITE, anchor="mm")
    if lp > 0.15 or s_idx == 1:
        a = int(200 * (1.0 if s_idx == 1 else clamp((lp - 0.15) / 0.35)))
        _draw_face(bd, 586, 344, scale=1.45, flip_x=True, alpha=a)
        bd.text((586, 488), "YOUR FACE", font=F_TINY, fill=SUN_GOLD, anchor="mm")

    # Animated light ray: face -> mirror -> bounce back to eye!
    p_go = 1.0 if s_idx == 1 else ease_out(clamp(lp / 0.35))
    p_back = 1.0 if s_idx == 1 else ease_out(clamp((lp - 0.30) / 0.35))
    src = (258, 358)
    hit = (mx, 344)
    eye = (250, 340)
    _glow_line(gd, cd, src, (lerp(src[0], hit[0], p_go), lerp(src[1], hit[1], p_go)), SUN_GOLD, w=4)
    _photons(gd, cd, src, hit, t, 150, 56, SUN_GOLD, p_go)
    if p_back > 0.02:
        _glow_line(gd, cd, hit, (lerp(hit[0], eye[0], p_back), lerp(hit[1], eye[1], p_back)), WARM_ORANGE, w=4)
        _photons(gd, cd, hit, eye, t, 150, 56, WARM_ORANGE, p_back)
    if p_go > 0.95:
        cd.ellipse((hit[0] - 6, hit[1] - 6, hit[0] + 6, hit[1] + 6), fill=WHITE)
        _pill(cd, (286, 224, 434, 260), fill=(68, 46, 12, 235), outline=SUN_GOLD, width=2, r=10)
        cd.text((360, 242), "BOUNCES BACK!", font=F_TINY, fill=SUN_GOLD, anchor="mm")

    # Right card: Super-simple Ball Off a Wall analogy + Angle In = Angle Out
    _pill(bd, (716, 126, 1234, 514), fill=DARK_CARD, outline=WARM_ORANGE + (175,), width=2, r=18)
    bd.text((975, 156), "THINK OF A BALL OFF A WALL", font=F_MED, fill=WARM_ORANGE, anchor="mm")

    # Floor wall
    wx0, wx1, wy = 766, 1184, 424
    bd.rectangle((wx0, wy, wx1, wy + 18), fill=(125, 190, 240, 175), outline=WHITE, width=2)
    for xx in range(wx0 + 10, wx1 - 6, 18):
        bd.line((xx, wy + 18, xx - 10, wy + 34), fill=(125, 155, 190, 150), width=2)

    cx = (wx0 + wx1) * 0.5
    # Dotted straight-up line (no scary jargon!)
    for yy in range(230, wy, 16):
        cd.line((cx, yy, cx, min(wy, yy + 9)), fill=(195, 215, 240, 165), width=2)
    bd.text((cx, 216), "straight line up", font=F_TINY, fill=SOFT, anchor="mm")

    # Bouncing ball / ray animation!
    angle_deg = 40.0 if s_idx == 1 else (40.0 + 10.0 * math.sin(t * 1.4))
    th = math.radians(angle_deg)
    rlen = 165.0
    p_start = (cx - math.sin(th) * rlen, wy - math.cos(th) * rlen)
    p_end = (cx + math.sin(th) * rlen, wy - math.cos(th) * rlen)
    _glow_line(gd, cd, p_start, (cx, wy), SUN_GOLD, w=4)
    _glow_line(gd, cd, (cx, wy), p_end, WARM_ORANGE, w=4)

    # Moving bouncy ball along V-path
    cycle = 0.5 if (s_idx == 1 and 0.25 <= lp <= 0.78) else (t * 0.75) % 1.0
    if cycle < 0.5:
        bx, by = lerp(p_start[0], cx, cycle * 2), lerp(p_start[1], wy - 10, cycle * 2)
    else:
        bx, by = lerp(cx, p_end[0], (cycle - 0.5) * 2), lerp(wy - 10, p_end[1], (cycle - 0.5) * 2)
    gd.ellipse((bx - 16, by - 16, bx + 16, by + 16), fill=SUN_GOLD[:3] + (180,))
    cd.ellipse((bx - 10, by - 10, bx + 10, by + 10), fill=SUN_GOLD, outline=WHITE, width=2)

    # Plain-English angle pills (no Greek letters!)
    _pill(cd, (cx - 134, 326, cx - 22, 358), fill=(48, 34, 10, 235), outline=SUN_GOLD, width=2, r=9)
    cd.text((cx - 78, 342), f"IN: {angle_deg:.0f}°", font=F_TINY, fill=SUN_GOLD, anchor="mm")
    _pill(cd, (cx + 22, 326, cx + 134, 358), fill=(58, 30, 12, 235), outline=WARM_ORANGE, width=2, r=9)
    cd.text((cx + 78, 342), f"OUT: {angle_deg:.0f}°", font=F_TINY, fill=WARM_ORANGE, anchor="mm")

    _pill(bd, (766, 466, 1184, 500), fill=(36, 52, 74, 210), outline=SUN_GOLD + (130,), width=1, r=10)
    bd.text((975, 483), "Light stays OUTSIDE — never goes inside!", font=F_TINY, fill=SUN_GOLD, anchor="mm")

    img = Image.alpha_composite(base, glow_blur_layer(gd))
    img = Image.alpha_composite(img, cd_img_global)

    # Teacher Pause & Point in scene 2 (10-20s)
    if s_idx == 1 and 0.16 <= lp <= 0.88:
        pp = min(1.0, (lp - 0.16) / 0.12, (0.88 - lp) / 0.12)
        _draw_callout(
            img,
            target=(cx, wy),
            box=(738, 198, 1208, 306),
            tag="PAUSE & NOTICE  •  SIMPLE RULE",
            lines=["Throw a ball at 40° → it bounces at 40°.", "Light does the EXACT same thing!", "Same side, same air, same speed."],
            col=SUN_GOLD,
            p=pp,
            real_t=t,
        )

    hud = ImageDraw.Draw(img, "RGBA")
    _draw_footer_strip(hud, "Everyday Reflection:   Mirror   •   Calm Pond (shows your face)   •   Shiny Spoon", SUN_GOLD)
    return img


def _scene_refraction(base, bd, gd, cd, s_idx: int, lp: float, t: float) -> Image.Image:
    """Part 2 (20-40s): Bent straw in a glass of water + why light slows down & turns."""
    # Left card: Real-life glass of water with a drinking straw that looks broken/bent!
    _pill(bd, (46, 126, 654, 514), fill=DARK_CARD, outline=MINT + (175,), width=2, r=18)
    bd.text((350, 156), "REAL LIFE:  Why a Straw Looks Bent", font=F_MED, fill=MINT, anchor="mm")

    gx0, gx1, gy_top, gy_wat, gy_bot = 228, 492, 232, 326, 476
    # Water fill inside clear drinking glass
    bd.rectangle((gx0 + 4, gy_wat, gx1 - 4, gy_bot - 4), fill=(26, 126, 184, 150))
    pts = [(xx, gy_wat + math.sin(xx * 0.055 + t * 2.4) * 2.8) for xx in range(gx0 + 4, gx1 - 3, 6)]
    bd.line(pts, fill=(145, 236, 255, 245), width=3)

    # Actual straw in air (top)
    straw_top = (292, 200)
    straw_hit = (352, gy_wat)
    # Dashed ghost line where straight straw actually continues (subtle)
    for k in range(6):
        f0, f1 = k / 6.0, (k + 0.55) / 6.0
        bd.line((lerp(straw_hit[0], 438, f0), lerp(straw_hit[1], 468, f0), lerp(straw_hit[0], 438, f1), lerp(straw_hit[1], 468, f1)), fill=(255, 255, 255, 72), width=4)
    # Apparent/visually shifted straw in water (looks bent/shifted right at the waterline!)
    straw_vis_bot = (412, 466)
    bd.line([straw_top, straw_hit], fill=CORAL + (255,), width=14)
    bd.line([straw_top, straw_hit], fill=(255, 224, 230, 220), width=4)
    bd.line([straw_hit, straw_vis_bot], fill=CORAL + (255,), width=14)
    bd.line([straw_hit, straw_vis_bot], fill=(255, 224, 230, 220), width=4)
    # Glass walls drawn in front
    bd.line([(gx0, gy_top), (gx0, gy_bot), (gx1, gy_bot), (gx1, gy_top)], fill=(204, 236, 255, 225), width=4)
    bd.text((196, 304), "AIR", font=F_TINY, fill=SKY_BLUE, anchor="rm")
    bd.text((196, 404), "WATER", font=F_TINY, fill=(145, 230, 255), anchor="rm")

    # Small eye on right side receiving the bent light ray from underwater straw!
    ex, ey = 594, 272
    bd.ellipse((ex - 20, ey - 12, ex + 20, ey + 12), fill=WHITE, outline=SKY_BLUE, width=2)
    bd.ellipse((ex - 8, ey - 7, ex + 5, ey + 7), fill=(36, 98, 158))
    bd.ellipse((ex - 4, ey - 3, ex + 1, ey + 3), fill=(10, 18, 32))
    bd.text((ex, ey + 28), "YOUR EYE", font=F_TINY, fill=SOFT, anchor="mm")

    # Light ray coming OUT of underwater straw to surface, bending toward your eye!
    p_ray = 1.0 if s_idx == 3 else ease_out(clamp(lp / 0.65))
    r_sub = (398, 444)
    r_surf = (446, gy_wat)
    _glow_line(gd, cd, r_sub, (lerp(r_sub[0], r_surf[0], p_ray), lerp(r_sub[1], r_surf[1], p_ray)), MINT, w=4)
    _photons(gd, cd, r_sub, r_surf, t, 90, 48, MINT, p_ray)
    _glow_line(gd, cd, r_surf, (lerp(r_surf[0], ex - 18, p_ray), lerp(r_surf[1], ey + 2, p_ray)), SKY_BLUE, w=4)
    _photons(gd, cd, r_surf, (ex - 18, ey + 2), t, 175, 58, SKY_BLUE, p_ray)
    _pill(cd, (80, 456, 214, 492), fill=(12, 62, 54, 236), outline=MINT, width=2, r=10)
    cd.text((147, 474), "LOOKS BENT!", font=F_TINY, fill=MINT, anchor="mm")

    # Right card: Simple speed-change explanation (FAST in air -> SLOWER in water -> BENDS!)
    _pill(bd, (680, 126, 1234, 514), fill=DARK_CARD, outline=SKY_BLUE + (175,), width=2, r=18)
    bd.text((957, 156), "WHY?  Light Slows Down in Water!", font=F_MED, fill=SKY_BLUE, anchor="mm")

    wx0, wx1, w_surf, w_bot = 716, 1198, 306, 472
    bd.rectangle((wx0, w_surf, wx1, w_bot), fill=(18, 92, 146, 145), outline=SKY_BLUE + (150,), width=2)
    bd.line((wx0, w_surf, wx1, w_surf), fill=(145, 236, 255, 245), width=3)
    cx = (wx0 + wx1) * 0.5
    for yy in range(202, w_bot - 10, 16):
        cd.line((cx, yy, cx, min(w_bot - 10, yy + 9)), fill=(195, 215, 240, 150), width=2)

    bd.text((wx0 + 16, w_surf - 22), "AIR  —  Light moves FAST", font=F_TINY, fill=SKY_BLUE, anchor="lm")
    bd.text((wx0 + 16, w_bot - 22), "WATER  —  Light slows down!", font=F_TINY, fill=MINT, anchor="lm")

    # Ray going AIR (40°) -> WATER (29°) bending inward with visibly slower white dots!
    th1, th2 = math.radians(40), math.radians(28.9)
    p0 = (cx - math.sin(th1) * 140, w_surf - math.cos(th1) * 140)
    p1 = (cx + math.sin(th2) * 160, w_bot - 22)
    _glow_line(gd, cd, p0, (cx, w_surf), SKY_BLUE, w=4)
    _photons(gd, cd, p0, (cx, w_surf), t, 185, 62, SKY_BLUE, 1.0)
    _glow_line(gd, cd, (cx, w_surf), p1, MINT, w=4)
    _photons(gd, cd, (cx, w_surf), p1, t, 100, 42, MINT, 1.0)
    # Straight ghost ray
    pg = (cx + math.sin(th1) * 165, w_surf + math.cos(th1) * 165)
    for k in range(8):
        f0, f1 = k / 8.0, (k + 0.45) / 8.0
        cd.line((lerp(cx, pg[0], f0), lerp(w_surf, pg[1], f0), lerp(cx, pg[0], f1), lerp(w_surf, pg[1], f1)), fill=(255, 255, 255, 85), width=2)

    # Plain numbers (zero Greek letters!)
    _pill(cd, (cx - 122, 232, cx - 18, 264), fill=(12, 42, 72, 238), outline=SKY_BLUE, width=2, r=9)
    cd.text((cx - 70, 248), "40° in air", font=F_TINY, fill=SKY_BLUE, anchor="mm")
    _pill(cd, (cx + 16, 368, cx + 144, 400), fill=(12, 62, 54, 238), outline=MINT, width=2, r=9)
    cd.text((cx + 80, 384), "29° in water", font=F_TINY, fill=MINT, anchor="mm")

    img = Image.alpha_composite(base, glow_blur_layer(gd))
    img = Image.alpha_composite(img, cd_img_global)

    # Scene 4 Pause & Point callout right on the water bend!
    if s_idx == 3 and 0.14 <= lp <= 0.88:
        pp = min(1.0, (lp - 0.14) / 0.12, (0.88 - lp) / 0.12)
        _draw_callout(
            img,
            target=(cx, w_surf),
            box=(66, 174, 542, 276),
            tag="PAUSE & NOTICE  •  LIKE A CAR HITTING MUD",
            lines=["Like a wheel rolling from road into sand:", "Light slows down inside water or glass,", "so its path BENDS instead of going straight!"],
            col=MINT,
            p=pp,
            real_t=t,
        )

    hud = ImageDraw.Draw(img, "RGBA")
    _draw_footer_strip(hud, "Everyday Refraction:   Bent Straw in Water   •   Shallow Pool Illusion   •   Eyeglasses", MINT)
    return img


def _scene_difference_table(base, bd, gd, cd, lp: float, t: float) -> Image.Image:
    """Part 3A (40-50s): Plain side-by-side — What actually changes in both?"""
    cols = [
        ("REFLECTION  (Bounce)", SUN_GOLD, 66, 616, [
            ("Does light go inside?", "NO — bounces off top", False),
            ("Does speed change?", "NO — stays in same air", False),
            ("Does direction change?", "YES — flips back out", True),
            ("Easy everyday sight", "Mirror & calm pond face", True),
        ]),
        ("REFRACTION  (Bend Inside)", MINT, 664, 1214, [
            ("Does light go inside?", "YES — enters water/glass", True),
            ("Does speed change?", "YES — slows down inside", True),
            ("Does direction change?", "YES — bends inward/out", True),
            ("Easy everyday sight", "Bent straw & eyeglasses", True),
        ]),
    ]
    for title, col, x0, x1, rows in cols:
        hdr_bg = tuple(int(c * 0.24) for c in col) + (248,)
        _pill(bd, (x0, 134, x1, 466), fill=DARK_CARD, outline=col, width=2, r=18)
        _pill(bd, (x0 + 20, 152, x1 - 20, 198), fill=hdr_bg, outline=col, width=2, r=12)
        bd.text(((x0 + x1) * 0.5, 175), title, font=F_MED, fill=col, anchor="mm")

        for i, (q_lbl, ans_lbl, is_yes) in enumerate(rows):
            rp = ease_out(clamp((lp - i * 0.14) / 0.25))
            if rp <= 0.02:
                continue
            yy = int(218 + i * 58 + (1 - rp) * 14)
            _pill(bd, (x0 + 20, yy, x1 - 20, yy + 48), fill=(22, 36, 62, 245), outline=BORDER_DIM, width=1, r=11)
            bd.text((x0 + 36, yy + 24), q_lbl, font=F_SMALL_B, fill=SOFT, anchor="lm")
            badge_c = MINT if is_yes else CORAL
            badge_bg = tuple(int(c * 0.26) for c in badge_c) + (250,)
            bx = x1 - 44
            if i < 3:
                bd.ellipse((bx - 12, yy + 12, bx + 12, yy + 36), fill=badge_bg, outline=badge_c, width=2)
                if is_yes:
                    _draw_check(bd, bx, yy + 24, 11, badge_c, width=3)
                else:
                    _draw_cross(bd, bx, yy + 24, 10, badge_c, width=3)
                bd.text((bx - 22, yy + 24), ans_lbl, font=F_SMALL_B, fill=WHITE, anchor="rm")
            else:
                bd.text((x1 - 32, yy + 24), ans_lbl, font=F_SMALL_B, fill=col, anchor="rm")

    # Center VS badge
    bd.ellipse((612, 272, 668, 328), fill=(20, 32, 56), outline=LAVENDER, width=3)
    bd.text((640, 300), "VS", font=F_LABEL, fill=LAVENDER, anchor="mm")

    # Golden one-line rule card
    _pill(bd, (118, 486, 1162, 560), fill=(36, 26, 68, 242), outline=LAVENDER, width=2, r=16)
    bd.text((640, 510), "ONE SIMPLE QUESTION TELLS THEM APART:", font=F_TINY, fill=LAVENDER, anchor="mm")
    bd.text((640, 538), "Did light BOUNCE back (Reflection)  OR  GO inside & BEND (Refraction)?", font=F_MED, fill=WHITE, anchor="mm")
    return base


def _draw_diamond(bd, gd, cd, cx: float, cy: float, r: float, t: float, reveal: bool):
    """Crisp faceted sparkling diamond with internal light bending & bouncing!"""
    top_l = (cx - r * 0.56, cy - r * 0.42)
    top_r = (cx + r * 0.56, cy - r * 0.42)
    mid_l = (cx - r * 0.88, cy - r * 0.08)
    mid_r = (cx + r * 0.88, cy - r * 0.08)
    tip = (cx, cy + r * 0.90)
    poly = [top_l, top_r, mid_r, tip, mid_l]
    bd.polygon(poly, fill=(135, 224, 255, 85), outline=(222, 248, 255, 255), width=3)
    # Facet lines
    in_l = (cx - r * 0.30, cy - r * 0.08)
    in_r = (cx + r * 0.30, cy - r * 0.08)
    for a, b in [(top_l, in_l), (top_r, in_r), (mid_l, mid_r), (in_l, tip), (in_r, tip)]:
        bd.line([a, b], fill=(210, 242, 255, 195), width=2)

    if reveal:
        # Show ray entering (bend = refraction) + bouncing inside twice (reflection) + shooting sparkle out!
        p_in = (cx - r * 0.95, cy - r * 0.92)
        p_hit1 = (cx - r * 0.25, cy - r * 0.34)
        p_b1 = (cx - r * 0.34, cy + r * 0.42)
        p_b2 = (cx + r * 0.36, cy + r * 0.38)
        p_out = (cx + r * 0.72, cy - r * 0.95)
        _glow_line(gd, cd, p_in, p_hit1, SKY_BLUE, w=3)
        _glow_line(gd, cd, p_hit1, p_b1, MINT, w=3)
        _glow_line(gd, cd, p_b1, p_b2, SUN_GOLD, w=3)
        _glow_line(gd, cd, p_b2, p_out, WHITE, w=3)
        _photons(gd, cd, p_in, p_hit1, t, 120, 48, SKY_BLUE, 1.0)
        _photons(gd, cd, p_hit1, p_b1, t, 90, 42, MINT, 1.0)
        _photons(gd, cd, p_b1, p_b2, t, 90, 42, SUN_GOLD, 1.0)
        _photons(gd, cd, p_b2, p_out, t, 130, 48, WHITE, 1.0)

    # Twinkling star sparkles around diamond crown
    for i, (sx, sy) in enumerate([(cx - r * 0.48, cy - r * 0.56), (cx + r * 0.52, cy - r * 0.46), (cx, cy - r * 0.24), (cx + r * 0.24, cy + r * 0.14)]):
        tw = 0.55 + 0.45 * math.sin(t * (4.5 + i * 1.4) + i * 2.1)
        sz = 8 + 10 * tw
        cd.line((sx - sz, sy, sx + sz, sy), fill=WHITE[:3] + (int(240 * tw),), width=2)
        cd.line((sx, sy - sz, sx, sy + sz), fill=WHITE[:3] + (int(240 * tw),), width=2)


def _scene_real_life_quiz(base, bd, gd, cd, lp: float, t: float) -> Image.Image:
    """Part 3B (50-60s): Calm Water (shows your face) vs Diamond (sparkles!) — direct real-life examples (no quiz)."""
    reveal = True

    # Left card: Calm Water Pond shows your face
    _pill(bd, (46, 132, 622, 514), fill=DARK_CARD, outline=SUN_GOLD, width=2, r=18)
    bd.text((334, 162), "CALM WATER  (Shows Your Face)", font=F_MED, fill=SUN_GOLD, anchor="mm")
    # Pond surface
    bd.rectangle((86, 344, 582, 434), fill=(22, 108, 164, 165), outline=SKY_BLUE, width=2)
    bd.line((86, 344, 582, 344), fill=(165, 236, 255, 255), width=3)
    # Person looking down + reflected face neatly inside the calm blue pond!
    _draw_face(bd, 200, 260, scale=1.05, flip_x=False, alpha=255)
    _draw_face(bd, 386, 378, scale=0.66, flip_x=True, alpha=220)
    if reveal:
        _glow_line(gd, cd, (226, 276), (316, 344), SUN_GOLD, w=4)
        _glow_line(gd, cd, (316, 344), (420, 240), WARM_ORANGE, w=4)
        _photons(gd, cd, (226, 276), (316, 344), t, 140, 50, SUN_GOLD, 1.0)
        _photons(gd, cd, (316, 344), (420, 240), t, 140, 50, WARM_ORANGE, 1.0)
        _pill(cd, (98, 452, 570, 496), fill=(68, 46, 12, 244), outline=SUN_GOLD, width=2, r=12)
        cd.text((334, 474), "Light BOUNCES off top  →  REFLECTION!", font=F_LABEL, fill=SUN_GOLD, anchor="mm")
    else:
        _pill(bd, (118, 452, 550, 496), fill=(26, 40, 66, 240), outline=BORDER_DIM, width=2, r=12)
        bd.text((334, 474), "Think: Does light bounce off or go inside?", font=F_SMALL_B, fill=SOFT, anchor="mm")

    # Right card: Sparkly Diamond
    _pill(bd, (658, 132, 1234, 514), fill=DARK_CARD, outline=SKY_BLUE, width=2, r=18)
    bd.text((946, 162), "CUT DIAMOND  (Shines & Sparkles!)", font=F_MED, fill=SKY_BLUE, anchor="mm")
    _draw_diamond(bd, gd, cd, 946, 316, 98, t, reveal=reveal)
    if reveal:
        _pill(cd, (686, 452, 1206, 496), fill=(12, 62, 54, 244), outline=MINT, width=2, r=12)
        cd.text((946, 474), "Enters (REFRACTION) + bounces inside = BOTH!", font=F_SMALL_B, fill=MINT, anchor="mm")
    else:
        _pill(bd, (718, 452, 1174, 496), fill=(26, 40, 66, 240), outline=BORDER_DIM, width=2, r=12)
        bd.text((946, 474), "Think: Why does light sparkle RIGHT back out?", font=F_SMALL_B, fill=SOFT, anchor="mm")

    img = Image.alpha_composite(base, glow_blur_layer(gd))
    img = Image.alpha_composite(img, cd_img_global)

    hud = ImageDraw.Draw(img, "RGBA")
    if reveal:
        _draw_footer_strip(hud, "Remember:  Water shows your face = BOUNCE  •  Diamond sparkles = BEND + TRAP INSIDE!", MINT)
    else:
        _draw_footer_strip(hud, "REAL-LIFE QUIZ:  Calm Water (Face)  vs  Diamond (Sparkle)  —  Which One?", LAVENDER)
    return img


def glow_blur_layer(gd: ImageDraw.ImageDraw) -> Image.Image:
    return gd._image.filter(ImageFilter.GaussianBlur(radius=6))


# Module-level holder updated each frame for clean helper access
cd_img_global: Image.Image = Image.new("RGBA", (W, H), (0, 0, 0, 0))


def render_reallife_optics_frame(spec: dict, sc: dict, s_idx: int, local_p: float, now: float, total_dur: float) -> Image.Image:
    global cd_img_global
    base = BG_BASE.copy()
    bd = ImageDraw.Draw(base, "RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(core, "RGBA")
    cd_img_global = core

    u = clamp(now / max(0.001, total_dur))

    if s_idx <= 1:
        part_idx, bcol = 0, SUN_GOLD
        title = "Reflection — Light Bounces Back"
        badge = "PART 1  •  REFLECTION" if s_idx == 0 else "PAUSED  •  BOUNCE RULE"
        _draw_top_timeline(bd, now, total_dur, u, part_idx, title, badge, bcol)
        img = _scene_reflection(base, bd, gd, cd, s_idx, local_p, now)
    elif s_idx <= 3:
        part_idx, bcol = 1, MINT
        title = "Refraction — Light Goes In & Bends"
        badge = "PART 2  •  REFRACTION" if s_idx == 2 else "PAUSED  •  WHY IT BENDS"
        _draw_top_timeline(bd, now, total_dur, u, part_idx, title, badge, bcol)
        img = _scene_refraction(base, bd, gd, cd, s_idx, local_p, now)
    elif s_idx == 4:
        part_idx, bcol = 2, LAVENDER
        title = "What Actually Changes in Both?"
        badge = "PART 3  •  SIDE-BY-SIDE"
        _draw_top_timeline(bd, now, total_dur, u, part_idx, title, badge, bcol)
        img = _scene_difference_table(base, bd, gd, cd, local_p, now)
    else:
        part_idx, bcol = 2, MINT
        title = "Real-Life Examples: Water vs Diamond"
        badge = "REAL-LIFE EXAMPLES"
        _draw_top_timeline(bd, now, total_dur, u, part_idx, title, badge, bcol)
        img = _scene_real_life_quiz(base, bd, gd, cd, local_p, now)

    hud = ImageDraw.Draw(img, "RGBA")
    _draw_teacher_bar(hud, sc.get("narration", ""), local_p, now)
    return img.convert("RGB")
