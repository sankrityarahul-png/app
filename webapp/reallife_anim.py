"""Universal simple, everyday-English 3-part real-life explainer renderer (for ALL subjects/topics).

Makes EVERY concept video in Luna Video Studio look & feel like the beloved Reflection vs Refraction guide:
- Clear 3-part top timeline chips (auto-scaled: 0-20s / 20-40s / 40-60s for 60s, or 10/10/10, 30/30/30).
- Friendly Teacher Avatar + pulsing voice waveform + karaoke subtitles at the bottom.
- Plain everyday visuals with live motion:
    * 'pipe_flow'    : water-in-pipe analogy (great for Ohm's Law, Voltage/Current/Resistance, Blood flow)
    * 'motion_track' : moving vehicle/ball track with speed/distance arrows (Speed vs Velocity, Force, Friction)
    * 'reallife_any' : universal visual story cards with moving pulses & clear everyday metaphors (ANY topic!)
- Scene 2 & 4 feature smooth Teacher 'Pause & Notice' callouts pointing straight to the key visual spot.
- Scene 5 renders the clean Side-by-Side YES/NO 'What Actually Changes?' comparison table.
- Scene 6 renders a 'Think & Guess!' → 'Answer Revealed!' real-life quiz card.
"""

from __future__ import annotations

import math
from typing import Any
from PIL import Image, ImageDraw, ImageFilter

from optics_reallife_anim import (
    BG_BASE,
    BORDER_DIM,
    CORAL,
    DARK_CARD,
    F_BIG,
    F_KARAOKE,
    F_LABEL,
    F_MED,
    F_SMALL,
    F_SMALL_B,
    F_TINY,
    H,
    LAVENDER,
    MINT,
    SKY_BLUE,
    SOFT,
    SUN_GOLD,
    W,
    WARM_ORANGE,
    WHITE,
    _arrowhead,
    _draw_callout,
    _draw_check,
    _draw_cross,
    _draw_footer_strip,
    _draw_teacher_bar,
    _glow_line,
    _photons,
    _pill,
    _text_w,
    _wrap,
    clamp,
    ease_out,
    lerp,
)


def _dark_tint(col: tuple, factor: float = 0.25) -> tuple:
    return tuple(int(c * factor) for c in col[:3]) + (248,)


def _draw_universal_timeline(
    d: ImageDraw.ImageDraw,
    now: float,
    total_dur: float,
    u: float,
    part_idx: int,
    title: str,
    badge_text: str,
    badge_col: tuple,
    chip_labels: list[str],
    topic_tag: str,
):
    d.text((48, 28), f"{topic_tag.upper()}", font=F_TINY, fill=SKY_BLUE, anchor="lm")
    d.text((48, 60), title[:48], font=F_MED if len(title) > 34 else F_BIG, fill=WHITE, anchor="lm")
    d.text((1232, 46), f"{int(now):02d}s / {int(round(total_dur)):02d}s", font=F_LABEL, fill=SOFT, anchor="rm")

    colors = [SUN_GOLD, MINT, LAVENDER]
    _pill(d, (46, 691, 1234, 704), fill=(24, 38, 62), width=0, r=6)
    pw = int(1188 * u)
    if pw > 10:
        _pill(d, (46, 691, 46 + pw, 704), fill=colors[part_idx], width=0, r=6)


def _draw_story_card(bd, gd, cd, box, heading: str, bullets: list[str], bottom_chip: str, col: tuple, lp: float, t: float, is_right: bool = False):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) * 0.5
    _pill(bd, box, fill=DARK_CARD, outline=col[:3] + (185,), width=2, r=18)
    _pill(bd, (x0 + 22, y0 + 18, x1 - 22, y0 + 62), fill=_dark_tint(col, 0.24), outline=col, width=2, r=12)
    bd.text((cx, y0 + 40), heading[:34], font=F_LABEL, fill=col, anchor="mm")

    # Simple animated flowing node path inside each card (so nothing ever feels like a dead slide!)
    y_start = y0 + 96
    usable_h = (y1 - 88) - y_start
    items = [str(b).strip() for b in bullets if str(b).strip()][:3]
    if not items:
        items = ["Watch how this happens in real life"]
    step_gap = usable_h / max(1, len(items))
    for i, line in enumerate(items):
        p_in = ease_out(clamp((lp - i * 0.16) / 0.28))
        if p_in <= 0.02:
            continue
        ny = int(y_start + i * step_gap + (1 - p_in) * 16)
        nh = min(78, int(step_gap - 14))
        _pill(bd, (x0 + 26, ny, x1 - 26, ny + nh), fill=(22, 36, 62, 245), outline=col[:3] + (165,), width=2, r=14)
        # Animated pulsing number orb
        ox, oy = x0 + 56, ny + nh * 0.5
        pulse = 1.0 + 0.08 * math.sin(t * 5.0 + i * 1.3)
        gd.ellipse((ox - 18 * pulse, oy - 18 * pulse, ox + 18 * pulse, oy + 18 * pulse), fill=col[:3] + (110,))
        cd.ellipse((ox - 14, oy - 14, ox + 14, oy + 14), fill=_dark_tint(col, 0.35), outline=col, width=2)
        cd.text((ox, oy), str(i + 1), font=F_TINY, fill=WHITE, anchor="mm")
        wrapped = _wrap(bd, line, F_SMALL_B, (x1 - x0) - 120)[:2]
        ty = ny + nh * 0.5 - (len(wrapped) - 1) * 11
        for j, wl in enumerate(wrapped):
            bd.text((x0 + 84, ty + j * 22), wl, font=F_SMALL_B, fill=WHITE, anchor="lm")
        if i < len(items) - 1 and p_in > 0.4:
            ay0, ay1 = ny + nh + 2, int(y_start + (i + 1) * step_gap) - 2
            if ay1 > ay0 + 6:
                _glow_line(gd, cd, (ox, ay0), (ox, ay1), col, w=3, alpha=0.8)

    if bottom_chip:
        _pill(bd, (x0 + 26, y1 - 60, x1 - 26, y1 - 18), fill=_dark_tint(col, 0.22), outline=col, width=2, r=11)
        bc_lines = _wrap(bd, bottom_chip, F_SMALL_B, (x1 - x0) - 72)
        bd.text((cx, y1 - 39), bc_lines[0], font=F_SMALL_B, fill=WHITE, anchor="mm")


def _draw_pipe_flow_panel(bd, gd, cd, box, col: tuple, t: float, narrow: bool = False):
    """Animated water-pipe analogy for Ohm's Law / Current / Voltage / Resistance / Blood Flow."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) * 0.5
    _pill(bd, box, fill=DARK_CARD, outline=col, width=2, r=18)
    title = "NARROW PIPE  =  HIGH RESISTANCE" if narrow else "WIDE PIPE  =  EASY FLOW"
    _pill(bd, (x0 + 22, y0 + 18, x1 - 22, y0 + 62), fill=_dark_tint(col, 0.24), outline=col, width=2, r=12)
    bd.text((cx, y0 + 40), title, font=F_LABEL, fill=col, anchor="mm")

    # Left tank (push / voltage) -> pipe -> right bucket (current)
    py_mid = (y0 + y1) * 0.5 + 10
    p_half = 20 if narrow else 42
    # Water tank on left
    bd.rounded_rectangle((x0 + 36, py_mid - 74, x0 + 124, py_mid + 64), radius=10, fill=(20, 74, 120, 220), outline=SKY_BLUE, width=3)
    bd.text((x0 + 80, py_mid - 90), "PUSH", font=F_TINY, fill=SUN_GOLD, anchor="mm")
    bd.text((x0 + 80, py_mid), "HIGH\nPRESSURE" if not narrow else "SAME\nPUSH", font=F_TINY, fill=WHITE, anchor="mm", align="center")

    # Horizontal pipe with live flowing water droplets!
    px0, px1 = x0 + 124, x1 - 60
    bd.rectangle((px0, py_mid - p_half, px1, py_mid + p_half), fill=(16, 98, 152, 165), outline=(185, 232, 255, 235), width=3)
    speed = 70 if narrow else 165
    gap = 68 if narrow else 44
    for row_off in ([-p_half * 0.45, p_half * 0.45] if not narrow else [0.0]):
        _photons(gd, cd, (px0 + 8, py_mid + row_off), (px1 - 8, py_mid + row_off), t, speed, gap, col, 1.0)
    # Pipe neck pinch indicator when narrow
    if narrow:
        bd.polygon([(cx - 48, py_mid - 42), (cx - 18, py_mid - p_half), (cx + 18, py_mid - p_half), (cx + 48, py_mid - 42)], fill=(92, 34, 48, 220), outline=CORAL, width=2)
        bd.polygon([(cx - 48, py_mid + 42), (cx - 18, py_mid + p_half), (cx + 18, py_mid + p_half), (cx + 48, py_mid + 42)], fill=(92, 34, 48, 220), outline=CORAL, width=2)
        bd.text((cx, py_mid - 58), "SQUEEZED!", font=F_TINY, fill=CORAL, anchor="mm")

    _pill(bd, (x0 + 26, y1 - 64, x1 - 26, y1 - 20), fill=_dark_tint(col, 0.22), outline=col, width=2, r=11)
    foot = "Less flow gets through (Small Current)" if narrow else "More water flows easily (Big Current)"
    bd.text((cx, y1 - 42), foot, font=F_SMALL_B, fill=WHITE, anchor="mm")
    return (cx, py_mid)


def _draw_motion_track_panel(bd, gd, cd, box, col: tuple, t: float, curved: bool = False):
    """Animated moving car/ball track for Speed vs Velocity, Friction, Force, Gravity, Acceleration."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) * 0.5
    _pill(bd, box, fill=DARK_CARD, outline=col, width=2, r=18)
    title = "DIRECTION CHANGES  (Curved Path)" if curved else "STRAIGHT PATH  (Steady Move)"
    _pill(bd, (x0 + 22, y0 + 18, x1 - 22, y0 + 62), fill=_dark_tint(col, 0.24), outline=col, width=2, r=12)
    bd.text((cx, y0 + 40), title, font=F_LABEL, fill=col, anchor="mm")

    tx0, tx1, ty = x0 + 44, x1 - 44, (y0 + y1) * 0.5 + 18
    prog = (t * 0.28) % 1.0
    if not curved:
        bd.line((tx0, ty, tx1, ty), fill=(110, 142, 184, 190), width=6)
        bx = lerp(tx0 + 18, tx1 - 18, prog)
        by = ty - 14
        _glow_line(gd, cd, (bx - 28, by), (bx + 42, by), col, w=4)
        _arrowhead(cd, (bx + 48, by), 1, 0, col, size=11)
        cd.text((bx + 10, by - 26), "SAME WAY", font=F_TINY, fill=col, anchor="mm")
    else:
        pts = [(lerp(tx0 + 12, tx1 - 12, k / 40.0), ty + 20 - math.sin(k / 40.0 * math.pi) * 92) for k in range(41)]
        bd.line(pts, fill=(110, 142, 184, 190), width=5)
        idx = min(39, int(prog * 40))
        bx, by = pts[idx]
        nx, ny = pts[idx + 1]
        dx, dy = nx - bx, ny - by
        mag = math.hypot(dx, dy) or 1.0
        _glow_line(gd, cd, (bx, by), (bx + dx / mag * 46, by + dy / mag * 46), col, w=4)
        _arrowhead(cd, (bx + dx / mag * 50, by + dy / mag * 50), dx, dy, col, size=11)
        cd.text((cx, ty + 48), "Direction keeps turning!", font=F_TINY, fill=col, anchor="mm")

    gd.ellipse((bx - 18, by - 18, bx + 18, by + 18), fill=col[:3] + (180,))
    cd.ellipse((bx - 12, by - 12, bx + 12, by + 12), fill=col, outline=WHITE, width=2)

    _pill(bd, (x0 + 26, y1 - 64, x1 - 26, y1 - 20), fill=_dark_tint(col, 0.22), outline=col, width=2, r=11)
    foot = "Velocity changes even if speed stays same!" if curved else "Steady motion in one straight direction"
    bd.text((cx, y1 - 42), foot, font=F_SMALL_B, fill=WHITE, anchor="mm")
    return (bx, by)


def _scene_difference(base, bd, spec: dict, sc: dict, lp: float) -> Image.Image:
    vd = spec.get("visual_data") or {}
    left = vd.get("compare_left") or {}
    right = vd.get("compare_right") or {}
    c = spec.get("concept") or {}
    diff_rows = spec.get("diff_rows") or []

    left_title = left.get("title") or "IDEA 1"
    right_title = right.get("title") or "IDEA 2"
    if len(diff_rows) >= 2:
        l_rows = [(r.get("q", ""), r.get("a", ""), bool(r.get("a_yes", False))) for r in diff_rows[:3]]
        r_rows = [(r.get("q", ""), r.get("b", ""), bool(r.get("b_yes", True))) for r in diff_rows[:3]]
    else:
        st = sc.get("steps") or []
        l_rows = [
            ("Main idea", (left.get("value") or (st[0] if st else "Core rule"))[:26], True),
            ("In real life", (left.get("note") or c.get("analogy", ""))[:26], True),
            ("Watch out for", (c.get("exam_trap") or "Check units")[:26], False),
        ]
        r_rows = [
            ("Main idea", (right.get("value") or (st[1] if len(st) > 1 else c.get("core_formula", "")))[:26], True),
            ("In real life", (right.get("note") or "Everyday example")[:26], True),
            ("Key change", (sc.get("formula") or c.get("golden_rule", ""))[:26], True),
        ]

    for title, col, x0, x1, rows in [
        (left_title, SUN_GOLD, 66, 616, l_rows),
        (right_title, MINT, 664, 1214, r_rows),
    ]:
        _pill(bd, (x0, 134, x1, 466), fill=DARK_CARD, outline=col, width=2, r=18)
        _pill(bd, (x0 + 20, 152, x1 - 20, 198), fill=_dark_tint(col, 0.24), outline=col, width=2, r=12)
        bd.text(((x0 + x1) * 0.5, 175), str(title)[:28], font=F_MED, fill=col, anchor="mm")
        for i, (ql, al, is_yes) in enumerate(rows):
            rp = ease_out(clamp((lp - i * 0.16) / 0.28))
            if rp <= 0.02:
                continue
            yy = int(222 + i * 74 + (1 - rp) * 14)
            _pill(bd, (x0 + 20, yy, x1 - 20, yy + 60), fill=(22, 36, 62, 245), outline=BORDER_DIM, width=1, r=11)
            bd.text((x0 + 36, yy + 30), str(ql)[:22], font=F_SMALL_B, fill=SOFT, anchor="lm")
            bc = MINT if is_yes else CORAL
            bx = x1 - 44
            bd.ellipse((bx - 12, yy + 18, bx + 12, yy + 42), fill=_dark_tint(bc, 0.26), outline=bc, width=2)
            if is_yes:
                _draw_check(bd, bx, yy + 30, 11, bc, width=3)
            else:
                _draw_cross(bd, bx, yy + 30, 10, bc, width=3)
            wrapped = _wrap(bd, str(al), F_SMALL_B, 270)[:2]
            ty = yy + 30 - (len(wrapped) - 1) * 10
            for j, wl in enumerate(wrapped):
                bd.text((bx - 22, ty + j * 20), wl, font=F_SMALL_B, fill=WHITE, anchor="rm")

    bd.ellipse((612, 272, 668, 328), fill=(20, 32, 56), outline=LAVENDER, width=3)
    bd.text((640, 300), "VS", font=F_LABEL, fill=LAVENDER, anchor="mm")

    rule = c.get("golden_rule") or sc.get("formula") or "Focus on the ONE thing that changes!"
    _pill(bd, (118, 486, 1162, 560), fill=(36, 26, 68, 242), outline=LAVENDER, width=2, r=16)
    bd.text((640, 510), "EASY WAY TO REMEMBER:", font=F_TINY, fill=LAVENDER, anchor="mm")
    bd.text((640, 538), _wrap(bd, rule, F_MED, 980)[0], font=F_MED, fill=WHITE, anchor="mm")
    return base


def _scene_summary(base, bd, spec: dict, sc: dict, lp: float) -> Image.Image:
    c = spec.get("concept") or {}
    takeaways = c.get("takeaways") or []
    pt_a = takeaways[0] if takeaways else (sc.get("steps")[0] if sc.get("steps") else c.get("analogy", "Simple everyday idea"))
    pt_b = takeaways[1] if len(takeaways) > 1 else (sc.get("steps")[1] if len(sc.get("steps") or []) > 1 else c.get("golden_rule", "Easy to remember"))

    _pill(bd, (66, 134, 1214, 224), fill=_dark_tint(MINT, 0.22), outline=MINT, width=2, r=16)
    bd.text((640, 159), "FINAL SUMMARY  •  EASY RECAP", font=F_TINY, fill=MINT, anchor="mm")
    bd.text((640, 194), _wrap(bd, c.get("golden_rule") or sc.get("formula") or spec.get("title", ""), F_MED, 1080)[0], font=F_MED, fill=WHITE, anchor="mm")

    for idx, (lbl, txt, col, x0, x1) in enumerate([
        ("KEY POINT 1", pt_a, SUN_GOLD, 66, 622),
        ("KEY POINT 2", pt_b, MINT, 658, 1214),
    ]):
        _pill(bd, (x0, 254, x1, 498), fill=DARK_CARD, outline=col, width=2, r=18)
        p_in = ease_out(clamp((lp - idx * 0.14) / 0.25))
        _pill(bd, (x0 + 26, 280, x1 - 26, 324), fill=_dark_tint(col, 0.26), outline=col, width=2, r=11)
        bd.text(((x0 + x1) * 0.5, 302), lbl, font=F_TINY, fill=col, anchor="mm")
        body = _wrap(bd, txt, F_MED, (x1 - x0) - 80)[:3]
        by = 404 - (len(body) - 1) * 15
        for j, ln in enumerate(body):
            bd.text(((x0 + x1) * 0.5, int(by + j * 30 + (1 - p_in) * 14)), ln, font=F_MED, fill=WHITE, anchor="mm")

    _draw_footer_strip(bd, _wrap(bd, f"Remember:  {c.get('golden_rule') or sc.get('formula') or spec.get('title', '')}", F_LABEL, 1120)[0], MINT)
    return base


def _detect_visual_kind(spec: dict) -> str:
    txt = f"{spec.get('title','')} {spec.get('topic','')} {spec.get('concept',{}).get('name','')} {spec.get('concept',{}).get('analogy','')}".lower()
    if any(k in txt for k in ("ohm", "voltage", "current", "resistor", "resistance", "circuit", "pipe", "pressure", "blood")):
        return "pipe_flow"
    if any(k in txt for k in ("speed", "velocity", "motion", "projectile", "acceleration", "friction", "gravity", "force", "momentum", "newton")):
        return "motion_track"
    return "reallife_any"


def render_universal_reallife_frame(spec: dict, sc: dict, s_idx: int, local_p: float, now: float, total_dur: float) -> Image.Image:
    base = BG_BASE.copy()
    bd = ImageDraw.Draw(base, "RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(core, "RGBA")

    scenes = spec.get("scenes") or []
    n_sc = max(1, len(scenes))
    u = clamp(now / max(0.001, total_dur))
    t_third = total_dur / 3.0
    c = spec.get("concept") or {}
    vd = spec.get("visual_data") or {}
    vkind = _detect_visual_kind(spec)

    # Map scene index cleanly to 3 equal thirds (supports 4, 6, or 8 scenes!)
    if n_sc == 4:
        part_idx = 0 if s_idx == 0 else (1 if s_idx == 1 else 2)
        is_pause = s_idx in (1,)
        is_diff = s_idx == 2
        is_quiz = s_idx == 3
    else:
        part_idx = 0 if s_idx < n_sc / 3.0 else (1 if s_idx < 2 * n_sc / 3.0 else 2)
        is_pause = s_idx in (1, 3)
        is_diff = (s_idx == n_sc - 2)
        is_quiz = (s_idx == n_sc - 1)

    name_a = (vd.get("compare_left", {}).get("title") or "PART 1")[:16].upper()
    name_b = (vd.get("compare_right", {}).get("title") or "PART 2")[:16].upper()
    chip_labels = [
        f"1. {name_a} (0–{int(round(t_third))}s)",
        f"2. {name_b} ({int(round(t_third))}–{int(round(t_third*2))}s)",
        f"3. SUMMARY ({int(round(t_third*2))}–{int(round(total_dur))}s)",
    ]

    if is_diff:
        badge, bcol = "PART 3  •  SIDE-BY-SIDE", LAVENDER
        title = sc.get("heading") or "What Actually Changes?"
        _draw_universal_timeline(bd, now, total_dur, u, 2, title, badge, bcol, chip_labels, spec.get("topic", "Everyday Science"))
        img = _scene_difference(base, bd, spec, sc, local_p)
    elif is_quiz:
        badge, bcol = "KEY TAKEAWAY", MINT
        title = sc.get("heading") or "Final Summary"
        _draw_universal_timeline(bd, now, total_dur, u, 2, title, badge, bcol, chip_labels, spec.get("topic", "Everyday Science"))
        img = _scene_summary(base, bd, spec, sc, local_p)
    else:
        bcol = SUN_GOLD if part_idx == 0 else MINT
        badge = f"PAUSED  •  KEY POINT" if is_pause else f"PART {part_idx + 1}  •  REAL LIFE"
        title = sc.get("heading") or spec.get("title", "Simple Real-Life Guide")
        _draw_universal_timeline(bd, now, total_dur, u, part_idx, title, badge, bcol, chip_labels, spec.get("topic", "Everyday Science"))

        st = sc.get("steps") or [c.get("analogy", "")]
        _draw_story_card(
            bd, gd, cd,
            (46, 128, 650, 514),
            f"REAL LIFE  •  {sc.get('badge', f'PART {part_idx+1}')}",
            st,
            sc.get("formula") or c.get("core_formula", ""),
            bcol,
            local_p,
            now,
        )

        # Right panel: live everyday analogy animation!
        right_box = (676, 128, 1234, 514)
        target_xy = (955, 322)
        if vkind == "pipe_flow":
            target_xy = _draw_pipe_flow_panel(bd, gd, cd, right_box, bcol, now, narrow=(part_idx == 1))
        elif vkind == "motion_track":
            target_xy = _draw_motion_track_panel(bd, gd, cd, right_box, bcol, now, curved=(part_idx == 1))
        else:
            right_items = [
                c.get("analogy") or "Think of something you see every day.",
                c.get("symbols_note") or c.get("golden_rule") or "Simple idea, zero hard words.",
                (c.get("takeaways")[part_idx] if len(c.get("takeaways", [])) > part_idx else sc.get("formula", "")),
            ]
            _draw_story_card(bd, gd, cd, right_box, "EVERYDAY PICTURE", right_items, "Watch & picture it in real life", SKY_BLUE if part_idx == 0 else WARM_ORANGE, local_p, now, is_right=True)

        img = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=6)))
        img = Image.alpha_composite(img, core)

        if is_pause and 0.16 <= local_p <= 0.86:
            pp = min(1.0, (local_p - 0.16) / 0.12, (0.86 - local_p) / 0.12)
            note = sc.get("formula") or c.get("golden_rule") or "Remember this simple rule!"
            analogy_line = _wrap(bd, c.get("analogy") or "Watch what happens right here.", F_SMALL_B, 515)[:2]
            _draw_callout(
                img,
                target=target_xy,
                box=(72, 406, 624, 518),
                tag="PAUSE & NOTICE  •  SIMPLE IDEA",
                lines=(analogy_line + [note[:48]])[:3],
                col=bcol,
                p=pp,
                real_t=now,
            )

        hud_f = ImageDraw.Draw(img, "RGBA")
        _draw_footer_strip(hud_f, _wrap(hud_f, f"Remember:  {c.get('golden_rule') or sc.get('formula') or ''}", F_LABEL, 1120)[0], bcol)

    hud = ImageDraw.Draw(img, "RGBA")
    _draw_teacher_bar(hud, sc.get("narration", ""), local_p, now)
    return img.convert("RGB")
