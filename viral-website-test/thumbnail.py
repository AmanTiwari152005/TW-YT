#!/usr/bin/env python3
"""Reel cover for "Spot the 5 Mistakes" (1080x1920). All key content sits inside the centre 1080x1440 (3:4),
so the profile-grid crop keeps the headline, the phone and the challenge line."""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R  # noqa: E402

W, H, S = R.W, R.H, R.S


def main():
    R.setup()
    fr = R.BGI.copy()
    # phone, slightly larger and lower-centred
    scale = 0.86
    ph = R.PHONE.resize((int(R.PW * scale), int(R.PH * scale)), Image.LANCZOS)
    px, py = int(W / 2 - ph.width / 2), 760
    R.shadow(fr, (px, py, px + ph.width, py + ph.height), 64, 34, 90, 26)
    fr.alpha_composite(ph, (px, py))
    # red question badges over the mistake areas
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    for key, side in (("load", 1), ("headline", -1), ("cta", 1), ("reviews", -1), ("contact", 1)):
        x0, y0, x1, y1 = R.BOX[key]
        cy = py + (22 + (y0 + y1) / 2) * scale
        cx = px + (22 + (x1 if side > 0 else x0)) * scale + side * 14
        r = 38
        d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=R.RED, outline=R.WHITE, width=6 * S)
        R.text(d, cx, cy + 2, "?", 50, R.WHITE, R.F8, sc=S)
    # headline block
    R.text(d, W / 2, 330, "SPOT THE", 70, R.INK, R.F8, sc=S)
    R.text(d, W / 2, 452, "5 MISTAKES", 128, R.RED, R.F8, sc=S)
    w = R.tw("5 MISTAKES", 128, R.F8)
    R.rr(d, (W / 2 - w / 2, 522, W / 2 + w / 2, 538), 8, R.YEL, sc=S)
    label = "Most people find only 2"
    pw = R.tw(label, 42, R.F7) + 90
    R.rr(d, (W / 2 - pw / 2, 584, W / 2 + pw / 2, 664), 40, R.INK, sc=S)
    R.text(d, W / 2, 625, label, 42, R.WHITE, R.F7, sc=S)
    fr.alpha_composite(big.resize((W, H), Image.LANCZOS))
    out = os.path.join(R.OUT, "techwebbed_spot_5_mistakes_cover.jpg")
    fr.convert("RGB").save(out, quality=95)
    fr.convert("RGB").crop((0, 240, W, 1680)).resize((540, 720), Image.LANCZOS).save(
        os.path.join(R.OUT, "cover_grid_check.jpg"), quality=90)
    print("wrote", out)


if __name__ == "__main__":
    main()
