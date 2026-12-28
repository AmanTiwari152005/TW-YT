"""Builds out/broll.mp4: a 1080x1920 track holding the stock clips (Mixkit, free licence).

Window clips are cover-fitted to the media window (WX, WY, WW, WH) with a slow
push-in; the hook clip fills the whole frame. Gaps are black (cards cover them).
"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

ST = os.path.join(R.HERE, "out", "stock"); TMP = os.path.join(R.HERE, "out", "broll_parts"); os.makedirs(TMP, exist_ok=True)

def part(i, seg):
    t0, t1, clip, src0, speed, full = seg
    n = round(t1 * R.FPS) - round(t0 * R.FPS); dur = n / R.FPS
    out = os.path.join(TMP, f"{i:02d}.mp4")
    if clip is None:
        vf = f"color=c=black:s={R.W}x{R.H}:r={R.FPS}:d={dur:.4f}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", vf, "-frames:v", str(n), "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", out], check=True)
        return out
    w, h = (R.W, R.H) if full else (R.WW, R.WH)
    vf = (f"setpts=(PTS-STARTPTS)/{speed},fps={R.FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
          f"scale=w='trunc({w}*(1+0.06*t/{dur:.3f})/2)*2':h='trunc({h}*(1+0.06*t/{dur:.3f})/2)*2':eval=frame,crop={w}:{h},setsar=1")
    if not full: vf += f",pad={R.W}:{R.H}:{R.WX}:{R.WY}:black"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{src0:.3f}", "-i", os.path.join(ST, f"{clip}.mp4"), "-vf", vf, "-frames:v", str(n),
                    "-an", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", out], check=True)
    return out

if __name__ == "__main__":
    segs = []; t = 0.0
    for s in R.BROLL:
        if s[0] > t + 1e-3: segs.append((t, s[0], None, 0, 1, False))
        segs.append(s); t = s[1]
    if t < R.TOTAL: segs.append((t, R.TOTAL, None, 0, 1, False))
    parts = [part(i, s) for i, s in enumerate(segs)]
    lst = os.path.join(TMP, "list.txt"); open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", os.path.join(R.HERE, "out", "broll.mp4")], check=True)
    print("broll ok", len(segs))
