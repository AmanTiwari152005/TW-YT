"""Tech Webbed - "Two Identical Businesses" Reel (split-screen A vs B).

Editorial split-screen: two identical phones tell one customer's night.
cairo vectors + PIL type, piped to ffmpeg. Synced to the Aryan voiceover.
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
RUPEE_FONT = {P5: F("poppins-devanagari-600-normal.woff"), P6: F("poppins-devanagari-600-normal.woff"),
              P7: F("poppins-devanagari-700-normal.woff"), P8: F("poppins-devanagari-800-normal.woff"),
              SERIF: F("poppins-devanagari-800-normal.woff")}

def hx(h, a=1.0):
    h = h.lstrip("#"); return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)

BG = hx("#F6F3EC"); INK = hx("#141A26"); MUTED = hx("#7A7F8C"); LINE = hx("#E6E1D6")
BLUE = hx("#0096E6"); BLUE_D = hx("#0074B8"); RED = hx("#E31E24"); GREEN = hx("#13A865")
YEL = hx("#FDC52F"); ORA = hx("#F7941E"); WHITE = hx("#FFFFFF"); NAVY = hx("#101A33"); GREY = hx("#A7ABB5")
SCREEN = hx("#FCFCFD")

# ------------------------------------------------------------------ voiceover -> segments -> words
SEG_TEXT = [
    "At *11:42 PM,*", "I tried to spend *₹15,000*", "at two *identical* businesses.", "One made the money",
    "*asleep.*", "The other never *knew I existed.*", "First, I searched on *Google.*", "Business A?", "*Nowhere.*",
    "Business B?", "Right at the *top.*", "I tapped their *website.*", "*Fast.*", "*Clear.*", "One button to *book.*",
    "At *11:44 PM,* I asked for the price.", "Business A", "replied *next morning.*", "Business B?",
    "Their AI replied in *4 seconds*", "and *booked my slot.*", "Funny part?", "I didn't even *plan* to buy.",
    "Their *Instagram ad* planted the idea 3 days ago.", "*One ad.*", "*One search.*", "*One fast website.*",
    "*Someone awake* at midnight.", "Most founders blame the *market.*", "Their competitors just *built all four.*",
    "Comment *TEST,*", "and we'll *mystery-shop* your business for free.",
    "And send this to a founder who replies *tomorrow morning.*",
]
RED_SEGS = {5, 8, 17, 28}; GREEN_SEGS = {4, 19, 20, 29}
CAPS = [[0], [1, 2], [3, 4], [5], [6], [7, 8], [9, 10], [11], [12, 13, 14], [15], [16, 17], [18], [19, 20],
        [21, 22], [23], [24, 25], [26, 27], [28], [29], [30, 31], [32]]
GROUPS = [[0], [1, 2], [3, 4, 5], [6, 7, 8, 9, 10], [11, 12, 13, 14], [15, 16, 17, 18, 19, 20], [21, 22, 23],
          [24, 25, 26, 27], [28, 29], [30, 31, 32]]

def detect():
    p = os.path.join(HERE, "timeline.json")
    if os.path.exists(p): return json.load(open(p))
    from scipy.io import wavfile
    sr, x = wavfile.read(os.path.join(HERE, "out", "vo.wav")); x = x.astype(float); hop = sr // 100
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
    assert len(m) == 35, len(m)
    m = [[m[0][0], m[1][1]]] + m[2:31] + [[m[31][0], m[32][1]]] + m[33:]   # merge two split phrases
    assert len(m) == len(SEG_TEXT)
    words = []
    for si, ((s0, s1), txt) in enumerate(zip(m, SEG_TEXT)):
        toks = txt.split(); wts = [len(tk.strip('*".,?:')) + 2.5 for tk in toks]; tot = sum(wts); t = s0
        for tk, wt in zip(toks, wts):
            d = (s1 - s0) * wt / tot; words.append({"seg": si, "w": tk, "s": round(t, 3), "e": round(t + d, 3)}); t += d
    tl = {"segs": m, "words": words}; json.dump(tl, open(p, "w"), indent=1); return tl

TL = detect(); SEGS = TL["segs"]; WORDS = TL["words"]
def ss(i): return SEGS[i][0]
def se(i): return SEGS[i][1]
G = [max(0.0, ss(g[0]) - 0.15) for g in GROUPS]; G[0] = 0.0
CS = [max(0.0, ss(g[0]) - 0.1) for g in CAPS]; CS[0] = 0.0
LOOP_TAIL = 0.4
TOTAL = se(len(SEGS) - 1) + 0.45 + LOOP_TAIL
def idx_at(starts, t):
    k = 0
    for i, s in enumerate(starts):
        if t >= s: k = i
    return k

# ------------------------------------------------------------------ easing
def cl(x): return min(1.0, max(0.0, x))
def eout(x): x = cl(x); return 1 - (1 - x) ** 3
def eio(x): x = cl(x); return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def back(x, c=1.7): x = cl(x); return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, x): return a + (b - a) * x

# ------------------------------------------------------------------ drawing helpers
def rr(c, x, y, w, h, r):
    r = max(0.1, min(r, w / 2, h / 2))
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()

def shadow(c, x, y, w, h, r, a=0.10, spread=20, dy=16):
    for i in range(6):
        k = i / 5; c.set_source_rgba(0.08, 0.07, 0.05, a * (1 - k) * 0.35)
        rr(c, x - spread * k, y - spread * k + dy, w + 2 * spread * k, h + 2 * spread * k, r + spread * k); c.fill()

def card(c, x, y, w, h, r=28, fill=WHITE, sh=True, a=1.0):
    if a <= 0: return
    if sh: shadow(c, x, y, w, h, r, 0.10 * a)
    c.set_source_rgba(fill[0], fill[1], fill[2], fill[3] * a); rr(c, x, y, w, h, r); c.fill()

def src(c, col, a=1.0): c.set_source_rgba(col[0], col[1], col[2], col[3] * a)

@lru_cache(maxsize=6000)
def timg(s, font, size, col, tracking=0):
    f = ImageFont.truetype(font, size)
    fr = ImageFont.truetype(RUPEE_FONT[font], int(size * (0.92 if font == SERIF else 1))) if "₹" in s else None
    asc, desc = f.getmetrics()
    if fr is None and not tracking:
        l, t_, r_, b_ = f.getbbox(s)
        im = Image.new("RGBA", (max(1, r_ - l) + 12, asc + desc + 12), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((6 - l, 6), s, font=f, fill=col)
    else:
        parts = [(ch, fr if ch == "₹" else f) for ch in s]
        tw = int(sum(ft.getlength(ch) + tracking for ch, ft in parts)) + 14
        im = Image.new("RGBA", (tw, asc + desc + 12), (0, 0, 0, 0)); d = ImageDraw.Draw(im); x = 6
        for ch, ft in parts:
            dy = 6 + (asc - ft.getmetrics()[0])
            d.text((x, dy), ch, font=ft, fill=col); x += ft.getlength(ch) + tracking
    arr = np.array(im).astype(np.float32); bgra = arr[..., [2, 1, 0, 3]]; bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

def t8(col): return tuple(int(v * 255) for v in col[:3])
def text(c, s, font, size, col, x, y, anchor="mm", a=1.0, scale=1.0, tracking=0):
    if a <= 0.003: return text_w(s, font, size, tracking) * scale
    surf, w, h = timg(s, font, size, t8(col), tracking)
    c.save(); c.translate(x, y); c.scale(scale, scale)
    ox = {"l": -6, "m": -w / 2, "r": -w + 6}[anchor[0]]; oy = {"t": 0, "m": -h / 2, "b": -h}[anchor[1]]
    c.set_source_surface(surf, ox, oy); c.paint_with_alpha(min(1, a)); c.restore()
    return (w - 12) * scale
def text_w(s, font, size, tracking=0): return timg(s, font, size, (0, 0, 0), tracking)[1] - 12

# ------------------------------------------------------------------ icons
def check(c, x, y, s, col=WHITE, a=1.0, lw=None):
    src(c, col, a); c.set_line_width(lw or s * 0.22); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(x - s * 0.45, y + s * 0.02); c.line_to(x - s * 0.12, y + s * 0.34); c.line_to(x + s * 0.48, y - s * 0.32); c.stroke()
def check_badge(c, x, y, r, col=GREEN, a=1.0):
    src(c, col, a); c.arc(x, y, r, 0, 2 * math.pi); c.fill(); check(c, x, y, r * 0.95, WHITE, a)
def moon(c, x, y, r, col=YEL, bg=NAVY, a=1.0):
    src(c, col, a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    src(c, bg, a); c.arc(x + r * 0.45, y - r * 0.3, r * 0.85, 0, 2 * math.pi); c.fill()
def magnifier(c, x, y, r, col, a=1.0, lw=6):
    src(c, col, a); c.set_line_width(lw); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.arc(x, y, r, 0, 2 * math.pi); c.stroke(); c.move_to(x + r * 0.72, y + r * 0.72); c.line_to(x + r * 1.5, y + r * 1.5); c.stroke()
def play_icon(c, x, y, r, col, a=1.0):
    src(c, col, a); c.move_to(x - r * 0.5, y - r * 0.7); c.line_to(x + r * 0.75, y); c.line_to(x - r * 0.5, y + r * 0.7); c.close_path(); c.fill()
def chat_icon(c, x, y, r, col, a=1.0):
    src(c, col, a); rr(c, x - r, y - r * 0.8, 2 * r, r * 1.45, r * 0.45); c.fill()
    c.move_to(x - r * 0.5, y + r * 0.6); c.line_to(x - r * 0.75, y + r * 1.05); c.line_to(x - r * 0.05, y + r * 0.6); c.close_path(); c.fill()
def browser_icon(c, x, y, r, col, a=1.0):
    src(c, col, a); c.set_line_width(r * 0.2); rr(c, x - r, y - r * 0.8, 2 * r, r * 1.6, r * 0.25); c.stroke()
    c.move_to(x - r, y - r * 0.35); c.line_to(x + r, y - r * 0.35); c.stroke()
def bolt(c, x, y, s, col, a=1.0):
    src(c, col, a); pts = [(0.15, -1), (-0.55, 0.15), (-0.05, 0.15), (-0.2, 1), (0.55, -0.2), (0.05, -0.2)]
    c.move_to(x + pts[0][0] * s, y + pts[0][1] * s)
    for px, py in pts[1:]: c.line_to(x + px * s, y + py * s)
    c.close_path(); c.fill()
def plane(c, x, y, s, col, a=1.0):
    src(c, col, a); c.move_to(x - s, y - s * 0.1); c.line_to(x + s, y - s * 0.75); c.line_to(x + s * 0.35, y + s * 0.8)
    c.line_to(x - s * 0.05, y + s * 0.15); c.close_path(); c.fill()
def star(c, x, y, r):
    c.move_to(x, y - r)
    for i in range(1, 10):
        ang = -math.pi / 2 + i * math.pi / 5; rad = r if i % 2 == 0 else r * 0.45
        c.line_to(x + rad * math.cos(ang), y + rad * math.sin(ang))
    c.close_path(); c.fill()

def pointer(c, x, y, a=1.0, press=0.0):
    if a <= 0: return
    r = 40 * (1 - 0.15 * press)
    c.set_source_rgba(0, 0, 0, 0.14 * a); c.arc(x + 4, y + 8, r, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, 0.95 * a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    src(c, INK, a); c.set_line_width(6); c.arc(x, y, r, 0, 2 * math.pi); c.stroke()
    src(c, INK, 0.25 * a); c.arc(x, y, r * 0.42, 0, 2 * math.pi); c.fill()
def ripple(c, x, y, k, col=BLUE):
    if 0 < k < 1:
        src(c, col, 0.5 * (1 - k)); c.set_line_width(5); c.arc(x, y, 30 + 110 * k, 0, 2 * math.pi); c.stroke()

def pill(c, x, y, s, k, col=BLUE, fg=WHITE, size=30, font=P7, scale_in=True, outline=False):
    if k <= 0: return
    sc = back(k) if scale_in else 1.0; a = cl(k * 2)
    tw = text_w(s, font, size) + size * 1.4; h = size * 2.0
    c.save(); c.translate(x, y); c.scale(sc, sc)
    if outline:
        c.set_source_rgba(1, 1, 1, a); rr(c, -tw / 2, -h / 2, tw, h, h / 2); c.fill()
        src(c, col, a); c.set_line_width(4); rr(c, -tw / 2, -h / 2, tw, h, h / 2); c.stroke()
    else:
        src(c, col, a); rr(c, -tw / 2, -h / 2, tw, h, h / 2); c.fill()
    text(c, s, font, size, fg, 0, 1, "mm", a)
    c.restore()

def stamp(c, x, y, k, label, col, rot=-0.16, size=64):
    if k <= 0: return
    sc = lerp(1.9, 1.0, back(cl(k / 0.6))); al = cl(k * 3)
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(sc, sc)
    tw = text_w(label, P8, size, 4) + 44; h = size * 1.6
    c.set_source_rgba(1, 1, 1, 0.9 * al); rr(c, -tw / 2, -h / 2, tw, h, 16); c.fill()
    src(c, col, al); c.set_line_width(7); rr(c, -tw / 2, -h / 2, tw, h, 16); c.stroke()
    text(c, label, P8, size, col, 0, 3, "mm", al, tracking=4)
    c.restore()

@lru_cache(maxsize=2)
def logo_surface(width):
    im = Image.open(os.path.join(HERE, "logo_techwebbed.png")).convert("RGBA")
    im = im.crop(im.getbbox()); im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    arr = np.array(im).astype(np.float32); bgra = arr[..., [2, 1, 0, 3]]; bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

@lru_cache(maxsize=1)
def grain():
    r = np.random.default_rng(3); n = r.normal(0, 1, (H // 2, W // 2))
    a = np.clip(n * 7, -16, 16).astype(np.int16)
    img = np.zeros((H // 2, W // 2, 4), np.uint8)
    img[..., 3] = np.abs(a).astype(np.uint8)
    v = np.where(a > 0, 255, 0).astype(np.uint8)
    for ch in range(3): img[..., ch] = (v.astype(np.float32) * img[..., 3] / 255).astype(np.uint8)
    data = bytearray(img.tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, W // 2, H // 2, W * 2)

# ------------------------------------------------------------------ phones
PW, PH, PT = 440, 800, 640
CXA, CXB = 290, 790
def scr(cx): return cx - PW / 2 + 14, PT + 14, PW - 28, PH - 28

def phone_body(c, cx, dy, a, accent):
    x, y = cx - PW / 2, PT + dy
    shadow(c, x, y, PW, PH, 62, 0.16 * a, 26, 22)
    src(c, INK, a); rr(c, x, y, PW, PH, 62); c.fill()
    src(c, SCREEN, a); rr(c, x + 14, y + 14, PW - 28, PH - 28, 50); c.fill()

def status_bar(c, sx, sy, sw, t, a=1.0, dark=False):
    col = WHITE if dark else INK
    text(c, clock_str(t), P7, 22, col, sx + 40, sy + 34, "lm", a)
    src(c, col, a); rr(c, sx + sw / 2 - 52, sy + 18, 104, 30, 15); c.fill()
    src(c, col, a * 0.9); rr(c, sx + sw - 82, sy + 26, 40, 18, 5); c.fill()
    src(c, col, a * 0.6); c.rectangle(sx + sw - 41, sy + 31, 4, 8); c.fill()

def clock_str(t):
    if t >= ss(15) - 0.1: return "11:44"
    return "11:42"

# ------------------------------------------------------------------ screen contents
def scr_store(c, sx, sy, sw, sh, side, t, a):
    accent = BLUE
    aw_y = sy + 120; n = 7; w = (sw - 60) / n
    for i in range(n):
        src(c, accent if i % 2 == 0 else WHITE, a); c.rectangle(sx + 30 + i * w, aw_y, w, 70); c.fill()
        c.arc(sx + 30 + i * w + w / 2, aw_y + 70, w / 2, 0, math.pi); c.fill()
    src(c, LINE, a); c.set_line_width(3); c.rectangle(sx + 30, aw_y, sw - 60, 70); c.stroke()
    src(c, hx("#EEF1F5"), a); c.rectangle(sx + 44, aw_y + 104, sw - 88, 220); c.fill()
    src(c, hx("#D8DEE7"), a); rr(c, sx + 70, aw_y + 130, 120, 194, 10); c.fill()
    src(c, hx("#C6E6F8"), a); rr(c, sx + 214, aw_y + 130, sw - 284, 120, 10); c.fill()
    text(c, f"Studio {side}", P8, 40, INK, sx + sw / 2, aw_y + 380, "mm", a)
    src(c, YEL, a)
    for i in range(5): star(c, sx + sw / 2 - 110 + i * 34, aw_y + 432, 14)
    text(c, "4.8", P7, 26, INK, sx + sw / 2 + 80, aw_y + 433, "lm", a)
    text(c, "Portraits · Events · Weddings", P6, 22, MUTED, sx + sw / 2, aw_y + 478, "mm", a)
    src(c, LINE, a); rr(c, sx + 60, aw_y + 520, sw - 120, 64, 32); c.fill()
    text(c, "Open till 9 PM", P6, 24, MUTED, sx + sw / 2, aw_y + 552, "mm", a)

def scr_money(c, sx, sy, sw, sh, side, t, a):
    cx = sx + sw / 2
    if side == "B":
        k = eout((t - ss(3)) / 0.4)
        if k <= 0: scr_store(c, sx, sy, sw, sh, side, t, a); return
        text(c, "TONIGHT", P7, 24, MUTED, cx, sy + 150, "mm", a * k, tracking=4)
        check_badge(c, cx, sy + 250, 52 * back(k), GREEN, a)
        v = int(15000 * eout((t - ss(3)) / 0.9) / 50) * 50
        text(c, f"+ ₹{v:,}", P8, 62, GREEN, cx, sy + 360, "mm", a * k)
        text(c, "Payment received", P6, 26, INK, cx, sy + 420, "mm", a * k)
        text(c, "11:46 PM", P6, 22, MUTED, cx, sy + 456, "mm", a * k)
        k2 = eout((t - ss(4)) / 0.4)
        card(c, sx + 40, sy + 520, sw - 80, 130, 30, NAVY, False, a * k2)
        moon(c, sx + 100, sy + 585, 26, YEL, NAVY, a * k2)
        text(c, "Owner: asleep", P7, 26, WHITE, sx + 146, sy + 568, "lm", a * k2)
        zz = "Z z z"[: 1 + int(t * 3) % 5]
        text(c, zz, P7, 24, hx("#9FB3D9"), sx + 146, sy + 606, "lm", a * k2)
    else:
        k = eout((t - ss(5)) / 0.4)
        if k <= 0: scr_store(c, sx, sy, sw, sh, side, t, a); return
        text(c, "TONIGHT", P7, 24, MUTED, cx, sy + 150, "mm", a * k, tracking=4)
        src(c, hx("#F1F2F4"), a * k); c.arc(cx, sy + 250, 52, 0, 2 * math.pi); c.fill()
        src(c, GREY, a * k); c.set_line_width(7); c.move_to(cx - 18, sy + 232); c.line_to(cx + 18, sy + 268); c.move_to(cx + 18, sy + 232); c.line_to(cx - 18, sy + 268); c.stroke()
        text(c, "₹0", P8, 62, RED, cx, sy + 360, "mm", a * k)
        text(c, "0 enquiries", P6, 26, INK, cx, sy + 420, "mm", a * k)
        text(c, "Nobody knew you were open", P6, 21, MUTED, cx, sy + 456, "mm", a * k)

def search_bar(c, sx, sy, sw, q, a, typing):
    card(c, sx + 26, sy + 80, sw - 52, 70, 35, WHITE, True, a)
    magnifier(c, sx + 66, sy + 112, 11, MUTED, a, 4)
    text(c, q if q else "Search", P6, 24, INK if q else MUTED, sx + 94, sy + 115, "lm", a)
    if typing and int(typing * 4) % 2 == 0:
        tw = text_w(q, P6, 24) if q else 0
        src(c, BLUE, a); c.rectangle(sx + 97 + tw, sy + 100, 3, 30); c.fill()

RES_A = ["Lens & Light Co.", "Snap Hub Studio", "Frame Bar Photo", "Pixel Room"]
RES_B = ["Studio B", "Lens & Light Co.", "Snap Hub Studio", "Frame Bar Photo"]
def scr_search(c, sx, sy, sw, sh, side, t, a):
    q = "photo studio near me"; st, en = ss(6) + 0.2, se(6) + 0.1
    n = int(len(q) * cl((t - st) / (en - st)))
    search_bar(c, sx, sy, sw, q[:n], a, (t - st) if t < en + 0.3 else 0)
    names = RES_B if side == "B" else RES_A
    for i, nm in enumerate(names):
        k = eout((t - en - i * 0.08) / 0.3)
        if k <= 0: continue
        y = sy + 180 + i * 120 + (1 - k) * 20
        hi = side == "B" and i == 0 and t > ss(9)
        if hi:
            kk = eout((t - ss(9)) / 0.3)
            src(c, BLUE, a * kk); rr(c, sx + 18, y - 8, sw - 36, 116, 22); c.fill()
        card(c, sx + 26, y, sw - 52, 100, 18, WHITE, False, a * k)
        text(c, ("Sponsored · " if side == "B" and i == 0 else "") + nm.lower().replace(" ", "") + ".com", P5, 17, MUTED, sx + 48, y + 28, "lm", a * k)
        text(c, nm, P7, 27, BLUE_D if (side == "B" and i == 0) else INK, sx + 48, y + 62, "lm", a * k)
        if hi:
            kb = back((t - ss(10)) / 0.35)
            if kb > 0:
                c.save(); c.translate(sx + sw - 70, y + 50); c.scale(kb, kb)
                src(c, YEL, a); c.arc(0, 0, 34, 0, 2 * math.pi); c.fill()
                text(c, "#1", P8, 28, INK, 0, 1, "mm", a); c.restore()
    if side == "A":
        k = eout((t - ss(7)) / 0.35)
        if k > 0:
            y = sy + 680
            src(c, RED, a * k); rr(c, sx + 40, y - 34, sw - 80, 68, 34); c.fill()
            text(c, "Studio A → Page 2", P7, 25, WHITE, sx + sw / 2, y, "mm", a * k)
        k2 = t - ss(8)
        if k2 > 0:
            src(c, WHITE, 0.55 * a * cl(k2 / 0.3)); c.rectangle(sx, sy + 160, sw, 480); c.fill()
            stamp(c, sx + sw / 2, sy + 400, k2 / 0.45, "NOWHERE", RED, -0.14, 44)

def url_bar(c, sx, sy, sw, url, a):
    src(c, hx("#EEF0F3"), a); rr(c, sx + 26, sy + 72, sw - 52, 52, 26); c.fill()
    text(c, url, P6, 21, MUTED, sx + sw / 2, sy + 98, "mm", a)

def scr_web(c, sx, sy, sw, sh, side, t, a):
    st = ss(11)
    url_bar(c, sx, sy, sw, f"studio-{side.lower()}.com", a)
    cx = sx + sw / 2
    if side == "A":
        ang = t * 6
        src(c, LINE, a); c.set_line_width(12); c.arc(cx, sy + 360, 56, 0, 2 * math.pi); c.stroke()
        src(c, GREY, a); c.arc(cx, sy + 360, 56, ang, ang + 1.3); c.stroke()
        prog = min(0.37, max(0, t - st + 0.3) * 0.08)
        src(c, LINE, a); rr(c, sx + 70, sy + 470, sw - 140, 14, 7); c.fill()
        src(c, GREY, a); rr(c, sx + 70, sy + 470, (sw - 140) * prog, 14, 7); c.fill()
        secs = max(0, t - st + 0.3)
        text(c, f"Loading... {secs:0.1f}s", P6, 24, MUTED, cx, sy + 520, "mm", a)
        for i in range(3):
            src(c, hx("#EFEFF2"), a); rr(c, sx + 50, sy + 580 + i * 40, sw - 100 - i * 60, 18, 9); c.fill()
        return
    k = eout((t - st - 0.15) / 0.25)
    if k <= 0:
        return
    g = cairo.LinearGradient(sx, sy + 140, sx + sw, sy + 360)
    g.add_color_stop_rgba(0, *hx("#FFE3B8")[:3], a * k); g.add_color_stop_rgba(1, *hx("#FDC52F")[:3], a * k)
    c.set_source(g); rr(c, sx + 26, sy + 144, sw - 52, 220, 22); c.fill()
    src(c, hx("#F7941E"), a * k); c.arc(cx + 70, sy + 230, 34, 0, 2 * math.pi); c.fill()
    src(c, WHITE, 0.85 * a * k); c.arc(cx - 40, sy + 236, 36, 0, 2 * math.pi); c.fill()
    c.new_sub_path(); c.arc(cx - 40, sy + 360, 76, math.pi, 2 * math.pi); c.close_path(); c.fill()
    text(c, "Portraits that", P8, 38, INK, sx + 44, sy + 410, "lm", a * k)
    text(c, "feel like you.", P8, 38, BLUE, sx + 44, sy + 456, "lm", a * k)
    kc = eout((t - ss(13)) / 0.35)
    if kc > 0:
        tw = text_w("feel like you.", P8, 38)
        src(c, YEL, a * 0.9); c.set_line_width(7); c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.move_to(sx + 44, sy + 486); c.line_to(sx + 44 + tw * kc, sy + 484); c.stroke()
    text(c, "Full shoot · ₹15,000 · 2 hrs", P6, 22, MUTED, sx + 44, sy + 516, "lm", a * k)
    kb = back((t - ss(14)) / 0.4)
    if kb > 0:
        c.save(); c.translate(cx, sy + 610); c.scale(kb, kb)
        shadow(c, -150, -40, 300, 80, 40, 0.18)
        src(c, ORA); rr(c, -150, -40, 300, 80, 40); c.fill()
        text(c, "Book now", P8, 32, WHITE, 0, 2, "mm"); c.restore()
        tap = se(14) - 0.15
        if t > ss(14) + 0.1:
            pointer(c, cx + 60, lerp(sy + 720, sy + 630, eout((t - ss(14) - 0.1) / 0.35)), a, 1 if t > tap else 0)
            ripple(c, cx + 60, sy + 630, (t - tap) / 0.6, ORA)
    kf = back((t - ss(12)) / 0.35)
    if kf > 0:
        c.save(); c.translate(sx + sw - 92, sy + 170); c.scale(kf, kf)
        src(c, GREEN); rr(c, -62, -26, 124, 52, 26); c.fill()
        bolt(c, -32, 0, 15, WHITE); text(c, "0.7s", P8, 26, WHITE, 12, 1, "mm"); c.restore()

def bubble(c, x, y, lines, k, mine, w, col=None, fg=None, size=23, meta=None):
    if k <= 0: return 0
    a = cl(k * 2); dy = (1 - eout(k)) * 24
    h = 26 + 34 * len(lines)
    bx = x - w if mine else x
    col = col or (BLUE if mine else hx("#ECEEF2")); fg = fg or (WHITE if mine else INK)
    src(c, col, a); rr(c, bx, y + dy, w, h, 24); c.fill()
    for i, ln in enumerate(lines): text(c, ln, P6, size, fg, bx + 22, y + dy + 30 + i * 34, "lm", a)
    if meta: text(c, meta, P6, 17, MUTED, (bx + w - 6) if mine else bx + 6, y + dy + h + 18, "rm" if mine else "lm", a)
    return h

def scr_chat(c, sx, sy, sw, sh, side, t, a):
    src(c, hx("#F4F5F7"), a); c.rectangle(sx, sy + 60, sw, 86); c.fill()
    src(c, BLUE if side == "B" else GREY, a); c.arc(sx + 60, sy + 103, 26, 0, 2 * math.pi); c.fill()
    text(c, side, P8, 26, WHITE, sx + 60, sy + 104, "mm", a)
    text(c, f"Studio {side}", P7, 26, INK, sx + 100, sy + 92, "lm", a)
    if side == "B":
        src(c, GREEN, a); c.arc(sx + 108, sy + 122, 6, 0, 2 * math.pi); c.fill()
        text(c, "AI assistant · online", P6, 18, GREEN, sx + 120, sy + 122, "lm", a)
    else:
        text(c, "last seen yesterday", P6, 18, MUTED, sx + 100, sy + 122, "lm", a)
    right = sx + sw - 24; left = sx + 24
    ask_t = ss(15) + 1.0
    bubble(c, right, sy + 180, ["Hi! Price for a", "full shoot?"], (t - ask_t) / 0.3, True, 270, meta="11:44 PM")
    if side == "A":
        if t > ss(16): text(c, "Delivered", P6, 17, MUTED, right, sy + 322, "rm", a * cl((t - ss(16)) / 0.3))
        k = eout((t - ss(17)) / 0.35)
        if k > 0:
            src(c, hx("#E4E6EA"), a * k); rr(c, sx + sw / 2 - 100, sy + 340, 200, 40, 20); c.fill()
            text(c, "NEXT MORNING", P7, 17, MUTED, sx + sw / 2, sy + 360, "mm", a * k, tracking=2)
        bubble(c, left, sy + 410, ["Hi, sorry! Just", "saw this..."], (t - ss(17) - 0.3) / 0.3, False, 250, meta="11:12 AM")
        k2 = eout((t - ss(17) - 0.6) / 0.35)
        if k2 > 0:
            src(c, RED, a * k2); rr(c, sx + 40, sy + 600, sw - 80, 64, 32); c.fill()
            text(c, "Seen 11:12 AM · Lead lost", P7, 22, WHITE, sx + sw / 2, sy + 632, "mm", a * k2)
    else:
        ty0 = ss(18); reply_t = ty0 + 2.4 if ty0 + 2.4 < se(19) else se(19) - 0.4
        reply_t = max(reply_t, ss(19) + 0.6)
        if ty0 - 0.1 < t < reply_t:
            src(c, hx("#ECEEF2"), a); rr(c, left, sy + 330, 110, 56, 28); c.fill()
            for k in range(3):
                c.set_source_rgba(0.45, 0.48, 0.55, (0.35 + 0.65 * abs(math.sin(t * 7 + k))) * a); c.arc(left + 30 + k * 25, sy + 358, 7, 0, 2 * math.pi); c.fill()
        if t > ty0 - 0.1:
            secs = min(4, int((t - ty0) / (reply_t - ty0) * 4 + 0.999)) if t < reply_t else 4
            done = t >= reply_t
            pill(c, sx + sw - 92, sy + 358, f"{secs}s", 1, GREEN if done else INK, WHITE, 22, P8, scale_in=False)
        bubble(c, left, sy + 330, ["Full shoot is ₹15,000.", "Sat 11 AM is free.", "Book it?"], (t - reply_t) / 0.3, False, 300,
               col=BLUE, fg=WHITE, meta="11:44 PM")
        bubble(c, right, sy + 520, ["Yes, book it!"], (t - ss(20)) / 0.3, True, 200, col=hx("#DDE9F5"), fg=INK)
        stamp(c, sx + sw / 2, sy + 660, (t - ss(20) - 0.45) / 0.45, "BOOKED", GREEN, -0.1, 50)

FEED = [("#C9D3E0", "#E3E8EF"), ("#E8DCCB", "#F3ECE1"), ("#CFE0D6", "#E5EFE9"), ("#E0D3E3", "#EEE6F0")]
def scr_feed(c, sx, sy, sw, sh, side, t, a):
    st = G[6]; stop_t = ss(23) + 0.6
    if side == "B":
        sp = eout(cl((t - st) / (stop_t - st))) * 3.0
    else:
        sp = (t - st) * 0.9
    ch = 560; step = ch + 30
    c.save(); rr(c, sx, sy, sw, sh, 50); c.clip()
    pos = sp * step; first = int(pos // step)
    for k in range(first - 1, first + 2):
        y = sy + 80 + k * step - pos
        x0, w0 = sx + 24, sw - 48
        if side == "B" and k == 3:
            g = cairo.LinearGradient(x0, y, x0 + w0, y + ch)
            g.add_color_stop_rgba(0, *BLUE[:3], a); g.add_color_stop_rgba(1, *hx("#5AC8FA")[:3], a)
            c.set_source(g); rr(c, x0, y, w0, ch, 26); c.fill()
            text(c, "Sponsored · Studio B", P6, 19, WHITE, x0 + 26, y + 36, "lm", a * 0.9)
            text(c, "Your best photos", P8, 34, WHITE, x0 + w0 / 2, y + 220, "mm", a)
            text(c, "are one Saturday", P8, 34, WHITE, x0 + w0 / 2, y + 264, "mm", a)
            text(c, "away.", P8, 34, YEL, x0 + w0 / 2, y + 308, "mm", a)
            c.set_source_rgba(1, 1, 1, a); rr(c, x0 + w0 / 2 - 110, y + 400, 220, 64, 32); c.fill()
            text(c, "Book a slot", P8, 24, BLUE_D, x0 + w0 / 2, y + 432, "mm", a)
        else:
            c0, c1 = FEED[k % 4]
            g = cairo.LinearGradient(x0, y, x0 + w0, y + ch)
            g.add_color_stop_rgba(0, *hx(c0)[:3], a); g.add_color_stop_rgba(1, *hx(c1)[:3], a)
            c.set_source(g); rr(c, x0, y, w0, ch, 26); c.fill()
            play_icon(c, x0 + w0 / 2, y + ch * 0.42, 30, WHITE, a * 0.9)
            c.set_source_rgba(1, 1, 1, 0.9 * a); c.arc(x0 + 44, y + ch - 70, 18, 0, 2 * math.pi); c.fill()
            rr(c, x0 + 74, y + ch - 80, w0 * 0.45, 14, 7); c.fill()
    c.restore()
    if side == "B" and t > stop_t - 0.5:
        k = cl((t - stop_t + 0.5) / 0.5)
        pointer(c, sx + sw / 2 + 40, lerp(sy + 700, sy + 560, eout(k)), a * cl(k * 2), 1 if t > stop_t else 0)
    elif side == "A":
        ph = ((t - st) * 0.9) % 1
        pointer(c, sx + sw / 2 + 40, lerp(sy + 700, sy + 400, eio(ph)), a * 0.9)

SCREENS = {1: scr_store, 2: scr_money, 3: scr_search, 4: scr_web, 5: scr_chat, 6: scr_feed}

# ------------------------------------------------------------------ scenes
def night_card(c, t, a=1.0, cy=1000):
    x, y, w, h = 120, cy - 330, 840, 660
    shadow(c, x, y, w, h, 56, 0.25 * a)
    g = cairo.LinearGradient(x, y, x, y + h); g.add_color_stop_rgba(0, *hx("#18254A")[:3], a); g.add_color_stop_rgba(1, *NAVY[:3], a)
    c.set_source(g); rr(c, x, y, w, h, 56); c.fill()
    r = np.random.default_rng(5)
    for i in range(26):
        sx_, sy_ = x + r.uniform(40, w - 40), y + r.uniform(30, h * 0.55); tw = 0.4 + 0.6 * abs(math.sin(t * r.uniform(1, 3) + i))
        c.set_source_rgba(1, 1, 1, 0.7 * tw * a); c.arc(sx_, sy_, r.uniform(1.5, 3.5), 0, 2 * math.pi); c.fill()
    moon(c, x + w - 130, y + 120, 46, YEL, hx("#172348"), a)
    blink = 1 if int(t * 2) % 2 == 0 else 0.25
    text(c, "11:42", P8, 220, WHITE, 540, cy + 20, "mm", a)
    text(c, "PM  ·  A NORMAL NIGHT", P7, 30, hx("#9FB3D9"), 540, cy + 200, "mm", a, tracking=5)

def money_card(c, cx, cy, s, a=1.0, rot=0.0):
    if a <= 0: return
    w, h = 560 * s, 330 * s
    c.save(); c.translate(cx, cy); c.rotate(rot)
    shadow(c, -w / 2, -h / 2, w, h, 34 * s, 0.2 * a)
    g = cairo.LinearGradient(-w / 2, -h / 2, w / 2, h / 2)
    g.add_color_stop_rgba(0, *BLUE[:3], a); g.add_color_stop_rgba(1, *BLUE_D[:3], a)
    c.set_source(g); rr(c, -w / 2, -h / 2, w, h, 34 * s); c.fill()
    c.set_source_rgba(1, 1, 1, 0.12 * a); c.arc(w / 2 - 40 * s, -h / 2 + 30 * s, 160 * s, 0, 2 * math.pi); c.fill()
    src(c, YEL, a); rr(c, -w / 2 + 40 * s, -h / 2 + 50 * s, 74 * s, 56 * s, 10 * s); c.fill()
    text(c, "READY TO SPEND", P7, max(8, int(24 * s)), hx("#D6EEFC"), -w / 2 + 40 * s, 10 * s, "lm", a, tracking=3)
    text(c, "₹15,000", P8, max(10, int(84 * s)), WHITE, -w / 2 + 38 * s, 80 * s, "lm", a)
    c.restore()

def service_card(c, x, y, w, h, k, title, sub, col, icon):
    if k <= 0: return
    sc = back(k); a = cl(k * 2)
    c.save(); c.translate(x + w / 2, y + h / 2); c.scale(sc, sc); c.translate(-w / 2, -h / 2)
    card(c, 0, 0, w, h, 30, WHITE, True, a)
    src(c, col, a); c.arc(64, 66, 38, 0, 2 * math.pi); c.fill()
    icon(c, 64, 66, a)
    check_badge(c, w - 46, 46, 20, GREEN, a)
    text(c, title, P8, 38, INK, 34, 148, "lm", a)
    text(c, sub, P6, 23, MUTED, 34, 192, "lm", a)
    c.restore()

ICONS = [lambda c, x, y, a: play_icon(c, x + 3, y, 20, WHITE, a),
         lambda c, x, y, a: magnifier(c, x - 4, y - 4, 13, WHITE, a, 6),
         lambda c, x, y, a: browser_icon(c, x, y, 18, WHITE, a),
         lambda c, x, y, a: chat_icon(c, x, y - 2, 18, WHITE, a)]

def scene(c, gi, t):
    lt = t - G[gi]
    if gi == 0:
        night_card(c, t, eout(t / 0.25) if t < 1 else 1)
        return
    if gi == 1 and t < ss(2):
        k = back((t - G[1]) / 0.45)
        night_card(c, t, cl(1 - (t - G[1]) / 0.3))
        money_card(c, 540, 1000, max(0.01, k), cl((t - G[1]) / 0.2))
        return
    if 1 <= gi <= 6:
        # phones
        kin = eout((t - ss(2) + 0.05) / 0.5) if gi == 1 else 1
        dy = (1 - kin) * 900
        for cx, side in ((CXA, "A"), (CXB, "B")):
            kl = eout((t - ss(2) - 0.2) / 0.35)
            pill(c, cx, 590, f"BUSINESS {side}", kl, GREY if side == "A" else BLUE, WHITE, 24, P8, False)
            phone_body(c, cx, dy, 1, BLUE)
            sx, sy, sw, sh = scr(cx); sy += dy
            c.save(); rr(c, sx, sy, sw, sh, 50); c.clip()
            status_bar(c, sx, sy, sw, t)
            # cross-fade between screen states
            fade = cl(lt / 0.25) if gi > 1 else 1
            if gi > 1 and fade < 1:
                SCREENS[gi - 1](c, sx, sy, sw, sh, side, t, 1 - fade)
            SCREENS[gi](c, sx, sy, sw, sh, side, t, fade)
            c.restore()
        if gi == 1:  # money card splits in two
            k = eio((t - ss(2)) / 0.55)
            if k < 1:
                for cx in (CXA, CXB):
                    money_card(c, lerp(540, cx, k), lerp(1000, 900, k), lerp(1.0, 0.55, k), 1 - k)
        # VS badge
        kv = back((t - ss(2) - 0.4) / 0.35)
        if kv > 0:
            c.save(); c.translate(540, 1040); c.scale(kv, kv)
            src(c, INK); c.arc(0, 0, 36, 0, 2 * math.pi); c.fill()
            text(c, "VS", P8, 26, WHITE, 0, 1, "mm"); c.restore()
        # service tags
        tags = {3: ("Google Ads", ss(10), YEL, INK), 4: ("Website", ss(12), BLUE, WHITE), 5: ("AI Chatbot", ss(19), GREEN, WHITE), 6: ("Meta Ads", ss(23) + 0.5, ORA, WHITE)}
        if gi in tags:
            s_, t0, col, fg = tags[gi]
            pill(c, CXB, 1500, s_, eout((t - t0) / 0.35), col, fg, 30, P8)
        if gi == 2:  # rewind into step 1
            k = (t - se(5) - 0.05) / (ss(6) - se(5))
            if 0 < k < 1.2:
                a = math.sin(cl(k) * math.pi)
                for i in range(14):
                    y = (i * 151 + t * 2400) % H
                    c.set_source_rgba(1, 1, 1, 0.55 * a); c.rectangle(0, y, W, 6 + (i % 3) * 4); c.fill()
                pill(c, 540, 1040, "        REWIND", a, INK, WHITE, 34, P8, False)
                for dx in (-112, -88):
                    c.set_source_rgba(1, 1, 1, a); c.move_to(540 + dx + 26, 1022); c.line_to(540 + dx, 1040); c.line_to(540 + dx + 26, 1058); c.close_path(); c.fill()
        return
    if gi == 7:
        cards = [("Meta Ads", "Planted the idea", ORA), ("Google Ads", "Found at the top", YEL),
                 ("Website", "Booked in 1 tap", BLUE), ("AI Chatbot", "Replied at midnight", GREEN)]
        for i, (ttl, sub, col) in enumerate(cards):
            x = 90 + (i % 2) * 470; y = 640 + (i // 2) * 290
            service_card(c, x, y, 430, 250, (t - ss(24 + i) + 0.05) / 0.4, ttl, sub, col, ICONS[i])
        got = sum(1 for i in range(4) if t > ss(24 + i))
        v = 3750 * (got - 1) + 3750 * eout((t - ss(23 + got)) / 0.5) if got else 0
        k = eout(lt / 0.4)
        card(c, 240, 1250, 600, 150, 75, WHITE, True, k)
        text(c, "BUSINESS B, TONIGHT", P7, 22, MUTED, 540, 1292, "mm", k, tracking=3)
        text(c, f"₹{int(v / 50) * 50:,}", P8, 64, GREEN, 540, 1350, "mm", k)
        return
    if gi == 8:
        k = eout(lt / 0.4)
        for side, x in (("A", 80), ("B", 560)):
            win = side == "B"
            card(c, x, 640 + (1 - k) * 40, 440, 640, 40, WHITE, True, k)
            pill(c, x + 220, 700, f"BUSINESS {side}", k, BLUE if win else GREY, WHITE, 24, P8, False)
            text(c, "₹15,000" if win else "₹0", P8, 92 if win else 110, GREEN if win else RED, x + 220, 850, "mm", k)
            pill(c, x + 220, 960, "WON · ASLEEP" if win else "LOST", k, GREEN if win else RED, WHITE, 26, P8, False)
            for i in range(4):
                xx = x + 85 + i * 90; yy = 1110
                ki = back((t - ss(29) - 0.25 - i * 0.12) / 0.35) if win else 0
                if win and ki > 0:
                    c.save(); c.translate(xx, yy); c.scale(ki, ki)
                    src(c, [ORA, YEL, BLUE, GREEN][i]); c.arc(0, 0, 36, 0, 2 * math.pi); c.fill()
                    ICONS[i](c, 0, 0, 1); c.restore()
                elif not win:
                    src(c, LINE, k); c.set_line_width(4); c.set_dash([8, 8]); c.arc(xx, yy, 34, 0, 2 * math.pi); c.stroke(); c.set_dash([])
            if win:
                text(c, "built all four", P6, 24, MUTED, x + 220, 1200, "mm", cl((t - ss(29)) / 0.4))
            else:
                text(c, "blamed the market", P6, 24, MUTED, x + 220, 1200, "mm", cl((t - ss(28) - 0.6) / 0.4))
        return
    if gi == 9:
        k = eout(lt / 0.4)
        surf, lw, lh = logo_surface(720)
        c.set_source_surface(surf, 540 - lw / 2, 600 + (1 - k) * 30); c.paint_with_alpha(k)
        ky = eout((lt - 0.15) / 0.4); by = 900 + (1 - ky) * 30
        pulse = 0.5 + 0.5 * math.sin(t * 5)
        src(c, BLUE, 0.22 * ky * pulse); rr(c, 90 - 10 * pulse, by - 10 * pulse, 900 + 20 * pulse, 130 + 20 * pulse, 75); c.fill()
        card(c, 100, by, 880, 130, 65, WHITE, True, ky)
        src(c, BLUE, ky); c.arc(170, by + 65, 38, 0, 2 * math.pi); c.fill()
        chat_icon(c, 170, by + 63, 17, WHITE, ky)
        n = int(cl((t - ss(30) - 0.1) / 0.45) * 4)
        tw = text(c, "TEST"[:n] if n else "Add a comment...", P8 if n else P6, 56 if n else 36, INK if n else MUTED, 236, by + 67, "lm", ky)
        if int(t * 2.5) % 2 == 0: src(c, BLUE, ky); c.rectangle(240 + (tw if n else 0), by + 37, 5, 60); c.fill()
        src(c, BLUE, ky); c.arc(910, by + 65, 38, 0, 2 * math.pi); c.fill(); plane(c, 908, by + 66, 17, WHITE, ky)
        kt = eout((t - ss(31)) / 0.4)
        text(c, "Free mystery-shop of your business", P7, 36, INK, 540, 1100, "mm", kt)
        text(c, "Ads · Search · Website · Chat reply time", P6, 26, MUTED, 540, 1150, "mm", kt)
        ks = eout((t - ss(32)) / 0.4)
        card(c, 140, 1220 + (1 - ks) * 20, 800, 110, 55, NAVY, True, ks)
        plane(c, 214, 1275 + (1 - ks) * 20, 22, YEL, ks)
        text(c, "Send to a founder who", P6, 24, hx("#C8D3EA"), 262, 1256 + (1 - ks) * 20, "lm", ks)
        text(c, "replies tomorrow morning", P8, 30, WHITE, 262, 1294 + (1 - ks) * 20, "lm", ks)
        text(c, "techwebbed.com", P7, 36, INK, 540, 1410, "mm", k)

def background(c, t, gi):
    src(c, BG); c.paint()
    if 1 <= gi <= 6 or gi == 8:
        k = eout((t - ss(2)) / 0.5) if gi == 1 else 1
        c.set_source_rgba(0.55, 0.57, 0.62, 0.07 * k); c.rectangle(0, 0, W / 2, H); c.fill()
        c.set_source_rgba(0.0, 0.59, 0.9, 0.06 * k); c.rectangle(W / 2, 0, W / 2, H); c.fill()
        c.set_source_rgba(0.08, 0.1, 0.15, 0.10 * k); c.rectangle(W / 2 - 1, 560, 2, 1000); c.fill()
    c.save(); c.scale(2, 2); c.set_source_surface(grain(), 0, 0); c.paint_with_alpha(0.35); c.restore()

def top_pill(c, t, gi):
    if gi < 1 or gi > 6: return
    a = eout((t - G[1]) / 0.4) if gi == 1 else 1
    if gi == 6 and t > ss(23) - 0.05:
        k = back((t - ss(23) + 0.05) / 0.35)
        c.save(); c.translate(540, 262); c.scale(k, k)
        card(c, -210, -40, 420, 80, 40, ORA, True, 1)
        text(c, "3 DAYS EARLIER", P8, 32, WHITE, 0, 1, "mm", 1, tracking=3); c.restore(); return
    s = "11:44 PM" if t >= ss(15) - 0.1 else "11:42 PM"
    flip = cl(1 - abs(t - ss(15) + 0.1) / 0.15) if abs(t - ss(15) + 0.1) < 0.15 else 0
    card(c, 380, 222, 320, 80, 40, NAVY, True, a)
    moon(c, 432, 262, 17, YEL, NAVY, a)
    text(c, s, P8, 36, WHITE, 568, 263 - flip * 6, "mm", a * (1 - flip * 0.6))

def caption(c, t):
    ci = idx_at(CS, t); segs = CAPS[ci]
    ws = [w for w in WORDS if w["seg"] in segs]
    inside = False; toks = []
    for w in ws:
        raw = w["w"]; em = inside or raw.startswith("*")
        if raw.startswith("*"): inside = True
        if raw.endswith("*"): inside = False
        col = RED if w["seg"] in RED_SEGS else (GREEN if w["seg"] in GREEN_SEGS else BLUE)
        clean = raw.replace("*", "")
        if em and any(ch.isdigit() for ch in clean): em = "num"
        toks.append((clean, em, w["s"], col))
    size, esize = 54, 62
    lines, cur, cw = [], [], 0
    for tok in toks:
        fn = P8 if tok[1] == "num" else (SERIF if tok[1] else P7)
        wd = text_w(tok[0], fn, esize - 4 if tok[1] == "num" else (esize if tok[1] else size)) + 16
        if cur and cw + wd > 940: lines.append((cur, cw)); cur, cw = [], 0
        cur.append((tok, wd)); cw += wd
    if cur: lines.append((cur, cw))
    y = {1: 440, 2: 410, 3: 380}.get(len(lines), 370)
    for ln, lw in lines:
        x = (W - lw + 16) / 2
        for (s, em, st, col), wd in ln:
            k = eout((t - st + 0.06) / 0.16)
            if k > 0:
                fn = P8 if em == "num" else (SERIF if em else P7)
                text(c, s, fn, esize - 4 if em == "num" else (esize if em else size), col if em else INK, x, y + (1 - k) * 18, "lm", k)
            x += wd
        y += 68

# ------------------------------------------------------------------ frame
def render_frame(f):
    t = f / FPS
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(surf)
    loop = t > TOTAL - LOOP_TAIL
    gi = 0 if loop else idx_at(G, t)
    background(c, t, gi)
    if loop:
        night_card(c, 0.0, 1.0)
        text(c, "At", P7, 54, INK, 540, 440, "mm", cl((t - TOTAL + LOOP_TAIL) / 0.15))
    else:
        scene(c, gi, t)
        top_pill(c, t, gi)
        caption(c, t)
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
