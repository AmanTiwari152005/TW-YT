#!/usr/bin/env python3
"""Tech Webbed - "Spot the 5 mistakes" website challenge Reel (no characters, no voiceover).

Hook: "This website is losing customers. Can you spot all 5 mistakes?"  -> 5 s pause-and-look countdown ->
spotlight reveals 1/5..5/5 with the fix -> "Comment your score" + share prompt -> end card (DM "AUDIT").
Light, editorial look in Tech Webbed colours. Picture only; audio.py adds music + soft SFX.

  python3 render.py            # out/video.mp4 + out/timeline.json
  python3 render.py --preview  # out/preview.jpg contact sheet
"""
import json
import math
import os
import subprocess
import sys
from functools import lru_cache
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
W, H, FPS = 1080, 1920, 30
S = 2                                    # supersample for vector shapes

BLUE = (0, 138, 213)
BLUE_D = (0, 98, 160)
YEL = (253, 197, 47)
ORA = (247, 148, 30)
RED = (227, 30, 36)
INK = (22, 30, 44)
MUTED = (104, 116, 134)
LINE = (220, 228, 238)
BG = (246, 249, 252)
WHITE = (255, 255, 255)
GREEN = (30, 150, 90)

F8 = os.path.join(HERE, "fonts", "poppins-latin-800-normal.woff")
F7 = os.path.join(HERE, "fonts", "poppins-latin-700-normal.woff")
F6 = os.path.join(HERE, "fonts", "poppins-latin-600-normal.woff")
F5 = os.path.join(HERE, "fonts", "poppins-latin-500-normal.woff")

# ----------------------------------------------------------------------------------------------- timeline
T_HOOK2 = 1.1          # "Can you spot all 5?" pill
T_TIMER = 2.7          # countdown starts
T_REVEAL = 8.2         # first reveal
STEP = 2.35            # per reveal
T_ASK = T_REVEAL + 5 * STEP          # "How many did you find?"
T_END = T_ASK + 3.6                  # end card
TOTAL = T_END + 3.8

MISTAKES = [
    # title, fix, phone-relative box key
    ("Painfully slow loading", "Most visitors leave after 3 seconds", "load"),
    ("Headline says nothing", "Say what you sell, and for whom", "headline"),
    ("No clear action button", "One big button: Call / Book / WhatsApp", "cta"),
    ("Zero proof or reviews", "Show real reviews and results", "reviews"),
    ("Hard to contact", "Click-to-call + WhatsApp, always visible", "contact"),
]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_back(x, s=1.7):
    x = clamp(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


@lru_cache(maxsize=256)
def font(path, size):
    return ImageFont.truetype(path, max(1, int(round(size))))


def tw(text, size, f=F7):
    return font(f, size).getlength(text)


def text(d, x, y, s, size, fill, f=F7, anchor="mm", sc=1):
    d.text((x * sc, y * sc), s, font=font(f, size * sc), fill=fill, anchor=anchor)


def rr(d, box, r, fill=None, outline=None, width=0, sc=1):
    x0, y0, x1, y1 = box
    if x1 - x0 < 1 or y1 - y0 < 1:
        return
    d.rounded_rectangle([v * sc for v in box], min(r, (x1 - x0) / 2, (y1 - y0) / 2) * sc, fill=fill,
                        outline=outline, width=int(width * sc))


def shadow(img, box, r, blur=26, alpha=60, dy=14):
    """Soft drop shadow under a rounded box (in-place on an RGBA image)."""
    x0, y0, x1, y1 = box
    pad = blur * 3
    sh = Image.new("L", (int(x1 - x0) + pad * 2, int(y1 - y0) + pad * 2), 0)
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad, pad + x1 - x0, pad + y1 - y0], r, fill=alpha)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    col = Image.new("RGBA", sh.size, (20, 40, 70, 255))
    col.putalpha(sh)
    img.alpha_composite(col, (int(x0 - pad), int(y0 - pad + dy)))


# ----------------------------------------------------------------------------------------------- background

def make_bg():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.ones((H, W, 3), np.float32) * np.array(BG, np.float32)
    for cx, cy, r, col, a in ((120, 260, 520, (214, 236, 251), 0.9), (980, 1500, 620, (255, 241, 210), 0.7),
                              (960, 180, 300, (255, 233, 214), 0.45)):
        k = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (r * r)))[..., None] * a
        img = img * (1 - k) + np.array(col, np.float32) * k
    # fine dot grid, very subtle
    dots = ((xx % 36 < 2.2) & (yy % 36 < 2.2))
    img[dots] = img[dots] * 0.965
    im = Image.fromarray(img.clip(0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(im)
    for i, col in enumerate((BLUE, YEL, ORA, RED)):
        d.rectangle([i * W / 4, 0, (i + 1) * W / 4, 10], fill=col)
    return im


# ----------------------------------------------------------------------------------------------- phone + bad website

PX, PY, PW, PH = 160, 584, 760, 1020          # phone outer box on the frame
SX, SY = PX + 22, PY + 22                     # screen origin
SW, SH_ = PW - 44, PH - 44

# mistake regions in screen coordinates (x0, y0, x1, y1) relative to the screen origin
BOX = {
    "load": (0, 106, SW, 172),
    "headline": (14, 434, SW - 14, 540),
    "cta": (18, 668, SW - 18, 736),
    "reviews": (14, 752, SW - 14, 862),
    "contact": (10, 870, SW - 10, SH_ - 8),
}


def make_phone():
    """The deliberately weak website, rendered once at 2x (text sized to stay readable on a phone)."""
    sc = S
    im = Image.new("RGBA", (PW * sc, PH * sc), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rr(d, (0, 0, PW, PH), 76, (28, 32, 40), sc=sc)
    rr(d, (8, 8, PW - 8, PH - 8), 70, (12, 14, 18), sc=sc)
    scr = Image.new("RGBA", (SW * sc, SH_ * sc), WHITE)
    s = ImageDraw.Draw(scr)
    text(s, 52, 30, "9:41", 22, INK, F6, sc=sc)
    rr(s, (SW / 2 - 84, 12, SW / 2 + 84, 48), 18, (12, 14, 18), sc=sc)
    rr(s, (18, 58, SW - 18, 100), 21, (238, 241, 245), sc=sc)
    text(s, SW / 2, 79, "urbanbites-cafe.com", 21, MUTED, F5, sc=sc)
    # 1 slow loading
    rr(s, (0, 108, SW, 170), 0, (250, 250, 251), sc=sc)
    rr(s, (0, 108, SW * 0.2, 113), 0, (170, 178, 190), sc=sc)
    s.arc([(SW / 2 - 150) * sc, 124 * sc, (SW / 2 - 120) * sc, 154 * sc], 30, 300, fill=(150, 158, 172), width=4 * sc)
    text(s, SW / 2 + 16, 139, "Loading...   8.4 s", 26, (140, 148, 162), F5, sc=sc)
    # nav
    text(s, 30, 204, "urban bites", 26, (170, 176, 186), F5, "lm", sc=sc)
    for k in range(3):
        rr(s, (SW - 66, 192 + k * 11, SW - 28, 197 + k * 11), 2, (180, 186, 196), sc=sc)
    # washed-out hero
    rr(s, (16, 236, SW - 16, 420), 16, (236, 230, 222), sc=sc)
    for cx, r in ((150, 56), (330, 72), (520, 50)):
        s.ellipse([(cx - r) * sc, (336 - r) * sc, (cx + r) * sc, (336 + r) * sc], fill=(224, 214, 202))
    rr(s, (16, 388, SW - 16, 420), 0, (228, 220, 210), sc=sc)
    # 2 vague headline
    text(s, SW / 2, 470, "Welcome to Our Website", 42, (70, 76, 88), F6, sc=sc)
    text(s, SW / 2, 514, "Passionate about quality & excellence since 2009", 20, (150, 156, 168), F5, sc=sc)
    for k in range(4):
        w = SW - 80 - (k % 3) * 60 - (120 if k == 3 else 0)
        rr(s, (40, 560 + k * 24, 40 + w, 572 + k * 24), 6, (226, 230, 236), sc=sc)
    # 3 tiny grey CTA
    rr(s, (36, 680, 420, 724), 22, (244, 246, 249), sc=sc)
    text(s, 54, 702, "Newsletter: enter email", 18, (170, 176, 186), F5, "lm", sc=sc)
    rr(s, (SW - 150, 684, SW - 40, 720), 7, (214, 218, 224), sc=sc)
    text(s, SW - 95, 702, "Submit", 18, (130, 136, 148), F5, sc=sc)
    # 4 no proof
    text(s, 36, 780, "Testimonials", 28, (90, 96, 108), F6, "lm", sc=sc)
    rr(s, (36, 802, SW - 36, 852), 12, (248, 248, 250), (232, 234, 238), 1, sc=sc)
    text(s, SW / 2, 827, "Coming soon...", 22, (170, 176, 186), F5, sc=sc)
    # 5 buried contact
    rr(s, (0, 866, SW, SH_), 0, (243, 244, 247), sc=sc)
    text(s, SW / 2, 896, "For enquiries, fill the form on our Contact page.", 17, (160, 166, 178), F5, sc=sc)
    text(s, SW / 2, 924, "(c) 2019 Urban Bites  |  Privacy  |  Terms", 16, (176, 182, 192), F5, sc=sc)
    mask = Image.new("L", scr.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, scr.size[0], scr.size[1]], 54 * sc, fill=255)
    im.paste(scr, (22 * sc, 22 * sc), mask)
    return im.resize((PW, PH), Image.LANCZOS)


# ----------------------------------------------------------------------------------------------- overlays

def frame_box(key):
    x0, y0, x1, y1 = BOX[key]
    return SX + x0, SY + y0, SX + x1, SY + y1


def spotlight(fr, key, k):
    """Dim the phone except the mistake region; draw an animated red outline + number badge."""
    if k <= 0:
        return
    x0, y0, x1, y1 = frame_box(key)
    pad = 10
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    dim = Image.new("RGBA", (W, H), (10, 18, 30, int(120 * ease_out(k))))
    hole = Image.new("L", (W, H), 255)
    ImageDraw.Draw(hole).rounded_rectangle([x0, y0, x1, y1], 18, fill=0)
    clip = Image.new("L", (W, H), 0)
    ImageDraw.Draw(clip).rounded_rectangle([PX + 22, PY + 22, PX + PW - 22, PY + PH - 22], 50, fill=255)
    a = np.minimum(np.asarray(hole, np.float32), np.asarray(clip, np.float32)) / 255 * dim.getchannel("A").getpixel((0, 0))
    dim.putalpha(Image.fromarray(a.astype(np.uint8)))
    fr.alpha_composite(dim)
    # outline grows around the box
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    p = ease_io(k / 0.8) if k < 0.8 else 1
    per = 2 * ((x1 - x0) + (y1 - y0))
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    L = per * p
    path = [pts[0]]
    acc = 0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        seg = math.hypot(bx - ax, by - ay)
        if acc + seg >= L:
            f = (L - acc) / seg
            path.append((ax + (bx - ax) * f, ay + (by - ay) * f))
            break
        path.append((bx, by))
        acc += seg
    d.line([(x * S, y * S) for x, y in path], fill=RED, width=7 * S, joint="curve")
    for x, y in (path[0], path[-1]):
        d.ellipse([(x - 3.5) * S, (y - 3.5) * S, (x + 3.5) * S, (y + 3.5) * S], fill=RED)
    fr.alpha_composite(big.resize((W, H), Image.LANCZOS))


def badge_num(fr, key, n, k):
    if k <= 0:
        return
    x0, y0, x1, y1 = frame_box(key)
    cx, cy = x1 + 4, y0 - 6
    r = 30 * ease_back(k / 0.5)
    big = Image.new("RGBA", (200 * S, 200 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = 100
    d.ellipse([(c - r) * S, (c - r) * S, (c + r) * S, (c + r) * S], fill=RED, outline=WHITE, width=5 * S)
    if r > 10:
        text(d, c, c + 1, str(n), r * 1.1, WHITE, F8, sc=S)
    sm = big.resize((200, 200), Image.LANCZOS)
    fr.alpha_composite(sm, (int(cx - 100), int(cy - 100)))


def score_dots(d, cy, found, t_last, t):
    for i in range(5):
        cx = W / 2 + (i - 2) * 56
        on = i < found
        k = clamp((t - t_last) / 0.3) if i == found - 1 else 1
        r = 17 * (ease_back(k) if on and i == found - 1 else 1)
        if on:
            d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=RED)
        else:
            d.ellipse([(cx - 15) * S, (cy - 15) * S, (cx + 15) * S, (cy + 15) * S], outline=(200, 208, 220),
                      width=4 * S)


# ----------------------------------------------------------------------------------------------- text blocks

def wordmark(d, cx, cy, size, sc):
    """Text wordmark (logo file not available in this session): Tech in blue, Webbed in ink,
    the W in the brand's yellow-orange-red."""
    a, b, c = "Tech ", "W", "ebbed"
    wa, wb, wc = tw(a, size, F8), tw(b, size, F8), tw(c, size, F8)
    x = cx - (wa + wb + wc) / 2
    text(d, x, cy, a, size, BLUE, F8, "lm", sc)
    # W split into three brand colours (layered with clipping)
    text(d, x + wa, cy, b, size, ORA, F8, "lm", sc)
    text(d, x + wa + wb, cy, c, size, INK, F8, "lm", sc)
    return x + wa, wb


def draw_top(fr, t):
    big = Image.new("RGBA", (W * S, 640 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if t < T_REVEAL - 0.25:
        k = ease_out(t / 0.35)
        out = clamp((t - (T_REVEAL - 0.5)) / 0.25)
        y_off = 30 * (1 - k) - 40 * out
        col = tuple(int(c) for c in INK)
        text(d, W / 2, 196 + y_off, "This website is", 74, col, F8, sc=S)
        text(d, W / 2, 284 + y_off, "losing customers.", 74, RED, F8, sc=S)
        uk = ease_out((t - 0.45) / 0.4)
        if uk > 0:
            w = tw("losing customers.", 74, F8)
            rr(d, (W / 2 - w / 2, 332 + y_off, W / 2 - w / 2 + w * uk, 342 + y_off), 5, YEL, sc=S)
        pk = ease_back((t - T_HOOK2) / 0.35)
        if pk > 0:
            label = "Can you spot all 5 mistakes?"
            pw = tw(label, 42, F7) + 80
            rr(d, (W / 2 - pw / 2 * pk, 382, W / 2 + pw / 2 * pk, 460), 39, INK, sc=S)
            if pk > 0.85:
                text(d, W / 2, 421, label, 42, WHITE, F7, sc=S)
        if t >= T_TIMER:
            q = t - T_TIMER
            rem = max(0, 5 - int(q))
            tk = ease_back(q / 0.3)
            text(d, W / 2, 516, "Pause and look closely.  Most people find only 2.", 30 * (0.8 + 0.2 * tk), MUTED,
                 F6, sc=S)
    else:
        q = t - T_REVEAL
        i = min(4, int(q / STEP))
        if t < T_ASK:
            lq = q - i * STEP
            k = ease_out(lq / 0.3)
            title, fix, _ = MISTAKES[i]
            yo = 24 * (1 - k)
            text(d, W / 2, 160 + yo, f"MISTAKE {i + 1} / 5", 34, RED, F7, sc=S)
            text(d, W / 2, 234 + yo, title, 64, INK, F8, sc=S)
            fk = ease_out((lq - 0.45) / 0.3)
            if fk > 0:
                pw = tw(fix, 36, F6) + 120
                rr(d, (W / 2 - pw / 2, 300, W / 2 + pw / 2, 374), 37, (230, 246, 236), sc=S)
                d.ellipse([(W / 2 - pw / 2 + 22) * S, 316 * S, (W / 2 - pw / 2 + 64) * S, 358 * S], fill=GREEN)
                cx = W / 2 - pw / 2 + 43
                d.line([((cx - 10) * S, 337 * S), ((cx - 3) * S, 345 * S), ((cx + 11) * S, 328 * S)], fill=WHITE,
                       width=5 * S)
                text(d, W / 2 + 22, 337, fix, 36, (20, 110, 60), F6, sc=S)
            score_dots(d, 432, i + 1, T_REVEAL + i * STEP, t)
            text(d, W / 2, 490, "How many did you get?", 28, MUTED, F6, sc=S)
    fr.alpha_composite(big.resize((W, 640), Image.LANCZOS))


def draw_timer(fr, t):
    if not (T_TIMER <= t < T_REVEAL - 0.2):
        return
    q = t - T_TIMER
    cx, cy, r = PX + PW - 10, PY + 40, 64
    k = ease_back(q / 0.35)
    out = 1 - clamp((t - (T_REVEAL - 0.45)) / 0.25)
    big = Image.new("RGBA", (300 * S, 300 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = 150
    rk = r * k
    d.ellipse([(c - rk) * S, (c - rk) * S, (c + rk) * S, (c + rk) * S], fill=WHITE, outline=LINE, width=4 * S)
    frac = clamp(q / 5)
    if rk > 12:
        d.arc([(c - rk + 8) * S, (c - rk + 8) * S, (c + rk - 8) * S, (c + rk - 8) * S], -90, -90 + 360 * (1 - frac),
              fill=ORA, width=10 * S)
    num = max(1, 5 - int(q)) if q < 5 else 0
    pulse = 1 + 0.15 * math.exp(-((q % 1) * 8))
    if rk > 20:
        text(d, c, c + 2, str(num) if q < 5 else "GO", 54 * pulse * k, INK, F8, sc=S)
    im = big.resize((300, 300), Image.LANCZOS)
    if out < 1:
        a = np.asarray(im.getchannel("A"), np.float32) * out
        im.putalpha(Image.fromarray(a.astype(np.uint8)))
    shadow(fr, (cx - rk, cy - rk, cx + rk, cy + rk), rk, 16, int(50 * out), 8)
    fr.alpha_composite(im, (int(cx - 150), int(cy - 150)))


def draw_ask(fr, t):
    """How many did you find? + comment / share prompts (over a soft white panel)."""
    q = t - T_ASK
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    k = ease_out(q / 0.35)
    text(d, W / 2, 290 + 30 * (1 - k), "How many did", 82, INK, F8, sc=S)
    text(d, W / 2, 392 + 30 * (1 - k), "you find?", 82, BLUE, F8, sc=S)
    score_dots(d, 510, 5, -10, t)
    rows = [("Comment your score below", "0 to 5. Be honest.", YEL, INK),
            ("Send this to someone", "whose website needs this", BLUE, WHITE)]
    for j, (a, b, bg, fg) in enumerate(rows):
        kk = ease_back((q - 0.5 - j * 0.35) / 0.35)
        if kk <= 0:
            continue
        y0 = 640 + j * 200
        w = 820 * min(1, kk)
        rr(d, (W / 2 - w / 2, y0, W / 2 + w / 2, y0 + 160), 40, bg, sc=S)
        if kk > 0.85:
            text(d, W / 2, y0 + 58, a, 46, fg, F8, sc=S)
            text(d, W / 2, y0 + 112, b, 32, fg, F6, sc=S)
    fr.alpha_composite(big.resize((W, H), Image.LANCZOS))


def draw_end(fr, t):
    q = t - T_END
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    k = ease_out(q / 0.4)
    cw, ch = 900, 1020
    x0, y0 = W / 2 - cw / 2, 420 + 40 * (1 - k)
    rr(d, (x0, y0, x0 + cw, y0 + ch), 48, WHITE, sc=S)
    for i, col in enumerate((BLUE, YEL, ORA, RED)):
        rr(d, (W / 2 - 118 + i * 60, y0 + 70, W / 2 - 72 + i * 60, y0 + 82), 6, col, sc=S)
    wordmark(d, W / 2, y0 + 190, 104, S)
    text(d, W / 2, y0 + 290, "Websites that turn visitors into customers", 34, MUTED, F6, sc=S)
    chips = ["Website Design", "SEO", "Google Ads", "Meta Ads", "Branding"]
    x, y = x0 + 70, y0 + 370
    rows, cur = [], []
    for c in chips:
        cwid = tw(c, 30, F6) + 56
        if sum(tw(z, 30, F6) + 56 + 16 for z in cur) + cwid > cw - 140:
            rows.append(cur)
            cur = []
        cur.append(c)
    rows.append(cur)
    for ri, row in enumerate(rows):
        rw = sum(tw(z, 30, F6) + 56 for z in row) + 16 * (len(row) - 1)
        x = W / 2 - rw / 2
        for ci, c in enumerate(row):
            kk = ease_back((q - 0.3 - (ri * 3 + ci) * 0.07) / 0.3)
            cwid = tw(c, 30, F6) + 56
            if kk > 0:
                rr(d, (x, y + ri * 86, x + cwid * min(1, kk), y + ri * 86 + 66), 33, (236, 245, 252), sc=S)
                if kk > 0.85:
                    text(d, x + cwid / 2, y + ri * 86 + 33, c, 30, BLUE_D, F6, sc=S)
            x += cwid + 16
    ck = ease_back((q - 0.8) / 0.35)
    if ck > 0:
        pulse = 1 + 0.025 * math.sin(max(0, q - 1.2) * 6)
        bw, bh = 780 * min(1, ck) * pulse, 190 * pulse
        cy = y0 + 720
        rr(d, (W / 2 - bw / 2, cy - bh / 2, W / 2 + bw / 2, cy + bh / 2), 50, YEL, sc=S)
        if ck > 0.85:
            text(d, W / 2, cy - 34, 'DM  "AUDIT"', 62, INK, F8, sc=S)
            text(d, W / 2, cy + 40, "for a free website check", 34, INK, F6, sc=S)
    text(d, W / 2, y0 + 920, "techwebbed.com", 44, INK, F7, sc=S)
    im = big.resize((W, H), Image.LANCZOS)
    shadow(fr, (x0, y0, x0 + cw, y0 + ch), 48, 30, int(70 * k), 18)
    fr.alpha_composite(im)


# ----------------------------------------------------------------------------------------------- frame

BGI = None
PHONE = None


def setup():
    global BGI, PHONE
    BGI = make_bg()
    PHONE = make_phone()


def render(n):
    t = n / FPS
    fr = BGI.copy()
    # phone (slides up in the first 0.5 s; gentle float; drops away for the ask/end)
    pk = ease_out(t / 0.5)
    gone = ease_io((t - (T_ASK - 0.1)) / 0.45)
    dy = int(80 * (1 - pk) + 1300 * gone + 6 * math.sin(t * 1.4))
    if gone < 1:
        shadow(fr, (PX, PY + dy, PX + PW, PY + PH + dy), 70, 34, 90, 26)
        fr.alpha_composite(PHONE, (PX, PY + dy))
        if T_REVEAL <= t < T_ASK:
            q = t - T_REVEAL
            i = int(q / STEP)
            lq = q - i * STEP
            key = MISTAKES[i][2]
            spotlight(fr, key, lq / 0.5)
            badge_num(fr, key, i + 1, (lq - 0.15) / 0.4)
    if t < T_ASK:
        draw_top(fr, t)
        draw_timer(fr, t)
    elif t < T_END:
        draw_ask(fr, t)
    else:
        a = t - T_END
        if a < 0.3:
            draw_ask(fr, t)
        draw_end(fr, t)
    return fr.convert("RGB").tobytes()


def sfx_events():
    ev = [{"kind": "pop", "t": 0.05}, {"kind": "pop", "t": T_HOOK2}]
    ev += [{"kind": "tick", "t": T_TIMER + s} for s in range(5)]
    for i in range(5):
        ev.append({"kind": "mark", "t": T_REVEAL + i * STEP + 0.05})
        ev.append({"kind": "pop", "t": T_REVEAL + i * STEP + 0.5})
    ev += [{"kind": "pop", "t": T_ASK + 0.5}, {"kind": "pop", "t": T_ASK + 0.85}, {"kind": "ding", "t": T_END + 0.85}]
    return ev


def main():
    setup()
    os.makedirs(OUT, exist_ok=True)
    if "--preview" in sys.argv:
        ts = [float(x) for x in sys.argv[sys.argv.index("--preview") + 1:]] or \
             [0.6, 2.0, 4.5, T_REVEAL + 1.4, T_REVEAL + STEP * 2 + 1.4, T_REVEAL + STEP * 4 + 1.4, T_ASK + 2,
              T_END + 2.5]
        tiles = [Image.frombytes("RGB", (W, H), render(int(t * FPS))).resize((270, 480), Image.LANCZOS) for t in ts]
        sheet = Image.new("RGB", (270 * len(tiles), 480), WHITE)
        for i, im in enumerate(tiles):
            sheet.paste(im, (i * 270, 0))
        sheet.save(os.path.join(OUT, "preview.jpg"), quality=90)
        print("preview", TOTAL)
        return
    nf = int(round(TOTAL * FPS))
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-vf",
                            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264",
                            "-preset", "medium", "-crf", "17", "-profile:v", "high", "-colorspace", "bt709",
                            "-color_primaries", "bt709", "-color_trc", "bt709",
                            os.path.join(OUT, "video.mp4")], stdin=subprocess.PIPE)
    with Pool(os.cpu_count()) as pool:
        for i, buf in enumerate(pool.imap(render, range(nf), chunksize=4)):
            enc.stdin.write(buf)
    enc.stdin.close()
    enc.wait()
    json.dump({"total": nf / FPS, "sfx": sfx_events(),
               "cues": {"timer": T_TIMER, "reveal": T_REVEAL, "step": STEP, "ask": T_ASK, "end": T_END}},
              open(os.path.join(OUT, "timeline.json"), "w"), indent=1)
    print("wrote out/video.mp4", nf, "frames")


if __name__ == "__main__":
    main()
