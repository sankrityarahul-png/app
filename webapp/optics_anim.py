"""Teacher-style 'Pause, Point & Explain' continuous real-life ray-optics animation engine.

Instead of jumping between text-heavy slides, this renders ONE ongoing real-life lab scene
(silvered glass mirror + shimmering water tank / glass block) with:
- Smooth motion freeze-frames ('PAUSED • LOOK HERE') at key teaching moments.
- Soft spotlight dimming around the point of interest + pulsing glowing target ring.
- Tethered animated pointer arrows & crisp floating teacher callouts explaining exact angles/rules.
- Live sweeping laser beams with traveling photon pulses that visibly slow down inside water/glass.
- Animated teacher voice-waveform presenter badge inside the bottom narration bar.
"""

from __future__ import annotations

import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720

CYAN = (56, 189, 248)
GOLD = (255, 206, 86)
ORANGE = (255, 146, 62)
EMERALD = (52, 211, 153)
CORAL = (251, 113, 133)
WHITE = (248, 250, 252)
MUTED = (162, 182, 210)
NORMAL_COL = (195, 216, 245, 175)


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


F_TINY = _font(13, True)
F_LABEL = _font(16, True)
F_ANGLE = _font(18, True)
F_CALLOUT_TITLE = _font(14, True)
F_CALLOUT = _font(17, True)
F_HEAD = _font(22, True)
F_BIG = _font(27, True)


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


def snell_deg(theta1_deg: float, n1: float, n2: float) -> float | None:
    s = (n1 / n2) * math.sin(math.radians(theta1_deg))
    if abs(s) > 1.0:
        return None
    return math.degrees(math.asin(s))


def _make_lab_bg() -> Image.Image:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    top = np.array([7, 13, 26], dtype=np.float32)
    bot = np.array([12, 22, 42], dtype=np.float32)
    arr = np.broadcast_to(top[None, None, :] * (1.0 - ys) + bot[None, None, :] * ys, (H, W, 3)).copy()
    # Subtle realistic lab studio vignette
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vign = 1.0 - 0.18 * (((xx - W / 2) / (W * 0.65)) ** 2 + ((yy - H * 0.45) / (H * 0.65)) ** 2)
    arr *= np.clip(vign[:, :, None], 0.75, 1.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")


LAB_BG = _make_lab_bg()


def _draw_pill(d: ImageDraw.ImageDraw, box: tuple, fill: tuple, outline: tuple | None = None, width: int = 2, r: int = 10):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def _draw_beam(gd: ImageDraw.ImageDraw, cd: ImageDraw.ImageDraw, p0: tuple, p1: tuple, color: tuple, core_w: int = 4, alpha_scale: float = 1.0):
    r, g, b = color[:3]
    gd.line([p0, p1], fill=(r, g, b, int(210 * alpha_scale)), width=core_w + 8)
    cd.line([p0, p1], fill=(r, g, b, int(255 * alpha_scale)), width=core_w)
    if alpha_scale > 0.5:
        cd.line([p0, p1], fill=(255, 255, 255, int(235 * alpha_scale)), width=max(1, core_w - 2))


def _draw_arrowhead(cd: ImageDraw.ImageDraw, p_tip: tuple, dx: float, dy: float, color: tuple, size: float = 12):
    mag = math.hypot(dx, dy) or 1.0
    ux, uy = dx / mag, dy / mag
    nx, ny = -uy, ux
    bx, by = p_tip[0] - ux * size, p_tip[1] - uy * size
    cd.polygon([p_tip, (bx + nx * size * 0.56, by + ny * size * 0.56), (bx - nx * size * 0.56, by - ny * size * 0.56)], fill=color[:3] + (255,))


def _draw_photons(gd: ImageDraw.ImageDraw, cd: ImageDraw.ImageDraw, p0: tuple, p1: tuple, anim_t: float, speed_px: float, spacing_px: float, color: tuple, ray_frac: float = 1.0):
    if ray_frac <= 0.04:
        return
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length < 12:
        return
    ux, uy = dx / length, dy / length
    max_d = length * ray_frac
    dist = (anim_t * speed_px) % spacing_px
    r, g, b = color[:3]
    while dist < max_d:
        px, py = p0[0] + ux * dist, p0[1] + uy * dist
        gd.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(r, g, b, 210))
        cd.ellipse((px - 3, py - 3, px + 3, py + 3), fill=(255, 255, 255, 250))
        dist += spacing_px


def _draw_spark(gd: ImageDraw.ImageDraw, cd: ImageDraw.ImageDraw, cx: float, cy: float, color: tuple, anim_t: float):
    r, g, b = color[:3]
    rg = 13 * (1.0 + 0.14 * math.sin(anim_t * 9.0))
    gd.ellipse((cx - rg, cy - rg, cx + rg, cy + rg), fill=(r, g, b, 230))
    cd.ellipse((cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5), fill=(255, 255, 255, 255))
    ring_p = (anim_t * 1.4) % 1.0
    rr = 7 + ring_p * 22
    cd.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(r, g, b, int((1.0 - ring_p) * 165)), width=2)


def _draw_dashed_normal(cd: ImageDraw.ImageDraw, cx: float, y0: float, y1: float):
    y = y0
    while y < y1:
        cd.line((cx, y, cx, min(y1, y + 9)), fill=NORMAL_COL, width=2)
        y += 16


def _draw_angle_wedge(cd: ImageDraw.ImageDraw, cx: float, cy: float, radius: float, start_deg: float, end_deg: float, color: tuple, progress: float):
    if progress <= 0.02 or abs(end_deg - start_deg) < 1.0:
        return
    cur_end = start_deg + (end_deg - start_deg) * clamp(progress)
    lo, hi = min(start_deg, cur_end), max(start_deg, cur_end)
    pts = [(cx, cy)]
    steps = max(10, int(abs(hi - lo) / 2))
    for k in range(steps + 1):
        a = math.radians(lo + (hi - lo) * k / steps)
        pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
    cd.polygon(pts, fill=color[:3] + (44,))
    cd.arc((cx - radius, cy - radius, cx + radius, cy + radius), lo, hi, fill=color[:3] + (245,), width=3)


def _draw_side_pill(d: ImageDraw.ImageDraw, cx: float, cy: float, label: str, color: tuple):
    tw = d.textbbox((0, 0), label, font=F_ANGLE)[2]
    _draw_pill(d, (cx - tw / 2 - 9, cy - 15, cx + tw / 2 + 9, cy + 15), fill=(8, 14, 28, 236), outline=color[:3] + (230,), width=2, r=9)
    d.text((cx, cy), label, font=F_ANGLE, fill=color[:3] + (255,), anchor="mm")


def _draw_teacher_pointer(
    img: Image.Image,
    target_xy: tuple[float, float],
    card_box: tuple[float, float, float, float],
    tag: str,
    lines: list[str],
    color: tuple,
    progress: float,
    real_t: float,
    dim_bg: bool = True,
):
    """Pause-and-point spotlight overlay: gently dims rest of frame, pulses ring on exact point, draws leader arrow & neat teacher callout card."""
    p = ease_out(progress)
    if p <= 0.02:
        return
    tx, ty = target_xy
    x0, y0, x1, y1 = card_box

    if dim_bg:
        # Soft translucent dim mask with a clear spotlight hole punched around the target!
        dim = Image.new("RGBA", (W, H), (4, 8, 18, int(92 * p)))
        md = ImageDraw.Draw(dim, "RGBA")
        sr = 88
        md.ellipse((tx - sr, ty - sr, tx + sr, ty + sr), fill=(0, 0, 0, 0))
        img.alpha_composite(dim)

    ov = ImageDraw.Draw(img, "RGBA")
    # Pulsing double spotlight ring at the exact physics spot!
    pulse = 1.0 + 0.14 * math.sin(real_t * 6.5)
    r_outer = 24 * pulse
    ov.ellipse((tx - r_outer, ty - r_outer, tx + r_outer, ty + r_outer), outline=color[:3] + (int(220 * p),), width=3)
    ov.ellipse((tx - 9, ty - 9, tx + 9, ty + 9), fill=color[:3] + (int(95 * p),), outline=WHITE + (int(255 * p),), width=2)

    # Connect nearest side of callout card to target with crisp leader line + dot
    cx_card = (x0 + x1) * 0.5
    cy_card = (y0 + y1) * 0.5
    ax = x1 if cx_card < tx else x0 if abs(cx_card - tx) > 90 else cx_card
    ay = cy_card if abs(cx_card - tx) > 90 else (y1 if cy_card < ty else y0)
    end_x = lerp(ax, tx, clamp(progress * 1.4))
    end_y = lerp(ay, ty, clamp(progress * 1.4))
    ov.line((ax, ay, end_x, end_y), fill=color[:3] + (int(240 * p),), width=3)
    if progress > 0.35:
        _draw_arrowhead(ov, (tx, ty), tx - ax, ty - ay, color, size=12)

    # Floating glass callout card
    _draw_pill(ov, (x0 + 3, y0 + 5, x1 + 3, y1 + 5), fill=(2, 6, 14, int(130 * p)), width=0, r=14)
    _draw_pill(ov, (x0, y0, x1, y1), fill=(12, 22, 42, int(246 * p)), outline=color[:3] + (int(240 * p),), width=2, r=14)
    ov.text((x0 + 16, y0 + 19), tag.upper(), font=F_CALLOUT_TITLE, fill=color[:3] + (int(255 * p),), anchor="lm")
    for idx, ln in enumerate(lines[:3]):
        ov.text((x0 + 16, y0 + 45 + idx * 23), ln, font=F_CALLOUT, fill=WHITE + (int(255 * p),), anchor="lm")


def _draw_mirror_surface(d: ImageDraw.ImageDraw, x0: float, x1: float, y: float):
    d.rectangle((x0, y, x1, y + 16), fill=(125, 195, 240, 120))
    d.rectangle((x0, y + 16, x1, y + 104), fill=(14, 24, 44, 175))
    d.line((x0, y, x1, y), fill=(220, 246, 255, 255), width=3)
    d.line((x0, y + 16, x1, y + 16), fill=(135, 178, 220, 210), width=2)
    hx = x0 + 8
    while hx < x1 - 6:
        d.line((hx, y + 16, hx - 12, y + 34), fill=(115, 145, 185, 155), width=2)
        hx += 18


def _draw_medium_surface(d: ImageDraw.ImageDraw, x0: float, x1: float, y_surf: float, y_bot: float, anim_t: float, is_glass: bool = False):
    d.rectangle((x0, y_surf, x1, y_bot), fill=(16, 76, 128, 130) if is_glass else (12, 98, 154, 130))
    for yy in range(int(y_surf) + 28, int(y_bot), 28):
        alpha = max(10, 36 - int((yy - y_surf) / 11))
        d.line((x0, yy, x1, yy), fill=(120, 210, 255, alpha), width=1)
    if is_glass:
        d.line((x0, y_surf, x1, y_surf), fill=(165, 235, 255, 245), width=3)
    else:
        pts = [(xx, y_surf + math.sin(xx * 0.045 + anim_t * 2.8) * 2.6) for xx in range(int(x0), int(x1) + 1, 8)]
        d.line(pts, fill=(135, 228, 255, 245), width=3)
    d.rectangle((x0, y_surf, x1, y_bot), outline=(56, 189, 248, 90), width=2)


def _draw_reflection_rig(bd, gd, cd, x0, x1, y_top, y_surf, theta_deg, p_inc, p_ref, p_arc, anim_t, ray_len, arc_r=56, show_title=""):
    cx, cy = (x0 + x1) * 0.5, y_surf
    _draw_mirror_surface(bd, x0 + 24, x1 - 24, y_surf)
    _draw_dashed_normal(cd, cx, y_top + 66, y_surf)
    bd.text((cx + 10, y_top + 74), "NORMAL", font=F_TINY, fill=MUTED, anchor="lm")
    bd.text((x0 + 34, y_surf - 18), "AIR", font=F_TINY, fill=CYAN, anchor="lm")
    bd.text((x0 + 34, y_surf + 56), "GLASS MIRROR", font=F_TINY, fill=MUTED, anchor="lm")
    if show_title:
        _draw_pill(bd, (x0 + 22, y_top - 48, x1 - 22, y_top - 8), fill=(24, 38, 60, 235), outline=GOLD, width=2, r=12)
        bd.text((cx, y_top - 28), show_title, font=F_LABEL, fill=GOLD, anchor="mm")
    th = math.radians(theta_deg)
    src = (cx - math.sin(th) * ray_len, cy - math.cos(th) * ray_len)
    dst = (cx + math.sin(th) * ray_len, cy - math.cos(th) * ray_len)
    if p_inc > 0.01:
        _draw_beam(gd, cd, src, (lerp(src[0], cx, p_inc), lerp(src[1], cy, p_inc)), GOLD, core_w=4)
        _draw_photons(gd, cd, src, (cx, cy), anim_t, 155, 66, GOLD, ray_frac=p_inc)
        if p_inc > 0.60:
            _draw_arrowhead(cd, ((src[0] + cx) * 0.5, (src[1] + cy) * 0.5), cx - src[0], cy - src[1], GOLD, size=13)
    if p_inc >= 0.96:
        _draw_spark(gd, cd, cx, cy, GOLD, anim_t)
    if p_ref > 0.01:
        _draw_beam(gd, cd, (cx, cy), (lerp(cx, dst[0], p_ref), lerp(cy, dst[1], p_ref)), ORANGE, core_w=4)
        _draw_photons(gd, cd, (cx, cy), dst, anim_t, 155, 66, ORANGE, ray_frac=p_ref)
        if p_ref > 0.60:
            _draw_arrowhead(cd, ((cx + dst[0]) * 0.5, (cy + dst[1]) * 0.5), dst[0] - cx, dst[1] - cy, ORANGE, size=13)
    if p_arc > 0.01:
        _draw_angle_wedge(cd, cx, cy, arc_r, 270 - theta_deg, 270, GOLD, p_arc)
        _draw_angle_wedge(cd, cx, cy, arc_r + 10, 270, 270 + theta_deg, ORANGE, p_arc)
        if p_arc > 0.45:
            _draw_side_pill(cd, cx - 64, cy - arc_r - 22, f"θᵢ = {theta_deg:.0f}°", GOLD)
            _draw_side_pill(cd, cx + 68, cy - arc_r - 22, f"θᵣ = {theta_deg:.0f}°", ORANGE)
    return (cx, cy)


def _draw_refraction_rig(bd, gd, cd, x0, x1, y_top, y_surf, y_bot, theta1_deg, n1, n2, medium_label, p_inc, p_ref, p_arc, anim_t, ray_len_air, ray_len_med, arc_r=52, show_title=""):
    cx, cy = (x0 + x1) * 0.5, y_surf
    is_glass_bot = n2 >= 1.45
    is_glass_top = n1 >= 1.45
    if is_glass_top:
        # Dense glass on TOP, clear air BELOW with crisp flat optical interface
        bd.rectangle((x0 + 24, y_top + 4, x1 - 24, y_surf), fill=(18, 76, 128, 125))
        for yy in range(int(y_top) + 32, int(y_surf), 28):
            bd.line((x0 + 24, yy, x1 - 24, yy), fill=(120, 210, 255, 28), width=1)
        bd.line((x0 + 24, y_surf, x1 - 24, y_surf), fill=(170, 236, 255, 245), width=3)
        bd.rectangle((x0 + 24, y_top + 4, x1 - 24, y_surf), outline=(56, 189, 248, 95), width=2)
        bd.text((x0 + 34, y_surf - 28), f"GLASS  (n₁ = {n1:g})", font=F_TINY, fill=(175, 232, 255), anchor="lm")
        bd.text((x0 + 34, y_surf + 22), f"{medium_label}  (n₂ = {n2:g})", font=F_TINY, fill=CYAN, anchor="lm")
    else:
        _draw_medium_surface(bd, x0 + 24, x1 - 24, y_surf, y_bot, anim_t, is_glass=is_glass_bot)
        bd.text((x0 + 34, y_surf - 18), f"AIR  (n₁ = {n1:g})", font=F_TINY, fill=CYAN, anchor="lm")
        bd.text((x0 + 34, y_bot - 22), f"{medium_label}  (n₂ = {n2:g})", font=F_TINY, fill=(175, 232, 255), anchor="lm")
    _draw_dashed_normal(cd, cx, y_top + 66, y_bot - 14)
    bd.text((cx + 10, y_top + 74), "NORMAL", font=F_TINY, fill=MUTED, anchor="lm")
    if show_title:
        _draw_pill(bd, (x0 + 22, y_top - 48, x1 - 22, y_top - 8), fill=(12, 52, 58, 235), outline=EMERALD, width=2, r=12)
        bd.text((cx, y_top - 28), show_title, font=F_LABEL, fill=EMERALD, anchor="mm")
    th1 = math.radians(theta1_deg)
    th2_deg = snell_deg(theta1_deg, n1, n2)
    src = (cx - math.sin(th1) * ray_len_air, cy - math.cos(th1) * ray_len_air)
    if p_inc > 0.01:
        _draw_beam(gd, cd, src, (lerp(src[0], cx, p_inc), lerp(src[1], cy, p_inc)), CYAN, core_w=4)
        _draw_photons(gd, cd, src, (cx, cy), anim_t, 168, 68, CYAN, ray_frac=p_inc)
        if p_inc > 0.60:
            _draw_arrowhead(cd, ((src[0] + cx) * 0.5, (src[1] + cy) * 0.5), cx - src[0], cy - src[1], CYAN, size=13)
    if p_inc >= 0.96:
        _draw_spark(gd, cd, cx, cy, CYAN, anim_t)
    if p_ref > 0.08:
        b_dst = (cx + math.sin(th1) * (ray_len_air * 0.72), cy - math.cos(th1) * (ray_len_air * 0.72))
        _draw_beam(gd, cd, (cx, cy), (lerp(cx, b_dst[0], p_ref), lerp(cy, b_dst[1], p_ref)), CYAN, core_w=2, alpha_scale=0.22)
    refr_mid = (cx, cy + 60)
    if p_ref > 0.01 and th2_deg is not None:
        th2 = math.radians(th2_deg)
        dst = (cx + math.sin(th2) * ray_len_med, cy + math.cos(th2) * ray_len_med)
        gx, gy = cx + math.sin(th1) * (ray_len_med * 0.9), cy + math.cos(th1) * (ray_len_med * 0.9)
        for k in range(0, 9):
            t0, t1 = k / 9.0, min(1.0, (k + 0.5) / 9.0)
            cd.line((lerp(cx, gx, t0), lerp(cy, gy, t0), lerp(cx, gx, t1), lerp(cy, gy, t1)), fill=(255, 255, 255, 80), width=2)
        _draw_beam(gd, cd, (cx, cy), (lerp(cx, dst[0], p_ref), lerp(cy, dst[1], p_ref)), EMERALD, core_w=4)
        _draw_photons(gd, cd, (cx, cy), dst, anim_t, 168.0 * (n1 / n2), 68.0 * (n1 / n2), EMERALD, ray_frac=p_ref)
        refr_mid = (lerp(cx, dst[0], 0.76), lerp(cy, dst[1], 0.76))
        if p_ref > 0.55:
            _draw_arrowhead(cd, ((cx + dst[0]) * 0.5, (cy + dst[1]) * 0.5), dst[0] - cx, dst[1] - cy, EMERALD, size=13)
    if p_arc > 0.01 and th2_deg is not None:
        _draw_angle_wedge(cd, cx, cy, arc_r, 270 - theta1_deg, 270, CYAN, p_arc)
        _draw_angle_wedge(cd, cx, cy, arc_r + 6, 90 - th2_deg, 90, EMERALD, p_arc)
        if p_arc > 0.45:
            _draw_side_pill(cd, cx - 64, cy - arc_r - 18, f"θ₁ = {theta1_deg:.0f}°", CYAN)
            _draw_side_pill(cd, cx + 68, cy + arc_r + 22, f"θ₂ = {th2_deg:.1f}°", EMERALD)
    return (cx, cy), refr_mid


def draw_teacher_narration_bar(d: ImageDraw.ImageDraw, text: str, p: float, real_t: float):
    """Bottom glass caption bar with animated minimalist teacher presenter badge & pulsing voice waveform."""
    _draw_pill(d, (46, 588, 1234, 678), fill=(12, 20, 38, 232), outline=(56, 189, 248, 110), width=2, r=16)

    # Minimalist Teacher Presenter Avatar + live voice bars (left side of caption bar)
    ax, ay = 94, 633
    d.ellipse((ax - 24, ay - 24, ax + 24, ay + 24), fill=(18, 52, 78, 255), outline=CYAN, width=2)
    # Clean teacher head + shoulders icon
    d.ellipse((ax - 7, ay - 13, ax + 7, ay + 1), fill=WHITE)
    d.pieslice((ax - 15, ay + 3, ax + 15, ay + 26), 180, 360, fill=CYAN)
    # Live speech waveform bars beside avatar
    for i in range(4):
        amp = 6 + 10 * abs(math.sin(real_t * (7.5 + i * 1.9) + i * 0.9))
        bx = 132 + i * 7
        d.rounded_rectangle((bx, ay - amp, bx + 4, ay + amp), radius=2, fill=EMERALD if i % 2 == 0 else CYAN)

    words = str(text).split()
    if not words:
        return
    active_idx = min(len(words) - 1, int(clamp(p / 0.94) * len(words)))
    f = _font(20, True)
    space_w = d.textbbox((0, 0), " ", font=f)[2]
    lines, cur, cur_w = [], [], 0
    for idx, w in enumerate(words):
        ww = d.textbbox((0, 0), w, font=f)[2]
        needed = ww if not cur else cur_w + space_w + ww
        if needed <= 1030:
            cur.append((idx, w, ww))
            cur_w = needed
        else:
            lines.append((cur, cur_w))
            cur, cur_w = [(idx, w, ww)], ww
    if cur:
        lines.append((cur, cur_w))
    lines = lines[:2]
    y = 633 - (len(lines) - 1) * 16
    center_x = 696
    for ln_words, ln_w in lines:
        x = center_x - ln_w / 2
        for idx, w, ww in ln_words:
            if idx == active_idx:
                _draw_pill(d, (x - 5, y - 14, x + ww + 5, y + 16), fill=(14, 72, 106, 255), outline=CYAN, width=1, r=7)
                col = WHITE
            elif idx < active_idx:
                col = (224, 236, 252)
            else:
                col = (128, 148, 178)
            d.text((x, y), w, font=f, fill=col, anchor="lm")
            x += ww + space_w
        y += 32


def render_optics_frame(spec: dict, sc: dict, s_idx: int, local_p: float, now: float, total_dur: float) -> Image.Image:
    """Single-canvas continuous teacher simulation with automatic Pause, Point & Explain callouts!"""
    base = LAB_BG.copy()
    bd = ImageDraw.Draw(base, "RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(core, "RGBA")

    scenes = spec["scenes"]
    n_sc = len(scenes)
    u = clamp(now / max(0.001, total_dur))  # Continuous 0..1 movie timeline!

    # Sync Pause & Point moments directly to the exact active scene index so audio & spotlight match 100%!
    active_pause = None
    pause_p = 0.0
    if n_sc >= 6:
        pause_map = {1: "reflection_hit", 2: "refraction_bend", 3: "snell_angle"}
        if s_idx in pause_map and 0.16 <= local_p <= 0.88:
            active_pause = pause_map[s_idx]
            if local_p < 0.28:
                pause_p = (local_p - 0.16) / 0.12
            elif local_p > 0.76:
                pause_p = (0.88 - local_p) / 0.12
            else:
                pause_p = 1.0
    else:
        for t0, t1, kind in [(0.18, 0.34, "reflection_hit"), (0.44, 0.62, "refraction_bend"), (0.68, 0.84, "snell_angle")]:
            if t0 <= u <= t1:
                active_pause = kind
                pause_p = min(1.0, (u - t0) / 0.03, (t1 - u) / 0.03)
                break

    # Frozen simulation time during pause moments — real_t keeps pulsing the spotlight ring & teacher waveform!
    sim_t = now
    if active_pause == "reflection_hit":
        sim_t = 0.0
    elif active_pause == "refraction_bend":
        sim_t = 0.0
    elif active_pause == "snell_angle":
        sim_t = 0.0

    # Header HUD
    bd.text((48, 30), "PHYSICS • REAL-LIFE LIGHT SIMULATION", font=F_TINY, fill=CYAN, anchor="lm")
    if (n_sc >= 6 and s_idx <= 1) or (n_sc < 6 and u < 0.29):
        hdr_title = "Mirror Reflection  —  Watch Light Bounce Back"
    elif (n_sc >= 6 and s_idx == 2) or (n_sc < 6 and u < 0.59):
        hdr_title = "Water Refraction  —  Watch Light Slow & Bend"
    elif (n_sc >= 6 and s_idx == 3) or (n_sc < 6 and u < 0.86):
        hdr_title = "Snell's Law  —  Air (n=1) → Glass (n=1.5)"
    elif n_sc >= 6 and s_idx == 4:
        hdr_title = "Reverse Case  —  Glass → Air (Bends AWAY!)"
    else:
        hdr_title = "Mirror vs Water  —  Live Side-by-Side"
    bd.text((48, 60), hdr_title, font=F_BIG, fill=WHITE, anchor="lm")
    bd.text((1232, 34), f"{int(now):02d}s / {int(round(total_dur)):02d}s", font=F_LABEL, fill=MUTED, anchor="rm")

    # Live Play / Paused status pill!
    if active_pause:
        _draw_pill(bd, (900, 22, 1110, 52), fill=(72, 46, 12, 240), outline=GOLD, width=2, r=14)
        bd.rectangle((918, 31, 922, 43), fill=GOLD)
        bd.rectangle((926, 31, 930, 43), fill=GOLD)
        bd.text((1018, 37), "PAUSED • LOOK HERE", font=F_TINY, fill=GOLD, anchor="mm")
    else:
        _draw_pill(bd, (950, 22, 1110, 52), fill=(12, 54, 48, 240), outline=EMERALD, width=2, r=14)
        bd.polygon([(970, 30), (970, 44), (982, 37)], fill=EMERALD)
        bd.text((1038, 37), "LIVE SIMULATION", font=F_TINY, fill=EMERALD, anchor="mm")

    # Scene progress dots
    for i in range(n_sc):
        dx = 1232 - (n_sc - 1 - i) * 20
        if i == s_idx:
            _draw_pill(bd, (dx - 8, 56, dx + 8, 64), fill=CYAN, width=0, r=4)
        elif i < s_idx:
            bd.ellipse((dx - 4, 56, dx + 4, 64), fill=EMERALD)
        else:
            bd.ellipse((dx - 4, 56, dx + 4, 64), fill=(62, 82, 114))

    # ==================== CONTINUOUS SINGLE-LAB CANVAS ====================
    bd.rounded_rectangle((36, 136, 626, 568), radius=18, fill=(10, 17, 34, 140), outline=GOLD + (145,), width=2)
    bd.rounded_rectangle((654, 136, 1244, 568), radius=18, fill=(10, 17, 34, 140), outline=EMERALD + (145,), width=2)

    p_inc = ease_out(clamp(u / 0.06))
    p_ref = ease_out(clamp((u - 0.05) / 0.06))
    p_arc = ease_out(clamp((u - 0.09) / 0.04))

    if (n_sc >= 6 and s_idx <= 1) or (n_sc < 6 and u < 0.29):
        theta_ref = 40.0 if active_pause else 40.0 + 12.0 * math.sin(sim_t * 1.1)
        theta_in = 40.0
        n1, n2, med = 1.0, 1.33, "WATER"
    elif (n_sc >= 6 and s_idx == 2) or (n_sc < 6 and u < 0.59):
        theta_ref = 40.0 + 12.0 * math.sin(sim_t * 0.9)
        theta_in = 40.0
        n1, n2, med = 1.0, 1.33, "WATER"
    elif (n_sc >= 6 and s_idx == 3) or (n_sc < 6 and u < 0.86):
        theta_ref = 30.0
        theta_in = 30.0
        n1, n2, med = 1.0, 1.5, "GLASS"
    elif n_sc >= 6 and s_idx == 4:
        theta_ref = 40.0 + 8.0 * math.sin(sim_t * 1.1)
        theta_in = 30.0 + 8.0 * math.sin(sim_t * 0.9)
        n1, n2, med = 1.5, 1.0, "AIR"  # Reverse: Glass -> Air bends AWAY from normal!
    else:
        theta_ref = 42.0 + 10.0 * math.sin(sim_t * 1.1)
        theta_in = 40.0 + 8.0 * math.sin(sim_t * 0.8)
        n1, n2, med = 1.0, 1.33, "WATER"

    m_hit = _draw_reflection_rig(
        bd, gd, cd, 36, 626, 140, 412, theta_ref, p_inc, p_ref, p_arc, sim_t, 200, 56,
        "MIRROR  •  REFLECTION  (θᵢ = θᵣ)",
    )
    r_hit, r_mid = _draw_refraction_rig(
        bd, gd, cd, 654, 1244, 140, 356, 548, theta_in, n1, n2, med, p_inc, p_ref, p_arc, sim_t, 185, 182, 50,
        f"{'GLASS → AIR  •  BENDS AWAY!' if n1 > n2 else med + '  •  REFRACTION  (Bends In)'}",
    )

    # Composite glowing laser bloom + razor-sharp cores BEFORE spotlight/callout overlay!
    glow_blur = glow.filter(ImageFilter.GaussianBlur(radius=6))
    img = Image.alpha_composite(base, glow_blur)
    img = Image.alpha_composite(img, core)

    # ==================== TEACHER PAUSE, POINT & EXPLAIN OVERLAYS ====================
    if active_pause == "reflection_hit":
        _draw_teacher_pointer(
            img,
            target_xy=m_hit,
            card_box=(64, 166, 404, 272),
            tag="PAUSE & NOTICE #1",
            lines=["Light hits glass mirror,", "bounces back in AIR:", "Angle IN = Angle OUT (40° = 40°)"],
            color=GOLD,
            progress=pause_p,
            real_t=now,
        )
    elif active_pause == "refraction_bend":
        _draw_teacher_pointer(
            img,
            target_xy=r_mid,
            card_box=(62, 430, 444, 538),
            tag="PAUSE & NOTICE #2",
            lines=["Enters water, slows down", "(v = c / 1.33) & bends in:", "40° in air  →  28.9° in water"],
            color=EMERALD,
            progress=pause_p,
            real_t=now,
        )
    elif active_pause == "snell_angle":
        _draw_teacher_pointer(
            img,
            target_xy=r_hit,
            card_box=(76, 174, 476, 282),
            tag="PAUSE & NOTICE #3  •  SNELL'S LAW",
            lines=["Denser glass bends it closer:", "n₁ sin 30°  =  n₂ sin 19.5°", "Compare white straight line vs green ray"],
            color=CYAN,
            progress=pause_p,
            real_t=now,
        )
    elif (n_sc >= 6 and s_idx == 4) or (n_sc < 6 and u >= 0.86):
        hud_t = ImageDraw.Draw(img, "RGBA")
        _draw_pill(hud_t, (272, 522, 1008, 560), fill=(68, 22, 34, 236), outline=CORAL, width=2, r=12)
        hud_t.text((640, 541), "WATCH RIGHT:  Dense → Rare (Glass → Air) speeds up & bends AWAY from normal!", font=F_TINY, fill=WHITE, anchor="mm")

    # Bottom narration bar with animated teacher voice waveform!
    hud = ImageDraw.Draw(img, "RGBA")
    draw_teacher_narration_bar(hud, sc.get("narration", ""), local_p, now)

    # Progress bar + golden pause markers synced to exact scene starts!
    _draw_pill(hud, (46, 692, 1234, 704), fill=(26, 38, 60), width=0, r=6)
    pw = int(1188 * u)
    if pw > 10:
        _draw_pill(hud, (46, 692, 46 + pw, 704), fill=CYAN, width=0, r=6)
    marker_fracs = [float(scenes[i]["start_sec"]) / max(0.001, total_dur) for i in (1, 2, 3)] if n_sc >= 6 else [0.18, 0.44, 0.68]
    for mf in marker_fracs:
        px = 46 + int(1188 * mf)
        hud.ellipse((px - 4, 694, px + 4, 702), fill=GOLD)
    for item in scenes[:-1]:
        sx = 46 + int(1188 * float(item.get("end_sec", 0)) / max(0.001, total_dur))
        hud.line((sx, 690, sx, 706), fill=(7, 12, 24), width=3)

    return img.convert("RGB")
