"""Tech Webbed - "This Video Is Losing You" Reel.

Clean UI-style motion graphics: a live VIEWERS LEFT counter + real-time timer
run through the whole video; scenes react to the voiceover phrase by phrase.
cairo for vector art (antialiased), PIL for type, piped to ffmpeg.
"""
import json, math, os, subprocess, sys
from functools import lru_cache
from multiprocessing import Pool

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
F = lambda n: os.path.join(HERE, "fonts", n)
P5, P6, P7, P8 = (F(f"poppins-latin-{w}-normal.woff") for w in (500, 600, 700, 800))
SERIF = F("playfair-display-latin-700-italic.woff")

def hx(h, a=1.0):
    h = h.lstrip("#"); return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)
def rgb(h): h = h.lstrip("#"); return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

BG = hx("#F5F7FB"); INK = hx("#0E1726"); MUTED = hx("#6B7280"); LINE = hx("#E3E8F0")
BLUE = hx("#0096E6"); BLUE_D = hx("#0074B8"); RED = hx("#E31E24"); GREEN = hx("#12B76A")
YEL = hx("#FDC52F"); ORA = hx("#F7941E"); WHITE = hx("#FFFFFF")

# ------------------------------------------------------------------ voiceover segments -> words
SEG_TEXT = [
    "You're about to *scroll.*", "WAIT.", "You *stayed.*", "Because something changed.",
    "That's the whole *game.*", "Every second, people decide:", "*stay*", "or *leave.*",
    "Your website gets *3 seconds.*", "Slow loading?", "*GONE.*", "A headline that says nothing?", "*GONE.*",
    "No clear button?", "*GONE.*", "And your *ads* have it worse.", "*One second.*",
    "In a feed full of videos exactly like *this one.*", "So here's what we *build* instead.",
    "Ads that stop", "*the thumb.*", "A website that answers *\"why you?\"* in 3 seconds.",
    "A chatbot that replies at *midnight,*", "so nobody leaves *unanswered.*", "You just watched an ad.",
    "*All of it.*", "And you didn't *leave.*", "Imagine your *customers* doing the same.", "Comment *STAY*",
    "and we'll show you where your website loses people.", "Go on.", "*Scroll.*",
]
# caption groups (segment indices shown together) and the scene each group drives
GROUPS = [[0], [1], [2, 3], [4], [5, 6, 7], [8], [9, 10], [11, 12], [13, 14], [15], [16, 17], [18],
          [19, 20], [21], [22, 23], [24, 25, 26], [27], [28, 29], [30, 31]]
EMPH_COL = {"scroll.": RED, "stayed.": GREEN, "stay": GREEN, "leave.": RED, "GONE.": RED, "game.": BLUE}

def detect_segments():
    p = os.path.join(HERE, "timeline.json")
    if os.path.exists(p): return json.load(open(p))
    from scipy.io import wavfile
    sr, x = wavfile.read(os.path.join(HERE, "out", "vo.wav")); x = x.astype(float)
    hop = sr // 100
    e = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x) - hop, hop)])
    sp = 20 * np.log10(e / e.max() + 1e-9) > -40
    runs, i = [], 0
    while i < len(sp):
        if sp[i]:
            j = i
            while j < len(sp) and sp[j]: j += 1
            runs.append([i, j]); i = j
        else: i += 1
    m = [runs[0][:]]
    for a, b in runs[1:]:
        if a - m[-1][1] < 10: m[-1][1] = b
        else: m.append([a, b])
    m = [[a / 100, b / 100] for a, b in m if b - a > 8]
    assert len(m) == len(SEG_TEXT), len(m)
    words = []
    for si, ((s0, s1), txt) in enumerate(zip(m, SEG_TEXT)):
        toks = txt.split(); wts = [len(tk.strip('*".,?:')) + 2.5 for tk in toks]; tot = sum(wts); t = s0
        for tk, wt in zip(toks, wts):
            d = (s1 - s0) * wt / tot; words.append({"seg": si, "w": tk, "s": round(t, 3), "e": round(t + d, 3)}); t += d
    tl = {"segs": m, "words": words}
    json.dump(tl, open(p, "w"), indent=1)
    return tl

TL = detect_segments()
SEGS = TL["segs"]; WORDS = TL["words"]
def seg_s(i): return SEGS[i][0]
def seg_e(i): return SEGS[i][1]
G_START = [max(0.0, seg_s(g[0]) - 0.12) for g in GROUPS]; G_START[0] = 0.0
VO_END = seg_e(len(SEGS) - 1)
LOOP_TAIL = 0.4
TOTAL = VO_END + 0.25 + LOOP_TAIL

def group_at(t):
    gi = 0
    for i, s in enumerate(G_START):
        if t >= s: gi = i
    return gi

# ------------------------------------------------------------------ easing
def cl(x): return min(1.0, max(0.0, x))
def ease(x): x = cl(x); return x * x * (3 - 2 * x)
def eout(x): x = cl(x); return 1 - (1 - x) ** 3
def eio(x): x = cl(x); return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def back(x, c=1.6): x = cl(x); return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, x): return a + (b - a) * x

# ------------------------------------------------------------------ counter keyframes (VIEWERS LEFT %)
def counter_keys():
    k = [(0, 0), (seg_e(0), 38), (seg_s(1), 38), (seg_s(2) + 0.1, 38), (seg_e(3), 12), (seg_s(10), 12),
         (seg_s(10) + 0.35, 34), (seg_s(12), 34), (seg_s(12) + 0.35, 51), (seg_s(14), 51), (seg_s(14) + 0.35, 67),
         (seg_s(16), 67), (seg_e(17), 84), (seg_s(19), 84), (seg_e(20), 58), (seg_e(21), 33), (seg_e(23), 10),
         (seg_e(24) - 0.2, 0), (TOTAL + 1, 0)]
    return k
CK = counter_keys()
def counter(t):
    for (t0, v0), (t1, v1) in zip(CK[:-1], CK[1:]):
        if t0 <= t <= t1:
            return lerp(v0, v1, eio((t - t0) / max(t1 - t0, 1e-6))), (1 if v1 > v0 else (-1 if v1 < v0 else 0))
    return 0, 0

# ------------------------------------------------------------------ drawing helpers
def rr(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()

def shadow(c, x, y, w, h, r, a=0.10, spread=18, dy=14):
    for i in range(6):
        k = i / 5; c.set_source_rgba(0.05, 0.09, 0.16, a * (1 - k) * 0.35)
        rr(c, x - spread * k, y - spread * k + dy, w + 2 * spread * k, h + 2 * spread * k, r + spread * k); c.fill()

def card(c, x, y, w, h, r=28, fill=WHITE, sh=True, a=1.0):
    if sh: shadow(c, x, y, w, h, r, 0.10 * a)
    c.set_source_rgba(fill[0], fill[1], fill[2], fill[3] * a); rr(c, x, y, w, h, r); c.fill()

@lru_cache(maxsize=4096)
def timg(text, font, size, col, tracking=0):
    f = ImageFont.truetype(font, size)
    if tracking:
        widths = [f.getlength(ch) + tracking for ch in text]; tw = int(sum(widths)) + 8
        l, t_, r_, b_ = f.getbbox("Ag" + text)
        im = Image.new("RGBA", (tw, b_ - t_ + 12), (0, 0, 0, 0)); d = ImageDraw.Draw(im); x = 4
        for ch, wd in zip(text, widths): d.text((x, 4 - t_), ch, font=f, fill=col); x += wd
    else:
        l, t_, r_, b_ = f.getbbox(text); asc, desc = f.getmetrics()
        im = Image.new("RGBA", (r_ - l + 10, asc + desc + 10), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((5 - l, 5), text, font=f, fill=col)
    arr = np.array(im).astype(np.float32); bgra = arr[..., [2, 1, 0, 3]]; bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

def text(c, s, font, size, col, x, y, anchor="mm", a=1.0, scale=1.0, tracking=0):
    surf, w, h = timg(s, font, size, rgb_t(col), tracking)
    c.save(); c.translate(x, y); c.scale(scale, scale)
    ox = {"l": 0, "m": -w / 2, "r": -w}[anchor[0]]; oy = {"t": 0, "m": -h / 2, "b": -h}[anchor[1]]
    c.set_source_surface(surf, ox, oy); c.paint_with_alpha(a); c.restore()
    return w * scale

def text_w(s, font, size, tracking=0): return timg(s, font, size, (0, 0, 0), tracking)[1]
def rgb_t(col): return tuple(int(v * 255) for v in col[:3])

# ------------------------------------------------------------------ background + HUD
def background(c, t):
    c.set_source_rgba(*BG); c.paint()
    # soft dot grid drifting slowly
    off = (t * 6) % 54
    c.set_source_rgba(0.55, 0.62, 0.72, 0.18)
    for yy in range(-54, H + 54, 54):
        for xx in range(0, W + 54, 54):
            c.arc(xx + (27 if (yy // 54) % 2 else 0), yy + off, 2.2, 0, 2 * math.pi); c.fill()
    # brand glow blobs
    for (cx, cy, r, col) in ((140, 760, 420, BLUE), (980, 1400, 460, ORA)):
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, r); g.add_color_stop_rgba(0, col[0], col[1], col[2], 0.07); g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
        c.set_source(g); c.arc(cx, cy, r, 0, 2 * math.pi); c.fill()

def hud(c, t, a=1.0):
    v, d = counter(t)
    x, y, w, h = 80, 186, 920, 150
    card(c, x, y, w, h, 34, a=a)
    col = RED if d > 0 else (GREEN if d < 0 or v < 0.5 else (ORA if 1.4 < t < 2.6 else RED))
    if v < 0.5 and t > 30: col = GREEN
    text(c, "VIEWERS LEFT", P6, 26, MUTED, x + 46, y + 42, "lm", a, tracking=3)
    pulse = 1 + 0.06 * math.sin(t * 18) if d > 0 else 1.0
    text(c, f"{int(round(v))}%", P8, 74, col, x + 44, y + 98, "lm", a, scale=pulse)
    # arrow indicator
    ax, ay = x + 44 + text_w(f"{int(round(v))}%", P8, 74) * pulse + 14, y + 98
    if d != 0:
        c.set_source_rgba(col[0], col[1], col[2], a); c.move_to(ax, ay + (10 if d > 0 else -10)); c.line_to(ax + 26, ay + (10 if d > 0 else -10)); c.line_to(ax + 13, ay + (-12 if d > 0 else 12)); c.close_path(); c.fill()
    # live timer
    secs = int(t)
    blink = 0.55 + 0.45 * (1 if int(t * 2) % 2 == 0 else 0)
    c.set_source_rgba(RED[0], RED[1], RED[2], a * blink); c.arc(x + w - 250, y + 44, 9, 0, 2 * math.pi); c.fill()
    text(c, "LIVE", P7, 26, RED, x + w - 230, y + 44, "lm", a, tracking=3)
    text(c, f"00:{secs:02d}", P8, 66, INK, x + w - 44, y + 98, "rm", a)
    # bar
    bx, by, bw = x + 44, y + h - 22, w - 88
    c.set_source_rgba(*LINE[:3], a); rr(c, bx, by, bw, 8, 4); c.fill()
    c.set_source_rgba(col[0], col[1], col[2], a); rr(c, bx, by, max(8, bw * v / 100), 8, 4); c.fill()

# ------------------------------------------------------------------ captions
def caption(c, t, gi):
    segs = GROUPS[gi]
    if gi == 1: return
    ws = [w for w in WORDS if w["seg"] in segs]
    toks = []
    for w in ws:
        raw = w["w"]; em = raw.startswith("*") or raw.endswith("*")
        toks.append((raw.replace("*", ""), em, w["s"]))
    # emphasis spans: words between *...*
    inside = False; fixed = []
    for w in ws:
        raw = w["w"]; em = inside or raw.startswith("*")
        if raw.startswith("*"): inside = True
        if raw.endswith("*"): inside = False
        fixed.append((raw.replace("*", ""), em, w["s"]))
    size, esize = 62, 66
    lines, cur, cw = [], [], 0
    for tok in fixed:
        wd = text_w(tok[0], P8 if tok[1] else P7, esize if tok[1] else size) - 10 + 20
        if cur and cw + wd > 930: lines.append((cur, cw)); cur, cw = [], 0
        cur.append((tok, wd)); cw += wd
    if cur: lines.append((cur, cw))
    y = 430 if len(lines) <= 2 else 405
    for ln, lw in lines:
        x = (W - lw) / 2
        for (s, em, st), wd in ln:
            k = eout((t - st + 0.05) / 0.16)
            if k > 0:
                colr = INK
                if em:
                    colr = EMPH_COL.get(s, BLUE)
                if gi == 11:
                    colr = YEL if em else WHITE
                text(c, s, P8 if em else P7, esize if em else size, colr, x, y + (1 - k) * 22, "lm", k)
            x += wd
        y += 84

# ------------------------------------------------------------------ props
def pointer(c, x, y, a=1.0, press=0.0, trail=0.0):
    if trail > 0:
        g = cairo.LinearGradient(x, y, x, y + 320 * trail)
        g.add_color_stop_rgba(0, BLUE[0], BLUE[1], BLUE[2], 0.35 * a); g.add_color_stop_rgba(1, BLUE[0], BLUE[1], BLUE[2], 0)
        c.set_source(g); rr(c, x - 34, y, 68, 320 * trail, 34); c.fill()
    r = 46 * (1 - 0.15 * press)
    c.set_source_rgba(0, 0, 0, 0.12 * a); c.arc(x + 4, y + 8, r, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, 0.95 * a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(BLUE[0], BLUE[1], BLUE[2], a); c.set_line_width(7); c.arc(x, y, r, 0, 2 * math.pi); c.stroke()
    c.set_source_rgba(BLUE[0], BLUE[1], BLUE[2], 0.25 * a); c.arc(x, y, r * 0.45, 0, 2 * math.pi); c.fill()

def ripple(c, x, y, k, col=BLUE):
    if 0 < k < 1:
        c.set_source_rgba(col[0], col[1], col[2], 0.5 * (1 - k)); c.set_line_width(6); c.arc(x, y, 40 + 140 * k, 0, 2 * math.pi); c.stroke()

PAL = [("#0096E6", "#5AC8FA"), ("#F7941E", "#FDC52F"), ("#E31E24", "#F7941E"), ("#12B76A", "#7DDBA9"), ("#6C5CE7", "#A29BFE"), ("#0E1726", "#3B4A63")]
def feed_card(c, x, y, w, h, idx, a=1.0, meta=False, label=None):
    c0, c1 = PAL[idx % len(PAL)]
    shadow(c, x, y, w, h, 34, 0.12 * a)
    g = cairo.LinearGradient(x, y, x + w, y + h); g.add_color_stop_rgba(0, *hx(c0)[:3], a); g.add_color_stop_rgba(1, *hx(c1)[:3], a)
    c.set_source(g); rr(c, x, y, w, h, 34); c.fill()
    c.save(); rr(c, x, y, w, h, 34); c.clip()
    # abstract content shapes
    r = np.random.default_rng(abs(idx) * 7 + 3)
    for k in range(3):
        cx, cy, rad = x + r.uniform(0.1, 0.9) * w, y + r.uniform(0.15, 0.7) * h, r.uniform(0.12, 0.3) * w
        c.set_source_rgba(1, 1, 1, 0.13 * a); c.arc(cx, cy, rad, 0, 2 * math.pi); c.fill()
    c.restore()
    if meta:  # a tiny copy of this video's HUD
        card(c, x + 30, y + 40, w - 60, 90, 18, a=a)
        text(c, "VIEWERS LEFT", P6, 15, MUTED, x + 54, y + 66, "lm", a, tracking=2)
        text(c, "84%", P8, 40, RED, x + 52, y + 104, "lm", a)
        text(c, "00:23", P8, 36, INK, x + w - 54, y + 98, "rm", a)
    else:
        c.set_source_rgba(1, 1, 1, 0.9 * a); c.move_to(x + w / 2 - 26, y + h * 0.42 - 34); c.line_to(x + w / 2 + 36, y + h * 0.42); c.line_to(x + w / 2 - 26, y + h * 0.42 + 34); c.close_path(); c.fill()
    # avatar + lines
    c.set_source_rgba(1, 1, 1, 0.95 * a); c.arc(x + 58, y + h - 96, 24, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, 0.85 * a); rr(c, x + 96, y + h - 110, w * 0.42, 14, 7); c.fill()
    c.set_source_rgba(1, 1, 1, 0.55 * a); rr(c, x + 40, y + h - 56, w * 0.62, 12, 6); c.fill()
    if label:
        lw = text_w(label, P7, 24) + 30
        c.set_source_rgba(1, 1, 1, 0.95 * a); rr(c, x + 26, y + 26, lw, 44, 22); c.fill()
        text(c, label, P7, 24, INK, x + 26 + lw / 2, y + 48, "mm", a)

def feed(c, t_scroll, a=1.0, cx=540, top=630, w=620, h=820, meta_at=None, speed=1.0, start_idx=0):
    """vertical feed of cards; t_scroll in cards."""
    gap = 40; step = h + gap
    c.save(); rr(c, cx - w / 2 - 6, top - 6, w + 12, h + 12, 40); c.clip()
    pos = t_scroll * step
    first = int(pos // step)
    for k in range(first - 1, first + 3):
        y = top + k * step - pos
        idx = k + start_idx
        feed_card(c, cx - w / 2, y, w, h, idx, a, meta=(meta_at is not None and idx == meta_at))
    c.restore()

def person(c, x, y, s, col, a=1.0):
    c.set_source_rgba(col[0], col[1], col[2], a)
    c.arc(x, y - 30 * s, 17 * s, 0, 2 * math.pi); c.fill()
    c.new_sub_path(); c.arc(x, y + 22 * s, 28 * s, math.pi, 2 * math.pi); c.line_to(x + 28 * s, y + 26 * s); c.line_to(x - 28 * s, y + 26 * s); c.close_path(); c.fill()

def browser(c, x, y, w, h, a=1.0, url="yourbusiness.com"):
    card(c, x, y, w, h, 30, a=a)
    c.set_source_rgba(*hx("#EEF2F7")[:3], a); c.save(); rr(c, x, y, w, h, 30); c.clip(); c.rectangle(x, y, w, 70); c.fill(); c.restore()
    for i, col in enumerate((RED, YEL, GREEN)):
        c.set_source_rgba(col[0], col[1], col[2], a); c.arc(x + 40 + i * 30, y + 35, 9, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, a); rr(c, x + 150, y + 16, w - 190, 38, 19); c.fill()
    text(c, url, P6, 22, MUTED, x + 175, y + 35, "lm", a)

def stamp(c, x, y, k, label="GONE", col=RED, rot=-0.18):
    if k <= 0: return
    sc = lerp(1.9, 1.0, back(k / 0.6 if k < 0.6 else 1)) ; al = cl(k * 3)
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(sc, sc)
    tw = text_w(label, P8, 96, tracking=6) + 50
    c.set_source_rgba(1, 1, 1, 0.85 * al); rr(c, -tw / 2, -70, tw, 140, 22); c.fill()
    c.set_source_rgba(col[0], col[1], col[2], al); c.set_line_width(10); rr(c, -tw / 2, -70, tw, 140, 22); c.stroke()
    text(c, label, P8, 96, col, 0, 4, "mm", al, tracking=6)
    c.restore()

def fly_chip(c, k, sx, sy, label="-1 visitor", col=RED):
    if not 0 < k < 1: return
    tx, ty = 230, 284
    x = lerp(sx, tx, eio(k)); y = lerp(sy, ty, eio(k)) - math.sin(k * math.pi) * 140
    a = 1 if k < 0.8 else (1 - k) / 0.2
    tw = text_w(label, P7, 26) + 34
    c.set_source_rgba(col[0], col[1], col[2], a); rr(c, x - tw / 2, y - 24, tw, 48, 24); c.fill()
    text(c, label, P7, 26, WHITE, x, y, "mm", a)

def label_chip(c, x, y, s, k, col=BLUE, icon=None):
    if k <= 0: return
    sc = back(k)
    tw = text_w(s, P8, 34) + 70
    c.save(); c.translate(x, y); c.scale(sc, sc)
    shadow(c, -tw / 2, -36, tw, 72, 36, 0.10)
    c.set_source_rgba(*col); rr(c, -tw / 2, -36, tw, 72, 36); c.fill()
    text(c, s, P8, 34, WHITE, 0, 0, "mm")
    c.restore()

def phone(c, cx, cy, w, h, a=1.0):
    shadow(c, cx - w / 2, cy - h / 2, w, h, 64, 0.16 * a)
    c.set_source_rgba(*INK[:3], a); rr(c, cx - w / 2, cy - h / 2, w, h, 64); c.fill()
    c.set_source_rgba(*hx("#FBFCFE")[:3], a); rr(c, cx - w / 2 + 16, cy - h / 2 + 16, w - 32, h - 32, 50); c.fill()
    c.set_source_rgba(*INK[:3], a); rr(c, cx - 70, cy - h / 2 + 30, 140, 32, 16); c.fill()

def bubble(c, x, y, lines, k, mine=False, w=420):
    if k <= 0: return
    a = cl(k * 2); dy = (1 - eout(k)) * 30
    h = 34 + 44 * len(lines)
    bx = x - w if mine else x
    col = hx("#E9EDF3") if mine else BLUE
    c.set_source_rgba(col[0], col[1], col[2], a); rr(c, bx, y + dy, w, h, 30); c.fill()
    for i, ln in enumerate(lines):
        text(c, ln, P6, 30, INK if mine else WHITE, bx + 28, y + dy + 38 + i * 44, "lm", a)

def confetti(c, k, cx=540, cy=1000):
    if not 0 < k < 1.6: return
    r = np.random.default_rng(42)
    cols = [BLUE, YEL, ORA, RED, GREEN]
    for i in range(110):
        ang = r.uniform(-math.pi, 0); sp = r.uniform(500, 1300)
        vx, vy = math.cos(ang) * sp * 0.8, math.sin(ang) * sp
        tt = k
        x = cx + vx * tt; y = cy + vy * tt + 900 * tt * tt
        a = cl(1.6 - k)
        col = cols[i % 5]; c.save(); c.translate(x, y); c.rotate(r.uniform(0, 6) + tt * r.uniform(-8, 8))
        c.set_source_rgba(col[0], col[1], col[2], a); c.rectangle(-9, -5, 18, 10); c.fill(); c.restore()

def notif(c, x, y, title, sub, col, k):
    if k <= 0: return
    a = cl(k * 2); dy = (1 - eout(k)) * -60
    card(c, x, y + dy, 820, 118, 28, a=a)
    c.set_source_rgba(col[0], col[1], col[2], a); c.arc(x + 62, y + dy + 59, 30, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, a); c.set_line_width(6); c.move_to(x + 48, y + dy + 60); c.line_to(x + 59, y + dy + 71); c.line_to(x + 78, y + dy + 48); c.stroke()
    text(c, title, P8, 34, INK, x + 116, y + dy + 42, "lm", a)
    text(c, sub, P6, 26, MUTED, x + 116, y + dy + 82, "lm", a)
    text(c, "now", P6, 24, MUTED, x + 790, y + dy + 42, "rm", a)

@lru_cache(maxsize=2)
def logo_surface(width):
    im = Image.open(os.path.join(HERE, "logo_techwebbed.png")).convert("RGBA")
    im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    arr = np.array(im).astype(np.float32); bgra = arr[..., [2, 1, 0, 3]]; bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

# ------------------------------------------------------------------ scenes
def enter(lt, d=0.28): return eout(lt / d)

def scene(c, gi, t):
    lt = t - G_START[gi]; e = enter(lt)
    c.save(); c.translate(0, (1 - e) * 70)
    a = e
    if gi == 0:
        # opening feed: cards scroll, pointer swipes up
        tt = t if gi == 0 else 0
        feed(c, tt * 1.15, 1.0)
        ph = (tt * 1.15) % 1
        pointer(c, 540, lerp(1380, 900, eio(ph)), 1, trail=eio(ph) * 0.8)
    elif gi == 2:
        tf = seg_s(1) * 1.15  # frozen where WAIT happened
        feed(c, tf, 1.0)
        # green 'stayed' badge on the frozen card
        k = back((t - seg_s(2)) / 0.4)
        if k > 0:
            c.save(); c.translate(800, 700); c.scale(k, k)
            c.set_source_rgba(*GREEN); c.arc(0, 0, 62, 0, 2 * math.pi); c.fill()
            c.set_source_rgba(1, 1, 1, 1); c.set_line_width(14); c.move_to(-26, 2); c.line_to(-6, 24); c.line_to(30, -20); c.stroke(); c.restore()
        pa = cl(1 - (t - seg_s(2)) / 0.5)
        if pa > 0: pointer(c, 540, 1180 + (1 - pa) * 200, pa)
        if t > seg_s(3):
            k2 = eout((t - seg_s(3)) / 0.4)
            label_chip(c, 540, 1480, "Something changed", k2, GREEN)
    elif gi == 3:
        # big ticking second ring
        cx, cy, R = 540, 1050, 300
        c.set_source_rgba(1, 1, 1, a); c.arc(cx, cy, R + 40, 0, 2 * math.pi); c.fill()
        for i in range(60):
            ang = -math.pi / 2 + i * math.pi / 30
            on = i <= int((t * 8) % 60)
            c.set_source_rgba(*(BLUE[:3] if on else LINE[:3]), a)
            c.save(); c.translate(cx + math.cos(ang) * R, cy + math.sin(ang) * R); c.rotate(ang)
            rr(c, -16, -5, 32, 10, 5); c.fill(); c.restore()
        text(c, "1", P8, 240, INK, cx, cy - 20, "mm", a)
        text(c, "SECOND", P7, 44, MUTED, cx, cy + 120, "mm", a, tracking=8)
    elif gi == 4:
        # crowd deciding: stay / leave
        rows, cols = 5, 6
        leave_t = seg_s(7)
        for r_ in range(rows):
            for q in range(cols):
                i = r_ * cols + q
                x = 540 + (q - (cols - 1) / 2) * 140; y = 760 + r_ * 130
                leaves = (i * 7) % 10 < 4
                k = cl((t - leave_t - (i % 6) * 0.04) / 0.5) if leaves else 0
                col = RED if (leaves and t > leave_t) else (GREEN if t > seg_s(6) and not leaves else hx("#9AA6B8"))
                person(c, x + k * (300 if q > 2 else -300), y + k * 60, 1.25, col, a * (1 - k))
        ks = eout((t - seg_s(6)) / 0.3); kl = eout((t - seg_s(7)) / 0.3)
        label_chip(c, 380, 1460, "STAY", ks, GREEN); label_chip(c, 700, 1460, "LEAVE", kl, RED)
    elif gi == 5:
        # browser + 3-second countdown ring
        browser(c, 110, 660, 860, 720, a)
        cx, cy = 540, 1030
        prog = cl((t - seg_s(8)) / 1.6)
        c.set_source_rgba(*LINE[:3], a); c.set_line_width(26); c.arc(cx, cy, 190, 0, 2 * math.pi); c.stroke()
        c.set_source_rgba(*BLUE[:3], a); c.arc(cx, cy, 190, -math.pi / 2, -math.pi / 2 + 2 * math.pi * prog); c.stroke()
        n = max(1, 3 - int(prog * 3)) if prog < 1 else 0
        text(c, str(n) if n else "0", P8, 200, INK, cx, cy - 6, "mm", a)
        text(c, "seconds", P7, 40, MUTED, cx, cy + 110, "mm", a)
    elif gi in (6, 7, 8):
        browser(c, 110, 660, 860, 720, a)
        gone_seg = {6: 10, 7: 12, 8: 14}[gi]
        if gi == 6:  # slow loading
            ang = t * 7
            c.set_source_rgba(*LINE[:3], a); c.set_line_width(18); c.arc(540, 980, 90, 0, 2 * math.pi); c.stroke()
            c.set_source_rgba(*BLUE[:3], a); c.arc(540, 980, 90, ang, ang + 1.4); c.stroke()
            prog = min(0.42, (t - G_START[gi]) * 0.18)
            c.set_source_rgba(*LINE[:3], a); rr(c, 250, 1160, 580, 22, 11); c.fill()
            c.set_source_rgba(*BLUE[:3], a); rr(c, 250, 1160, 580 * prog, 22, 11); c.fill()
            text(c, f"Loading... {int(prog * 100)}%", P6, 32, MUTED, 540, 1230, "mm", a)
        elif gi == 7:  # generic headline
            c.set_source_rgba(*hx("#E5E9F0")[:3], a); rr(c, 160, 770, 760, 300, 20); c.fill()
            c.set_source_rgba(*hx("#C9D1DD")[:3], a); c.move_to(300, 1030); c.line_to(440, 880); c.line_to(560, 1000); c.line_to(640, 930); c.line_to(780, 1030); c.close_path(); c.fill()
            c.arc(700, 860, 34, 0, 2 * math.pi); c.fill()
            text(c, "Welcome to our website", P7, 50, hx("#9AA6B8"), 540, 1140, "mm", a)
            c.set_source_rgba(*LINE[:3], a); rr(c, 260, 1200, 560, 18, 9); c.fill(); rr(c, 330, 1236, 420, 18, 9); c.fill()
        else:  # tiny hidden button
            for i in range(6):
                c.set_source_rgba(*LINE[:3], a); rr(c, 170, 790 + i * 48, 740 - (i % 3) * 120, 20, 10); c.fill()
            c.set_source_rgba(*hx("#D5DAE2")[:3], a); rr(c, 740, 1150, 120, 44, 10); c.fill()
            text(c, "submit", P5, 22, hx("#9AA6B8"), 800, 1172, "mm", a)
            k = eout((t - G_START[gi] - 0.3) / 0.5)
            if k > 0:  # magnifier on the tiny button
                c.set_source_rgba(*INK[:3], k); c.set_line_width(10); c.arc(800, 1172, 110 * k, 0, 2 * math.pi); c.stroke()
                c.move_to(800 + 78 * k, 1172 + 78 * k); c.line_to(800 + 150 * k, 1172 + 150 * k); c.set_line_width(18); c.stroke()
        kg = t - seg_s(gone_seg)
        stamp(c, 540, 1030, kg / 0.5 if kg > 0 else 0)
        for j in range(3):
            fly_chip(c, (kg - 0.15 - j * 0.12) / 0.8, 380 + j * 160, 1300)
    elif gi == 9:
        # ad in a phone: boring ad
        phone(c, 540, 1060, 520, 860, a)
        feed_card(c, 310, 690, 460, 660, 5, a, label="Sponsored")
        text(c, "We are the best!", P8, 40, WHITE, 540, 1050, "mm", a)
    elif gi == 10:
        # rapid feed flicks, last one is "this video"
        st = seg_s(16)
        sp = cl((t - st) / (seg_e(17) - st))
        prog = eio(sp) * 7.0
        meta_idx = 7
        feed(c, prog, 1.0, meta_at=meta_idx, start_idx=0)
        k = eout((t - st) / 0.3)
        label_chip(c, 540, 1500, "1 SECOND per video", k, INK)
    elif gi == 11:
        # wipe to brand blue headline + three building blocks
        k = eout(lt / 0.45)
        c.restore(); c.save()
        c.set_source_rgba(*BLUE); c.rectangle(0, H * (1 - k), W, H * k); c.fill()
        items = [("Ads", ORA), ("Website", YEL), ("Chatbot", GREEN)]
        for i, (s, col) in enumerate(items):
            ki = back((lt - 0.4 - i * 0.18) / 0.4)
            if ki <= 0: continue
            y = 840 + i * 200
            c.save(); c.translate(540, y); c.scale(ki, ki)
            c.set_source_rgba(1, 1, 1, 1); rr(c, -330, -76, 660, 152, 40); c.fill()
            c.set_source_rgba(*col); c.arc(-230, 0, 44, 0, 2 * math.pi); c.fill()
            text(c, str(i + 1), P8, 44, WHITE, -230, 2, "mm")
            text(c, s, P8, 60, INK, -150, 2, "lm")
            c.restore()
    elif gi == 12:
        # thumb stops on our ad
        st = G_START[gi]
        sp = cl((t - st) / max(seg_s(20) - st, 0.3))
        prog = eout(sp) * 2.0
        stop = t >= seg_s(20)
        top = 640
        feed(c, prog, 1.0, start_idx=1)
        cx, w, h = 540, 620, 820
        top = 630
        if stop:
            k = eout((t - seg_s(20)) / 0.35)
            c.save(); c.translate(cx, top + h / 2); c.scale(1 + 0.04 * k, 1 + 0.04 * k); c.translate(-cx, -(top + h / 2))
            g = cairo.LinearGradient(cx - w / 2, top, cx + w / 2, top + h)
            g.add_color_stop_rgba(0, *BLUE[:3], 1); g.add_color_stop_rgba(1, *hx("#5AC8FA")[:3], 1)
            c.set_source_rgba(YEL[0], YEL[1], YEL[2], 0.8 * k); c.set_line_width(14); rr(c, cx - w / 2 - 10, top - 10, w + 20, h + 20, 42); c.stroke()
            c.set_source(g); rr(c, cx - w / 2, top, w, h, 34); c.fill()
            text(c, "Sponsored", P7, 24, WHITE, cx - w / 2 + 36, top + 48, "lm", 0.9)
            text(c, "Cake for", P8, 64, WHITE, cx, top + 260, "mm")
            text(c, "tomorrow?", P8, 64, YEL, cx, top + 336, "mm")
            text(c, "Delivered by 10 AM", P6, 34, WHITE, cx, top + 420, "mm")
            c.set_source_rgba(1, 1, 1, 1); rr(c, cx - 150, top + 520, 300, 84, 42); c.fill()
            text(c, "Order now", P8, 34, BLUE_D, cx, top + 562, "mm")
            c.restore()
            pointer(c, 540, 1240, 1, press=1)
            ripple(c, 540, 1240, (t - seg_s(20)) / 0.6)
            label_chip(c, 540, 1480, "Meta Ads  ·  Google Ads", eout((t - seg_s(20) - 0.2) / 0.35), INK)
        else:
            pointer(c, 540, lerp(1380, 1240, eout(sp)), 1, trail=0.6)
    elif gi == 13:
        browser(c, 110, 660, 860, 760, a, "yourbusiness.com")
        st = seg_s(21)
        k1 = eout((t - st) / 0.35); k2 = eout((t - st - 0.4) / 0.35); k3 = back((t - st - 0.8) / 0.4); k4 = eout((t - st - 1.2) / 0.4)
        text(c, "Cakes for tomorrow,", P8, 56, INK, 540, 800 + (1 - k1) * 20, "mm", k1)
        text(c, "delivered by 10 AM.", P8, 56, BLUE, 540, 870 + (1 - k1) * 20, "mm", k1)
        text(c, "Order in 30 seconds. No calls needed.", P6, 30, MUTED, 540, 950, "mm", k2)
        if k3 > 0:
            c.save(); c.translate(540, 1060); c.scale(k3, k3)
            shadow(c, -200, -50, 400, 100, 50, 0.2)
            c.set_source_rgba(*ORA); rr(c, -200, -50, 400, 100, 50); c.fill()
            text(c, "Order now", P8, 42, WHITE, 0, 2, "mm"); c.restore()
        text(c, "★★★★★  4.9 from 1,200+ customers", P7, 30, hx("#B7791F"), 540, 1170, "mm", k4) if False else None
        if k4 > 0:
            for i in range(5):
                cx_ = 330 + i * 46; c.set_source_rgba(YEL[0], YEL[1], YEL[2], k4); star(c, cx_, 1170, 18)
            text(c, "Loved by local customers", P7, 30, INK, 580, 1172, "lm", k4)
        # 3s ring finishing with a check
        prog = cl((t - st) / 2.6)
        cx, cy = 540, 1300
        c.set_source_rgba(*LINE[:3], a); c.set_line_width(12); c.arc(cx, cy, 60, 0, 2 * math.pi); c.stroke()
        c.set_source_rgba(*GREEN[:3], a); c.arc(cx, cy, 60, -math.pi / 2, -math.pi / 2 + 2 * math.pi * prog); c.stroke()
        if prog >= 1:
            c.set_source_rgba(*GREEN); c.set_line_width(12); c.move_to(cx - 24, cy); c.line_to(cx - 6, cy + 20); c.line_to(cx + 28, cy - 20); c.stroke()
        else:
            text(c, f"{3 - int(prog * 3)}s", P8, 36, INK, cx, cy, "mm", a)
        label_chip(c, 540, 1480, "Website", eout((t - st - 1.0) / 0.35), BLUE)
    elif gi == 14:
        phone(c, 540, 1040, 600, 860, a)
        text(c, "11:58 PM", P7, 30, MUTED, 540, 720, "mm", a)
        st = seg_s(22)
        bubble(c, 840, 790, ["Do you deliver", "tomorrow?"], (t - st - 0.1) / 0.3, mine=True, w=380)
        typing = st + 0.6 < t < st + 1.2
        if typing:
            c.set_source_rgba(*BLUE); rr(c, 270, 960, 140, 70, 35); c.fill()
            for k in range(3):
                c.set_source_rgba(1, 1, 1, 0.4 + 0.6 * abs(math.sin(t * 7 + k))); c.arc(305 + k * 35, 995, 8, 0, 2 * math.pi); c.fill()
        bubble(c, 270, 960, ["Yes! Want it", "by 10 AM?"], (t - st - 1.2) / 0.3, w=330)
        bubble(c, 840, 1110, ["Yes please!"], (t - seg_s(23) - 0.3) / 0.3, mine=True, w=260)
        bubble(c, 270, 1200, ["Done. See you", "at 10."], (t - seg_s(23) - 0.9) / 0.3, w=320)
        label_chip(c, 540, 1500, "AI Chatbot", eout((t - st - 0.6) / 0.35), GREEN)
    elif gi == 15:
        # zero + confetti + watched time
        k = back((t - G_START[gi]) / 0.5)
        c.save(); c.translate(540, 980); c.scale(max(k, 0.01), max(k, 0.01))
        c.set_source_rgba(1, 1, 1, 1); c.arc(0, 0, 280, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*GREEN); c.set_line_width(22); c.arc(0, 0, 280, 0, 2 * math.pi); c.stroke()
        text(c, "0%", P8, 210, GREEN, 0, -20, "mm")
        text(c, "LEFT", P7, 48, MUTED, 0, 110, "mm", tracking=10)
        c.restore()
        kk = eout((t - seg_s(25)) / 0.4)
        if kk > 0:
            text(c, f"You watched {int(t)} seconds", P8, 50, INK, 540, 1360, "mm", kk)
        confetti(c, (t - seg_e(24) + 0.1) * 0.9)
    elif gi == 16:
        st = G_START[gi]
        k = back((t - st) / 0.4)
        c.save(); c.translate(540, 820); c.scale(max(k, .01), max(k, .01))
        shadow(c, -260, -64, 520, 128, 64, 0.2)
        c.set_source_rgba(*ORA); rr(c, -260, -64, 520, 128, 64); c.fill()
        text(c, "Book now", P8, 54, WHITE, 0, 2, "mm"); c.restore()
        tap = st + 0.35
        if t < tap + 0.3: pointer(c, 600, lerp(1100, 850, eout((t - st) / 0.35)), 1, press=1 if t > tap else 0)
        ripple(c, 600, 850, (t - tap) / 0.6, ORA)
        notes = [("New enquiry", "Do you deliver on Sunday?", GREEN), ("New booking", "Tomorrow, 10:00 AM", BLUE), ("New lead", "Wants a quote for 50 cakes", ORA)]
        for i, (a1, a2, col) in enumerate(notes):
            notif(c, 130, 980 + i * 150, a1, a2, col, (t - tap - 0.3 - i * 0.35) / 0.35)
    elif gi == 17 or gi == 18:
        # end card
        k = eout((t - G_START[17]) / 0.4)
        surf, lw, lh = logo_surface(860)
        c.set_source_surface(surf, 540 - lw / 2, 640 + (1 - k) * 30); c.paint_with_alpha(k)
        # comment box
        ky = eout((t - G_START[17] - 0.25) / 0.4)
        bx, by, bw, bh = 110, 980, 860, 130
        card(c, bx, by + (1 - ky) * 30, bw, bh, 65, a=ky)
        c.set_source_rgba(*BLUE[:3], ky); c.arc(bx + 70, by + 65 + (1 - ky) * 30, 40, 0, 2 * math.pi); c.fill()
        text(c, "T", P8, 44, WHITE, bx + 70, by + 67 + (1 - ky) * 30, "mm", ky)
        typed = "STAY"; n = int(cl((t - G_START[17] - 0.6) / 0.6) * 4)
        sx = text(c, typed[:n] if n else "Add a comment...", P8 if n else P6, 54 if n else 40, INK if n else MUTED, bx + 140, by + 66 + (1 - ky) * 30, "lm", ky)
        if n and int(t * 2) % 2 == 0:
            c.set_source_rgba(*BLUE[:3], ky); c.rectangle(bx + 146 + sx - 8, by + 36, 5, 60); c.fill()
        c.set_source_rgba(*BLUE[:3], ky); c.arc(bx + bw - 70, by + 65, 40, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(1, 1, 1, ky); c.move_to(bx + bw - 88, by + 45); c.line_to(bx + bw - 48, by + 65); c.line_to(bx + bw - 88, by + 85); c.close_path(); c.fill()
        kt = eout((t - G_START[17] - 0.9) / 0.4)
        text(c, "We'll show you where your website loses people.", P6, 32, MUTED, 540, 1170, "mm", kt)
        chips = [("Meta Ads", ORA), ("Google Ads", YEL), ("Websites", BLUE), ("AI Chatbots", GREEN)]
        for i, (s, col) in enumerate(chips):
            ki = back((t - G_START[17] - 1.1 - i * 0.1) / 0.35)
            if ki <= 0: continue
            x = 300 + (i % 2) * 480; y = 1270 + (i // 2) * 100
            c.save(); c.translate(x, y); c.scale(ki, ki)
            c.set_source_rgba(1, 1, 1, 1); rr(c, -210, -40, 420, 80, 40); c.fill()
            c.set_source_rgba(*col); c.set_line_width(5); rr(c, -210, -40, 420, 80, 40); c.stroke()
            text(c, s, P7, 34, INK, 0, 2, "mm"); c.restore()
        text(c, "techwebbed.com", P7, 40, INK, 540, 1480, "mm", kt)
        if gi == 18:
            # "Go on. Scroll." pointer swipes
            kp = cl((t - seg_s(31)) / 0.45)
            if t > seg_s(30):
                pointer(c, 900, lerp(1600, 1180, eio(kp)), cl((t - seg_s(30)) / 0.2), trail=eio(kp) * 0.8)
    c.restore()

def star(c, x, y, r):
    c.move_to(x, y - r)
    for i in range(1, 10):
        ang = -math.pi / 2 + i * math.pi / 5; rad = r if i % 2 == 0 else r * 0.45
        c.line_to(x + rad * math.cos(ang), y + rad * math.sin(ang))
    c.close_path(); c.fill()

def wait_flash(c, t):
    lt = t - G_START[1]
    c.set_source_rgba(*BLUE); c.paint()
    k = back(lt / 0.25)
    shake = math.sin(lt * 70) * 10 * cl(1 - lt / 0.3)
    text(c, "WAIT.", P8, 250, WHITE, 540 + shake, 960, "mm", 1.0, scale=lerp(1.4, 1.0, k))
    text(c, "don't scroll yet", P6, 40, hx("#D6EEFC"), 540, 1110, "mm", cl((lt - 0.2) / 0.2))

# ------------------------------------------------------------------ frame
def render_frame(f):
    t = f / FPS
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(surf)
    gi = group_at(t)
    loop_phase = t > TOTAL - LOOP_TAIL
    if gi == 1 and not loop_phase:
        wait_flash(c, t)
    else:
        background(c, t)
        # small camera shake on GONE stamps
        sh = 0
        for sgi in (10, 12, 14):
            d = t - seg_s(sgi)
            if 0 < d < 0.18: sh = math.sin(d * 90) * 8 * (1 - d / 0.18)
        c.save(); c.translate(sh, 0)
        if loop_phase:
            scene(c, 0, 0.0001)
        else:
            scene(c, gi, t)
        c.restore()
        hud(c, t if not loop_phase else 0.0)
        if loop_phase:
            pass
        else:
            caption(c, t, gi)
        if loop_phase:
            # first caption state for a seamless loop
            text(c, "You're about to", P7, 62, INK, 470, 430, "mm", cl((t - (TOTAL - LOOP_TAIL)) / 0.15))
    surf.flush()
    arr = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    return np.ascontiguousarray(arr[..., [2, 1, 0]]).tobytes()

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out", "video_noaudio.mp4")
    if len(sys.argv) > 2:
        for tt in sys.argv[2:]:
            Image.frombytes("RGB", (W, H), render_frame(int(float(tt) * FPS))).save(out.replace(".png", f"_{tt}.png"))
        return
    n = int(TOTAL * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
                           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
    with Pool(4) as pool:
        for i, fr in enumerate(pool.imap(render_frame, range(n), chunksize=6)):
            ff.stdin.write(fr)
            if i % 300 == 0: print(f"{i}/{n}", flush=True)
    ff.stdin.close(); ff.wait(); print("done", out, n / FPS)

if __name__ == "__main__":
    main()
