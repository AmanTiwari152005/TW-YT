"""Tech Webbed - "The Bakery With No Door" storytelling Reel.

Hand-drawn ink + crayon look rendered with cairo, captions with PIL,
piped to ffmpeg. Timings come from timeline.json (word timestamps of the VO);
if it is missing, an estimate is used.
"""
import json, math, os, subprocess, sys
from functools import lru_cache
from multiprocessing import Pool

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
FONT = lambda n: os.path.join(HERE, "fonts", n)
POP6, POP7, POP8 = FONT("poppins-latin-600-normal.woff"), FONT("poppins-latin-700-normal.woff"), FONT("poppins-latin-800-normal.woff")
POP5 = FONT("poppins-latin-500-normal.woff")
SERIF = FONT("playfair-display-latin-700-italic.woff")

def hx(h, a=1.0):
    h = h.lstrip("#"); return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)

INK = hx("#1C1C22"); PAPER = hx("#F6F0E4"); CREAM = hx("#FFF9EE")
BLUE = hx("#0096E6"); BLUE_D = hx("#0A6FB0"); YEL = hx("#FDC52F"); ORA = hx("#F7941E"); RED = hx("#E31E24")
GLOW = hx("#FFE6A3"); BREAD = hx("#C98A45"); NIGHT = hx("#2E3361")

# ------------------------------------------------------------------ script
CHUNKS = [  # (text, scene, emphasis colour)
    ("The best bakery in town had one problem.", 1, None),
    ("No *door.*", 2, "red"),
    ("People walked past every day.", 3, None),
    ("They could *smell* the bread.", 3, "ora"),
    ("They just couldn't get in.", 3, None),
    ("Your website is that *door.*", 4, "blue"),
    ("Clear. Fast. *Easy* to walk through.", 4, "blue"),
    ("But a door on a quiet street?", 5, None),
    ("Still *empty.*", 5, "red"),
    ("So she put a sign on the main road, right where people *search.*", 6, "blue"),
    ("Then she invited the neighbourhood... even people who didn't know they were *hungry.*", 7, "ora"),
    ("And at 11:47 PM, when someone knocked...", 8, None),
    ("someone *answered.*", 8, "blue"),
    ("A door. A sign. A crowd. And someone always *awake.*", 9, "blue"),
    ("Most businesses have one or two.", 10, None),
    ("The ones that grow have *all four.*", 10, "blue"),
]
CHIPS = {4: ("That's your", "Website"), 6: ("That's", "Google Ads"), 7: ("That's", "Meta Ads"), 8: ("That's your", "AI Chatbot")}
END_LEN = 4.2


def load_timeline():
    p = os.path.join(HERE, "timeline.json")
    if os.path.exists(p):
        return json.load(open(p))
    # estimate: 0.33 s / word, pauses between chunks
    t, words = 0.35, []
    for ci, (txt, sc, _) in enumerate(CHUNKS):
        for w in txt.split():
            d = 0.22 + 0.035 * len(w.strip("*.,?"))
            words.append({"chunk": ci, "w": w, "s": t, "e": t + d}); t += d + 0.04
        t += 0.45
    return {"words": words, "vo_end": t}


TL = load_timeline()
WORDS = TL["words"]
CH_START = {}; CH_END = {}
for w in WORDS:
    CH_START.setdefault(w["chunk"], w["s"]); CH_END[w["chunk"]] = w["e"]
SC_START = {}
for ci, (_, sc, _) in enumerate(CHUNKS):
    SC_START.setdefault(sc, max(0.0, CH_START[ci] - 0.25))
SC_START[1] = 0.0
SC_START[11] = TL["vo_end"] + 0.35
TOTAL = SC_START[11] + END_LEN
SCENES = sorted(SC_START)

def scene_at(t):
    cur = SCENES[0]
    for s in SCENES:
        if t >= SC_START[s]: cur = s
    return cur

def sc_end(s):
    i = SCENES.index(s); return SC_START[SCENES[i + 1]] if i + 1 < len(SCENES) else TOTAL

def chunk_word_time(ci, k):
    ws = [w for w in WORDS if w["chunk"] == ci]; return ws[min(k, len(ws) - 1)]["s"]

# ------------------------------------------------------------------ helpers
def ease(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
def eout(x): x = min(1, max(0, x)); return 1 - (1 - x) ** 3
def back(x):
    x = min(1, max(0, x)); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, x): return a + (b - a) * x

class Pen:
    """Hand-drawn pen: wobbly lines that 'boil' every 3 frames."""
    def __init__(self, ctx, frame):
        self.c = ctx; self.boil = frame // 3
    def _rng(self, key):
        return np.random.default_rng(abs(hash((key, self.boil))) % (2 ** 32))
    def wob(self, pts, amp=2.2, key=0, step=26, closed=False):
        pts = list(pts) + ([pts[0]] if closed else [])
        out = []
        r = self._rng(key)
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            L = math.hypot(x1 - x0, y1 - y0); n = max(1, int(L / step))
            for i in range(n):
                f = i / n
                out.append((x0 + (x1 - x0) * f + r.normal(0, amp), y0 + (y1 - y0) * f + r.normal(0, amp)))
        out.append((pts[-1][0] + r.normal(0, amp), pts[-1][1] + r.normal(0, amp)))
        return out
    def path(self, pts):
        c = self.c; c.move_to(*pts[0])
        for p in pts[1:]: c.line_to(*p)
    def line(self, pts, w=6, col=INK, amp=2.2, key=0, closed=False, progress=1.0):
        p = self.wob(pts, amp, key, closed=closed)
        if progress < 1:
            k = max(2, int(len(p) * progress)); p = p[:k]
            if progress <= 0: return
        c = self.c; c.set_source_rgba(*col); c.set_line_width(w)
        c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
        self.path(p); c.stroke()
    def fill(self, pts, col, amp=2.0, key=0, outline=None, ow=5):
        p = self.wob(pts, amp, key, closed=True)
        c = self.c; self.path(p); c.close_path(); c.set_source_rgba(*col)
        if outline:
            c.fill_preserve(); c.set_source_rgba(*outline); c.set_line_width(ow)
            c.set_line_join(cairo.LINE_JOIN_ROUND); c.stroke()
        else:
            c.fill()
    def crayon(self, pts, w=14, col=BLUE, key=0, progress=1.0, closed=False):
        for i in range(3):
            a = col[3] * (0.55 if i else 0.9)
            self.line(pts, w * (1 - 0.25 * i), (col[0], col[1], col[2], a), amp=2.6 + i, key=(key, i), closed=closed, progress=progress)
    def circle(self, x, y, r, col, key=0, outline=None, ow=5, n=22):
        pts = [(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.fill(pts, col, amp=r * 0.035 + 0.6, key=key, outline=outline, ow=ow)

def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

def rrect(c, x, y, w, h, r):
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()

# paper texture
def make_paper():
    r = np.random.default_rng(7)
    base = np.array([246, 240, 228], float)
    n = r.normal(0, 1, (H // 4, W // 4)); n = np.kron(n, np.ones((4, 4)))
    fine = r.normal(0, 1, (H, W))
    img = base[None, None, :] + (n * 3.2 + fine * 2.4)[..., None]
    yy = np.linspace(-1, 1, H)[:, None]; xx = np.linspace(-1, 1, W)[None, :]
    vig = 1 - 0.05 * (xx ** 2 + yy ** 2); img *= vig[..., None]
    img = np.clip(img, 0, 255).astype(np.uint8)
    a = np.zeros((H, W, 4), np.uint8); a[..., 0] = img[..., 2]; a[..., 1] = img[..., 1]; a[..., 2] = img[..., 0]; a[..., 3] = 255
    return a
PAPER_ARR = None

@lru_cache(maxsize=256)
def text_img(text, font, size, rgb):
    f = ImageFont.truetype(font, size)
    l, t, r, b = f.getbbox(text)
    im = Image.new("RGBA", (r - l + 8, b - t + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - l, 4 - t), text, font=f, fill=rgb)
    return im

def cairo_text(c, text, font, size, rgb, cx, cy, anchor="mm"):
    im = text_img(text, font, size, rgb)
    arr = np.array(im); bgra = arr[..., [2, 1, 0, 3]].copy()
    a = bgra[..., 3:4].astype(np.float32) / 255; bgra[..., :3] = (bgra[..., :3] * a).astype(np.uint8)
    surf = cairo.ImageSurface.create_for_data(bytearray(bgra.tobytes()), cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4)
    x = cx - (im.width / 2 if anchor[0] == "m" else 0); y = cy - im.height / 2
    c.set_source_surface(surf, x, y); c.paint()

# ------------------------------------------------------------------ props
def ground(pen, y, x0=-200, x1=W + 200, key="g", col=None):
    c = pen.c
    c.set_source_rgba(*(col or hx("#E9DFC9"))); c.rectangle(x0, y, x1 - x0, H); c.fill()
    for i in range(14):
        yy = y + 30 + i * 34
        pen.line([(x0 + (i * 97) % 300, yy), (x1 - (i * 61) % 300, yy + 6)], 2.2, hx("#CDBF9F", 0.8), amp=3, key=(key, i))
    pen.line([(x0, y), (x1, y)], 6, INK, amp=2.5, key=(key, "top"))

def loaf(pen, x, y, s, key):
    pen.fill([(x - 46 * s, y), (x - 40 * s, y - 26 * s), (x - 10 * s, y - 38 * s), (x + 30 * s, y - 34 * s), (x + 48 * s, y - 12 * s), (x + 44 * s, y)], BREAD, 1.2, key, outline=INK, ow=4 * s)
    for i in range(3):
        xx = x - 24 * s + i * 20 * s
        pen.line([(xx, y - 26 * s), (xx + 12 * s, y - 14 * s)], 3.5 * s, hx("#8A5424"), 0.8, (key, i))

def steam(pen, x, y, t, s=1.0, col=None, n=3, key="st", reach=None):
    col = col or hx("#C9B79A", 0.9)
    for i in range(n):
        ph = t * 1.4 + i * 0.9; pts = []
        for k in range(28):
            f = k / 27
            if reach:
                tx, ty = reach
                px = lerp(x + i * 26 * s, tx, f) + math.sin(ph * 2 + f * 11) * 34 * s * math.sin(f * math.pi)
                py = lerp(y, ty, f) + math.cos(ph * 1.5 + f * 13) * 30 * s * math.sin(f * math.pi)
            else:
                px = x + i * 26 * s + math.sin(ph * 2 + f * 7) * 14 * s; py = y - f * 150 * s
            pts.append((px, py))
        pen.line(pts, 5 * s, col, amp=0.6, key=(key, i))

def bakery(pen, x, base, s, t, door=0.0, door_open=0.0, wall_mark=0.0, night=False, glow=1.0, key="bk"):
    c = pen.c; w2 = 300 * s; top = base - 640 * s
    # facade
    pen.fill(rect(x - w2, top + 70 * s, x + w2, base), CREAM if not night else hx("#E7DFD0"), 2.0, (key, "f"), outline=INK, ow=6 * s)
    pen.fill(rect(x - w2 - 24 * s, top + 40 * s, x + w2 + 24 * s, top + 84 * s), INK, 1.5, (key, "corn"))
    # sign board
    pen.fill(rect(x - 190 * s, top + 100 * s, x + 190 * s, top + 178 * s), INK, 1.5, (key, "sign"))
    cairo_text(c, "BAKERY", POP8, int(50 * s), (253, 197, 47), x, top + 140 * s)
    # awning stripes
    ay0, ay1 = top + 205 * s, top + 290 * s; n = 8; sw = (2 * w2 + 40 * s) / n
    for i in range(n):
        x0 = x - w2 - 20 * s + i * sw
        col = BLUE if i % 2 == 0 else hx("#FFFFFF")
        pts = [(x0, ay0), (x0 + sw, ay0), (x0 + sw, ay1), (x0 + sw / 2, ay1 + 26 * s), (x0, ay1)]
        pen.fill(pts, col, 1.3, (key, "aw", i), outline=INK, ow=4 * s)
    # window
    wx0, wx1, wy0, wy1 = x - 250 * s, x - 10 * s, top + 340 * s, base - 120 * s
    gcol = GLOW if glow else hx("#D9D2C4")
    pen.fill(rect(wx0, wy0, wx1, wy1), gcol, 1.6, (key, "win"), outline=INK, ow=6 * s)
    for j, (lx, ly) in enumerate([(0.3, 0.55), (0.7, 0.55), (0.5, 0.92)]):
        loaf(pen, lerp(wx0, wx1, lx), lerp(wy0, wy1, ly), 1.05 * s, (key, "loaf", j))
    pen.line([(wx0, lerp(wy0, wy1, 0.6)), (wx1, lerp(wy0, wy1, 0.6))], 4 * s, INK, 1, (key, "shelf"))
    pen.fill(rect(wx0 - 12 * s, wy1, wx1 + 12 * s, wy1 + 22 * s), INK, 1, (key, "sill"))
    # door zone
    dx0, dx1, dy0 = x + 60 * s, x + 240 * s, base - 390 * s
    if door <= 0:
        for r_ in range(9):  # bricks
            yy = dy0 + 20 * s + r_ * 42 * s
            off = 0 if r_ % 2 else 45 * s
            pen.line([(dx0 - 20 * s, yy), (dx1 + 20 * s, yy)], 2.5 * s, hx("#B9A88A"), 1.4, (key, "br", r_))
            for k in range(4):
                bx = dx0 - 20 * s + off + k * 90 * s
                if dx0 - 20 * s < bx < dx1 + 20 * s:
                    pen.line([(bx, yy), (bx, yy + 42 * s)], 2.5 * s, hx("#B9A88A"), 1.2, (key, "bv", r_, k))
        if wall_mark > 0:
            cx, cy = (dx0 + dx1) / 2, base - 200 * s
            pts = [(cx + 160 * s * math.cos(a), cy + 220 * s * math.sin(a)) for a in np.linspace(-2.2, -2.2 + 2 * math.pi * 1.05, 30)]
            pen.crayon(pts, 12 * s, RED, (key, "mark"), progress=wall_mark)
    else:
        outline = [(dx0, base), (dx0, dy0 + 60 * s), (dx0 + 30 * s, dy0), (dx1 - 30 * s, dy0), (dx1, dy0 + 60 * s), (dx1, base)]
        if door >= 1:
            # light behind
            pen.fill(outline, hx("#FFF3C4"), 1.4, (key, "light"))
            ow = 1 - 0.78 * door_open
            px1 = dx0 + (dx1 - dx0) * ow
            panel = [(dx0, base), (dx0, dy0 + 60 * s), (dx0 + 30 * s * ow, dy0), (px1, dy0 + 12 * s * door_open), (px1, base - 8 * s * door_open)]
            pen.fill(panel, BLUE, 1.4, (key, "panel"), outline=INK, ow=5 * s)
            pen.circle(dx0 + (px1 - dx0) * 0.82, base - 190 * s, 9 * s, YEL, (key, "knob"), outline=INK, ow=3 * s)
            if door_open > 0.05:
                c.set_source_rgba(1, 0.92, 0.6, 0.45 * door_open)
                c.move_to(dx0, base); c.line_to(dx1, base); c.line_to(dx1 + 160 * s, base + 170 * s); c.line_to(dx0 - 60 * s, base + 170 * s); c.close_path(); c.fill()
        pen.crayon(outline, 11 * s, BLUE_D, (key, "dc"), progress=min(1, door * 1.0) if door < 1 else 1)
    # step
    pen.fill(rect(x - w2 - 10 * s, base - 6 * s, x + w2 + 10 * s, base + 14 * s), INK, 1, (key, "step"))
    if glow and not night:
        steam(pen, x - 130 * s, top + 30 * s, t, s * 0.9, key=(key, "steam"))

def person(pen, x, base, s, phase=0.0, walking=True, scarf=RED, key="p", flip=1, look_up=0.0, arm_up=0.0):
    sw = math.sin(phase) * (1 if walking else 0)
    bob = abs(math.cos(phase)) * 5 * s if walking else 0
    hy = base - 262 * s - bob
    # legs
    for side in (-1, 1):
        fx = x + side * 8 * s + sw * side * 28 * s
        pen.line([(x + side * 12 * s, base - 92 * s - bob), (fx, base - 6 * s)], 15 * s, INK, 1.2, (key, "leg", side))
        pen.line([(fx - 4 * s * flip, base - 6 * s), (fx + 16 * s * flip, base - 4 * s)], 13 * s, INK, 0.8, (key, "foot", side))
    # coat
    coat = [(x - 34 * s, base - 226 * s - bob), (x + 34 * s, base - 226 * s - bob), (x + 58 * s, base - 84 * s - bob), (x - 58 * s, base - 84 * s - bob)]
    pen.fill(coat, INK, 2.2, (key, "coat"))
    # arms
    for side in (-1, 1):
        ang = -sw * side * 0.5
        if arm_up and side == flip:
            hx_, hy_ = x + side * 60 * s, base - 290 * s * (0.75 + 0.25 * arm_up) - bob
        else:
            hx_, hy_ = x + side * (44 + 30 * math.sin(ang)) * s, base - 128 * s - bob + abs(ang) * 10 * s
        pen.line([(x + side * 30 * s, base - 214 * s - bob), (hx_, hy_)], 13 * s, INK, 1.0, (key, "arm", side))
        pen.circle(hx_, hy_, 8 * s, scarf, (key, "hand", side))
    # scarf + head
    pen.fill([(x - 28 * s, hy + 30 * s), (x + 28 * s, hy + 30 * s), (x + 24 * s, hy + 48 * s), (x - 24 * s, hy + 48 * s)], scarf, 1.2, (key, "scarf"))
    pen.circle(x + flip * 4 * s * look_up, hy - look_up * 4 * s, 30 * s, INK, (key, "head"))
    for k in range(5):  # hair scribble
        a = -2.6 + k * 0.5
        pen.line([(x + 22 * s * math.cos(a), hy + 22 * s * math.sin(a)), (x + 36 * s * math.cos(a + 0.2), hy + 36 * s * math.sin(a + 0.2))], 4 * s, INK, 1.4, (key, "hair", k))

def house(pen, x, base, s, lit, key, col=CREAM):
    pen.fill(rect(x - 90 * s, base - 170 * s, x + 90 * s, base), col, 1.5, (key, "b"), outline=INK, ow=5 * s)
    pen.fill([(x - 110 * s, base - 165 * s), (x, base - 260 * s), (x + 110 * s, base - 165 * s)], INK, 1.5, (key, "roof"))
    for j, wx in enumerate((-45, 45)):
        pen.fill(rect(x + wx * s - 24 * s, base - 130 * s, x + wx * s + 24 * s, base - 80 * s), YEL if lit[j] else hx("#CFC6B5"), 1, (key, "w", j), outline=INK, ow=4 * s)
    pen.fill(rect(x - 18 * s, base - 60 * s, x + 18 * s, base), INK, 1, (key, "d"))

def envelope(pen, x, y, s, rot, key):
    c = pen.c; c.save(); c.translate(x, y); c.rotate(rot)
    pen.fill(rect(-36 * s, -24 * s, 36 * s, 24 * s), hx("#FFFFFF"), 1, (key, "e"), outline=INK, ow=4 * s)
    pen.line([(-36 * s, -24 * s), (0, 4 * s), (36 * s, -24 * s)], 4 * s, INK, 0.6, (key, "v"))
    pen.circle(0, 4 * s, 7 * s, RED, (key, "seal"))
    c.restore()

def car(pen, x, y, s, col, key):
    pen.fill([(x - 90 * s, y), (x - 90 * s, y - 40 * s), (x - 50 * s, y - 80 * s), (x + 40 * s, y - 80 * s), (x + 90 * s, y - 40 * s), (x + 90 * s, y)], col, 1.5, (key, "body"), outline=INK, ow=5 * s)
    pen.fill(rect(x - 40 * s, y - 70 * s, x + 30 * s, y - 44 * s), hx("#FFFFFF", 0.85), 1, (key, "win"))
    for wx in (-52, 52):
        pen.circle(x + wx * s, y, 20 * s, INK, (key, "wh", wx))

def signpost(pen, x, base, s, t_in, key="sp"):
    k = back(t_in)
    if k <= 0: return
    c = pen.c; c.save(); c.translate(x, base); c.scale(1, k); c.translate(-x, -base)
    pen.fill(rect(x - 12 * s, base - 520 * s, x + 12 * s, base), INK, 1.2, (key, "post"))
    bx0, by0, bx1, by1 = x - 40 * s, base - 560 * s, x + 420 * s, base - 380 * s
    pen.fill([(bx0, by0), (bx1, by0), (bx1 + 60 * s, (by0 + by1) / 2), (bx1, by1), (bx0, by1)], BLUE, 1.6, (key, "board"), outline=INK, ow=6 * s)
    # search bar
    c.set_source_rgba(1, 1, 1, 1); rrect(c, bx0 + 26 * s, by0 + 30 * s, 400 * s, 64 * s, 32 * s); c.fill()
    cairo_text(c, "bakery near me", POP6, int(30 * s), (40, 40, 46), bx0 + 196 * s, by0 + 62 * s)
    c.set_source_rgba(*INK); c.set_line_width(5 * s); c.arc(bx0 + 380 * s, by0 + 58 * s, 13 * s, 0, 2 * math.pi); c.stroke()
    c.move_to(bx0 + 390 * s, by0 + 68 * s); c.line_to(bx0 + 402 * s, by0 + 80 * s); c.stroke()
    cairo_text(c, "Fresh bread  ->  2 min", POP7, int(32 * s), (255, 255, 255), bx0 + 226 * s, by0 + 135 * s)
    c.restore()

def phone(pen, x, y, s, t_local, key="ph"):
    c = pen.c; pw, ph = 420 * s, 760 * s
    c.set_source_rgba(0, 0, 0, 0.18); rrect(c, x - pw / 2 + 14, y - ph / 2 + 18, pw, ph, 60 * s); c.fill()
    c.set_source_rgba(*INK); rrect(c, x - pw / 2, y - ph / 2, pw, ph, 60 * s); c.fill()
    c.set_source_rgba(*hx("#FBF8F2")); rrect(c, x - pw / 2 + 16 * s, y - ph / 2 + 16 * s, pw - 32 * s, ph - 32 * s, 46 * s); c.fill()
    c.set_source_rgba(*INK); rrect(c, x - 60 * s, y - ph / 2 + 30 * s, 120 * s, 28 * s, 14 * s); c.fill()
    cairo_text(c, "11:47 PM", POP7, int(26 * s), (120, 120, 128), x, y - ph / 2 + 100 * s)
    # bubbles
    b1 = eout((t_local - 0.1) / 0.3); b2 = eout((t_local - 0.85) / 0.3); typing = 0.4 < t_local < 0.85
    if b1 > 0:
        c.save(); c.translate(0, (1 - b1) * 30); c.set_source_rgba(0.88, 0.88, 0.9, b1)
        rrect(c, x - pw / 2 + 40 * s, y - 210 * s, 300 * s, 92 * s, 30 * s); c.fill()
        cairo_text(c, "Are you open", POP6, int(27 * s), (40, 40, 46), x - pw / 2 + 190 * s, y - 182 * s)
        cairo_text(c, "tomorrow?", POP6, int(27 * s), (40, 40, 46), x - pw / 2 + 190 * s, y - 146 * s); c.restore()
    if typing:
        c.set_source_rgba(*BLUE); rrect(c, x + pw / 2 - 170 * s, y - 80 * s, 130 * s, 64 * s, 30 * s); c.fill()
        for k in range(3):
            a = 0.4 + 0.6 * abs(math.sin(t_local * 6 + k))
            c.set_source_rgba(1, 1, 1, a); c.arc(x + pw / 2 - 135 * s + k * 30 * s, y - 48 * s, 7 * s, 0, 2 * math.pi); c.fill()
    if b2 > 0:
        c.save(); c.translate(0, (1 - b2) * 30); c.set_source_rgba(BLUE[0], BLUE[1], BLUE[2], b2)
        rrect(c, x - pw / 2 + 60 * s, y - 80 * s, 320 * s, 170 * s, 30 * s); c.fill()
        for i, ln in enumerate(["Yes! Want me to", "save a fresh loaf", "for you at 8 AM?"]):
            cairo_text(c, ln, POP6, int(27 * s), (255, 255, 255), x - pw / 2 + 220 * s, y - 42 * s + i * 40 * s)
        c.restore()
    b3 = eout((t_local - 2.0) / 0.3)
    if b3 > 0:
        c.set_source_rgba(0.88, 0.88, 0.9, b3); rrect(c, x + pw / 2 - 230 * s, y + 120 * s, 190 * s, 70 * s, 30 * s); c.fill()
        cairo_text(c, "Yes please!", POP6, int(27 * s), (40, 40, 46), x + pw / 2 - 135 * s, y + 155 * s)

# ------------------------------------------------------------------ scenes
def cam(c, zoom, cx, cy):
    c.translate(W / 2, H / 2); c.scale(zoom, zoom); c.translate(-cx, -cy)

def draw_scene(sc, c, pen, t, f):
    lt = t - SC_START[sc]; dur = sc_end(sc) - SC_START[sc]; p = lt / max(dur, 0.01)
    if sc == 1:
        c.save(); cam(c, lerp(1.0, 1.06, ease(p)), 540, 1180)
        ground(pen, 1500); bakery(pen, 540, 1500, 1.32, t); c.restore()
    elif sc == 2:
        c.save(); z = lerp(1.15, 1.45, eout(lt / 1.2)); cam(c, z, 540 + 170 * 1.15, 1240)
        ground(pen, 1560); bakery(pen, 540, 1560, 1.15, t, wall_mark=eout((lt - 0.35) / 0.7)); c.restore()
    elif sc == 3:
        c.save(); cam(c, 1.0, 540, 1150)
        ground(pen, 1500); bakery(pen, 330, 1500, 0.95, t, glow=1)
        cols = [RED, ORA, BLUE]
        for i in range(3):
            st = i * 1.1; x = 1250 - (lt - st) * 210
            stop = 0
            # pause in front of the bakery and sniff
            if 420 < x < 560:
                stop = 1
            if x < 1200 and x > -150:
                xs = x if not stop else x
                person(pen, xs, 1600 + i * 14, 1.0, phase=lt * 7 + i, walking=True, scarf=cols[i], key=("pp", i), flip=-1, look_up=0.6)
        for q in range(3):
            steam(pen, 230 + q * 40, 1080 + q * 30, t + q * 0.7, 1.2, col=hx("#F7941E", 0.8), key=("smell", q), reach=(700 + q * 120, 1300 - q * 20), n=1)
        c.restore()
    elif sc == 4:
        c.save(); z = lerp(1.3, 1.18, ease(p)); cam(c, z, 540 + 120 * 1.15, 1230)
        dp = eout((lt - 0.2) / 1.1); op = ease((lt - 1.6) / 1.0)
        ground(pen, 1560); bakery(pen, 540, 1560, 1.15, t, door=dp if dp < 1 else 1, door_open=op)
        if dp >= 1:
            pass
        c.restore()
    elif sc == 5:
        c.save(); z = lerp(1.0, 0.92, ease(p)); cam(c, z, 540, 1200)
        ground(pen, 1500)
        c.set_source_rgba(*hx("#DCD0B6")); c.rectangle(-300, 1580, W + 600, 140); c.fill()
        for k in range(8):
            pen.line([(-200 + k * 190, 1650), (-120 + k * 190, 1650)], 6, hx("#FFFFFF", 0.8), 1, ("dash", k))
        bakery(pen, 640, 1500, 0.62, t, door=1, door_open=0.6)
        pen.fill(rect(250, 1100, 262, 1500), INK, 1, "lamp"); pen.circle(256, 1095, 24, YEL, "lampb", outline=INK, ow=4)
        for k in range(5):  # blowing leaves
            lx = (lt * 160 + k * 260) % (W + 200) - 100; ly = 1540 + math.sin(lt * 3 + k) * 30
            c.save(); c.translate(lx, ly); c.rotate(lt * 4 + k)
            pen.fill([(-14, 0), (0, -8), (14, 0), (0, 8)], ORA, 0.6, ("leaf", k)); c.restore()
        c.restore()
    elif sc == 6:
        c.save(); cam(c, lerp(1.0, 1.05, ease(p)), 540, 1150)
        ground(pen, 1430)
        c.set_source_rgba(*hx("#D4C8AE")); c.rectangle(-200, 1460, W + 400, 200); c.fill()
        for k in range(8):
            pen.line([(-200 + k * 190 - (lt * 120) % 190, 1560), (-110 + k * 190 - (lt * 120) % 190, 1560)], 6, hx("#FFFFFF", 0.8), 1, ("d6", k))
        for i, (col, sp, off) in enumerate([(RED, 330, 0), (YEL, 260, 500), (BLUE, 300, 900)]):
            x = (off + lt * sp) % (W + 500) - 250
            car(pen, x, 1530 + (i % 2) * 70, 0.9, col, ("car", i))
        signpost(pen, 170, 1440, 1.05, (lt - 0.3) / 0.6)
        # people turn and walk right
        for i, col in enumerate([ORA, BLUE, RED]):
            tt = lt - 1.2 - i * 0.35
            x = 300 + i * 90 + max(0, tt) * 190
            person(pen, x, 1770 + i * 10, 0.8, phase=lt * 7 + i, walking=tt > 0, scarf=col, key=("p6", i), flip=1)
        c.restore()
    elif sc == 7:
        c.save(); cam(c, lerp(1.0, 1.04, ease(p)), 540, 1150)
        ground(pen, 1540)
        hxs = [110, 330, 760, 980]
        c.set_source_rgba(*hx('#EFE6D3')); c.move_to(-50, 1242)
        for xx in range(-50, W + 60, 40): c.line_to(xx, 1242 - 40 * math.sin(xx / W * math.pi))
        c.line_to(W + 60, 1540); c.line_to(-50, 1540); c.close_path(); c.fill()
        pen.line([(xx, 1242 - 40 * math.sin(xx / W * math.pi)) for xx in range(-50, W + 60, 60)], 5, INK, 1.5, 'hill')
        bakery(pen, 545, 1540, 0.5, t, door=1, door_open=0.7)
        for j, (x, by) in enumerate(zip(hxs, [1540] * 4)):
            arrive = 0.6 + j * 0.45
            lit = [lt > arrive + 0.35, lt > arrive + 0.5]
            house(pen, x, by - (0 if j in (0, 3) else 300), 0.85, lit, ("h", j))
        for j, x in enumerate(hxs):
            arrive = 0.6 + j * 0.45; k = (lt - (arrive - 0.6)) / 0.6
            if 0 < k < 1:
                tx, ty = x, (1540 - 110) - (0 if j in (0, 3) else 300)
                sx, sy = 545, 1300
                ex = lerp(sx, tx, k); ey = lerp(sy, ty, k) - math.sin(k * math.pi) * 260
                envelope(pen, ex, ey, 0.9, math.sin(k * 6) * 0.4, ("env", j))
        for i, col in enumerate([RED, BLUE, ORA, YEL]):
            tt = lt - 2.4 - i * 0.25
            if tt > 0:
                side = -1 if i % 2 == 0 else 1
                x = 545 + side * (520 - min(tt * 180, 380))
                person(pen, x, 1720 + i * 14, 0.7, phase=lt * 7 + i, walking=True, scarf=col, key=("p7", i), flip=-side)
        c.restore()
    elif sc == 8:
        # night
        c.save()
        grad = cairo.LinearGradient(0, 0, 0, H); grad.add_color_stop_rgba(0, *NIGHT[:3], 0.92); grad.add_color_stop_rgba(0.75, 0.33, 0.35, 0.55, 0.65); grad.add_color_stop_rgba(1, 0.33, 0.35, 0.55, 0.5)
        c.set_source(grad); c.rectangle(0, 0, W, H); c.fill()
        r = np.random.default_rng(3)
        for k in range(40):
            sx, sy = r.uniform(0, W), r.uniform(560, 1100)
            a = 0.5 + 0.5 * math.sin(t * 2 + k); c.set_source_rgba(1, 0.95, 0.8, 0.6 * a); c.arc(sx, sy, 2.4, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*YEL); c.arc(880, 700, 56, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*NIGHT[:3], 1); c.arc(905, 685, 50, 0, 2 * math.pi); c.fill()
        ph_in = eout((lt - 2.25) / 0.5)
        zc = lerp(1.0, 0.86, ph_in)
        cam(c, zc, 540, 1250)
        ground(pen, 1600, col=hx("#B9B3A6"))
        bakery(pen, 460, 1600, 0.95, t, door=1, door_open=0, night=True, glow=0)
        person(pen, 820, 1660, 0.8, walking=False, scarf=ORA, key="knocker", flip=-1, arm_up=1.0 if int(lt * 3) % 2 == 0 and lt < 2.2 else 0.6)
        if 0.5 < lt < 2.3:
            a = min(1, (lt - 0.6) * 3) * (1 if lt < 2.1 else max(0, (2.4 - lt) / 0.3))
            cairo_text(c, "knock", POP7, 40, (255, 240, 200), 700 + math.sin(lt * 20) * 4, 1260)
            cairo_text(c, "knock", POP7, 40, (255, 240, 200), 730 + math.sin(lt * 23) * 4, 1210)
        c.restore()
        if ph_in > 0:
            c.save(); c.translate(0, (1 - ph_in) * 900)
            phone(pen, 540, 1180, 1.25, lt - 2.35)
            c.restore()
    elif sc == 9:
        c.save()
        icons = [(300, 860, "Website", BLUE), (780, 860, "Google Ads", YEL), (300, 1330, "Meta Ads", ORA), (780, 1330, "AI Chatbot", RED)]
        ci = 13
        for i, (x, y, lab, col) in enumerate(icons):
            ws = [w for w in WORDS if w["chunk"] == ci]
            kidx = [1, 3, 5, 9][i]
            ts = ws[min(kidx, len(ws) - 1)]["s"] - SC_START[sc] - 0.1
            k = (lt - ts) / 0.7
            if k <= 0: continue
            pr = min(1, k)
            c.set_source_rgba(1, 1, 1, 0.7 * pr); c.arc(x, y, 160, 0, 2 * math.pi); c.fill()
            circ = [(x + 165 * math.cos(a), y + 165 * math.sin(a)) for a in np.linspace(-1.6, -1.6 + 2 * math.pi * 1.04, 34)]
            pen.crayon(circ, 9, col, ("ic", i), progress=pr)
            if i == 0:
                pen.line([(x - 50, y + 80), (x - 50, y - 50), (x - 25, y - 85), (x + 25, y - 85), (x + 50, y - 50), (x + 50, y + 80)], 9, INK, 1.6, ("i0",), progress=pr)
                pen.circle(x + 28, y + 10, 8, YEL, "i0k")
            elif i == 1:
                pen.line([(x - 40, y + 90), (x - 40, y - 90)], 10, INK, 1.2, "i1p", progress=pr)
                pen.fill([(x - 40, y - 90), (x + 60, y - 90), (x + 90, y - 60), (x + 60, y - 30), (x - 40, y - 30)], YEL if pr > 0.6 else hx("#FFFFFF", 0), 1.2, "i1b", outline=INK, ow=6)
            elif i == 2:
                for j, dx in enumerate((-60, 0, 60)):
                    if pr > j * 0.25:
                        pen.circle(x + dx, y - 30 + (j == 1) * -16, 26, INK, ("i2h", j))
                        pen.fill([(x + dx - 34, y + 70), (x + dx - 24, y + 10 + (j == 1) * -16), (x + dx + 24, y + 10 + (j == 1) * -16), (x + dx + 34, y + 70)], INK, 1.2, ("i2b", j))
            else:
                if pr > 0.3:
                    pen.fill([(x - 80, y - 60), (x + 80, y - 60), (x + 80, y + 40), (x - 10, y + 40), (x - 50, y + 80), (x - 40, y + 40), (x - 80, y + 40)], hx("#FFFFFF"), 1.4, "i3", outline=INK, ow=7)
                    for j in range(3):
                        pen.circle(x - 40 + j * 40, y - 10, 9, INK, ("i3d", j))
            if pr > 0.5:
                cairo_text(c, lab, POP7, 40, (28, 28, 34), x, y + 220)
        c.restore()
    elif sc == 10:
        c.save(); cam(c, lerp(1.08, 1.0, eout(p)), 540, 1180)
        ground(pen, 1500); bakery(pen, 540, 1500, 1.1, t, door=1, door_open=1)
        crowd = [(150, RED), (280, BLUE), (420, YEL), (660, ORA), (800, RED), (930, BLUE), (60, ORA)]
        for i, (x, col) in enumerate(crowd):
            person(pen, x, 1660 + (i % 3) * 22, 0.78, walking=False, scarf=col, key=("p10", i), flip=1 if x < 540 else -1, look_up=0.4, arm_up=(1 if (i % 2 and int(t * 2 + i) % 3 == 0) else 0))
        c.restore()

@lru_cache(maxsize=2)
def logo_surface(width):
    im = Image.open(os.path.join(HERE, "logo_techwebbed.png")).convert("RGBA")
    im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    arr = np.array(im); bgra = arr[..., [2, 1, 0, 3]].astype(np.float32)
    bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

def draw_end(c, pen, t):
    lt = t - SC_START[11]
    a = eout(lt / 0.5)
    c.save(); c.translate(0, (1 - a) * 60)
    # real logo
    surf, lw, lh = logo_surface(920)
    c.set_source_surface(surf, 540 - lw / 2, 700 - lh / 2); c.paint()
    cairo_text(c, "We build all four.", SERIF, 78, (0, 140, 216), 540, 940)
    chips = ["Website", "Google Ads", "Meta Ads", "AI Chatbot"]
    cols = [BLUE, YEL, ORA, RED]
    for i, ch in enumerate(chips):
        k = back((lt - 0.6 - i * 0.12) / 0.4)
        if k <= 0: continue
        cx = 300 + (i % 2) * 480; cy = 1090 + (i // 2) * 120
        c.save(); c.translate(cx, cy); c.scale(k, k)
        c.set_source_rgba(1, 1, 1, 1); rrect(c, -210, -46, 420, 92, 46); c.fill_preserve()
        c.set_source_rgba(*cols[i]); c.set_line_width(5); c.stroke()
        cairo_text(c, ch, POP7, 40, (28, 28, 34), 0, 0); c.restore()
    cairo_text(c, "techwebbed.com", POP6, 46, (28, 28, 34), 540, 1370)
    k = eout((lt - 1.3) / 0.5)
    if k > 0:
        c.set_source_rgba(0.11, 0.11, 0.13, k); rrect(c, 140, 1440, 800, 104, 52); c.fill()
        cairo_text(c, "Send this to a business owner", POP7, 40, (255, 255, 255), 540, 1492)
    c.restore()

# ------------------------------------------------------------------ captions (PIL)
EMPH = {"red": (227, 30, 36), "ora": (232, 128, 10), "blue": (0, 140, 216), None: (0, 140, 216)}

def layout_chunk(ci):
    txt, sc, ecol = CHUNKS[ci]
    toks = txt.split(); out = []
    inside = False
    for tk in toks:
        em = inside or tk.startswith("*")
        if tk.startswith("*"): inside = True
        if tk.endswith("*") or tk.endswith("*.") : inside = False
        clean = tk.replace("*", "")
        f = ImageFont.truetype(SERIF if em else POP6, 84 if em else 60)
        out.append((clean, em, f))
    lines, cur, cw = [], [], 0; maxw = 920
    for wtok in out:
        wdt = wtok[2].getlength(wtok[0] + " ")
        if cur and cw + wdt > maxw:
            lines.append(cur); cur, cw = [], 0
        cur.append(wtok); cw += wdt
    if cur: lines.append(cur)
    return lines, EMPH[ecol]

LAYOUTS = {}

def draw_caption(img, t):
    d = ImageDraw.Draw(img)
    act = None
    for ci in range(len(CHUNKS)):
        if CH_START[ci] - 0.05 <= t:
            act = ci
    if act is None or t > CH_END[act] + 1.6 and (act + 1 >= len(CHUNKS)):
        return
    if t >= SC_START[11]: return
    if act not in LAYOUTS: LAYOUTS[act] = layout_chunk(act)
    lines, ecol = LAYOUTS[act]
    ws = [w for w in WORDS if w["chunk"] == act]
    sc = CHUNKS[act][1]
    night = sc == 8
    base_col = (255, 248, 235) if night else (28, 28, 34)
    if night and ecol == EMPH["blue"]: ecol = (253, 197, 47)
    y = 250; idx = 0
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    for ln in lines:
        lw = sum(f.getlength(w + " ") for w, _, f in ln)
        x = (W - lw) / 2
        for w, em, f in ln:
            st = ws[min(idx, len(ws) - 1)]["s"]
            k = eout((t - st + 0.04) / 0.18)
            if k > 0:
                col = ecol if em else base_col
                yy = y + (1 - k) * 18 + (-14 if em else 0)
                if not night:
                    ld.text((x + 2, yy + 3), w, font=f, fill=(246, 240, 228, int(200 * k)))
                ld.text((x, yy), w, font=f, fill=col + (int(255 * k),))
            x += f.getlength(w + " "); idx += 1
        y += 98
    img.alpha_composite(layer)
    # chip under the caption
    if sc in CHIPS and act == max(i for i, ch in enumerate(CHUNKS) if ch[1] == sc):
        pre, name = CHIPS[sc]
        ts = CH_END[act] - 0.1 if sc != 4 else CH_START[act] + 0.9
        k = back((t - ts) / 0.35)
        if k > 0:
            f1 = ImageFont.truetype(POP6, 44); f2 = ImageFont.truetype(POP8, 48)
            tw = f1.getlength(pre + " ") + f2.getlength(name)
            bw, bh = tw + 80, 92
            cx, cy = W / 2, y + 70
            chip = Image.new("RGBA", (int(bw) + 20, bh + 20), (0, 0, 0, 0)); cd = ImageDraw.Draw(chip)
            cd.rounded_rectangle((10, 10, 10 + bw, 10 + bh), radius=46, fill=(255, 255, 255, 255) if not night else (253, 197, 47, 255), outline=(0, 150, 230) if not night else (253, 197, 47), width=5)
            cd.text((50, 10 + bh / 2), pre + " ", font=f1, fill=(28, 28, 34), anchor="lm")
            cd.text((50 + f1.getlength(pre + " "), 10 + bh / 2), name, font=f2, fill=(0, 140, 216) if not night else (28, 28, 34), anchor="lm")
            cw_, ch_ = max(1, int(chip.width * k)), max(1, int(chip.height * k))
            chip = chip.resize((cw_, ch_), Image.LANCZOS)
            img.alpha_composite(chip, (int(cx - cw_ / 2), int(cy - ch_ / 2)))

# ------------------------------------------------------------------ frame
def render_frame(f):
    global PAPER_ARR
    if PAPER_ARR is None: PAPER_ARR = make_paper()
    t = f / FPS
    surf = cairo.ImageSurface.create_for_data(bytearray(PAPER_ARR.tobytes()), cairo.FORMAT_ARGB32, W, H, W * 4)
    c = cairo.Context(surf); pen = Pen(c, f)
    sc = scene_at(t)
    if sc == 11:
        draw_end(c, pen, t)
    else:
        draw_scene(sc, c, pen, t, f)
    surf.flush()
    arr = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    rgb = arr[..., [2, 1, 0]]
    img = Image.fromarray(np.ascontiguousarray(rgb)).convert("RGBA")
    # quick dip at scene starts (paper flash) for a hand-made cut feel
    st = SC_START[sc]
    if sc != 1 and t - st < 0.12:
        k = 1 - (t - st) / 0.12
        img = Image.blend(img, Image.new("RGBA", (W, H), (246, 240, 228, 255)), 0.55 * k)
    draw_caption(img, t)
    return np.asarray(img.convert("RGB")).tobytes()

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out", "video_noaudio.mp4")
    only = sys.argv[2:] if len(sys.argv) > 2 else None
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if only:  # stills: render.py stills.png t1 t2 ...
        for tt in only:
            fr = int(float(tt) * FPS)
            Image.frombytes("RGB", (W, H), render_frame(fr)).save(out.replace(".png", f"_{tt}.png"))
        return
    n = int(TOTAL * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
    with Pool(4) as pool:
        for i, fr in enumerate(pool.imap(render_frame, range(n), chunksize=6)):
            ff.stdin.write(fr)
            if i % 150 == 0: print(f"{i}/{n}", flush=True)
    ff.stdin.close(); ff.wait()
    print("done", out, n / FPS)

if __name__ == "__main__":
    main()
