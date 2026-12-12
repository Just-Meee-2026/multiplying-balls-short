#!/usr/bin/env python3
"""
MULTIPLYING BALLS -> HIDDEN PICTURE   |   YouTube Short, 1080x1920, 100% code-made
===============================================================================
One ball bounces inside a frame. Every time a ball hits a wall it splits in two.
The swarm "paints" a hidden mosaic picture, a mosaic wave finishes the reveal,
then the picture dissolves so the LAST frame matches the FIRST frame (seamless loop).

Graphics AND sound are generated here: no stock footage, no music files,
nothing to license.

INSTALL (once):        pip install numpy pillow imageio-ffmpeg
RUN:                   python multiplying_balls_short.py
LOOK AT ONE FRAME:     python multiplying_balls_short.py --still 12.5     (writes still.png)

Make a new variation: change SEED, PICTURE (or use your own IMAGE_PATH), the texts,
the colors, the speed... everything you will want to touch is in SETTINGS below.
"""
import argparse
import math
import os
import shutil
import subprocess
import sys
import wave
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# =============================================================================
#  SETTINGS  (the easy stuff to change)
# =============================================================================
OUTPUT = "multiplying_balls_short.mp4"
FPS = 60                    # 60 = smoother. 30 renders about twice as fast.
DURATION = 20.0             # seconds (15-25 works best for Shorts)
SEED = 7                    # new seed = new bounce paths and painting order

# ---- the hidden picture ------------------------------------------------------
PICTURE = "sunset"          # "sunset" | "heart" | "smiley" | "rainbow" | "image"
IMAGE_PATH = ""             # your own jpg/png, used when PICTURE = "image"
PICTURE_NAME = ""           # for the end caption ("" = automatic, e.g. "a sunset")

# ---- on-screen text ----------------------------------------------------------
TITLE = "GUESS THE PICTURE"
CAPTIONS = [                # (start second, sub-caption). The first one is shown at the start.
    (0.0, "every bounce = +1 ball"),
    (5.0, "any guesses yet?"),
    (8.5, "look closer..."),
    (11.5, "wait for the wave!"),
]
END_TITLE = ""              # "" = "IT WAS <PICTURE_NAME>!"
END_SUB = "comment what you guessed"
FONT_PATH = ""              # optional .ttf/.otf file ("" = auto-detect a bold system font)

# ---- timeline (seconds) ------------------------------------------------------
WAVE_START = 14.4           # the mosaic wave begins here and finishes the reveal
WAVE_LEN = 1.6              # how long the wave takes to cross the picture
RESET_LEN = 1.5             # final seconds: picture dissolves so the loop is seamless

# ---- balls -------------------------------------------------------------------
BALL_SPEED = 820            # pixels per second
START_ANGLE = -20           # direction of the first ball in degrees (0 = right, negative = up)
START_RADIUS = 30           # radius of the first ball (px)
MIN_RADIUS = 5              # radius when the swarm is huge
RADIUS_FALL = 0.30          # how quickly balls shrink as their number grows
DOUBLING_TIME = 1.5         # seconds for the ball count to double (the "speed" of the growth)
MAX_BALLS = 900
SPLIT_SPREAD = 40           # a new ball flies off at a random angle of 12..this many degrees

# ---- painting ----------------------------------------------------------------
PAINT_STRENGTH = 0.09       # how much color a big ball adds per physics step (higher = faster reveal)
PAINT_SIZE_EXP = 1.0        # smaller balls paint weaker (0 = all balls paint equally, 1 = very weak)
BRUSH_SCALE = 1.0           # brush size relative to ball size
GHOST = 0.05                # how visible the hidden picture already is before painting (0 = not at all)
FLASH_GAIN = 38             # how much cells light up when a ball touches them
GRID_LINE_ALPHA = 70        # 0 = no mosaic grid lines, 255 = black lines

# ---- colors ------------------------------------------------------------------
BG_TOP = (14, 10, 40)
BG_BOTTOM = (40, 16, 74)
ACCENT = (0, 229, 255)                       # neon frame + counters
TEXT_MAIN = (255, 255, 255)
TEXT_SUB = (255, 226, 90)
TILE_COLOR = (31, 33, 50)                    # the "unpainted" mosaic color
BALL_COLORS = [(255, 245, 120), (255, 105, 180), (80, 235, 255),
               (140, 255, 120), (255, 150, 60), (190, 140, 255)]

# ---- sound -------------------------------------------------------------------
AUDIO = True
SAMPLE_RATE = 44100
NOTE_GRID = 0.07            # seconds. Bounces are snapped to this grid so they sound musical
MAX_NOTES_PER_STEP = 3      # max notes that can sound at once from bounces
SCALE_SEMITONES = [0, 2, 4, 7, 9]            # major pentatonic = every note sounds good together
BASE_HZ = 261.63            # C4

# ---- encoding ----------------------------------------------------------------
ENCODER = "libx264"         # "h264_nvenc" = NVIDIA GPU (fast), "libx264" = CPU (works everywhere)
QUALITY = 18                # lower = better quality, bigger file (CRF / CQ)

# =============================================================================
#  LAYOUT (fixed for 1080x1920; keep text inside the Shorts "safe zone")
# =============================================================================
W, H = 1080, 1920
FRAME_X, FRAME_Y, FRAME_W, FRAME_H = 90, 400, 900, 1125     # the picture window (4:5)
FRAME_RADIUS = 34
WALL_PAD = 4
CELL = 15                                                    # mosaic cell size in px
COLS, ROWS = FRAME_W // CELL, FRAME_H // CELL                # 60 x 75 cells
PHYS_HZ = 120                                                # physics steps per second
TRAIL_SECONDS = 0.13
TRAIL_MAX_BALLS = 12                                         # trails only while few balls
RESET_START = DURATION - RESET_LEN
WAVE_BAND = 0.07

PICTURE_NAMES = {"sunset": "a sunset", "heart": "a heart", "smiley": "a smiley",
                 "rainbow": "a rainbow", "image": "your picture"}


# =============================================================================
#  small helpers
# =============================================================================
def clamp01(x):
    return max(0.0, min(1.0, x))


def smooth(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out_back(x):
    x = clamp01(x)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def load_font(size):
    candidates = [FONT_PATH, r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf",
                  "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                  "arialbd.ttf", "DejaVuSans-Bold.ttf"]
    for path in candidates:
        if path:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    try:
        return ImageFont.load_default(size)      # Pillow 10.1+
    except TypeError:
        return ImageFont.load_default()


def text_layer(text, size, fill, stroke=(12, 6, 40), stroke_w=9, max_w=960):
    """Pre-render outlined text once. Returns (rgb image, alpha mask)."""
    font = load_font(size)
    while font.getlength(text) > max_w and size > 24:
        size -= 4
        font = load_font(size)
    l, t, r, b = font.getbbox(text, stroke_width=stroke_w)
    pad = 6
    img = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((pad - l, pad - t), text, font=font, fill=fill + (255,),
                             stroke_width=stroke_w, stroke_fill=stroke + (255,))
    return img.convert("RGB"), img.getchannel("A")


def paste_layer(frame, layer, cx, cy, k=1.0):
    """Paste a pre-rendered text layer centered at (cx, cy) with opacity k."""
    if k <= 0.004:
        return
    rgb, alpha = layer
    if k < 0.996:
        alpha = alpha.point(lambda p: int(p * k))
    frame.paste(rgb, (int(cx - rgb.width / 2), int(cy - rgb.height / 2)), alpha)


# =============================================================================
#  the hidden pictures (generated with math, so nothing to download)
# =============================================================================
def gradient(v, stops):
    pos = [s[0] for s in stops]
    return np.stack([np.interp(v, pos, [s[1][c] for s in stops]) for c in range(3)], axis=-1)


def hsv_to_rgb(h, s, v):
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1) * 255


def make_picture():
    """Returns a float32 array (ROWS, COLS, 3) with the picture, one pixel per mosaic cell."""
    r, c = np.mgrid[0:ROWS, 0:COLS].astype(np.float32)
    x = c - COLS / 2

    if PICTURE == "sunset":
        img = gradient(r / ROWS, [(0, (20, 16, 70)), (0.35, (120, 40, 130)),
                                  (0.55, (255, 95, 80)), (0.70, (255, 190, 90))])
        d = np.hypot(x, r - ROWS * 0.58)
        glow = (np.exp(-(d / (COLS * 0.45)) ** 2) * 0.5)[..., None]
        img = img * (1 - glow) + np.array([255, 170, 70]) * glow
        sun = np.clip((COLS * 0.21 - d) / 1.2, 0, 1)[..., None]
        img = img * (1 - sun) + np.array([255, 246, 190]) * sun
        ridge1 = ROWS * (0.74 + 0.05 * np.sin(c * 0.22 + 1.0) + 0.025 * np.sin(c * 0.61))
        ridge2 = ROWS * (0.85 + 0.04 * np.sin(c * 0.17 + 3.0) + 0.02 * np.sin(c * 0.5 + 2))
        img = np.where((r >= ridge1)[..., None], np.array([74, 32, 96]) * (1 - 0.3 * (r / ROWS))[..., None], img)
        img = np.where((r >= ridge2)[..., None], np.array([26, 12, 46]), img)
        return img.astype(np.float32)

    if PICTURE == "heart":
        img = gradient(r / ROWS, [(0, (18, 12, 60)), (1, (74, 22, 116))])
        s = COLS * 0.34
        X, Y = x / s, (ROWS * 0.47 - r) / s
        inside = ((X ** 2 + Y ** 2 - 1) ** 3 - X ** 2 * Y ** 3) <= 0
        shade = np.clip(0.5 + Y * 0.35, 0, 1)[..., None]
        heart = np.array([200, 10, 70]) * (1 - shade) + np.array([255, 96, 146]) * shade
        hl = np.exp(-(((X + 0.45) / 0.2) ** 2 + ((Y - 0.55) / 0.13) ** 2))[..., None]
        heart = heart * (1 - 0.6 * hl) + 255 * 0.6 * hl
        return np.where(inside[..., None], heart, img).astype(np.float32)

    if PICTURE == "smiley":
        img = gradient(r / ROWS, [(0, (70, 175, 255)), (1, (22, 92, 205))])
        R, cy = COLS * 0.42, ROWS * 0.48
        d = np.hypot(x, r - cy)
        face = np.array([255, 238, 84]) * (1 - 0.35 * (d / R) ** 2)[..., None] + np.array([255, 170, 30]) * (0.35 * (d / R) ** 2)[..., None]
        img = np.where((d <= R)[..., None], face, img)
        eyes = (((np.abs(x) - R * 0.38) / (R * 0.11)) ** 2 + ((r - (cy - R * 0.25)) / (R * 0.17)) ** 2) <= 1
        dm = np.hypot(x, r - (cy + R * 0.05))
        mouth = (np.abs(dm - R * 0.55) <= R * 0.07) & (r > cy + R * 0.12)
        img = np.where((eyes | mouth)[..., None], np.array([60, 34, 14]), img)
        return img.astype(np.float32)

    if PICTURE == "rainbow":
        ang = np.arctan2(r - ROWS / 2, x)
        rad = np.hypot(x, (r - ROWS / 2) * 0.8)
        hue = (ang / (2 * np.pi) + rad / (COLS * 0.5) * 0.9) % 1.0
        return hsv_to_rgb(hue, np.full_like(hue, 0.85), np.ones_like(hue)).astype(np.float32)

    if PICTURE == "image":
        im = Image.open(IMAGE_PATH).convert("RGB")
        iw, ih = im.size
        aspect = COLS / ROWS
        if iw / ih > aspect:                                   # too wide: crop the sides
            nw = int(ih * aspect)
            im = im.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
        else:                                                  # too tall: crop top/bottom
            nh = int(iw / aspect)
            im = im.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
        return np.asarray(im.resize((COLS, ROWS), Image.LANCZOS), dtype=np.float32)

    sys.exit(f'Unknown PICTURE "{PICTURE}". Use sunset, heart, smiley, rainbow or image.')


# =============================================================================
#  drawing pieces (built once)
# =============================================================================
def make_background():
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    arr = (np.array(BG_TOP, np.float32) * (1 - t) + np.array(BG_BOTTOM, np.float32) * t) * np.ones((1, W, 1), np.float32)
    bg = Image.fromarray(arr.astype(np.uint8), "RGB")
    box = [FRAME_X - 6, FRAME_Y - 6, FRAME_X + FRAME_W + 6, FRAME_Y + FRAME_H + 6]
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle(box, radius=FRAME_RADIUS + 6, outline=ACCENT + (255,), width=10)
    glow = glow.filter(ImageFilter.GaussianBlur(16))
    bg.paste(glow, (0, 0), glow)
    ImageDraw.Draw(bg).rounded_rectangle(box, radius=FRAME_RADIUS + 6, outline=ACCENT, width=5)
    return bg


def make_masks():
    rounded = Image.new("L", (FRAME_W, FRAME_H), 0)
    ImageDraw.Draw(rounded).rounded_rectangle([0, 0, FRAME_W - 1, FRAME_H - 1], radius=FRAME_RADIUS, fill=255)
    gaps = Image.new("L", (FRAME_W, FRAME_H), 0)
    d = ImageDraw.Draw(gaps)
    for gx in range(0, FRAME_W, CELL):
        d.line([(gx, 0), (gx, FRAME_H)], fill=GRID_LINE_ALPHA, width=2)
    for gy in range(0, FRAME_H, CELL):
        d.line([(0, gy), (FRAME_W, gy)], fill=GRID_LINE_ALPHA, width=2)
    return rounded, gaps


@lru_cache(maxsize=4096)
def ball_sprite(ci, radius, ghost=8):
    """Anti-aliased glossy ball. ghost < 8 makes it see-through (used for trails)."""
    ss = 4
    pad = 3 + (radius // 2 if radius >= 12 else 0)              # extra room for the glow on big balls
    size = 2 * (radius + pad)
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c, a = size * ss / 2, int(255 * ghost / 8)
    col = BALL_COLORS[ci % len(BALL_COLORS)]
    light = tuple(int(v + (255 - v) * 0.45) for v in col)

    def circle(cx, cy, rad, fill):
        d.ellipse([cx - rad * ss, cy - rad * ss, cx + rad * ss, cy + rad * ss], fill=fill)

    circle(c, c, radius + 1.6, (10, 8, 30, a))                       # dark outline for contrast
    circle(c, c, radius, col + (a,))                                  # body
    if radius >= 5:
        circle(c - 0.12 * radius * ss, c - 0.12 * radius * ss, radius * 0.62, light + (a,))
        circle(c - 0.30 * radius * ss, c - 0.32 * radius * ss, radius * 0.26, (255, 255, 255, int(a * 0.85)))
    if radius >= 12:                                                  # soft glow behind big balls
        halo = Image.new("RGBA", big.size, (0, 0, 0, 0))
        hr = radius * 1.45 * ss
        ImageDraw.Draw(halo).ellipse([c - hr, c - hr, c + hr, c + hr], fill=col + (int(90 * ghost / 8),))
        halo = halo.filter(ImageFilter.GaussianBlur(radius * 0.45 * ss))
        big = Image.alpha_composite(halo, big)
    return big.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=None)
def brush_offsets(rho_q):
    """Cells covered by a round brush; rho_q = brush radius in half-cells."""
    rho = rho_q / 2.0
    R = int(math.ceil(rho))
    pts = [(dy, dx) for dy in range(-R, R + 1) for dx in range(-R, R + 1) if dx * dx + dy * dy <= rho * rho + 0.25]
    return np.array(pts, np.int32)


def ball_radius(n):
    return max(MIN_RADIUS, START_RADIUS * n ** (-RADIUS_FALL))


# =============================================================================
#  sound (synthesized: bounce plucks, riser, boom, wave arpeggio, ta-da)
# =============================================================================
def synth_audio(ev_t, ev_x, path):
    sr = SAMPLE_RATE
    total = int(sr * DURATION)
    L, R = np.zeros(total, np.float32), np.zeros(total, np.float32)
    rng = np.random.default_rng(SEED + 1)
    scale = [BASE_HZ * 2 ** ((s + 12 * o) / 12) for o in range(3) for s in SCALE_SEMITONES]

    def tone(f, dur, decay, partials=((1, 1.0, 1.0), (2, 0.4, 2.0), (3, 0.15, 3.0))):
        t = np.arange(int(sr * dur)) / sr
        out = sum(g * np.sin(2 * np.pi * f * m * t) * np.exp(-t * decay * dk) for m, g, dk in partials)
        return (out * np.minimum(1, t * 900)).astype(np.float32)

    def bell(f, dur=1.4, decay=3.2):
        return tone(f, dur, decay, ((1, 1.0, 1.0), (2.76, 0.45, 1.6), (5.4, 0.2, 2.4)))

    def add(sig, at, gain, pan=0.5):
        i0 = int(at * sr)
        if i0 < 0 or i0 >= total:
            return
        seg = sig[: total - i0] * gain
        L[i0:i0 + len(seg)] += seg * math.cos(pan * math.pi / 2)
        R[i0:i0 + len(seg)] += seg * math.sin(pan * math.pi / 2)

    plucks = [tone(f, 0.5, 7.0) for f in scale]

    # 1) every bounce plays a note (left wall = low, right wall = high), snapped to a grid
    if len(ev_t):
        keys = (ev_t / NOTE_GRID).astype(int)
        order = np.argsort(keys, kind="stable")
        keys, ev_t, ev_x = keys[order], ev_t[order], ev_x[order]
        uniq, starts, counts = np.unique(keys, return_index=True, return_counts=True)
        for key, st, cnt in zip(uniq, starts, counts):
            pick = st + rng.permutation(cnt)[:MAX_NOTES_PER_STEP]
            for j in pick:
                xn = float(ev_x[j])
                add(plucks[min(len(scale) - 1, int(xn * len(scale)))], key * NOTE_GRID,
                    0.34 / math.sqrt(len(pick)), 0.5 + (xn - 0.5) * 0.6)

    # 2) little "launch" blip right at the start (hooks the ear in the first moments)
    t = np.arange(int(sr * 0.12)) / sr
    blip = np.sin(2 * np.pi * np.cumsum(330 + 1800 * t) / sr) * np.exp(-t * 22)
    add(blip.astype(np.float32), 0.02, 0.35)

    # 3) riser into the wave
    rl = 2.2
    t = np.arange(int(sr * rl)) / sr
    u = t / rl
    freq = 180 * 10 ** (u * 1.15)
    riser = np.sin(2 * np.pi * np.cumsum(freq) / sr) * u ** 2.2
    add((riser * 0.22).astype(np.float32), WAVE_START - rl, 1.0)

    # 4) boom + rising bell arpeggio while the wave crosses the picture
    t = np.arange(int(sr * 0.9)) / sr
    boom = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-t * 4)) / sr) * np.exp(-t * 3.2)
    add(boom.astype(np.float32), WAVE_START, 0.55)
    steps = 22
    for k in range(steps):
        f = scale[min(len(scale) - 1, int(k / steps * len(scale)))] * 2
        add(bell(f, 1.2), WAVE_START + 0.04 + (WAVE_LEN * 0.92) * (k / (steps - 1)) ** 0.9, 0.22, 0.5)

    # 5) "ta-da" chord when the picture is complete
    done = WAVE_START + WAVE_LEN
    for semis in (0, 4, 7, 12):
        add(bell(BASE_HZ * 2 * 2 ** (semis / 12), 2.0, 2.2), done, 0.2, 0.5)

    # 6) soft downward sweep while the picture dissolves + a "bloop" when the first ball pops back in
    rl = RESET_LEN
    t = np.arange(int(sr * rl)) / sr
    sweep = np.sin(2 * np.pi * np.cumsum(1300 * np.exp(-t / rl * 1.9)) / sr) * np.sin(np.pi * t / rl)
    add((sweep * 0.1).astype(np.float32), RESET_START, 1.0)
    t = np.arange(int(sr * 0.2)) / sr
    bloop = np.sin(2 * np.pi * np.cumsum(260 + 700 * t) / sr) * np.exp(-t * 14)
    add(bloop.astype(np.float32), DURATION - 0.5, 0.3)

    mix = np.tanh(1.3 * np.stack([L, R], axis=1)) / math.tanh(1.3)
    mix *= 0.9 / max(1e-6, float(np.abs(mix).max()))
    fade = int(sr * 0.1)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    pcm = (mix * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# =============================================================================
#  ffmpeg
# =============================================================================
def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("FFmpeg not found. Run:  pip install imageio-ffmpeg   (or install ffmpeg and add it to PATH)")


def start_encoder(ffmpeg, path):
    if ENCODER == "libx264":
        codec = ["-c:v", "libx264", "-preset", "slow", "-crf", str(QUALITY)]
    elif ENCODER == "h264_nvenc":
        codec = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(QUALITY), "-b:v", "0"]
    else:
        codec = ["-c:v", ENCODER]
    cmd = [ffmpeg, "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           *codec, "-g", str(FPS * 2), "-movflags", "+faststart", path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


# =============================================================================
#  main: simulate + draw every frame
# =============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--still", type=float, default=None, help="render only the frame at this second -> still.png")
    ap.add_argument("--out", default=OUTPUT)
    args = ap.parse_args()

    rng = np.random.default_rng(SEED)
    frames = int(round(DURATION * FPS))
    sub = max(1, round(PHYS_HZ / FPS))
    dt = 1.0 / (FPS * sub)
    still_i = None if args.still is None else min(frames - 1, int(round(args.still * FPS)))

    # ---- things built once -----------------------------------------------------
    pic = make_picture()
    tiles = np.array(TILE_COLOR, np.float32) + rng.integers(-5, 6, (ROWS, COLS, 1)).astype(np.float32)
    tiles = tiles * (1 - GHOST) + pic * GHOST                 # faint hint of the hidden picture
    bg = make_background()
    rounded_mask, gap_mask = make_masks()
    rr_, cc_ = np.mgrid[0:ROWS, 0:COLS].astype(np.float32)
    wave_d = (ROWS - 1 - rr_) / ROWS + 0.05 * np.sin(cc_ * 0.35)     # wave travels bottom -> top
    reset_d = rr_ / ROWS + 0.05 * np.sin(cc_ * 0.35 + 1.0)           # dissolve travels top -> bottom
    glint_d = cc_ / COLS * 0.55 + rr_ / ROWS * 0.45                  # diagonal shimmer on the finished picture

    name = PICTURE_NAME or PICTURE_NAMES.get(PICTURE, "a picture")
    end_title = END_TITLE or f"IT WAS {name.upper()}!"
    title_layer = text_layer(TITLE, 92, TEXT_MAIN)
    cue_layers = [text_layer(txt, 54, TEXT_SUB, stroke_w=8) for _, txt in CAPTIONS]
    end_layers = (text_layer(end_title, 92, TEXT_MAIN), text_layer(END_SUB, 54, TEXT_SUB, stroke_w=8))
    f_counter, f_pop = load_font(40), load_font(50)

    # caption timeline: (start, cue index); the last entry swaps back to cue 0 while the end card is showing
    swap = WAVE_START + WAVE_LEN + 0.6
    timeline = [(t0, k) for k, (t0, _) in enumerate(CAPTIONS) if t0 < swap]
    timeline = [(-1e9, 0)] + [seg for seg in timeline if seg[0] > 0] + [(swap, 0)]
    xfade = 0.16
    end_in = WAVE_START + WAVE_LEN * 0.85

    # ---- simulation state ------------------------------------------------------
    pos = np.zeros((MAX_BALLS, 2))
    vel = np.zeros((MAX_BALLS, 2))
    cidx = np.zeros(MAX_BALLS, np.int32)
    cx0, cy0 = FRAME_X + FRAME_W / 2, FRAME_Y + FRAME_H / 2
    a0 = math.radians(START_ANGLE)
    pos[0] = (cx0, cy0)
    vel[0] = BALL_SPEED * np.array([math.cos(a0), math.sin(a0)])
    n = 1
    heat = np.zeros((ROWS, COLS), np.float32)
    flash = np.zeros((ROWS, COLS), np.float32)
    ev_t, ev_x = [], []                 # every bounce (for the sound)
    fx = []                             # visual pops: (time, x, y, color)
    history = []
    trail_n = max(2, int(TRAIL_SECONDS * FPS))
    n_final = 1

    proc = None
    video_tmp = args.out + ".video.tmp.mp4"
    audio_tmp = args.out + ".audio.tmp.wav"
    if still_i is None:
        ffmpeg = find_ffmpeg()
        proc = start_encoder(ffmpeg, video_tmp)

    for i in range(frames):
        t = i / FPS

        # ---------------- physics + painting (several small steps per frame) -----------
        if i > 0:
            for s in range(sub):
                ts = t - (sub - 1 - s) * dt
                r = ball_radius(n)
                lo_x, hi_x = FRAME_X + r + WALL_PAD, FRAME_X + FRAME_W - r - WALL_PAD
                lo_y, hi_y = FRAME_Y + r + WALL_PAD, FRAME_Y + FRAME_H - r - WALL_PAD
                p, v = pos[:n], vel[:n]
                p += v * dt
                hl, hr = p[:, 0] < lo_x, p[:, 0] > hi_x
                ht, hb = p[:, 1] < lo_y, p[:, 1] > hi_y
                p[hl, 0] = 2 * lo_x - p[hl, 0]; v[hl, 0] = np.abs(v[hl, 0])
                p[hr, 0] = 2 * hi_x - p[hr, 0]; v[hr, 0] = -np.abs(v[hr, 0])
                p[ht, 1] = 2 * lo_y - p[ht, 1]; v[ht, 1] = np.abs(v[ht, 1])
                p[hb, 1] = 2 * hi_y - p[hb, 1]; v[hb, 1] = -np.abs(v[hb, 1])
                p[:, 0] = np.clip(p[:, 0], lo_x, hi_x)
                p[:, 1] = np.clip(p[:, 1], lo_y, hi_y)
                hit = np.nonzero(hl | hr | ht | hb)[0]

                if len(hit) and ts < WAVE_START:
                    ev_t.append(np.full(len(hit), ts, np.float32))
                    ev_x.append(((p[hit, 0] - FRAME_X) / FRAME_W).astype(np.float32))
                    want = min(MAX_BALLS, math.ceil(2 ** (ts / DOUBLING_TIME))) - n
                    if want > 0:                                   # every bounce = one new ball (up to the target)
                        par = rng.permutation(hit)[:want]
                        k = len(par)
                        ang = rng.uniform(12, SPLIT_SPREAD, k) * rng.choice([-1, 1], k) * math.pi / 180
                        cs, sn = np.cos(ang), np.sin(ang)
                        pv = vel[par]
                        nv = np.stack([pv[:, 0] * cs - pv[:, 1] * sn, pv[:, 0] * sn + pv[:, 1] * cs], 1)
                        nv *= rng.uniform(0.94, 1.06, (k, 1))
                        nv[hl[par], 0] = np.abs(nv[hl[par], 0]); nv[hr[par], 0] = -np.abs(nv[hr[par], 0])
                        nv[ht[par], 1] = np.abs(nv[ht[par], 1]); nv[hb[par], 1] = -np.abs(nv[hb[par], 1])
                        pos[n:n + k], vel[n:n + k] = pos[par], nv
                        cidx[n:n + k] = rng.integers(0, len(BALL_COLORS), k)
                        if n < 60:
                            for j in par[:4]:
                                fx.append((ts, pos[j, 0], pos[j, 1], int(cidx[j])))
                        n += k
                        n_final = n

                if ts < WAVE_START:                                 # paint the cells under each ball
                    p = pos[:n]
                    rho = min(3.0, BRUSH_SCALE * ball_radius(n) / CELL)
                    offs = brush_offsets(int(round(rho * 2)))
                    gx = np.clip(((p[:, 0] - FRAME_X) / CELL).astype(np.int32), 0, COLS - 1)
                    gy = np.clip(((p[:, 1] - FRAME_Y) / CELL).astype(np.int32), 0, ROWS - 1)
                    rr = gy[:, None] + offs[None, :, 0]
                    cc = gx[:, None] + offs[None, :, 1]
                    ok = (rr >= 0) & (rr < ROWS) & (cc >= 0) & (cc < COLS)
                    cnt = np.bincount((rr * COLS + cc)[ok], minlength=ROWS * COLS).reshape(ROWS, COLS)
                    heat += cnt * (PAINT_STRENGTH * (ball_radius(n) / START_RADIUS) ** PAINT_SIZE_EXP)
                    flash[cnt > 0] = 1.0
            flash *= math.exp(-6.0 / FPS)

        history.append(pos[:n].copy())
        history = history[-trail_n:]
        if still_i is not None and i != still_i:
            continue

        # ---------------- what the mosaic looks like right now ----------------------
        hv = np.minimum(heat, 1.0)
        band = None
        if t >= WAVE_START:
            u = (t - WAVE_START) / WAVE_LEN
            if u < 1.0:
                front = smooth(u) * (1 + 2 * WAVE_BAND) - WAVE_BAND
                hv = np.where(wave_d <= front, 1.0, hv)
                band = np.exp(-((wave_d - front) / WAVE_BAND) ** 2) * (1 - smooth((u - 0.8) / 0.2))
            else:
                hv = np.ones_like(hv)
        if t >= RESET_START:
            u = (t - RESET_START) / RESET_LEN
            front = smooth(u) * (1 + 2 * WAVE_BAND) - WAVE_BAND
            hv = np.clip((reset_d - front) / (0.5 * WAVE_BAND), 0, 1)
            band = np.exp(-((reset_d - front) / WAVE_BAND) ** 2) * 0.7 * (1 - smooth((u - 0.8) / 0.2))
        hold0 = WAVE_START + WAVE_LEN
        if hold0 <= t < RESET_START - 0.2:                          # keep the held picture alive
            band = np.exp(-((glint_d - (((t - hold0) % 1.5) * 1.3 - 0.15)) / 0.05) ** 2) * 0.45
        fl = flash if t < WAVE_START else flash * math.exp(-(t - WAVE_START) * 6.0)
        h = (hv * hv * (3 - 2 * hv))[..., None]
        cells = tiles * (1 - h) + pic * h + fl[..., None] * FLASH_GAIN
        if band is not None:
            cells = cells + band[..., None] * 110

        frame = bg.copy()
        mosaic = Image.fromarray(np.clip(cells, 0, 255).astype(np.uint8), "RGB").resize((FRAME_W, FRAME_H), Image.NEAREST)
        mosaic.paste((8, 8, 20), (0, 0), gap_mask)
        mdraw = ImageDraw.Draw(mosaic)          # rings and pops are drawn here, so the frame edge clips them

        # ---------------- bounce rings and "+1" pops (early game only) ----------------
        fx = [e for e in fx if t - e[0] < 0.6]
        for (t0, ex, ey, ec) in fx:
            age = t - t0
            if age < 0:
                continue
            lx, ly = ex - FRAME_X, ey - FRAME_Y
            if age < 0.35:
                rad = 10 + age * 300
                fade = 1 - age / 0.35
                col = tuple(int(c * fade + 20 * (1 - fade)) for c in BALL_COLORS[ec])
                mdraw.ellipse([lx - rad, ly - rad, lx + rad, ly + rad], outline=col, width=4)
            mdraw.text((lx, ly - 40 - age * 90), "+1", font=f_pop, fill=(255, 255, 255), anchor="mm",
                       stroke_width=5, stroke_fill=(12, 6, 40))
        frame.paste(mosaic, (FRAME_X, FRAME_Y), rounded_mask)
        draw = ImageDraw.Draw(frame)

        # ---------------- balls ----------------------------------------------------
        r_now = ball_radius(n)
        if t < WAVE_START + 0.95:
            scale = 1.0 if t < WAVE_START else 1.0 - smooth((t - WAVE_START) / 0.9)
            rd = int(round(r_now * scale))
            if rd >= 2:
                if n <= TRAIL_MAX_BALLS and t < WAVE_START:
                    for k, old in enumerate(history[:-1]):
                        lvl = 1 + int(5 * (k + 1) / len(history))
                        rk = max(2, int(rd * (0.45 + 0.5 * (k + 1) / len(history))))
                        for j in range(len(old)):
                            sp = ball_sprite(int(cidx[j]), rk, lvl)
                            frame.paste(sp, (int(old[j, 0]) - sp.width // 2, int(old[j, 1]) - sp.height // 2), sp)
                xs, ys = pos[:n, 0].astype(int), pos[:n, 1].astype(int)
                for j in range(n):
                    sp = ball_sprite(int(cidx[j]), rd)
                    frame.paste(sp, (xs[j] - sp.width // 2, ys[j] - sp.height // 2), sp)
        if t > DURATION - 0.55:                                    # first ball pops back in -> loop starts again
            rs = int(round(START_RADIUS * ease_out_back((t - (DURATION - 0.55)) / 0.5)))
            if rs >= 2:
                sp = ball_sprite(0, rs)
                frame.paste(sp, (int(cx0) - sp.width // 2, int(cy0) - sp.height // 2), sp)

        # ---------------- text ------------------------------------------------------
        # the title and the end card never overlap: one fades out, then the other fades in
        k_norm = max(1 - smooth((t - end_in) / 0.2), smooth((t - (RESET_START + 0.35)) / 0.3))
        w_end = smooth((t - (end_in + 0.15)) / 0.3) * (1 - smooth((t - (RESET_START + 0.05)) / 0.25))
        paste_layer(frame, title_layer, W / 2, 215, k_norm)
        paste_layer(frame, end_layers[0], W / 2, 215, w_end)
        paste_layer(frame, end_layers[1], W / 2, 305, w_end)
        alphas = [0.0] * len(CAPTIONS)
        for (s0, ci), (e0, _) in zip(timeline, timeline[1:] + [(1e9, 0)]):
            a_in = 1.0 if s0 < 0 else smooth((t - (s0 - xfade / 2)) / xfade)
            a_out = 1.0 if e0 > 1e8 else 1 - smooth((t - (e0 - xfade / 2)) / xfade)
            alphas[ci] += a_in * a_out
        for ci, al in enumerate(alphas):
            paste_layer(frame, cue_layers[ci], W / 2, 305, min(1.0, al) * k_norm)

        shown_balls = n
        if t >= RESET_START:
            shown_balls = max(1, int(round(n_final + (1 - n_final) * smooth((t - RESET_START) / RESET_LEN * 1.15))))
        pct = int(hv.mean() * 100 + 1e-6)
        draw.text((FRAME_X + 6, FRAME_Y - 34), f"BALLS {shown_balls}", font=f_counter, fill=ACCENT, anchor="lm",
                  stroke_width=6, stroke_fill=(12, 6, 40))
        draw.text((FRAME_X + FRAME_W - 6, FRAME_Y - 34), f"REVEALED {pct}%", font=f_counter, fill=ACCENT, anchor="rm",
                  stroke_width=6, stroke_fill=(12, 6, 40))

        # ---------------- output ----------------------------------------------------
        if still_i is not None:
            frame.save("still.png")
            print(f"saved still.png (t = {t:.2f}s, balls = {n}, revealed = {pct}%)")
            return
        try:
            proc.stdin.write(frame.tobytes())
        except BrokenPipeError:
            sys.exit("FFmpeg stopped early:\n" + proc.stderr.read().decode(errors="replace"))
        if i % max(1, FPS) == 0:
            print(f"\rrendering {i / frames * 100:5.1f}%  (balls: {n})", end="", flush=True)

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        sys.exit("FFmpeg failed:\n" + proc.stderr.read().decode(errors="replace"))
    print("\rrendering 100.0%                      ")

    if not AUDIO:
        os.replace(video_tmp, args.out)
    else:
        print("making sound...")
        et = np.concatenate(ev_t) if ev_t else np.zeros(0, np.float32)
        ex = np.concatenate(ev_x) if ev_x else np.zeros(0, np.float32)
        synth_audio(et, ex, audio_tmp)
        mux = [find_ffmpeg(), "-y", "-loglevel", "error", "-i", video_tmp, "-i", audio_tmp,
               "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", args.out]
        subprocess.run(mux, check=True)
        os.remove(video_tmp)
        os.remove(audio_tmp)
    print(f"done -> {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
