"""Universal Real-Life Visual Scene Engine — 80% Living Visual Animation, Zero Wall-of-Text!

Every scene draws a FULL-STAGE animated real-life diagram (1188×408 px) directly from a tiny
GPT-6 Luna JSON `vis` object (~25 tokens/scene, keeping 60s total OpenAI cost ~$0.00050–$0.00060):
    "vis": {
      "actors": [{"icon": "phone", "label": "Phone", "x": 0.16, "y": 0.56}, ...],
      "links":  [{"from": 0, "to": 1, "style": "wave|cable|flow|ray|force|bounce|block", "label": "Wi-Fi", "dir": "fwd|back|both"}],
      "focus":  1,
      "callout": "Short <=9 word pointer note"
    }

Supports 42 crisp, colorful, high-contrast vector real-life objects (drawn with PIL shapes + glow),
animated traveling packets/droplets/waves/photons/force arrows, brick-wall signal blocking,
teacher pause-and-point spotlight rings, dual side-by-side animated comparison (Scene 5),
and animated real-life quiz reveal (Scene 6).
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
    F_LABEL,
    F_MED,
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
    _draw_face,
    _draw_teacher_bar,
    _glow_line,
    _photons,
    _pill,
    _wrap,
    clamp,
    ease_out,
    lerp,
)

# Canonical palette tint helper
def _tint(col: tuple, f: float = 0.25) -> tuple:
    return tuple(int(c * f) for c in col[:3]) + (248,)


ICON_SYNONYMS: dict[str, str] = {
    "smartphone": "phone", "mobile": "phone", "cell": "phone", "iphone": "phone", "device": "phone",
    "computer": "laptop", "pc": "laptop", "screen": "laptop", "tv": "laptop", "monitor": "laptop", "video": "laptop",
    "wifi": "router", "modem": "router", "hotspot": "router", "gateway": "router", "antenna": "tower",
    "celltower": "tower", "mast": "tower", "signal": "tower", "radio": "tower", "5g": "tower", "4g": "tower",
    "database": "server", "website": "server", "datacenter": "server", "host": "server", "service": "server", "youtube": "server",
    "internet": "earth", "world": "earth", "globe": "earth", "web": "earth", "network": "earth", "planet": "earth",
    "fiber": "cable", "wire": "cable", "cord": "cable", "pipe": "cable", "tube": "cable",
    "rain": "cloud", "steam": "cloud", "gas": "cloud", "mist": "cloud", "co2": "cloud", "air": "cloud", "weather": "cloud",
    "solar": "sun", "light": "sun", "heat": "sun", "day": "sun", "lamp": "bulb", "led": "bulb",
    "ocean": "water", "sea": "water", "pond": "water", "lake": "water", "river": "water", "pool": "water", "liquid": "water", "glass": "water",
    "raindrop": "drop", "droplet": "drop", "sweat": "drop", "oil": "drop", "acid": "drop", "blood": "drop",
    "flame": "fire", "stove": "fire", "burn": "fire", "hot": "fire", "boil": "fire",
    "cold": "ice", "cool": "ice", "freeze": "ice", "snow": "ice", "fridge": "ice", "ac": "ice",
    "plant": "leaf", "chlorophyll": "leaf", "food": "leaf", "sugar": "leaf", "glucose": "leaf", "oxygen": "drop",
    "forest": "tree", "wood": "tree", "nature": "tree",
    "user": "person", "student": "person", "human": "person", "man": "person", "woman": "person", "you": "person", "kid": "person", "friend": "person",
    "hear": "ear", "hearing": "ear", "listen": "ear",
    "see": "eye", "vision": "eye", "look": "eye",
    "sound": "speaker", "music": "speaker", "voice": "speaker", "alarm": "speaker", "bell": "speaker",
    "brick": "wall", "barrier": "wall", "obstacle": "wall", "room": "house", "home": "house", "building": "house",
    "energy": "battery", "power": "battery", "voltage": "battery", "charge": "battery", "cell_bat": "battery",
    "electron": "atom", "proton": "atom", "particle": "atom", "molecule": "atom", "chemistry": "atom",
    "vehicle": "car", "bike": "car", "bus": "car", "truck": "car", "train": "car",
    "apple": "ball", "stone": "ball", "fruit": "ball", "football": "ball", "object": "ball",
    "iron": "magnet", "compass": "magnet", "north": "magnet", "south": "magnet",
    "dish": "satellite", "space": "satellite", "gps": "satellite", "orbit": "satellite",
    "gem": "diamond", "crystal": "diamond", "sparkle": "diamond", "prism": "diamond",
    "temp": "thermometer", "fever": "thermometer", "temperature": "thermometer",
    "time": "clock", "timer": "clock", "hour": "clock", "second": "clock",
    "money": "coin", "price": "coin", "cost": "coin", "bank": "house",
    "pump": "heart", "pulse": "heart", "body": "heart",
    "wind": "fan", "breeze": "fan", "blow": "fan",
    "safe": "shield", "protect": "shield", "immune": "shield",
    "cpu": "chip", "processor": "chip", "brain": "chip", "sensor": "chip",
    "bottle": "flask", "beaker": "flask", "chemical": "flask", "base": "flask", "reaction": "flask", "solution": "flask",
    "key": "lock", "password": "lock", "secure": "lock",
    "finch": "bird", "sparrow": "bird", "eagle": "bird", "crow": "bird", "owl": "bird", "parrot": "bird", "flock": "bird", "chick": "egg", "chicks": "egg", "nest": "egg", "hatch": "egg",
    "petal": "flower", "blossom": "flower", "nectar": "flower", "rose": "flower", "bloom": "flower",
    "seed": "seed", "seeds": "seed", "sprout": "seed", "grain": "seed", "bean": "seed",
    "bee": "bee", "insect": "bee", "bug": "bee", "butterfly": "bee", "pollen": "bee",
    "shark": "fish", "whale": "fish", "dolphin": "fish", "salmon": "fish",
    "gene": "dna", "genes": "dna", "helix": "dna", "trait": "dna", "traits": "dna", "inherit": "dna",
    "bacteria": "cell", "virus": "cell", "microbe": "cell", "tissue": "cell", "organ": "cell",
    "ship": "boat", "vessel": "boat", "raft": "boat",
    "jet": "plane", "flight": "plane", "airplane": "plane", "aircraft": "plane",
    "machine": "gear", "engine": "gear", "motor": "gear", "wheel": "gear", "cog": "gear",
    "dog": "animal", "cat": "animal", "lion": "animal", "wolf": "animal", "bear": "animal", "deer": "animal", "rabbit": "animal", "horse": "animal", "animal": "animal", "mammal": "animal",
    "note": "book", "page": "book", "notebook": "book", "study": "book", "school": "book", "story": "book",
    "cup": "water", "mug": "water", "jug": "water", "bottle": "flask",
}


def _norm_icon(name: str) -> str:
    k = str(name or "").strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    for known in (
        "phone", "laptop", "router", "tower", "server", "earth", "cloud", "sun", "moon", "water", "drop",
        "fire", "ice", "leaf", "tree", "person", "eye", "ear", "speaker", "wall", "house", "battery", "bulb",
        "atom", "car", "ball", "magnet", "satellite", "diamond", "mirror", "thermometer", "clock", "coin",
        "heart", "fan", "shield", "chip", "flask", "lock", "cable", "rocket", "mountain", "book", "weight",
        "bird", "flower", "egg", "seed", "bee", "fish", "dna", "cell", "boat", "plane", "gear", "animal",
    ):
        if k == known:
            return known
    for syn, tgt in ICON_SYNONYMS.items():
        if syn in k or k in syn and len(k) >= 3:
            return tgt
    return "ball"


def _draw_single_bird(bd, cd, bx: float, by: float, s: float, long_beak: bool = False, body_col: tuple = SKY_BLUE, flip_x: bool = False, wing_flap: float = 0.0):
    d = -1.0 if flip_x else 1.0
    # Tail feathers
    bd.polygon([(bx - 22 * s * d, by + 2 * s), (bx - 42 * s * d, by - 10 * s), (bx - 38 * s * d, by + 10 * s)], fill=tuple(int(c * 0.78) for c in body_col))
    # Legs
    bd.line((bx - 6 * s * d, by + 20 * s, bx - 8 * s * d, by + 34 * s), fill=SUN_GOLD, width=max(2, int(3 * s)))
    bd.line((bx + 6 * s * d, by + 20 * s, bx + 4 * s * d, by + 34 * s), fill=SUN_GOLD, width=max(2, int(3 * s)))
    bd.line((bx - 13 * s * d, by + 34 * s, bx - 2 * s * d, by + 34 * s), fill=SUN_GOLD, width=max(2, int(2.5 * s)))
    bd.line((bx - 1 * s * d, by + 34 * s, bx + 10 * s * d, by + 34 * s), fill=SUN_GOLD, width=max(2, int(2.5 * s)))
    # Round body
    bd.ellipse((bx - 26 * s, by - 16 * s, bx + 20 * s, by + 24 * s) if not flip_x else (bx - 20 * s, by - 16 * s, bx + 26 * s, by + 24 * s), fill=body_col, outline=WHITE, width=max(1, int(2 * s)))
    # Animated wing (gentle flap!)
    wy = by - 4 * s - wing_flap * 6 * s
    wbox = (bx - 18 * s, wy, bx + 10 * s, wy + 22 * s) if not flip_x else (bx - 10 * s, wy, bx + 18 * s, wy + 22 * s)
    bd.pieslice(wbox, 10 if not flip_x else -15, 195 if not flip_x else 170, fill=tuple(min(255, int(c * 1.15)) for c in body_col), outline=WHITE, width=max(1, int(1.5 * s)))
    # Head
    hbox = (bx + 4 * s, by - 28 * s, bx + 30 * s, by - 2 * s) if not flip_x else (bx - 30 * s, by - 28 * s, bx - 4 * s, by - 2 * s)
    bd.ellipse(hbox, fill=body_col, outline=WHITE, width=max(1, int(2 * s)))
    # Beak: visibly SHORT vs unmistakably LONG! Returns exact beak tip (tx, ty) for physics/contact!
    b_len = 74.0 if long_beak else 41.0
    tip_x = bx + b_len * s * d
    tip_y = by - 13 * s
    cd.polygon([(bx + 26 * s * d, by - 20 * s), (tip_x, tip_y), (bx + 26 * s * d, by - 8 * s)], fill=SUN_GOLD if long_beak else WARM_ORANGE, outline=WHITE, width=1)
    # Friendly eye
    ex = bx + 20 * s * d
    cd.ellipse((ex - 3 * s, by - 20 * s, ex + 3 * s, by - 14 * s), fill=(12, 18, 30))
    cd.ellipse((ex - 1 * s * d - 1, by - 19 * s, ex - 1 * s * d + 1, by - 17 * s), fill=WHITE)
    return (tip_x, tip_y)


def _draw_deep_flower(bd, gd, cd, fx: float, fy: float, s: float, nectar_glow: float = 1.0):
    """Deep pink trumpet flower opening rightward — returns exact golden nectar drop (nx, ny) inside cup."""
    bd.line((fx - 12 * s, fy + 16 * s, fx - 12 * s, fy + 66 * s), fill=(48, 178, 102), width=max(4, int(7 * s)))
    bd.ellipse((fx - 44 * s, fy + 26 * s, fx - 12 * s, fy + 44 * s), fill=(52, 192, 114), outline=MINT, width=2)
    bd.ellipse((fx - 12 * s, fy + 34 * s, fx + 20 * s, fy + 50 * s), fill=(52, 192, 114), outline=MINT, width=2)
    # Long deep flower tube opening RIGHT toward incoming bird beak!
    tube = [(fx - 46 * s, fy - 18 * s), (fx + 38 * s, fy - 42 * s), (fx + 38 * s, fy + 20 * s), (fx - 46 * s, fy + 2 * s)]
    bd.polygon(tube, fill=(228, 76, 136), outline=WHITE, width=3)
    # Translucent cut-away inner window so student clearly sees the beak reaching INSIDE the tube!
    inner = [(fx - 40 * s, fy - 12 * s), (fx + 34 * s, fy - 32 * s), (fx + 34 * s, fy + 10 * s), (fx - 40 * s, fy - 2 * s)]
    bd.polygon(inner, fill=(142, 32, 82))
    # Outer flared petal rim
    bd.ellipse((fx + 22 * s, fy - 44 * s, fx + 52 * s, fy + 22 * s), outline=(255, 190, 220), width=3)
    # Glowing golden nectar pool deep inside the flower base!
    nx, ny = fx - 26 * s, fy - 6 * s
    nr = 15 * s * (0.9 + 0.25 * nectar_glow)
    gd.ellipse((nx - nr, ny - nr, nx + nr, ny + nr), fill=SUN_GOLD[:3] + (int(215 * nectar_glow),))
    cd.ellipse((nx - 9 * s, ny - 9 * s, nx + 9 * s, ny + 9 * s), fill=SUN_GOLD, outline=WHITE, width=2)
    return (nx, ny)


def _render_beak_reach_movie(base, bd, gd, cd, lp: float, t: float) -> Image.Image:
    """TRUE animated feeding scene: Long-beak bird flies in & dips beak INTO nectar; Short-beak hits rim & falls short!"""
    # Left stage: LONG BEAK (reaches!) | Right stage: SHORT BEAK (too short!)
    stages = [
        (46, 98, 622, 514, True, MINT, "LONG BEAK  —  CAN REACH NECTAR"),
        (658, 98, 1234, 514, False, CORAL, "SHORT BEAK  —  CAN'T REACH"),
    ]
    # Smooth fly-in movie timeline (0..0.38 glide to flower, 0.38..1.0 active drinking / failed stretch!)
    fly_p = ease_out(clamp(lp / 0.38))
    reach_p = clamp((lp - 0.36) / 0.18)
    s = 1.48

    for x0, y0, x1, y1, is_long, col, hdr in stages:
        cx = (x0 + x1) * 0.5
        _pill(bd, (x0, y0, x1, y1), fill=DARK_CARD, outline=col[:3] + (185,), width=2, r=20)
        _pill(bd, (x0 + 20, y0 + 18, x1 - 20, y0 + 58), fill=_tint(col, 0.24), outline=col, width=2, r=12)
        bd.text((cx, y0 + 38), hdr, font=F_LABEL, fill=col, anchor="mm")

        # Draw cut-away deep flower on the left of each stage!
        fx, fy = x0 + 150, 326
        nx, ny = _draw_deep_flower(bd, gd, cd, fx, fy, s, nectar_glow=1.0 + (0.3 * math.sin(t * 7.0) if (is_long and reach_p > 0.2) else 0.0))
        # Tiny label pointing to golden nectar inside
        bd.text((fx - 38, fy - 58), "NECTAR", font=F_TINY, fill=SUN_GOLD, anchor="mm")
        bd.line((fx - 38, fy - 48, nx, ny - 14), fill=SUN_GOLD, width=2)

        # Bird flies from right side directly toward flower opening!
        # Math: exact tip_x = bx - (74*s if long else 41*s)
        #   Long beak: land so tip_x == nx (dipping straight INSIDE flower cup touching golden nectar!)
        #   Short beak: rim blocks body at ~x_rim = fx + 92*s -> beak stops VISIBLY SHORT (~68px gap!)
        start_bx = x1 - 92
        end_bx = (nx + 74.0 * s) if is_long else (fx + 102.0 * s)
        bx = lerp(start_bx, end_bx, fly_p)
        bob = (4.0 * math.sin(t * 6.0) * (1.0 - 0.65 * fly_p)) + (3.0 * math.sin(t * 8.0) if (not is_long and reach_p > 0.2) else 0.0)
        by = ny + 13.0 * s + bob  # aligns beak tip straight along horizontal line with golden nectar!
        flap = math.sin(t * 14.0) if fly_p < 0.96 else (0.3 * math.sin(t * 6.0))
        tip_x, tip_y = _draw_single_bird(bd, cd, bx, by, s, long_beak=is_long, body_col=MINT if is_long else WARM_ORANGE, flip_x=True, wing_flap=flap)

        if reach_p > 0.05:
            if is_long:
                # Glowing golden contact spark + nectar droplets traveling UP beak into bird!
                rr = 14 + 10 * math.sin(t * 9.0)
                gd.ellipse((nx - rr, ny - rr, nx + rr, ny + rr), fill=SUN_GOLD[:3] + (210,))
                cd.ellipse((nx - 8, ny - 8, nx + 8, ny + 8), outline=MINT, width=3)
                _photons(gd, cd, (nx, ny), (bx - 28, tip_y), t, 120, 32, SUN_GOLD, 1.0)
                _pill(cd, (x0 + 36, y1 - 68, x1 - 36, y1 - 22), fill=_tint(MINT, 0.28), outline=MINT, width=2, r=12)
                cd.text((cx, y1 - 45), "REACHES NECTAR  •  GETS FOOD!", font=F_LABEL, fill=MINT, anchor="mm")
            else:
                # Bright coral GAP arrow clearly showing why short beak misses the nectar!
                gx0, gx1, gy = nx + 14, tip_x - 6, ny
                if gx1 > gx0 + 10:
                    cd.line((gx0, gy, gx1, gy), fill=CORAL, width=4)
                    _arrowhead(cd, (gx0, gy), -1, 0, CORAL, size=10)
                    _arrowhead(cd, (gx1, gy), 1, 0, CORAL, size=10)
                    _pill(cd, ((gx0 + gx1) * 0.5 - 38, gy - 44, (gx0 + gx1) * 0.5 + 38, gy - 20), fill=(72, 22, 34, 245), outline=CORAL, width=2, r=8)
                    cd.text(((gx0 + gx1) * 0.5, gy - 32), "GAP!", font=F_TINY, fill=CORAL, anchor="mm")
                _pill(cd, (x0 + 36, y1 - 68, x1 - 36, y1 - 22), fill=_tint(CORAL, 0.28), outline=CORAL, width=2, r=12)
                cd.text((cx, y1 - 45), "TOO SHORT  •  MISSES NECTAR!", font=F_LABEL, fill=CORAL, anchor="mm")
        else:
            _pill(bd, (x0 + 56, y1 - 66, x1 - 56, y1 - 24), fill=(22, 36, 62, 235), outline=BORDER_DIM, width=2, r=12)
            bd.text((cx, y1 - 45), "Flying in to reach nectar...", font=F_SMALL_B, fill=SOFT, anchor="mm")

    img = Image.alpha_composite(base, glow_blur_img(gd))
    img = Image.alpha_composite(img, core_from_cd(cd))
    return img


def glow_blur_img(gd: ImageDraw.ImageDraw) -> Image.Image:
    return gd._image.filter(ImageFilter.GaussianBlur(radius=6))


def core_from_cd(cd: ImageDraw.ImageDraw) -> Image.Image:
    return cd._image


def draw_icon(bd: ImageDraw.ImageDraw, gd: ImageDraw.ImageDraw, cd: ImageDraw.ImageDraw, icon: str, cx: float, cy: float, s: float, t: float, col: tuple = SKY_BLUE, label: str = ""):
    """Draw a bold, charming, instantly recognizable real-life icon centered at (cx, cy) with scale s (~1.0 = 96px)."""
    kind = _norm_icon(icon)
    lbl_l = str(label or "").lower()
    r = 44.0 * s

    if kind == "phone":
        bd.rounded_rectangle((cx - 24 * s, cy - 42 * s, cx + 24 * s, cy + 42 * s), radius=int(8 * s), fill=(26, 38, 62), outline=WHITE, width=3)
        bd.rounded_rectangle((cx - 19 * s, cy - 31 * s, cx + 19 * s, cy + 27 * s), radius=int(4 * s), fill=(18, 92, 152))
        # Animated screen glow bar (video playing!)
        w_bar = 10 + 18 * (0.5 + 0.5 * math.sin(t * 3.0))
        cd.polygon([(cx - 5 * s, cy - 10 * s), (cx - 5 * s, cy + 8 * s), (cx + 9 * s, cy - 1 * s)], fill=SUN_GOLD)
        cd.rounded_rectangle((cx - 14 * s, cy + 16 * s, cx - 14 * s + w_bar * s, cy + 20 * s), radius=2, fill=MINT)
        bd.ellipse((cx - 3.5 * s, cy + 31 * s, cx + 3.5 * s, cy + 38 * s), fill=SOFT)
    elif kind == "laptop":
        bd.rounded_rectangle((cx - 36 * s, cy - 28 * s, cx + 36 * s, cy + 18 * s), radius=int(6 * s), fill=(26, 38, 62), outline=WHITE, width=3)
        bd.rectangle((cx - 30 * s, cy - 22 * s, cx + 30 * s, cy + 12 * s), fill=(20, 96, 156))
        cd.polygon([(cx - 6 * s, cy - 12 * s), (cx - 6 * s, cy + 4 * s), (cx + 10 * s, cy - 4 * s)], fill=SUN_GOLD)
        bd.polygon([(cx - 46 * s, cy + 20 * s), (cx + 46 * s, cy + 20 * s), (cx + 38 * s, cy + 32 * s), (cx - 38 * s, cy + 32 * s)], fill=(130, 152, 182), outline=WHITE, width=2)
    elif kind == "router":
        # Two antennas + blinking LEDs!
        bd.line((cx - 22 * s, cy + 2 * s, cx - 32 * s, cy - 36 * s), fill=WHITE, width=max(2, int(4 * s)))
        bd.line((cx + 22 * s, cy + 2 * s, cx + 32 * s, cy - 36 * s), fill=WHITE, width=max(2, int(4 * s)))
        # Tiny live signal arcs above router
        for k in range(2):
            rr = (14 + k * 12 + (t * 14) % 10) * s
            a = int(190 * (1.0 - ((t * 14) % 10) / 14.0))
            cd.arc((cx - rr, cy - 36 * s - rr, cx + rr, cy - 36 * s + rr), 220, 320, fill=MINT[:3] + (max(60, a),), width=2)
        bd.rounded_rectangle((cx - 38 * s, cy + 2 * s, cx + 38 * s, cy + 30 * s), radius=int(7 * s), fill=(36, 52, 78), outline=MINT, width=3)
        for idx in range(3):
            lx = cx - 18 * s + idx * 14 * s
            on = (int(t * 4 + idx) % 2 == 0)
            lc = MINT if on else (52, 92, 82)
            gd.ellipse((lx - 6 * s, cy + 10 * s, lx + 6 * s, cy + 22 * s), fill=lc[:3] + (180 if on else 40,))
            cd.ellipse((lx - 3.5 * s, cy + 12.5 * s, lx + 3.5 * s, cy + 19.5 * s), fill=lc)
    elif kind == "tower":
        bd.polygon([(cx, cy - 38 * s), (cx - 24 * s, cy + 38 * s), (cx + 24 * s, cy + 38 * s)], outline=SKY_BLUE, width=3)
        bd.line((cx - 16 * s, cy + 14 * s, cx + 16 * s, cy + 14 * s), fill=SKY_BLUE, width=2)
        bd.line((cx - 9 * s, cy - 10 * s, cx + 9 * s, cy - 10 * s), fill=SKY_BLUE, width=2)
        gd.ellipse((cx - 10 * s, cy - 48 * s, cx + 10 * s, cy - 28 * s), fill=CORAL[:3] + (200,))
        cd.ellipse((cx - 6 * s, cy - 44 * s, cx + 6 * s, cy - 32 * s), fill=CORAL)
        for k in range(2):
            rr = (18 + k * 14 + (t * 16) % 12) * s
            cd.arc((cx - rr, cy - 38 * s - rr, cx + rr, cy - 38 * s + rr), 140, 220, fill=SKY_BLUE, width=2)
            cd.arc((cx - rr, cy - 38 * s - rr, cx + rr, cy - 38 * s + rr), -40, 40, fill=SKY_BLUE, width=2)
    elif kind == "server":
        bd.rounded_rectangle((cx - 32 * s, cy - 40 * s, cx + 32 * s, cy + 40 * s), radius=int(7 * s), fill=(26, 40, 66), outline=LAVENDER, width=3)
        for k in range(3):
            ry = cy - 26 * s + k * 24 * s
            bd.rounded_rectangle((cx - 24 * s, ry, cx + 24 * s, ry + 16 * s), radius=3, fill=(42, 58, 92), outline=SOFT, width=1)
            on = (int(t * 5 + k) % 2 == 0)
            cd.ellipse((cx - 18 * s, ry + 5 * s, cx - 12 * s, ry + 11 * s), fill=MINT if on else SUN_GOLD)
            cd.line((cx - 4 * s, ry + 8 * s, cx + 16 * s, ry + 8 * s), fill=SKY_BLUE, width=2)
    elif kind == "earth":
        bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(24, 118, 194), outline=SKY_BLUE, width=3)
        # Continents + meridian grid
        bd.pieslice((cx - 34 * s, cy - 22 * s, cx + 4 * s, cy + 16 * s), 30, 220, fill=(52, 184, 118))
        bd.ellipse((cx + 4 * s, cy - 12 * s, cx + 32 * s, cy + 20 * s), fill=(52, 184, 118))
        bd.ellipse((cx - 16 * s, cy - r, cx + 16 * s, cy + r), outline=(185, 232, 255, 130), width=1)
        bd.line((cx - r, cy, cx + r, cy), fill=(185, 232, 255, 130), width=1)
    elif kind == "cloud":
        bd.ellipse((cx - 42 * s, cy - 6 * s, cx - 4 * s, cy + 28 * s), fill=(214, 228, 246))
        bd.ellipse((cx - 22 * s, cy - 26 * s, cx + 22 * s, cy + 20 * s), fill=(230, 240, 252))
        bd.ellipse((cx + 2 * s, cy - 12 * s, cx + 42 * s, cy + 28 * s), fill=(214, 228, 246))
        bd.rectangle((cx - 24 * s, cy + 8 * s, cx + 24 * s, cy + 28 * s), fill=(214, 228, 246))
    elif kind == "sun":
        gd.ellipse((cx - 42 * s, cy - 42 * s, cx + 42 * s, cy + 42 * s), fill=SUN_GOLD[:3] + (140,))
        for k in range(10):
            a = k * (math.pi / 5.0) + t * 0.5
            cd.line((cx + math.cos(a) * 32 * s, cy + math.sin(a) * 32 * s, cx + math.cos(a) * 46 * s, cy + math.sin(a) * 46 * s), fill=SUN_GOLD, width=max(2, int(3 * s)))
        cd.ellipse((cx - 26 * s, cy - 26 * s, cx + 26 * s, cy + 26 * s), fill=SUN_GOLD, outline=WHITE, width=2)
    elif kind == "moon":
        bd.ellipse((cx - 30 * s, cy - 30 * s, cx + 30 * s, cy + 30 * s), fill=(236, 228, 178))
        bd.ellipse((cx - 10 * s, cy - 34 * s, cx + 40 * s, cy + 22 * s), fill=(12, 22, 42))
    elif kind == "water":
        bd.rounded_rectangle((cx - 42 * s, cy - 24 * s, cx + 42 * s, cy + 34 * s), radius=int(8 * s), fill=(18, 114, 176), outline=SKY_BLUE, width=3)
        pts = [(cx - 38 * s + i * 7.6 * s, cy - 10 * s + math.sin(i * 0.9 + t * 3.5) * 4 * s) for i in range(11)]
        cd.line(pts, fill=(165, 242, 255), width=3)
    elif kind == "drop":
        bd.polygon([(cx, cy - 38 * s), (cx - 26 * s, cy + 6 * s), (cx + 26 * s, cy + 6 * s)], fill=SKY_BLUE)
        bd.ellipse((cx - 26 * s, cy - 12 * s, cx + 26 * s, cy + 34 * s), fill=SKY_BLUE, outline=WHITE, width=2)
        cd.ellipse((cx - 10 * s, cy + 4 * s, cx - 2 * s, cy + 16 * s), fill=(220, 248, 255))
    elif kind == "fire":
        gd.ellipse((cx - 32 * s, cy - 28 * s, cx + 32 * s, cy + 34 * s), fill=WARM_ORANGE[:3] + (140,))
        bd.polygon([(cx, cy - 42 * s), (cx - 28 * s, cy + 14 * s), (cx + 28 * s, cy + 14 * s)], fill=CORAL)
        bd.ellipse((cx - 26 * s, cy - 8 * s, cx + 26 * s, cy + 36 * s), fill=WARM_ORANGE)
        cd.polygon([(cx, cy - 16 * s), (cx - 14 * s, cy + 18 * s), (cx + 14 * s, cy + 18 * s)], fill=SUN_GOLD)
    elif kind == "ice":
        for k in range(3):
            a = k * math.pi / 3.0
            dx, dy = math.cos(a) * 34 * s, math.sin(a) * 34 * s
            cd.line((cx - dx, cy - dy, cx + dx, cy + dy), fill=(180, 238, 255), width=max(2, int(4 * s)))
        cd.ellipse((cx - 10 * s, cy - 10 * s, cx + 10 * s, cy + 10 * s), fill=WHITE, outline=SKY_BLUE, width=2)
    elif kind == "leaf":
        bd.polygon([(cx - 34 * s, cy + 24 * s), (cx - 18 * s, cy - 22 * s), (cx + 34 * s, cy - 30 * s), (cx + 22 * s, cy + 18 * s)], fill=(46, 186, 114), outline=MINT, width=3)
        cd.line((cx - 32 * s, cy + 22 * s, cx + 28 * s, cy - 24 * s), fill=(208, 252, 224), width=3)
    elif kind == "tree":
        bd.rectangle((cx - 8 * s, cy + 4 * s, cx + 8 * s, cy + 38 * s), fill=(138, 92, 54))
        bd.ellipse((cx - 34 * s, cy - 34 * s, cx + 34 * s, cy + 16 * s), fill=(44, 174, 108), outline=MINT, width=2)
    elif kind == "person":
        _draw_face(bd, cx, cy - 6 * s, scale=1.05 * s, flip_x=False, alpha=255)
    elif kind == "eye":
        bd.ellipse((cx - 38 * s, cy - 22 * s, cx + 38 * s, cy + 22 * s), fill=WHITE, outline=SKY_BLUE, width=3)
        bd.ellipse((cx - 16 * s, cy - 16 * s, cx + 16 * s, cy + 16 * s), fill=(36, 114, 178))
        cd.ellipse((cx - 7 * s, cy - 7 * s, cx + 7 * s, cy + 7 * s), fill=(10, 18, 32))
    elif kind == "ear":
        bd.ellipse((cx - 22 * s, cy - 34 * s, cx + 24 * s, cy + 30 * s), fill=(252, 206, 162), outline=(218, 152, 108), width=3)
        bd.arc((cx - 10 * s, cy - 20 * s, cx + 14 * s, cy + 16 * s), 200, 100, fill=(162, 92, 56), width=3)
    elif kind == "speaker":
        bd.polygon([(cx - 30 * s, cy - 12 * s), (cx - 10 * s, cy - 12 * s), (cx + 12 * s, cy - 32 * s), (cx + 12 * s, cy + 32 * s), (cx - 10 * s, cy + 12 * s), (cx - 30 * s, cy + 12 * s)], fill=(64, 88, 128), outline=WHITE, width=2)
        for k in range(3):
            rr = (20 + k * 10 + (t * 14) % 8) * s
            cd.arc((cx + 8 * s - rr, cy - rr, cx + 8 * s + rr, cy + rr), -50, 50, fill=SUN_GOLD, width=2)
    elif kind == "wall":
        bd.rectangle((cx - 22 * s, cy - 42 * s, cx + 22 * s, cy + 42 * s), fill=(156, 74, 58), outline=(228, 166, 146), width=2)
        for row in range(-36, 42, 18):
            bd.line((cx - 22 * s, cy + row * s, cx + 22 * s, cy + row * s), fill=(92, 42, 34), width=2)
    elif kind == "house":
        bd.polygon([(cx, cy - 40 * s), (cx - 40 * s, cy - 6 * s), (cx + 40 * s, cy - 6 * s)], fill=CORAL, outline=WHITE, width=2)
        bd.rectangle((cx - 30 * s, cy - 6 * s, cx + 30 * s, cy + 36 * s), fill=(224, 212, 192), outline=WHITE, width=2)
        bd.rectangle((cx - 8 * s, cy + 8 * s, cx + 8 * s, cy + 36 * s), fill=(96, 62, 40))
    elif kind == "battery":
        bd.rounded_rectangle((cx - 38 * s, cy - 22 * s, cx + 30 * s, cy + 22 * s), radius=int(6 * s), fill=(26, 40, 62), outline=WHITE, width=3)
        bd.rectangle((cx + 30 * s, cy - 9 * s, cx + 39 * s, cy + 9 * s), fill=WHITE)
        for k in range(3):
            bd.rectangle((cx - 30 * s + k * 19 * s, cy - 14 * s, cx - 15 * s + k * 19 * s, cy + 14 * s), fill=MINT if k < 2 else SUN_GOLD)
    elif kind == "bulb":
        gd.ellipse((cx - 34 * s, cy - 40 * s, cx + 34 * s, cy + 26 * s), fill=SUN_GOLD[:3] + (155,))
        cd.ellipse((cx - 24 * s, cy - 32 * s, cx + 24 * s, cy + 16 * s), fill=SUN_GOLD, outline=WHITE, width=2)
        bd.rectangle((cx - 12 * s, cy + 14 * s, cx + 12 * s, cy + 32 * s), fill=(160, 174, 192), outline=WHITE, width=2)
    elif kind == "atom":
        for ang in (0, 60, 120):
            rad = math.radians(ang)
            pts = [(cx + (math.cos(u) * 38 * math.cos(rad) - math.sin(u) * 14 * math.sin(rad)) * s,
                    cy + (math.cos(u) * 38 * math.sin(rad) + math.sin(u) * 14 * math.cos(rad)) * s) for u in [i * 0.35 for i in range(19)]]
            cd.line(pts, fill=SKY_BLUE, width=2)
        gd.ellipse((cx - 12 * s, cy - 12 * s, cx + 12 * s, cy + 12 * s), fill=CORAL[:3] + (190,))
        cd.ellipse((cx - 8 * s, cy - 8 * s, cx + 8 * s, cy + 8 * s), fill=SUN_GOLD)
    elif kind == "car":
        bd.rounded_rectangle((cx - 38 * s, cy - 6 * s, cx + 38 * s, cy + 20 * s), radius=int(8 * s), fill=CORAL, outline=WHITE, width=2)
        bd.polygon([(cx - 22 * s, cy - 6 * s), (cx - 12 * s, cy - 26 * s), (cx + 16 * s, cy - 26 * s), (cx + 26 * s, cy - 6 * s)], fill=SKY_BLUE, outline=WHITE, width=2)
        bd.ellipse((cx - 28 * s, cy + 10 * s, cx - 8 * s, cy + 30 * s), fill=(26, 30, 38), outline=SOFT, width=3)
        bd.ellipse((cx + 8 * s, cy + 10 * s, cx + 28 * s, cy + 30 * s), fill=(26, 30, 38), outline=SOFT, width=3)
    elif kind == "magnet":
        bd.arc((cx - 28 * s, cy - 30 * s, cx + 28 * s, cy + 30 * s), 0, 180, fill=CORAL, width=max(6, int(14 * s)))
        bd.rectangle((cx - 28 * s, cy - 28 * s, cx - 14 * s, cy + 4 * s), fill=CORAL)
        bd.rectangle((cx + 14 * s, cy - 28 * s, cx + 28 * s, cy + 4 * s), fill=SKY_BLUE)
        bd.text((cx - 21 * s, cy - 12 * s), "N", font=F_TINY, fill=WHITE, anchor="mm")
        bd.text((cx + 21 * s, cy - 12 * s), "S", font=F_TINY, fill=WHITE, anchor="mm")
    elif kind == "satellite":
        bd.rectangle((cx - 12 * s, cy - 12 * s, cx + 12 * s, cy + 12 * s), fill=SUN_GOLD, outline=WHITE, width=2)
        bd.rectangle((cx - 42 * s, cy - 8 * s, cx - 16 * s, cy + 8 * s), fill=(28, 92, 168), outline=SKY_BLUE, width=2)
        bd.rectangle((cx + 16 * s, cy - 8 * s, cx + 42 * s, cy + 8 * s), fill=(28, 92, 168), outline=SKY_BLUE, width=2)
    elif kind == "diamond":
        poly = [(cx - 20 * s, cy - 22 * s), (cx + 20 * s, cy - 22 * s), (cx + 34 * s, cy - 6 * s), (cx, cy + 34 * s), (cx - 34 * s, cy - 6 * s)]
        bd.polygon(poly, fill=(135, 224, 255, 190), outline=WHITE, width=3)
        cd.line((cx - 34 * s, cy - 6 * s, cx + 34 * s, cy - 6 * s), fill=WHITE, width=2)
    elif kind == "mirror":
        bd.rectangle((cx - 10 * s, cy - 38 * s, cx + 10 * s, cy + 38 * s), fill=(176, 228, 255), outline=WHITE, width=3)
        for yy in range(-32, 36, 14):
            bd.line((cx + 10 * s, cy + yy * s, cx + 22 * s, cy + (yy + 8) * s), fill=SOFT, width=2)
    elif kind == "heart":
        bd.ellipse((cx - 30 * s, cy - 24 * s, cx + 2 * s, cy + 10 * s), fill=CORAL)
        bd.ellipse((cx - 2 * s, cy - 24 * s, cx + 30 * s, cy + 10 * s), fill=CORAL)
        bd.polygon([(cx - 28 * s, cy - 2 * s), (cx + 28 * s, cy - 2 * s), (cx, cy + 34 * s)], fill=CORAL)
    elif kind == "flask":
        bd.polygon([(cx - 10 * s, cy - 34 * s), (cx + 10 * s, cy - 34 * s), (cx + 10 * s, cy - 8 * s), (cx + 32 * s, cy + 34 * s), (cx - 32 * s, cy + 34 * s), (cx - 10 * s, cy - 8 * s)], fill=(22, 48, 72), outline=WHITE, width=3)
        bd.polygon([(cx - 20 * s, cy + 10 * s), (cx + 20 * s, cy + 10 * s), (cx + 28 * s, cy + 30 * s), (cx - 28 * s, cy + 30 * s)], fill=MINT)
    elif kind == "cable":
        bd.rounded_rectangle((cx - 38 * s, cy - 14 * s, cx + 38 * s, cy + 14 * s), radius=int(12 * s), fill=(22, 92, 144), outline=SKY_BLUE, width=3)
        _photons(gd, cd, (cx - 30 * s, cy), (cx + 30 * s, cy), t, 95, 28, MINT, 1.0)
    elif kind == "lock":
        bd.arc((cx - 18 * s, cy - 38 * s, cx + 18 * s, cy - 2 * s), 180, 360, fill=SUN_GOLD, width=max(4, int(6 * s)))
        bd.rounded_rectangle((cx - 24 * s, cy - 10 * s, cx + 24 * s, cy + 30 * s), radius=int(6 * s), fill=SUN_GOLD, outline=WHITE, width=2)
    elif kind == "shield":
        bd.polygon([(cx, cy - 38 * s), (cx + 30 * s, cy - 22 * s), (cx + 24 * s, cy + 12 * s), (cx, cy + 38 * s), (cx - 24 * s, cy + 12 * s), (cx - 30 * s, cy - 22 * s)], fill=(28, 128, 96), outline=MINT, width=3)
    elif kind == "chip":
        bd.rounded_rectangle((cx - 24 * s, cy - 24 * s, cx + 24 * s, cy + 24 * s), radius=int(6 * s), fill=(32, 48, 72), outline=MINT, width=3)
        for k in (-14, 0, 14):
            bd.line((cx + k * s, cy - 34 * s, cx + k * s, cy - 24 * s), fill=SUN_GOLD, width=3)
            bd.line((cx + k * s, cy + 24 * s, cx + k * s, cy + 34 * s), fill=SUN_GOLD, width=3)
    elif kind == "thermometer":
        bd.rounded_rectangle((cx - 10 * s, cy - 38 * s, cx + 10 * s, cy + 18 * s), radius=int(10 * s), fill=(32, 48, 72), outline=WHITE, width=3)
        bd.ellipse((cx - 18 * s, cy + 6 * s, cx + 18 * s, cy + 40 * s), fill=CORAL, outline=WHITE, width=2)
        bd.rectangle((cx - 5 * s, cy - 16 * s, cx + 5 * s, cy + 16 * s), fill=CORAL)
    elif kind == "clock":
        bd.ellipse((cx - 32 * s, cy - 32 * s, cx + 32 * s, cy + 32 * s), fill=(26, 40, 66), outline=SUN_GOLD, width=3)
        a = t * 1.4
        cd.line((cx, cy, cx + math.sin(a) * 20 * s, cy - math.cos(a) * 20 * s), fill=WHITE, width=3)
        cd.line((cx, cy, cx + 14 * s, cy), fill=SUN_GOLD, width=3)
    elif kind == "fan":
        for k in range(3):
            a = k * (2 * math.pi / 3.0) + t * 5.0
            bx, by = cx + math.cos(a) * 20 * s, cy + math.sin(a) * 20 * s
            bd.ellipse((bx - 12 * s, by - 12 * s, bx + 12 * s, by + 12 * s), fill=SKY_BLUE)
        cd.ellipse((cx - 8 * s, cy - 8 * s, cx + 8 * s, cy + 8 * s), fill=WHITE)
    elif kind == "coin":
        bd.ellipse((cx - 28 * s, cy - 28 * s, cx + 28 * s, cy + 28 * s), fill=SUN_GOLD, outline=WHITE, width=3)
        bd.text((cx, cy), "$", font=F_MED, fill=(78, 52, 8), anchor="mm")
    elif kind == "rocket":
        bd.polygon([(cx, cy - 42 * s), (cx - 18 * s, cy + 14 * s), (cx + 18 * s, cy + 14 * s)], fill=WHITE, outline=SKY_BLUE, width=2)
        bd.polygon([(cx - 10 * s, cy + 14 * s), (cx + 10 * s, cy + 14 * s), (cx, cy + 38 * s + 5 * math.sin(t * 14))], fill=WARM_ORANGE)
    elif kind == "mountain":
        bd.polygon([(cx - 44 * s, cy + 30 * s), (cx - 8 * s, cy - 32 * s), (cx + 32 * s, cy + 30 * s)], fill=(68, 92, 124), outline=WHITE, width=2)
        bd.polygon([(cx - 8 * s, cy - 32 * s), (cx - 20 * s, cy - 10 * s), (cx + 4 * s, cy - 10 * s)], fill=WHITE)
    elif kind == "bird":
        if "flock" in lbl_l:
            is_later = "later" in lbl_l or "more" in lbl_l or "long" in lbl_l
            _draw_single_bird(bd, cd, cx - 22 * s, cy - 14 * s, s * 0.56, long_beak=is_later, body_col=MINT if is_later else SKY_BLUE)
            _draw_single_bird(bd, cd, cx + 16 * s, cy - 4 * s, s * 0.58, long_beak=True if is_later else False, body_col=MINT if is_later else SKY_BLUE)
            _draw_single_bird(bd, cd, cx - 6 * s, cy + 20 * s, s * 0.54, long_beak=True, body_col=SUN_GOLD if not is_later else MINT)
        else:
            long_b = "long" in lbl_l
            bcol = MINT if long_b else (WARM_ORANGE if "short" in lbl_l else SKY_BLUE)
            # Subtle wing flap bounce
            _draw_single_bird(bd, cd, cx - (8 if long_b else 2) * s, cy + 2 * s * math.sin(t * 4.2), s * 1.02, long_beak=long_b, body_col=bcol)
    elif kind == "flower":
        # Deep trumpet flower holding glowing golden nectar inside!
        bd.line((cx, cy + 8 * s, cx, cy + 40 * s), fill=(48, 178, 102), width=max(3, int(5 * s)))
        bd.ellipse((cx - 20 * s, cy + 16 * s, cx, cy + 28 * s), fill=(52, 192, 114))
        # Deep cup / tube facing slightly right toward birds
        bd.polygon([(cx - 28 * s, cy - 6 * s), (cx + 12 * s, cy - 28 * s), (cx + 22 * s, cy + 12 * s), (cx - 18 * s, cy + 12 * s)], fill=(236, 98, 152), outline=WHITE, width=2)
        bd.ellipse((cx + 4 * s, cy - 30 * s, cx + 30 * s, cy + 14 * s), fill=(192, 52, 112), outline=WHITE, width=2)
        # Glowing nectar drop deep inside flower cup!
        gd.ellipse((cx - 14 * s, cy - 6 * s, cx + 6 * s, cy + 12 * s), fill=SUN_GOLD[:3] + (195,))
        cd.ellipse((cx - 8 * s, cy - 2 * s, cx + 2 * s, cy + 8 * s), fill=SUN_GOLD)
    elif kind == "egg":
        # Warm woven nest + cute baby chick peeking out of cracked egg!
        bd.pieslice((cx - 34 * s, cy + 4 * s, cx + 34 * s, cy + 38 * s), 0, 180, fill=(142, 92, 52), outline=SUN_GOLD, width=2)
        # Chick head peeking up
        bd.ellipse((cx - 16 * s, cy - 26 * s, cx + 16 * s, cy + 6 * s), fill=SUN_GOLD, outline=WHITE, width=2)
        cd.ellipse((cx - 7 * s, cy - 15 * s, cx - 2 * s, cy - 10 * s), fill=(16, 22, 34))
        cd.ellipse((cx + 3 * s, cy - 15 * s, cx + 8 * s, cy - 10 * s), fill=(16, 22, 34))
        cd.polygon([(cx - 4 * s, cy - 8 * s), (cx + 4 * s, cy - 8 * s), (cx, cy - 1 * s)], fill=WARM_ORANGE)
        # Cracked egg shell front
        bd.polygon([(cx - 22 * s, cy + 4 * s), (cx - 12 * s, cy - 4 * s), (cx - 4 * s, cy + 5 * s), (cx + 4 * s, cy - 4 * s), (cx + 12 * s, cy + 5 * s), (cx + 22 * s, cy - 3 * s), (cx + 20 * s, cy + 20 * s), (cx - 20 * s, cy + 20 * s)], fill=(246, 242, 232), outline=SOFT, width=2)
    elif kind == "seed":
        bd.ellipse((cx - 16 * s, cy - 8 * s, cx + 16 * s, cy + 28 * s), fill=(168, 118, 62), outline=SUN_GOLD, width=2)
        bd.line((cx, cy - 6 * s, cx, cy - 28 * s), fill=MINT, width=max(2, int(4 * s)))
        bd.ellipse((cx - 20 * s, cy - 32 * s, cx, cy - 16 * s), fill=MINT)
        bd.ellipse((cx, cy - 32 * s, cx + 20 * s, cy - 16 * s), fill=(52, 211, 153))
    elif kind == "bee":
        bd.ellipse((cx - 20 * s, cy - 26 * s, cx + 2 * s, cy - 4 * s), fill=(210, 238, 255, 190))
        bd.ellipse((cx - 2 * s, cy - 26 * s, cx + 20 * s, cy - 4 * s), fill=(210, 238, 255, 190))
        bd.ellipse((cx - 26 * s, cy - 8 * s, cx + 26 * s, cy + 20 * s), fill=SUN_GOLD, outline=WHITE, width=2)
        for ox in (-10, 2, 14):
            bd.line((cx + ox * s, cy - 6 * s, cx + ox * s, cy + 18 * s), fill=(20, 20, 26), width=max(2, int(5 * s)))
    elif kind == "fish":
        bd.polygon([(cx + 18 * s, cy), (cx + 42 * s, cy - 18 * s), (cx + 42 * s, cy + 18 * s)], fill=SKY_BLUE)
        bd.ellipse((cx - 32 * s, cy - 18 * s, cx + 24 * s, cy + 18 * s), fill=SKY_BLUE, outline=WHITE, width=2)
        cd.ellipse((cx - 18 * s, cy - 6 * s, cx - 12 * s, cy), fill=(12, 18, 30))
    elif kind == "dna":
        for k in range(18):
            y1 = cy - 36 * s + k * 4.2 * s
            x_a = cx + math.sin(k * 0.55 + t * 2.0) * 18 * s
            x_b = cx - math.sin(k * 0.55 + t * 2.0) * 18 * s
            if k % 3 == 0:
                bd.line((x_a, y1, x_b, y1), fill=SUN_GOLD, width=2)
            cd.ellipse((x_a - 3 * s, y1 - 3 * s, x_a + 3 * s, y1 + 3 * s), fill=SKY_BLUE)
            cd.ellipse((x_b - 3 * s, y1 - 3 * s, x_b + 3 * s, y1 + 3 * s), fill=MINT)
    elif kind == "cell":
        bd.ellipse((cx - 34 * s, cy - 28 * s, cx + 34 * s, cy + 28 * s), fill=(32, 128, 108, 195), outline=MINT, width=3)
        bd.ellipse((cx - 12 * s, cy - 10 * s, cx + 12 * s, cy + 10 * s), fill=LAVENDER, outline=WHITE, width=2)
    elif kind == "boat":
        bd.polygon([(cx - 38 * s, cy + 8 * s), (cx + 38 * s, cy + 8 * s), (cx + 26 * s, cy + 30 * s), (cx - 26 * s, cy + 30 * s)], fill=WARM_ORANGE, outline=WHITE, width=2)
        bd.polygon([(cx, cy - 34 * s), (cx, cy + 6 * s), (cx + 26 * s, cy + 6 * s)], fill=WHITE)
    elif kind == "plane":
        bd.polygon([(cx - 38 * s, cy), (cx + 38 * s, cy - 6 * s), (cx + 18 * s, cy + 10 * s), (cx - 38 * s, cy + 10 * s)], fill=WHITE, outline=SKY_BLUE, width=2)
        bd.polygon([(cx - 12 * s, cy - 2 * s), (cx - 2 * s, cy - 28 * s), (cx + 14 * s, cy - 2 * s)], fill=SKY_BLUE)
    elif kind == "gear":
        for k in range(8):
            a = k * math.pi / 4.0 + t * 0.8
            gx, gy = cx + math.cos(a) * 28 * s, cy + math.sin(a) * 28 * s
            bd.ellipse((gx - 7 * s, gy - 7 * s, gx + 7 * s, gy + 7 * s), fill=SOFT)
        bd.ellipse((cx - 24 * s, cy - 24 * s, cx + 24 * s, cy + 24 * s), fill=(86, 108, 140), outline=WHITE, width=2)
        bd.ellipse((cx - 9 * s, cy - 9 * s, cx + 9 * s, cy + 9 * s), fill=(14, 24, 44))
    elif kind == "animal":
        bd.ellipse((cx - 26 * s, cy - 16 * s, cx + 26 * s, cy + 26 * s), fill=(186, 134, 86), outline=WHITE, width=2)
        bd.ellipse((cx - 28 * s, cy - 26 * s, cx - 12 * s, cy - 10 * s), fill=(154, 102, 58))
        bd.ellipse((cx + 12 * s, cy - 26 * s, cx + 28 * s, cy - 10 * s), fill=(154, 102, 58))
        cd.ellipse((cx - 10 * s, cy - 4 * s, cx - 4 * s, cy + 2 * s), fill=(18, 22, 30))
        cd.ellipse((cx + 4 * s, cy - 4 * s, cx + 10 * s, cy + 2 * s), fill=(18, 22, 30))
        cd.ellipse((cx - 5 * s, cy + 6 * s, cx + 5 * s, cy + 12 * s), fill=(26, 20, 20))
    else:  # glowing orb / ball
        gd.ellipse((cx - 32 * s, cy - 32 * s, cx + 32 * s, cy + 32 * s), fill=col[:3] + (165,))
        cd.ellipse((cx - 22 * s, cy - 22 * s, cx + 22 * s, cy + 22 * s), fill=col, outline=WHITE, width=3)


def _draw_link(bd, gd, cd, p0: tuple, p1: tuple, style: str, label: str, direction: str, col: tuple, t: float, label_lift: float = 0.0, skip_barrier: bool = False, arc_over: bool = False):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 24:
        return
    ux, uy = dx / L, dy / L
    pad = min(56.0, L * 0.25)
    a = (p0[0] + ux * pad, p0[1] + uy * pad)
    b = (p1[0] - ux * pad, p1[1] - uy * pad)
    mx, my = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5

    if arc_over:
        # Smooth overhead curved arc so links between 0->2 never slice through the middle actor!
        sa = (p0[0] + ux * 22, p0[1] - 58)
        sb = (p1[0] - ux * 22, p1[1] - 58)
        peak_y = min(sa[1], sb[1]) - 64
        pts = [
            ((1 - f) ** 2 * sa[0] + 2 * (1 - f) * f * mx + f ** 2 * sb[0],
             (1 - f) ** 2 * sa[1] + 2 * (1 - f) * f * peak_y + f ** 2 * sb[1])
            for f in [k / 30.0 for k in range(31)]
        ]
        arc_col = CORAL if style == "block" else col
        if style == "block":
            for k in range(0, 29, 2):
                cd.line([pts[k], pts[k + 1]], fill=arc_col[:3] + (195,), width=3)
        else:
            gd.line(pts, fill=arc_col[:3] + (145,), width=7)
            cd.line(pts, fill=arc_col, width=3)
        _arrowhead(cd, pts[-1], pts[-1][0] - pts[-3][0], pts[-1][1] - pts[-3][1], arc_col, size=11)
        if label:
            lbl_txt = label.strip()[:22]
            tw = cd.textbbox((0, 0), lbl_txt, font=F_TINY)[2]
            hw = max(44, tw / 2 + 13)
            ly = (sa[1] + 2 * peak_y + sb[1]) * 0.25 - 18
            _pill(cd, (mx - hw, ly - 13, mx + hw, ly + 13), fill=(10, 18, 34, 244), outline=arc_col, width=2, r=8)
            cd.text((mx, ly), lbl_txt, font=F_TINY, fill=WHITE, anchor="mm")
        return

    if style == "wave":
        nx, ny = -uy, ux
        pts = []
        steps = 36
        for i in range(steps + 1):
            f = i / steps
            amp = math.sin(f * math.pi) * 14.0 * math.sin(f * 18.0 - t * 8.0)
            pts.append((lerp(a[0], b[0], f) + nx * amp, lerp(a[1], b[1], f) + ny * amp))
        gd.line(pts, fill=col[:3] + (150,), width=7)
        cd.line(pts, fill=col, width=3)
    elif style == "block":
        mid = (lerp(a[0], b[0], 0.52), lerp(a[1], b[1], 0.52))
        _glow_line(gd, cd, a, mid, SUN_GOLD, w=4)
        _photons(gd, cd, a, mid, t, 120, 46, SUN_GOLD, 1.0)
        if not skip_barrier:
            bd.rectangle((mid[0] - 8, mid[1] - 34, mid[0] + 8, mid[1] + 34), fill=CORAL, outline=WHITE, width=2)
        cd.line([mid, b], fill=CORAL[:3] + (135,), width=2)
    elif style == "bounce":
        _glow_line(gd, cd, a, b, SUN_GOLD, w=4)
        _photons(gd, cd, a, b, t, 155, 52, SUN_GOLD, 1.0)
        _photons(gd, cd, b, a, t + 0.3, 155, 52, WARM_ORANGE, 1.0)
    else:
        _glow_line(gd, cd, a, b, col, w=5 if style == "cable" else 4)
        if direction in ("fwd", "both"):
            _photons(gd, cd, a, b, t, 130 if style == "cable" else 105, 54, col, 1.0)
            _arrowhead(cd, b, dx, dy, col, size=12)
        if direction in ("back", "both"):
            _photons(gd, cd, b, a, t + 0.5, 130 if style == "cable" else 105, 54, SUN_GOLD, 1.0)
            _arrowhead(cd, a, -dx, -dy, SUN_GOLD, size=12)

    if label:
        lbl_txt = label.strip()[:22]
        tw = cd.textbbox((0, 0), lbl_txt, font=F_TINY)[2]
        hw = max(44, tw / 2 + 13)
        ly = my - 26 - label_lift
        _pill(cd, (mx - hw, ly - 13, mx + hw, ly + 13), fill=(10, 18, 34, 242), outline=col, width=2, r=8)
        cd.text((mx, ly), lbl_txt, font=F_TINY, fill=WHITE, anchor="mm")


def _auto_vis_from_text(spec: dict, sc: dict, s_idx: int) -> dict[str, Any]:
    """Fallback visual scene builder when an older spec lacks explicit `vis` JSON."""
    txt = f"{sc.get('heading','')} {sc.get('narration','')} {spec.get('title','')}".lower()
    actors = []
    seen = set()
    keywords = [
        ("phone", "Phone"), ("video", "Video"), ("router", "Wi-Fi Router"), ("wifi", "Wi-Fi Router"),
        ("wall", "Brick Wall"), ("server", "Server"), ("service", "Web Service"), ("network", "Networks"),
        ("internet", "Internet"), ("sun", "Sun"), ("cloud", "Cloud"), ("rain", "Rain"), ("water", "Water"),
        ("leaf", "Leaf"), ("plant", "Plant"), ("tree", "Tree"), ("fire", "Heat"), ("ice", "Cold"),
        ("battery", "Battery"), ("bulb", "Bulb"), ("car", "Car"), ("ball", "Ball"), ("magnet", "Magnet"),
        ("eye", "Eye"), ("ear", "Ear"), ("speaker", "Speaker"), ("heart", "Heart"), ("diamond", "Diamond"),
        ("mirror", "Mirror"), ("person", "You"), ("home", "Home"), ("house", "Home"), ("earth", "Earth"),
        ("satellite", "Satellite"), ("tower", "Cell Tower"), ("laptop", "Laptop"), ("atom", "Atom"),
    ]
    for kw, lbl in keywords:
        icon = _norm_icon(kw)
        if kw in txt and icon not in seen:
            actors.append({"icon": icon, "label": lbl})
            seen.add(icon)
        if len(actors) >= 3:
            break
    if len(actors) == 0:
        actors = [{"icon": "person", "label": "You"}, {"icon": "earth", "label": "Concept"}, {"icon": "bulb", "label": "Result"}]
    elif len(actors) == 1:
        actors.append({"icon": "bulb", "label": "Result"})
    xs = [0.50] if len(actors) == 1 else ([0.26, 0.74] if len(actors) == 2 else [0.18, 0.50, 0.82])
    for i, a in enumerate(actors):
        a["x"], a["y"] = xs[i], 0.50
    links = []
    for i in range(len(actors) - 1):
        sty = "wave" if actors[i]["icon"] in ("phone", "router", "tower", "speaker") else "cable"
        if "wall" in txt or "distance" in txt or "weaken" in txt:
            sty = "block" if i == len(actors) - 2 else "wave"
        links.append({"from": i, "to": i + 1, "style": sty, "label": sc.get("formula", "")[:12] if i == 0 else "", "dir": "both"})
    return {
        "actors": actors,
        "links": links,
        "focus": min(len(actors) - 1, s_idx % len(actors)),
        "callout": sc.get("formula") or sc.get("heading", ""),
    }


def _draw_top_bar(d: ImageDraw.ImageDraw, spec: dict, sc: dict, s_idx: int, now: float, total_dur: float, u: float):
    n_sc = max(1, len(spec.get("scenes", [])))
    part_idx = 0 if s_idx < n_sc / 3.0 else (1 if s_idx < 2 * n_sc / 3.0 else 2)
    colors = [SUN_GOLD, MINT, LAVENDER]
    col = colors[part_idx]
    d.text((48, 28), f"{spec.get('topic', 'VISUAL EXPLAINER').upper()}", font=F_TINY, fill=SKY_BLUE, anchor="lm")
    title = sc.get("heading") or spec.get("title", "")
    d.text((48, 60), title[:48], font=F_BIG if len(title) <= 34 else F_MED, fill=WHITE, anchor="lm")
    d.text((1232, 46), f"{int(now):02d}s / {int(round(total_dur)):02d}s", font=F_LABEL, fill=SOFT, anchor="rm")

    # Clean continuous progress bar (no part dividers)
    _pill(d, (46, 691, 1234, 704), fill=(24, 38, 62), width=0, r=6)
    pw = int(1188 * u)
    if pw > 10:
        _pill(d, (46, 691, 46 + pw, 704), fill=col, width=0, r=6)


def _render_stage(base, bd, gd, cd, vis: dict, stage_box: tuple, part_col: tuple, lp: float, t: float, is_pause: bool):
    x0, y0, x1, y1 = stage_box
    sw, sh = x1 - x0, y1 - y0
    _pill(bd, stage_box, fill=DARK_CARD, outline=part_col[:3] + (165,), width=2, r=20)
    # Subtle studio horizon / floor grid for depth
    floor_y = y1 - 88
    bd.line((x0 + 36, floor_y, x1 - 36, floor_y), fill=(48, 72, 108, 110), width=2)

    actors = vis.get("actors") or []
    coords = []
    for i, a in enumerate(actors[:4]):
        ax = x0 + clamp(float(a.get("x", (i + 1) / (len(actors) + 1))), 0.14, 0.86) * sw
        ay = y0 + clamp(float(a.get("y", 0.52)), 0.28, 0.68) * sh
        coords.append((ax, ay))
    if any(_norm_icon(o.get("icon", "")) == "egg" for o in actors) and len(coords) >= 2 and _norm_icon(actors[0].get("icon", "")) == "bird":
        coords[0] = (lerp(coords[0][0], (coords[0][0] + coords[1][0]) * 0.5 - 66, math.sin(clamp(lp / 0.85) * math.pi) * 0.45), coords[0][1])

    # Progressive video storytelling motion: actors & links enter in sequence synced to local_p!
    has_wall = any(_norm_icon(a.get("icon", "")) == "wall" for a in actors[:4])
    for idx_lk, lk in enumerate(vis.get("links") or []):
        fi, ti = int(lk.get("from", 0)), int(lk.get("to", 1))
        if 0 <= fi < len(coords) and 0 <= ti < len(coords):
            lk_reveal = ease_out(clamp((lp - (0.10 + idx_lk * 0.22)) / 0.24))
            if lk_reveal <= 0.04:
                continue
            p0, p1 = coords[fi], coords[ti]
            cur_p1 = (lerp(p0[0], p1[0], lk_reveal), lerp(p0[1], p1[1], lk_reveal)) if abs(fi - ti) == 1 else p1
            lcol = MINT if lk.get("style") == "cable" else (SUN_GOLD if lk.get("style") == "bounce" else SKY_BLUE)
            spans_middle = abs(fi - ti) > 1
            lift = 42.0 if spans_middle else 0.0
            skip_b = has_wall and (spans_middle or _norm_icon(actors[fi].get("icon", "")) == "wall" or _norm_icon(actors[ti].get("icon", "")) == "wall")
            _draw_link(bd, gd, cd, p0, cur_p1, str(lk.get("style", "cable")), str(lk.get("label", "")) if lk_reveal > 0.5 else "", str(lk.get("dir", "fwd")), lcol, t, label_lift=lift, skip_barrier=skip_b, arc_over=(spans_middle and not has_wall))

    # Draw BIG colorful real-life icons with smooth slide-in entrance & gentle live bob!
    focus = vis.get("focus")
    for i, a in enumerate(actors[:4]):
        ent = ease_out(clamp((lp - i * 0.14) / 0.22))
        if ent <= 0.02:
            continue
        ax, ay = coords[i]
        ay = ay + (1.0 - ent) * 26.0
        is_f = (focus == i) and ent > 0.6
        bob = 3.5 * math.sin(t * 2.8 + i * 1.4)
        sc_icon = (1.42 if is_f else 1.24) * (0.8 + 0.2 * ent)
        if is_f:
            rr = 74 + 8 * math.sin(t * 5.0)
            gd.ellipse((ax - rr, ay + bob - rr, ax + rr, ay + bob + rr), fill=part_col[:3] + (68,))
            cd.ellipse((ax - 68, ay + bob - 68, ax + 68, ay + bob + 68), outline=part_col[:3] + (195,), width=3)
        draw_icon(bd, gd, cd, a.get("icon", "ball"), ax, ay + bob, sc_icon, t, part_col, label=str(a.get("label", "")))
        lbl = str(a.get("label", "")).strip()[:18]
        if lbl:
            _pill(bd, (ax - 76, ay + 74, ax + 76, ay + 104), fill=_tint(part_col, 0.25) if is_f else (22, 36, 62, 245), outline=part_col if is_f else BORDER_DIM, width=2, r=10)
            bd.text((ax, ay + 89), lbl, font=F_SMALL_B, fill=WHITE, anchor="mm")

    return coords


def render_visual_scene_frame(spec: dict, sc: dict, s_idx: int, local_p: float, now: float, total_dur: float) -> Image.Image:
    base = BG_BASE.copy()
    bd = ImageDraw.Draw(base, "RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(core, "RGBA")

    scenes = spec.get("scenes") or []
    n_sc = max(1, len(scenes))
    u = clamp(now / max(0.001, total_dur))
    part_idx = 0 if s_idx < n_sc / 3.0 else (1 if s_idx < 2 * n_sc / 3.0 else 2)
    colors = [SUN_GOLD, MINT, LAVENDER]
    pcol = colors[part_idx]
    _draw_top_bar(bd, spec, sc, s_idx, now, total_dur, u)

    vis = sc.get("vis") if isinstance(sc.get("vis"), dict) and sc["vis"].get("actors") else _auto_vis_from_text(spec, sc, s_idx)

    # Smart Live-Action Movie Scene detector: beak reaching vs missing nectar!
    v_actors = vis.get("actors") or []
    actor_icons = [_norm_icon(a.get("icon", "")) for a in v_actors]
    actor_labels = " ".join(str(a.get("label", "")).lower() for a in v_actors)
    if "flower" in actor_icons and "bird" in actor_icons and "long" in actor_labels and "short" in actor_labels:
        img = _render_beak_reach_movie(base, bd, gd, cd, local_p, now)
        hud_f = ImageDraw.Draw(img, "RGBA")
        _pill(hud_f, (46, 530, 1234, 574), fill=(18, 30, 52, 238), outline=SUN_GOLD[:3] + (165,), width=2, r=12)
        hud_f.text((640, 552), "Watch: Longer beak touches nectar inside the deep flower  •  Shorter beak stops short!", font=F_LABEL, fill=WHITE, anchor="mm")
        _draw_teacher_bar(hud_f, sc.get("narration", ""), local_p, now)
        return img.convert("RGB")

    vd = spec.get("visual_data") or {}
    cmp_a = str(vd.get("compare_left", {}).get("title") or "").strip().lower()
    cmp_b = str(vd.get("compare_right", {}).get("title") or "").strip().lower()
    real_compare = bool(cmp_a and cmp_b and cmp_a not in ("part a", "part 1") and cmp_b not in ("part b", "part 2"))

    if s_idx == n_sc - 2 and n_sc >= 4 and real_compare:
        # Part 3A: TWO MINI LIVE VISUAL SCENES SIDE-BY-SIDE (for genuine A vs B topics!)
        left_actors = (vis.get("actors") or [])[:2]
        right_actors = (vis.get("actors") or [])[-2:] if len(vis.get("actors") or []) >= 2 else left_actors
        left_vis = {"actors": [{**a, "x": 0.28 + 0.44 * i, "y": 0.48} for i, a in enumerate(left_actors)], "links": [{"from": 0, "to": 1, "style": "cable", "label": "Path A", "dir": "both"}], "focus": 0}
        right_vis = {"actors": [{**a, "x": 0.28 + 0.44 * i, "y": 0.48} for i, a in enumerate(right_actors)], "links": [{"from": 0, "to": 1, "style": "wave", "label": "Path B", "dir": "both"}], "focus": 1}
        _render_stage(base, bd, gd, cd, left_vis, (46, 98, 622, 504), SUN_GOLD, local_p, now, False)
        _render_stage(base, bd, gd, cd, right_vis, (658, 98, 1234, 504), MINT, local_p, now, False)
        bd.text((334, 158), (vd.get("compare_left", {}).get("title") or "CASE A")[:26], font=F_MED, fill=SUN_GOLD, anchor="mm")
        bd.text((946, 158), (vd.get("compare_right", {}).get("title") or "CASE B")[:26], font=F_MED, fill=MINT, anchor="mm")
        bd.ellipse((612, 290, 668, 346), fill=(20, 32, 56), outline=LAVENDER, width=3)
        bd.text((640, 318), "VS", font=F_LABEL, fill=LAVENDER, anchor="mm")
        img = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=6)))
        img = Image.alpha_composite(img, core)
        hud_b = ImageDraw.Draw(img, "RGBA")
        _pill(hud_b, (68, 520, 1212, 570), fill=_tint(LAVENDER, 0.22), outline=LAVENDER, width=2, r=12)
        rule = (spec.get("concept") or {}).get("golden_rule") or sc.get("formula") or ""
        hud_b.text((640, 545), _wrap(hud_b, rule, F_LABEL, 1080)[0], font=F_LABEL, fill=WHITE, anchor="mm")
    elif s_idx == n_sc - 1 and n_sc >= 4:
        # Part 3B: VISUAL REAL-LIFE SUMMARY (no quiz — straight clear visual explanation!)
        coords = _render_stage(base, bd, gd, cd, vis, (46, 98, 1234, 516), MINT, local_p, now, False)
        img = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=6)))
        img = Image.alpha_composite(img, core)
        fi = int(vis.get("focus") or 0)
        callout = str(vis.get("callout") or sc.get("formula") or "").strip()
        if callout and 0 <= fi < len(coords):
            fx, fy = coords[fi]
            ov = ImageDraw.Draw(img, "RGBA")
            box_w = min(440, max(240, len(callout) * 10 + 48))
            bx0 = clamp(fx - box_w * 0.5, 68, 1212 - box_w)
            by0 = 152 if fy > 300 else 426
            _pill(ov, (bx0, by0, bx0 + box_w, by0 + 46), fill=(11, 20, 38, 245), outline=MINT, width=2, r=12)
            ov.text((bx0 + box_w * 0.5, by0 + 23), callout[:42], font=F_SMALL_B, fill=WHITE, anchor="mm")
            ay = by0 + 46 if by0 < fy else by0
            target_y = fy - 72 if by0 < fy else fy + 106
            ov.line((fx, ay, fx, target_y), fill=MINT, width=3)
        hud_f = ImageDraw.Draw(img, "RGBA")
        _pill(hud_f, (46, 530, 1234, 574), fill=_tint(MINT, 0.24), outline=MINT, width=2, r=12)
        takeaway = (spec.get("concept") or {}).get("golden_rule") or sc.get("formula") or spec.get("title", "")
        hud_f.text((640, 552), _wrap(hud_f, f"Key Takeaway:  {takeaway}", F_LABEL, 1120)[0], font=F_LABEL, fill=WHITE, anchor="mm")
    else:
        # Parts 1 & 2: FULL-WIDTH LIVING VISUAL SCENE (80% pure animation, ZERO text walls!)
        is_pause = (s_idx in (1, 3))
        coords = _render_stage(base, bd, gd, cd, vis, (46, 98, 1234, 516), pcol, local_p, now, is_pause)
        img = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(radius=6)))
        img = Image.alpha_composite(img, core)

        # Teacher compact 1-line floating callout pointing to the active object!
        fi = int(vis.get("focus") or 0)
        callout = str(vis.get("callout") or sc.get("formula") or "").strip()
        if callout and 0 <= fi < len(coords) and (is_pause or local_p >= 0.25):
            fx, fy = coords[fi]
            ov = ImageDraw.Draw(img, "RGBA")
            box_w = min(440, max(240, len(callout) * 10 + 48))
            bx0 = clamp(fx - box_w * 0.5, 68, 1212 - box_w)
            has_arc = any(abs(int(lk.get("from", 0)) - int(lk.get("to", 1))) > 1 for lk in (vis.get("links") or []))
            by0 = (138 if has_arc else 152) if fy > 300 else 426
            _pill(ov, (bx0, by0, bx0 + box_w, by0 + 46), fill=(11, 20, 38, 245), outline=pcol, width=2, r=12)
            ov.text((bx0 + box_w * 0.5, by0 + 23), callout[:42], font=F_SMALL_B, fill=WHITE, anchor="mm")
            if not (has_arc and fi == 1 and by0 < fy):
                ay = by0 + 46 if by0 < fy else by0
                target_y = fy - 72 if by0 < fy else fy + 106
                ov.line((fx, ay, fx, target_y), fill=pcol, width=3)

        hud_f = ImageDraw.Draw(img, "RGBA")
        _pill(hud_f, (46, 530, 1234, 574), fill=(18, 30, 52, 236), outline=pcol[:3] + (160,), width=2, r=12)
        tag_line = sc.get("formula") or (spec.get("concept") or {}).get("golden_rule") or ""
        hud_f.text((640, 552), _wrap(hud_f, tag_line, F_LABEL, 1120)[0], font=F_LABEL, fill=WHITE, anchor="mm")

    hud = ImageDraw.Draw(img, "RGBA")
    _draw_teacher_bar(hud, sc.get("narration", ""), local_p, now)
    return img.convert("RGB")
