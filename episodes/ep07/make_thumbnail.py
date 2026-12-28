#!/usr/bin/env python3
"""Episode 07 YouTube thumbnail (1280x720) -> episodes/ep07/output/thumbnail.png / .jpg

    python3 episodes/ep07/make_thumbnail.py
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LOGO = os.path.join(ROOT, "bakery-reel", "logo_techwebbed.png")
W, H = 1280, 720
FONT = "/usr/share/fonts/opentype/inter/Inter-{}.otf"
NAVY, INK = (11, 27, 63), (5, 10, 26)
BLUE, GREEN, RED, YELLOW, ORANGE = (30, 107, 255), (18, 161, 80), (229, 50, 45), (255, 212, 59), (245, 158, 11)


def font(w, size):
    return ImageFont.truetype(FONT.format(w), size)


def background():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = 900, 300
    r = np.hypot(x - cx, y - cy) / 900
    base = np.clip(1 - r, 0, 1)[..., None]
    top, bot = np.array([40, 110, 255], np.float32), np.array(INK, np.float32)
    img = bot + (top - bot) * base ** 1.4
    ang = np.arctan2(y - cy, x - cx)
    rays = (np.sin(ang * 14) > 0.55).astype(np.float32) * np.clip(1 - r * 1.1, 0, 1) * 0.10
    img = img + rays[..., None] * 255
    grid = ((x % 28 < 2.2) & (y % 28 < 2.2)).astype(np.float32) * 0.07
    img = img + grid[..., None] * 255
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")


def stroked(d, xy, text, f, fill, stroke=10):
    d.text((xy[0] + 8, xy[1] + 8), text, font=f, fill=(0, 0, 0, 150), stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=INK)


def brand(c, episode):
    """Logo on a white plate (keeps the black tagline readable) + red episode badge."""
    lg = Image.open(LOGO).convert("RGBA")
    lg = lg.crop(lg.getchannel("A").getbbox())
    lg = lg.resize((290, int(lg.height * 290 / lg.width)), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([14, 14, 14 + 320, 14 + lg.height + 28], 16, fill=(255, 255, 255))
    c.alpha_composite(lg, (29, 28))
    d.rounded_rectangle([348, 30, 348 + 210, 30 + 62], 14, fill=RED)
    d.text((366, 40), f"EPISODE {episode}", font=font("Black", 34), fill=(255, 255, 255))


def google(d, x, y, size):
    for ch, col in zip("Google", [BLUE, RED, (251, 188, 5), BLUE, GREEN, RED]):
        f = font("Bold", size)
        d.text((x, y), ch, font=f, fill=col)
        x += d.textlength(ch, font=f)
    return x


def mag(d, cx, cy, r, w, col):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=w)
    d.line([(cx + r * 0.7, cy + r * 0.7), (cx + r * 1.45, cy + r * 1.45)], fill=col, width=w)


def main():
    c = background()
    brand(c, 7)
    d = ImageDraw.Draw(c)
    stroked(d, (36, 140), "FIND", font("Black", 96), (255, 255, 255), stroke=9)
    stroked(d, (32, 248), "KEYWORDS", font("Black", 104), YELLOW, stroke=12)
    stroked(d, (36, 372), "FOR FREE!", font("Black", 104), (255, 255, 255), stroke=10)
    d.rounded_rectangle([36, 536, 36 + 510, 536 + 66], 12, fill=GREEN)
    d.text((54, 547), "NO PAID TOOLS NEEDED", font=font("Black", 38), fill=(255, 255, 255))
    d.rounded_rectangle([36, 622, 36 + 420, 622 + 62], 12, fill=(255, 255, 255))
    d.text((56, 632), "BEGINNER'S GUIDE", font=font("Black", 38), fill=NAVY)

    # Google search box with autocomplete dropdown
    layer = Image.new("RGBA", c.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    x, y, w, h = 690, 140, 560, 440
    ld.rounded_rectangle([x + 8, y + 12, x + w + 8, y + h + 12], 28, fill=(0, 0, 0, 120))
    ld.rounded_rectangle([x, y, x + w, y + h], 28, fill=(255, 255, 255, 255))
    google(ld, x + (w - 150) // 2, y + 18, 48)
    ld.rounded_rectangle([x + 22, y + 88, x + w - 22, y + 148], 30, fill=(255, 255, 255), outline=BLUE, width=4)
    mag(ld, x + 58, y + 116, 11, 4, (90, 95, 105))
    ld.text((x + 84, y + 100), "website development|", font=font("Medium", 28), fill=(40, 44, 52))
    sugg = ["company in Bangalore", "services", "cost", "course"]
    fs = font("Medium", 21)
    fb = font("Black", 21)
    for i, s in enumerate(sugg):
        ry = y + 168 + i * 64
        hi = i == 0
        if hi:
            ld.rounded_rectangle([x + 14, ry - 6, x + w - 14, ry + 52], 14, fill=(232, 248, 238), outline=GREEN, width=5)
        mag(ld, x + 48, ry + 22, 10, 4, GREEN if hi else (150, 155, 165))
        ld.text((x + 74, ry + 9), "website development", font=fs, fill=(95, 100, 112))
        tw = ld.textlength("website development ", font=fs)
        ld.text((x + 74 + tw, ry + 9), s, font=fb, fill=NAVY if hi else (40, 44, 52))
    c.alpha_composite(layer)

    out = os.path.join(HERE, "output")
    os.makedirs(out, exist_ok=True)
    c.convert("RGB").save(os.path.join(out, "thumbnail.png"))
    c.convert("RGB").save(os.path.join(out, "thumbnail.jpg"), quality=92)
    print("Thumbnail ->", out)


if __name__ == "__main__":
    main()
