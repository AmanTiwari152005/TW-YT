"""Tech Webbed - "5 SEO Rules" talking-head Reel.

Presenter cut out (matte.py) and placed in a light studio set; each rule gets a
dashboard-style panel (search results, performance report, links report,
page-speed, analytics). Word-level captions from transcribe.py.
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
INK = hx("#111827"); MUTED = hx("#6B7280"); LINE = hx("#E5E9F0"); WHITE = hx("#FFFFFF")
BLUE = hx("#0096E6"); BLUE_D = hx("#0B63B5"); RED = hx("#E31E24"); GREEN = hx("#12A150"); YEL = hx("#FDC52F"); ORA = hx("#F7941E")
G_BLUE = hx("#4285F4"); G_PURP = hx("#5E35B1"); G_TEAL = hx("#00897B"); G_ORA = hx("#E8710A"); LINKC = hx("#1A0DAB"); URLC = hx("#188038")
RULE_COL = [BLUE, YEL, ORA, RED, GREEN]
RULE_NAME = ["Search intent", "Click-worthy titles", "Internal links", "Mobile-first", "Fresh content"]

# ------------------------------------------------------------------ transcript -> corrected words
def build_words():
    raw = json.load(open(os.path.join(HERE, "out", "asr.json")))["words"]
    fix = {"5": "five", "SU": "SEO", "ESO": "SEO", "Esso": "SEO", "Web": "Webbed", "websites": "website", "1.": "one."}
    nums = {"2.": "two.", "3.": "three.", "4.": "four."}
    out = []
    for w in raw:
        s, txt = w["s"], w["w"]
        if txt in nums:
            out.append({"w": "Number", "s": s}); out.append({"w": nums[txt], "s": s + 0.26}); continue
        if txt == "Regularly":
            out.append({"w": "Number", "s": 17.05}); out.append({"w": "five.", "s": 17.36})
        out.append({"w": fix.get(txt, txt), "s": s})
    for i, w in enumerate(out):
        nxt = out[i + 1]["s"] if i + 1 < len(out) else w["s"] + 0.5
        w["e"] = min(nxt, w["s"] + 0.6)
    return out
WORDS = build_words()
def wt(word, after=0.0):
    for w in WORDS:
        if w["w"].strip(".,?").lower() == word.strip(".,?").lower() and w["s"] >= after: return w["s"]
    raise KeyError(word)
R_START = [wt("Number", 4), wt("Number", 8), wt("Number", 11), wt("Number", 14), wt("Number", 16.8)]
CTA = wt("SEO", 20); FOLLOW = wt("Follow")
SRC_DUR = 27.6; TOTAL = 27.5
BREAKS = ["Want", "Stop", "Number", "not", "Number", "that", "Number", "Number", "Number", "SEO", "it's", "Follow"]
def chunks():
    idx, starts, k = [], [], 0
    for i, w in enumerate(WORDS):
        if k < len(BREAKS) and w["w"].strip(".,?") == BREAKS[k] and (not starts or w["s"] > WORDS[starts[-1]]["s"] + 0.5):
            starts.append(i); k += 1
    starts.append(len(WORDS))
    return [list(range(starts[j], starts[j + 1])) for j in range(len(starts) - 1)]
CHUNKS = chunks()
EMPH = {"google?", "five", "seo", "search", "intent,", "compelling", "titles", "clicks.", "internal", "links.", "mobile", "update",
        "outdated", "fundamentals", "tech", "webbed"}

# ------------------------------------------------------------------ easing / helpers
def cl(x): return min(1.0, max(0.0, x))
def eout(x): x = cl(x); return 1 - (1 - x) ** 3
def eio(x): x = cl(x); return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def back(x, c=1.6): x = cl(x); return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, x): return a + (b - a) * x
def src(c, col, a=1.0): c.set_source_rgba(col[0], col[1], col[2], col[3] * a)
def rr(c, x, y, w, h, r):
    r = max(0.1, min(r, w / 2, h / 2))
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()
def shadow(c, x, y, w, h, r, a=0.10, spread=22, dy=18):
    for i in range(6):
        k = i / 5; c.set_source_rgba(0.06, 0.1, 0.2, a * (1 - k) * 0.35)
        rr(c, x - spread * k, y - spread * k + dy, w + 2 * spread * k, h + 2 * spread * k, r + spread * k); c.fill()
def card(c, x, y, w, h, r=28, fill=WHITE, sh=True, a=1.0):
    if a <= 0: return
    if sh: shadow(c, x, y, w, h, r, 0.10 * a)
    src(c, fill, a); rr(c, x, y, w, h, r); c.fill()

@lru_cache(maxsize=6000)
def timg(s, font, size, col, tracking=0):
    f = ImageFont.truetype(font, size); asc, desc = f.getmetrics()
    if not tracking:
        l, t_, r_, b_ = f.getbbox(s)
        im = Image.new("RGBA", (max(1, r_ - l) + 12, asc + desc + 12), (0, 0, 0, 0)); ImageDraw.Draw(im).text((6 - l, 6), s, font=f, fill=col)
    else:
        tw = int(sum(f.getlength(ch) + tracking for ch in s)) + 14
        im = Image.new("RGBA", (tw, asc + desc + 12), (0, 0, 0, 0)); d = ImageDraw.Draw(im); x = 6
        for ch in s: d.text((x, 6), ch, font=f, fill=col); x += f.getlength(ch) + tracking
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

def check(c, x, y, s, col=WHITE, a=1.0):
    src(c, col, a); c.set_line_width(s * 0.22); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(x - s * 0.45, y + s * 0.02); c.line_to(x - s * 0.12, y + s * 0.34); c.line_to(x + s * 0.48, y - s * 0.32); c.stroke()
def cross(c, x, y, s, col=WHITE, a=1.0):
    src(c, col, a); c.set_line_width(s * 0.22); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(x - s * 0.35, y - s * 0.35); c.line_to(x + s * 0.35, y + s * 0.35); c.move_to(x + s * 0.35, y - s * 0.35); c.line_to(x - s * 0.35, y + s * 0.35); c.stroke()
def badge(c, x, y, r, ok, a=1.0):
    src(c, GREEN if ok else RED, a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    (check if ok else cross)(c, x, y, r * 0.95, WHITE, a)
def magnifier(c, x, y, r, col, a=1.0, lw=4):
    src(c, col, a); c.set_line_width(lw); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.arc(x, y, r, 0, 2 * math.pi); c.stroke(); c.move_to(x + r * 0.72, y + r * 0.72); c.line_to(x + r * 1.5, y + r * 1.5); c.stroke()
def pointer(c, x, y, a=1.0, press=0.0):
    if a <= 0: return
    r = 34 * (1 - 0.15 * press)
    c.set_source_rgba(0, 0, 0, 0.14 * a); c.arc(x + 4, y + 7, r, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, 0.95 * a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    src(c, INK, a); c.set_line_width(5); c.arc(x, y, r, 0, 2 * math.pi); c.stroke()
def ripple(c, x, y, k, col=BLUE):
    if 0 < k < 1: src(c, col, 0.5 * (1 - k)); c.set_line_width(5); c.arc(x, y, 30 + 100 * k, 0, 2 * math.pi); c.stroke()

@lru_cache(maxsize=2)
def logo_surface(width):
    im = Image.open(os.path.join(HERE, "logo_techwebbed.png")).convert("RGBA"); im = im.crop(im.getbbox())
    im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    arr = np.array(im).astype(np.float32); bgra = arr[..., [2, 1, 0, 3]]; bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

# ------------------------------------------------------------------ set / background
@lru_cache(maxsize=1)
def bg_surface():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, *hx("#F8FAFD")[:3]); g.add_color_stop_rgb(1, *hx("#E7F1FA")[:3])
    c.set_source(g); c.paint()
    for cx, cy, r, col, a in ((120, 420, 520, BLUE, 0.10), (1000, 300, 420, YEL, 0.10), (980, 1500, 560, BLUE, 0.08), (60, 1700, 420, ORA, 0.06)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, r); rg.add_color_stop_rgba(0, col[0], col[1], col[2], a); rg.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
        c.set_source(rg); c.arc(cx, cy, r, 0, 2 * math.pi); c.fill()
    # perspective floor grid
    hz = 1240
    for i in range(-14, 15):
        c.move_to(540 + i * 22, hz); c.line_to(540 + i * 260, H)
    for k in range(1, 12):
        y = hz + (H - hz) * (k / 11) ** 1.8; c.move_to(0, y); c.line_to(W, y)
    c.set_source_rgba(0.0, 0.45, 0.75, 0.06); c.set_line_width(1.5); c.stroke()
    # fine dot grid upper area
    c.set_source_rgba(0.3, 0.4, 0.55, 0.10)
    for y in range(40, hz, 40):
        for x in range(20, W, 40): c.arc(x, y, 1.4, 0, 2 * math.pi); c.fill()
    return s

# ------------------------------------------------------------------ presenter layout
def presenter_layout(t):
    """returns scale, x offset, y offset for the 1080x1920 cut-out."""
    hook = (1.0, 0, 90); rules = (0.6, 216, 860)
    k = eio((t - (R_START[0] - 0.35)) / 0.55)
    return tuple(lerp(a, b, k) for a, b in zip(hook, rules))

def draw_presenter(c, t, fg, al):
    s, ox, oy = presenter_layout(t)
    push = 1 + 0.015 * math.sin(t * 0.4)
    rgb = fg.astype(np.float32); a = al.astype(np.float32)[..., None] / 255
    bgra = np.empty((H, W, 4), np.uint8)
    bgra[..., :3] = (rgb[..., ::-1] * a).astype(np.uint8); bgra[..., 3] = al
    surf = cairo.ImageSurface.create_for_data(bytearray(bgra.tobytes()), cairo.FORMAT_ARGB32, W, H, W * 4)
    # soft glow + floor shadow
    cx, cy = ox + 540 * s, oy + 820 * s
    rg = cairo.RadialGradient(cx, cy, 0, cx, cy, 520 * s); rg.add_color_stop_rgba(0, 1, 1, 1, 0.9); rg.add_color_stop_rgba(1, 1, 1, 1, 0)
    c.set_source(rg); c.arc(cx, cy, 520 * s, 0, 2 * math.pi); c.fill()
    c.save(); c.translate(ox + 540 * s * (1 - push), oy); c.scale(s * push, s * push)
    c.set_source_surface(surf, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint(); c.restore()

# ------------------------------------------------------------------ top tracker
def tracker(c, t):
    ri = rule_at(t)
    if t < R_START[0] - 0.2: return
    a = eout((t - R_START[0] + 0.2) / 0.4)
    card(c, 70, 170, 940, 118, 59, WHITE, True, a)
    done_all = t >= CTA - 0.1
    label = "ALL 5 RULES" if done_all else f"SEO RULE {ri + 1}/5"
    text(c, label, P8, 30, INK, 120, 229, "lm", a, tracking=2)
    x0, w = 470, 96
    for i in range(5):
        x = x0 + i * (w + 12); full = 1 if (i < ri or done_all) else (cl((t - R_START[i]) / 0.5) if i == ri else 0)
        src(c, LINE, a); rr(c, x, 220, w, 18, 9); c.fill()
        if full > 0: src(c, RULE_COL[i], a); rr(c, x, 220, w * full, 18, 9); c.fill()

def rule_at(t):
    ri = -1
    for i, s in enumerate(R_START):
        if t >= s - 0.15: ri = i
    return ri

# ------------------------------------------------------------------ panel frame
PX, PY, PW, PH = 70, 320, 940, 800
def panel_frame(c, a, title, sub, col, num=None):
    card(c, PX, PY, PW, PH, 40, WHITE, True, a)
    src(c, hx("#F5F7FA"), a); c.save(); rr(c, PX, PY, PW, PH, 40); c.clip(); c.rectangle(PX, PY, PW, 92); c.fill(); c.restore()
    src(c, LINE, a); c.rectangle(PX, PY + 92, PW, 2); c.fill()
    if num is not None:
        src(c, col, a); c.arc(PX + 62, PY + 46, 28, 0, 2 * math.pi); c.fill()
        text(c, str(num), P8, 30, INK if col == YEL else WHITE, PX + 62, PY + 47, "mm", a)
    text(c, title, P8, 32, INK, PX + 108, PY + 38, "lm", a)
    text(c, sub, P6, 20, MUTED, PX + 108, PY + 70, "lm", a)
    for i, cc in enumerate((hx("#FF5F57"), hx("#FEBC2E"), hx("#28C840"))):
        src(c, cc, a); c.arc(PX + PW - 110 + i * 30, PY + 46, 8, 0, 2 * math.pi); c.fill()

def search_bar(c, x, y, w, q, a, caret=False):
    card(c, x, y, w, 76, 38, WHITE, True, a); src(c, LINE, a); c.set_line_width(2); rr(c, x, y, w, 76, 38); c.stroke()
    magnifier(c, x + 44, y + 34, 12, MUTED, a)
    text(c, q, P5, 28, INK, x + 80, y + 39, "lm", a)
    if caret:
        src(c, G_BLUE, a); c.rectangle(x + 84 + text_w(q, P5, 28), y + 20, 3, 38); c.fill()

def serp(c, x, y, w, url, title, desc, a, title_col=LINKC, size=30):
    src(c, hx("#E8EEF7"), a); c.arc(x + 18, y + 18, 18, 0, 2 * math.pi); c.fill()
    text(c, url, P5, 19, URLC, x + 48, y + 18, "lm", a)
    text(c, title, P6, size, title_col, x, y + 62, "lm", a)
    text(c, desc, P5, 20, MUTED, x, y + 102, "lm", a)

# ------------------------------------------------------------------ rule panels
def p_rule1(c, t, a):
    st = R_START[0]
    panel_frame(c, a, "Search intent", "What is the searcher really looking for?", BLUE, 1)
    q = "best running shoes for flat feet"; t0 = st + 0.9
    n = int(len(q) * cl((t - t0) / 1.2))
    search_bar(c, PX + 40, PY + 130, PW - 80, q[:n], a, caret=(t < t0 + 1.5 and int(t * 4) % 2 == 0))
    ki = eout((t - wt("intent,")) / 0.35)
    for i, (lab, on) in enumerate((("Learn", False), ("Compare", True), ("Buy", False))):
        x = PX + 40 + i * 210; y = PY + 250
        if on and ki > 0:
            src(c, BLUE, a * ki); rr(c, x, y, 190, 60, 30); c.fill()
            text(c, lab, P7, 24, WHITE, x + 95, y + 31, "mm", a * ki)
        else:
            src(c, LINE, a); c.set_line_width(3); rr(c, x, y, 190, 60, 30); c.stroke()
            text(c, lab, P6, 24, MUTED, x + 95, y + 31, "mm", a)
    text(c, "intent detected", P6, 20, BLUE, PX + 700, PY + 281, "lm", a * ki)
    kb = eout((t - wt("intent,") - 0.1) / 0.4)
    yb = PY + 350 + (1 - kb) * 20
    card(c, PX + 40, yb, PW - 80, 170, 22, hx("#F3FBF6"), False, a * kb)
    serp(c, PX + 70, yb + 22, PW - 140, "runnerslab.com › reviews", "7 Best Shoes for Flat Feet (Tested)", "We tested 32 pairs on real runners with flat feet...", a * kb)
    badge(c, PX + PW - 90, yb + 50, 26, True, a * kb)
    text(c, "Matches intent", P7, 20, GREEN, PX + PW - 130, yb + 50, "rm", a * kb)
    ka = eout((t - wt("not")) / 0.4)
    ya = PY + 550 + (1 - ka) * 20
    card(c, PX + 40, ya, PW - 80, 170, 22, hx("#FDF3F3"), False, a * ka)
    serp(c, PX + 70, ya + 22, PW - 140, "shoestore.com", "Shoes | Running Shoes | Buy Shoes", "shoes running shoes cheap shoes best shoes shoes...", a * ka, hx("#8A8FA3"))
    badge(c, PX + PW - 90, ya + 50, 26, False, a * ka)
    text(c, "Just keywords", P7, 20, RED, PX + PW - 130, ya + 50, "rm", a * ka)
    ks = cl((t - wt("keywords.")) / 0.4)
    if ks > 0:
        src(c, RED, a * 0.85); c.set_line_width(5); tw = text_w("Shoes | Running Shoes | Buy Shoes", P6, 30)
        c.move_to(PX + 70, ya + 84); c.line_to(PX + 70 + tw * ks, ya + 84); c.stroke()

def metric_tile(c, x, y, w, h, col, label, value, a):
    src(c, col, a); rr(c, x, y, w, h, 16); c.fill()
    text(c, label, P6, 18, hx("#FFFFFF", 0.9), x + 18, y + 30, "lm", a)
    text(c, value, P8, 40, WHITE, x + 18, y + h - 38, "lm", a)

def p_rule2(c, t, a):
    st = R_START[1]
    panel_frame(c, a, "Search performance", "Same page, better title", YEL, 2)
    k = eout((t - wt("compelling")) / 1.6)
    tiles = [(G_BLUE, "Total clicks", f"{int(lerp(120, 1240, k)):,}"), (G_PURP, "Impressions", "14.8K"),
             (G_TEAL, "Average CTR", f"{lerp(0.8, 8.4, k):.1f}%"), (G_ORA, "Avg. position", "4.2")]
    for i, (col, lab, val) in enumerate(tiles):
        metric_tile(c, PX + 40 + i * 218, PY + 125, 200, 150, col, lab, val, a)
    # chart
    cx0, cy0, cw, ch = PX + 50, PY + 300, PW - 100, 190
    src(c, LINE, a); c.set_line_width(2)
    for i in range(4): c.move_to(cx0, cy0 + i * ch / 3); c.line_to(cx0 + cw, cy0 + i * ch / 3)
    c.stroke()
    n = 40; pts = []
    for i in range(n + 1):
        u = i / n; base = 0.18 + 0.03 * math.sin(u * 17)
        lift = eout((u - 0.55) / 0.45) * 0.65 * k
        pts.append((cx0 + u * cw, cy0 + ch - (base + lift) * ch))
    reveal = cl((t - st) / 1.0)
    m = max(2, int(len(pts) * reveal))
    src(c, G_BLUE, a); c.set_line_width(5); c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(*pts[0]); [c.line_to(*p) for p in pts[1:m]]; c.stroke()
    # title before / after
    y = PY + 530
    kk = eout((t - wt("compelling")) / 0.45)
    card(c, PX + 40, y, PW - 80, 230, 22, hx("#F7F9FC"), False, a)
    text(c, "BEFORE", P7, 18, RED, PX + 70, y + 34, "lm", a * (1 - kk), tracking=2)
    text(c, "AFTER", P7, 18, GREEN, PX + 70, y + 34, "lm", a * kk, tracking=2)
    serp(c, PX + 70, y + 62, PW - 140, "yourbusiness.com", "Home | ABC Services", "Welcome to our website. We provide services...", a * (1 - kk), LINKC)
    serp(c, PX + 70, y + 62 + (1 - kk) * 16, PW - 140, "yourbusiness.com › guide", "7 Website Mistakes Costing You Leads", "Fix these in a weekend. Free checklist inside.", a * kk, LINKC)
    kc = back((t - wt("clicks.")) / 0.4)
    if kc > 0:
        c.save(); c.translate(PX + PW - 130, y + 40); c.scale(max(kc, 0.03), max(kc, 0.03))
        src(c, GREEN); rr(c, -80, -26, 160, 52, 26); c.fill(); text(c, "CTR x10", P8, 24, WHITE, 0, 1, "mm"); c.restore()

NODES = [("Home", 540, 640, BLUE), ("Services", 250, 760, ORA), ("Pricing", 820, 760, ORA),
         ("Blog: SEO guide", 270, 960, GREEN), ("Blog: Ads tips", 580, 1010, GREEN), ("Contact", 860, 950, RED)]
EDGES = [(0, 1), (0, 2), (1, 3), (3, 4), (4, 2), (3, 1), (4, 5), (2, 5), (0, 4), (3, 5)]
def p_rule3(c, t, a):
    st = R_START[2]
    panel_frame(c, a, "Links report", "Top internally linked pages", ORA, 3)
    kl = cl((t - wt("internal") + 0.2) / 1.4)
    ne = len(EDGES)
    for j, (i0, i1) in enumerate(EDGES):
        k = cl(kl * ne - j)
        if k <= 0: continue
        x0, y0 = NODES[i0][1] + PX - 70, NODES[i0][2]; x1, y1 = NODES[i1][1] + PX - 70, NODES[i1][2]
        src(c, BLUE, 0.55 * a); c.set_line_width(4); c.move_to(x0, y0); c.line_to(lerp(x0, x1, eout(k)), lerp(y0, y1, eout(k))); c.stroke()
        if k >= 1:
            u = (t * 0.9 + j * 0.37) % 1
            src(c, YEL, a); c.arc(lerp(x0, x1, u), lerp(y0, y1, u), 7, 0, 2 * math.pi); c.fill()
    for i, (lab, x, y, col) in enumerate(NODES):
        kn = back((t - st - 0.3 - i * 0.08) / 0.35)
        if kn <= 0: continue
        x += PX - 70
        tw = text_w(lab, P7, 22) + 56
        c.save(); c.translate(x, y); c.scale(max(kn, 0.03), max(kn, 0.03))
        shadow(c, -tw / 2, -32, tw, 64, 32, 0.12)
        src(c, WHITE); rr(c, -tw / 2, -32, tw, 64, 32); c.fill()
        src(c, col); c.arc(-tw / 2 + 28, 0, 9, 0, 2 * math.pi); c.fill()
        text(c, lab, P7, 22, INK, -tw / 2 + 44, 1, "lm"); c.restore()
    links = int(lerp(3, 32, kl))
    card(c, PX + 40, PY + 125, 300, 120, 20, hx("#FFF5E8"), False, a)
    text(c, "Internal links", P6, 20, MUTED, PX + 66, PY + 160, "lm", a)
    text(c, str(links), P8, 48, G_ORA, PX + 66, PY + 210, "lm", a)
    kk = eout((t - wt("links.")) / 0.4)
    card(c, PX + 360, PY + 125, 540, 120, 20, hx("#EEF8F1"), False, a * kk)
    text(c, "Google finds & ranks", P7, 24, GREEN, PX + 386, PY + 165, "lm", a * kk)
    text(c, "every page faster", P7, 24, GREEN, PX + 386, PY + 205, "lm", a * kk)

def gauge(c, x, y, r, v, a):
    col = RED if v < 50 else (ORA if v < 90 else GREEN)
    src(c, LINE, a); c.set_line_width(22); c.arc(x, y, r, 0, 2 * math.pi); c.stroke()
    src(c, col, a); c.set_line_cap(cairo.LINE_CAP_ROUND); c.arc(x, y, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * v / 100); c.stroke()
    c.set_line_cap(cairo.LINE_CAP_BUTT)
    text(c, str(int(v)), P8, 84, col, x, y + 2, "mm", a)
    return col

def p_rule4(c, t, a):
    st = R_START[3]
    panel_frame(c, a, "Page speed · Mobile", "Core Web Vitals assessment", RED, 4)
    k = eio((t - wt("mobile")) / 1.3)
    # phone
    px, py, pw, ph = PX + 60, PY + 130, 300, 620
    shadow(c, px, py, pw, ph, 46, 0.14)
    src(c, INK, a); rr(c, px, py, pw, ph, 46); c.fill(); src(c, WHITE, a); rr(c, px + 12, py + 12, pw - 24, ph - 24, 36); c.fill()
    c.save(); rr(c, px + 12, py + 12, pw - 24, ph - 24, 36); c.clip()
    if k < 0.5:   # broken desktop layout squeezed
        for i in range(9):
            src(c, hx("#D9DEE6"), a); c.rectangle(px + 24 + (i % 3) * 82, py + 60 + (i // 3) * 70, 74, 54); c.fill()
        text(c, "tiny text you can't read", P5, 13, MUTED, px + 30, py + 300, "lm", a)
        src(c, hx("#C9CFD8"), a); rr(c, px + 200, py + 330, 60, 24, 6); c.fill()
    else:
        src(c, hx("#E8F4FD"), a); c.rectangle(px + 12, py + 12, pw - 24, 230); c.fill()
        text(c, "Fast. Clear.", P8, 30, INK, px + 34, py + 290, "lm", a)
        text(c, "Made for thumbs.", P8, 30, BLUE, px + 34, py + 330, "lm", a)
        src(c, ORA, a); rr(c, px + 34, py + 380, pw - 68, 70, 35); c.fill()
        text(c, "Call now", P8, 26, WHITE, px + pw / 2, py + 416, "mm", a)
    c.restore()
    v = lerp(38, 96, k)
    col = gauge(c, PX + 640, PY + 300, 120, v, a)
    text(c, "Performance", P7, 24, MUTED, PX + 640, PY + 460, "mm", a)
    rows = [("LCP", "4.8 s", "1.6 s"), ("INP", "420 ms", "110 ms"), ("CLS", "0.31", "0.03")]
    for i, (m_, b, g_) in enumerate(rows):
        y = PY + 530 + i * 70
        ok = k > 0.5 + i * 0.12
        src(c, GREEN if ok else RED, a); c.arc(PX + 450, y, 10, 0, 2 * math.pi); c.fill()
        text(c, m_, P7, 26, INK, PX + 476, y + 1, "lm", a)
        text(c, g_ if ok else b, P8, 26, GREEN if ok else RED, PX + 860, y + 1, "rm", a)
    kb = eout((t - wt("users.")) / 0.4)
    text(c, "60%+ of searches happen on phones", P6, 20, MUTED, PX + 640, PY + 750, "mm", a * kb)

def p_rule5(c, t, a):
    st = R_START[4]
    panel_frame(c, a, "Analytics · Organic traffic", "Sessions from search, last 12 months", GREEN, 5)
    # blog card
    ku = cl((t - wt("update") - 0.05) / 0.4)
    card(c, PX + 40, PY + 125, PW - 80, 130, 22, hx("#F7F9FC"), False, a)
    text(c, "Blog: How to choose a web designer", P7, 26, INK, PX + 70, PY + 168, "lm", a)
    text(c, "Last updated: March 2022", P6, 22, RED, PX + 70, PY + 214, "lm", a * (1 - ku))
    text(c, "Updated today · new stats & examples", P6, 22, GREEN, PX + 70, PY + 214, "lm", a * ku)
    if ku > 0:
        kb = back(ku)
        c.save(); c.translate(PX + PW - 120, PY + 190); c.scale(max(kb, 0.03), max(kb, 0.03))
        src(c, GREEN); rr(c, -78, -28, 156, 56, 28); c.fill(); text(c, "UPDATED", P8, 22, WHITE, 0, 1, "mm"); c.restore()
    # chart
    cx0, cy0, cw, ch = PX + 70, PY + 320, PW - 140, 380
    src(c, LINE, a); c.set_line_width(2)
    for i in range(5): c.move_to(cx0, cy0 + i * ch / 4); c.line_to(cx0 + cw, cy0 + i * ch / 4)
    c.stroke()
    months = "J F M A M J J A S O N D".split()
    for i, mth in enumerate(months): text(c, mth, P6, 18, MUTED, cx0 + i * cw / 11, cy0 + ch + 28, "mm", a)
    upd = 0.62
    def val(u):
        if u < upd: return 0.72 - 0.55 * (u / upd) + 0.03 * math.sin(u * 30)
        return 0.17 + 0.75 * eout((u - upd) / (1 - upd)) + 0.02 * math.sin(u * 25)
    rv = cl((t - st) / 1.0) * upd + (1 - upd) * eio((t - wt("outdated")) / 1.3)
    n = 60; m = max(2, int(n * rv))
    path = [(cx0 + (i / n) * cw, cy0 + ch - val(i / n) * ch) for i in range(m + 1)]
    c.move_to(path[0][0], cy0 + ch); [c.line_to(*p) for p in path]; c.line_to(path[-1][0], cy0 + ch); c.close_path()
    gr = cairo.LinearGradient(0, cy0, 0, cy0 + ch); gr.add_color_stop_rgba(0, *G_BLUE[:3], 0.25 * a); gr.add_color_stop_rgba(1, *G_BLUE[:3], 0)
    c.set_source(gr); c.fill()
    src(c, G_BLUE, a); c.set_line_width(5); c.move_to(*path[0]); [c.line_to(*p) for p in path[1:]]; c.stroke()
    if rv > upd:
        xu = cx0 + upd * cw
        src(c, GREEN, a); c.set_line_width(3); c.set_dash([10, 8]); c.move_to(xu, cy0); c.line_to(xu, cy0 + ch); c.stroke(); c.set_dash([])
        text(c, "Content updated", P7, 20, GREEN, xu + 12, cy0 + 20, "lm", a)
        if rv > 0.97:
            kp = back((t - wt("content.") - 0.2) / 0.4)
            c.save(); c.translate(cx0 + cw - 70, cy0 + 50); c.scale(max(kp, 0.03), max(kp, 0.03))
            src(c, GREEN); rr(c, -76, -26, 152, 52, 26); c.fill(); text(c, "+212%", P8, 26, WHITE, 0, 1, "mm"); c.restore()

RULE_PANELS = [p_rule1, p_rule2, p_rule3, p_rule4, p_rule5]

def p_cta(c, t, a):
    st = CTA
    if t < FOLLOW - 0.1:
        panel_frame(c, a, "SEO checklist", "No shortcuts. Just the fundamentals.", BLUE, None)
        ks = eout((t - wt("shortcuts,")) / 0.35)
        card(c, PX + 40, PY + 125, PW - 80, 96, 48, hx("#FDF1F1"), False, a)
        text(c, "Shortcuts & hacks", P7, 30, hx("#9AA1AE"), PX + 90, PY + 174, "lm", a)
        if ks > 0:
            src(c, RED, a); c.set_line_width(5); c.move_to(PX + 90, PY + 174); c.line_to(PX + 90 + text_w("Shortcuts & hacks", P7, 30) * ks, PY + 174); c.stroke()
            badge(c, PX + PW - 100, PY + 173, 26, False, a * ks)
        for i, nm in enumerate(RULE_NAME):
            y = PY + 270 + i * 96
            ki = eout((t - wt("fundamentals") + 0.6 - i * 0.18) / 0.3)
            src(c, hx("#F5F8FC"), a); rr(c, PX + 40, y, PW - 80, 80, 40); c.fill()
            src(c, RULE_COL[i], a); c.arc(PX + 90, y + 40, 24, 0, 2 * math.pi); c.fill()
            text(c, str(i + 1), P8, 24, INK if i == 1 else WHITE, PX + 90, y + 41, "mm", a)
            text(c, nm, P7, 30, INK, PX + 134, y + 41, "lm", a)
            if ki > 0: badge(c, PX + PW - 100, y + 40, 24 * back(ki), True, a)
    else:
        k = eout((t - FOLLOW + 0.1) / 0.4)
        card(c, PX, PY, PW, PH, 40, WHITE, True, a)
        surf, lw, lh = logo_surface(700)
        c.set_source_surface(surf, 540 - lw / 2, PY + 90 + (1 - k) * 20); c.paint_with_alpha(k * a)
        text(c, "More SEO tips every week", P7, 34, INK, 540, PY + 400, "mm", k * a)
        tap = wt("Follow") + 0.55; fol = t > tap
        kb = back((t - FOLLOW) / 0.4)
        if kb > 0:
            c.save(); c.translate(540, PY + 540); c.scale(max(kb, 0.03), max(kb, 0.03))
            shadow(c, -220, -50, 440, 100, 50, 0.18)
            src(c, GREEN if fol else BLUE); rr(c, -220, -50, 440, 100, 50); c.fill()
            if fol: check(c, -110, 0, 30, WHITE)
            text(c, "Following" if fol else "+  Follow", P8, 40, WHITE, 20 if fol else 0, 2, "mm"); c.restore()
        if t > FOLLOW + 0.1:
            pointer(c, 735, lerp(PY + 720, PY + 575, eout((t - FOLLOW - 0.1) / 0.4)), a * cl((t - FOLLOW) / 0.2), 1 if fol else 0)
            ripple(c, 735, PY + 575, (t - tap) / 0.6, GREEN)
        text(c, "techwebbed.com", P7, 30, MUTED, 540, PY + 700, "mm", k * a)

# ------------------------------------------------------------------ hook (0 - rule 1)
def hook(c, t, behind):
    k_out = cl((t - (R_START[0] - 0.3)) / 0.35)
    a = 1 - k_out
    if a <= 0: return
    t_stop = wt("Stop")
    if behind:
        kt = back((t - t_stop + 0.05) / 0.45)
        if kt > 0:
            c.save(); c.translate(540, 520); c.scale(lerp(1.25, 1, cl(kt)), lerp(1.25, 1, cl(kt)))
            text(c, "5 SEO", P8, 230, BLUE_D, 0, -120, "mm", a * cl(kt * 2))
            text(c, "RULES", P8, 250, INK, 0, 110, "mm", a * cl(kt * 2), tracking=6)
            c.restore()
        return
    # search card on top: your site climbs to #1
    kc = eout(t / 0.35) * (1 - eout((t - t_stop) / 0.3))
    if kc > 0:
        x, y, w, h = 90, 190 - (1 - kc) * 40, 900, 330
        card(c, x, y, w, h, 34, WHITE, True, kc)
        search_bar(c, x + 30, y + 24, w - 60, "how to rank higher on google", kc)
        rank = 9 - int(8 * eio((t - wt("rank")) / 1.0))
        text(c, "yourwebsite.com", P5, 22, URLC, x + 40, y + 150, "lm", kc)
        text(c, "Your Business — Services You Trust", P6, 30, LINKC, x + 40, y + 196, "lm", kc)
        text(c, "Page 1 · above every competitor" if rank == 1 else f"Page {1 if rank < 10 else 2}", P5, 22, MUTED, x + 40, y + 240, "lm", kc)
        col = GREEN if rank == 1 else ORA
        src(c, col, kc); c.arc(x + w - 100, y + 200, 58, 0, 2 * math.pi); c.fill()
        text(c, f"#{rank}", P8, 48, WHITE, x + w - 100, y + 202, "mm", kc)

# ------------------------------------------------------------------ captions
def caption(c, t):
    ci = 0
    for i, ch in enumerate(CHUNKS):
        if t >= WORDS[ch[0]]["s"] - 0.1: ci = i
    ws = [WORDS[i] for i in CHUNKS[ci]]
    if t > ws[-1]["e"] + 1.2: return
    size = 54; lines, cur, cw = [], [], 0
    for w in ws:
        wd = text_w(w["w"], P8, size) + 22
        if cur and cw + wd > 900: lines.append((cur, cw)); cur, cw = [], 0
        cur.append((w, wd)); cw += wd
    if cur: lines.append((cur, cw))
    hookish = t < R_START[0] - 0.3
    y = 1560 if hookish else 1530
    for ln, lw in lines:
        x = (W - lw + 22) / 2
        kl = eout((t - ln[0][0]["s"] + 0.08) / 0.18)
        if kl > 0:
            vis = 0.0; acc = 0.0
            for w, wd in ln:
                kw = eout((t - w["s"] + 0.05) / 0.14)
                if kw > 0: vis = acc + (wd - 22) * kw + 22 * kw
                acc += wd
            vis = max(vis, 60)
            c.save(); c.set_source_rgba(1, 1, 1, 0.92 * kl); rr(c, x - 30, y - 46, vis + 38, 92, 26); c.fill(); c.restore()
        for w, wd in ln:
            k = eout((t - w["s"] + 0.05) / 0.14)
            if k > 0:
                active = w["s"] - 0.03 <= t < w["e"]
                emph = w["w"].lower() in EMPH
                tw = wd - 22
                if active:
                    src(c, YEL, k); rr(c, x - 10, y - 36, tw + 20, 72, 14); c.fill()
                    text(c, w["w"], P8, size, INK, x, y + 2, "lm", k)
                else:
                    text(c, w["w"], P8, size, BLUE_D if emph else INK, x, y + 2 + (1 - k) * 10, "lm", k)
            x += wd
        y += 100

# ------------------------------------------------------------------ frame
def panels(c, t):
    ri = rule_at(t)
    if t >= CTA - 0.15:
        k = eout((t - CTA + 0.15) / 0.4)
        if k < 1: RULE_PANELS[4](c, t, 1 - k)
        c.save(); c.translate(0, (1 - k) * 60); p_cta(c, t, k); c.restore(); return
    if ri < 0: return
    k = eout((t - R_START[ri] + 0.15) / 0.4)
    if ri > 0 and k < 1:
        c.save(); c.translate(0, -k * 40); RULE_PANELS[ri - 1](c, t, 1 - k); c.restore()
    c.save(); c.translate(0, (1 - k) * 70); RULE_PANELS[ri](c, t, k); c.restore()

def render_frame(args):
    f, fg, al = args
    t = f / FPS
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(surf)
    c.set_source_surface(bg_surface(), 0, 0); c.paint()
    hook(c, t, True)
    fgA = np.frombuffer(fg, np.uint8).reshape(H, W, 3); alA = np.frombuffer(al, np.uint8).reshape(H, W)
    if t >= R_START[0] - 0.35:
        draw_presenter(c, t, fgA, alA)   # presenter sits in front of the panel edge
        panels(c, t)
        # re-draw head/shoulders over the panel bottom for depth
        s, ox, oy = presenter_layout(t)
        c.save(); c.rectangle(0, PY + PH - 40, W, H); c.clip(); draw_presenter(c, t, fgA, alA); c.restore()
    else:
        draw_presenter(c, t, fgA, alA)
    hook(c, t, False)
    tracker(c, t)
    caption(c, t)
    surf.flush()
    arr = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    return np.ascontiguousarray(arr[..., [2, 1, 0]]).tobytes()

def frames(n, start=0):
    d1 = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{start / FPS:.3f}", "-i", os.path.join(HERE, "out", "fgr.mp4"), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    d2 = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{start / FPS:.3f}", "-i", os.path.join(HERE, "out", "alpha.mkv"), "-f", "rawvideo", "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE)
    last = None
    for i in range(n):
        fg = d1.stdout.read(W * H * 3); al = d2.stdout.read(W * H)
        if len(fg) < W * H * 3 or len(al) < W * H:
            fg, al = last
        last = (fg, al)
        yield (start + i, fg, al)

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out", "video_noaudio.mp4")
    if len(sys.argv) > 2:
        for tt in sys.argv[2:]:
            f = int(float(tt) * FPS); args = next(frames(1, f))
            Image.frombytes("RGB", (W, H), render_frame(args)).save(out.replace(".png", f"_{tt}.png"))
        return
    n = int(TOTAL * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
                           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
    gen = frames(n); done = 0
    with Pool(4) as pool:
        while done < n:
            batch = [next(gen) for _ in range(min(24, n - done))]
            for fr in pool.map(render_frame, batch, chunksize=6): ff.stdin.write(fr)
            done += len(batch)
            if done % 240 < 24: print(f"{done}/{n}", flush=True)
    ff.stdin.close(); ff.wait(); print("done", out, n / FPS)

if __name__ == "__main__":
    main()
