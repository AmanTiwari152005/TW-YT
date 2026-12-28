"""Tech Webbed - "December Core Update: 5 things to do" Reel.

Editorial newsroom look: paper background with newsprint rules, a masthead,
ink-bordered cards with hard offset shadows, serif headlines and a white
"sticker" outline around the cut-out presenter. Each step gets a
dashboard-style card (status page, Search Console compare, SERP, article,
page list, trend chart).
"""
import json, math, os, subprocess, sys
from functools import lru_cache

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
F = lambda n: os.path.join(HERE, "fonts", n)
P5, P6, P7, P8 = (F(f"poppins-latin-{w}-normal.woff") for w in (500, 600, 700, 800))
SERIF = F("playfair-display-latin-700-italic.woff"); SERIF5 = F("playfair-display-latin-500-italic.woff")

def hx(h, a=1.0):
    h = h.lstrip("#"); return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)
PAPER = hx("#F3EEE4"); INK = hx("#16181D"); MUTED = hx("#6E6A62"); RULE = hx("#D9D2C3"); WHITE = hx("#FFFFFF")
BLUE = hx("#0096E6"); BLUE_D = hx("#0B63B5"); RED = hx("#E31E24"); GREEN = hx("#14995A"); YEL = hx("#FDC52F"); ORA = hx("#F7941E")
LINKC = hx("#1A0DAB"); URLC = hx("#188038"); HILITE = hx("#FFE27A")
STEP_COL = [BLUE, ORA, GREEN, RED, BLUE_D]
STEP_NAME = ["Analyze the drops", "Match search intent", "Raise the quality", "Refresh, carefully", "Think long-term"]

# ------------------------------------------------------------------ transcript
def build_words():
    raw = json.load(open(os.path.join(HERE, "out", "asr.json")))["words"]
    fix = {"Disney": "December", "Score": "core", "Read": "real", "ranking,": "rankings,", "1.": "one.", "2.": "two.", "3.": "three.",
           "5.": "five.", "system": "systems", "algorithm.": "algorithms.", "satisfy": "satisfies"}
    out = []
    for w in raw:
        s, txt = w["s"], w["w"]
        if txt == "4.":
            out.append({"w": "Number", "s": s}); out.append({"w": "four.", "s": s + 0.3}); continue
        if txt == "TechPevo":
            out.append({"w": "Tech", "s": s}); out.append({"w": "Webbed", "s": s + 0.28}); continue
        out.append({"w": fix.get(txt, txt), "s": s})
    for i, w in enumerate(out):
        nxt = out[i + 1]["s"] if i + 1 < len(out) else w["s"] + 0.5
        w["e"] = min(nxt, w["s"] + 0.6)
    return out
WORDS = build_words()
def wt(word, after=0.0):
    q = word.strip(".,?").lower()
    for w in WORDS:
        if w["w"].strip(".,?").lower() == q and w["s"] >= after - 1e-6: return w["s"]
    raise KeyError(word)
S_START = [wt("Number", 12), wt("Number", 17), wt("Number", 21), wt("Number", 27), wt("And", 32.5)]
EXPLAIN = wt("Google", 5); SOWHAT = wt("So", 10); CTA = wt("Stop", 37); START = wt("Start", 39); FOLLOW = wt("Follow")
TOTAL = 45.7
BREAKS = [0, wt("If"), EXPLAIN, wt("evaluates"), SOWHAT] + [s for s in S_START] + [wt("Make"), wt("Improve"), wt("real"), wt("Update", 28), wt("but"),
          wt("Focus", 33.5), CTA, START, FOLLOW]
BREAKS = sorted(set(round(b, 2) for b in BREAKS))
def chunks():
    out = []; starts = []
    for b in BREAKS:
        for i, w in enumerate(WORDS):
            if w["s"] >= b - 1e-6:
                if not starts or i > starts[-1]: starts.append(i)
                break
    starts.append(len(WORDS))
    return [list(range(starts[j], starts[j + 1])) for j in range(len(starts) - 1) if starts[j + 1] > starts[j]]
CHUNKS = chunks()
EMPH = {"december", "core", "update", "five", "relevance", "usefulness", "analyze", "dropped", "search", "intent.", "original", "real",
        "reliable", "outdated", "unnecessary", "long-term", "quick", "algorithms.", "better", "tech", "webbed"}

# ------------------------------------------------------------------ helpers
def cl(x): return min(1.0, max(0.0, x))
def eout(x): x = cl(x); return 1 - (1 - x) ** 3
def eio(x): x = cl(x); return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def back(x, c=1.6): x = cl(x); return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, x): return a + (b - a) * x
def src(c, col, a=1.0): c.set_source_rgba(col[0], col[1], col[2], col[3] * a)
def sc(c, k): k = max(k, 0.03); c.scale(k, k)
def rr(c, x, y, w, h, r):
    r = max(0.1, min(r, w / 2, h / 2))
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()
def ink_card(c, x, y, w, h, r=22, fill=WHITE, a=1.0, off=10, lw=3):
    if a <= 0: return
    src(c, INK, a); rr(c, x + off, y + off, w, h, r); c.fill()
    src(c, fill, a); rr(c, x, y, w, h, r); c.fill()
    src(c, INK, a); c.set_line_width(lw); rr(c, x, y, w, h, r); c.stroke()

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
    c.save(); c.translate(x, y); sc(c, scale)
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
    src(c, INK, a); c.arc(x + 3, y + 3, r, 0, 2 * math.pi); c.fill()
    src(c, GREEN if ok else RED, a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    (check if ok else cross)(c, x, y, r * 0.95, WHITE, a)
def magnifier(c, x, y, r, col, a=1.0, lw=4):
    src(c, col, a); c.set_line_width(lw); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.arc(x, y, r, 0, 2 * math.pi); c.stroke(); c.move_to(x + r * 0.72, y + r * 0.72); c.line_to(x + r * 1.5, y + r * 1.5); c.stroke()
def lock(c, x, y, s, col, a=1.0):
    src(c, col, a); c.set_line_width(s * 0.18); c.arc(x, y - s * 0.25, s * 0.38, math.pi, 2 * math.pi); c.stroke()
    rr(c, x - s * 0.55, y - s * 0.25, s * 1.1, s * 0.85, s * 0.15); c.fill()
def sticker(c, x, y, label, col, k, rot=-0.06, size=28, fg=WHITE):
    if k <= 0: return
    s_ = back(k); a = cl(k * 3); tw = text_w(label, P8, size) + size * 1.4; h = size * 2.1
    c.save(); c.translate(x, y); c.rotate(rot); sc(c, s_)
    src(c, INK, a); rr(c, -tw / 2 + 6, -h / 2 + 6, tw, h, h / 2); c.fill()
    src(c, col, a); rr(c, -tw / 2, -h / 2, tw, h, h / 2); c.fill()
    src(c, INK, a); c.set_line_width(3); rr(c, -tw / 2, -h / 2, tw, h, h / 2); c.stroke()
    text(c, label, P8, size, fg, 0, 1, "mm", a); c.restore()
def pointer(c, x, y, a=1.0, press=0.0):
    if a <= 0: return
    r = 32 * (1 - 0.15 * press)
    src(c, INK, 0.9 * a); c.arc(x + 4, y + 5, r, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, a); c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    src(c, INK, a); c.set_line_width(4); c.arc(x, y, r, 0, 2 * math.pi); c.stroke()

@lru_cache(maxsize=2)
def logo_surface(width):
    im = Image.open(os.path.join(HERE, "logo_techwebbed.png")).convert("RGBA"); im = im.crop(im.getbbox())
    im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    arr = np.array(im).astype(np.float32); bgra = arr[..., [2, 1, 0, 3]]; bgra[..., :3] *= bgra[..., 3:4] / 255
    data = bytearray(bgra.astype(np.uint8).tobytes())
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height, im.width * 4), im.width, im.height

# ------------------------------------------------------------------ set
@lru_cache(maxsize=1)
def bg_surface():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s)
    src(c, PAPER); c.paint()
    r = np.random.default_rng(7); n = (r.normal(0, 1, (H // 2, W // 2)) * 6).clip(-14, 14)
    img = np.zeros((H // 2, W // 2, 4), np.uint8); img[..., 3] = np.abs(n).astype(np.uint8)
    gsurf = cairo.ImageSurface.create_for_data(bytearray(img.tobytes()), cairo.FORMAT_ARGB32, W // 2, H // 2, W * 2)
    c.save(); c.scale(2, 2); c.set_source_surface(gsurf); c.paint_with_alpha(0.5); c.restore()
    src(c, RULE, 0.7); c.set_line_width(1.2)
    for x in range(60, W, 160): c.move_to(x, 300); c.line_to(x, H)
    c.stroke()
    text(c, "UPDATE", SERIF, 330, hx("#E9E2D3"), 540, 1300, "mm")
    return s

def masthead(c, t):
    a = eout(t / 0.4)
    src(c, INK, a); c.rectangle(60, 160, 960, 6); c.fill(); c.rectangle(60, 262, 960, 2); c.fill()
    text(c, "The SEO Desk", SERIF, 50, INK, 60, 214, "lm", a)
    ri = step_at(t)
    if ri < 0 or t >= CTA - 0.1:
        text(c, "DECEMBER 2026 · CORE UPDATE", P7, 20, MUTED, 1020, 214, "rm", a, tracking=2)
    else:
        for i in range(5):
            x = 780 + i * 50; done = i < ri; cur = i == ri
            if done or cur:
                src(c, STEP_COL[i], a); c.arc(x, 214, 19, 0, 2 * math.pi); c.fill()
                text(c, str(i + 1), P8, 20, WHITE, x, 215, "mm", a)
            else:
                src(c, INK, a); c.set_line_width(2.5); c.arc(x, 214, 18, 0, 2 * math.pi); c.stroke()
                text(c, str(i + 1), P7, 20, INK, x, 215, "mm", a)
            if cur:
                src(c, INK, a); c.set_line_width(3); c.arc(x, 214, 25, 0, 2 * math.pi); c.stroke()

def step_at(t):
    ri = -1
    for i, s in enumerate(S_START):
        if t >= s - 0.15: ri = i
    return ri

# ------------------------------------------------------------------ presenter
def layout(t):
    big = (0.86, 540 - 540 * 0.86, 1920 - 1920 * 0.86 + 40)
    side = (0.62, 720 - 540 * 0.62, 1920 - 1920 * 0.62 + 20)
    mid = (0.62, 540 - 540 * 0.62, 1920 - 1920 * 0.62 + 20)
    k1 = eio((t - (S_START[0] - 0.4)) / 0.6); k2 = eio((t - (CTA - 0.3)) / 0.6)
    a = tuple(lerp(p, q, k1) for p, q in zip(big, side))
    return tuple(lerp(p, q, k2) for p, q in zip(a, mid))

def draw_presenter(c, t, fg, al, ol):
    s, ox, oy = layout(t)
    a32 = al.astype(np.float32)[..., None] / 255
    bgra = np.empty((H, W, 4), np.uint8); bgra[..., :3] = (fg[..., ::-1].astype(np.float32) * a32).astype(np.uint8); bgra[..., 3] = al
    person = cairo.ImageSurface.create_for_data(bytearray(bgra.tobytes()), cairo.FORMAT_ARGB32, W, H, W * 4)
    ob = np.empty((H, W, 4), np.uint8); ob[..., :3] = ol[..., None]; ob[..., 3] = ol
    outline = cairo.ImageSurface.create_for_data(bytearray(ob.tobytes()), cairo.FORMAT_ARGB32, W, H, W * 4)
    c.save(); c.translate(ox, oy); c.scale(s, s)
    # hard ink shadow of the sticker, then white outline, then the person
    c.save(); c.translate(14, 14); src(c, INK, 0.9); c.mask_surface(outline, 0, 0); c.restore()
    c.set_source_surface(outline, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint()
    c.set_source_surface(person, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint()
    c.restore()

# ------------------------------------------------------------------ cards
CX, CY, CW, CH = 70, 310, 930, 760
def card_head(c, a, kicker, title, col):
    ink_card(c, CX, CY, CW, CH, 26, WHITE, a)
    src(c, col, a); rr(c, CX + 34, CY + 32, text_w(kicker, P8, 18, 2) + 34, 40, 20); c.fill()
    text(c, kicker, P8, 18, WHITE, CX + 51, CY + 53, "lm", a, tracking=2)
    text(c, title, SERIF, 44, INK, CX + 34, CY + 112, "lm", a)
    src(c, RULE, a); c.rectangle(CX + 34, CY + 150, CW - 68, 2); c.fill()

def c_status(c, t, a):
    card_head(c, a, "SEARCH STATUS", "Ranking update", BLUE)
    y = CY + 200
    text(c, "December 2026 core update", P7, 34, INK, CX + 34, y, "lm", a)
    text(c, "Dec 2  →  Dec 18, 2026", P6, 26, MUTED, CX + 34, y + 50, "lm", a)
    k = eio((t - 0.25) / 1.3)
    src(c, hx("#EEE9DE"), a); rr(c, CX + 34, y + 100, CW - 68, 30, 15); c.fill()
    src(c, GREEN if k >= 1 else BLUE, a); rr(c, CX + 34, y + 100, max(30, (CW - 68) * k), 30, 15); c.fill()
    text(c, f"{int(k * 100)}%", P8, 26, INK, CX + CW - 34, y + 165, "rm", a)
    ks = (t - 1.55) / 0.45
    if ks > 0:
        c.save(); c.translate(CX + 330, y + 300); c.rotate(-0.12); sc(c, lerp(1.8, 1, back(cl(ks / 0.7))))
        al = cl(ks * 3); tw = text_w("COMPLETED", P8, 64, 4) + 120
        src(c, WHITE, al); rr(c, -tw / 2, -62, tw, 124, 16); c.fill()
        src(c, GREEN, al); c.set_line_width(8); rr(c, -tw / 2, -62, tw, 124, 16); c.stroke()
        check(c, -tw / 2 + 58, 0, 40, GREEN, al)
        text(c, "COMPLETED", P8, 64, GREEN, 30, 4, "mm", al, tracking=4); c.restore()
    k2 = eout((t - wt("If")) / 0.5)
    if k2 > 0:
        text(c, "Next: 5 things to do now", SERIF, 40, BLUE_D, CX + 34, CY + CH - 80, "lm", a * k2)
        src(c, BLUE_D, a * k2); c.set_line_width(4); c.move_to(CX + 34, CY + CH - 50); c.line_to(CX + 34 + 470 * k2, CY + CH - 50); c.stroke()

RES = [("Thin page, keyword-stuffed", -1), ("Generic listicle", 0), ("Copied product page", 0), ("Helpful guide, real examples", 1)]
def c_explain(c, t, a):
    card_head(c, a, "HOW IT WORKS", "Rankings get re-evaluated", ORA)
    kr = eio((t - wt("relevance") - 0.1) / 0.9)
    order_before = [0, 1, 2, 3]; order_after = [3, 1, 2, 0]
    for i, (lab, d) in enumerate(RES):
        p0 = order_before.index(i); p1 = order_after.index(i)
        pos = lerp(p0, p1, kr)
        y = CY + 200 + pos * 112
        col = GREEN if (d > 0 and kr > 0.5) else (RED if (d < 0 and kr > 0.5) else INK)
        src(c, hx("#F7F3EA"), a); rr(c, CX + 34, y, CW - 68, 92, 16); c.fill()
        if d != 0 and kr > 0.5: src(c, col, a); c.set_line_width(3); rr(c, CX + 34, y, CW - 68, 92, 16); c.stroke()
        text(c, f"#{int(round(pos)) + 1}", P8, 30, col, CX + 64, y + 46, "lm", a)
        text(c, lab, P6, 28, LINKC if d >= 0 else hx("#7D7A73"), CX + 150, y + 46, "lm", a)
        if d != 0 and kr > 0.6:
            text(c, "▲ 3" if d > 0 else "▼ 3", P8, 26, col, CX + CW - 64, y + 46, "rm", a * cl((kr - 0.6) / 0.3)) if False else None
            sx = CX + CW - 90
            src(c, col, a * cl((kr - 0.6) / 0.3))
            if d > 0: c.move_to(sx - 14, y + 56); c.line_to(sx + 14, y + 56); c.line_to(sx, y + 34)
            else: c.move_to(sx - 14, y + 36); c.line_to(sx + 14, y + 36); c.line_to(sx, y + 58)
            c.close_path(); c.fill()
    sticker(c, CX + 220, CY + CH - 70, "Relevance", BLUE, (t - wt("relevance")) / 0.35, -0.05)
    sticker(c, CX + 560, CY + CH - 70, "Usefulness", GREEN, (t - wt("usefulness")) / 0.35, 0.05)

def c_sowhat(c, t, a):
    ink_card(c, CX, CY + 120, CW, 420, 26, YEL, a)
    text(c, "So, what should", SERIF, 76, INK, 540, CY + 280, "mm", a)
    text(c, "you do?", SERIF, 92, INK, 540, CY + 390, "mm", a)

ROWS = [("/pricing", "-38%", True), ("/blog/seo-guide", "-21%", True), ("/services", "+4%", False), ("/contact", "+1%", False)]
KW = [("web design cost", "-42%"), ("seo agency near me", "-17%")]
def s1(c, t, a):
    card_head(c, a, "SEARCH CONSOLE", "Compare before vs after", STEP_COL[0])
    for i, (lab, col) in enumerate((("Before · Nov 21–27", MUTED), ("After · Dec 19–25", BLUE_D))):
        x = CX + 34 + i * 330
        src(c, col, a); c.set_line_width(3); rr(c, x, CY + 180, 310, 52, 26); c.stroke()
        text(c, lab, P7, 22, col, x + 155, CY + 207, "mm", a)
    kd = eout((t - wt("dropped") + 0.1) / 0.4)
    text(c, "PAGE", P7, 18, MUTED, CX + 50, CY + 275, "lm", a, tracking=2); text(c, "CLICKS", P7, 18, MUTED, CX + CW - 50, CY + 275, "rm", a, tracking=2)
    for i, (pg, ch, drop) in enumerate(ROWS):
        y = CY + 300 + i * 66
        k = eout((t - S_START[0] - 0.5 - i * 0.12) / 0.3)
        if drop and kd > 0: src(c, hx("#FDECEC"), a * kd); rr(c, CX + 34, y, CW - 68, 56, 12); c.fill()
        text(c, pg, P6, 26, INK, CX + 50, y + 28, "lm", a * k)
        text(c, ch, P8, 26, RED if drop else GREEN, CX + CW - 50, y + 28, "rm", a * k)
    kk = eout((t - wt("keywords")) / 0.4)
    y = CY + 580
    text(c, "QUERIES THAT DROPPED", P7, 18, MUTED, CX + 50, y, "lm", a * kk, tracking=2)
    for i, (q, ch) in enumerate(KW):
        x = CX + 34 + i * 440
        src(c, hx("#F7F3EA"), a * kk); rr(c, x, y + 30, 420, 70, 35); c.fill()
        magnifier(c, x + 36, y + 62, 10, MUTED, a * kk, 3)
        text(c, q, P6, 22, INK, x + 62, y + 66, "lm", a * kk); text(c, ch, P8, 22, RED, x + 400, y + 66, "rm", a * kk)

def search_bar(c, x, y, w, q, a, caret=False):
    src(c, WHITE, a); rr(c, x, y, w, 76, 38); c.fill(); src(c, INK, a); c.set_line_width(3); rr(c, x, y, w, 76, 38); c.stroke()
    magnifier(c, x + 44, y + 34, 12, INK, a)
    text(c, q, P6, 28, INK, x + 80, y + 39, "lm", a)
    if caret: src(c, BLUE, a); c.rectangle(x + 84 + text_w(q, P6, 28), y + 20, 3, 38); c.fill()
def serp(c, x, y, url, title, desc, a, tcol=LINKC):
    text(c, url, P5, 19, URLC, x, y, "lm", a); text(c, title, P6, 30, tcol, x, y + 42, "lm", a); text(c, desc, P5, 20, MUTED, x, y + 82, "lm", a)

def s2(c, t, a):
    card_head(c, a, "SEARCH INTENT", "What did they really want?", STEP_COL[1])
    q = "how to speed up my website"; t0 = S_START[1] + 0.5
    n = int(len(q) * cl((t - t0) / 1.1))
    search_bar(c, CX + 34, CY + 180, CW - 68, q[:n], a, t < t0 + 1.4 and int(t * 4) % 2 == 0)
    kb = eout((t - wt("content", 18)) / 0.4)
    y = CY + 300
    src(c, hx("#FDF0F0"), a * kb); rr(c, CX + 34, y, CW - 68, 170, 18); c.fill()
    serp(c, CX + 64, y + 36, "agency.com › services", "Our Services | Contact Us Today", "We offer web services. Call now for a quote...", a * kb, hx("#7D7A73"))
    badge(c, CX + CW - 80, y + 50, 26, False, a * kb)
    text(c, "Sales page", P7, 20, RED, CX + CW - 116, y + 50, "rm", a * kb)
    kg = eout((t - wt("intent.")) / 0.4)
    y = CY + 500
    src(c, hx("#EEF8F1"), a * kg); rr(c, CX + 34, y, CW - 68, 170, 18); c.fill()
    serp(c, CX + 64, y + 36, "agency.com › blog", "How to Speed Up Your Website: 9 Fixes", "Step-by-step, with before/after load times...", a * kg)
    badge(c, CX + CW - 80, y + 50, 26, True, a * kg)
    text(c, "Matches intent", P7, 20, GREEN, CX + CW - 116, y + 50, "rm", a * kg)

def s3(c, t, a):
    card_head(c, a, "CONTENT QUALITY", "Make it worth ranking", STEP_COL[2])
    x0, y0 = CX + 60, CY + 190
    text(c, "How we cut a client's load time by 61%", P7, 30, INK, x0, y0 + 10, "lm", a)
    text(c, "By the Tech Webbed team · 6 min read", P5, 20, MUTED, x0, y0 + 52, "lm", a)
    for i in range(7):
        w_ = [780, 740, 800, 520, 760, 700, 610][i]
        src(c, hx("#E6E0D3"), a); rr(c, x0, y0 + 100 + i * 44, w_, 16, 8); c.fill()
    src(c, hx("#DDEFFB"), a); rr(c, x0, y0 + 420, 380, 110, 14); c.fill()
    text(c, "Before 4.9s → After 1.9s", P7, 22, BLUE_D, x0 + 190, y0 + 475, "mm", a)
    sticker(c, CX + 640, CY + 330, "Original insight", BLUE, (t - wt("original")) / 0.35, 0.06, 28)
    sticker(c, CX + 700, CY + 500, "Real example", ORA, (t - wt("real")) / 0.35, -0.05, 28)
    sticker(c, CX + 640, CY + 660, "Reliable sources", GREEN, (t - wt("reliable")) / 0.35, 0.04, 28)

def s4(c, t, a):
    card_head(c, a, "CONTENT REFRESH", "Update what's old. Protect what works.", STEP_COL[3])
    ku = eout((t - wt("outdated")) / 0.4)
    y = CY + 200
    src(c, hx("#F7F3EA"), a); rr(c, CX + 34, y, CW - 68, 220, 18); c.fill()
    text(c, "Website pricing guide (2023)", P7, 30, INK, CX + 64, y + 50, "lm", a)
    text(c, "Old prices · traffic falling", P6, 22, RED, CX + 64, y + 94, "lm", a * (1 - ku))
    text(c, "Updated: new prices, 2026 examples", P6, 22, GREEN, CX + 64, y + 94, "lm", a * ku)
    bx, by = CX + 64, y + 140
    src(c, GREEN if ku > 0.5 else INK, a); rr(c, bx, by, 230, 56, 28); c.fill()
    if ku > 0.5: check(c, bx + 40, by + 28, 22, WHITE, a)
    text(c, "Updated" if ku > 0.5 else "Update", P8, 24, WHITE, bx + (130 if ku > 0.5 else 115), by + 29, "mm", a)
    kp = eout((t - wt("avoid")) / 0.4)
    y = CY + 460
    src(c, hx("#F7F3EA"), a * kp); rr(c, CX + 34, y, CW - 68, 220, 18); c.fill()
    text(c, "Your top page · #1 · steady clicks", P7, 30, INK, CX + 64, y + 50, "lm", a * kp)
    text(c, "Ranking well? Don't rewrite it for the sake of it.", P6, 22, MUTED, CX + 64, y + 94, "lm", a * kp)
    kl = back((t - wt("unnecessary")) / 0.4)
    if kl > 0:
        c.save(); c.translate(CX + 190, y + 168); sc(c, kl)
        src(c, INK); rr(c, -120 + 5, -28 + 5, 240, 56, 28); c.fill(); src(c, YEL); rr(c, -120, -28, 240, 56, 28); c.fill()
        src(c, INK); c.set_line_width(3); rr(c, -120, -28, 240, 56, 28); c.stroke()
        lock(c, -80, 4, 26, INK); text(c, "Leave it", P8, 24, INK, 16, 1, "mm"); c.restore()

def s5(c, t, a):
    card_head(c, a, "TRAFFIC TREND", "Quick fixes vs long-term work", STEP_COL[4])
    x0, y0, w_, h_ = CX + 60, CY + 210, CW - 120, 430
    src(c, RULE, a); c.set_line_width(2)
    for i in range(5): c.move_to(x0, y0 + i * h_ / 4); c.line_to(x0 + w_, y0 + i * h_ / 4)
    c.stroke()
    rv = eio((t - S_START[4] - 0.3) / 3.2); n = 80; m = max(2, int(n * rv))
    def quick(u): return 0.25 + 0.5 * math.exp(-((u - 0.3) / 0.08) ** 2) + 0.35 * math.exp(-((u - 0.65) / 0.06) ** 2) - 0.12 * u
    def longt(u): return 0.2 + 0.62 * u ** 1.3 + 0.02 * math.sin(u * 30)
    for fn, col, lw in ((quick, hx("#A39E93"), 4), (longt, BLUE_D, 6)):
        src(c, col, a); c.set_line_width(lw); c.set_line_join(cairo.LINE_JOIN_ROUND)
        pts = [(x0 + i / n * w_, y0 + h_ - fn(i / n) * h_) for i in range(m + 1)]
        c.move_to(*pts[0]); [c.line_to(*p) for p in pts[1:]]; c.stroke()
    for ux in (0.42, 0.78):
        if rv > ux:
            xx = x0 + ux * w_; src(c, RED, a * 0.7); c.set_line_width(2); c.set_dash([8, 6]); c.move_to(xx, y0); c.line_to(xx, y0 + h_); c.stroke(); c.set_dash([])
            text(c, "update", P6, 18, RED, xx + 8, y0 + 18, "lm", a)
    kl = eout((t - wt("long-term")) / 0.4); kq = eout((t - wt("quick")) / 0.4)
    sticker(c, x0 + w_ - 150, y0 + 40, "Long-term", BLUE_D, kl, -0.04, 26)
    sticker(c, x0 + 180, y0 + h_ - 30, "Quick fixes", hx("#8C877C"), kq, 0.04, 24)

STEPS = [s1, s2, s3, s4, s5]

def c_cta(c, t, a):
    if t < FOLLOW - 0.1:
        ink_card(c, CX, CY, CW, CH, 26, WHITE, a)
        tags = [("Algorithm hacks", -0.06, 330, CY + 300), ("Keyword tricks", 0.05, 720, CY + 400), ("Quick fixes", -0.03, 440, CY + 520)]
        kx = eout((t - wt("chasing")) / 0.4); kf = eio((t - START + 0.2) / 0.6)
        for lab, rot, x, y in tags:
            yy = y + kf * 500
            sticker(c, x, yy, lab, hx("#B9B3A6"), a * (1 - kf) * eout((t - CTA - 0.2) / 0.3), rot, 38)
            if kx > 0 and kf < 1:
                tw = text_w(lab, P8, 38) + 60
                src(c, RED, a * (1 - kf)); c.set_line_width(6); c.move_to(x - tw / 2, yy); c.line_to(x - tw / 2 + tw * kx, yy); c.stroke()
        text(c, "Stop chasing algorithms.", SERIF, 62, INK, 540, CY + 120, "mm", a * eout((t - CTA) / 0.4))
        ks = eout((t - START) / 0.5)
        if ks > 0:
            text(c, "Start creating", SERIF, 70, BLUE_D, 540, CY + 340, "mm", a * ks)
            text(c, "better content", SERIF, 70, BLUE_D, 540, CY + 430, "mm", a * ks)
            text(c, "for your users.", SERIF, 70, INK, 540, CY + 520, "mm", a * ks)
            src(c, HILITE, a * ks * 0.9); c.set_line_width(14)
            kk = eout((t - wt("better") + 0.1) / 0.4)
            c.move_to(540 - 230, CY + 470); c.line_to(540 - 230 + 460 * kk, CY + 466); c.stroke()
    else:
        k = eout((t - FOLLOW + 0.1) / 0.4)
        ink_card(c, CX, CY, CW, CH, 26, WHITE, a)
        surf, lw, lh = logo_surface(680)
        c.set_source_surface(surf, 540 - lw / 2, CY + 90 + (1 - k) * 20); c.paint_with_alpha(k)
        text(c, "SEO updates, explained simply", SERIF, 42, INK, 540, CY + 390, "mm", k)
        tap = FOLLOW + 0.6; fol = t > tap
        kb = back((t - FOLLOW) / 0.4)
        if kb > 0:
            c.save(); c.translate(540, CY + 530); sc(c, kb)
            src(c, INK); rr(c, -220 + 8, -50 + 8, 440, 100, 50); c.fill()
            src(c, GREEN if fol else BLUE); rr(c, -220, -50, 440, 100, 50); c.fill()
            src(c, INK); c.set_line_width(3); rr(c, -220, -50, 440, 100, 50); c.stroke()
            if fol: check(c, -110, 0, 30, WHITE)
            text(c, "Following" if fol else "+  Follow", P8, 40, WHITE, 20 if fol else 0, 2, "mm"); c.restore()
        if t > FOLLOW + 0.15:
            pointer(c, 735, lerp(CY + 720, CY + 565, eout((t - FOLLOW - 0.15) / 0.4)), cl((t - FOLLOW) / 0.2), 1 if fol else 0)
        text(c, "techwebbed.com", P7, 30, MUTED, 540, CY + 680, "mm", k)

def hook_title(c, t):
    """big serif line during 'focus on these five things'."""
    k = eout((t - wt("focus") + 0.05) / 0.4) * (1 - eout((t - EXPLAIN + 0.2) / 0.3))
    if k <= 0: return
    c.save(); c.translate(0, (1 - k) * 30)
    ink_card(c, 130, CY + 110, 820, 330, 26, YEL, k)
    text(c, "5 things", SERIF, 120, INK, 540, CY + 235, "mm", k)
    text(c, "to do right now", SERIF5, 56, INK, 540, CY + 350, "mm", k)
    c.restore()

def panels(c, t):
    def slide(fn, t0, t1):
        kin = eout((t - t0 + 0.1) / 0.45); kout = eio((t - t1 + 0.15) / 0.4) if t1 else 0
        if kin <= 0 or kout >= 1: return
        c.save(); c.translate((1 - kin) * 1100 - kout * 1100, 0); c.translate(540, CY + CH / 2); c.rotate((1 - kin) * 0.06 - kout * 0.06); c.translate(-540, -(CY + CH / 2))
        fn(c, t, 1.0); c.restore()
    slide(c_status, -1, wt("focus"))
    hook_title(c, t)
    slide(c_explain, EXPLAIN, SOWHAT)
    slide(c_sowhat, SOWHAT, S_START[0])
    for i in range(5):
        slide(STEPS[i], S_START[i], S_START[i + 1] if i < 4 else CTA)
    slide(c_cta, CTA, None)

def step_numeral(c, t):
    ri = step_at(t)
    if ri < 0 or t >= CTA - 0.2: return
    k = eout((t - S_START[ri] + 0.1) / 0.45)
    kout = eio((t - (S_START[ri + 1] if ri < 4 else CTA) + 0.2) / 0.3)
    a = k * (1 - kout)
    text(c, f"0{ri + 1}", SERIF, 230, STEP_COL[ri], 60 + (1 - k) * -40, 1230, "lm", a)
    text(c, STEP_NAME[ri].split(",")[0].split(" ")[0], P8, 34, INK, 70, 1380, "lm", a)
    rest = STEP_NAME[ri][len(STEP_NAME[ri].split(" ")[0]) + 1:]
    text(c, rest, P8, 34, INK, 70, 1424, "lm", a)

# ------------------------------------------------------------------ captions
def caption(c, t):
    ci = 0
    for i, ch in enumerate(CHUNKS):
        if t >= WORDS[ch[0]]["s"] - 0.1: ci = i
    ws = [WORDS[i] for i in CHUNKS[ci]]
    if t > ws[-1]["e"] + 1.0: return
    size = 46; lines, cur, cw = [], [], 0
    for w in ws:
        wd = text_w(w["w"], P8, size) + 18
        if cur and cw + wd > 860: lines.append((cur, cw)); cur, cw = [], 0
        cur.append((w, wd)); cw += wd
    if cur: lines.append((cur, cw))
    y0 = 1560; lh = 74
    tot_w = max(lw for _, lw in lines)
    kc = eout((t - ws[0]["s"] + 0.1) / 0.18)
    ink_card(c, (W - tot_w) / 2 - 34, y0 - 50, tot_w + 50, lh * len(lines) + 26, 20, WHITE, kc, 7, 3)
    y = y0
    for ln, lw in lines:
        x = (W - lw + 18) / 2
        for w, wd in ln:
            k = eout((t - w["s"] + 0.05) / 0.14)
            if k > 0:
                active = w["s"] - 0.03 <= t < w["e"]
                emph = w["w"].lower().strip(",") in EMPH or w["w"].lower() in EMPH
                tw = wd - 18
                if active:
                    src(c, HILITE, k); c.move_to(x - 8, y - 24); c.line_to(x + tw + 10, y - 30); c.line_to(x + tw + 8, y + 26); c.line_to(x - 10, y + 30); c.close_path(); c.fill()
                text(c, w["w"], P8, size, BLUE_D if (emph and not active) else INK, x, y + 1 + (1 - k) * 10, "lm", k)
            x += wd
        y += lh

# ------------------------------------------------------------------ frame
def render_frame(args):
    f, fg, al, ol = args
    t = f / FPS
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(surf)
    c.set_source_surface(bg_surface(), 0, 0); c.paint()
    fgA = np.frombuffer(fg, np.uint8).reshape(H, W, 3); alA = np.frombuffer(al, np.uint8).reshape(H, W); olA = np.frombuffer(ol, np.uint8).reshape(H, W)
    step_numeral(c, t)
    draw_presenter(c, t, fgA, alA, olA)
    panels(c, t)
    masthead(c, t)
    caption(c, t)
    surf.flush()
    arr = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    return np.ascontiguousarray(arr[..., [2, 1, 0]]).tobytes()

def frames(n, start=0):
    def dec(name, fmt):
        return subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{start / FPS:.3f}", "-i", os.path.join(HERE, "out", name), "-f", "rawvideo", "-pix_fmt", fmt, "-"], stdout=subprocess.PIPE)
    d1, d2, d3 = dec("fgr.mp4", "rgb24"), dec("alpha.mkv", "gray"), dec("outline.mkv", "gray")
    last = None
    for i in range(n):
        fg = d1.stdout.read(W * H * 3); al = d2.stdout.read(W * H); ol = d3.stdout.read(W * H)
        if len(fg) < W * H * 3 or len(al) < W * H or len(ol) < W * H: fg, al, ol = last
        last = (fg, al, ol)
        yield (start + i, fg, al, ol)

if __name__ == "__main__":
    out = sys.argv[1]
    for tt in sys.argv[2:]:
        args = next(frames(1, int(float(tt) * FPS)))
        Image.frombytes("RGB", (W, H), render_frame(args)).save(out.replace(".png", f"_{tt}.png"))
