import json
import math
from pathlib import Path
from fractions import Fraction
import numpy as np
import av
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 30
BG = (11, 19, 34)
PANEL = (20, 32, 51)
WHITE = (239, 245, 252)
MUTED = (166, 183, 204)
CYAN = (68, 205, 224)
GOLD = (255, 194, 92)
GREEN = (44, 190, 132)
RED = (241, 119, 114)

root = Path(__file__).resolve().parent
with (root / 'video_spec.json').open('r', encoding='utf-8') as f:
    video_spec = json.load(f)
scenes = video_spec['scenes']
total_duration = float(scenes[-1]['end_sec'])
font_paths = [
    Path('C:/Windows/Fonts/segoeui.ttf'),
    Path('C:/Windows/Fonts/segoeuib.ttf'),
    Path('C:/Windows/Fonts/arial.ttf'),
    Path('C:/Windows/Fonts/arialbd.ttf')
]

def load_font(size, bold=False):
    order = [1, 3, 0, 2] if bold else [0, 2, 1, 3]
    for i in order:
        try:
            if font_paths[i].exists():
                return ImageFont.truetype(str(font_paths[i]), size=size)
        except Exception:
            pass
    return ImageFont.load_default()

F_SMALL = load_font(17)
F_BODY = load_font(20)
F_MED = load_font(24, True)
F_TITLE = load_font(31, True)
F_BIG = load_font(34, True)

def ease(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3.0 - 2.0 * p)

def text_center(draw, xy, text, font, fill, anchor='mm'):
    draw.text(xy, str(text), font=font, fill=fill, anchor=anchor)

def rounded(draw, box, radius=16, fill=PANEL, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)

def wrap_text(draw, text, font, max_width):
    words = str(text).split()
    lines, line = [], ''
    for word in words:
        trial = word if not line else line + ' ' + word
        if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines

def draw_visual(draw, scene, p, now):
    # All visual marks and labels are confined to x=784..1216, y=140..524.
    x0, x1 = 784, 1216
    visual = scene.get('visual_type', '')
    rounded(draw, (764, 120, 1236, 540), 20, PANEL, (44, 62, 84), 2)
    text_center(draw, (1000, 151), 'VISUAL CHECK', F_SMALL, MUTED)

    if visual == 'pendulum_intro' or scene.get('scene_id') == 1:
        pivot = (1000, 207)
        swing = math.sin(now * 2.4) * 0.42
        length = 91
        bob = (int(pivot[0] + math.sin(swing) * length), int(pivot[1] + math.cos(swing) * length))
        draw.arc((907, 204, 1093, 394), 25, 155, fill=(67, 90, 117), width=2)
        draw.line((pivot[0], pivot[1], bob[0], bob[1]), fill=CYAN, width=4)
        draw.ellipse((pivot[0]-7, pivot[1]-7, pivot[0]+7, pivot[1]+7), fill=WHITE)
        draw.ellipse((bob[0]-17, bob[1]-17, bob[0]+17, bob[1]+17), fill=GOLD, outline=WHITE, width=2)
        vals = ['90 s', '91 s', '95 s', '92 s']
        for i, val in enumerate(vals):
            bx = 801 + i * 101
            by = 431
            active = i == min(3, int(p * 4))
            rounded(draw, (bx, by, bx+91, by+54), 12, (39, 117, 137) if active else (30, 46, 67), CYAN if active else (57, 76, 99), 2)
            text_center(draw, (bx+45, by+27), val, F_MED, WHITE)
        text_center(draw, (1000, 382), '100 oscillations each', F_SMALL, MUTED)

    elif visual == 'mean_bars' or scene.get('scene_id') == 2:
        vals = [90, 91, 95, 92]
        labels = ['90', '91', '95', '92']
        for i, (v, lab) in enumerate(zip(vals, labels)):
            y = 205 + i * 49
            draw.text((803, y+10), lab + ' s', font=F_SMALL, fill=WHITE, anchor='lm')
            bar_left, bar_right = 873, 1179
            draw.rounded_rectangle((bar_left, y, bar_right, y+31), radius=9, fill=(35, 52, 73))
            fill_w = int((v / 100.0) * 282 * ease(p))
            draw.rounded_rectangle((bar_left, y, min(bar_left+fill_w, bar_right), y+31), radius=9, fill=CYAN)
        rounded(draw, (827, 414, 1173, 477), 14, (26, 47, 66), (57, 84, 104), 1)
        text_center(draw, (1000, 445), '368 s  ÷  4  =  92 s', F_MED, GOLD)
        text_center(draw, (1000, 496), 'Four equal shares', F_SMALL, MUTED)

    elif visual == 'number_line_spread' or scene.get('scene_id') == 3:
        left, right, yy = 820, 1180, 332
        draw.line((left, yy, right, yy), fill=(103, 126, 151), width=3)
        positions = {90: 850, 91: 920, 92: 990, 93: 1060, 94: 1130, 95: 1180}
        for n in range(90, 96):
            xx = positions[n]
            draw.line((xx, yy-8, xx, yy+9), fill=MUTED, width=2)
            text_center(draw, (xx, yy+25), str(n), F_SMALL, WHITE)
        readings = [(90, '−2', 238), (91, '−1', 276), (95, '+3', 391), (92, '0', 429)]
        for i, (val, delta, y) in enumerate(readings):
            xx = positions[val]
            draw.ellipse((xx-7, yy-7, xx+7, yy+7), fill=GOLD if val != 92 else GREEN)
            draw.line((xx, yy-10, xx, y+20), fill=GOLD if val != 92 else GREEN, width=2)
            text_center(draw, (1000, y), f'{val} s: {delta} s', F_SMALL, WHITE)
        text_center(draw, (1000, 480), 'Mean = 92 s; distances are absolute', F_SMALL, CYAN)

    elif visual == 'deviation_bars' or scene.get('scene_id') == 4:
        # Four bars stay between y=290 and y=470; dashed mean marker is also inside panel.
        y_rows = [300, 343, 386, 429]
        values = [('90 → 2', 2), ('91 → 1', 1), ('95 → 3', 3), ('92 → 0', 0)]
        start_x, scale = 902, 54
        mean_x = start_x + 1.5 * scale
        for yy in range(289, 471, 13):
            draw.line((int(mean_x), yy, int(mean_x), yy+7), fill=GOLD, width=2)
        for (label, val), yy in zip(values, y_rows):
            draw.text((803, yy+12), label, font=F_SMALL, fill=WHITE, anchor='lm')
            draw.rounded_rectangle((start_x, yy, start_x+3*scale, yy+24), radius=8, fill=(34, 50, 70))
            if val:
                draw.rounded_rectangle((start_x, yy, start_x+val*scale, yy+24), radius=8, fill=CYAN)
            text_center(draw, (start_x+3*scale+24, yy+12), str(val), F_SMALL, WHITE)
        text_center(draw, (int(mean_x), 474), 'Mean = 1.5 s', F_SMALL, GOLD)
        text_center(draw, (1000, 503), 'Average absolute deviation', F_SMALL, MUTED)

    elif visual == 'least_count_ruler' or scene.get('scene_id') == 5:
        text_center(draw, (1000, 205), 'Magnified clock scale', F_MED, WHITE)
        left, right, yy = 818, 1182, 304
        draw.line((left, yy, right, yy), fill=CYAN, width=4)
        for i, n in enumerate(range(90, 95)):
            xx = left + i * 91
            draw.line((xx, yy-20, xx, yy+20), fill=WHITE, width=3)
            text_center(draw, (xx, yy+43), str(n), F_SMALL, WHITE)
            if i < 4:
                mid = xx + 45
                draw.line((mid, yy-10, mid, yy+10), fill=(111, 142, 165), width=2)
        rounded(draw, (845, 402, 1155, 448), 12, (28, 51, 71), (57, 86, 106), 1)
        text_center(draw, (1000, 425), 'Least Count = 1 s', F_MED, CYAN)
        text_center(draw, (1000, 481), '1.5 s  →  2 s', F_MED, GOLD)

    elif visual == 'final_options' or scene.get('scene_id') == 6:
        cards = ['(1)  92 ± 1.8 s', '(2)  92 ± 3 s', '(3)  92 ± 2 s', '(4)  92 ± 5.0 s']
        for i, label in enumerate(cards):
            yy = 193 + i * 72
            chosen = i == 2
            box = (817, yy, 1183, yy+54)
            rounded(draw, box, 13, (22, 105, 78) if chosen else (29, 44, 64), GREEN if chosen else (57, 76, 99), 2)
            draw.text((838, yy+27), label, font=F_MED, fill=WHITE, anchor='lm')
            if chosen:
                draw.ellipse((1139, yy+8, 1175, yy+44), fill=GREEN)
                text_center(draw, (1157, yy+26), '✓', F_MED, WHITE)
        text_center(draw, (1000, 500), 'Correct reported result', F_SMALL, GREEN)

    else:
        text_center(draw, (1000, 330), '92 ± 2 s', F_BIG, CYAN)

def render_frame(scene, scene_index, local_p, now):
    image = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(image)
    p = ease(local_p)
    # Header: y=18..108.
    d.text((48, 25), 'PHYSICS  /  MEASUREMENT', font=F_SMALL, fill=CYAN)
    d.text((48, 51), scene.get('title', 'Pendulum measurements'), font=F_TITLE, fill=WHITE)
    d.text((1228, 45), f'{scene_index+1:02d} / 06', font=F_SMALL, fill=MUTED, anchor='ra')
    d.line((44, 108, 1236, 108), fill=(48, 66, 88), width=2)

    # Left worked-example card: x=44..740, y=120..540.
    rounded(d, (44, 120, 740, 540), 20, (18, 29, 47), (44, 62, 84), 2)
    d.text((70, 139), 'WORKED EXAMPLE', font=F_SMALL, fill=CYAN)
    lines = scene.get('key_lines', [])
    y = 181
    for i, line in enumerate(lines[:4]):
        yy = 178 + i * 54
        d.ellipse((72, yy+8, 91, yy+27), fill=GOLD if i == 0 else (54, 77, 102))
        text_center(d, (81, yy+17), str(i+1), load_font(13, True), BG)
        for j, wrapped in enumerate(wrap_text(d, line, F_BODY, 585)):
            d.text((108, yy + j*26), wrapped, font=F_BODY, fill=WHITE)
    rounded(d, (68, 410, 716, 520), 15, (27, 43, 63), (57, 81, 105), 1)
    d.text((88, 424), 'KEY RESULT', font=F_SMALL, fill=GOLD)
    formula = scene.get('highlight_formula', '')
    formula_lines = wrap_text(d, formula, F_MED, 590)
    for j, line in enumerate(formula_lines[:2]):
        d.text((88, 453+j*30), line, font=F_MED, fill=WHITE)

    draw_visual(d, scene, p, now)

    # Bottom subtitle bar: x=44..1236, y=558..676.
    rounded(d, (44, 558, 1236, 676), 16, (18, 29, 47), (44, 62, 84), 2)
    d.text((68, 573), 'EXPLAINER', font=F_SMALL, fill=CYAN)
    subtitle_lines = wrap_text(d, scene.get('narration', ''), F_BODY, 1125)
    for j, line in enumerate(subtitle_lines[:3]):
        d.text((68, 601+j*24), line, font=F_BODY, fill=WHITE)

    # Progress bar: y=694..706.
    d.rounded_rectangle((44, 694, 1236, 706), radius=6, fill=(35, 49, 68))
    amount = max(0, min(1192, int(1192 * now / max(total_duration, 0.001))))
    if amount:
        d.rounded_rectangle((44, 694, 44+amount, 706), radius=6, fill=CYAN)
    return image

out_path = root / 'explainer_final.mp4'
output = av.open(str(out_path), mode='w')
video = output.add_stream('libx264', rate=FPS)
video.width = W
video.height = H
video.pix_fmt = 'yuv420p'
video.time_base = Fraction(1, FPS)
video.options = {'crf': '20', 'preset': 'veryfast'}

audio_path = root / 'audio' / 'full_narration.wav'
audio_out = None
if audio_path.exists():
    audio_out = output.add_stream('aac', rate=48000)
    audio_out.layout = 'stereo'
    audio_out.time_base = Fraction(1, 48000)

for frame_no in range(int(round(total_duration * FPS))):
    now = frame_no / FPS
    scene_index = len(scenes) - 1
    active = scenes[-1]
    for i, sc in enumerate(scenes):
        if float(sc['start_sec']) <= now < float(sc['end_sec']):
            scene_index, active = i, sc
            break
    start = float(active['start_sec'])
    end = float(active['end_sec'])
    local = (now - start) / max(0.001, end - start)
    im = render_frame(active, scene_index, local, now)
    vf = av.VideoFrame.from_ndarray(np.asarray(im), format='rgb24')
    vf.pts = frame_no
    vf.time_base = Fraction(1, FPS)
    for packet in video.encode(vf):
        output.mux(packet)
for packet in video.encode(None):
    output.mux(packet)

# Optional narration audio: resample to AAC-friendly 48 kHz stereo (1024-sample frames) and mux directly.
if audio_out is not None:
    source = av.open(str(audio_path), mode='r')
    audio_in = next((s for s in source.streams if s.type == 'audio'), None)
    if audio_in is not None:
        resampler = av.AudioResampler(format='fltp', layout='stereo', rate=48000, frame_size=1024)
        cursor = 0
        def encode_and_mux_audio(af):
            global cursor
            af.pts = cursor
            af.time_base = Fraction(1, 48000)
            cursor += af.samples
            for packet in audio_out.encode(af):
                output.mux(packet)
        for decoded in source.decode(audio_in):
            converted = resampler.resample(decoded)
            if converted is None:
                continue
            if not isinstance(converted, list):
                converted = [converted]
            for af in converted:
                encode_and_mux_audio(af)
        tail = resampler.resample(None)
        if tail is not None:
            if not isinstance(tail, list):
                tail = [tail]
            for af in tail:
                encode_and_mux_audio(af)
        for packet in audio_out.encode(None):
            output.mux(packet)
    source.close()

output.close()
print(f'Wrote {out_path}')